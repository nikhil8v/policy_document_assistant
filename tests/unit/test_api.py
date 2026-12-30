"""The API's own work: checking input, shaping replies and hiding internal errors."""

from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient

from policy_assistant import api
from policy_assistant.answer import Citation, Result
from policy_assistant.model import OutdatedRecordingError
from policy_assistant.store import Passage

PASSAGE = Passage(
    "c1", "rules", "Rules", "https://example.org/a.pdf", 2, "Premium", "Rs.436 a year"
)
CITATION = Citation("c1", "Rules", 2, "Rs.436 a year", "https://example.org/a.pdf#page=2")


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The API without a database or any model."""
    monkeypatch.setattr(api.store, "current_titles", lambda connection: ["Rules"])
    for dependency in (api.get_connection, api.get_embedder, api.get_model):
        api.app.dependency_overrides[dependency] = lambda: None
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def answer_with(monkeypatch: pytest.MonkeyPatch, outcome: Result | Exception) -> None:
    def fake(*arguments: object) -> Result:
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(api, "answer_and_log", fake)


def test_an_answer_comes_with_its_source(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer_with(monkeypatch, Result("answered", "Rs.436", [CITATION], passages=[PASSAGE]))
    reply = client.post("/ask", json={"question": "What is the premium?"}).json()
    assert (reply["status"], reply["answer"]) == ("answered", "Rs.436")
    assert reply["citations"] == [
        {
            "title": "Rules",
            "page": 2,
            "quote": "Rs.436 a year",
            "source_url": "https://example.org/a.pdf#page=2",
        }
    ]
    assert reply["passages"] == []


def test_a_refusal_names_the_documents_searched(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer_with(monkeypatch, Result("refused", reason="not_covered", passages=[PASSAGE]))
    reply = client.post("/ask", json={"question": "Who won the cricket?"}).json()
    assert reply["message"] == "The documents do not cover this question."
    assert reply["documents_searched"] == ["Rules"]


def test_passages_are_shown_when_the_model_is_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer_with(monkeypatch, Result("unavailable", reason="daily_limit", passages=[PASSAGE]))
    reply = client.post("/ask", json={"question": "What is the premium?"}).json()
    assert reply["answer"] == ""
    assert "daily limit" in reply["message"]
    assert reply["passages"][0]["source_url"] == "https://example.org/a.pdf#page=2"


@pytest.mark.parametrize("question", ["", "  a  ", "   ", "x" * 501, None, 5])
def test_bad_questions_are_rejected(client: TestClient, question: object) -> None:
    assert client.post("/ask", json={"question": question}).status_code == 422


def test_an_empty_database_is_not_reported_as_a_refusal(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api.store, "current_titles", lambda connection: [])
    reply = client.post("/ask", json={"question": "What is the premium?"})
    assert reply.status_code == 503
    assert "make ingest" in reply.json()["detail"]


def test_a_database_error_does_not_show_its_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer_with(monkeypatch, psycopg.OperationalError("password=secret"))
    reply = client.post("/ask", json={"question": "What is the premium?"})
    assert reply.status_code == 503
    assert "secret" not in reply.text


def test_an_outdated_recording_is_never_shown(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer_with(monkeypatch, OutdatedRecordingError("Run: make record-demo"))
    reply = client.post("/ask", json={"question": "What is the premium?"})
    assert reply.status_code == 503
    assert "make record-demo" in reply.json()["detail"]
