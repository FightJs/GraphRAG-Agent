from app.config import settings
from app.services import media_store


def test_expand_placeholders_guards_non_dict_table_and_image_json(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))
    doc_id = "doc12345"
    tbl = media_store.table_json_path(doc_id, "tbl_0")
    tbl.parent.mkdir(parents=True, exist_ok=True)
    tbl.write_text("[]", encoding="utf-8")

    img = media_store.image_meta_path(doc_id, "img_0")
    img.parent.mkdir(parents=True, exist_ok=True)
    img.write_text('["not-a-dict"]', encoding="utf-8")

    expanded = media_store.expand_placeholders(doc_id, "A {{TABLE:tbl_0}} B {{IMAGE:img_0}}")
    assert expanded == "A  B [图片 img_0]"


def test_ensure_and_find_document_node_guard_none_and_non_dict_entries():
    kg = {"nodes": None, "edges": None, "meta": "bad"}
    ensured = media_store.ensure_document_node(kg, "doc12345", original_name="sample.pdf")
    assert isinstance(ensured["nodes"], list)
    assert isinstance(ensured["edges"], list)
    assert isinstance(ensured["meta"], dict)
    assert ensured["nodes"][0]["id"] == "doc_doc12345"

    mixed = {"nodes": ["bad", {"id": "doc_custom", "type": "DOCUMENT"}]}
    ensured_mixed = media_store.ensure_document_node(mixed, "doc12345", original_name="sample.pdf")
    assert len(ensured_mixed["nodes"]) == 2
    assert media_store.find_document_node_id(mixed, "doc12345") == "doc_custom"
    assert media_store.find_document_node_id(["not-a-dict"], "doc12345") is None
