import json
from datetime import datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from jose import jwt

from app.config import settings
from app.dependencies import _extract_user_id
from app.main import app
from fastapi import HTTPException


def _make_token(sub, token_type: str = "access") -> str:
    payload = {
        "sub": sub,
        "type": token_type,
        "exp": datetime.utcnow() + timedelta(minutes=30),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


async def test_global_handler_hides_internal_exception_details():
    route_path = "/__test_internal_boom__"

    async def boom():
        raise RuntimeError("SECRET_DB_PASSWORD=top-secret-value")

    app.add_api_route(route_path, boom, methods=["GET"])
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as c:
            resp = await c.get(route_path)
        assert resp.status_code == 500
        body = json.loads(resp.text)
        assert body == {"code": 5000, "msg": "服务器内部错误"}
        assert "top-secret-value" not in resp.text
        assert "SECRET_DB_PASSWORD" not in resp.text
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != route_path]


@pytest.mark.parametrize("bad_sub", [None, "", "   ", ["u1"], {"id": "u1"}, 123])
def test_extract_user_id_rejects_malformed_sub(bad_sub):
    with pytest.raises(HTTPException) as exc_info:
        _extract_user_id({"sub": bad_sub}, 4010)
    assert exc_info.value.status_code == 401
    assert exc_info.value.detail["code"] == 4010


@pytest.mark.parametrize("bad_sub", [None, "", "   ", ["u1"], {"id": "u1"}, 123])
async def test_access_token_rejects_malformed_sub_claim(client, bad_sub):
    token = _make_token(bad_sub, token_type="access")
    resp = await client.get("/api/v2/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401, resp.text
    # 空白字符串由 _extract_user_id 返回 4010；非字符串 sub 在 jwt.decode 阶段返回 4013
    expected_code = 4010 if isinstance(bad_sub, str) else 4013
    assert resp.json()["detail"]["code"] == expected_code


@pytest.mark.parametrize("bad_sub", [None, "", "   ", ["u1"], {"id": "u1"}, 123])
async def test_refresh_token_rejects_malformed_sub_claim(client, bad_sub):
    token = _make_token(bad_sub, token_type="refresh")
    resp = await client.post("/api/v2/auth/refresh", cookies={"refresh_token": token})
    assert resp.status_code == 401, resp.text
    expected_code = 4012 if isinstance(bad_sub, str) else 4013
    assert resp.json()["detail"]["code"] == expected_code
