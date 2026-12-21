"""Regression tests for QARecord FK unlinking on deletion and deleted-doc pipeline termination."""
import uuid
from pathlib import Path
from sqlalchemy import select, text

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document, KnowledgeBase, Notification, QARecord, User
from app.services import document_service, index_service, kb_service


async def _create_user_kb_doc(db, suffix: str):
    user = User(
        username=f"deluser_{suffix[:12]}",
        email=f"deluser_{suffix}@test.local",
        password_hash="hashed",
    )
    db.add(user)
    await db.flush()

    kb = KnowledgeBase(kb_id=str(uuid.uuid4()), owner_id=user.user_id, name=f"kb_{suffix[:8]}")
    db.add(kb)
    await db.flush()

    doc = Document(
        doc_id=str(uuid.uuid4()),
        kb_id=kb.kb_id,
        owner_id=user.user_id,
        filename="sample.txt",
        original_name="sample.txt",
        file_format="TXT",
        file_path=f"/tmp/sample_{suffix}.txt",
        status="uploaded",
    )
    db.add(doc)
    await db.flush()
    return user, kb, doc


async def test_delete_doc_unlinks_qa_records_with_fk_enabled():
    suffix = uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        await db.execute(text("PRAGMA foreign_keys = ON"))
        user, kb, doc = await _create_user_kb_doc(db, suffix)
        qa = QARecord(
            query_id=str(uuid.uuid4()),
            doc_id=doc.doc_id,
            kb_id=kb.kb_id,
            user_id=user.user_id,
            question="Q?",
            answer="A.",
        )
        db.add(qa)
        await db.commit()

        await document_service.delete_doc(db, doc.doc_id, user.user_id)

        refreshed = await db.get(QARecord, qa.query_id)
        assert refreshed is not None
        assert refreshed.doc_id is None
        assert refreshed.kb_id == kb.kb_id


async def test_delete_kb_unlinks_qa_records_with_fk_enabled():
    suffix = uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        await db.execute(text("PRAGMA foreign_keys = ON"))
        user, kb, doc = await _create_user_kb_doc(db, suffix)
        qa = QARecord(
            query_id=str(uuid.uuid4()),
            doc_id=doc.doc_id,
            kb_id=kb.kb_id,
            user_id=user.user_id,
            question="KB Q?",
            answer="KB A.",
        )
        db.add(qa)
        await db.commit()

        deleted_count = await kb_service.delete_kb(db, kb.kb_id, user.user_id)
        assert deleted_count == 1

        refreshed = await db.get(QARecord, qa.query_id)
        assert refreshed is not None
        assert refreshed.doc_id is None
        assert refreshed.kb_id is None


async def test_pipeline_aborts_silently_when_document_deleted_mid_run(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path / "chunks"))
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", True)

    suffix = uuid.uuid4().hex
    doc_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        user = User(
            username=f"pipe_{suffix[:12]}",
            email=f"pipe_{suffix}@test.local",
            password_hash="hashed",
        )
        db.add(user)
        await db.commit()
        user_id = user.user_id

    # Run pipeline for non-existent / already-deleted doc_id
    await index_service._run_pipeline(
        doc_id=doc_id,
        task_id=task_id,
        original_name="deleted.pdf",
        file_path=str(tmp_path / "deleted.pdf"),
        file_format="PDF",
        owner_id=user_id,
    )

    assert not (Path(settings.CHUNKS_DIR) / f"{doc_id}.json").exists()
    assert not (Path(settings.KG_DIR) / f"{doc_id}.json").exists()
    async with AsyncSessionLocal() as db:
        notifs = (
            await db.execute(
                select(Notification).where(
                    Notification.user_id == user_id,
                    Notification.related_id == doc_id,
                )
            )
        ).scalars().all()
        assert notifs == []
