"""Regression tests verifying DELETE /api/v2/kbs/{kb_id} cleans up document disk artifacts."""
import io
from pathlib import Path

from app.config import settings


async def test_delete_kb_removes_document_disk_artifacts(client, auth_headers, tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    media_dir = tmp_path / "media"
    kg_dir = tmp_path / "kg"
    chunks_dir = tmp_path / "chunks"
    for d in (upload_dir, media_dir, kg_dir, chunks_dir):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))
    monkeypatch.setattr(settings, "MEDIA_DIR", str(media_dir))
    monkeypatch.setattr(settings, "KG_DIR", str(kg_dir))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(chunks_dir))

    kb_resp = await client.post(
        "/api/v2/kbs",
        json={"name": "磁盘清理测试库", "description": "cleanup test"},
        headers=auth_headers,
    )
    assert kb_resp.status_code == 201
    kb_id = kb_resp.json()["data"]["kb_id"]

    doc_ids: list[str] = []
    for idx in range(2):
        up = await client.post(
            "/api/v1/documents/upload",
            files={"file": (f"cleanup_{idx}.pdf", io.BytesIO(b"%PDF-1.4 cleanup"), "application/pdf")},
            data={"kb_id": kb_id},
            headers=auth_headers,
        )
        assert up.status_code == 201
        doc_id = up.json()["data"]["doc_id"]
        doc_ids.append(doc_id)

        assert (upload_dir / doc_id).exists()
        (media_dir / doc_id / "images").mkdir(parents=True, exist_ok=True)
        (media_dir / doc_id / "images" / "img.png").write_bytes(b"png")
        (kg_dir / f"{doc_id}.json").write_text("{}", encoding="utf-8")
        (chunks_dir / f"{doc_id}.json").write_text("[]", encoding="utf-8")

    del_resp = await client.delete(f"/api/v2/kbs/{kb_id}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["data"]["deleted_docs"] == 2

    kb_get = await client.get(f"/api/v2/kbs/{kb_id}", headers=auth_headers)
    assert kb_get.status_code == 404

    for doc_id in doc_ids:
        doc_get = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert doc_get.status_code == 404
        assert not (Path(upload_dir) / doc_id).exists()
        assert not (Path(media_dir) / doc_id).exists()
        assert not (Path(kg_dir) / f"{doc_id}.json").exists()
        assert not (Path(chunks_dir) / f"{doc_id}.json").exists()
