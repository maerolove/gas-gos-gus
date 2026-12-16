# GRACE-MARKUP: v21.0
# MODULE: docs_gen
# PURPOSE: Генерация документов .docx из JSON-описания (протоколы, ОРД, письма).
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: io, typing, docx

"""Генерация документов .docx из JSON-описания (протоколы, ОРД, письма)."""
from __future__ import annotations

import io
from typing import Any

try:
    from docx import Document
    from docx.shared import Pt
except ImportError:  # окружение без python-docx: модуль импортируется, но build_docx бросит понятную ошибку
    Document = None
    Pt = None


def _require_docx() -> None:
    if Document is None:
        raise RuntimeError("python-docx не установлен: pip install python-docx")


def build_docx(spec: dict[str, Any]) -> bytes:
    """spec: {title, subtitle?, sections:[{heading?, paragraphs?:[str], table?:{headers:[], rows:[[]]}}]}"""
    _require_docx()
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)

    doc.add_heading(spec.get("title", "Документ"), level=0)
    if spec.get("subtitle"):
        doc.add_paragraph(spec["subtitle"])

    for section in spec.get("sections", []):
        if section.get("heading"):
            doc.add_heading(section["heading"], level=1)
        for p in section.get("paragraphs", []):
            doc.add_paragraph(p)
        table = section.get("table")
        if not table:
            continue
        headers = table.get("headers", [])
        rows = table.get("rows", [])
        t = doc.add_table(rows=1, cols=len(headers) or 1)
        t.style = "Table Grid"
        for i, h in enumerate(headers):
            t.rows[0].cells[i].text = str(h)
        for row in rows:
            cells = t.add_row().cells
            for i, val in enumerate(row):
                if i < len(cells):
                    cells[i].text = str(val)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
