from types import SimpleNamespace

import pytest

from app.services.image_ocr import _result_from_rapidocr


def _detection(text, score=0.9):
    return [[[0, 0], [1, 0], [1, 1], [0, 1]], text, score]


def test_result_from_rapidocr_v1_v2_pair_and_single_detection():
    rows = [_detection("第一行"), _detection("第二行", 0.7)]
    assert _result_from_rapidocr((rows, 0.03)) == (
        "第一行\n第二行",
        pytest.approx(0.8),
        [("第一行", 0.9), ("第二行", 0.7)],
    )
    assert _result_from_rapidocr([_detection("唯一结果")]) == (
        "唯一结果",
        0.9,
        [("唯一结果", 0.9)],
    )


def test_result_from_rapidocr_legacy_three_tuple():
    output = _result_from_rapidocr(([[[0, 0]]], ["文本"], [0.75]))
    assert output == ("文本", 0.75, [("文本", 0.75)])


def test_result_from_rapidocr_v3_ignores_invalid_text_and_scores():
    result = SimpleNamespace(
        txts=["有效文本", None, 3, "布尔分值", "越界分值", "非有限值"],
        scores=[0.8, 0.9, 0.7, True, 1.1, float("inf")],
    )
    assert _result_from_rapidocr(result) == ("有效文本", 0.8, [("有效文本", 0.8)])


@pytest.mark.parametrize("score", [None, True, "0.8", -0.1, 1.1, float("nan")])
def test_result_from_rapidocr_discards_invalid_detection_confidence(score):
    assert _result_from_rapidocr([_detection("text", score)]) == ("", 0.0, [])
