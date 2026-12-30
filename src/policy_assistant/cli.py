"""Commands run from the terminal. The Makefile calls these."""

import argparse
import sys

import httpx
import psycopg

from policy_assistant import store
from policy_assistant.answer import answer_and_log, explain
from policy_assistant.documents import (
    DocumentError,
    download_pdf,
    https_context,
    load_documents,
)
from policy_assistant.embed import Embedder
from policy_assistant.ingest import ingest
from policy_assistant.model import choose_model
from policy_assistant.settings import Settings


def setup(settings: Settings) -> None:
    """Download the PDFs and the embedding model."""
    failures = []
    headers = {"User-Agent": "policy-document-assistant/0.1"}
    context = https_context(settings.certs_dir)
    with httpx.Client(timeout=90, follow_redirects=True, headers=headers, verify=context) as client:
        for document in load_documents(settings.documents_file):
            try:
                print(f"{document.doc_id}: {download_pdf(document, settings.pdf_dir, client)}")
            except DocumentError as error:
                failures.append(str(error))
    if failures:
        raise DocumentError("\n".join(failures))
    Embedder(settings.embedding_model, settings.model_cache_dir)
    print("Embedding model ready")


def ask(settings: Settings, question: str) -> None:
    """Answer one question in the terminal."""
    embedder = Embedder(settings.embedding_model, settings.model_cache_dir)
    with store.connect(settings.database_url) as connection:
        result = answer_and_log(connection, embedder, choose_model(settings), question)
        titles = store.current_titles(connection)

    if result.status == "answered":
        print(f"\n{result.answer}\n{'(recorded answer)' if result.recorded else ''}")
        for citation in result.citations:
            print(f'\n  "{citation.quote}"')
            print(f"  {citation.title}, page {citation.page}\n  {citation.source_url}")
        return
    print(f"\n{explain(result)}")
    if result.status == "refused":
        print("\nDocuments searched:")
        for title in titles:
            print(f"  - {title}")
    else:
        print("\nThese passages may help:")
        for passage in result.passages:
            print(f"\n  {passage.title}, page {passage.page}\n  {passage.text[:300]}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="policy-assistant")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="download the PDFs and the embedding model")
    commands.add_parser("ingest", help="extract, split, embed and store the documents")
    commands.add_parser("ask", help="answer one question").add_argument("question")
    arguments = parser.parse_args()
    command = arguments.command
    settings = Settings()
    # Windows terminals may not use UTF-8, which the rupee sign needs.
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        if command == "setup":
            setup(settings)
        elif command == "ingest":
            ingest(settings)
        elif command == "ask":
            ask(settings, arguments.question)
    except DocumentError as error:
        print(error, file=sys.stderr)
        return 1
    except psycopg.OperationalError:
        print("Cannot reach the database. Start it with: make db", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
