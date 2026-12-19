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
