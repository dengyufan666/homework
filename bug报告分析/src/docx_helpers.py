"""python-docx 排版辅助函数：字体样式、三线表、图片题注、目录域、页码域。"""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BLACK = RGBColor(0, 0, 0)
BODY_CN = "宋体"
HEAD_CN = "黑体"
EN_FONT = "Times New Roman"


# ---------------------------------------------------------------------------
# 字体与段落
# ---------------------------------------------------------------------------
def set_run_font(
    run,
    cn_font: str = BODY_CN,
    en_font: str = EN_FONT,
    size: float | None = None,
    bold: bool | None = None,
    color: RGBColor = BLACK,
) -> None:
    """同时设置西文字体与中文（eastAsia）字体。"""
    run.font.name = en_font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), en_font)
    rfonts.set(qn("w:hAnsi"), en_font)
    rfonts.set(qn("w:eastAsia"), cn_font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    run.font.color.rgb = color


def init_styles(doc: Document) -> None:
    """配置 Normal / Heading 1-3 / Title 样式。"""
    styles = doc.styles

    normal = styles["Normal"]
    normal.font.name = EN_FONT
    normal.font.size = Pt(12)
    normal.font.color.rgb = BLACK
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), EN_FONT)
    rfonts.set(qn("w:hAnsi"), EN_FONT)
    rfonts.set(qn("w:eastAsia"), BODY_CN)
    pf = normal.paragraph_format
    pf.line_spacing = 1.5
    pf.first_line_indent = Pt(24)  # 2 字符
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    heading_specs = {
        "Heading 1": (16, 14, 6),
        "Heading 2": (14, 11, 5),
        "Heading 3": (12, 9, 4),
    }
    for name, (size, before, after) in heading_specs.items():
        st = styles[name]
        st.font.name = EN_FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.italic = False
        st.font.color.rgb = BLACK
        r = st.element.get_or_add_rPr()
        rf = r.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            r.append(rf)
        rf.set(qn("w:ascii"), EN_FONT)
        rf.set(qn("w:hAnsi"), EN_FONT)
        rf.set(qn("w:eastAsia"), HEAD_CN)
        pf = st.paragraph_format
        pf.space_before = Pt(before)
        pf.space_after = Pt(after)
        pf.first_line_indent = Pt(0)
        pf.line_spacing = 1.25
        pf.keep_with_next = True

    title = styles["Title"]
    title.font.name = EN_FONT
    title.font.size = Pt(18)
    title.font.bold = True
    title.font.color.rgb = BLACK
    r = title.element.get_or_add_rPr()
    rf = r.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        r.append(rf)
    rf.set(qn("w:ascii"), EN_FONT)
    rf.set(qn("w:hAnsi"), EN_FONT)
    rf.set(qn("w:eastAsia"), HEAD_CN)
    pf = title.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.space_after = Pt(18)
    pf.first_line_indent = Pt(0)


def add_rich_para(doc: Document, text: str, indent: bool = True):
    """添加正文段落；支持以 **粗体** 标记局部加粗。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(24) if indent else Pt(0)
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    parts = text.split("**")
    for i, part in enumerate(parts):
        if not part:
            continue
        run = p.add_run(part)
        set_run_font(run, BODY_CN, EN_FONT, 12, bold=(i % 2 == 1))
    return p


def add_bullet(doc: Document, text: str):
    """编号/要点段落：采用悬挂缩进，无首行缩进，避免在正式文档中滥用项目符号。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = Pt(24)
    pf.first_line_indent = Pt(-12)
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    parts = text.split("**")
    for i, part in enumerate(parts):
        if not part:
            continue
        run = p.add_run(part)
        set_run_font(run, BODY_CN, EN_FONT, 12, bold=(i % 2 == 1))
    return p


def add_caption(doc: Document, text: str, above: bool = False):
    """图题（图下）或表题（表上）：宋体小五 10.5pt，居中，无缩进。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.first_line_indent = Pt(0)
    pf.line_spacing = 1.15
    pf.space_before = Pt(0 if above else 4)
    pf.space_after = Pt(6 if above else 4)
    if above:
        pf.keep_with_next = True
    run = p.add_run(text)
    set_run_font(run, BODY_CN, EN_FONT, 10.5, bold=False)
    return p


def add_picture_centered(doc: Document, image_path: Path, width_cm: float = 14.5):
    """插入嵌入型居中图片，并与下一段（图题）保持同页。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.space_after = Pt(0)
    pf.keep_with_next = True
    run = p.add_run()
    run.add_picture(str(image_path), width=Cm(width_cm))
    return p


