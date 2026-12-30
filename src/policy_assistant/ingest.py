"""Prepare the documents: extract, split, embed and store."""

import time

import numpy as np

from policy_assistant import store
from policy_assistant.chunk import Chunk, chunk_pages
from policy_assistant.documents import check_pdf, load_documents
from policy_assistant.embed import Embedder, passage_input
from policy_assistant.extract import extract_pages
from policy_assistant.settings import Settings


def ingest(settings: Settings) -> None:
    documents = load_documents(settings.documents_file)
    paths = {d.doc_id: check_pdf(d, settings.pdf_dir) for d in documents}
    embedder = Embedder(settings.embedding_model, settings.model_cache_dir)

    prepared: list[tuple[list[Chunk], np.ndarray]] = []
    for document in documents:
        started = time.perf_counter()
        pages = extract_pages(paths[document.doc_id])
        chunks = chunk_pages(document.doc_id, pages, embedder.count_tokens)
        texts = [passage_input(document.title, chunk.heading, chunk.text) for chunk in chunks]
        embeddings = embedder.embed_document(document.doc_id, texts, settings.embeddings_dir)
        prepared.append((chunks, embeddings))
        seconds = time.perf_counter() - started
        print(
            f"{document.doc_id}: {len(pages)} pages, {len(chunks)} chunks, {seconds:.0f}s",
            flush=True,
        )

    # Everything is saved together, so a failure cannot leave half the documents updated.
    with store.connect(settings.database_url) as connection:
        store.save_documents(connection, documents)
        for document, (chunks, embeddings) in zip(documents, prepared, strict=True):
            store.replace_chunks(connection, document, chunks, embeddings)
        connection.commit()
        total = sum(count for _, count in store.count_chunks(connection))
        print(f"Stored {total} chunks. Content fingerprint: {store.fingerprint(connection)}")
