"""Answer one question: search, refuse early, ask the model, check its citations."""

import time
from dataclasses import dataclass, field
from typing import Literal

import psycopg
from pydantic import ValidationError

from policy_assistant import store
from policy_assistant.embed import Embedder
from policy_assistant.model import AnswerModel, ModelError, build_request
from policy_assistant.search import search
from policy_assistant.store import Passage
from policy_assistant.verify import ModelAnswer, find_problems

# Below this similarity the question is about something else entirely. Chosen from the
# development questions: the weakest answerable one scored 0.68, and unrelated questions
# scored 0.61 or less. Closer calls are left to the model.
MIN_SIMILARITY = 0.62
ATTEMPTS = 2  # the first try and one retry

Status = Literal["answered", "refused", "unavailable"]


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    title: str
    page: int
    quote: str
    source_url: str


@dataclass
class Result:
    status: Status
    answer: str = ""
    citations: list[Citation] = field(default_factory=list)
    # Why there is no answer: weak_search, not_covered, failed_checks, or a model failure.
    reason: str | None = None
    passages: list[Passage] = field(default_factory=list)
    recorded: bool = False
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    search_ms: int = 0
    model_ms: int = 0


def answer_question(
    connection: psycopg.Connection, embedder: Embedder, model: AnswerModel, question: str
) -> Result:
    started = time.perf_counter()
    found = search(connection, embedder, question)
    result = Result(status="refused", passages=found.passages)
    result.search_ms = round((time.perf_counter() - started) * 1000)

    if found.best_similarity < MIN_SIMILARITY:
        result.reason = "weak_search"
        return result

    result.model, result.recorded = model.name, model.recorded
    problems: list[str] = []
    for _ in range(ATTEMPTS):
        try:
            reply = model.generate(build_request(question, found.passages, problems))
        except ModelError as error:
            result.status, result.reason = "unavailable", error.reason
            return result
        result.input_tokens += reply.input_tokens
        result.output_tokens += reply.output_tokens
        result.model_ms += reply.model_ms

        try:
            answer = ModelAnswer.model_validate_json(reply.text)
        except ValidationError:
            problems = ["The reply did not match the required JSON structure."]
            continue
        problems = find_problems(answer, found.passages)
        if problems:
            continue
        if answer.status == "not_covered":
            result.reason = "not_covered"
            return result
        result.status, result.answer = "answered", answer.answer.strip()
        result.citations = _add_sources(answer, found.passages)
        return result

    result.reason = "failed_checks"
    return result


def answer_and_log(
    connection: psycopg.Connection, embedder: Embedder, model: AnswerModel, question: str
) -> Result:
    result = answer_question(connection, embedder, model, question)
    store.log_question(
        connection,
        status=result.status,
        refusal_reason=result.reason,
        chunk_ids=[passage.chunk_id for passage in result.passages],
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        search_ms=result.search_ms,
        model_ms=result.model_ms,
    )
    connection.commit()
    return result


def _add_sources(answer: ModelAnswer, passages: list[Passage]) -> list[Citation]:
    """Titles, pages and links come from our database, never from the model."""
    by_id = {passage.chunk_id: passage for passage in passages}
    citations = []
    for cited in answer.citations:
        passage = by_id[cited.chunk_id]
        # The link opens the PDF at the cited page.
        url = f"{passage.source_url}#page={passage.page}"
        citations.append(
            Citation(passage.chunk_id, passage.title, passage.page, cited.quote.strip(), url)
        )
    return citations


MESSAGES = {
    "weak_search": "The documents do not cover this question.",
    "not_covered": "The documents do not cover this question.",
    "failed_checks": (
        "An answer was written, but its quotes could not be confirmed in the documents, "
        "so it is not shown."
    ),
    "daily_limit": "The free daily limit for answers has been reached. Try again tomorrow.",
    "rate_limit": "Too many questions were asked in a short time. Try again in a minute.",
    "timeout": "The answer took too long. Try again.",
    "unavailable": "The answer service is not available right now. Try again later.",
    "no_recording": (
        "There is no recorded answer for this question. A live answer needs a free Gemini key."
    ),
}


def explain(result: Result) -> str:
    """Say in plain words why there is no answer."""
    return MESSAGES[result.reason] if result.reason else ""
