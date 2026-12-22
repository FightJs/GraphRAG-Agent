import json
import uuid
from pathlib import Path

import pytest

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document
from app.services import kg_service


async def _seed_indexed_doc(tmp_path, monkeypatch, client, auth_headers, suffix: str):
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path))
    me = await client.get("/api/v2/auth/me", headers=auth_headers)
    owner_id = me.json()["data"]["user_id"]
    doc_id = f"kgdoc-{suffix}"
    kg_data = {
        "doc_id": doc_id,
        "nodes": [
            {"id": "n1", "label": "Alice", "type": "PERSON", "attributes": {}},
            {"id": "n2", "label": "GraphRAG", "type": "TECH", "attributes": {}},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2", "relation": "USES"},
        ],
        "meta": {"total_nodes": 2, "total_edges": 1},
    }
    Path(tmp_path, f"{doc_id}.json").write_text(json.dumps(kg_data, ensure_ascii=False), encoding="utf-8")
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
                node_count=2,
                edge_count=1,
            )
        )
        await db.commit()
    return doc_id


async def test_add_node_requires_valid_dict_and_fields(tmp_path, monkeypatch, client, auth_headers):
    doc_id = await _seed_indexed_doc(tmp_path, monkeypatch, client, auth_headers, uuid.uuid4().hex[:8])

    for bad_op in (
        {"op": "add_node", "node": None},
        {"op": "add_node", "node": {"id": "", "label": "X", "type": "PERSON"}},
        {"op": "add_node", "node": {"id": "n3", "label": "   ", "type": "PERSON"}},
        {"op": "add_node", "node": {"id": "n3", "label": "X"}},
    ):
        resp = await client.patch(f"/api/v2/kg/{doc_id}", json={"operations": [bad_op]}, headers=auth_headers)
        assert resp.status_code == 422, resp.text
        assert resp.json()["detail"]["code"] == 4222


async def test_add_edge_generates_uuid_for_none_or_empty_id_and_rejects_dangling(tmp_path, monkeypatch, client, auth_headers):
    doc_id = await _seed_indexed_doc(tmp_path, monkeypatch, client, auth_headers, uuid.uuid4().hex[:8])

    # 悬空边应被拒绝
    bad_resp = await client.patch(
        f"/api/v2/kg/{doc_id}",
        json={"operations": [{"op": "add_edge", "edge": {"source": "n1", "target": "missing", "relation": "KNOWS"}}]},
        headers=auth_headers,
    )
    assert bad_resp.status_code == 422, bad_resp.text
    assert bad_resp.json()["detail"]["code"] == 4222

    # 显式 id=None 与 id="" 应自动生成 UUID，且同一批次新增节点+连边应通过
    ok_resp = await client.patch(
        f"/api/v2/kg/{doc_id}",
        json={
            "operations": [
                {"op": "add_node", "node": {"id": "n3", "label": "Bob", "type": "PERSON"}},
                {"op": "add_edge", "edge": {"id": None, "source": "n1", "target": "n3", "relation": "KNOWS"}},
                {"op": "add_edge", "edge": {"id": "   ", "source": "n3", "target": "n2", "relation": "BUILDS"}},
            ]
        },
        headers=auth_headers,
    )
    assert ok_resp.status_code == 200, ok_resp.text
    assert ok_resp.json()["data"]["applied_ops"] == 3

    saved = json.loads(Path(tmp_path, f"{doc_id}.json").read_text(encoding="utf-8"))
    edge_ids = [e["id"] for e in saved["edges"]]
    assert len(edge_ids) == 3
    assert all(isinstance(eid, str) and eid.strip() for eid in edge_ids)


async def test_update_edge_rejects_dangling_target_and_blank_id(tmp_path, monkeypatch, client, auth_headers):
    doc_id = await _seed_indexed_doc(tmp_path, monkeypatch, client, auth_headers, uuid.uuid4().hex[:8])

    for patch in ({"source": "ghost"}, {"target": "ghost"}, {"id": ""}, {"id": None}):
        resp = await client.patch(
            f"/api/v2/kg/{doc_id}",
            json={"operations": [{"op": "update_edge", "edge_id": "e1", "patch": patch}]},
            headers=auth_headers,
        )
        assert resp.status_code == 422, resp.text
        assert resp.json()["detail"]["code"] == 4222
