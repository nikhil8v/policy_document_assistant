"""Find the passages most likely to answer a question."""

from dataclasses import dataclass
from typing import Literal

import psycopg

from policy_assistant import store
from policy_assistant.embed import Embedder

CANDIDATES = 20  # how many passages each search suggests
TOP_K = 5  # how many passages are kept for the answer
RRF_K = 60  # the usual value; larger means first place matters less

Method = Literal["vectors", "words", "both"]


@dataclass(frozen=True)
class SearchResult:
    passages: list[store.Passage]
    # Similarity of the closest passage by meaning, from 0 to 1. Used to refuse weak matches.
    best_similarity: float


def search(
    connection: psycopg.Connection,
    embedder: Embedder,
    question: str,
    method: Method = "both",
    top_k: int = TOP_K,
) -> SearchResult:
    by_vector = store.search_by_vector(connection, embedder.embed_question(question), CANDIDATES)
    by_words = store.search_by_words(connection, question, CANDIDATES)
    rankings = {
        "vectors": [by_vector],
        "words": [by_words],
        "both": [by_vector, by_words],
    }[method]
    merged = merge_rankings([[chunk_id for chunk_id, _ in ranking] for ranking in rankings])
    best_similarity = by_vector[0][1] if by_vector else 0.0
    return SearchResult(store.load_passages(connection, merged[:top_k]), best_similarity)


def merge_rankings(rankings: list[list[str]]) -> list[str]:
    """Merge ranked lists with reciprocal rank fusion.

    The two searches give scores on different scales, so only positions are used. A passage
    earns 1 / (60 + position) from each list, so one found by both searches rises.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (RRF_K + position)
    return sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
