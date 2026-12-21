"""Regression tests for llm_client api_key and malformed payload guards."""
import pytest

from app.services import llm_client


def test_llm_available_rejects_whitespace():
    assert llm_client.llm_available("") is False
    assert llm_client.llm_available("   \t\n  ") is False
    assert llm_client.llm_available(None) is False
    assert llm_client.llm_available("  sk-valid  ") is True


async def test_chat_complete_rejects_blank_key():
    with pytest.raises(ValueError, match="API Key"):
        await llm_client.chat_complete("   ", [{"role": "user", "content": "hi"}])


async def test_chat_complete_rejects_non_json_and_non_dict(monkeypatch):
    class BadJsonResponse:
        def raise_for_status(self):
            return None

        def json(self):
            raise ValueError("Expecting value")

    class NonDictResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return ["unexpected-list"]

    class FakeClient:
        def __init__(self, resp):
            self._resp = resp

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, *args, **kwargs):
            return self._resp

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **_: FakeClient(BadJsonResponse()))
    with pytest.raises(ValueError, match="非 JSON"):
        await llm_client.chat_complete("sk-key", [{"role": "user", "content": "hi"}])

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **_: FakeClient(NonDictResponse()))
    with pytest.raises(ValueError, match="响应格式无效"):
        await llm_client.chat_complete("sk-key", [{"role": "user", "content": "hi"}])


async def test_chat_complete_normalizes_none_and_list_content(monkeypatch):
    class NoneContentResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": None}}],
                "usage": None,
            }

    class ListContentResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [{"message": {"content": [{"text": "hello "}, None, {"text": "world"}]}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            }

    class FakeClient:
        def __init__(self, resp):
            self._resp = resp

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        async def post(self, *args, **kwargs):
            return self._resp

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **_: FakeClient(NoneContentResponse()))
    content, usage = await llm_client.chat_complete("sk-key", [{"role": "user", "content": "hi"}])
    assert content == ""
    assert usage == {"input_tokens": 0, "output_tokens": 0}

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **_: FakeClient(ListContentResponse()))
    content2, usage2 = await llm_client.chat_complete("sk-key", [{"role": "user", "content": "hi"}])
    assert content2 == "hello world"
    assert usage2 == {"input_tokens": 3, "output_tokens": 2}


async def test_chat_stream_guards_none_message_and_bad_sse_frames(monkeypatch):
    lines = [
        "data: {broken-json",
        "data: []",
        'data: {"choices": [null]}',
        'data: {"choices": [{"delta": {"content": null}}]}',
        'data: {"choices": [{"delta": {"content": "你好"}}]}',
        "data: [DONE]",
    ]

    class FakeStreamResp:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        def raise_for_status(self):
            return None

        async def aiter_lines(self):
            for ln in lines:
                yield ln

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        def stream(self, *args, **kwargs):
            return FakeStreamResp()

    monkeypatch.setattr(llm_client.httpx, "AsyncClient", lambda **_: FakeClient())

    events = [ev async for ev in llm_client.chat_stream("sk-key", [{"role": "user", "content": None}])]
    assert events[0] == {"delta": "你好"}
    assert events[1]["done"] is True
    assert events[1]["usage"]["output_tokens"] == 2
