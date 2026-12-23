"""回归测试：ApiKeyUpsert 空白/换行校验与 _verify_deepseek 响应结构校验。"""
import uuid

import pytest

from app.services import key_vault_service


async def _register_headers(client):
    suffix = uuid.uuid4().hex[:12]
    reg = await client.post(
        "/api/v2/auth/register",
        json={
            "username": f"akv_{suffix}",
            "email": f"akv_{suffix}@graphrag.test",
            "password": "TestPass123",
        },
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}


async def test_put_api_key_strips_surrounding_whitespace_and_rejects_invalid_chars(client, monkeypatch):
    headers = await _register_headers(client)
    seen = []

    async def fake_verify(provider: str, api_key: str) -> None:
        seen.append((provider, api_key))

    monkeypatch.setattr(key_vault_service, "verify_provider", fake_verify)

    # Leading/trailing whitespace is stripped cleanly before verification & storage
    ok = await client.put(
        "/api/v2/settings/api-keys/deepseek",
        json={"api_key": "  sk-valid-9876\n"},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["data"]["key_hint"] == "9876"
    assert seen == [("deepseek", "sk-valid-9876")]

    # Blank-only or short-after-strip or internal whitespace is rejected with 422
    for bad in ("        ", "   abc   ", "sk-bad\nkey-1234", "sk-bad key-1234"):
        bad_resp = await client.put(
            "/api/v2/settings/api-keys/deepseek",
            json={"api_key": bad},
            headers=headers,
        )
        assert bad_resp.status_code == 422


@pytest.mark.parametrize(
    "payload,json_exc",
    [
        (None, ValueError("not json")),
        (["not", "dict"], None),
        ({"choices": []}, None),
        ({"error": "invalid"}, None),
    ],
)
async def test_verify_deepseek_rejects_invalid_200_payload(monkeypatch, payload, json_exc):
    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            if json_exc:
                raise json_exc
            return payload

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(key_vault_service.httpx, "AsyncClient", lambda **kwargs: Client())
    with pytest.raises(ValueError, match="验证失败"):
        await key_vault_service._verify_deepseek("sk-test-123456")


async def test_verify_deepseek_accepts_valid_choices_payload(monkeypatch):
    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "pong"}}]}

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(key_vault_service.httpx, "AsyncClient", lambda **kwargs: Client())
    await key_vault_service._verify_deepseek("sk-test-123456")
