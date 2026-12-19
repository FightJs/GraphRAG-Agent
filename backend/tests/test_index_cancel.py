import json
import uuid
from pathlib import Path

import pytest

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document, IndexTask, User
from app.services import index_service


async def _create_doc_and_task(doc_status: str = "indexing", task_status: str = "indexing") -> tuple[str, str, str]:
    suffix = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as db:
        user = User(
            user_id=str(uuid.uuid4()),
            username=f"idx_u_{suffix}",
            email=f"idx_u_{suffix}@example.test",
            password_hash="unused",
        )
        db.add(user)
        doc_id = str(uuid.uuid4())
        up_dir = Path(settings.UPLOAD_DIR) / doc_id
        up_dir.mkdir(parents=True, exist_ok=True)
        fpath = up_dir / f"{doc_id}.txt"
        fpath.write_text("hello graphrag", encoding="utf-8")
        doc = Document(
            doc_id=doc_id,
            owner_id=user.user_id,
            filename=f"{doc_id}.txt",
            original_name="sample.txt",
            file_format="TXT",
            status=doc_status,
            file_path=str(fpath),
            file_size=14,
        )
        db.add(doc)
        stages = [{"name": s["name"], "label": s["label"], "status": "running", "progress": 0} for s in index_service.STAGES]
        task_id = str(uuid.uuid4())
        task = IndexTask(
            task_id=task_id,
            doc_id=doc_id,
            status=task_status,
            progress=20,
            stages_json=json.dumps(stages, ensure_ascii=False),
        )
        db.add(task)
        await db.commit()
        return user.user_id, doc_id, task_id


@pytest.mark.asyncio
async def test_cancel_orphaned_task_finalizes_immediately_and_unblocks_doc():
    owner_id, doc_id, task_id = await _create_doc_and_task()
    index_service._active_tasks.discard(task_id)
    index_service._cancelled_tasks.discard(task_id)

    async with AsyncSessionLocal() as db:
        res = await index_service.cancel_task(db, task_id, owner_id)
        assert res == {"task_id": task_id, "status": "cancelled"}

    async with AsyncSessionLocal() as db:
        task = await db.get(IndexTask, task_id)
        doc = await db.get(Document, doc_id)
        assert task.status == "cancelled"
        assert doc.status == "cancelled"


@pytest.mark.asyncio
async def test_pipeline_honors_cancellation_requested_during_stage4(monkeypatch):
    owner_id, doc_id, task_id = await _create_doc_and_task()
    orig_advance = index_service._advance_stage
    notified = []

    async def advance_and_cancel_at_last(db, tid, index):
        ok = await orig_advance(db, tid, index)
        if tid == task_id and index == 4:
            index_service._cancelled_tasks.add(tid)
        return ok

    async def fake_notify(*args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(index_service, "_advance_stage", advance_and_cancel_at_last)
    monkeypatch.setattr(index_service, "_notify_index_result", fake_notify)
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", True)

    fpath = str(Path(settings.UPLOAD_DIR) / doc_id / f"{doc_id}.txt")
    await index_service._run_pipeline(doc_id, task_id, "sample.txt", fpath, "TXT", owner_id)

    assert task_id not in index_service._active_tasks
    assert task_id not in index_service._cancelled_tasks
    assert notified == []
    async with AsyncSessionLocal() as db:
        task = await db.get(IndexTask, task_id)
        doc = await db.get(Document, doc_id)
        assert task.status == "cancelled"
        assert doc.status == "cancelled"


@pytest.mark.asyncio
async def test_cancel_route_handles_value_error_without_code_prefix(monkeypatch):
    from httpx import ASGITransport, AsyncClient
    from app.dependencies import require_provider_readiness
    from app.main import app
    from app.routers import index as index_router

    suffix = uuid.uuid4().hex[:8]
    dummy_user = User(
        user_id=str(uuid.uuid4()),
        username=f"idx_rt_{suffix}",
        email=f"idx_rt_{suffix}@example.test",
        password_hash="unused",
    )

    async def override_ready():
        return dummy_user

    async def override_user():
        return dummy_user

    async def boom_cancel(*args, **kwargs):
        raise ValueError("cancel failed without prefix")

    app.dependency_overrides[require_provider_readiness] = override_ready
    app.dependency_overrides[index_router.get_current_user] = override_user
    monkeypatch.setattr(index_service, "cancel_task", boom_cancel)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/api/v1/index/tasks/t-123/cancel")
            assert resp.status_code == 400
            assert resp.json()["detail"] == {"code": 4003, "msg": "cancel failed without prefix"}
    finally:
        app.dependency_overrides.clear()

