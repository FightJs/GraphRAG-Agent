"""Tests for multi-tenant isolation on GET /api/v2/system/status."""
from __future__ import annotations

import io
import uuid

from httpx import ASGITransport, AsyncClient

from app.database import AsyncSessionLocal
from app.main import app
from app.models.db_models import QARecord
from app.services import key_vault_service


async def _register_and_login(client: AsyncClient, prefix: str) -> tuple[dict[str, str], str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@graphrag.test"
    username = f"{prefix}_{suffix}"
    reg = await client.post(
        "/api/v2/auth/register",
        json={"username": username, "email": email, "password": "TestPass123"},
    )
    assert reg.status_code == 201
    login = await client.post(
        "/api/v2/auth/login",
        json={"email": email, "password": "TestPass123"},
    )
    assert login.status_code == 200
    token = login.json()["data"]["access_token"]
    user_id = login.json()["data"]["user"]["user_id"]
    async with AsyncSessionLocal() as db:
        for provider in ("deepseek", "mineru", "embedding"):
            await key_vault_service.store_verified_key(
                db, user_id, provider, f"test-{provider}-{suffix}"
            )
    return {"Authorization": f"Bearer {token}"}, user_id


async def test_system_status_scopes_stats_to_current_user():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers_a, user_a = await _register_and_login(client, "sys_a")
        headers_b, user_b = await _register_and_login(client, "sys_b")

        upload = await client.post(
            "/api/v1/documents/upload",
            files={"file": ("tenant_a.pdf", io.BytesIO(b"%PDF-1.4 a"), "application/pdf")},
            headers=headers_a,
        )
        assert upload.status_code == 201
        doc_a = upload.json()["data"]["doc_id"]

        async with AsyncSessionLocal() as db:
            db.add(
                QARecord(
                    query_id=str(uuid.uuid4()),
                    doc_id=doc_a,
                    user_id=user_a,
                    question="A question",
                    answer="A answer",
                )
            )
            await db.commit()

        res_a = await client.get("/api/v2/system/status", headers=headers_a)
        res_b = await client.get("/api/v2/system/status", headers=headers_b)
        assert res_a.status_code == 200
        assert res_b.status_code == 200

        stats_a = res_a.json()["data"]["stats"]
        stats_b = res_b.json()["data"]["stats"]

        assert stats_a["docs_total"] == 1
        assert stats_a["qa_records"] == 1
        assert stats_a["users"] == 1

        # User B must not see User A's documents, QA records, or total platform user count
        assert stats_b["docs_total"] == 0
        assert stats_b["docs_indexed"] == 0
        assert stats_b["docs_indexing"] == 0
        assert stats_b["docs_failed"] == 0
        assert stats_b["qa_records"] == 0
        assert stats_b["users"] == 1
