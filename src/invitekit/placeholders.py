"""``{Column Name}`` placeholders in texts, file names, image paths and QR data.

* ``{Full Name}`` is replaced by that column's value for the current row.
* Column names may contain spaces and any language (``{પૂરું નામ}``).
* ``{Full Name|url}`` writes the value so it can go inside a web link (``Asha Patel`` becomes
  ``Asha%20Patel``; Gujarati letters are encoded too), e.g. in an RSVP link or a QR code.
* Write ``{{`` or ``}}`` for a literal brace.
* Built-in values: ``{_n}`` position of the row (1, 2, 3 …), ``{_row}`` row number
  in the spreadsheet, ``{_total}`` number of rows.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from urllib.parse import quote

BUILTINS = ("_n", "_row", "_total")

# {Column|option}: how the value is written. Anything else after a | is part of the column name.
OPTIONS: dict[str, Callable[[str], str]] = {
    "url": lambda value: quote(value, safe=""),
}

_TOKEN = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")


def split_option(inside: str) -> tuple[str, str | None]:
    """``"Full Name|url"`` -> (``"Full Name"``, ``"url"``); a name without a known option is kept whole."""
    name, bar, option = inside.rpartition("|")
    if bar and option.strip().lower() in OPTIONS and name.strip():
        return name.strip(), option.strip().lower()
    return inside.strip(), None


def _parse(template: str) -> list[str | tuple[str, str | None]]:
    """Split into literal strings and (placeholder name, option) tuples."""
    parts: list[str | tuple[str, str | None]] = []
    pos = 0
    for m in _TOKEN.finditer(template):
        if m.start() > pos:
            parts.append(template[pos:m.start()])
        tok = m.group(0)
        if tok == "{{":
            parts.append("{")
        elif tok == "}}":
            parts.append("}")
        elif tok in ("{", "}"):
            other = "}" if tok == "{" else "{"
            raise ValueError(
                f"unmatched '{tok}' in {template!r}: a column name goes between {{ and }}; "
                f"finish it with {other}, or write {tok * 2} to print the {tok} itself"
            )
        else:
            name, option = split_option(m.group(1))
            if not name:
                raise ValueError(f"empty placeholder {{}} in {template!r}")
            parts.append((name, option))
        pos = m.end()
    if pos < len(template):
        parts.append(template[pos:])
    return parts


def check_syntax(template: str) -> str:
    _parse(template)
    return template


def names(template: str) -> list[str]:
    """Placeholder names used in ``template``, in order, without duplicates."""
    out: list[str] = []
    for p in _parse(template):
        if isinstance(p, tuple) and p[0] not in out:
            out.append(p[0])
    return out


@dataclass
class Filled:
    text: str
    missing: list[str] = field(default_factory=list)  # names not present in the row at all
    empty: list[str] = field(default_factory=list)  # names present but blank


def fill(template: str, values: Mapping[str, str], escape: Callable[[str], str] | None = None) -> Filled:
    """Replace placeholders with row values. ``escape`` is applied to values only."""
    result = Filled(text="")
    out: list[str] = []
    for p in _parse(template):
        if isinstance(p, str):
            out.append(p)
            continue
        name, option = p
        if name not in values:
            result.missing.append(name)
            continue
        value = values[name]
        if value == "":
            result.empty.append(name)
        if option:
            value = OPTIONS[option](value)
        out.append(escape(value) if escape else value)
    result.text = "".join(out)
    return result
