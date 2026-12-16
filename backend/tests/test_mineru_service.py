from __future__ import annotations

import io
import json
import zipfile

import pytest

from app.services import mineru_service


class _FakeDownloadResp:
    def __init__(self, content: bytes):
        self.content = content

    def raise_for_status(self):
        return None


class _FakeJsonResp:
    def __init__(self, payload=None, json_exc: Exception | None = None):
        self._payload = payload
        self._json_exc = json_exc

    def raise_for_status(self):
        return None

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._payload


class _FakeClient:
    def __init__(self, responses: dict[str, object]):
        self._responses = responses

    async def get(self, url, **kwargs):
        return self._responses[url]


def _make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_fetch_outputs_wraps_corrupt_zip_as_mineru_error():
    client = _FakeClient({"https://cdn.example/bad.zip": _FakeDownloadResp(b"not-a-zip")})
    with pytest.raises(mineru_service.MinerUError, match="zip 文件损坏"):
        await mineru_service._fetch_outputs(client, {"full_zip_url": "https://cdn.example/bad.zip"})


@pytest.mark.asyncio
async def test_fetch_outputs_wraps_invalid_json_as_mineru_error():
    client = _FakeClient({"https://cdn.example/c.json": _FakeDownloadResp(b"{not-json")})
    with pytest.raises(mineru_service.MinerUError, match="JSON 解析失败"):
        await mineru_service._fetch_outputs(client, {"content_list_url": "https://cdn.example/c.json"})


@pytest.mark.asyncio
async def test_fetch_outputs_ignores_macosx_metadata_entries():
    zip_bytes = _make_zip(
        {
            "__MACOSX/._content_list.json": b"\x00\x05\x16\x07appledouble",
            "doc/content_list.json": json.dumps([{"type": "text", "content": "正文", "page_idx": 0}]).encode("utf-8"),
            "__MACOSX/._output.md": b"\x00\x05\x16\x07appledouble",
            "doc/output.md": b"# Title",
        }
    )
    client = _FakeClient({"https://cdn.example/ok.zip": _FakeDownloadResp(zip_bytes)})
    out = await mineru_service._fetch_outputs(client, {"zip_url": "https://cdn.example/ok.zip"})
    assert out["content_list"] == [{"type": "text", "content": "正文", "page_idx": 0}]
    assert out["markdown"] == "# Title"


@pytest.mark.asyncio
async def test_poll_batch_accepts_flat_done_item_urls():
    poll_url = f"{mineru_service.settings.MINERU_BASE_URL}/extract-results/batch/b-1"
    client = _FakeClient(
        {
            poll_url: _FakeJsonResp(
                payload={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"state": "done", "content_list_url": "https://cdn.example/c.json"}
                        ]
                    },
                }
            )
        }
    )
    result = await mineru_service._poll_batch(client, "mineru-key", "b-1")
    assert result["content_list_url"] == "https://cdn.example/c.json"
