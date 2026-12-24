import json
import uuid
from pathlib import Path

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document, User
from app.services import kg_service


async def test_apply_kg_operations_preserves_existing_meta_and_syncs_media_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    Path(settings.KG_DIR).mkdir(parents=True, exist_ok=True)

    doc_id = str(uuid.uuid4())
    suffix = uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        user = User(
            username=f"kgu{suffix[:12]}",
            email=f"kgu-{suffix}@example.test",
            password_hash="not-used",
        )
        db.add(user)
        await db.flush()
        doc = Document(
            doc_id=doc_id,
            owner_id=user.user_id,
            filename="demo.pdf",
            original_name="demo.pdf",
            file_format="PDF",
            status="indexed",
            file_path="/tmp/demo.pdf",
            file_size=10,
            node_count=3,
            edge_count=0,
        )
        db.add(doc)
        await db.commit()

        kg_payload = {
            "doc_id": doc_id,
            "nodes": [
                {"id": "n1", "label": "概念A", "type": "CONCEPT", "attributes": {}},
                {"id": "tbl_1", "label": "表1", "type": "TABLE", "attributes": {}},
                {"id": "img_1", "label": "图1", "type": "IMAGE", "attributes": {}},
            ],
            "edges": [],
            "meta": {
                "created_at": "2026-12-01T00:00:00Z",
                "table_count": 1,
                "image_count": 1,
                "total_nodes": 3,
                "total_edges": 0,
            },
        }
        Path(settings.KG_DIR, f"{doc_id}.json").write_text(
            json.dumps(kg_payload, ensure_ascii=False), encoding="utf-8"
        )

        res = await kg_service.apply_kg_operations(
            db,
            doc_id,
            user.user_id,
            [
                {"op": "delete_node", "node_id": "tbl_1"},
                {"op": "add_node", "node": {"id": "n2", "label": "概念B", "type": "CONCEPT", "attributes": {}}},
            ],
        )

    meta = res["meta"]
    assert meta["created_at"] == "2026-12-01T00:00:00Z"
    assert meta["last_edited_at"]
    assert meta["total_nodes"] == 3
    assert meta["table_count"] == 0
    assert meta["image_count"] == 1
