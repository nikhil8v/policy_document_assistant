"""Check a model's citations in code. The model's word is never enough."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from policy_assistant.store import Passage

# Shorter quotes, such as "the", appear almost anywhere and prove nothing.
MIN_QUOTE_LENGTH = 8


class ModelCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    quote: str


class ModelAnswer(BaseModel):
    """The structure the model must return.

    The model writes the fields in this order. Citations come first so that it looks for
    evidence before it decides whether the question is covered.
    """

    model_config = ConfigDict(extra="forbid")

    citations: list[ModelCitation]
    answer: str
    status: Literal["answered", "not_covered"]


def find_problems(answer: ModelAnswer, passages: list[Passage]) -> list[str]:
    """Return what is wrong with an answer. An empty list means every citation is real."""
    if answer.status == "not_covered":
        return []
    problems = []
    if not answer.answer.strip():
        problems.append("The answer is empty.")
    if not answer.citations:
        problems.append("There are no citations.")
    texts = {passage.chunk_id: comparable(passage.text) for passage in passages}
    for citation in answer.citations:
        quote = comparable(citation.quote)
        if citation.chunk_id not in texts:
            problems.append(f"{citation.chunk_id!r} is not one of the passages.")
        elif len(quote) < MIN_QUOTE_LENGTH:
            problems.append(f"The quote {citation.quote!r} is too short to prove anything.")
        elif quote not in texts[citation.chunk_id]:
            problems.append(f"The quote {citation.quote!r} is not in {citation.chunk_id}.")
    return problems


def comparable(text: str) -> str:
    """Ignore spacing, and treat curly and straight quotation marks as the same."""
    straight = text.translate(str.maketrans("‘’“”", "''\"\""))
    return re.sub(r"\s+", "", straight)
