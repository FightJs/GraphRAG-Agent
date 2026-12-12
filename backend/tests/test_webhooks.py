"""Webhook HMAC 签名一致性单测"""
import hashlib
import hmac
import json

import httpx

from app.services import webhook_service


async def test_webhook_send_signs_exact_transmitted_body_bytes(monkeypatch):
    captured: dict = {}
    secret = "whsec_test_123"
    payload = {
        "event": "index.completed",
        "timestamp": "2026-12-12T00:00:00Z",
        "data": {"doc_id": "doc-1", "filename": "中文文档.pdf", "kg_nodes": 12},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = request.content
        captured["headers"] = dict(request.headers)
        return httpx.Response(200, json={"ok": True})

    real_async_client = httpx.AsyncClient
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    await webhook_service._send("https://example.com/hook", payload, secret, "deliv-1")

    expected_sig = hmac.new(secret.encode("utf-8"), captured["body"], hashlib.sha256).hexdigest()
    assert captured["headers"]["x-graphrag-signature"] == f"sha256={expected_sig}"
    assert json.loads(captured["body"].decode("utf-8")) == payload
