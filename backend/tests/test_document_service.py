import uuid

import pytest

from app.database import AsyncSessionLocal
from app.models.db_models import Document, KnowledgeBase, User
from app.services import document_service


async def test_list_docs_does_not_leak_all_kbs_when_kb_id_is_blank():
    suffix = uuid.uuid4().hex
    async with AsyncSessionLocal() as db:
        user = User(
            username=f"docu{suffix[:12]}",
            email=f"docu-{suffix}@example.test",
            password_hash="not-used",
        )
        db.add(user)
        await db.flush()
        kb = KnowledgeBase(kb_id=str(uuid.uuid4()), name=f"kb-{suffix[:8]}", owner_id=user.user_id)
        db.add(kb)
        await db.flush()
        doc = Document(
            doc_id=str(uuid.uuid4()),
            kb_id=kb.kb_id,
            owner_id=user.user_id,
            filename="a.pdf",
            original_name="a.pdf",
            file_format="PDF",
            file_path="/tmp/a.pdf",
            file_size=10,
        )
        db.add(doc)
        await db.commit()

        assert await document_service.list_docs(db, user.user_id, "") == []
        assert await document_service.list_docs(db, user.user_id, "   ") == []
        trimmed = await document_service.list_docs(db, user.user_id, f" {kb.kb_id} ")
        assert [d.doc_id for d in trimmed] == [doc.doc_id]
        all_docs = await document_service.list_docs(db, user.user_id, None)
        assert [d.doc_id for d in all_docs] == [doc.doc_id]


async def test_get_doc_rejects_blank_doc_id():
    async with AsyncSessionLocal() as db:
        with pytest.raises(ValueError, match="4041"):
            await document_service.get_doc(db, "   ", "any-user")
