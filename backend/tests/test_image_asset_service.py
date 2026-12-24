import io
import zipfile

from PIL import Image

from app.config import settings
from app.services import image_asset_service


def test_resize_for_vlm_composites_rgba_transparency_on_white():
    # Transparent background with underlying black RGB (0, 0, 0, 0) + opaque black stroke
    img = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    for x in range(10, 30):
        img.putpixel((x, 20), (0, 0, 0, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    out_bytes = image_asset_service.resize_for_vlm(buf.getvalue(), max_side=100)
    out_img = Image.open(io.BytesIO(out_bytes))
    assert out_img.mode == "RGB"
    assert out_img.getpixel((0, 0)) == (255, 255, 255)
    assert out_img.getpixel((15, 20)) == (0, 0, 0)


def test_resize_for_vlm_composites_palette_transparency_on_white():
    rgba = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    rgba.putpixel((16, 16), (255, 0, 0, 255))
    pal = rgba.convert("P")
    buf = io.BytesIO()
    pal.save(buf, format="PNG", transparency=0)

    out_bytes = image_asset_service.resize_for_vlm(buf.getvalue(), max_side=100)
    out_img = Image.open(io.BytesIO(out_bytes))
    assert out_img.mode == "RGB"
    assert out_img.getpixel((0, 0)) == (255, 255, 255)
    assert out_img.getpixel((16, 16)) == (255, 0, 0)


def test_ensure_zip_assets_closes_zipfile_handle(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MEDIA_DIR", str(tmp_path / "media"))
    closed = {"flag": False}
    orig_zip = zipfile.ZipFile

    class TrackedZipFile(orig_zip):
        def close(self):
            closed["flag"] = True
            super().close()

    monkeypatch.setattr(image_asset_service.zipfile, "ZipFile", TrackedZipFile)

    img = Image.new("RGB", (64, 64), (10, 20, 30))
    ibuf = io.BytesIO()
    img.save(ibuf, format="PNG")
    zbuf = io.BytesIO()
    with orig_zip(zbuf, "w") as zf:
        zf.writestr("images/a.png", ibuf.getvalue())

    assets = image_asset_service.ensure_zip_assets(
        "doc-12345678",
        [{"type": "image", "img_path": "images/a.png", "page_idx": 0}],
        zbuf.getvalue(),
    )
    assert len(assets) == 1
    assert closed["flag"] is True
