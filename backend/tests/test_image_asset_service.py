import io
import zipfile
import zlib

import pytest
from PIL import Image

from app.config import settings
from app.services import image_asset_service


@pytest.fixture(autouse=True)
def _media_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path / "media"))
    yield


def _png_bytes(width: int = 120, height: int = 80) -> bytes:
    img = Image.new("RGB", (width, height), (10, 120, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_lookup_zip_member_ignores_macosx_appledouble_and_directories():
    names = [
        "__MACOSX/",
        "__MACOSX/images/",
        "__MACOSX/images/._fig1.png",
        "__MACOSX/images/fig1.png",
        "images/",
        "images/fig1.png/",
        "images/._fig1.png",
        "task123/images/fig1.png",
    ]
    assert image_asset_service._lookup_zip_member(names, "images/fig1.png") == "task123/images/fig1.png"
    assert image_asset_service._lookup_zip_member(["__MACOSX/images/._fig1.png", "images/"], "images/fig1.png") is None


@pytest.mark.parametrize("exc_cls", [zipfile.BadZipFile, zlib.error, RuntimeError])
def test_ensure_zip_assets_skips_corrupt_member_and_continues(monkeypatch, exc_cls):
    buf = io.BytesIO()
    valid_png = _png_bytes()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("images/bad.png", b"broken-member")
        zf.writestr("images/good.png", valid_png)

    orig_read = zipfile.ZipFile.read

    def flaky_read(self, name, pwd=None):
        if name == "images/bad.png":
            raise exc_cls("corrupt member")
        return orig_read(self, name, pwd=pwd)

    monkeypatch.setattr(zipfile.ZipFile, "read", flaky_read)

    doc_id = "doc-zip-corrupt-1"
    content_list = [
        {"type": "image", "img_path": "images/bad.png"},
        {"type": "image", "img_path": "images/good.png"},
    ]
    assets = image_asset_service.ensure_zip_assets(doc_id, content_list, buf.getvalue())

    bad_id = image_asset_service.make_image_id(doc_id, 0)
    good_id = image_asset_service.make_image_id(doc_id, 1)
    assert bad_id not in assets
    assert good_id in assets
    assert assets[good_id].width == 120
    assert assets[good_id].height == 80


@pytest.mark.parametrize("bad_max_side", [0, -1, -256])
def test_resize_for_vlm_rejects_non_positive_max_side(bad_max_side):
    with pytest.raises(ValueError, match="正整数"):
        image_asset_service.resize_for_vlm(_png_bytes(400, 200), max_side=bad_max_side)


def test_resize_for_vlm_resizes_valid_max_side():
    out = image_asset_service.resize_for_vlm(_png_bytes(400, 200), max_side=100)
    with Image.open(io.BytesIO(out)) as img:
        assert img.size == (100, 50)
