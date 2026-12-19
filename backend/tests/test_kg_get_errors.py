from types import SimpleNamespace

import pytest

from app.config import settings
from app.routers.kg import _http_error
from app.services import kg_service


class _FakeResult:
    def __init__(self, doc):
        self._doc = doc

    def scalar_one_or_none(self):
        return self._doc


class _FakeDB:
    def __init__(self, doc):
        self._doc = doc

    async def execute(self, *_args, **_kwargs):
        return _FakeResult(self._doc)


@pytest.mark.asyncio
async def test_get_kg_rejects_corrupt_json(tmp_path, monkeypatch):
    kg_dir = tmp_path / "kg"
    kg_dir.mkdir(parents=True, exist_ok=True)
    (kg_dir / "doc-1.json").write_text("{bad", encoding="utf-8")
    monkeypatch.setattr(settings, "KG_DIR", str(kg_dir))

    db = _FakeDB(SimpleNamespace(doc_id="doc-1", owner_id="u-1", status="indexed"))
    with pytest.raises(ValueError, match=r"^5004:"):
        await kg_service.get_kg(db, "doc-1", "u-1")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_get_kg_rejects_non_dict_json(tmp_path, monkeypatch):
    kg_dir = tmp_path / "kg"
    kg_dir.mkdir(parents=True, exist_ok=True)
    (kg_dir / "doc-2.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(settings, "KG_DIR", str(kg_dir))

    db = _FakeDB(SimpleNamespace(doc_id="doc-2", owner_id="u-1", status="indexed"))
    with pytest.raises(ValueError, match=r"^5004:"):
        await kg_service.get_kg(db, "doc-2", "u-1")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_get_kg_rejects_invalid_utf8(tmp_path, monkeypatch):
    kg_dir = tmp_path / "kg"
    kg_dir.mkdir(parents=True, exist_ok=True)
    (kg_dir / "doc-3.json").write_bytes(b"\xff\xfe{\"nodes\":[]}")
    monkeypatch.setattr(settings, "KG_DIR", str(kg_dir))

    db = _FakeDB(SimpleNamespace(doc_id="doc-3", owner_id="u-1", status="indexed"))
    with pytest.raises(ValueError, match=r"^5004:"):
        await kg_service.get_kg(db, "doc-3", "u-1")  # type: ignore[arg-type]


def test_kg_router_http_error_mapping():
    e500 = _http_error(ValueError("5004:KG数据已损坏"))
    assert e500.status_code == 500
    assert e500.detail == {"code": 5004, "msg": "KG数据已损坏"}

    e403 = _http_error(ValueError("4031:无权限编辑该文档的知识图谱"))
    assert e403.status_code == 403

    e422 = _http_error(ValueError("4222:op字段值非法"))
    assert e422.status_code == 422

    e404 = _http_error(ValueError("4043:KG数据不存在"))
    assert e404.status_code == 404

    efallback = _http_error(ValueError("unexpected kg error"))
    assert efallback.status_code == 404
    assert efallback.detail == {"code": 4000, "msg": "unexpected kg error"}
