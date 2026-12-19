import json
import uuid
from pathlib import Path

import pytest

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.db_models import Document, User
from app.services import key_vault_service, llm_client, qa_service


async def _seed_indexed_doc(doc_id: str | None = None, original_name: str = "report.pdf") -> tuple[str, str]:
    suffix = uuid.uuid4().hex[:8]
    doc_id = doc_id or str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        user = User(
            user_id=str(uuid.uuid4()),
            username=f"qa_u_{suffix}",
            email=f"qa_u_{suffix}@example.test",
            password_hash="unused",
        )
        db.add(user)
        doc = Document(
            doc_id=doc_id,
            owner_id=user.user_id,
            filename=f"{doc_id}.pdf",
            original_name=original_name,
            file_format="PDF",
            status="indexed",
            file_path=f"/tmp/{doc_id}.pdf",
            file_size=128,
        )
        db.add(doc)
        await db.commit()
        await key_vault_service.store_verified_key(db, user.user_id, "deepseek", "test-deepseek-key-1234")
        return user.user_id, doc_id


@pytest.mark.asyncio
async def test_qa_sync_and_stream_handle_corrupt_and_non_dict_kg(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path / "chunks"))
    Path(settings.KG_DIR).mkdir(parents=True, exist_ok=True)

    user_id, doc_id = await _seed_indexed_doc()
    kg_path = Path(settings.KG_DIR) / f"{doc_id}.json"

    # 1) Invalid UTF-8 bytes
    kg_path.write_bytes(b"\xff\xfe{bad")
    async with AsyncSessionLocal() as db:
        with pytest.raises(ValueError, match="5004:KG数据已损坏"):
            await qa_service.qa_sync(db, doc_id, "有什么技能", user_id)

        events = [ev async for ev in qa_service.qa_stream(db, doc_id, "有什么技能", user_id)]
        assert len(events) == 1
        assert events[0].startswith("event: error\n")
        payload = json.loads(events[0].split("data: ", 1)[1].strip())
        assert payload["code"] == 5004

    # 2) Valid JSON but non-dict root
    kg_path.write_text('["not", "a", "dict"]', encoding="utf-8")
    async with AsyncSessionLocal() as db:
        with pytest.raises(ValueError, match="5004:KG数据已损坏"):
            await qa_service.qa_sync(db, doc_id, "有什么技能", user_id)


@pytest.mark.asyncio
async def test_kb_qa_stream_survives_corrupt_kg_and_expands_media_placeholders(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path / "chunks"))
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", False)
    Path(settings.KG_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.CHUNKS_DIR).mkdir(parents=True, exist_ok=True)

    user_id, doc_id = await _seed_indexed_doc()
    # Corrupt KG should degrade safely in kb_qa_stream rather than crashing
    (Path(settings.KG_DIR) / f"{doc_id}.json").write_text("{corrupt", encoding="utf-8")

    table_id = f"tbl_{doc_id[:8]}_0000"
    table_path = Path(settings.MEDIA_DIR) / doc_id / "tables" / f"{table_id}.json"
    table_path.parent.mkdir(parents=True, exist_ok=True)
    table_path.write_text(
        json.dumps(
            {
                "table_id": table_id,
                "summary": "2025年营收增长20%",
                "headers": [["年份", "营收"]],
                "rows": [["2025", "120亿"]],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    chunks_path = Path(settings.CHUNKS_DIR) / f"{doc_id}.json"
    chunks_path.write_text(
        json.dumps(
            [{"text": f"财务概览如下：\n{{{{TABLE:{table_id}}}}}", "page_idx": 0, "chunk_index": 0}],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    captured_messages = []

    async def fake_stream(api_key, messages, **kwargs):
        captured_messages.append(messages)
        yield {"delta": "2025年营收120亿"}
        yield {"done": True, "usage": {"input_tokens": 10, "output_tokens": 8}}

    monkeypatch.setattr(llm_client, "llm_available", lambda k: True)
    monkeypatch.setattr(llm_client, "chat_stream", fake_stream)

    async with AsyncSessionLocal() as db:
        events = [
            ev
            async for ev in qa_service.kb_qa_stream(
                db, "kb-1", [doc_id], "2025年营收如何？", user_id, retrieval_mode="agentic"
            )
        ]

    assert any(ev.startswith("event: done\n") for ev in events)
    assert len(captured_messages) == 1
    user_prompt = captured_messages[0][1]["content"]
    assert "2025年营收增长20%" in user_prompt
    assert "120亿" in user_prompt
    assert f"{{{{TABLE:{table_id}}}}}" not in user_prompt
