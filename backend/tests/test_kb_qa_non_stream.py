"""回归测试：POST /api/v2/qa/kb-query 非流式模式应收集 delta 并返回完整 answer。"""
import asyncio
import io
import json
import uuid

from app.database import AsyncSessionLocal
from app.services import key_vault_service, qa_service


async def _create_ready_user_and_doc(client):
    suffix = uuid.uuid4().hex[:12]
    reg = await client.post(
        "/api/v2/auth/register",
        json={
            "username": f"kbqa_{suffix}",
            "email": f"kbqa_{suffix}@graphrag.test",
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
        json={"name": f"非流式KB-{suffix}", "description": "non-stream test", "color": "blue"},
        headers=headers,
    )
    assert kb_resp.status_code == 201
    kb_id = kb_resp.json()["data"]["kb_id"]

    up_resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("kb_non_stream.pdf", io.BytesIO(b"%PDF-1.4 non-stream test"), "application/pdf")},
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

    return headers, kb_id, doc_id


async def test_kb_query_non_stream_returns_answer_and_sources(client):
    headers, kb_id, doc_id = await _create_ready_user_and_doc(client)
    payload = {
        "kb_id": kb_id,
        "doc_ids": [doc_id],
        "question": "候选人有哪些核心技能？",
        "stream": False,
        "options": {"retrieval_mode": "agentic"},
    }
    resp = await client.post("/api/v2/qa/kb-query", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["query_id"]
    assert data["retrieval_mode_used"] == "agentic"
    assert isinstance(data["answer"], str) and len(data["answer"].strip()) > 0
    assert "token_usage" in data
    assert isinstance(data.get("sources"), list) and len(data["sources"]) >= 1


async def test_kb_query_non_stream_preserves_multi_chunk_delta_order(client, auth_headers, monkeypatch):
    async def fake_stream(db, kb_id, doc_ids, question, user_id, retrieval_mode="auto"):
        yield f"event: delta\ndata: {json.dumps({'query_id': 'q1', 'content': '第一段'})}\n\n"
        yield f"event: delta\ndata: {json.dumps({'query_id': 'q1', 'content': '，第二段'})}\n\n"
        yield (
            "event: done\ndata: "
            + json.dumps(
                {
                    "query_id": "q1",
                    "content": "",
                    "finish_reason": "stop",
                    "token_usage": {"input_tokens": 3, "output_tokens": 6, "total_tokens": 9},
                    "retrieval_mode_used": "kg_only",
                    "sources": [],
                }
            )
            + "\n\n"
        )

    monkeypatch.setattr(qa_service, "kb_qa_stream", fake_stream)
    resp = await client.post(
        "/api/v2/qa/kb-query",
        json={
            "kb_id": "kb-1",
            "doc_ids": ["doc-1"],
            "question": "测试拼接顺序",
            "stream": False,
            "options": {"retrieval_mode": "kg_only"},
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["query_id"] == "q1"
    assert data["answer"] == "第一段，第二段"
    assert data["retrieval_mode_used"] == "kg_only"
