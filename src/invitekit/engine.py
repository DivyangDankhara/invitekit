"""The engine: a validated Project + one data row -> a filled PDF.

Nothing about a particular event lives here. The engine walks the project's
``fields`` (any number, any type, on any pages) and works in two steps:

1. ``layout(row)``  – work out every placement and find problems (text too long,
   empty values, missing images…) without touching the template.
2. ``render(row)``  – copy the template and draw the placements.

``check()`` runs step 1 for every row, so problems are reported before anything
is written.
"""

from __future__ import annotations

import difflib
import html
import io
import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pymupdf

from . import placeholders, selection
from .colors import to_rgb
from .conditions import evaluate
from .data import DataTable, Row, read_table
from .errors import TemplateError
from .fonts import FontSet
from .models import Box, ImageField, Project, QrField, RectField, TextField, TextStyle
from .naming import UniqueNames, safe_filename
from .report import Problem, Report, error, warning

UNIT_TO_PT = {"pt": 1.0, "mm": 72 / 25.4, "cm": 72 / 2.54, "in": 72.0}

# Generic fallbacks only. Every one of these can be overridden in the project's
# `defaults`, in a named style, or on the field itself.
BUILTIN_STYLE = TextStyle(
    size=12,
    color="#000000",
    align="left",
    valign="top",
    opacity=1,
    rotate=0,
    wrap=False,
    if_too_long="error",
    bold=False,
    italic=False,
    underline=False,
    strikethrough=False,
    if_empty="skip",  # a blank value leaves that box off the guest's card; nothing is printed for it
)
DEFAULT_MIN_SCALE = 0.5  # 'shrink' without min_size may go down to half the size
_VALIGN_SHARE = {"top": 0.0, "middle": 0.5, "bottom": 1.0}
_TAGS = re.compile(r"<[^>]*>")


@dataclass
class Placement:
    field_id: str
    page: int  # 0-based template page
    rect: pymupdf.Rect  # final drawing rectangle, in points
    draw: Callable[[pymupdf.Page], Optional[str]]  # returns an error message or None


@dataclass
class RowPlan:
    placements: list[Placement] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(p.level == "error" for p in self.problems)


@dataclass
class _Fit:
    rect: Optional[pymupdf.Rect] = None
    scale: float = 1.0
    scale_low: float = 1.0
    error: Optional[str] = None


def open_template(path: Path) -> pymupdf.Document:
    if not path.is_file():
        raise TemplateError(f"template not found: {path}")
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise TemplateError(f"{path.name}: could not open it as a PDF ({e})") from None
    if not doc.is_pdf:
        doc.close()
        raise TemplateError(f"{path.name}: the template must be a PDF (export or 'print to PDF' first)")
    if doc.needs_pass:
        doc.close()
        raise TemplateError(f"{path.name}: the PDF is password protected; save an unprotected copy")
    if doc.page_count == 0:
        doc.close()
        raise TemplateError(f"{path.name}: the PDF has no pages")
    return doc


def load_table(project: Project) -> DataTable:
    """The project's rows (after ``data.where``). Without a data file: one empty row."""
    if project.data is None:
        return DataTable(columns=[], rows=[Row(number=0, values={})], source="(no data file)")
    d = project.data
    table = read_table(project.resolve(d.file), d.sheet, d.header_row, d.encoding, d.delimiter)
    if d.where is not None and all(c in table.columns for c in d.where.columns()):
        table.rows = [r for r in table.rows if evaluate(d.where, r.values)]
    return table


def _quote(text: str) -> str:
    """A name or text inside a message: in quotes a person reads, on one line."""
    return f"‘{' '.join(str(text).split())}’"


def _columns(names: list[str], adjective: str = "") -> str:
    """"the column ‘City’" or "the columns ‘City’ and ‘Seat’" (with an adjective: "the blank column …")."""
    quoted = [_quote(n) for n in names]
    listed = quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]
    word = "column" if len(names) == 1 else "columns"
    return f"the {adjective + ' ' if adjective else ''}{word} {listed}"


