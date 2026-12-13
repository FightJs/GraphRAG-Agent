"""Regression tests verifying kb_id existence and ownership on document uploads."""
import io
from pathlib import Path

from app.config import settings
from app.database import AsyncSessionLocal
from app.services import key_vault_service


async def _register_verified_user(client, username: str, email: str, password: str) -> dict[str, str]:
    await client.post(
        "/api/v2/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    login = await client.post("/api/v2/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    token = login.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = await client.get("/api/v2/auth/me", headers=headers)
    user_id = me.json()["data"]["user_id"]
    async with AsyncSessionLocal() as db:
        for provider in ("deepseek", "mineru", "embedding"):
            await key_vault_service.store_verified_key(db, user_id, provider, f"test-{provider}-key")
    return headers


async def test_upload_rejects_nonexistent_and_foreign_kb(client, auth_headers, tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

    kb_resp = await client.post(
        "/api/v2/kbs",
        json={"name": "上传归属测试库", "description": "ownership test"},
        headers=auth_headers,
    )
    assert kb_resp.status_code == 201
    own_kb_id = kb_resp.json()["data"]["kb_id"]

    other_headers = await _register_verified_user(
        client, "kb_intruder_01", "kb_intruder_01@graphrag.test", "StrongPass123"
    )

    # Nonexistent kb_id on single upload
    r_missing = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("missing_kb.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")},
        data={"kb_id": "nonexistent-kb-id"},
        headers=auth_headers,
    )
    assert r_missing.status_code == 404
    assert r_missing.json()["detail"]["code"] == 4044

    # Foreign kb_id on single upload
    r_foreign = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("foreign_kb.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")},
        data={"kb_id": own_kb_id},
        headers=other_headers,
    )
    assert r_foreign.status_code == 404
    assert r_foreign.json()["detail"]["code"] == 4044

    # Foreign kb_id on batch upload
    r_batch_foreign = await client.post(
        "/api/v2/documents/batch-upload",
        files=[("files", ("batch_foreign.pdf", io.BytesIO(b"%PDF-1.4 batch"), "application/pdf"))],
        data={"kb_id": own_kb_id},
        headers=other_headers,
    )
    assert r_batch_foreign.status_code == 404
    assert r_batch_foreign.json()["detail"]["code"] == 4044

    # No files leaked onto disk from rejected uploads
    assert not upload_dir.exists() or not any(Path(upload_dir).iterdir())

    # Unscoped single upload (no kb_id) still succeeds
    r_no_kb = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("unscoped.pdf", io.BytesIO(b"%PDF-1.4 ok"), "application/pdf")},
        headers=auth_headers,
    )
    assert r_no_kb.status_code == 201
    assert r_no_kb.json()["data"]["kb_id"] is None

    # Owner upload to own kb_id still succeeds
    r_own = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("own_kb.pdf", io.BytesIO(b"%PDF-1.4 own"), "application/pdf")},
        data={"kb_id": own_kb_id},
        headers=auth_headers,
    )
    assert r_own.status_code == 201
    assert r_own.json()["data"]["kb_id"] == own_kb_id
