"""Regression tests for JWT token type separation in get_current_user."""
from jose import jwt

from app.config import settings
from app.services.auth_service import create_access_token, create_refresh_token


async def test_refresh_token_cannot_authenticate_bearer_endpoints(client, auth_headers):
    me_resp = await client.get("/api/v2/auth/me", headers=auth_headers)
    assert me_resp.status_code == 200
    user_id = me_resp.json()["data"]["user_id"]

    refresh_tok = create_refresh_token(user_id)
    r_refresh = await client.get(
        "/api/v2/auth/me",
        headers={"Authorization": f"Bearer {refresh_tok}"},
    )
    assert r_refresh.status_code == 401
    assert r_refresh.json()["detail"]["code"] == 4010

    r_kbs = await client.get(
        "/api/v2/kbs",
        headers={"Authorization": f"Bearer {refresh_tok}"},
    )
    assert r_kbs.status_code == 401

    # Token without a type claim must also be rejected
    typeless = jwt.encode({"sub": user_id}, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    r_typeless = await client.get(
        "/api/v2/auth/me",
        headers={"Authorization": f"Bearer {typeless}"},
    )
    assert r_typeless.status_code == 401

    # Valid access token continues to work
    access_tok = create_access_token(user_id)
    r_ok = await client.get(
        "/api/v2/auth/me",
        headers={"Authorization": f"Bearer {access_tok}"},
    )
    assert r_ok.status_code == 200
