"""Helpers for setting a project up: measuring grid, previews and a starter project file."""

from __future__ import annotations

import html
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pymupdf

from . import selection
from .data import Row, read_table
from .engine import UNIT_TO_PT, Engine, open_template
from .report import Problem

# minor grid step per unit; a labelled major line every 5 minor steps
DEFAULT_GRID_STEP = {"pt": 10.0, "mm": 2.0, "cm": 0.2, "in": 0.1}
_BLUE = (0.1, 0.35, 0.95)
_GREY = (0.55, 0.55, 0.55)


@dataclass
class PageInfo:
    number: int  # 1-based
    width: float  # points
    height: float


def inspect_template(path: str | Path) -> list[PageInfo]:
    doc = open_template(Path(path))
    try:
        return [PageInfo(i + 1, p.rect.width, p.rect.height) for i, p in enumerate(doc)]
    finally:
        doc.close()


def _fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _label(page: pymupdf.Page, rect: pymupdf.Rect, text: str, color: tuple[float, float, float], size: float = 7) -> None:
    hexcolor = "#" + "".join(f"{round(c * 255):02X}" for c in color)
    page.insert_htmlbox(
        rect, f'<div style="font-size:{size}pt;color:{hexcolor};white-space:nowrap">{html.escape(text)}</div>',
        scale_low=0,
    )


def _draw_field_boxes(page: pymupdf.Page, engine: Engine, page_index: int, include_disabled: bool) -> None:
    for f in engine.project.fields:
        if page_index not in engine.pages_of(f.id) or (not f.enabled and not include_disabled):
            continue
        r = engine.box_rect(f.box)
        color = _BLUE if f.enabled else _GREY
        page.draw_rect(r, color=color, width=0.8, dashes="[3 2] 0" if not f.enabled else None)
        tag = f.id + ("" if f.enabled else " (off)")
        _label(page, pymupdf.Rect(r.x0, r.y0 - 12, r.x0 + 250, r.y0), tag, color)


def make_grid(
    pdf: str | Path,
    out: str | Path,
    *,
    units: str = "pt",
    step: Optional[float] = None,
    pages: selection.Selection = "all",
    engine: Optional[Engine] = None,
) -> Path:
    """Write a copy of ``pdf`` with a measuring grid (top-left origin, in ``units``).
    With an ``engine``, every field's box is outlined and labelled with its id."""
    unit = UNIT_TO_PT[units]
    minor = (step or DEFAULT_GRID_STEP[units]) * unit
    src = open_template(Path(pdf))
    out_doc = pymupdf.open()
    try:
        for i in selection.resolve(pages, src.page_count, "page"):
            out_doc.insert_pdf(src, from_page=i, to_page=i)
            page = out_doc[-1]
            w, h = page.rect.width, page.rect.height
            for axis_len, vertical in ((w, True), (h, False)):
                k = 0
                while k * minor <= axis_len + 0.01:
                    pos = k * minor
                    major = k % 5 == 0
                    a, b = ((pos, 0), (pos, h)) if vertical else ((0, pos), (w, pos))
                    page.draw_line(a, b, color=(0.85, 0.1, 0.1) if major else (0.45, 0.6, 1.0),
                                   width=0.5 if major else 0.2, stroke_opacity=0.9 if major else 0.6)
                    if major and k:
                        text = _fmt(pos / unit)
                        if vertical:
                            _label(page, pymupdf.Rect(pos + 1, 1, pos + 40, 10), text, (0.85, 0.1, 0.1), 6)
                        else:
                            _label(page, pymupdf.Rect(1, pos - 8, 40, pos), text, (0.85, 0.1, 0.1), 6)
                    k += 1
            _label(page, pymupdf.Rect(w - 160, h - 10, w - 2, h), f"page {i + 1} · {units} · origin top-left",
                   (0.85, 0.1, 0.1), 6)
            if engine is not None:
                _draw_field_boxes(page, engine, i, include_disabled=True)
        out = Path(out)
        out_doc.save(out, garbage=3, deflate=True)
        return out
    finally:
        out_doc.close()
        src.close()


@dataclass
class Preview:
    n: int
    row: Row
    pages: list[tuple[int, bytes]] = field(default_factory=list)  # (1-based page, PNG bytes)
    problems: list[Problem] = field(default_factory=list)


def render_preview(
    engine: Engine,
    *,
    row: Optional[int] = None,
    longest: bool = False,
    pages: selection.Selection | None = None,
    dpi: int = 110,
    boxes: bool = False,
) -> Preview:
    """PNG images of one row's filled pages. ``row`` is the spreadsheet row number
    (default: the first data row). Default pages: the ones that have fields.
    Fields with errors are left out (and reported) so the rest can still be seen."""
    if longest:
        n, r = engine.longest_row()
    else:
        n, r = engine.select_rows(row if row is not None else "first")[0]
    doc, problems = engine.render(r, n, force=True, for_output=False)
    assert doc is not None
    try:
        if pages is None:
            used = sorted({p for f in engine.project.fields if f.enabled for p in engine.pages_of(f.id)})
            page_idx = used or [0]
        else:
            page_idx = selection.resolve(pages, doc.page_count, "page")
        preview = Preview(n=n, row=r, problems=problems)
        for i in page_idx:
            if boxes:
                _draw_field_boxes(doc[i], engine, i, include_disabled=False)
            preview.pages.append((i + 1, doc[i].get_pixmap(dpi=dpi).tobytes("png")))
        return preview
    finally:
        doc.close()


