import json

import pytest

from app.config import settings
from app.services import media_store


@pytest.fixture
def isolated_media_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path))
    return tmp_path


def test_direct_path_helpers_reject_traversal_and_unsafe_ids(isolated_media_dir):
    for bad_id in ("", ".", "..", "../secret", "../../other/tables/t1", "/etc/passwd", "a/b", "a\\b", "t1 "):
        with pytest.raises(ValueError):
            media_store.table_json_path("doc1", bad_id)
        with pytest.raises(ValueError):
            media_store.image_meta_path("doc1", bad_id)
        with pytest.raises(ValueError):
            media_store.image_path("doc1", bad_id, "png")

    with pytest.raises(ValueError):
        media_store.image_path("doc1", "img_01", "../png")


def test_expand_placeholders_blocks_cross_doc_traversal(isolated_media_dir):
    other_table = isolated_media_dir / "other_doc" / "tables" / "secret.json"
    other_table.parent.mkdir(parents=True, exist_ok=True)
    other_table.write_text(
        json.dumps({"summary": "TOP_SECRET_TABLE", "headers": ["k"], "rows": [["v"]]}),
        encoding="utf-8",
    )

    other_image = isolated_media_dir / "other_doc" / "images" / "secret.meta.json"
    other_image.parent.mkdir(parents=True, exist_ok=True)
    other_image.write_text(
        json.dumps({"final_text": "TOP_SECRET_IMAGE", "caption": "secret"}),
        encoding="utf-8",
    )

    # 正常同文档产物
    own_table = media_store.table_json_path("doc_a", "t1")
    own_table.parent.mkdir(parents=True, exist_ok=True)
    own_table.write_text(
        json.dumps({"summary": "合法表格摘要", "headers": ["列1"], "rows": [["值1"]]}),
        encoding="utf-8",
    )
    own_image = media_store.image_meta_path("doc_a", "img-1.fig2")
    own_image.parent.mkdir(parents=True, exist_ok=True)
    own_image.write_text(
        json.dumps({"final_text": "合法图片内容", "caption": "图注1"}),
        encoding="utf-8",
    )

    text = (
        "偷读表格={{TABLE:../../other_doc/tables/secret}} "
        "偷读图片={{IMAGE:../../other_doc/images/secret}} "
        "绝对路径={{TABLE:/etc/passwd}} "
        "合法表格={{TABLE:t1}} "
        "合法图片={{IMAGE:img-1.fig2}}"
    )
    expanded = media_store.expand_placeholders("doc_a", text)

    assert "TOP_SECRET_TABLE" not in expanded
    assert "TOP_SECRET_IMAGE" not in expanded
    assert "合法表格摘要" in expanded
    assert "合法图片内容" in expanded
    assert "图注1" in expanded
