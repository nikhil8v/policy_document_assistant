import numpy as np
import psycopg
import pytest

from policy_assistant import store
from policy_assistant.chunk import Chunk
from policy_assistant.documents import Document, load_documents
from policy_assistant.settings import Settings


@pytest.fixture
def documents() -> list[Document]:
    return load_documents(Settings(_env_file=None).documents_file)


def make_chunks(doc_id: str, count: int) -> list[Chunk]:
    return [Chunk(f"{doc_id}-p1-c{n}", doc_id, 1, "Heading", f"Text {n}") for n in range(count)]


def make_embeddings(count: int) -> np.ndarray:
    return np.eye(384, dtype=np.float32)[:count]


def test_saving_twice_leaves_the_same_rows(
    connection: psycopg.Connection, documents: list[Document]
) -> None:
    results = []
    for _ in range(2):
        store.save_documents(connection, documents)
        chunks = make_chunks(documents[0].doc_id, 3)
        store.replace_chunks(connection, documents[0], chunks, make_embeddings(3))
        results.append((store.count_chunks(connection), store.fingerprint(connection)))
    assert results[0] == results[1]
    assert dict(results[0][0])[documents[0].doc_id] == 3


def test_chunks_that_no_longer_exist_are_removed(
    connection: psycopg.Connection, documents: list[Document]
) -> None:
    document = documents[0]
    store.save_documents(connection, documents)
    store.replace_chunks(connection, document, make_chunks(document.doc_id, 3), make_embeddings(3))
    store.replace_chunks(connection, document, make_chunks(document.doc_id, 1), make_embeddings(1))
    assert dict(store.count_chunks(connection))[document.doc_id] == 1


def test_a_document_dropped_from_the_list_is_removed_with_its_chunks(
    connection: psycopg.Connection, documents: list[Document]
) -> None:
    dropped = documents[0]
    store.save_documents(connection, documents)
    store.replace_chunks(connection, dropped, make_chunks(dropped.doc_id, 2), make_embeddings(2))
    store.save_documents(connection, documents[1:])
    assert dropped.doc_id not in dict(store.count_chunks(connection))


def test_an_unknown_replacement_is_rejected(
    connection: psycopg.Connection, documents: list[Document]
) -> None:
    wrong = documents[0].model_copy(update={"replaced_by": "no-such-document"})
    store.save_documents(connection, [wrong])
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        connection.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_the_log_has_no_place_for_the_question(connection: psycopg.Connection) -> None:
    store.log_question(
        connection,
        status="refused",
        refusal_reason="not_covered",
        chunk_ids=["a", "b"],
        model="test-model",
        input_tokens=10,
        output_tokens=2,
        search_ms=5,
        model_ms=900,
    )
    row = connection.execute("SELECT status, chunk_ids, model_ms FROM question_log").fetchone()
    assert row == ("refused", ["a", "b"], 900)
    columns = connection.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'question_log'"
    ).fetchall()
    assert not any("question" in name or "text" in name for (name,) in columns)


def test_documents_are_listed_with_current_ones_first(
    connection: psycopg.Connection, documents: list[Document]
) -> None:
    store.save_documents(connection, documents)
    replaced = [row["replaced_by"] is not None for row in store.list_documents(connection)]
    assert len(replaced) == len(documents)
    assert replaced == sorted(replaced)
