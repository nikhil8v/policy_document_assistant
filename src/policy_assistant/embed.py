"""Turn text into vectors with a small model that runs on this computer."""

import hashlib
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

# The model's authors advise adding this to questions, but not to passages.
# fastembed does not add it for us.
QUESTION_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class Embedder:
    def __init__(self, model_name: str, cache_dir: Path) -> None:
        self._model_name = model_name
        self._model = TextEmbedding(model_name, cache_dir=str(cache_dir))

    def embed_passages(self, texts: list[str]) -> np.ndarray:
        return np.array(list(self._model.embed(texts, batch_size=32)))

    def embed_document(self, doc_id: str, texts: list[str], saved_dir: Path) -> np.ndarray:
        """Embed a whole document, or reuse the saved vectors if nothing changed.

        The file name includes a hash of the model name and every passage, so a change to
        either one can never reuse old vectors.
        """
        digest = hashlib.sha256("\0".join([self._model_name, *texts]).encode()).hexdigest()
        path = saved_dir / f"{doc_id}-{digest[:16]}.npy"
        if path.exists():
            return np.load(path)
        embeddings = self.embed_passages(texts)
        saved_dir.mkdir(parents=True, exist_ok=True)
        np.save(path, embeddings)
        return embeddings

    def embed_question(self, question: str) -> np.ndarray:
        return next(iter(self._model.embed([QUESTION_INSTRUCTION + question])))

    def count_tokens(self, text: str) -> int:
        """Count tokens, stopping at the model's limit of 512."""
        return self._model.token_count(text)


def passage_input(title: str, heading: str, text: str) -> str:
    """The title says which scheme a passage is about, which its own text often does not."""
    return f"{title}\n{heading}\n{text}"
