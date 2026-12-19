"""The guest list helper: bring in phone contacts, warn about duplicates, and save the edited
list back into the project's Excel or CSV file.

Saving changes only what was changed: other cells keep their formatting and formulas, other
sheets are left alone, and the first save in a session keeps a copy of the old file (.bak).
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from . import placeholders
from .data import CSV_SUFFIXES, EXCEL_SUFFIXES, DataTable, pick_sheet, read_table
from .errors import DataError, InviteKitError
from .models import Project, WhatsAppSettings
from .whatsapp import read_phone

NEW_LIST_NAME = "guests.xlsx"
TICK = "હા"  # what a ticked box (e.g. સહપરિવાર) writes into the cell
CONTACT_SUFFIXES = {".vcf", ".vcard"}

_PHONE_COLUMN = re.compile(r"phone|mobile|\bmob\b|whats ?app|ફોન|મોબાઈલ|મોબાઇલ", re.I)
_PHONE_COLUMN_WEAK = re.compile(r"contact|number|\bno\b|નંબર", re.I)  # only when nothing above matches
_NAME_COLUMN = re.compile(r"name|નામ", re.I)
_GUJARATI_COLUMN = re.compile(r"gujarati|ગુજરાતી", re.I)


class GuestListError(InviteKitError):
    """The guest list could not be read or saved."""


# ================================================================ contacts from a phone
@dataclass
class Contact:
    name: str
    phones: list[str] = field(default_factory=list)  # as written in the phone, mobile first


def read_contacts(filename: str, data: bytes) -> list[Contact]:
    """Contacts from a phone export (.vcf), a Google Contacts CSV, or any Excel/CSV list."""
    suffix = Path(filename).suffix.lower()
    if suffix in CONTACT_SUFFIXES:
        return parse_vcf(_decode(data))
    if suffix in EXCEL_SUFFIXES | CSV_SUFFIXES:
        return contacts_from_table(read_upload_table(filename, data))
    raise GuestListError(f"{Path(filename).name}: use a contacts file (.vcf) or an Excel or CSV file")


def read_upload_table(filename: str, data: bytes) -> DataTable:
    """An uploaded Excel or CSV file, read in memory (it is not kept)."""
    suffix = Path(filename).suffix.lower()
    if suffix not in EXCEL_SUFFIXES | CSV_SUFFIXES:
        raise GuestListError(f"{Path(filename).name}: use an Excel (.xlsx) or CSV file")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / f"upload{suffix}"
        path.write_bytes(data)
        try:
            return read_table(path)
        except DataError as e:
            raise GuestListError(str(e).replace("upload" + suffix, Path(filename).name)) from None


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")  # vCard 2.1 keeps non-English names in =XX codes anyway


_PROP = re.compile(r"^(?:[\w-]+\.)?([\w-]+)((?:;[^:]*)?):(.*)$", re.S)


def _is_quoted_printable(line: str) -> bool:
    return "QUOTED-PRINTABLE" in line.split(":", 1)[0].upper()


def parse_vcf(text: str) -> list[Contact]:
    """vCard 2.1 (Android), 3.0 (iPhone, Google) and 4.0: names and phone numbers only."""
    logical: list[str] = []
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if logical and line[:1] in (" ", "\t"):  # folded line
            logical[-1] += line[1:]
        elif logical and logical[-1].endswith("=") and _is_quoted_printable(logical[-1]):
            logical[-1] = logical[-1][:-1] + line  # quoted-printable soft line break
        else:
            logical.append(line)

    contacts: list[Contact] = []
    card: Optional[dict[str, Any]] = None
    for line in logical:
        m = _PROP.match(line)
        if not m:
            continue
        prop, value = m.group(1).upper(), m.group(3)
        if prop == "BEGIN" and value.strip().upper() == "VCARD":
            card = {"FN": "", "N": "", "ORG": "", "TEL": []}
            continue
        if card is None:
            continue
        if prop == "END" and value.strip().upper() == "VCARD":
            contact = _contact(card)
            if contact.name or contact.phones:
                contacts.append(contact)
            card = None
            continue
        if prop not in card:
            continue
        types, params = _params(m.group(2))
        encoding = params.get("ENCODING", "").upper()
        if encoding in ("B", "BASE64") or "BASE64" in types:
            continue
        if encoding == "QUOTED-PRINTABLE" or "QUOTED-PRINTABLE" in types:
            value = _quoted_printable(value, params.get("CHARSET", "utf-8"))
        if prop == "TEL":
            card["TEL"].append((value, types))
        elif not card[prop]:
            card[prop] = value
    return contacts


def _params(raw: str) -> tuple[set[str], dict[str, str]]:
    types: set[str] = set()
    named: dict[str, str] = {}
    for part in raw.split(";")[1:]:
        if "=" in part:
            key, val = part.split("=", 1)
            key, val = key.strip().upper(), val.strip().strip('"')
            if key == "TYPE":
                types.update(t.strip().upper() for t in val.split(",") if t.strip())
            else:
                named[key] = val
        elif part.strip():
            types.add(part.strip().upper())  # vCard 2.1 writes TEL;CELL;PREF
    return types, named


def _quoted_printable(value: str, charset: str) -> str:
    out = bytearray()
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "=":
            pair = value[i + 1:i + 3]
            if len(pair) == 2 and all(c in "0123456789abcdefABCDEF" for c in pair):
                out.append(int(pair, 16))
                i += 3
            else:
                i += 1  # a soft line break left over from folding
            continue
        out.extend(ch.encode("utf-8"))
        i += 1
    try:
        return out.decode(charset, errors="replace")
    except LookupError:
        return out.decode("utf-8", errors="replace")


def _unescape(value: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def _split(value: str) -> list[str]:
    return [_unescape(p).strip() for p in re.split(r"(?<!\\);", value)]


def _contact(card: dict[str, Any]) -> Contact:
    name = _unescape(card["FN"]).strip()
    if not name and card["N"]:
        family, given, middle = (_split(card["N"]) + ["", "", ""])[:3]
        name = " ".join(p for p in (given, middle, family) if p)
    if not name and card["ORG"]:
        name = _split(card["ORG"])[0]

    def rank(tel: tuple[str, set[str]]) -> int:
        types = tel[1]
        if types & {"CELL", "MOBILE", "IPHONE"}:
            return 0
        return 1 if "PREF" in types else 2

    phones: list[str] = []
    seen: set[str] = set()
    for value, types in sorted(card["TEL"], key=rank):  # stable: keeps the phone's order otherwise
        if types & {"FAX", "PAGER"}:
            continue
        text = _unescape(value).strip()
        if text.lower().startswith("tel:"):
            text = text[4:].strip()
        digits = re.sub(r"\D", "", text)
        if digits and digits[-10:] not in seen:
            seen.add(digits[-10:])
            phones.append(text)
    return Contact(re.sub(r"\s+", " ", name).strip(), phones)


_GOOGLE_PHONE = re.compile(r"^phone \d+ - value$", re.I)


def contacts_from_table(table: DataTable) -> list[Contact]:
    """Names and numbers from a spreadsheet, including a Google Contacts export."""
    cols = table.columns
    phone_cols = [c for c in cols if _GOOGLE_PHONE.match(c)] or _phone_like_columns(cols)[:1]
    if not phone_cols:  # no telling name: the column whose values look most like numbers
        def phone_like(c: str) -> int:
            return sum(bool(re.fullmatch(r"\+?[\d\s().-]{8,}", r.values.get(c, ""))) for r in table.rows)
        best = max(cols, key=phone_like, default=None)
        phone_cols = [best] if best and phone_like(best) else []
    lower = {c.lower(): c for c in cols}
    name_col = lower.get("name") or next(
        (c for c in cols if _NAME_COLUMN.search(c) and c not in phone_cols
         and not re.search(r"given|first|middle|last|family|additional|yomi|phonetic|nick|file", c, re.I)), None)
    parts = [lower.get(n) for n in ("first name", "given name", "middle name", "additional name", "last name", "family name")]
    others = [c for c in cols if c not in phone_cols]

    contacts: list[Contact] = []
    for row in table.rows:
        v = row.values
        name = v.get(name_col, "") if name_col else ""
        if not name:
            name = " ".join(v[c] for c in parts if c and v.get(c))
        if not name and not name_col and others:
            name = v.get(others[0], "")
        phones: list[str] = []
        for c in phone_cols:
            for p in re.split(r"\s*:::\s*", v.get(c, "")):  # Google puts several numbers in one cell
                if p.strip() and p.strip() not in phones:
                    phones.append(p.strip())
        if name or phones:
            contacts.append(Contact(re.sub(r"\s+", " ", name).strip(), phones))
    return contacts


# ================================================================ which columns mean what
def _phone_like_columns(columns: list[str]) -> list[str]:
    strong = [c for c in columns if _PHONE_COLUMN.search(c)]
    return strong or [c for c in columns if _PHONE_COLUMN_WEAK.search(c) and not _NAME_COLUMN.search(c)]


def phone_column(project: Project, columns: list[str]) -> Optional[str]:
    """The column with the WhatsApp numbers: the one in the WhatsApp settings, else one named like it."""
    names = placeholders.names((project.whatsapp or WhatsAppSettings()).phone)
    if len(names) == 1 and names[0] in columns:
        return names[0]
    return next(iter(_phone_like_columns(columns)), None)


def name_column(columns: list[str]) -> Optional[str]:
    """Where an imported contact's name goes: a 'Name' column that is not the Gujarati one."""
    for c in columns:
        if c.lower() == "name":
            return c
    return next((c for c in columns if _NAME_COLUMN.search(c) and not _GUJARATI_COLUMN.search(c)), None)


