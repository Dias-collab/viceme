"""
Text embedding module.

Primary path: sentence-transformers all-MiniLM-L6-v2 (384-dim neural embeddings).
Fallback path: SHA-256 bag-of-words (64-dim) when sentence-transformers is not installed.

The model is loaded once at first call and cached for the process lifetime.
Both paths produce L2-normalised vectors compatible with ChromaDB cosine space.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer as _ST

TOKEN_RE = re.compile(r"[a-zA-Z0-9_]+")

_model: "_ST | None" = None
_neural_ready: bool | None = None  # None = not yet probed


def _load_model() -> "_ST | None":
    global _model, _neural_ready
    if _neural_ready is not None:
        return _model
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore[import]
        _model = SentenceTransformer("all-MiniLM-L6-v2")
        _neural_ready = True
    except Exception:
        _model = None
        _neural_ready = False
    return _model


def embedding_dim() -> int:
    """Return the active embedding dimension (384 neural, 64 hash fallback)."""
    model = _load_model()
    return 384 if model is not None else 64


def is_neural() -> bool:
    """True when sentence-transformers is available and the model is loaded."""
    return _load_model() is not None


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def embed_text(text: str) -> list[float]:
    """Return a normalised embedding vector for *text*.

    Uses all-MiniLM-L6-v2 when sentence-transformers is installed,
    otherwise falls back to the 64-dimensional hash embedding.
    """
    model = _load_model()
    if model is not None:
        vec = model.encode(text, normalize_embeddings=True)
        return vec.tolist()
    return _hash_embed(text)


def _hash_embed(text: str) -> list[float]:
    dims = 64
    vector = [0.0] * dims
    for token in tokenize(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:2], "big") % dims
        vector[index] += 1.0
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0:
        return vector
    return [v / norm for v in vector]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right:
        return 0.0
    return sum(a * b for a, b in zip(left, right))
