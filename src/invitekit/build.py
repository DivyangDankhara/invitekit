"""Generate the output files for a project."""

from __future__ import annotations

import csv
import hashlib
import zipfile
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, Optional

import pymupdf

from . import placeholders, selection
from .data import DataTable
from .engine import Engine
from .pictures import FOLDER as PICTURES_FOLDER, write_pictures
from .models import ImageField, Project, QrField, TextField
from .naming import UniqueNames, safe_filename
from .report import Report, error

ProgressCallback = Callable[[int, int, str], None]  # (done, total, label)

# Which PDF belongs to which spreadsheet row. Written next to the PDFs; used when sending.
MANIFEST_NAME = "invitations.csv"


class Made(NamedTuple):
    file: Path
    check: str  # card_check() of the guest when the PDF was made ("" in older manifests)


def card_columns(project: Project) -> list[str]:
    """Every column (and built-in like _n) whose value ends up in a guest's PDF or its name."""
    names: list[str] = []

    def add(found: list[str]) -> None:
        names.extend(n for n in found if n not in names)

    for f in project.fields:
        if not f.enabled:
            continue
        if isinstance(f, TextField):
            add(placeholders.names(f.text))
        elif isinstance(f, ImageField):
            add(placeholders.names(f.source))
        elif isinstance(f, QrField):
            add(placeholders.names(f.data))
        if f.show_if is not None:
            add(f.show_if.columns())
    add(placeholders.names(project.output.filename))
    return names


def card_check(columns: list[str], values: Mapping[str, str]) -> str:
    """A short fingerprint of what a guest's card says. If the guest list changes after the
    PDF was made (a name corrected, rows moved), the fingerprint no longer matches, so the
    old PDF is never sent to the wrong person or with an old spelling."""
    blob = "\x1e".join(f"{c}\x1f{values.get(c, '')}" for c in sorted(columns))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def read_made(out_dir: Path) -> dict[int, Made]:
    """Spreadsheet row number -> the PDF made for it (and its fingerprint), for files that still exist."""
    path = Path(out_dir) / MANIFEST_NAME
    found: dict[int, Made] = {}
    if not path.is_file():
        return found
    with path.open(newline="", encoding="utf-8") as fh:
        for rec in csv.DictReader(fh):
            try:
                pdf = Path(out_dir) / rec["file"]
                if pdf.is_file():
                    found[int(rec["row"])] = Made(pdf, rec.get("check") or "")
            except (KeyError, TypeError, ValueError):
                continue
    return found


def card_state_rows(project: Project, table: DataTable) -> dict[int, str]:
    """Each guest's card (by spreadsheet row): "made" (matches the list), "stale" (made before the
    guest list changed) or "missing" (not made yet)."""
    made = read_made(project.resolve(project.output.folder))
    columns = card_columns(project)
    out: dict[int, str] = {}
    if not project.output.per_row:
        return out
    for n, row in enumerate(table.rows, start=1):
        entry = made.get(row.number)
        values = {**row.values, "_n": str(n), "_row": str(row.number), "_total": str(len(table.rows))}
        if entry is None:
            out[row.number] = "missing"
        elif entry.check and entry.check != card_check(columns, values):
            out[row.number] = "stale"
        else:
            out[row.number] = "made"
    return out


def card_states(project: Project, table: DataTable) -> dict[str, int]:
    """How many guests have a card that matches the guest list, an out-of-date one, or none yet."""
    states = list(card_state_rows(project, table).values())
    return {"made": states.count("made"), "stale": states.count("stale"),
            "missing": states.count("missing"), "total": len(states)}


def assemble_extras(project: Project, table: DataTable, out_dir: Path) -> tuple[Optional[Path], Optional[Path]]:
    """Write the one-PDF-with-every-card and the zip from all the cards made so far, in guest-list
    order (after making only some of them, these still hold every card)."""
    made = read_made(out_dir)
    files = [made[r.number].file for r in table.rows if r.number in made]
    combined = zipped = None
    if project.output.combined and files:
        combined = Path(out_dir) / safe_filename(project.output.combined)
        doc = pymupdf.open()
        try:
            for f in files:
                with pymupdf.open(f) as part:
                    doc.insert_pdf(part)
            doc.save(combined, garbage=4, deflate=True)
        finally:
            doc.close()
    if project.output.zip and files:
        zipped = Path(out_dir) / safe_filename(project.output.zip, ".zip")
        with zipfile.ZipFile(zipped, "w", compression=zipfile.ZIP_STORED) as zf:
            for f in files:
                zf.write(f, arcname=f.name)
    return combined, zipped


