import uuid

import pytest

from app.services import auth_service


def test_hash_password_rejects_over_72_utf8_bytes():
    with pytest.raises(ValueError, match="72"):
        auth_service.hash_password("Aa1" + "x" * 70)

    # 24 个中文字符占 72 字节，再加 1 个字符超过上限
    with pytest.raises(ValueError, match="72"):
        auth_service.hash_password("密" * 24 + "A")


def test_hash_password_accepts_exact_72_utf8_bytes():
    pwd_ascii = "Aa1" + "x" * 69
    assert len(pwd_ascii.encode("utf-8")) == 72
    hashed = auth_service.hash_password(pwd_ascii)
    assert auth_service.verify_password(pwd_ascii, hashed) is True

    pwd_utf8 = "Aa1" + "密" * 23
    assert len(pwd_utf8.encode("utf-8")) == 72
    hashed_utf8 = auth_service.hash_password(pwd_utf8)
    assert auth_service.verify_password(pwd_utf8, hashed_utf8) is True


async def test_register_rejects_over_72_byte_passwords(client):
    suffix = uuid.uuid4().hex[:12]
    for bad_pwd in ("Aa1" + "x" * 70, "Aa1" + "密" * 24):
        assert len(bad_pwd.encode("utf-8")) > 72
        resp = await client.post(
            "/api/v2/auth/register",
            json={
                "username": f"pw_{suffix}",
                "email": f"pw-{suffix}@example.test",
                "password": bad_pwd,
            },
        )
        assert resp.status_code == 422, resp.text


async def test_change_password_rejects_over_72_byte_and_accepts_72_bytes(client):
    suffix = uuid.uuid4().hex[:12]
    init_pwd = "InitPass123"
    reg = await client.post(
        "/api/v2/auth/register",
        json={
            "username": f"chp_{suffix}",
            "email": f"chp-{suffix}@example.test",
            "password": init_pwd,
        },
    )
    assert reg.status_code == 201, reg.text
    headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}

    for bad_pwd in ("Aa1" + "x" * 70, "Aa1" + "密" * 24):
        resp = await client.post(
            "/api/v2/auth/change-password",
            json={"current_password": init_pwd, "new_password": bad_pwd},
            headers=headers,
        )
        assert resp.status_code == 400, resp.text
        assert resp.json()["detail"]["code"] == 4001

    boundary_pwd = "Aa1" + "密" * 23
    assert len(boundary_pwd.encode("utf-8")) == 72
    ok_resp = await client.post(
        "/api/v2/auth/change-password",
        json={"current_password": init_pwd, "new_password": boundary_pwd},
        headers=headers,
    )
    assert ok_resp.status_code == 200, ok_resp.text
