"""The page, run without a browser. The API is replaced by canned replies."""

from pathlib import Path
from typing import Any

import httpx
import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[2] / "web" / "app.py")
QUESTION = "What is the premium?"
REPLY: dict[str, Any] = {
    "status": "answered",
    "answer": "It costs *Rs.436*.",
    "citations": [
        {"title": "Rules", "page": 2, "quote": "Rs.436", "source_url": "https://example.org/a.pdf"}
    ],
    "message": "",
    "recorded": True,
    "documents_searched": ["Rules"],
    "passages": [],
}


def ask(monkeypatch: pytest.MonkeyPatch, status_code: int, reply: dict[str, Any]) -> AppTest:
    """Open the page, type a question and press Ask."""

    def fake_request(method: str, url: str, **options: object) -> httpx.Response:
        if url.endswith("/health"):
            return httpx.Response(200, json={"status": "ok", "answers": "recorded"})
        if url.endswith("/documents"):
            return httpx.Response(200, json=[])
        return httpx.Response(status_code, json=reply)

    monkeypatch.setattr(httpx, "request", fake_request)
    page = AppTest.from_file(APP, default_timeout=30).run()
    page.text_area(key="question").set_value(QUESTION)
    page.button[0].click().run()
    assert not page.exception
    return page


def shown(page: AppTest) -> str:
    return "\n".join(element.value for element in page.markdown)


def test_an_answer_shows_its_quote_and_page(monkeypatch: pytest.MonkeyPatch) -> None:
    page = ask(monkeypatch, 200, REPLY)
    # The stars are escaped, so text from the model cannot format the page.
    assert r"It costs \*Rs\.436\*\." in shown(page)
    assert any("page 2" in expander.label for expander in page.expander)


def test_a_refusal_names_the_documents(monkeypatch: pytest.MonkeyPatch) -> None:
    page = ask(
        monkeypatch, 200, {**REPLY, "status": "refused", "answer": "", "message": "Not covered"}
    )
    assert "No answer given" in page.warning[0].value
    assert "- Rules" in shown(page)


def test_an_error_is_shown_in_plain_words(monkeypatch: pytest.MonkeyPatch) -> None:
    page = ask(monkeypatch, 503, {"detail": "The database is not available."})
    assert page.error[0].value == "The database is not available."
