import pytest

from app.services import image_service
from app.services.image_asset_service import ImageAsset


@pytest.mark.asyncio
async def test_process_one_normalizes_list_img_path_for_missing_and_present_asset(tmp_path):
    doc_id = "12345678-aaaa-bbbb-cccc-000000000000"
    meta_missing = await image_service._process_one(
        doc_id=doc_id,
        seq=0,
        block={"type": "image", "img_path": ["images/fig1.png", "images/fig1_alt.png"], "page_idx": 0},
        content_list=[],
        assets={},
        vlm_key=None,
        budget=None,
    )
    assert meta_missing["status"] == "missing_asset"
    assert isinstance(meta_missing["origin_relpath"], str)
    assert meta_missing["origin_relpath"] == "images/fig1.png images/fig1_alt.png"

    small_img = tmp_path / "tiny.png"
    from PIL import Image
    Image.new("RGB", (4, 4), color="white").save(small_img)
    asset = ImageAsset(
        image_id=image_service.make_image_id(doc_id, 1),
        local_path=small_img,
        origin_relpath="",
        width=4,
        height=4,
        ext="png",
    )
    meta_small = await image_service._process_one(
        doc_id=doc_id,
        seq=1,
        block={"type": "image", "img_path": ["images/tiny.png"], "page_idx": 1},
        content_list=[],
        assets={asset.image_id: asset},
        vlm_key=None,
        budget=None,
    )
    assert meta_small["status"] == "skipped"
    assert meta_small["origin_relpath"] == "images/tiny.png"


def test_image_node_label_handles_non_string_caption_and_attach_to_kg_preserves_seq():
    doc_id = "abcdef12-0000-0000-0000-000000000000"
    assert image_service.image_node_label({"caption_raw": ["图1", "系统架构"]}, 2) == "图1 系统架构"

    metas = [
        {
            "image_id": "img_abcdef12_0003",
            "doc_id": doc_id,
            "page_idx": 4,
            "status": "ok",
            "final_text": "架构说明",
            "final_kind": "ocr_text",
            "caption_raw": "",
            "route": {"decision": "ocr", "image_kind": "diagram"},
        }
    ]
    kg = image_service.attach_to_kg({"doc_id": doc_id, "nodes": [], "edges": []}, metas, doc_id, "doc.pdf")
    img_nodes = [n for n in kg["nodes"] if n["type"] == "IMAGE"]
    has_edges = [e for e in kg["edges"] if e["relation"] == "HAS_IMAGE"]
    assert len(img_nodes) == 1
    assert img_nodes[0]["id"] == "image_abcdef12_0003"
    assert img_nodes[0]["label"] == "第5页图片#3"
    assert has_edges[0]["id"] == "image_edge_abcdef12_0003"
    assert has_edges[0]["target"] == "image_abcdef12_0003"
