from pathlib import Path

import numpy as np
import pytest

from policy_assistant.embed import QUESTION_INSTRUCTION, Embedder


class FakeModel:
    """Records what it was asked to embed."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def embed(self, texts: list[str], batch_size: int = 1) -> list[np.ndarray]:
        self.seen += texts
        return [np.ones(3) for _ in texts]


@pytest.fixture
def fake_model(monkeypatch: pytest.MonkeyPatch) -> FakeModel:
    model = FakeModel()
    monkeypatch.setattr("policy_assistant.embed.TextEmbedding", lambda *args, **kwargs: model)
    return model


def test_only_questions_get_the_instruction(fake_model: FakeModel, tmp_path: Path) -> None:
    embedder = Embedder("model-a", tmp_path)
    embedder.embed_passages(["passage"])
    embedder.embed_question("question")
    assert fake_model.seen == ["passage", QUESTION_INSTRUCTION + "question"]


def test_saved_vectors_are_reused_only_for_the_same_text_and_model(
    fake_model: FakeModel, tmp_path: Path
) -> None:
    embedder = Embedder("model-a", tmp_path)
    embedder.embed_document("doc", ["one"], tmp_path)
    embedder.embed_document("doc", ["one"], tmp_path)
    assert fake_model.seen == ["one"]
    embedder.embed_document("doc", ["two"], tmp_path)
    Embedder("model-b", tmp_path).embed_document("doc", ["one"], tmp_path)
    assert fake_model.seen == ["one", "two", "one"]
