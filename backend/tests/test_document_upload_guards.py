import io

from app.config import settings
from app.routers.documents import _parse_value_error


async def test_empty_upload_rejected_without_orphan_dir(client, auth_headers, kb_id, tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

    resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
        data={"kb_id": kb_id},
        headers=auth_headers,
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == 5004
    assert list(upload_dir.iterdir()) == []


async def test_upload_sanitizes_path_traversal_filename(client, auth_headers, kb_id, tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

    resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("../../secret/report.txt", io.BytesIO(b"hello graphrag"), "text/plain")},
        data={"kb_id": kb_id},
        headers=auth_headers,
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["original_name"] == "report.txt"


async def test_batch_upload_rejects_empty_file_and_accepts_valid(client, auth_headers, kb_id, tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_dir))

    resp = await client.post(
        "/api/v2/documents/batch-upload",
        files=[
            ("files", ("empty.md", io.BytesIO(b""), "text/markdown")),
            ("files", ("ok.md", io.BytesIO(b"# Title"), "text/markdown")),
        ],
        data={"kb_id": kb_id},
        headers=auth_headers,
    )
    assert resp.status_code == 202
    data = resp.json()["data"]
    assert len(data["uploaded"]) == 1
    assert data["uploaded"][0]["filename"] == "ok.md"
    assert len(data["failed"]) == 1
    assert data["failed"][0]["filename"] == "empty.md"


def test_parse_value_error_handles_missing_colon():
    assert _parse_value_error(ValueError("unexpected error")) == (4000, "unexpected error")
    assert _parse_value_error(ValueError("abc:bad code")) == (4000, "abc:bad code")
    assert _parse_value_error(ValueError("5004:上传文件不能为空")) == (5004, "上传文件不能为空")
