import io
import json
import math

import pytest
from PIL import Image

from app.config import settings
from app.services import image_ocr
from app.services.image_ocr import OcrResult


def _png_bytes(width: int = 16, height: int = 16) -> bytes:
    img = Image.new("RGB", (width, height), (255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_run_rejects_empty_bytes_without_loading_engine(monkeypatch):
    called = False

    def fail_load():
        nonlocal called
        called = True
        return None

    monkeypatch.setattr(image_ocr, "_load_engine", fail_load)
    res = image_ocr.run(b"")
    assert res.status == "failed"
    assert res.error == "空图片数据"
    assert res.engine == f"{settings.OCR_ENGINE}:{settings.OCR_LANG}"
    assert called is False


def test_run_none_output_keeps_lang_suffix(monkeypatch):
    monkeypatch.setattr(image_ocr, "_load_engine", lambda: (lambda _arr: None))
    res = image_ocr.run(_png_bytes())
    assert res.status == "ok"
    assert res.text == ""
    assert res.avg_confidence == 0.0
    assert res.engine == f"{settings.OCR_ENGINE}:{settings.OCR_LANG}"


@pytest.mark.parametrize(
    ("raw_conf", "expected"),
    [
        (float("nan"), 0.0),
        (float("inf"), 0.0),
        (float("-inf"), 0.0),
        (-0.25, 0.0),
        (1.75, 1.0),
        (True, 0.0),
        ("bad", 0.0),
        (0.87654, 0.8765),
    ],
)
def test_to_meta_block_sanitizes_confidence_and_text(raw_conf, expected):
    block = image_ocr.to_meta_block(
        OcrResult(text=None, avg_confidence=raw_conf, status="ok")  # type: ignore[arg-type]
    )
    assert block["text"] == ""
    assert block["avg_confidence"] == expected
    assert math.isfinite(block["avg_confidence"])
    # Ensure strict JSON serialization does not emit NaN or Infinity
    json.dumps(block, allow_nan=False)
