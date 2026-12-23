"""回归测试：PATCH /api/v2/kg/{doc_id} 应校验操作载荷并拦截 None 字段导致的 500。"""
import asyncio
import io
import uuid

from app.database import AsyncSessionLocal
from app.services import key_vault_service


async def _create_indexed_doc(client):
    suffix = uuid.uuid4().hex[:12]
    reg = await client.post(
        "/api/v2/auth/register",
        json={
            "username": f"kgops_{suffix}",
            "email": f"kgops_{suffix}@graphrag.test",
            "password": "TestPass123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["data"]["access_token"]
    user_id = reg.json()["data"]["user"]["user_id"]
    headers = {"Authorization": f"Bearer {token}"}

    async with AsyncSessionLocal() as db:
        for provider in ("deepseek", "mineru", "embedding"):
            await key_vault_service.store_verified_key(
                db, user_id, provider, f"test-{provider}-credential"
            )

    kb_resp = await client.post(
        "/api/v2/kbs",
        json={"name": f"KG校验-{suffix}", "color": "blue"},
        headers=headers,
    )
    assert kb_resp.status_code == 201
    kb_id = kb_resp.json()["data"]["kb_id"]

    up_resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("kg_ops.pdf", io.BytesIO(b"%PDF-1.4 kg ops test"), "application/pdf")},
        data={"kb_id": kb_id},
        headers=headers,
    )
    assert up_resp.status_code == 201
    doc_id = up_resp.json()["data"]["doc_id"]

    idx_resp = await client.post(f"/api/v1/documents/{doc_id}/index", headers=headers)
    assert idx_resp.status_code == 202
    task_id = idx_resp.json()["data"]["task_id"]
    for _ in range(60):
        await asyncio.sleep(0.25)
        st = await client.get(f"/api/v1/index/tasks/{task_id}", headers=headers)
        if st.json()["data"]["status"] in ("indexed", "failed"):
            break

    return headers, doc_id


async def test_kg_patch_rejects_missing_or_none_operation_fields_with_422(client):
    headers, doc_id = await _create_indexed_doc(client)
    invalid_ops = [
        {"op": "update_node", "node_id": "skill_python"},
        {"op": "update_node", "patch": {"label": "x"}},
        {"op": "update_edge", "edge_id": "e1"},
        {"op": "update_edge", "patch": {"relation": "使用"}},
        {"op": "add_node"},
        {"op": "add_edge"},
        {"op": "delete_node"},
        {"op": "delete_edge"},
    ]
    for operation in invalid_ops:
        resp = await client.patch(
            f"/api/v2/kg/{doc_id}",
            json={"operations": [operation]},
            headers=headers,
        )
        assert resp.status_code == 422, f"unexpected status for {operation}: {resp.text}"
        assert resp.json()["detail"]["code"] == 4222
