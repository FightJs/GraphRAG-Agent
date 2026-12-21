"""Regression tests for PPTX table/group extraction and HTML script/style stripping."""
from pptx import Presentation
from pptx.util import Inches

from app.services import parsing_service


def test_extract_pptx_reads_tables_and_group_shapes(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # Add a table shape
    table_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(2))
    table_shape.table.cell(0, 0).text = "姓名"
    table_shape.table.cell(0, 1).text = "岗位"
    table_shape.table.cell(1, 0).text = "张三"
    table_shape.table.cell(1, 1).text = "工程师"

    # Add a group shape containing a textbox
    group = slide.shapes.add_group_shape()
    tb = group.shapes.add_textbox(Inches(1), Inches(3), Inches(3), Inches(1))
    tb.text_frame.text = "组合形状文本"

    out_path = tmp_path / "sample.pptx"
    prs.save(str(out_path))

    text, pages = parsing_service.extract_text(str(out_path), "pptx")
    assert pages == 1
    assert "姓名 | 岗位" in text
    assert "张三 | 工程师" in text
    assert "组合形状文本" in text


def test_extract_html_strips_script_style_and_noscript(tmp_path):
    html_file = tmp_path / "sample.html"
    html_file.write_text(
        """
        <html>
          <head>
            <style>.hidden { color: red; }</style>
            <script>const secretToken = 'ignore-me';</script>
          </head>
          <body>
            <h1>文档标题</h1>
            <noscript>请启用脚本</noscript>
            <p>核心正文内容</p>
            <script>console.log('noise')</script>
          </body>
        </html>
        """,
        encoding="utf-8",
    )

    text, pages = parsing_service.extract_text(str(html_file), "html")
    assert pages >= 1
    assert "文档标题" in text
    assert "核心正文内容" in text
    assert "secretToken" not in text
    assert "color: red" not in text
    assert "console.log" not in text
    assert "请启用脚本" not in text