# ================================================================ duplicates and mistakes
_HONORIFICS = {
    "shri", "shree", "sri", "smt", "mr", "mrs", "ms", "miss", "dr", "bhai", "ben", "behen", "bahen", "ji",
    "kumari", "ku", "શ્રી", "શ્રીમતી", "શ્રીમાન", "ભાઈ", "ભાઇ", "બેન", "બહેન", "જી", "કુ", "ડૉ", "ડો", "સૌ",
}
_SUFFIXES = ("bhai", "ben", "ભાઈ", "ભાઇ", "બેન", "બહેન")


def name_key(text: str) -> str:
    """A name reduced to what matters for spotting the same person twice:
    'Rameshbhai Patel', 'ramesh  patel' and 'Shri Ramesh Patel' all give 'rameshpatel'."""
    t = unicodedata.normalize("NFKC", text).casefold().replace("‌", "").replace("‍", "")
    words = []
    for w in t.split():
        w = "".join(ch for ch in w if unicodedata.category(ch)[0] in "LMN")  # keeps Gujarati vowel signs
        if w:
            words.append(w)
    kept = []
    for w in words:
        if w in _HONORIFICS:
            continue
        for s in _SUFFIXES:
            if w.endswith(s) and len(w) > len(s) + 1:
                w = w[: -len(s)]
                break
        kept.append(w)
    return "".join(kept or words)


