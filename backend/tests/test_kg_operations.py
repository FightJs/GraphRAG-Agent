"""Regression tests for PATCH /api/v2/kg/{doc_id} payload and file guards."""
import json
from pathlib import Path

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document


async def _create_indexed_doc(client, auth_headers, kg_dir: Path, write_kg: bool = True) -> str:
    me = await client.get("/api/v2/auth/me", headers=auth_headers)
    assert me.status_code == 200
    owner_id = me.json()["data"]["user_id"]

    up = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("kg_ops.pdf", b"%PDF-1.4 kg ops", "application/pdf")},
        headers=auth_headers,
    )
    assert up.status_code == 201
    doc_id = up.json()["data"]["doc_id"]

    async with AsyncSessionLocal() as db:
        doc = await db.get(Document, doc_id)
        assert doc is not None
        doc.status = "indexed"
        doc.node_count = 2
        doc.edge_count = 0
        await db.commit()

    if write_kg:
        kg_dir.mkdir(parents=True, exist_ok=True)
        kg = {
            "doc_id": doc_id,
            "nodes": [
                {"id": "n1", "label": "Alice", "type": "PERSON", "attributes": {}},
                {"id": "n2", "label": "Python", "type": "SKILL", "attributes": {}},
            ],
            "edges": [],
            "meta": {"total_nodes": 2, "total_edges": 0},
        }
        (kg_dir / f"{doc_id}.json").write_text(json.dumps(kg), encoding="utf-8")
    return doc_id


async def test_kg_operations_reject_null_payloads_and_missing_file(client, auth_headers, tmp_path, monkeypatch):
    kg_dir = tmp_path / "kg"
    monkeypatch.setattr(settings, "KG_DIR", str(kg_dir))

    missing_file_doc = await _create_indexed_doc(client, auth_headers, kg_dir, write_kg=False)
    r_missing = await client.patch(
        f"/api/v2/kg/{missing_file_doc}",
        json={"operations": [{"op": "delete_node", "node_id": "n1"}]},
        headers=auth_headers,
    )
    assert r_missing.status_code == 404
    assert r_missing.json()["detail"]["code"] == 4043

    doc_id = await _create_indexed_doc(client, auth_headers, kg_dir, write_kg=True)

    invalid_ops = [
        {"op": "add_node"},
        {"op": "add_node", "node": {"label": "NoId"}},
        {"op": "update_node", "node_id": "n1"},
        {"op": "delete_node"},
        {"op": "add_edge"},
        {"op": "add_edge", "edge": {"source": "n1"}},
        {"op": "update_edge", "edge_id": "e1"},
        {"op": "delete_edge"},
    ]
    for op in invalid_ops:
        resp = await client.patch(
            f"/api/v2/kg/{doc_id}",
            json={"operations": [op]},
            headers=auth_headers,
        )
        assert resp.status_code == 422, f"Expected 422 for {op}, got {resp.status_code}"
        assert resp.json()["detail"]["code"] == 4222

    # add_edge with id=None generates a UUID; update_node ignores attempts to overwrite id
    r_ok = await client.patch(
        f"/api/v2/kg/{doc_id}",
        json={
            "operations": [
                {"op": "add_edge", "edge": {"id": None, "source": "n1", "target": "n2", "relation": "掌握"}},
                {"op": "update_node", "node_id": "n1", "patch": {"id": "hijacked", "label": "Alice Updated"}},
            ]
        },
        headers=auth_headers,
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["data"]["applied_ops"] == 2

    kg_saved = (await client.get(f"/api/v1/kg/{doc_id}", headers=auth_headers)).json()["data"]
    node_ids = {n["id"] for n in kg_saved["nodes"]}
    assert "n1" in node_ids and "hijacked" not in node_ids
    assert any(n["id"] == "n1" and n["label"] == "Alice Updated" for n in kg_saved["nodes"])
    assert len(kg_saved["edges"]) == 1
    assert isinstance(kg_saved["edges"][0]["id"], str) and len(kg_saved["edges"][0]["id"]) > 0
