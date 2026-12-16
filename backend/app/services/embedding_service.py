"""OpenRouter embedding client — SPEC-VECTOR Stage4/query vectorization."""
from __future__ import annotations

import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# qwen3-embedding-8b outputs 4096-dim vectors
DEFAULT_DIM = 4096


def embedding_available(api_key: str | None) -> bool:
    return bool(api_key)


async def embed_texts(api_key: str, texts: list[str], model: str | None = None) -> list[list[float]]:
    """Embed a batch of texts. Returns one vector per input text."""
    if not texts:
        return []
    if not api_key or not api_key.strip():
        raise ValueError("缺少 Embedding API Key")
    payload = {
        "model": model or settings.OPENROUTER_EMBEDDING_MODEL,
        "input": texts,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{settings.OPENROUTER_BASE_URL}/embeddings",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("embedding response must be a JSON object")
    raw_items = data.get("data")
    if not isinstance(raw_items, list):
        raise ValueError("embedding response missing data list")
    for item in raw_items:
        if not isinstance(item, dict):
            raise ValueError("embedding item must be a JSON object")

    ordered_pairs = sorted(
        enumerate(raw_items),
        key=lambda pair: (
            pair[1].get("index")
            if isinstance(pair[1].get("index"), int) and not isinstance(pair[1].get("index"), bool)
            else pair[0]
        ),
    )
    items = [item for _, item in ordered_pairs]
    if len(items) != len(texts):
        raise ValueError(f"embedding count mismatch: got {len(items)} for {len(texts)} texts")

    vectors: list[list[float]] = []
    expected_dim: int | None = None
    for item in items:
        vec = item.get("embedding")
        if not isinstance(vec, list) or not vec:
            raise ValueError("embedding vector is missing or empty")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vec):
            raise ValueError("embedding vector must contain numeric values")
        if expected_dim is None:
            expected_dim = len(vec)
        elif len(vec) != expected_dim:
            raise ValueError(f"embedding dimension mismatch: expected {expected_dim}, got {len(vec)}")
        vectors.append([float(v) for v in vec])
    return vectors


async def embed_query(api_key: str, text: str, model: str | None = None) -> list[float]:
    vecs = await embed_texts(api_key, [text], model=model)
    return vecs[0]
