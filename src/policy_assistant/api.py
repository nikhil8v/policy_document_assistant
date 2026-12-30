"""The web service. It checks input, calls answer.py and returns JSON."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StringConstraints

from policy_assistant import store
from policy_assistant.answer import Status, answer_and_log, explain
from policy_assistant.embed import Embedder
from policy_assistant.model import AnswerModel, OutdatedRecordingError, choose_model
from policy_assistant.settings import Settings


class AskRequest(BaseModel):
    # Spaces at the ends are removed first, so a question of only spaces is too short.
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class CitationOut(BaseModel):
    title: str
    page: int
    quote: str
    source_url: str


class PassageOut(BaseModel):
    title: str
    page: int
    text: str
    source_url: str


class AskResponse(BaseModel):
    status: Status
    answer: str
    citations: list[CitationOut]
    message: str  # why there is no answer, in plain words
    recorded: bool
    documents_searched: list[str]
    passages: list[PassageOut]  # only filled when the model could not be reached


class DocumentOut(BaseModel):
    title: str
    publisher: str
    effective_date: date
    source_url: str
    replaced_by: str | None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    answers: Literal["live", "recorded"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load the embedding model once, because loading it takes seconds."""
    settings = Settings()
    app.state.settings = settings
    app.state.embedder = Embedder(settings.embedding_model, settings.model_cache_dir)
    app.state.model = choose_model(settings)
    yield


app = FastAPI(title="Policy document assistant", lifespan=lifespan)


def get_connection(request: Request) -> Iterator[psycopg.Connection]:
    with store.connect(request.app.state.settings.database_url) as connection:
        yield connection


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


def get_model(request: Request) -> AnswerModel:
    return request.app.state.model


Connection = Annotated[psycopg.Connection, Depends(get_connection)]


# These are plain functions, not async ones, because they wait for the database and the
# model. FastAPI runs plain functions in threads, so one slow answer does not block others.
@app.post("/ask")
def ask(
    body: AskRequest,
    connection: Connection,
    embedder: Annotated[Embedder, Depends(get_embedder)],
    model: Annotated[AnswerModel, Depends(get_model)],
) -> AskResponse:
    titles = store.current_titles(connection)
    if not titles:
        raise NoDocumentsError
    result = answer_and_log(connection, embedder, model, body.question)
    return AskResponse(
        status=result.status,
        answer=result.answer,
        citations=[
            CitationOut(title=c.title, page=c.page, quote=c.quote, source_url=c.source_url)
            for c in result.citations
        ],
        message=explain(result),
        recorded=result.recorded,
        documents_searched=titles,
        passages=[
            PassageOut(title=p.title, page=p.page, text=p.text, source_url=p.page_url)
            for p in result.passages
            if result.status == "unavailable"
        ],
    )


@app.get("/documents")
def documents(connection: Connection) -> list[DocumentOut]:
    return [DocumentOut(**row) for row in store.list_documents(connection)]


@app.get("/health")
def health(
    connection: Connection, model: Annotated[AnswerModel, Depends(get_model)]
) -> HealthResponse:
    connection.execute("SELECT 1")
    return HealthResponse(status="ok", answers="recorded" if model.recorded else "live")


class NoDocumentsError(Exception):
    """Nothing has been stored yet, so every question would look uncovered."""


@app.exception_handler(NoDocumentsError)
def no_documents(request: Request, error: NoDocumentsError) -> JSONResponse:
    return JSONResponse({"detail": "No documents are stored yet. Run: make ingest"}, 503)


@app.exception_handler(psycopg.OperationalError)
def no_database(request: Request, error: psycopg.OperationalError) -> JSONResponse:
    # The original error can contain the database address, so it is not shown.
    return JSONResponse({"detail": "The database is not available. Run: make db"}, 503)


@app.exception_handler(OutdatedRecordingError)
def outdated_recording(request: Request, error: OutdatedRecordingError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 503)
