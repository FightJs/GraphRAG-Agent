import uuid

import pytest

from app.models.db_models import User
from app.services import key_vault_service


async def test_verify_provider_rejects_blank_api_key(monkeypatch):
    called = False

    async def fail_if_called(api_key: str) -> None:
        nonlocal called
        called = True

    monkeypatch.setattr(key_vault_service, "_verify_deepseek", fail_if_called)

    with pytest.raises(ValueError, match="不能为空"):
        await key_vault_service.verify_provider("deepseek", "   \t\n  ")

    assert called is False


async def test_settings_api_rejects_whitespace_only_api_key(client, monkeypatch):
    suffix = uuid.uuid4().hex
    registration = await client.post(
        "/api/v2/auth/register",
        json={
            "username": f"blank{suffix[:15]}",
            "email": f"blank-{suffix}@example.test",
            "password": "TestPass123",
        },
    )
    headers = {"Authorization": f"Bearer {registration.json()['data']['access_token']}"}

    async def fail_if_called(provider: str, api_key: str) -> None:
        raise AssertionError("verify_provider should not be called for whitespace API key")

    monkeypatch.setattr(key_vault_service, "verify_provider", fail_if_called)

    response = await client.put(
        "/api/v2/settings/api-keys/deepseek",
        json={"api_key": "        "},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "json_result,expected_match",
    [
        (ValueError("invalid json"), "非 JSON"),
        ([], "响应格式无效"),
        (None, "响应格式无效"),
        ({"data": []}, "未返回向量"),
    ],
)
async def test_verify_openrouter_embedding_rejects_invalid_responses(
    monkeypatch, json_result, expected_match
):
    class Response:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            if isinstance(json_result, Exception):
                raise json_result
            return json_result

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return None

        async def post(self, url, *, headers, json):
            return Response()

    monkeypatch.setattr(key_vault_service.httpx, "AsyncClient", lambda **_: Client())

    with pytest.raises(ValueError, match=expected_match):
        await key_vault_service._verify_openrouter_embedding("valid-embedding-key")


async def test_decrypt_secret_wraps_invalid_token_and_get_verified_secret_or_none_returns_none(
    db_session_factory=None,
):
    from app.database import AsyncSessionLocal

    with pytest.raises(ValueError, match="解密失败"):
        key_vault_service.decrypt_secret("not-a-valid-fernet-token")

    async with AsyncSessionLocal() as session:
        suffix = uuid.uuid4().hex
        user = User(
            username=f"inv{suffix[:15]}",
            email=f"inv-{suffix}@example.test",
            password_hash="not-used",
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)

        await key_vault_service.store_verified_key(
            session, user.user_id, "deepseek", "original-secret-1234"
        )

        # Simulate key rotation or corrupted ciphertext in DB
        from sqlalchemy import update
        from app.models.db_models import UserApiKey

        await session.execute(
            update(UserApiKey)
            .where(UserApiKey.user_id == user.user_id, UserApiKey.provider == "deepseek")
            .values(encrypted_secret="corrupted-ciphertext")
        )
        await session.commit()

        assert await key_vault_service.get_verified_secret_or_none(session, user.user_id, "deepseek") is None
