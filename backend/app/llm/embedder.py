"""Turning text into numbers that stand for its meaning (embeddings).

Texts with similar meanings get similar numbers, so they can be compared. The model is small
and runs on this machine: it's downloaded once, and after that it's free and works offline
(docs/project/decisions/0013-handbook-search.md).
"""

from collections.abc import Sequence
from functools import cache
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import numpy as np
    from model2vec import StaticModel

EMBEDDING_MODEL = "minishlab/potion-base-8M"
# One exact version, so the files can't change under us.
EMBEDDING_REVISION = "bf8b056651a2c21b8d2565580b8569da283cab23"


class Embedder(Protocol):
    """Turns texts into embeddings."""

    def embed(self, texts: Sequence[str]) -> "np.ndarray":
        """One row of numbers per text, each row of length 1, so rows compare fairly."""
        ...


class LocalEmbedder:
    """An `Embedder` that runs on this machine. The model loads on first use."""

    def embed(self, texts: Sequence[str]) -> "np.ndarray":
        """One row of numbers per text, each row of length 1."""
        return _model().encode(list(texts), normalize=True)


@cache
def _model() -> "StaticModel":
    # Imported here because they take over a second to load, and few games need them.
    from huggingface_hub import snapshot_download
    from model2vec import StaticModel

    # Given the name instead of a folder, the library would download the model on every start.
    folder = snapshot_download(
        EMBEDDING_MODEL, revision=EMBEDDING_REVISION, allow_patterns=["*.json", "*.safetensors"]
    )
    return StaticModel.from_pretrained(folder)