def _typo_apart(a: str, b: str) -> bool:
    """One letter added, left out, or two neighbours swapped ('Bharat' / 'Bharath').
    A changed letter does not count: 'Ramesh' and 'Rakesh' are different people."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def guest_warnings(columns: list[str], rows: list[dict[str, str]], *, phone_col: Optional[str],
                   country_code: str = "91") -> list[list[str]]:
    """For each guest, what is worth a second look: no number, a number used twice or not a number
    at all, and names that look like another guest's. Guests are numbered as in the editor (#1, #2 …).
    Guests who share a number or a name get one line listing all the others."""
    out: list[list[str]] = [[] for _ in rows]
    name_cols = [c for c in columns if _NAME_COLUMN.search(c)]
    label_col = (name_cols or columns or [None])[0]

    def name_of(i: int) -> str:
        return (rows[i].get(label_col, "") if label_col else "").strip()

    def others(js: list[int]) -> str:
        """'Asha (#2)', 'Asha (#2, #9)' or 'Asha (#2) and Ashaben (#9)': the same name is written once."""
        groups: dict[str, list[str]] = {}
        for j in js[:6]:
            groups.setdefault(name_of(j), []).append(f"#{j + 1}")
        parts = [f"{name} ({', '.join(nums)})" if name else ", ".join(nums) for name, nums in groups.items()]
        text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
        return text + (f" and {len(js) - 6} more" if len(js) > 6 else "")

    def group(members: list[int], text: str) -> None:
        for i in members:
            if len(out[i]) < 4:
                out[i].append(f"{text} {others([j for j in members if j != i])}")

    if phone_col in columns:
        by_number: dict[str, list[int]] = {}
        for i, r in enumerate(rows):
            text = r.get(phone_col, "").strip()
            if not text:
                if any(v.strip() for v in r.values()):  # a guest, not an empty row
                    out[i].append("No phone number")
                continue
            digits, why = read_phone(text, country_code)
            if digits is None:
                out[i].append(why[:1].upper() + why[1:])
            else:
                by_number.setdefault(digits, []).append(i)
        for members in by_number.values():
            if len(members) > 1:
                group(members, "Same number as")

    if name_cols:  # a guest with a number but no name: their card would have an empty place
        for i, r in enumerate(rows):
            if not r.get(name_cols[0], "").strip() and any(v.strip() for v in r.values()):
                out[i].insert(0, "No name")

    for col in name_cols:
        what = "name" if len(name_cols) == 1 else col  # "Same name as …", or "Same Gujarati Name as …"
        keys = [name_key(r.get(col, "")) for r in rows]
        by_key: dict[str, list[int]] = {}
        by_length: dict[int, list[int]] = {}
        for i, k in enumerate(keys):
            if not k:
                continue
            if k in by_key:
                by_key[k].append(i)
                continue
            by_key[k] = [i]
            if len(k) >= 5:
                for j in by_length.get(len(k) - 1, []) + by_length.get(len(k), []) + by_length.get(len(k) + 1, []):
                    if _typo_apart(keys[j], k):
                        for a, b in ((j, i), (i, j)):
                            if len(out[a]) < 4:
                                out[a].append(f"{what[:1].upper()}{what[1:]} looks like {others([b])}")
                by_length.setdefault(len(k), []).append(i)
        for members in by_key.values():
            if len(members) > 1:
                group(members, f"Same {what} as")
    return out


# ================================================================ reading and saving
@dataclass
class GuestRow:
    number: Optional[int]  # the row in the spreadsheet; None for a guest added in the editor
    values: dict[str, str]


def file_version(path: Path) -> Optional[str]:
    """Changes whenever the file's content changes (so edits made in Excel meanwhile are noticed)."""
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:20]
    except OSError:
        return None