# ---------------------------------------------------------------------------
# 表格（三线表）
# ---------------------------------------------------------------------------
def _set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge, val, sz in (
        ("top", "single", 8),
        ("bottom", "single", 8),
        ("left", "none", 0),
        ("right", "none", 0),
        ("insideH", "none", 0),
        ("insideV", "none", 0),
    ):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), val)
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    look = tbl_pr.find(qn("w:tblLook"))
    if look is not None:
        look.addprevious(borders)
    else:
        tbl_pr.append(borders)


def _set_cell_bottom_border(cell, sz: int = 4) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_borders = OxmlElement("w:tcBorders")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(sz))
    bottom.set(qn("w:space"), "0")
    bottom.set(qn("w:color"), "000000")
    tc_borders.append(bottom)
    tc_pr.append(tc_borders)


def _shade_cell(cell, fill: str = "F2F2F2") -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def add_three_line_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    widths_cm: list[float],
    title: str | None = None,
    align: list[str] | None = None,
) -> None:
    """插入三线表；align 为每列对齐（'center'/'left'/'right'），默认首列居中、其余左/右。"""
    if title:
        add_caption(doc, title, above=True)
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table)

    align = align or (["center"] + ["left"] * (len(headers) - 1))

    def fill_cell(cell, text: str, col: int, is_header: bool) -> None:
        cell.text = ""
        cell.width = Cm(widths_cm[col])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        pf = p.paragraph_format
        pf.first_line_indent = Pt(0)
        pf.left_indent = Pt(0)
        pf.right_indent = Pt(0)
        pf.line_spacing = 1.0
        pf.space_before = Pt(1)
        pf.space_after = Pt(1)
        pf.alignment = (
            WD_ALIGN_PARAGRAPH.CENTER
            if is_header or align[col] == "center"
            else (WD_ALIGN_PARAGRAPH.RIGHT if align[col] == "right" else WD_ALIGN_PARAGRAPH.LEFT)
        )
        run = p.add_run(str(text))
        set_run_font(run, BODY_CN, EN_FONT, 10.5, bold=is_header)

    for c, h in enumerate(headers):
        cell = table.rows[0].cells[c]
        fill_cell(cell, h, c, True)
        _set_cell_bottom_border(cell, 4)
        _shade_cell(cell)

    for r_idx, row in enumerate(rows, start=1):
        for c, val in enumerate(row):
            fill_cell(table.rows[r_idx].cells[c], val, c, False)

    # 行不跨页 + 表头跨页重复
    for r_idx, row in enumerate(table.rows):
        tr_pr = row._tr.get_or_add_trPr()
        cant_split = OxmlElement("w:cantSplit")
        tr_pr.append(cant_split)
        if r_idx == 0:
            tbl_header = OxmlElement("w:tblHeader")
            tbl_header.set(qn("w:val"), "true")
            tr_pr.append(tbl_header)

    # 表后留一点间距
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(0)
    spacer.paragraph_format.line_spacing = 1.0
    run = spacer.add_run("")
    set_run_font(run, BODY_CN, EN_FONT, 6)


# ---------------------------------------------------------------------------
# 封面 / 目录 / 页码
# ---------------------------------------------------------------------------
def setup_page(section) -> None:
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, attr, Cm(2.5))


def add_page_field(paragraph) -> None:
    """在段落中插入 PAGE 域。"""
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)
    set_run_font(run, BODY_CN, EN_FONT, 9)


def add_toc_field(doc: Document, levels: str = "1-2") -> None:
    """插入动态 TOC 域（打开 Word 时按 updateFields 设置自动更新）。"""
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    run = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f' TOC \\o "{levels}" \\h \\z \\u '
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "（目录将在打开文档时自动更新；如未更新，请右键目录选择“更新域”）"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(sep)
    run._r.append(placeholder)
    run._r.append(end)


def enable_update_fields(doc: Document) -> None:
    """让 Word 打开文档时自动更新目录等域。"""
    settings = doc.settings.element
    update = OxmlElement("w:updateFields")
    update.set(qn("w:val"), "true")
    settings.append(update)


def set_page_number_start(section, start: int = 1) -> None:
    sect_pr = section._sectPr
    pg_num = OxmlElement("w:pgNumType")
    pg_num.set(qn("w:start"), str(start))
    cols = sect_pr.find(qn("w:cols"))
    if cols is not None:
        cols.addprevious(pg_num)
    else:
        sect_pr.append(pg_num)


def add_section_break(doc: Document):
    new_section = doc.add_section(WD_SECTION.NEW_PAGE)
    setup_page(new_section)
    return new_section