class Engine:
    def __init__(self, project: Project, table: DataTable | None = None):
        self.project = project
        self.unit = UNIT_TO_PT[project.units]
        self.template = open_template(project.resolve(project.template))
        self.fonts = FontSet(project.fonts, project.root)
        self.table = table if table is not None else load_table(project)
        self._styles = {f.id: self._resolve_style(f) for f in project.fields if isinstance(f, TextField)}
        self._pages: dict[str, Optional[list[int]]] = {}
        self._page_problems: list[Problem] = []
        for f in project.fields:
            try:
                self._pages[f.id] = selection.resolve(f.pages, self.template.page_count, "page")
            except ValueError as e:
                self._pages[f.id] = None
                if f.enabled:
                    self._page_problems.append(error(f"pages: {e}", field=f.id))
        self._scratch = pymupdf.open()
        self._image_cache: dict[Path, bytes | str] = {}
        # text measurements, remembered: most boxes show the same text for many guests
        self._measured: dict[tuple, tuple[float, float]] = {}
        self._qr_cache: dict[tuple, bytes | str] = {}
        self._output_template: Optional[pymupdf.Document] = None

    # ------------------------------------------------------------------ lifecycle
    def close(self) -> None:
        for d in (self._output_template, self._scratch, self.template):
            if d is not None and not d.is_closed:
                d.close()

    def __enter__(self) -> Engine:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ------------------------------------------------------------------ basics
    def _resolve_style(self, f: TextField) -> TextStyle:
        merged = BUILTIN_STYLE.model_dump()
        layers: list[TextStyle] = [self.project.defaults]
        layers += [self.project.styles[name] for name in f.style_names()]
        layers.append(f)
        for layer in layers:
            for key in TextStyle.model_fields:
                value = getattr(layer, key)
                if value is not None:
                    merged[key] = value
        return TextStyle.model_construct(**merged)

    def style_of(self, field_id: str) -> TextStyle:
        """The fully resolved style of a text field (what will actually be used)."""
        return self._styles[field_id]

    def pages_of(self, field_id: str) -> list[int]:
        return self._pages.get(field_id) or []

    def box_rect(self, box: Box) -> pymupdf.Rect:
        u = self.unit
        return pymupdf.Rect(box.x * u, box.y * u, (box.x + box.width) * u, (box.y + box.height) * u)

    def rows(self) -> list[tuple[int, Row]]:
        return list(enumerate(self.table.rows, start=1))

    def select_rows(self, spec: selection.Selection | None = None) -> list[tuple[int, Row]]:
        """Rows picked by spreadsheet row number, e.g. ``"2-10"`` or ``5`` (``None`` = all)."""
        rows = self.rows()
        if spec is None:
            return rows
        return [rows[i] for i in selection.resolve_rows(spec, [r.number for _, r in rows])]

    def values(self, row: Row, n: int) -> dict[str, str]:
        return {**row.values, "_n": str(n), "_row": str(row.number), "_total": str(len(self.table.rows))}

    # ------------------------------------------------------------------ checks that need no row
    def static_problems(self) -> list[Problem]:
        probs = list(self._page_problems)
        columns = self.table.columns
        known = set(columns) | set(placeholders.BUILTINS)

        def check_columns(names: Iterable[str], prefix: str = "", **where) -> None:
            for name in names:
                if name in known:
                    continue
                if not columns:
                    msg = f"{prefix}{{{name}}} needs a data file, but the project has none"
                else:
                    hint = difflib.get_close_matches(name, columns, n=1, cutoff=0.5)
                    msg = f"{prefix}column '{name}' does not exist" + (
                        f" — did you mean '{hint[0]}'?" if hint else f" (columns are: {', '.join(columns)})"
                    )
                probs.append(error(msg, **where))

        data = self.project.data
        if data is not None and data.where is not None:
            check_columns(data.where.columns(), "data.where: ")
        if not self.table.rows:
            probs.append(error("there are no rows to fill in" + (" (after data.where)" if data and data.where else "")))

        out_pages: Optional[list[int]] = None
        try:
            out_pages = selection.resolve(self.project.output.pages, self.template.page_count, "page")
        except ValueError as e:
            probs.append(error(f"output.pages: {e}"))

        enabled = [f for f in self.project.fields if f.enabled]
        if not enabled:
            probs.append(warning("nothing is placed on the card yet, so every PDF would be a copy of the blank card"))

        for f in enabled:
            refs: list[str] = []
            if isinstance(f, TextField):
                refs = placeholders.names(f.text)
            elif isinstance(f, ImageField):
                refs = placeholders.names(f.source)
            elif isinstance(f, QrField):
                refs = placeholders.names(f.data)
            if f.show_if is not None:
                refs += f.show_if.columns()
            check_columns(refs, field=f.id)

            if isinstance(f, TextField):
                st = self._styles[f.id]
                if not self.fonts.has_face(st.font, bool(st.bold), bool(st.italic)):
                    want = " and ".join(w for w, on in (("bold", st.bold), ("italic", st.italic)) if on)
                    probs.append(warning(
                        f"font '{st.font}' has no {want} letters, so this box is printed in its regular ones; "
                        f"put its {want} font file next to it (for example "
                        f"{self.fonts.paths[st.font].stem.split('-')[0]}-{'Bold' if st.bold else 'Italic'}"
                        f"{self.fonts.paths[st.font].suffix}), or choose another font", field=f.id))

            if isinstance(f, ImageField) and not placeholders.names(f.source):
                img = self._image(self.project.resolve(f.source))
                if isinstance(img, str):
                    probs.append(error(img, field=f.id))

            rect = self.box_rect(f.box)
            for p in self._pages.get(f.id) or []:
                page_rect = self.template[p].rect
                if not page_rect.contains(rect):
                    probs.append(warning(
                        "the box goes past the edge of the page, so the part outside it is not printed; "
                        "move it or make it smaller",
                        field=f.id, page=p + 1,
                    ))
                if out_pages is not None and p not in out_pages:
                    probs.append(warning("this page is left out by output.pages, so the field will not appear",
                                         field=f.id, page=p + 1))

        if self.project.output.per_row:
            check_columns(placeholders.names(self.project.output.filename), "output.filename: ")
        return probs

    # ------------------------------------------------------------------ layout (no drawing)
    def layout(self, row: Row, n: int) -> RowPlan:
        values = self.values(row, n)
        plan = RowPlan()
        for f in self.project.fields:
            if not f.enabled or not self._pages.get(f.id):
                continue
            if f.show_if is not None and not evaluate(f.show_if, values):
                continue
            where = {"row": row.number, "field": f.id}
            if isinstance(f, TextField):
                self._layout_text(f, values, plan, where)
            elif isinstance(f, ImageField):
                self._layout_image(f, values, plan, where)
            elif isinstance(f, QrField):
                self._layout_qr(f, values, plan, where)
            elif isinstance(f, RectField):
                self._layout_rect(f, plan)
        return plan

    def _accept(self, mode: str, filled: placeholders.Filled, plan: RowPlan, where: dict, what: str) -> bool:
        if filled.missing:
            plan.problems.append(error(f"{what} uses {_columns(filled.missing)} that the guest list does not have", **where))
            return False
        if filled.empty:
            if mode == "skip":
                return False
            if mode == "error":
                plan.problems.append(error(
                    f"{what} uses {', '.join(filled.empty)}, which is blank for this guest. Add it to the guest "
                    "list, or choose to leave this box off (or print the rest anyway) when a value is blank",
                    column=filled.empty[0], **where))
                return False
        return True

    def _if_empty(self, value: Optional[str]) -> str:
        return value or self.project.defaults.if_empty or BUILTIN_STYLE.if_empty  # type: ignore[return-value]

    # ---- text
    def _layout_text(self, f: TextField, values: dict[str, str], plan: RowPlan, where: dict) -> None:
        st = self._styles[f.id]
        is_html = f.markup == "html"
        filled = placeholders.fill(f.text, values, escape=html.escape if is_html else None)
        if not self._accept(st.if_empty, filled, plan, where, "the text"):
            return
        visible = html.unescape(_TAGS.sub("", filled.text)) if is_html else filled.text
        if not visible.strip():
            return
        missing = self.fonts.missing_chars(st.font, visible)
        if missing:
            plan.problems.append(warning(
                f"font '{st.font}' has no characters for: {' '.join(missing)} — a built-in font will draw them",
                **where))
        body = filled.text if is_html else html.escape(filled.text).replace("\n", "<br>")
        if st.bold and not is_html:
            body = self.fonts.bold_scripts(body, st.font)  # e.g. Gujarati in bold with the built-in fonts
        markup = self._html(body, st)
        for p in self._pages[f.id] or []:
            fit = self._fit_text(self.box_rect(f.box), markup, st)
            if fit.error:
                plan.problems.append(error(f"{fit.error}: {_quote(visible)}", page=p + 1, **where))
                continue
            if fit.scale < 0.999:
                plan.problems.append(warning(
                    f"{_quote(visible)} was made smaller to fit its box: {st.size:g} pt to {st.size * fit.scale:.1f} pt",
                    page=p + 1, **where))
            plan.placements.append(Placement(f.id, p, fit.rect, self._text_drawer(fit, markup, st, f.behind)))

    def _html(self, body: str, st: TextStyle) -> str:
        css = []
        family = self.fonts.family(st.font)
        if family:
            css.append(f"font-family:{family}")
        css += [f"font-size:{st.size:g}pt", f"color:{st.color}", f"text-align:{st.align}"]
        if st.bold:
            css.append("font-weight:bold")
        if st.italic:
            css.append("font-style:italic")
        if st.underline or st.strikethrough:  # the text engine draws one line at a time: underline wins
            css.append(f"text-decoration:{'underline' if st.underline else 'line-through'}")
        if st.line_height:
            css.append(f"line-height:{st.line_height:g}")
        if not st.wrap:
            css.append("white-space:nowrap")
        return f'<div style="{";".join(css)}">{body}</div>'

    def _measure(self, rect: pymupdf.Rect, markup: str, rotate: int, scale_low: float) -> tuple[float, float]:
        # the result depends only on these, so the same text in the same box is measured once
        key = (round(rect.width, 3), round(rect.height, 3), markup, rotate, scale_low, self.fonts.css)
        found = self._measured.get(key)
        if found is not None:
            return found
        page = self._scratch.new_page(width=rect.width, height=rect.height)
        try:
            spare, scale = page.insert_htmlbox(page.rect, markup, css=self.fonts.css, archive=self.fonts.archive,
                                               scale_low=scale_low, rotate=rotate)
        finally:
            self._scratch.delete_page(-1)
        if len(self._measured) > 20000:
            self._measured.clear()
        self._measured[key] = (spare, scale)
        return spare, scale

    def _fit_text(self, rect: pymupdf.Rect, markup: str, st: TextStyle) -> _Fit:
        if st.if_too_long == "shrink":
            scale_low = min(1.0, st.min_size / st.size) if st.min_size else DEFAULT_MIN_SCALE
        else:
            scale_low = 1.0
        spare, scale = self._measure(rect, markup, st.rotate, scale_low)
        if spare < 0:
            if scale_low >= 1.0:
                _, needed = self._measure(rect, markup, st.rotate, 0)
                hint = f"; it would fit at about {st.size * needed:.1f} pt" if 0 < needed < 1 else ""
                return _Fit(error=(f"text does not fit in its box at {st.size:g} pt{hint}. Make the box bigger, "
                                   "use a smaller size, or let the text shrink to fit"))
            return _Fit(error=f"text does not fit even at the smallest allowed size ({st.size * scale_low:.1f} pt)")
        # vertical alignment: move the text towards the box's "bottom" by part of the spare room
        shift = max(0.0, spare * _VALIGN_SHARE[st.valign] - 0.05)
        r = pymupdf.Rect(rect)
        if shift:
            if st.rotate == 0:
                r.y0 += shift
            elif st.rotate == 90:
                r.x0 += shift
            elif st.rotate == 180:
                r.y1 -= shift
            else:
                r.x1 -= shift
        return _Fit(rect=r, scale=scale, scale_low=max(0.0, min(scale_low, scale * 0.999)))

    def _text_drawer(self, fit: _Fit, markup: str, st: TextStyle, behind: bool) -> Callable[[pymupdf.Page], Optional[str]]:
        def draw(page: pymupdf.Page) -> Optional[str]:
            spare, _ = page.insert_htmlbox(fit.rect, markup, css=self.fonts.css, archive=self.fonts.archive,
                                           scale_low=fit.scale_low, rotate=st.rotate, opacity=st.opacity,
                                           overlay=not behind)
            return None if spare >= 0 else "text could not be drawn in its box"
        return draw

    # ---- image
    def _image(self, path: Path) -> bytes | str:
        """Image bytes, or an error message (cached per file)."""
        if path not in self._image_cache:
            if not path.is_file():
                self._image_cache[path] = f"image not found: {path}"
            else:
                data = path.read_bytes()
                try:
                    pymupdf.Pixmap(data)
                    self._image_cache[path] = data
                except Exception:
                    self._image_cache[path] = f"could not read {path.name} as an image (use PNG or JPG)"
        return self._image_cache[path]

    def _layout_image(self, f: ImageField, values: dict[str, str], plan: RowPlan, where: dict) -> None:
        filled = placeholders.fill(f.source, values)
        if not self._accept(self._if_empty(f.if_empty), filled, plan, where, "the image path"):
            return
        img = self._image(self.project.resolve(filled.text))
        if isinstance(img, str):
            plan.problems.append(error(img, **where))
            return
        for p in self._pages[f.id] or []:
            rect = self.box_rect(f.box)

            def draw(page: pymupdf.Page, rect=rect, img=img) -> None:
                page.insert_image(rect, stream=img, keep_proportion=f.fit == "contain",
                                  rotate=f.rotate, overlay=not f.behind)

            plan.placements.append(Placement(f.id, p, rect, draw))

    # ---- QR code
    def _qr_png(self, f: QrField, data: str, rect: pymupdf.Rect) -> bytes | str:
        key = (data, f.color, f.background, f.quiet_zone, f.error_correction, round(max(rect.width, rect.height)))
        if key not in self._qr_cache:
            import segno

            try:
                qr = segno.make(data, error=f.error_correction.lower(), micro=False, boost_error=False)
            except Exception as e:
                self._qr_cache[key] = f"could not make a QR code ({e})"
            else:
                modules = qr.symbol_size(border=f.quiet_zone)[0]
                scale = max(1, math.ceil(max(rect.width, rect.height) * 4 / modules))
                buf = io.BytesIO()
                qr.save(buf, kind="png", scale=scale, dark=f.color, light=f.background, border=f.quiet_zone)
                self._qr_cache[key] = buf.getvalue()
        return self._qr_cache[key]

    def _layout_qr(self, f: QrField, values: dict[str, str], plan: RowPlan, where: dict) -> None:
        filled = placeholders.fill(f.data, values)
        if not self._accept(self._if_empty(f.if_empty), filled, plan, where, "the QR data"):
            return
        if not filled.text.strip():
            return
        for p in self._pages[f.id] or []:
            rect = self.box_rect(f.box)
            png = self._qr_png(f, filled.text, rect)
            if isinstance(png, str):
                plan.problems.append(error(png, page=p + 1, **where))
                continue

            def draw(page: pymupdf.Page, rect=rect, png=png) -> None:
                page.insert_image(rect, stream=png, keep_proportion=True, rotate=f.rotate, overlay=not f.behind)

            plan.placements.append(Placement(f.id, p, rect, draw))

    # ---- rectangle
    def _layout_rect(self, f: RectField, plan: RowPlan) -> None:
        width = f.border_width * self.unit
        for p in self._pages[f.id] or []:
            rect = self.box_rect(f.box)
            radius = None
            if f.corner_radius:
                r = f.corner_radius * self.unit
                radius = (min(0.5, r / rect.width), min(0.5, r / rect.height))

            def draw(page: pymupdf.Page, rect=rect, radius=radius) -> None:
                page.draw_rect(
                    rect,
                    color=to_rgb(f.border_color) if f.border_color and width > 0 else None,
                    fill=to_rgb(f.fill) if f.fill else None,
                    width=width,
                    fill_opacity=f.opacity,
                    stroke_opacity=f.opacity,
                    overlay=not f.behind,
                    radius=radius,
                )

            plan.placements.append(Placement(f.id, p, rect, draw))

    # ------------------------------------------------------------------ rendering
    def output_template(self) -> pymupdf.Document:
        """The template as it goes into output files (pictures shrunk if output.compress_images is set)."""
        c = self.project.output.compress_images
        if c is None:
            return self.template
        if self._output_template is None:
            doc = pymupdf.open(stream=self.template.tobytes(), filetype="pdf")
            doc.rewrite_images(dpi_threshold=c.dpi + 1, dpi_target=c.dpi, quality=c.quality)
            self._output_template = doc
        return self._output_template

    def render(self, row: Row, n: int, *, force: bool = False, for_output: bool = True
               ) -> tuple[Optional[pymupdf.Document], list[Problem]]:
        """Fill the template for one row.

        Returns (document, problems). The document is None when the row has errors,
        unless ``force`` is set (then fields with errors are simply left out).
        ``for_output=False`` keeps every template page and the original pictures (for previews).
        """
        plan = self.layout(row, n)
        if not plan.ok and not force:
            return None, plan.problems
        doc = pymupdf.open()
        doc.insert_pdf(self.output_template() if for_output else self.template)
        for pl in plan.placements:
            msg = pl.draw(doc[pl.page])
            if msg:
                plan.problems.append(error(msg, row=row.number, field=pl.field_id, page=pl.page + 1))
        if for_output:
            keep = selection.resolve(self.project.output.pages, doc.page_count, "page")
            if keep != list(range(doc.page_count)):
                doc.select(keep)
        try:
            doc.subset_fonts()
        except Exception:  # pragma: no cover - subsetting is an optimisation only
            pass
        return doc, plan.problems

    # ------------------------------------------------------------------ output names
    def output_filename(self, row: Row, n: int) -> tuple[Optional[str], list[Problem]]:
        filled = placeholders.fill(self.project.output.filename, self.values(row, n))
        if filled.missing:
            return None, [error(f"the file name for each card uses {_columns(filled.missing)} that the guest list does not have",
                                row=row.number)]
        name = safe_filename(filled.text)
        if not name:
            why = f": {', '.join(filled.empty)} is blank" if filled.empty else ""
            return None, [error(
                f"the card's file name would be empty for this guest{why}. Add it to the guest list, "
                "or change the file name for each card",
                row=row.number, column=filled.empty[0] if filled.empty else None)]
        probs = []
        if filled.empty:
            probs.append(warning(f"this guest's file name is missing their {_columns(filled.empty, 'blank')}: {_quote(name)}",
                                 row=row.number))
        return name, probs

    # ------------------------------------------------------------------ whole-job helpers
    def check(self, rows: selection.Selection | None = None) -> Report:
        """Find every problem without writing anything."""
        report = Report(self.static_problems())
        if report.errors:
            return report  # fix these first; per-row checks would only repeat them
        names = UniqueNames()
        shared: dict[str, tuple[str, list[tuple[int, str]]]] = {}  # a name -> (as given, the later guests who get it)
        # a box with the same words for every guest ("Anaya & Rohan") warns once, not once per guest
        fixed = {f.id for f in self.project.fields if isinstance(f, TextField) and not placeholders.names(f.text)}
        warned: set[tuple[str, str]] = set()
        for n, row in self.select_rows(rows):
            for problem in self.layout(row, n).problems:
                if problem.level == "warning" and problem.field in fixed:
                    if (problem.field, problem.message) in warned:
                        continue
                    warned.add((problem.field, problem.message))
                    problem.row = None
                report.add(problem)
            if self.project.output.per_row:
                name, probs = self.output_filename(row, n)
                report.extend(probs)
                if name:
                    unique = names.take(name)
                    if unique != name:
                        shared.setdefault(name.casefold(), (name, []))[1].append((row.number, unique))
        for first, others in shared.values():
            if len(others) > 3:  # many guests, one name: the file name needs a column such as {Name}
                report.add(warning(
                    f"{len(others) + 1} cards get the same file name {_quote(first)}, so they are saved as "
                    f"{_quote(others[0][1])}, {_quote(others[1][1])} … Put a column such as {{Name}} in the file name "
                    "for each card"))
            else:  # a few guests who share a name: each one is told
                for number, unique in others:
                    report.add(warning(f"another guest's card has the same file name, so this one is saved as {_quote(unique)}",
                                       row=number))
        return report

    def longest_row(self) -> tuple[int, Row]:
        """The row with the most text to print — the best one to preview for overflow."""
        def size(item: tuple[int, Row]) -> int:
            n, row = item
            values = self.values(row, n)
            total = 0
            for f in self.project.fields:
                if f.enabled and isinstance(f, TextField):
                    total += len(placeholders.fill(f.text, values).text)
            return total

        return max(self.rows(), key=size)
