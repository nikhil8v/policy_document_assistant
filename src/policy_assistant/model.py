"""The language model, behind one small interface with a live and a recorded version."""

import hashlib
import json
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, Protocol

import httpx2  # the HTTP library that google-genai uses; its timeout errors come from here
from google import genai
from google.genai import errors, types

from policy_assistant.settings import Settings
from policy_assistant.store import Passage
from policy_assistant.verify import ModelAnswer

PROMPT_FILE = Path(__file__).parent / "prompts" / "answer_v1.txt"
SYSTEM_PROMPT = PROMPT_FILE.read_text(encoding="utf-8")

TEMPORARY_ERRORS = {429, 500, 502, 503, 504}
RETRY_DELAYS = [2, 6, 15]  # seconds to wait before each further attempt
CALL_TIMEOUT = 30  # seconds for one call
TOTAL_TIME_LIMIT = 60  # seconds for one question, including retries

FailureReason = Literal["daily_limit", "rate_limit", "timeout", "unavailable", "no_recording"]


@dataclass(frozen=True)
class ModelReply:
    text: str
    input_tokens: int
    output_tokens: int
    model_ms: int


class ModelError(Exception):
    """The model could not give any reply."""

    def __init__(self, reason: FailureReason) -> None:
        super().__init__(reason)
        self.reason = reason


class OutdatedRecordingError(Exception):
    """A saved response was made with a different model, prompt or set of passages."""


class AnswerModel(Protocol):
    name: str
    recorded: bool

    def generate(self, request: str) -> ModelReply: ...


def build_request(question: str, passages: list[Passage], problems: list[str]) -> str:
    """Put everything the model may use into JSON.

    JSON keeps the question and passages separate from the instructions: text inside a
    passage cannot close its field and pretend to be something else.
    """
    request: dict[str, object] = {
        "question": question,
        "passages": [
            {
                "chunk_id": passage.chunk_id,
                "document": passage.title,
                "page": passage.page,
                "heading": passage.heading,
                "text": passage.text,
            }
            for passage in passages
        ],
    }
    if problems:
        request["problems_with_your_last_answer"] = problems
    return json.dumps(request, ensure_ascii=False)


def fingerprint(model_name: str, request: str) -> str:
    """One value that changes if the model, prompt, output structure, question or passages do."""
    schema = json.dumps(ModelAnswer.model_json_schema(), sort_keys=True)
    parts = [model_name, SYSTEM_PROMPT, schema, request]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()


class GeminiModel:
    recorded = False

    def __init__(
        self,
        api_key: str,
        name: str,
        requests_per_minute: int,
        base_url: str | None = None,
        call_timeout: float = CALL_TIMEOUT,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.name = name
        self._sleep = sleep
        self._seconds_between_calls = 60 / requests_per_minute
        self._next_call_at = 0.0
        self._lock = threading.Lock()
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                base_url=base_url,
                timeout=int(call_timeout * 1000),
                # Retries happen below, where they are easy to see and test.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def generate(self, request: str) -> ModelReply:
        """Ask Gemini, trying again after temporary errors until the time limit."""
        give_up_at = time.monotonic() + TOTAL_TIME_LIMIT
        self._wait_for_turn()
        started = time.perf_counter()  # so the time includes retries, as a user would feel them
        for delay in [*RETRY_DELAYS, None]:
            try:
                return self._call(request, started)
            except errors.APIError as error:
                reason = _reason(error)
                can_retry = error.code in TEMPORARY_ERRORS and reason != "daily_limit"
            except httpx2.TimeoutException:
                reason, can_retry = "timeout", True
            except httpx2.HTTPError:
                reason, can_retry = "unavailable", True
            if delay is None or not can_retry or time.monotonic() + delay > give_up_at:
                break
            self._sleep(delay)
            self._wait_for_turn()
        raise ModelError(reason)

    def _wait_for_turn(self) -> None:
        """Space calls out evenly, so the free limit per minute is not reached."""
        with self._lock:
            now = time.monotonic()
            wait = max(0.0, self._next_call_at - now)
            self._next_call_at = max(now, self._next_call_at) + self._seconds_between_calls
        if wait:
            self._sleep(wait)

    def _call(self, request: str, started: float) -> ModelReply:
        response = self._client.models.generate_content(
            model=self.name,
            contents=request,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_json_schema=ModelAnswer.model_json_schema(),
            ),
        )
        usage = response.usage_metadata
        thinking = (usage and usage.thoughts_token_count) or 0  # charged as output
        return ModelReply(
            text=response.text or "",
            input_tokens=(usage and usage.prompt_token_count) or 0,
            output_tokens=((usage and usage.candidates_token_count) or 0) + thinking,
            model_ms=round((time.perf_counter() - started) * 1000),
        )


def _reason(error: errors.APIError) -> FailureReason:
    if error.code == 429:
        return "daily_limit" if "PerDay" in str(error.details) else "rate_limit"
    return "timeout" if error.code == 504 else "unavailable"


class RecordingModel:
    """Passes calls to a live model and saves each reply."""

    recorded = False

    def __init__(self, live: AnswerModel, folder: Path) -> None:
        self.name = live.name
        self._live = live
        self._folder = folder

    def generate(self, request: str) -> ModelReply:
        reply = self._live.generate(request)
        key = fingerprint(self.name, request)
        # The passages are not saved, because their terms may not allow a copy.
        saved = {
            "fingerprint": key,
            "model": self.name,
            "question": json.loads(request)["question"],
            "reply": asdict(reply),
        }
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._folder / f"{key[:16]}.json"
        path.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return reply


class RecordedModel:
    """Replays saved replies, so tests, CI and the demo need no key."""

    recorded = True

    def __init__(self, name: str, folder: Path) -> None:
        self.name = name
        self._replies: dict[str, ModelReply] = {}
        self._questions: set[str] = set()
        for path in sorted(folder.glob("*.json")):
            saved = json.loads(path.read_text(encoding="utf-8"))
            self._replies[saved["fingerprint"]] = ModelReply(**saved["reply"])
            self._questions.add(saved["question"])

    def generate(self, request: str) -> ModelReply:
        reply = self._replies.get(fingerprint(self.name, request))
        if reply:
            return reply
        if json.loads(request)["question"] in self._questions:
            raise OutdatedRecordingError(
                "The model, prompt, question or passages changed after this answer was "
                "recorded. Run make record-demo (or make eval-live for the test questions), "
                "then commit the new recordings."
            )
        raise ModelError("no_recording")


def choose_model(settings: Settings) -> AnswerModel:
    """Use live answers if there is a key, and recorded ones if not."""
    key = settings.gemini_api_key.get_secret_value()
    if key:
        return GeminiModel(key, settings.gemini_model, settings.gemini_requests_per_minute)
    return RecordedModel(settings.gemini_model, settings.recordings_dir)
