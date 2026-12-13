"""Regression tests for profile update and password change validation."""


async def _register_and_login(client, username: str, email: str, password: str) -> dict[str, str]:
    r_reg = await client.post(
        "/api/v2/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert r_reg.status_code == 201
    r_login = await client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": password},
    )
    assert r_login.status_code == 200
    token = r_login.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_update_me_rejects_invalid_email_and_username(client):
    headers = await _register_and_login(
        client, "profile_val_user", "profile_val@graphrag.test", "ValidPass123"
    )

    r_bad_email = await client.patch(
        "/api/v2/auth/me",
        json={"email": "not-an-email"},
        headers=headers,
    )
    assert r_bad_email.status_code == 422

    r_bad_username = await client.patch(
        "/api/v2/auth/me",
        json={"username": "a!"},
        headers=headers,
    )
    assert r_bad_username.status_code == 422

    r_ok = await client.patch(
        "/api/v2/auth/me",
        json={"username": "profile_val_updated", "email": "Profile_Val_New@graphrag.test"},
        headers=headers,
    )
    assert r_ok.status_code == 200
    data = r_ok.json()["data"]
    assert data["username"] == "profile_val_updated"
    assert data["email"] == "profile_val_new@graphrag.test"


async def test_change_password_enforces_complexity(client):
    headers = await _register_and_login(
        client, "pwd_val_user", "pwd_val@graphrag.test", "ValidPass123"
    )

    for weak in ("short", "12345678", "abcdefgh", "ALLUPPER1", "alllower1"):
        r_weak = await client.post(
            "/api/v2/auth/change-password",
            json={"current_password": "ValidPass123", "new_password": weak},
            headers=headers,
        )
        assert r_weak.status_code == 422

    r_wrong_cur = await client.post(
        "/api/v2/auth/change-password",
        json={"current_password": "WrongPass123", "new_password": "NewStrongPass1"},
        headers=headers,
    )
    assert r_wrong_cur.status_code == 401

    r_ok = await client.post(
        "/api/v2/auth/change-password",
        json={"current_password": "ValidPass123", "new_password": "NewStrongPass1"},
        headers=headers,
    )
    assert r_ok.status_code == 200
