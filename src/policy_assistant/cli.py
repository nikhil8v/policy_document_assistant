"""Commands run from the terminal. The Makefile calls these."""

import argparse
import sys

import httpx
import psycopg

from policy_assistant.documents import DocumentError, download_pdf, load_documents
from policy_assistant.embed import Embedder
from policy_assistant.ingest import ingest
from policy_assistant.settings import Settings


def setup(settings: Settings) -> None:
    """Download the PDFs and the embedding model."""
    failures = []
    headers = {"User-Agent": "policy-document-assistant/0.1"}
    with httpx.Client(timeout=90, follow_redirects=True, headers=headers) as client:
        for document in load_documents(settings.documents_file):
            try:
                print(f"{document.doc_id}: {download_pdf(document, settings.pdf_dir, client)}")
            except DocumentError as error:
                failures.append(str(error))
    if failures:
        raise DocumentError("\n".join(failures))
    Embedder(settings.embedding_model, settings.model_cache_dir)
    print("Embedding model ready")


def main() -> int:
    parser = argparse.ArgumentParser(prog="policy-assistant")
    parser.add_argument("command", choices=["setup", "ingest"])
    command = parser.parse_args().command
    settings = Settings()
    try:
        if command == "setup":
            setup(settings)
        elif command == "ingest":
            ingest(settings)
    except DocumentError as error:
        print(error, file=sys.stderr)
        return 1
    except psycopg.OperationalError:
        print("Cannot reach the database. Start it with: make db", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
