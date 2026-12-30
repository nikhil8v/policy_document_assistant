"""All database access."""

from pathlib import Path

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from policy_assistant.chunk import Chunk
from policy_assistant.documents import Document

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
