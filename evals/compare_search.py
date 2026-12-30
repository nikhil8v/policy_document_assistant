"""Compare search methods on the development questions. Never run on the test questions."""

import re

from evals.questions import Question, load_questions
from policy_assistant import store
from policy_assistant.embed import Embedder
from policy_assistant.search import TOP_K, Method, search
from policy_assistant.settings import Settings


def hit_position(question: Question, passages: list[store.Passage]) -> int | None:
    """Where the first passage from a right page is, counting from 1."""
    right_pages = {question.page, *question.other_pages}
    for position, passage in enumerate(passages, start=1):
        if passage.doc_id == question.doc_id and passage.page in right_pages:
            return position
    return None


def has_quote(question: Question, passages: list[store.Passage]) -> bool:
    """A stricter check: is the exact supporting quote in one of the passages?"""
    quote = re.sub(r"\s+", "", question.quote)
    return any(
        passage.doc_id == question.doc_id and quote in re.sub(r"\s+", "", passage.text)
        for passage in passages
    )


def main() -> None:
    settings = Settings()
    embedder = Embedder(settings.embedding_model, settings.model_cache_dir)
    questions = load_questions("dev")
    methods: list[Method] = ["vectors", "words", "both"]
    pages_found = dict.fromkeys(methods, 0)
    quotes_found = dict.fromkeys(methods, 0)
    answerable = [question for question in questions if question.answerable]

    with store.connect(settings.database_url) as connection:
        print(f"Position of the right page in the top {TOP_K} (- means missed)")
        for question in questions:
            columns = []
            similarity = 0.0
            for method in methods:
                result = search(connection, embedder, question.question, method)
                similarity = result.best_similarity
                if question.answerable:
                    position = hit_position(question, result.passages)
                    pages_found[method] += position is not None
                    quotes_found[method] += has_quote(question, result.passages)
                    columns.append(f"{method} {position or '-'}")
            print(
                f"{question.id}  similarity {similarity:.3f}  {'  '.join(columns):32}"
                f"{question.question}"
            )
    for method in methods:
        print(
            f"{method}: right page {pages_found[method]} of {len(answerable)}, "
            f"exact quote {quotes_found[method]} of {len(answerable)}"
        )


if __name__ == "__main__":
    main()
