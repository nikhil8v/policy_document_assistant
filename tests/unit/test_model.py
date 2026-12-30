"""The real Gemini library talks to a small local server that misbehaves on purpose."""

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from policy_assistant.model import (
    GeminiModel,
    ModelError,
    ModelReply,
    OutdatedRecordingError,
    RecordedModel,
    RecordingModel,
    build_request,
)

GOOD = (
    200,
    {
        "candidates": [{"content": {"role": "model", "parts": [{"text": '{"ok": true}'}]}}],
        "usageMetadata": {
            "promptTokenCount": 50,
            "candidatesTokenCount": 7,
            "thoughtsTokenCount": 3,
        },
    },
)
BUSY = (503, {"error": {"code": 503, "message": "busy", "status": "UNAVAILABLE"}})
BAD_KEY = (400, {"error": {"code": 400, "message": "bad key", "status": "INVALID_ARGUMENT"}})
SLOW = (0, {})


def too_many(quota: str) -> tuple[int, dict]:
    details = [{"violations": [{"quotaId": quota}]}]
    return 429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": details}}


class Server:
    def __init__(self) -> None:
        self.replies: list[tuple[int, dict]] = []
        self.calls = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                self.rfile.read(int(self.headers["content-length"]))
                outer.calls += 1
                status, body = outer.replies.pop(0)
                if status == 0:
                    time.sleep(0.6)
                    return
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args: object) -> None: ...

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def server() -> Iterator[Server]:
    running = Server()
    yield running
    running.http.shutdown()


def gemini(server: Server, waits: list[float], per_minute: int = 100_000) -> GeminiModel:
    url = f"http://127.0.0.1:{server.http.server_port}"
    return GeminiModel("key", "test-model", per_minute, url, call_timeout=0.3, sleep=waits.append)


def test_a_reply_counts_thinking_as_output(server: Server) -> None:
    server.replies = [GOOD]
    reply = gemini(server, []).generate("{}")
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ('{"ok": true}', 50, 10)


@pytest.mark.parametrize("problem", [BUSY, SLOW, too_many("PerMinute")])
def test_temporary_errors_are_tried_again(server: Server, problem: tuple[int, dict]) -> None:
    server.replies = [problem, GOOD]
    waits: list[float] = []
    assert gemini(server, waits).generate("{}").text == '{"ok": true}'
    assert 2 in waits


@pytest.mark.parametrize(
    ("problem", "reason", "calls"),
    [
        (BUSY, "unavailable", 4),
        (SLOW, "timeout", 4),
        (too_many("RequestsPerMinute"), "rate_limit", 4),
        # Trying again cannot help with these two.
        (too_many("GenerateRequestsPerDayPerProject"), "daily_limit", 1),
        (BAD_KEY, "unavailable", 1),
    ],
)
def test_lasting_errors_end_with_a_reason(
    server: Server, problem: tuple[int, dict], reason: str, calls: int
) -> None:
    server.replies = [problem] * calls
    with pytest.raises(ModelError) as caught:
        gemini(server, []).generate("{}")
    assert caught.value.reason == reason
    assert server.calls == calls


def test_calls_are_spaced_out_to_stay_under_the_limit(server: Server) -> None:
    server.replies = [GOOD, GOOD]
    waits: list[float] = []
    model = gemini(server, waits, per_minute=10)
    model.generate("{}")
    model.generate("{}")
    assert len(waits) == 1
    assert 5 < waits[0] <= 6


class OneReply:
    name = "model-a"
    recorded = False

    def generate(self, request: str) -> ModelReply:
        return ModelReply("saved reply", 1, 2, 3)


def test_a_recording_is_replayed_only_for_the_same_request(tmp_path: Path) -> None:
    request = build_request("Question?", [], [])
    RecordingModel(OneReply(), tmp_path).generate(request)

    assert RecordedModel("model-a", tmp_path).generate(request).text == "saved reply"
    with pytest.raises(OutdatedRecordingError, match="make record-demo"):
        RecordedModel("model-b", tmp_path).generate(request)
    with pytest.raises(OutdatedRecordingError):
        changed = build_request("Question?", [], ["changed"])
        RecordedModel("model-a", tmp_path).generate(changed)
    with pytest.raises(ModelError) as caught:
        RecordedModel("model-a", tmp_path).generate(build_request("Something new?", [], []))
    assert caught.value.reason == "no_recording"


def test_changing_the_prompt_makes_recordings_outdated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = build_request("Question?", [], [])
    RecordingModel(OneReply(), tmp_path).generate(request)
    monkeypatch.setattr("policy_assistant.model.SYSTEM_PROMPT", "A different prompt")
    with pytest.raises(OutdatedRecordingError):
        RecordedModel("model-a", tmp_path).generate(request)