def load_guests(project: Project) -> dict[str, Any]:
    """The whole guest list for the editor (every row, also those a data.where rule leaves out)."""
    if project.data is None:
        columns: list[str] = []
        rows: list[dict] = []
        file = version = None
    else:
        d = project.data
        path = project.resolve(d.file)
        version = file_version(path)
        table = read_table(path, d.sheet, d.header_row, d.encoding, d.delimiter)
        columns, file = table.columns, d.file
        rows = [{"number": r.number, "values": r.values} for r in table.rows]
    return {
        "file": file,
        "new_file": None if file else _new_list_path(project.root).name,
        "version": version,
        "columns": columns,
        "rows": rows,
        "phone_column": phone_column(project, columns),
        "name_column": name_column(columns),
        "country_code": (project.whatsapp or WhatsAppSettings()).country_code,
        "tick": TICK,
    }


def _clean(value: Any) -> str:
    return re.sub(r"[\r\n]+", " ", str(value if value is not None else "")).strip()


def _check_columns(columns: list[str], existing: list[str]) -> list[str]:
    out: list[str] = []
    for c in columns:
        c = c if c in existing else re.sub(r"\s+", " ", str(c)).strip()
        if c not in existing:
            if not c:
                raise GuestListError("Every new column needs a name.")
            if "{" in c or "}" in c:
                raise GuestListError(f"A column name cannot contain {{ or }} ('{c}').")
            if c.startswith("_"):
                raise GuestListError(f"A column name cannot start with _ ('{c}'): names like _n are built in.")
        if c in out:
            raise GuestListError(f"There are two columns called '{c}'.")
        out.append(c)
    if not out:
        raise GuestListError("The guest list needs at least one column.")
    kept = [c for c in existing if c in out]  # a column already in the file may be removed, not moved
    if out[:len(kept)] != kept:
        raise GuestListError("Columns already in the file cannot be renamed or moved here. "
                             "Do that in Excel, then reopen the guest list.")
    return out


