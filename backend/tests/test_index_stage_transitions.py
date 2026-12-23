"""index_service 阶段状态流转、任务强引用、重索引清理旧媒体与 DOCUMENT meta 同步测试。"""
import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal, Base, engine
from app.models.db_models import Document, IndexTask, User
from app.services import index_service, media_store


@pytest.fixture
async def _db_session():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        yield session


@pytest.mark.asyncio
async def test_stage_transitions_and_pending_task_tracking(tmp_path, monkeypatch, _db_session):
    db = _db_session
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path / "chunks"))
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", True)

    user = User(user_id="u_idx_1", username="u_idx_1", email="u_idx_1@example.com", password_hash="x")
    doc = Document(
        doc_id="doc_idx_1",
        owner_id="u_idx_1",
        filename="a.txt",
        original_name="a.txt",
        file_format="TXT",
        status="uploaded",
        file_path=str(tmp_path / "a.txt"),
    )
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    db.add_all([user, doc])
    await db.commit()

    created_coros = []
    real_create_task = asyncio.create_task

    def _spy_task(coro):
        t = real_create_task(coro)
        created_coros.append(t)
        return t

    monkeypatch.setattr(index_service.asyncio, "create_task", _spy_task)

    task = await index_service.start_index_task(db, "doc_idx_1", "u_idx_1")
    stages_init = json.loads(task.stages_json)
    assert stages_init[0]["status"] == "running"
    assert stages_init[1]["status"] == "pending"
    assert created_coros and created_coros[0] in index_service._PENDING_TASKS

    ok = await index_service._advance_stage(db, task.task_id, 0)
    assert ok is True
    await db.refresh(task)
    stages_after_0 = json.loads(task.stages_json)
    assert stages_after_0[0]["status"] == "done"
    assert stages_after_0[1]["status"] == "running"

    await asyncio.gather(*created_coros, return_exceptions=True)
    await asyncio.sleep(0)
    assert created_coros[0] not in index_service._PENDING_TASKS


@pytest.mark.asyncio
async def test_fail_task_marks_active_stage_failed(_db_session):
    db = _db_session
    user = User(user_id="u_idx_2", username="u_idx_2", email="u_idx_2@example.com", password_hash="x")
    doc = Document(
        doc_id="doc_idx_2",
        owner_id="u_idx_2",
        filename="b.txt",
        original_name="b.txt",
        file_format="TXT",
        status="indexing",
        file_path="/tmp/b.txt",
    )
    stages = [
        {"name": "parse", "label": "文档解析", "status": "done", "progress": 100},
        {"name": "markdown", "label": "Markdown转换", "status": "running", "progress": 0},
    ]
    task = IndexTask(
        task_id="task_fail_1",
        doc_id="doc_idx_2",
        status="indexing",
        progress=20,
        stages_json=json.dumps(stages, ensure_ascii=False),
    )
    db.add_all([user, doc, task])
    await db.commit()

    await index_service._fail_task(db, "doc_idx_2", "task_fail_1", "boom")
    await db.refresh(task)
    assert task.status == "failed"
    parsed = json.loads(task.stages_json)
    assert parsed[0]["status"] == "done"
    assert parsed[1]["status"] == "failed"


@pytest.mark.asyncio
async def test_reindex_cleans_stale_media_and_syncs_document_meta(tmp_path, monkeypatch, _db_session):
    db = _db_session
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path / "chunks"))
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", False)

    doc_id = "doc_reindex_1"
    stale_dir = media_store.media_root(doc_id) / "tables"
    stale_dir.mkdir(parents=True, exist_ok=True)
    stale_table = stale_dir / "old.json"
    stale_table.write_text("{}", encoding="utf-8")
    stale_cl = Path(settings.CHUNKS_DIR) / f"{doc_id}.content_list.json"
    stale_cl.parent.mkdir(parents=True, exist_ok=True)
    stale_cl.write_text("[]", encoding="utf-8")
    Path(settings.KG_DIR).mkdir(parents=True, exist_ok=True)

    user = User(user_id="u_idx_3", username="u_idx_3", email="u_idx_3@example.com", password_hash="x")
    src_file = tmp_path / "c.pdf"
    src_file.write_bytes(b"%PDF-1.4")
    doc = Document(
        doc_id=doc_id,
        owner_id="u_idx_3",
        filename="c.pdf",
        original_name="c.pdf",
        file_format="PDF",
        status="indexing",
        file_path=str(src_file),
    )
    task = IndexTask(
        task_id="task_reindex_1",
        doc_id=doc_id,
        status="indexing",
        progress=0,
        stages_json=json.dumps([{"name": s["name"], "label": s["label"], "status": "pending", "progress": 0} for s in index_service.STAGES]),
    )
    db.add_all([user, doc, task])
    await db.commit()

    async def _fake_secret(_db, _uid, provider):
        return "mineru-key" if provider == "mineru" else None

    async def _fake_extract_pdf(_key, _path, filename=None):
        return {"content_list": [{"type": "text", "content": "正文", "page_idx": 0}], "markdown": "正文", "page_count": 1, "zip_bytes": None}

    monkeypatch.setattr(index_service.key_vault_service, "get_verified_secret_or_none", _fake_secret)
    monkeypatch.setattr(index_service.mineru_service, "extract_pdf", _fake_extract_pdf)
    monkeypatch.setattr(index_service.notification_service, "notify_index_event", lambda *a, **kw: asyncio.sleep(0))
    monkeypatch.setattr(index_service.webhook_service, "dispatch_event", lambda *a, **kw: asyncio.sleep(0))

    await index_service._run_pipeline(doc_id, "task_reindex_1", "c.pdf", str(src_file), "PDF", "u_idx_3")

    assert not stale_table.exists()
    kg = json.loads((Path(settings.KG_DIR) / f"{doc_id}.json").read_text(encoding="utf-8"))
    assert len(kg["nodes"]) == 1
    assert kg["meta"]["total_nodes"] == 1
    assert kg["meta"]["total_edges"] == len(kg["edges"])
