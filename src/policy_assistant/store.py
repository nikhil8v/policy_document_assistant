"""All database access."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from policy_assistant.chunk import Chunk
from policy_assistant.documents import Document


@dataclass(frozen=True)
class Passage:
    """A stored chunk with the details needed to cite it."""

    chunk_id: str
    doc_id: str
    title: str
    source_url: str
    page: int
    heading: str
    text: str

    @property
    def page_url(self) -> str:
        """The link opens the PDF at this page."""
        return f"{self.source_url}#page={self.page}"


SCHEMA_FILE = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"


def connect(database_url: str) -> psycopg.Connection:
    """Open a connection, creating the tables if they are not there yet."""
    connection = psycopg.connect(database_url, connect_timeout=5)
    with connection.transaction():
        # Stops two processes from creating the tables at the same moment.
        connection.execute("SELECT pg_advisory_xact_lock(1)")
        connection.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    register_vector(connection)
    return connection


def save_documents(connection: psycopg.Connection, documents: list[Document]) -> None:
    """Add or update every document, and remove ones no longer in the list."""
    for document in documents:
        connection.execute(
            """
            INSERT INTO documents
                (doc_id, title, publisher, source_url, sha256, effective_date, replaced_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (doc_id) DO UPDATE SET
                title = EXCLUDED.title,
                publisher = EXCLUDED.publisher,
                source_url = EXCLUDED.source_url,
                sha256 = EXCLUDED.sha256,
                effective_date = EXCLUDED.effective_date,
                replaced_by = EXCLUDED.replaced_by
            """,
            (
                document.doc_id,
                document.title,
                document.publisher,
                document.source_url,
                document.sha256,
                document.effective_date,
                document.replaced_by,
            ),
        )
    connection.execute(
        "DELETE FROM documents WHERE doc_id <> ALL(%s)", ([d.doc_id for d in documents],)
    )


def replace_chunks(
    connection: psycopg.Connection,
    document: Document,
    chunks: list[Chunk],
    embeddings: np.ndarray,
) -> None:
    """Swap a document's chunks for new ones, so a second run cannot create duplicates."""
    connection.execute("DELETE FROM chunks WHERE doc_id = %s", (document.doc_id,))
    with connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO chunks (chunk_id, doc_id, page, heading, text, embedding, search_text)
            VALUES (%s, %s, %s, %s, %s, %s, to_tsvector('english', %s))
            """,
            [
                (
                    chunk.chunk_id,
                    chunk.doc_id,
                    chunk.page,
                    chunk.heading,
                    chunk.text,
                    embedding,
                    f"{document.title} {chunk.heading} {chunk.text}",
                )
                for chunk, embedding in zip(chunks, embeddings, strict=True)
            ],
        )


def load_chunks(connection: psycopg.Connection) -> list[Chunk]:
    rows = connection.execute(
        "SELECT chunk_id, doc_id, page, heading, text FROM chunks ORDER BY chunk_id"
    ).fetchall()
    return [Chunk(*row) for row in rows]


def search_by_vector(
    connection: psycopg.Connection, question_embedding: np.ndarray, limit: int
) -> list[tuple[str, float]]:
    """Find current passages with the closest meaning. Returns (chunk_id, similarity).

    This compares the question with every passage. That is exact, and fast for a few
    thousand rows. An approximate index would only add setup and a chance of missing the best one.
    """
    return connection.execute(
        """
        SELECT chunk_id, 1 - (embedding <=> %(embedding)s) AS similarity
        FROM chunks JOIN documents USING (doc_id)
        WHERE documents.replaced_by IS NULL
        ORDER BY embedding <=> %(embedding)s, chunk_id
        LIMIT %(limit)s
        """,
        {"embedding": question_embedding, "limit": limit},
    ).fetchall()


def search_by_words(
    connection: psycopg.Connection, question: str, limit: int
) -> list[tuple[str, float]]:
    """Find current passages that share words with the question. Returns (chunk_id, rank).

    The question's word stems are joined with OR. Postgres's websearch_to_tsquery would
    need every word to be in one passage, which a natural question almost never matches.
    The 1 in ts_rank adjusts for length, so long passages do not win just by being long.
    """
    return connection.execute(
        """
        WITH words AS (
            SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS query
            FROM unnest(to_tsvector('english', %(question)s))
        )
        SELECT chunk_id, ts_rank(search_text, query, 1) AS rank
        FROM chunks JOIN documents USING (doc_id) CROSS JOIN words
        WHERE documents.replaced_by IS NULL AND search_text @@ query
        ORDER BY rank DESC, chunk_id
        LIMIT %(limit)s
        """,
        {"question": question, "limit": limit},
    ).fetchall()


def load_passages(connection: psycopg.Connection, chunk_ids: list[str]) -> list[Passage]:
    """Load passages with their source details, in the order asked for."""
    rows = connection.execute(
        """
        SELECT chunk_id, doc_id, title, source_url, page, heading, text
        FROM chunks JOIN documents USING (doc_id)
        WHERE chunk_id = ANY(%s)
        """,
        (chunk_ids,),
    ).fetchall()
    passages = {row[0]: Passage(*row) for row in rows}
    return [passages[chunk_id] for chunk_id in chunk_ids]


def count_chunks(connection: psycopg.Connection) -> list[tuple[str, int]]:
    return connection.execute(
        """
        SELECT documents.doc_id, count(chunks.chunk_id)
        FROM documents LEFT JOIN chunks USING (doc_id)
        GROUP BY documents.doc_id ORDER BY documents.doc_id
        """
    ).fetchall()


def fingerprint(connection: psycopg.Connection) -> str:
    """One value that changes if any stored passage changes."""
    row = connection.execute(
        """
        SELECT coalesce(md5(string_agg(
            chunk_id || page || heading || text || embedding::text || search_text::text,
            '|' ORDER BY chunk_id)), 'empty')
        FROM chunks
        """
    ).fetchone()
    return row[0]


def current_titles(connection: psycopg.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT title FROM documents WHERE replaced_by IS NULL ORDER BY title"
    ).fetchall()
    return [title for (title,) in rows]


def list_documents(connection: psycopg.Connection) -> list[dict[str, Any]]:
    """Every document, with the current ones first."""
    with connection.cursor(row_factory=dict_row) as cursor:
        return cursor.execute(
            """
            SELECT title, publisher, effective_date, source_url, replaced_by
            FROM documents ORDER BY replaced_by IS NOT NULL, title
            """
        ).fetchall()


def log_question(
    connection: psycopg.Connection,
    *,
    status: str,
    refusal_reason: str | None,
    chunk_ids: list[str],
    model: str | None,
    input_tokens: int,
    output_tokens: int,
    search_ms: int,
    model_ms: int,
) -> UUID:
    """Record how a request went. The question is left out: it may hold personal details."""
    request_id = uuid4()
    connection.execute(
        """
        INSERT INTO question_log (request_id, status, refusal_reason, chunk_ids, model,
                                  input_tokens, output_tokens, search_ms, model_ms)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            request_id,
            status,
            refusal_reason,
            chunk_ids,
            model,
            input_tokens,
            output_tokens,
            search_ms,
            model_ms,
        ),
    )
    return request_id
