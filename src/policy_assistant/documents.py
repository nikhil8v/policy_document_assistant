"""The list of source documents, and downloading them safely."""

import hashlib
import ssl
from datetime import date
from pathlib import Path

import certifi
import httpx
import yaml
from pydantic import BaseModel, ConfigDict


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    title: str
    publisher: str
    source_url: str
    downloaded_on: date
    sha256: str
    effective_date: date
    reuse_terms: str
    terms_url: str
    may_copy: bool
    replaced_by: str | None


class DocumentError(Exception):
    """A source PDF is missing or is not the version we checked."""


def load_documents(path: Path) -> list[Document]:
    rows = yaml.safe_load(path.read_text(encoding="utf-8"))
    documents = [Document(**row) for row in rows]
    ids = {document.doc_id for document in documents}
    if len(ids) != len(documents):
        raise ValueError("documents.yaml repeats a doc_id")
    for document in documents:
        if document.replaced_by and document.replaced_by not in ids:
            raise ValueError(f"{document.doc_id} is replaced by an unknown document")
    return documents


def pdf_path(document: Document, pdf_dir: Path) -> Path:
    return pdf_dir / f"{document.doc_id}.pdf"


def check_pdf(document: Document, pdf_dir: Path) -> Path:
    """Return the PDF's path, but only if it is exactly the file we checked.

    A publisher can change a file without changing its address. Page numbers and test
    questions would then be wrong, so a changed file is an error.
    """
    path = pdf_path(document, pdf_dir)
    if not path.exists():
        raise DocumentError(f"{path.name} is missing. Run: make setup")
    if hashlib.sha256(path.read_bytes()).hexdigest() != document.sha256:
        raise DocumentError(
            f"{path.name} is not the file that was checked. The publisher may have changed it: "
            f"{document.source_url}"
        )
    return path


def https_context(certs_dir: Path) -> ssl.SSLContext:
    """Check certificates as usual, with the ones that a publisher's server forgets to send.

    jansuraksha.gov.in leaves out the certificate that links it to a trusted root. Browsers
    find it themselves, but Python does not. Adding it trusts nobody new: it is only
    accepted because a root that is already trusted signed it.
    """
    context = ssl.create_default_context(cafile=certifi.where())
    for path in sorted(certs_dir.glob("*.pem")):
        context.load_verify_locations(path)
    return context


def download_pdf(document: Document, pdf_dir: Path, client: httpx.Client) -> str:
    """Download one PDF unless a correct copy is already there. Returns what happened."""
    path = pdf_path(document, pdf_dir)
    if path.exists():
        check_pdf(document, pdf_dir)
        return "already there"
    try:
        response = client.get(document.source_url)
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise DocumentError(
            f"Could not download {document.doc_id} ({type(error).__name__}). Open "
            f"{document.source_url} in a browser and save it as {path}"
        ) from error
    if hashlib.sha256(response.content).hexdigest() != document.sha256:
        raise DocumentError(
            f"{document.source_url} no longer serves the file that was checked. Nothing was saved."
        )
    pdf_dir.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    return "downloaded"
