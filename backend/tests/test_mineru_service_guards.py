"""回归测试：mineru_service 接口响应结构校验、轮询超时边界与 page_count 清洗。"""
import json

import httpx
import pytest

from app.config import settings
from app.services import mineru_service


class _FakeResp:
    def __init__(self, status_code=200, json_data=None, json_exc=None, content=b"", text=""):
        self.status_code = status_code
        self._json_data = json_data
        self._json_exc = json_exc
        self.content = content
        self.text = text

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._json_data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("GET", "http://test"), response=self)


async def test_extract_pdf_wraps_non_json_and_non_dict_batch_response(tmp_path, monkeypatch):
    pdf = tmp_path / "demo.pdf"
    pdf.write_bytes(b"%PDF-1.4 demo")

    class ClientNonJson:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return _FakeResp(status_code=200, json_exc=ValueError("invalid json"))

    monkeypatch.setattr(mineru_service.httpx, "AsyncClient", lambda **kwargs: ClientNonJson())
    with pytest.raises(mineru_service.MinerUError, match="非 JSON"):
        await mineru_service.extract_pdf("key-123456", str(pdf))

    class ClientNonDict:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return _FakeResp(status_code=200, json_data=["unexpected"])

    monkeypatch.setattr(mineru_service.httpx, "AsyncClient", lambda **kwargs: ClientNonDict())
    with pytest.raises(mineru_service.MinerUError, match="预期 JSON 对象"):
        await mineru_service.extract_pdf("key-123456", str(pdf))


async def test_poll_batch_polls_once_when_timeout_non_positive_and_wraps_bad_payload(monkeypatch):
    monkeypatch.setattr(settings, "MINERU_POLL_TIMEOUT", 0.0)
    monkeypatch.setattr(settings, "MINERU_POLL_INTERVAL", 0.0)

    class ClientDone:
        async def get(self, url, headers=None):
            return _FakeResp(
                status_code=200,
                json_data={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"state": "done", "result": {"content_list_url": "http://example/cl.json"}}
                        ]
                    },
                },
            )

    res = await mineru_service._poll_batch(ClientDone(), "k", "batch-1")
    assert res["content_list_url"] == "http://example/cl.json"

    class ClientBadItems:
        async def get(self, url, headers=None):
            return _FakeResp(status_code=200, json_data={"code": 0, "data": {"extract_result": "bad"}})

    with pytest.raises(mineru_service.MinerUError, match="extract_result"):
        await mineru_service._poll_batch(ClientBadItems(), "k", "batch-2")


async def test_fetch_outputs_ignores_bool_and_negative_page_idx():
    class ClientFiles:
        async def get(self, url, timeout=60.0):
            payload = [
                {"type": "text", "content": "a", "page_idx": True},
                {"type": "text", "content": "b", "page_idx": -2},
            ]
            return _FakeResp(status_code=200, content=json.dumps(payload).encode("utf-8"))

    out = await mineru_service._fetch_outputs(
        ClientFiles(),
        {"content_list_url": "http://example/cl.json"},
    )
    assert out["page_count"] == 2