def _new_list_path(folder: Path) -> Path:
    path = folder / NEW_LIST_NAME
    n = 2
    while path.exists():
        path = folder / f"{Path(NEW_LIST_NAME).stem} ({n}){Path(NEW_LIST_NAME).suffix}"
        n += 1
    return path


def _atomic_save(path: Path, write: Callable[[Path], None]) -> None:
    tmp = path.with_name(f".{path.stem}.saving{path.suffix}")
    try:
        write(tmp)
        os.replace(tmp, path)
    except PermissionError:
        raise GuestListError(f"{path.name} is open in another program (Excel?). Close it there, then save again.") from None
    finally:
        if tmp.exists():
            tmp.unlink()


@dataclass
class _Plan:
    header_row: int
    columns: list[str]  # the columns when saved
    new_columns: list[str]
    layout: list[str]  # the file's columns while writing: those already there, then the new ones
    removed: list[str]  # columns already in the file that are taken out
    edits: list[tuple[int, dict[str, str]]]
    deleted: list[int]
    added: list[GuestRow]


def save_guests(project: Project, columns: list[str], rows: list[GuestRow], version: Optional[str],
                *, backup: bool = False) -> Path:
    """Write the edited guest list. Guests left out of ``rows`` are removed; empty guests are
    dropped. Without a guest list yet, a new guests.xlsx is made next to the project."""
    return write_guests(project, columns, rows, version, backup=backup)[0]


def write_guests(project: Project, columns: list[str], rows: list[GuestRow], version: Optional[str],
                 *, backup: bool = False) -> tuple[Path, list[Optional[int]]]:
    """Like :func:`save_guests`, and also says where each of ``rows`` is in the file now: its new
    row number (removed rows above it move it up; new guests get one), or None for an empty row
    that was left out. The editor saves as you type and needs these for its next save."""
    if project.data is None:
        columns = _check_columns(columns, [])
        guests = _cleaned(rows, columns)
        path = _new_list_path(project.root)
        _write_new_xlsx(path, columns, guests)
        return path, _numbers(rows, columns, deleted=[], first_added=2)

    d = project.data
    path = project.resolve(d.file)
    if file_version(path) != version:
        raise GuestListError(f"{path.name} was changed outside InviteKit after you opened the guest list. "
                             "Close the guest list and open it again to see those changes.")
    before = read_table(path, d.sheet, d.header_row, d.encoding, d.delimiter)
    columns = _check_columns(columns, before.columns)
    guests = _cleaned(rows, columns)
    known = {r.number: r for r in before.rows}
    kept: set[int] = set()
    edits: list[tuple[int, dict[str, str]]] = []
    for g in guests:
        if g.number is None:
            continue
        if g.number not in known or g.number in kept:
            raise GuestListError("The guest list in the editor no longer matches the file. Close it and open it again.")
        kept.add(g.number)
        old = known[g.number].values
        changes = {c: v for c, v in g.values.items() if v != old.get(c, "")}
        if changes:
            edits.append((g.number, changes))
    new_columns = [c for c in columns if c not in before.columns]
    plan = _Plan(header_row=d.header_row, columns=columns, new_columns=new_columns,
                 layout=before.columns + new_columns, removed=[c for c in before.columns if c not in columns],
                 edits=edits, deleted=sorted(set(known) - kept), added=[g for g in guests if g.number is None])
    if backup:
        shutil.copyfile(path, path.with_name(path.name + ".bak"))
    if path.suffix.lower() in EXCEL_SUFFIXES:
        first_added = _save_xlsx(path, d.sheet, plan)
    else:
        first_added = _save_csv(path, d.encoding, d.delimiter or ("\t" if path.suffix.lower() == ".tsv" else ","), plan)
    return path, _numbers(rows, columns, deleted=plan.deleted, first_added=first_added)


def _cleaned(rows: list[GuestRow], columns: list[str]) -> list[GuestRow]:
    out = [GuestRow(r.number, {c: _clean(r.values.get(c, "")) for c in columns}) for r in rows]
    return [r for r in out if any(r.values.values())]


def _numbers(rows: list[GuestRow], columns: list[str], *, deleted: list[int], first_added: int) -> list[Optional[int]]:
    """Where each of ``rows`` ended up (see write_guests)."""
    out: list[Optional[int]] = []
    added = 0
    for r in rows:
        if not any(_clean(r.values.get(c, "")) for c in columns):
            out.append(None)
        elif r.number is None:
            out.append(first_added + added)
            added += 1
        else:
            out.append(r.number - sum(d < r.number for d in deleted))
    return out