def read_manifest(out_dir: Path) -> dict[int, Path]:
    """Spreadsheet row number -> PDF, for files that still exist."""
    return {row: made.file for row, made in read_made(out_dir).items()}


def _write_manifest(out_dir: Path, new: dict[int, Made]) -> None:
    merged = {**read_made(out_dir), **new}  # a partial build (--rows) keeps the other rows
    with (Path(out_dir) / MANIFEST_NAME).open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["row", "file", "check"])
        for row in sorted(merged):
            w.writerow([row, merged[row].file.name, merged[row].check])


@dataclass
class BuildResult:
    files: list[Path] = field(default_factory=list)  # per-row PDFs
    combined: Optional[Path] = None
    zip: Optional[Path] = None
    pictures: list[Path] = field(default_factory=list)  # with output.pictures: each card's pages as JPGs
    failed_rows: list[int] = field(default_factory=list)  # spreadsheet row numbers
    report: Report = field(default_factory=Report)

    @property
    def ok(self) -> bool:
        return self.report.ok and not self.failed_rows


def build(
    project: Project,
    *,
    rows: selection.Selection | None = None,
    out_dir: str | Path | None = None,
    on_progress: ProgressCallback | None = None,
    engine: Engine | None = None,
) -> BuildResult:
    """Write the outputs. Rows with errors are skipped and listed in ``failed_rows``;
    problems that affect every row (e.g. an unknown column) stop the build before
    anything is written."""
    own_engine = engine is None
    engine = engine or Engine(project)
    result = BuildResult()
    try:
        result.report.extend(engine.static_problems())
        if result.report.errors:
            return result

        selected = engine.select_rows(rows)  # may raise ValueError for a bad selection: before any file is touched
        out = Path(out_dir) if out_dir is not None else project.resolve(project.output.folder)
        out.mkdir(parents=True, exist_ok=True)
        names = UniqueNames()
        combined_name = safe_filename(project.output.combined) if project.output.combined else ""
        if combined_name:
            names.take(combined_name)  # keep per-row files from overwriting it
        combined = pymupdf.open() if combined_name else None
        row_files: dict[int, Made] = {}
        check_columns = card_columns(project)

        for i, (n, row) in enumerate(selected, start=1):
            doc, problems = engine.render(row, n)
            result.report.extend(problems)
            label = f"row {row.number}"
            if doc is None:
                result.failed_rows.append(row.number)
            else:
                if project.output.per_row:
                    name, name_problems = engine.output_filename(row, n)
                    result.report.extend(name_problems)
                    if name is None:
                        result.failed_rows.append(row.number)
                    else:
                        path = out / names.take(name)
                        doc.save(path, garbage=3, deflate=True)
                        result.files.append(path)
                        if project.output.pictures:
                            result.pictures += write_pictures(path, out / PICTURES_FOLDER)
                        row_files[row.number] = Made(path, card_check(check_columns, engine.values(row, n)))
                        label = path.name
                if combined is not None:
                    combined.insert_pdf(doc)
                doc.close()
            if on_progress:
                on_progress(i, len(selected), label)

        if row_files:
            _write_manifest(out, row_files)

        if combined is not None:
            if combined.page_count:
                result.combined = out / combined_name
                combined.save(result.combined, garbage=4, deflate=True)  # garbage=4 shares repeated pictures
            combined.close()

        if project.output.zip and result.files:
            zip_name = safe_filename(project.output.zip, ".zip")
            if not zip_name:
                result.report.add(error("output.zip: the zip file name is empty"))
            else:
                result.zip = out / zip_name
                with zipfile.ZipFile(result.zip, "w", compression=zipfile.ZIP_STORED) as zf:
                    for f in result.files:
                        zf.write(f, arcname=f.name)
        return result
    finally:
        if own_engine:
            engine.close()
