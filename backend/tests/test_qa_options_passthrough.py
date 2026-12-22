import json
import uuid
from pathlib import Path

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document
from app.services import key_vault_service, qa_service


async def _seed_qa_doc(tmp_path, monkeypatch, client, auth_headers, suffix: str):
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path))
    me = await client.get("/api/v2/auth/me", headers=auth_headers)
    owner_id = me.json()["data"]["user_id"]
    doc_id = f"qadoc-{suffix}"
    kg = {
        "doc_id": doc_id,
        "nodes": [{"id": "n1", "label": "GraphRAG", "type": "TECH", "attributes": {}}],
        "edges": [],
        "meta": {"total_nodes": 1, "total_edges": 0},
    }
    Path(tmp_path, f"{doc_id}.json").write_text(json.dumps(kg, ensure_ascii=False), encoding="utf-8")
    async with AsyncSessionLocal() as db:
        db.add(
            Document(
                doc_id=doc_id,
                owner_id=owner_id,
                filename=f"{doc_id}.txt",
                original_name=f"{doc_id}.txt",
                file_format="TXT",
                status="indexed",
                file_path=f"/tmp/{doc_id}.txt",
                node_count=1,
                edge_count=0,
            )
        )
        await db.commit()
    return doc_id, owner_id


def test_decompose_queries_non_positive_max_queries():
    assert qa_service._decompose_queries("什么是图谱？有哪些应用？", max_queries=0) == []
    assert qa_service._decompose_queries("什么是图谱？有哪些应用？", max_queries=-1) == []
    assert qa_service._decompose_queries("什么是图谱？有哪些应用？", max_queries=-10) == []
    assert len(qa_service._decompose_queries("什么是图谱？有哪些应用？", max_queries=2)) == 2


async def test_qa_sync_stream_and_kb_stream_forward_options(tmp_path, monkeypatch, client, auth_headers):
    doc_id, owner_id = await _seed_qa_doc(tmp_path, monkeypatch, client, auth_headers, uuid.uuid4().hex[:8])
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", False)

    calls: list[dict] = []

    async def fake_complete(api_key, messages, temperature=0.2, max_tokens=2048, response_format_json=False):
        calls.append({"fn": "complete", "temperature": temperature, "max_tokens": max_tokens})
        return "ok-sync", {"input_tokens": 5, "output_tokens": 2}

    async def fake_stream(api_key, messages, temperature=0.3, max_tokens=2048):
        calls.append({"fn": "stream", "temperature": temperature, "max_tokens": max_tokens})
        yield {"delta": "ok-stream"}
        yield {"done": True, "usage": {"input_tokens": 5, "output_tokens": 2}}

    monkeypatch.setattr(qa_service.llm_client, "chat_complete", fake_complete)
    monkeypatch.setattr(qa_service.llm_client, "chat_stream", fake_stream)
    monkeypatch.setattr(qa_service.llm_client, "llm_available", lambda key: True)

    async def fake_secret(db, uid, provider):
        return "fake-deepseek-key"

    monkeypatch.setattr(key_vault_service, "get_verified_secret", fake_secret)

    # 1. qa_sync via router
    resp_sync = await client.post(
        "/api/v1/qa/query",
        json={
            "doc_id": doc_id,
            "question": "GraphRAG是什么",
            "stream": False,
            "options": {"retrieval_mode": "kg_only", "max_tokens": 333, "temperature": 0.7},
        },
        headers=auth_headers,
    )
    assert resp_sync.status_code == 200, resp_sync.text

    # 2. qa_stream via router
    resp_stream = await client.post(
        "/api/v1/qa/query",
        json={
            "doc_id": doc_id,
            "question": "GraphRAG是什么",
            "stream": True,
            "options": {"retrieval_mode": "kg_only", "max_tokens": 444, "temperature": 0.4},
        },
        headers=auth_headers,
    )
    assert resp_stream.status_code == 200, resp_stream.text
    assert "ok-stream" in resp_stream.text

    # 3. kb_qa_stream via router (non-stream wrapper)
    resp_kb = await client.post(
        "/api/v2/qa/kb-query",
        json={
            "kb_id": "kb-test",
            "doc_ids": [doc_id],
            "question": "GraphRAG是什么",
            "stream": False,
            "options": {"retrieval_mode": "kg_only", "max_tokens": 555, "temperature": 0.9},
        },
        headers=auth_headers,
    )
    assert resp_kb.status_code == 200, resp_kb.text

    assert calls == [
        {"fn": "complete", "temperature": 0.7, "max_tokens": 333},
        {"fn": "stream", "temperature": 0.4, "max_tokens": 444},
        {"fn": "stream", "temperature": 0.9, "max_tokens": 555},
    ]
