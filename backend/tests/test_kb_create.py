from types import SimpleNamespace

import pytest

from app.routers.kbs import _http_error
from app.services import kb_service


async def test_create_kb_rejects_blank_name(client, auth_headers):
    resp = await client.post("/api/v2/kbs", json={"name": "   "}, headers=auth_headers)
    assert resp.status_code == 422


async def test_create_kb_strips_name_and_rejects_duplicate(client, auth_headers):
    first = await client.post(
        "/api/v2/kbs",
        json={"name": " MyKB ", "description": "desc"},
        headers=auth_headers,
    )
    assert first.status_code == 201
    assert first.json()["data"]["name"] == "MyKB"

    dup = await client.post(
        "/api/v2/kbs",
        json={"name": "MyKB"},
        headers=auth_headers,
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == 4092


async def test_create_kb_service_rejects_blank_name():
    fake_payload = SimpleNamespace(name="   ", model_dump=lambda: {"name": "   "})
    with pytest.raises(ValueError, match=r"^4001:"):
        await kb_service.create_kb(None, "user-1", fake_payload)  # type: ignore[arg-type]


def test_http_error_mapping_and_fallback():
    e400 = _http_error(ValueError("4001:知识库名称不能为空"))
    assert e400.status_code == 400
    assert e400.detail == {"code": 4001, "msg": "知识库名称不能为空"}

    e409 = _http_error(ValueError("4092:该知识库名称已存在"))
    assert e409.status_code == 409
    assert e409.detail == {"code": 4092, "msg": "该知识库名称已存在"}

    e404 = _http_error(ValueError("4044:知识库不存在"))
    assert e404.status_code == 404

    efallback = _http_error(ValueError("raw error without colon"))
    assert efallback.status_code == 400
    assert efallback.detail == {"code": 4000, "msg": "raw error without colon"}
