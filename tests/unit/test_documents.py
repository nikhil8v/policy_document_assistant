import hashlib
import ssl
from pathlib import Path

import httpx
import pytest

from policy_assistant.documents import (
    Document,
    DocumentError,
    check_pdf,
    download_pdf,
    https_context,
    load_documents,
)
from policy_assistant.settings import PROJECT_ROOT, Settings

GOOD_FILE = b"%PDF the file we checked"


@pytest.fixture
def document() -> Document:
    checked = load_documents(Settings(_env_file=None).documents_file)[0]
    return checked.model_copy(update={"sha256": hashlib.sha256(GOOD_FILE).hexdigest()})


def client_returning(status: int, content: bytes) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(status, content=content))
    )


def test_downloads_once_then_reuses_the_file(document: Document, tmp_path: Path) -> None:
    assert download_pdf(document, tmp_path, client_returning(200, GOOD_FILE)) == "downloaded"
    assert download_pdf(document, tmp_path, client_returning(500, b"")) == "already there"


def test_a_changed_file_is_not_saved(document: Document, tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="no longer serves"):
        download_pdf(document, tmp_path, client_returning(200, b"a different file"))
    assert list(tmp_path.iterdir()) == []


def test_a_blocked_download_says_how_to_fix_it(document: Document, tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="in a browser"):
        download_pdf(document, tmp_path, client_returning(503, b""))


def test_a_missing_file_says_what_to_run(document: Document, tmp_path: Path) -> None:
    with pytest.raises(DocumentError, match="make setup"):
        check_pdf(document, tmp_path)


def test_only_pdfs_we_may_copy_are_allowed_into_git() -> None:
    allowed = {
        line.removeprefix("!data/pdfs/").removesuffix(".pdf")
        for line in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.startswith("!data/pdfs/")
    }
    documents = load_documents(Settings(_env_file=None).documents_file)
    assert allowed == {document.doc_id for document in documents if document.may_copy}


def test_adding_a_certificate_does_not_turn_checks_off() -> None:
    context = https_context(Settings(_env_file=None).certs_dir)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname
    names = str([certificate["subject"] for certificate in context.get_ca_certs()])
    assert "GlobalSign GCC R3 EV TLS CA 2025" in names
