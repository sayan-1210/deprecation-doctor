"""Embedding client interface, Gemini implementation, and deterministic offline fake."""

from __future__ import annotations

import hashlib
import math
import time
from collections.abc import Sequence
from typing import Protocol

import numpy as np

DEFAULT_EMBEDDING_DIM = 768


def l2_normalize(vector: Sequence[float] | np.ndarray) -> np.ndarray:
    """Convert a float sequence to an L2-normalized float32 NumPy vector."""
    arr = np.asarray(vector, dtype=np.float32)
    norm = float(np.linalg.norm(arr))
    if norm > 0.0 and math.isfinite(norm):
        arr = arr / norm
    return arr


def pack_vector(vector: Sequence[float]) -> bytes:
    """L2-normalize and serialize a vector to compact little-endian float32 bytes."""
    return np.ascontiguousarray(l2_normalize(vector), dtype="<f4").tobytes()


def unpack_vector(blob: bytes) -> np.ndarray:
    """Deserialize little-endian float32 bytes back into a 1D NumPy array."""
    return np.frombuffer(blob, dtype="<f4")


class Embedder(Protocol):
    """Protocol for text embedding providers so tests run without keys or network."""

    @property
    def model_name(self) -> str: ...

    @property
    def dim(self) -> int: ...

    def embed_texts(self, texts: list[str]) -> list[np.ndarray]: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class FakeEmbedder:
    """Deterministic bag-of-words hashed embedder for offline tests."""

    def __init__(self, dim: int = 64, model_name: str = "fake-hash-embedder") -> None:
        self._dim = dim
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dim(self) -> int:
        return self._dim

    def _embed_one(self, text: str) -> np.ndarray:
        vec = np.zeros(self._dim, dtype=np.float32)
        for token in text.lower().split():
            cleaned = token.strip("`.,:;()[]{}'\"")
            if not cleaned:
                continue
            digest = hashlib.sha256(cleaned.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "little") % self._dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
        return l2_normalize(vec)

    def embed_texts(self, texts: list[str]) -> list[np.ndarray]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed_one(text)


class GeminiEmbedder:
    """Gemini API embedding client using the official ``google-genai`` SDK."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-embedding-2",
        dim: int = DEFAULT_EMBEDDING_DIM,
        *,
        batch_size: int = 20,
        max_retries: int = 3,
    ) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required for GeminiEmbedder.")
        from google import genai
        from google.genai import types

        self._client = genai.Client(api_key=api_key)
        self._types = types
        self._model_name = model_name
        self._dim = dim
        self._batch_size = batch_size
        self._max_retries = max_retries

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dim(self) -> int:
        return self._dim

    def _call_with_retry(self, contents: list[str], task_type: str) -> list[np.ndarray]:
        config = self._types.EmbedContentConfig(
            output_dimensionality=self._dim,
            task_type=task_type,
        )
        # gemini-embedding-2 treats a bare list[str] as one combined input; wrap each item
        # in Content so batch calls return one embedding vector per text.
        wrapped = [
            self._types.Content(parts=[self._types.Part.from_text(text=item)]) for item in contents
        ]
        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.models.embed_content(
                    model=self._model_name,
                    contents=wrapped,
                    config=config,
                )
                raw_embeddings = response.embeddings or []
                vectors = [l2_normalize(emb.values or []) for emb in raw_embeddings]
                if len(vectors) != len(contents):
                    raise ValueError(
                        f"Expected {len(contents)} embeddings, received {len(vectors)}"
                    )
                return vectors
            except Exception as exc:
                last_exc = exc
                if attempt >= self._max_retries:
                    break
                delay = min(16.0, 1.5 * (2**attempt))
                time.sleep(delay)
        raise RuntimeError(f"Gemini embedding call failed after retries: {last_exc}") from last_exc

    def embed_texts(self, texts: list[str]) -> list[np.ndarray]:
        if not texts:
            return []
        results: list[np.ndarray] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            results.extend(self._call_with_retry(batch, task_type="RETRIEVAL_DOCUMENT"))
        return results

    def embed_query(self, text: str) -> np.ndarray:
        return self._call_with_retry([text], task_type="RETRIEVAL_QUERY")[0]
