"""Every supporting quote must really be on the page the question file names."""

import os
import re
from collections import defaultdict

import pytest

from evals.questions import load_questions
from policy_assistant.chunk import chunk_pages
from policy_assistant.documents import DocumentError, check_pdf, load_documents
from policy_assistant.extract import read_pages
from policy_assistant.settings import Settings


def without_spacing(text: str) -> str:
    return re.sub(r"\s+", "", text)


def quotes_by_document() -> dict[str, list[tuple[str, int, str]]]:
    wanted = defaultdict(list)
    for question in load_questions("dev") + load_questions("test"):
        if question.answerable:
            wanted[question.doc_id].append((question.id, question.page, question.quote))
        if question.older_version:
            older = question.older_version
            wanted[older.doc_id].append((f"{question.id} (older)", older.page, older.quote))
    return wanted


@pytest.mark.parametrize("doc_id", sorted(quotes_by_document()))
def test_every_quote_is_on_its_stated_page(doc_id: str) -> None:
    settings = Settings()
    document = next(d for d in load_documents(settings.documents_file) if d.doc_id == doc_id)
    try:
        path = check_pdf(document, settings.pdf_dir)
    except DocumentError:
        if os.getenv("CI"):
            raise
        pytest.skip("PDFs are not downloaded. Run: make setup")

    quotes = quotes_by_document()[doc_id]
    pages = read_pages(path, sorted({page for _, page, _ in quotes}))
    text: dict[int, str] = defaultdict(str)
    for chunk in chunk_pages(doc_id, pages, lambda words: len(words.split())):
        text[chunk.page] += chunk.text
    missing = [
        (question_id, page)
        for question_id, page, quote in quotes
        if without_spacing(quote) not in without_spacing(text[page])
    ]
    assert missing == []
