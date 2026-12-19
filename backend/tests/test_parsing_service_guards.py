import pytest

from app.services import parsing_service


def test_normalize_chunks_rejects_non_list_and_infers_media_mode():
    assert parsing_service.normalize_chunks({"a": 1}) == []
    assert parsing_service.normalize_chunks("not-a-list") == []
    assert parsing_service.normalize_chunks(123) == []

    chunks = parsing_service.normalize_chunks([
        {"text": ["参见", "{{TABLE:tbl_1}}"]},
        {"content": "plain text"},
    ])
    assert chunks[0]["text"] == "参见 {{TABLE:tbl_1}}"
    assert chunks[0]["media_refs"] == ["tbl_1"]
    assert chunks[0]["media_mode"] == "enhanced"
    assert chunks[1]["media_refs"] == []
    assert chunks[1]["media_mode"] == "legacy"


def test_render_block_handles_string_and_invalid_text_level():
    assert parsing_service._render_block({"type": "text", "text": "小节", "text_level": "2"}) == "## 小节\n"
    assert parsing_service._render_block({"type": "text", "text": "超大", "text_level": 12}) == "###### 超大\n"
    assert parsing_service._render_block({"type": "text", "text": "正文", "text_level": "bad"}) == "正文\n"
    assert parsing_service._render_block({"type": "text", "text": "   ", "text_level": 1}) == ""


def test_extract_xlsx_closes_workbook_on_success_and_error(monkeypatch):
    class _FakeSheet:
        def __init__(self, fail=False):
            self.title = "Sheet1"
            self._fail = fail

        def iter_rows(self, values_only=True):
            if self._fail:
                raise RuntimeError("boom")
            return [("A", "B"), (1, 2)]

    class _FakeWorkbook:
        def __init__(self, fail=False):
            self.worksheets = [_FakeSheet(fail=fail)]
            self.closed = False

        def close(self):
            self.closed = True

    ok_wb = _FakeWorkbook(fail=False)
    monkeypatch.setattr(parsing_service, "load_workbook", lambda *args, **kwargs: ok_wb)
    text, count = parsing_service._extract_xlsx("dummy.xlsx")
    assert count == 1
    assert "A | B" in text
    assert ok_wb.closed is True

    err_wb = _FakeWorkbook(fail=True)
    monkeypatch.setattr(parsing_service, "load_workbook", lambda *args, **kwargs: err_wb)
    with pytest.raises(RuntimeError, match="boom"):
        parsing_service._extract_xlsx("dummy.xlsx")
    assert err_wb.closed is True