def render_page_png(engine: Engine, page_index: int, dpi: int) -> bytes:
    """The template page alone (no fields), as PNG — the background of an editor canvas."""
    return engine.template[page_index].get_pixmap(dpi=dpi).tobytes("png")


def render_overlay(engine: Engine, n: int, row: Row, page_index: int, dpi: int) -> tuple[bytes, list[Problem]]:
    """Only the fields of one row on one page, as a transparent PNG the size of the page.

    Laid over :func:`render_page_png` it looks exactly like the output, but it is much
    faster to redraw because the template's pictures are not decoded again.
    """
    plan = engine.layout(row, n)
    src = engine.template[page_index]
    doc = pymupdf.open()
    try:
        page = doc.new_page(width=src.rect.width, height=src.rect.height)
        for pl in plan.placements:
            if pl.page == page_index:
                pl.draw(page)
        return page.get_pixmap(dpi=dpi, alpha=True).tobytes("png"), plan.problems
    finally:
        doc.close()


def render_card_png(engine: Engine, n: int, row: Row, page_index: int, dpi: int) -> bytes:
    """One guest's whole card page (template and fields), as PNG: a thumbnail for the gallery.
    Fields with a problem are left out (the gallery says which guests have one)."""
    plan = engine.layout(row, n)
    doc = pymupdf.open()
    try:
        doc.insert_pdf(engine.template, from_page=page_index, to_page=page_index)
        page = doc[0]
        for pl in plan.placements:
            if pl.page == page_index:
                pl.draw(page)
        return page.get_pixmap(dpi=dpi).tobytes("png")
    finally:
        doc.close()


def _rel(target: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(target.resolve(), base.resolve())).as_posix()
    except ValueError:  # different drive on Windows
        return target.resolve().as_posix()


def scaffold_project(template: str | Path, project_path: str | Path, data: str | Path | None = None,
                     units: str = "pt") -> str:
    """Text of a starter project.yaml for ``template`` (and ``data``), with comments."""
    template = Path(template)
    project_path = Path(project_path)
    base = project_path.parent
    pages = inspect_template(template)
    unit = UNIT_TO_PT[units]
    p1 = pages[0]
    q = lambda s: json.dumps(s, ensure_ascii=False)  # noqa: E731 - JSON strings are valid YAML

    columns: list[str] = []
    n_rows = 0
    if data is not None:
        table = read_table(Path(data))
        columns, n_rows = table.columns, len(table.rows)
    first = columns[0] if columns else None

    sizes = ", ".join(f"{_fmt(p.width / unit)} × {_fmt(p.height / unit)}" for p in pages[:3])
    lines = [
        "# InviteKit project. Edit this file, then run:",
        f"#   invitekit check {project_path.name}",
        f"#   invitekit preview {project_path.name} --boxes",
        f"#   invitekit build {project_path.name}",
        "# Measure positions with:  invitekit grid " + project_path.name,
        "",
        "version: 1",
        f"units: {units}                    # pt, mm, cm or in (font sizes are always pt)",
        f"template: {q(_rel(template, base))}   # {len(pages)} page(s), {sizes}{' …' if len(pages) > 3 else ''} {units}",
    ]
    if data is not None:
        lines += [
            "",
            "data:",
            f"  file: {q(_rel(Path(data), base))}   # {n_rows} row(s)",
            "  sheet: 1                    # sheet name or number (Excel only)",
            "  header_row: 1",
            f"  # columns: {', '.join(columns)}",
        ]
    lines += [
        "",
        "fonts: {}",
        "#  my_font: NotoSansGujarati-Regular.ttf     # file next to this project, or a bundled font",
        "",
        "defaults:          # applies to every text field unless the field says otherwise",
        "  size: 14",
        '  color: "#000000"',
        "#  font: my_font",
        "",
        "fields:            # add as many as you need, on any pages",
        "  - id: field_1",
        "    page: 1",
        f"    text: {q('{' + first + '}' if first else 'Hello')}",
        f"    box: {{x: {_fmt(p1.width * 0.1 / unit)}, y: {_fmt(p1.height * 0.4 / unit)}, "
        f"width: {_fmt(p1.width * 0.5 / unit)}, height: {_fmt(30 / unit)}}}",
        "",
        "output:",
        "  folder: output",
        f"  filename: {q('{' + first + '}.pdf' if first else '{_n}.pdf')}",
        "",
    ]
    return "\n".join(lines)
