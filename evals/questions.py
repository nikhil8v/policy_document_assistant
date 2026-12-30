"""The shape of a question file, and reading one."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

EVALS_DIR = Path(__file__).resolve().parent


class OlderVersion(BaseModel):
    """What a replaced document says instead."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    page: int
    quote: str


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    question: str
    kind: Literal[
        "plain_fact", "table", "condition", "everyday_wording", "older_version", "not_covered"
    ]
    # Only for questions the documents answer:
    doc_id: str | None = None
    page: int | None = None
    other_pages: list[int] = []
    quote: str | None = None
    required_facts: list[str] = []
    older_version: OlderVersion | None = None
    # Only for questions they do not answer:
    why_not_covered: str | None = None

    @property
    def answerable(self) -> bool:
        return self.kind != "not_covered"

    @model_validator(mode="after")
    def check_complete(self) -> "Question":
        if self.answerable and not (
            self.doc_id and self.page and self.quote and self.required_facts
        ):
            raise ValueError(f"{self.id} needs doc_id, page, quote and required_facts")
        if not self.answerable and not self.why_not_covered:
            raise ValueError(f"{self.id} needs why_not_covered")
        if (self.kind == "older_version") != (self.older_version is not None):
            raise ValueError(f"{self.id}: older_version and kind do not match")
        return self


def load_questions(name: str) -> list[Question]:
    """Load 'dev' or 'test' questions."""
    path = EVALS_DIR / f"{name}_questions.yaml"
    return [Question(**row) for row in yaml.safe_load(path.read_text(encoding="utf-8"))]
