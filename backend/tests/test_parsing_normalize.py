from openpyxl import Workbook
import pytest

from app.services import parsing_service


def test_extract_xlsx_closes_workbook_on_success_and_error(tmp_path, monkeypatch):
    xlsx_path = tmp_path / "sample.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Name", "Score"])
    ws.append(["Alice", 95])
    wb.save(xlsx_path)
    wb.close()

    closed_flags = []
    orig_load = parsing_service.load_workbook

    def wrapped_load(*args, **kwargs):
        loaded = orig_load(*args, **kwargs)
        orig_close = loaded.close

        def track_close():
            closed_flags.append(True)
            return orig_close()

        loaded.close = track_close
        return loaded

    monkeypatch.setattr(parsing_service, "load_workbook", wrapped_load)
    text, sheets = parsing_service.extract_text(str(xlsx_path), "xlsx")
    assert "Alice | 95" in text
    assert sheets == 1
    assert closed_flags == [True]

    class _BoomSheet:
        title = "Broken"

        def iter_rows(self, values_only=True):
            raise RuntimeError("corrupt row")

    class _BoomWorkbook:
        worksheets = [_BoomSheet()]

        def close(self):
            closed_flags.append("closed-on-error")

    monkeypatch.setattr(parsing_service, "load_workbook", lambda *a, **kw: _BoomWorkbook())
    with pytest.raises(RuntimeError, match="corrupt row"):
        parsing_service.extract_text(str(xlsx_path), "xlsx")
    assert closed_flags[-1] == "closed-on-error"
