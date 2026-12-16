from __future__ import annotations

import pytest

from app.services import vlm_client


class _FakeResponse:
    def __init__(self, status_code: int = 200, payload=None, json_exc: Exception | None = None):
        self.status_code = status_code
        self._payload = payload
        self._json_exc = json_exc

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._payload


class _FakeClient:
    def __init__(self, response: _FakeResponse):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def post(self, url, *, headers, json):
        return self._response


@pytest.mark.asyncio
async def test_vision_chat_raises_vlm_error_on_invalid_json(monkeypatch):
    resp = _FakeResponse(json_exc=ValueError("bad json"))
    monkeypatch.setattr(vlm_client.httpx, "AsyncClient", lambda **_: _FakeClient(resp))

    with pytest.raises(vlm_client.VlmError, match="合法 JSON"):
        await vlm_client.vision_chat("sk-test", image_bytes=b"png", prompt="desc")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"choices": []},
        {"choices": [None]},
        {"choices": ["invalid"]},
    ],
)
async def test_vision_chat_raises_vlm_error_on_non_dict_response_or_choices(monkeypatch, payload):
    resp = _FakeResponse(payload=payload)
    monkeypatch.setattr(vlm_client.httpx, "AsyncClient", lambda **_: _FakeClient(resp))

    with pytest.raises(vlm_client.VlmError):
        await vlm_client.vision_chat("sk-test", image_bytes=b"png", prompt="desc")


@pytest.mark.asyncio
async def test_vision_chat_skips_null_content_parts(monkeypatch):
    resp = _FakeResponse(
        payload={
            "model": "qwen-vl",
            "choices": [
                {
                    "message": {
                        "content": [
                            None,
                            {"type": "text", "text": None},
                            {"type": "text", "text": "架构图"},
                            "说明",
                        ]
                    }
                }
            ],
        }
    )
    monkeypatch.setattr(vlm_client.httpx, "AsyncClient", lambda **_: _FakeClient(resp))

    content, used_model = await vlm_client.vision_chat("sk-test", image_bytes=b"png", prompt="desc")
    assert content == "架构图说明"
    assert used_model == "qwen-vl"
