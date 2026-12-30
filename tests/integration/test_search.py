import numpy as np
import psycopg
import pytest

from policy_assistant import store
from policy_assistant.chunk import Chunk
from policy_assistant.documents import load_documents
from policy_assistant.search import search
from policy_assistant.settings import Settings

CURRENT = "pmfby-guidelines-2023"
REPLACED = "pmfby-guidelines-2018"
QUESTION = "Is crop insurance compulsory if I have a loan from my bank?"


class FakeEmbedder:
    """Points every question at the first dimension."""

    def embed_question(self, question: str) -> np.ndarray:
        return np.eye(384, dtype=np.float32)[0]


@pytest.fixture
def filled(connection: psycopg.Connection) -> psycopg.Connection:
    """The replaced document is the better match, both by meaning and by words."""
    documents = {d.doc_id: d for d in load_documents(Settings(_env_file=None).documents_file)}
    store.save_documents(connection, list(documents.values()))
    exact, close = np.eye(384, dtype=np.float32)[[0]], np.full((1, 384), 0.05, dtype=np.float32)
    old = Chunk("old", REPLACED, 8, "Loans", "Crop insurance is compulsory with a bank loan.")
    new = Chunk("new", CURRENT, 14, "Loans", "Insurance is optional for farmers with a loan.")
    store.replace_chunks(connection, documents[REPLACED], [old], exact)
    store.replace_chunks(connection, documents[CURRENT], [new], close)
    return connection


@pytest.mark.parametrize("method", ["vectors", "words", "both"])
def test_replaced_documents_never_appear(filled: psycopg.Connection, method: str) -> None:
    result = search(filled, FakeEmbedder(), QUESTION, method)
    assert [passage.chunk_id for passage in result.passages] == ["new"]


def test_a_natural_question_matches_without_sharing_every_word(filled: psycopg.Connection) -> None:
    assert store.search_by_words(filled, QUESTION, 5)
    every_word = filled.execute(
        """
        SELECT count(*) FROM chunks
        WHERE doc_id = %s AND search_text @@ websearch_to_tsquery('english', %s)
        """,
        (CURRENT, QUESTION),
    ).fetchone()
    assert every_word == (0,)


@pytest.mark.parametrize(
    "question", ["", "???", "the of and", "'; DROP TABLE chunks; --", "a | b & !("]
)
def test_odd_questions_are_treated_as_plain_text(filled: psycopg.Connection, question: str) -> None:
    store.search_by_words(filled, question, 5)
    assert filled.execute("SELECT count(*) FROM chunks").fetchone() == (2,)


def test_a_passage_carries_what_a_citation_needs(filled: psycopg.Connection) -> None:
    passage = search(filled, FakeEmbedder(), QUESTION).passages[0]
    assert passage.page == 14
    assert "2023" in passage.title
    assert passage.source_url.startswith("https://")
