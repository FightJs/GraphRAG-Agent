"""Unit tests for llm_client defensive handling of empty choices and null delta/content."""
from __future__ import annotations

import httpx
import pytest

from app.services import llm_client


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return self._payload


class _FakeStreamResponse:
    def __init__(self, lines: list[str]):
        self._lines = lines

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def raise_for_status(self) -> None:
        return None

    async def aiter_lines(self):
        for line in self._lines:
            yield line


def _patch_client(monkeypatch, *, post_payload=None, stream_lines=None):
    class _FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, *args, **kwargs):
            return _FakeResponse(post_payload)

        def stream(self, *args, **kwargs):
            return _FakeStreamResponse(stream_lines or [])

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)


async def test_chat_complete_rejects_empty_choices(monkeypatch):
    _patch_client(monkeypatch, post_payload={"choices": [], "usage": {}})
    with pytest.raises(ValueError, match="choices"):
        await llm_client.chat_complete("k", [{"role": "user", "content": "hi"}])


async def test_chat_complete_normalizes_null_content(monkeypatch):
    _patch_client(
        monkeypatch,
        post_payload={
            "choices": [{"message": {"content": None}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 0},
        },
    )
    content, usage = await llm_client.chat_complete("k", [{"role": "user", "content": "hi"}])
    assert content == ""
    assert usage == {"input_tokens": 3, "output_tokens": 0}


async def test_chat_stream_skips_empty_choices_and_null_delta(monkeypatch):
    lines = [
        'data: {"choices": [{"delta": null}]}',
        'data: {"choices": [{"delta": {"content": "hello "}}]}',
        'data: {"choices": [{"delta": {"content": "world"}}]}',
        'data: {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 2}}',
        "data: [DONE]",
    ]
    _patch_client(monkeypatch, stream_lines=lines)
    events = [ev async for ev in llm_client.chat_stream("k", [{"role": "user", "content": "hi"}])]
    deltas = [ev["delta"] for ev in events if "delta" in ev]
    assert deltas == ["hello ", "world"]
    assert events[-1] == {"done": True, "usage": {"input_tokens": 11, "output_tokens": 2}}
