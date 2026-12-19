import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_register_dual_user_email_and_username_collision_returns_409():
    suffix = uuid.uuid4().hex[:8]
    user_a = {
        "username": f"colA_{suffix}",
        "email": f"cola_{suffix}@example.test",
        "password": "TestPass123",
    }
    user_b = {
        "username": f"colB_{suffix}",
        "email": f"colb_{suffix}@example.test",
        "password": "TestPass123",
    }
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1 = await client.post("/api/v2/auth/register", json=user_a)
        assert r1.status_code == 201
        r2 = await client.post("/api/v2/auth/register", json=user_b)
        assert r2.status_code == 201

        # Collide email from user_a and username from user_b in the same request
        r3 = await client.post(
            "/api/v2/auth/register",
            json={
                "username": user_b["username"],
                "email": user_a["email"],
                "password": "TestPass123",
            },
        )
        assert r3.status_code == 409
        assert r3.json()["detail"]["code"] == 4092


@pytest.mark.asyncio
async def test_auth_routes_handle_value_error_without_code_prefix(monkeypatch):
    from app.routers import auth as auth_router

    async def boom_register(*args, **kwargs):
        raise ValueError("unexpected error without colon")

    async def boom_login(*args, **kwargs):
        raise ValueError("bad:not_a_number")

    monkeypatch.setattr(auth_router, "register_user", boom_register)
    monkeypatch.setattr(auth_router, "login_user", boom_login)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r_reg = await client.post(
            "/api/v2/auth/register",
            json={"username": "no_colon_u", "email": "nocolon@example.test", "password": "TestPass123"},
        )
        assert r_reg.status_code == 409
        assert r_reg.json()["detail"] == {"code": 4092, "msg": "unexpected error without colon"}

        r_login = await client.post(
            "/api/v2/auth/login",
            json={"email": "nocolon@example.test", "password": "TestPass123"},
        )
        assert r_login.status_code == 401
        assert r_login.json()["detail"] == {"code": 4011, "msg": "bad:not_a_number"}

