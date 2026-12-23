"""qa_service 大小写不敏感实体召回与 kb_qa_stream doc_ids 去重测试。"""
import json
from pathlib import Path

import pytest

from app.config import settings
from app.database import AsyncSessionLocal, Base, engine
from app.models.db_models import Document, User
from app.services import qa_service


@pytest.fixture
async def _db_session():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        yield session


def test_select_kg_for_question_matches_case_insensitively():
    kg = {
        "nodes": [
            {"id": "n1", "label": "FastAPI", "type": "SKILL", "attributes": {"lang": "Python"}},
            {"id": "n2", "label": "PostgreSQL", "type": "SKILL", "attributes": {}},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2", "relation": "配合使用"},
        ],
    }
    sub = qa_service._select_kg_for_question(kg, "Does the project use fastapi?")
    labels = {n["label"] for n in sub["nodes"]}
    assert "FastAPI" in labels
    assert "PostgreSQL" in labels

    sub_attr = qa_service._select_kg_for_question(kg, "Any python experience?")
    assert any(n["label"] == "FastAPI" for n in sub_attr["nodes"])


@pytest.mark.asyncio
async def test_kb_qa_stream_deduplicates_doc_ids_before_auto_threshold(tmp_path, monkeypatch, _db_session):
    db = _db_session
    monkeypatch.setattr(settings, "KG_DIR", str(tmp_path / "kg"))
    monkeypatch.setattr(settings, "CHUNKS_DIR", str(tmp_path / "chunks"))
    monkeypatch.setattr(settings, "MOCK_EXTERNAL_SERVICES", True)
    Path(settings.KG_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.CHUNKS_DIR).mkdir(parents=True, exist_ok=True)

    user = User(user_id="u_qa_dedup", username="u_qa_dedup", email="u_qa_dedup@example.com", password_hash="x")
    doc = Document(
        doc_id="doc_dedup_1",
        owner_id="u_qa_dedup",
        filename="resume.pdf",
        original_name="resume.pdf",
        file_format="PDF",
        status="indexed",
        file_path="/tmp/resume.pdf",
    )
    db.add_all([user, doc])
    await db.commit()

    # 80 个节点：若未去重，重复 3 次 doc_id 会变成 240 > 200 并误切换为 agentic
    nodes = [{"id": f"n_{i}", "label": f"Node{i}", "type": "CONCEPT", "attributes": {}} for i in range(80)]
    (Path(settings.KG_DIR) / "doc_dedup_1.json").write_text(
        json.dumps({"doc_id": "doc_dedup_1", "nodes": nodes, "edges": []}, ensure_ascii=False),
        encoding="utf-8",
    )

    async def _fake_secret(*args, **kwargs):
        return "sk-mock"

    monkeypatch.setattr(qa_service.key_vault_service, "get_verified_secret", _fake_secret)

    events = []
    async for chunk in qa_service.kb_qa_stream(
        db,
        "kb_1",
        ["doc_dedup_1", "doc_dedup_1", "doc_dedup_1"],
        "Node1 是什么？",
        "u_qa_dedup",
        retrieval_mode="auto",
    ):
        events.append(chunk)

    done_raw = [e for e in events if e.startswith("event: done")][-1]
    payload = json.loads(done_raw.split("data: ", 1)[1])
    assert payload["retrieval_mode_used"] == "kg_only"
