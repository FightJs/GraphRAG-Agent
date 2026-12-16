from __future__ import annotations

import pytest

from app.services import embedding_service


class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _FakeClient:
    def __init__(self, payload):
        self._payload = payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, *, headers, json):
        return _FakeResp(self._payload)


@pytest.mark.asyncio
async def test_embed_texts_rejects_blank_api_key(monkeypatch):
    def fail_if_called(**kwargs):
        raise AssertionError("should not issue HTTP call with blank api_key")

    monkeypatch.setattr(embedding_service.httpx, "AsyncClient", fail_if_called)
    with pytest.raises(ValueError, match="API Key"):
        await embedding_service.embed_texts("   ", ["hello"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"data": "invalid"},
        {"data": ["not-a-dict"]},
        {"data": [{"index": 0, "embedding": []}]},
        {"data": [{"index": 0}]},
        {"data": [{"index": 0, "embedding": [1.0, 2.0]}, {"index": 1, "embedding": [3.0]}]},
    ],
)
async def test_embed_texts_rejects_invalid_or_empty_vectors(monkeypatch, payload):
    monkeypatch.setattr(embedding_service.httpx, "AsyncClient", lambda **_: _FakeClient(payload))
    texts = ["a", "b"] if isinstance(payload, dict) and isinstance(payload.get("data"), list) and len(payload["data"]) == 2 else ["a"]
    with pytest.raises(ValueError):
        await embedding_service.embed_texts("sk-embed", texts)


@pytest.mark.asyncio
async def test_embed_texts_handles_none_index_and_sorts_int_index(monkeypatch):
    monkeypatch.setattr(
        embedding_service.httpx,
        "AsyncClient",
        lambda **_: _FakeClient({"data": [{"index": None, "embedding": [0.1, 0.2]}]}),
    )
    vecs = await embedding_service.embed_texts("sk-embed", ["a"])
    assert vecs == [[0.1, 0.2]]

    monkeypatch.setattr(
        embedding_service.httpx,
        "AsyncClient",
        lambda **_: _FakeClient(
            {
                "data": [
                    {"index": 1, "embedding": [2.0, 2.0]},
                    {"index": 0, "embedding": [1.0, 1.0]},
                ]
            }
        ),
    )
    vecs_sorted = await embedding_service.embed_texts("sk-embed", ["first", "second"])
    assert vecs_sorted == [[1.0, 1.0], [2.0, 2.0]]
