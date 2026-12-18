import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import User


@pytest.mark.asyncio
async def test_auth_responses_report_configured_access_token_lifetime(client):
    suffix = uuid.uuid4().hex
    user_data = {
        "username": f"expire{suffix[:12]}",
        "email": f"expire-{suffix}@example.test",
        "password": "TestPass123",
    }
    expected = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

    registered = await client.post("/api/v2/auth/register", json=user_data)
    assert registered.status_code == 201
    assert registered.json()["data"]["expires_in"] == expected

    logged_in = await client.post(
        "/api/v2/auth/login",
        json={"email": user_data["email"], "password": user_data["password"]},
    )
    assert logged_in.status_code == 200
    assert logged_in.json()["data"]["expires_in"] == expected

    refreshed = await client.post("/api/v2/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["data"]["expires_in"] == expected


@pytest.mark.asyncio
async def test_expired_login_lock_resets_failure_window(client):
    suffix = uuid.uuid4().hex
    email = f"unlock-{suffix}@example.test"
    registration = await client.post(
        "/api/v2/auth/register",
        json={
            "username": f"unlock{suffix[:12]}",
            "email": email,
            "password": "TestPass123",
        },
    )
    assert registration.status_code == 201

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one()
        user.failed_login_count = 5
        user.locked_until = datetime.utcnow() - timedelta(seconds=1)
        await db.commit()

    response = await client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "WrongPass123"},
    )
    assert response.status_code == 401

    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one()
        assert user.failed_login_count == 1
        assert user.locked_until is None
