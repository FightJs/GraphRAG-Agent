from __future__ import annotations

import io
import builtins
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.datastructures import UploadFile

from app.config import settings
from app.services import document_service


class _FakeDb:
    def __init__(self, fail_commit: bool = False, fail_refresh: bool = False):
        self.added = []
        self.fail_commit = fail_commit
        self.fail_refresh = fail_refresh

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        if self.fail_commit:
            raise RuntimeError("db commit failed")

    async def refresh(self, obj):
        if self.fail_refresh:
            raise RuntimeError("db refresh failed")
        return None


@pytest.mark.asyncio
async def test_save_upload_oversize_does_not_create_orphan_dir(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))
    monkeypatch.setattr(document_service, "MAX_FILE_SIZE", 16)

    up = UploadFile(filename="big.txt", file=io.BytesIO(b"x" * 32))
    with pytest.raises(ValueError, match="5002:"):
        await document_service.save_upload(_FakeDb(), up, "user-1")

    assert list(upload_root.iterdir()) == []


@pytest.mark.asyncio
async def test_save_upload_cleans_partial_dir_when_file_write_fails(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))
    real_open = builtins.open

    def fail_upload_open(path, *args, **kwargs):
        if Path(path).parent.parent == upload_root:
            raise OSError("disk full")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fail_upload_open)
    up = UploadFile(filename="ok.txt", file=io.BytesIO(b"hello"))
    with pytest.raises(OSError, match="disk full"):
        await document_service.save_upload(_FakeDb(), up, "user-1")

    assert list(upload_root.iterdir()) == []


@pytest.mark.asyncio
async def test_save_upload_cleans_up_dir_on_db_error(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    up = UploadFile(filename="ok.txt", file=io.BytesIO(b"hello"))
    with pytest.raises(RuntimeError, match="db commit failed"):
        await document_service.save_upload(_FakeDb(fail_commit=True), up, "user-1")

    assert list(upload_root.iterdir()) == []


@pytest.mark.asyncio
async def test_save_upload_keeps_file_when_refresh_fails_after_commit(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    up = UploadFile(filename="ok.txt", file=io.BytesIO(b"hello"))
    with pytest.raises(RuntimeError, match="db refresh failed"):
        await document_service.save_upload(_FakeDb(fail_refresh=True), up, "user-1")

    saved_dirs = list(upload_root.iterdir())
    assert len(saved_dirs) == 1
    assert list(saved_dirs[0].iterdir())[0].read_bytes() == b"hello"


@pytest.mark.asyncio
async def test_save_upload_succeeds_for_valid_file(tmp_path, monkeypatch):
    upload_root = tmp_path / "uploads"
    upload_root.mkdir()
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(upload_root))

    up = UploadFile(filename="note.md", file=io.BytesIO(b"# Title\n"))
    doc = await document_service.save_upload(_FakeDb(), up, "user-1", kb_id="kb-1")

    assert doc.original_name == "note.md"
    assert doc.file_format == "MD"
    assert doc.file_size == 8
    assert Path(doc.file_path).read_bytes() == b"# Title\n"
