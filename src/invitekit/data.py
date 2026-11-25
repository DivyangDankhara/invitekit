"""Read rows from Excel (.xlsx/.xlsm) or CSV/TSV files. Every value becomes text."""

from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import DataError

EXCEL_SUFFIXES = {".xlsx", ".xlsm"}
CSV_SUFFIXES = {".csv", ".tsv", ".txt"}


@dataclass
class Row:
    number: int  # row number in the spreadsheet (1-based, as Excel shows it)
    values: dict[str, str]


@dataclass
class DataTable:
    columns: list[str]
    rows: list[Row] = field(default_factory=list)
    source: str = ""

    def __len__(self) -> int:
        return len(self.rows)


def cell_text(value: Any) -> str:
    """Excel cell -> text the way a person would type it (11, not 11.0)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else format(value, "g")
    if isinstance(value, dt.datetime):
        return value.date().isoformat() if value.time() == dt.time() else value.isoformat(sep=" ", timespec="minutes")
    if isinstance(value, (dt.date, dt.time)):
        return value.isoformat()
    return str(value).strip()


def _make_columns(header: list[Any]) -> list[str]:
    cols: list[str] = []
    for i, h in enumerate(header, start=1):
        name = cell_text(h) or f"Column {i}"
        base, n = name, 2
        while name in cols:
            name = f"{base} ({n})"
            n += 1
        cols.append(name)
    return cols


def _table(raw_rows: list[list[Any]], header_row: int, source: str) -> DataTable:
    if len(raw_rows) < header_row:
        raise DataError(f"{source}: there is no row {header_row} to read column names from")
    header = list(raw_rows[header_row - 1])
    # drop trailing empty header cells (Excel often reports extra blank columns)
    while header and cell_text(header[-1]) == "":
        header.pop()
    if not header:
        raise DataError(f"{source}: row {header_row} is empty, so there are no column names")
    columns = _make_columns(header)
    table = DataTable(columns=columns, source=source)
    for offset, raw in enumerate(raw_rows[header_row:], start=header_row + 1):
        cells = list(raw)[: len(columns)]
        cells += [None] * (len(columns) - len(cells))
        values = {c: cell_text(v) for c, v in zip(columns, cells)}
        if any(values.values()):
            table.rows.append(Row(number=offset, values=values))
    return table


def read_table(
    path: str | Path,
    sheet: int | str = 1,
    header_row: int = 1,
    encoding: str = "utf-8-sig",
    delimiter: str | None = None,
) -> DataTable:
    path = Path(path)
    if not path.is_file():
        raise DataError(f"data file not found: {path}")
    suffix = path.suffix.lower()
    if suffix in EXCEL_SUFFIXES:
        return _read_excel(path, sheet, header_row)
    if suffix in CSV_SUFFIXES:
        return _read_csv(path, header_row, encoding, delimiter or ("\t" if suffix == ".tsv" else ","))
    if suffix == ".xls":
        raise DataError(f"{path.name}: old .xls files are not supported; open it in Excel and save as .xlsx")
    raise DataError(f"{path.name}: unsupported file type; use .xlsx, .xlsm, .csv or .tsv")


def pick_sheet(wb: Any, sheet: int | str, filename: str) -> Any:
    """The worksheet that ``data.sheet`` names: a position (1 = first) or a sheet name."""
    names = wb.sheetnames
    if isinstance(sheet, int) or (isinstance(sheet, str) and sheet.isdigit() and sheet not in names):
        idx = int(sheet)
        if not 1 <= idx <= len(names):
            raise DataError(f"{filename}: there is no sheet {idx} (sheets: {', '.join(names)})")
        return wb[names[idx - 1]]
    if sheet not in names:
        raise DataError(f"{filename}: there is no sheet called '{sheet}' (sheets: {', '.join(names)})")
    return wb[sheet]


def _read_excel(path: Path, sheet: int | str, header_row: int) -> DataTable:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as e:  # corrupt file, password protected, …
        raise DataError(f"{path.name}: could not open the workbook ({e})") from None
    try:
        ws = pick_sheet(wb, sheet, path.name)
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()
    return _table(rows, header_row, f"{path.name} / {ws.title}")


def _read_csv(path: Path, header_row: int, encoding: str, delimiter: str) -> DataTable:
    try:
        with path.open(newline="", encoding=encoding) as fh:
            rows = list(csv.reader(fh, delimiter=delimiter))
    except UnicodeDecodeError:
        raise DataError(
            f"{path.name}: could not read the text as {encoding}. Save it as 'CSV UTF-8' "
            "or set data.encoding (for example cp1252)"
        ) from None
    return _table(rows, header_row, path.name)