def _excel_value(text: str, old: Any) -> Any:
    """Numbers stay numbers in Excel when the cell held a number; everything else is text."""
    if isinstance(old, (int, float)) and not isinstance(old, bool) and re.fullmatch(r"-?(0|[1-9]\d*)(\.\d+)?", text):
        return float(text) if "." in text else int(text)
    return text or None


def _save_xlsx(path: Path, sheet: int | str, plan: _Plan) -> int:
    """Returns the row number of the first added guest."""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, keep_vba=path.suffix.lower() == ".xlsm")
    except Exception as e:  # corrupt or password protected
        raise GuestListError(f"{path.name}: could not open the workbook ({e})") from None
    try:
        ws = pick_sheet(wb, sheet, path.name)
        col = {c: i for i, c in enumerate(plan.layout, start=1)}
        for c in plan.new_columns:
            ws.cell(plan.header_row, col[c]).value = c
        for number, changes in plan.edits:
            for c, v in changes.items():
                cell = ws.cell(number, col[c])
                cell.value = _excel_value(v, cell.value)
        for number in reversed(plan.deleted):
            ws.delete_rows(number)
        last = plan.header_row
        for i, values in enumerate(ws.iter_rows(min_row=plan.header_row + 1, values_only=True), start=plan.header_row + 1):
            if any(v not in (None, "") for v in values):
                last = i
        for offset, g in enumerate(plan.added, start=1):
            for c, v in g.values.items():
                if v:
                    ws.cell(last + offset, col[c]).value = v
        for c in sorted(plan.removed, key=col.get, reverse=True):  # the column goes, the ones after it move left
            ws.delete_cols(col[c])
        _atomic_save(path, lambda tmp: wb.save(tmp))
        return last + 1
    finally:
        wb.close()


def _save_csv(path: Path, encoding: str, delimiter: str, plan: _Plan) -> int:
    """Returns the row number of the first added guest."""
    with path.open(newline="", encoding=encoding) as fh:
        raw = list(csv.reader(fh, delimiter=delimiter))

    def put(line_no: int, idx: int, value: str) -> None:
        line = raw[line_no - 1]
        if len(line) <= idx:
            line.extend([""] * (idx + 1 - len(line)))
        line[idx] = value

    for c in plan.new_columns:
        put(plan.header_row, plan.layout.index(c), c)
    for number, changes in plan.edits:
        for c, v in changes.items():
            put(number, plan.layout.index(c), v)
    for number in reversed(plan.deleted):
        del raw[number - 1]
    while len(raw) > plan.header_row and not any(cell.strip() for cell in raw[-1]):
        raw.pop()
    first_added = len(raw) + 1
    raw.extend([g.values.get(c, "") for c in plan.layout] for g in plan.added)
    for idx in sorted((plan.layout.index(c) for c in plan.removed), reverse=True):
        for line in raw:
            if idx < len(line):
                del line[idx]

    buf = io.StringIO()
    csv.writer(buf, delimiter=delimiter).writerows(raw)
    target = "utf-8-sig" if encoding.lower().replace("_", "-") in ("utf-8", "utf8", "utf-8-sig") else encoding
    try:
        data = buf.getvalue().encode(target)  # utf-8 with a BOM, so Excel shows Gujarati correctly
    except UnicodeEncodeError:
        raise GuestListError(f"{path.name} is saved as {encoding}, which cannot hold some of these letters. "
                             "Open it in Excel, save it as 'CSV UTF-8', and try again.") from None
    _atomic_save(path, lambda tmp: tmp.write_bytes(data))
    return first_added


def _write_new_xlsx(path: Path, columns: list[str], rows: list[GuestRow]) -> None:
    import openpyxl
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Guests"
    ws.append(columns)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for g in rows:
        ws.append([g.values.get(c) or None for c in columns])
    ws.freeze_panes = "A2"
    for i, c in enumerate(columns, start=1):
        ws.column_dimensions[get_column_letter(i)].width = max(14, min(40, len(c) + 6))
    _atomic_save(path, lambda tmp: wb.save(tmp))
