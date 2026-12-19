import pytest

from app.config import settings
from app.services import image_service, media_store


@pytest.mark.asyncio
async def test_process_one_normalizes_list_img_path(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))
    meta = await image_service._process_one(
        doc_id="doc12345",
        seq=0,
        block={"type": "image", "img_path": ["images/a.png", "images/b.png"], "page_idx": 0},
        content_list=[],
        assets={},
        vlm_key=None,
        budget=None,
    )
    assert meta["status"] == "missing_asset"
    assert meta["origin_relpath"] == "images/a.png images/b.png"


def test_load_all_metas_skips_non_dict_json(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))
    doc_id = "doc12345"
    img_dir = media_store.images_dir(doc_id)
    img_dir.mkdir(parents=True, exist_ok=True)
    (img_dir / "img_0.meta.json").write_text('{"image_id": "img_0"}', encoding="utf-8")
    (img_dir / "img_1.meta.json").write_text("[]", encoding="utf-8")
    (img_dir / "img_2.meta.json").write_text('"bad"', encoding="utf-8")
    (img_dir / "img_3.meta.json").write_text("{corrupt", encoding="utf-8")

    metas = image_service.load_all_metas(doc_id)
    assert metas == [{"image_id": "img_0"}]


def test_attach_to_kg_guards_non_dict_metas_route_and_nodes():
    kg = {
        "doc_id": "doc12345",
        "nodes": ["bad-node", {"id": "n1", "label": "Entity", "type": "CONCEPT"}],
        "edges": ["bad-edge"],
        "meta": {},
    }
    metas = [
        None,
        "bad-meta",
        {
            "image_id": "img_doc12345_0002",
            "status": "ok",
            "final_text": "架构图说明",
            "route": "invalid-route",
            "page_idx": 0,
        },
    ]
    out = image_service.attach_to_kg(kg, metas, doc_id="doc12345", original_name="demo.pdf")
    img_nodes = [n for n in out["nodes"] if n.get("type") == "IMAGE"]
    assert len(img_nodes) == 1
    assert img_nodes[0]["attributes"]["route"] == ""
    assert img_nodes[0]["attributes"]["image_kind"] == ""
