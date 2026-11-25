"""Page / row selections such as ``3``, ``"all"``, ``"2-4"``, ``"1,4,6"`` or ``[1, 4]``.

Numbers are 1-based for people; the functions return 0-based indexes.
Negative numbers count from the end (-1 is the last one).
"""

from __future__ import annotations

import re
from typing import Union

Selection = Union[int, str, list[Union[int, str]]]

_INT = re.compile(r"^-?\d+$")
_RANGE = re.compile(r"^(\d+)\s*-\s*(\d*)$")
_WORDS = {"all", "first", "last", "odd", "even"}


def _tokens(spec: Selection) -> list[str]:
    if isinstance(spec, bool):
        raise ValueError("expected a number, a range like \"2-4\", a list, or one of: all, first, last, odd, even")
    if isinstance(spec, int):
        return [str(spec)]
    if isinstance(spec, str):
        parts = spec.split(",")
    elif isinstance(spec, (list, tuple)):
        parts = []
        for item in spec:
            parts.extend(_tokens(item))
    else:
        raise ValueError("expected a number, a range like \"2-4\", a list, or one of: all, first, last, odd, even")
    tokens = [p.strip().lower() for p in parts]
    if not tokens or any(t == "" for t in tokens):
        raise ValueError(f"empty entry in selection {spec!r}")
    return tokens


def check_syntax(spec: Selection) -> Selection:
    """Validate the format without knowing how many pages/rows exist."""
    for t in _tokens(spec):
        if t in _WORDS or _RANGE.match(t):
            continue
        if _INT.match(t):
            if int(t) == 0:
                raise ValueError("numbering starts at 1 (use -1 for the last one)")
            continue
        raise ValueError(
            f"'{t}' is not understood. Use a number (3), a range (2-4 or 3-), "
            "a list (1,4,6) or one of: all, first, last, odd, even"
        )
    return spec


def resolve_rows(spec: Selection, numbers: list[int]) -> list[int]:
    """Select data rows by their spreadsheet row numbers (as Excel shows them).

    ``numbers`` are the row numbers that hold data, in order. Returns 0-based indexes
    into that list. Ranges keep the data rows that fall inside them; ``first``,
    ``last``, ``all`` and negative numbers count data rows.
    """
    check_syntax(spec)
    if not numbers:
        raise ValueError("there are no data rows")
    index_of = {num: i for i, num in enumerate(numbers)}
    span = f"data rows are {numbers[0]}–{numbers[-1]}" if len(numbers) > 1 else f"the only data row is {numbers[0]}"
    picked: list[int] = []

    def add(i: int) -> None:
        if i not in picked:
            picked.append(i)

    for t in _tokens(spec):
        if t == "all":
            for i in range(len(numbers)):
                add(i)
        elif t == "first":
            add(0)
        elif t == "last":
            add(len(numbers) - 1)
        elif t in ("odd", "even"):
            for i, num in enumerate(numbers):
                if num % 2 == (1 if t == "odd" else 0):
                    add(i)
        elif _INT.match(t):
            k = int(t)
            if k < 0:
                if -k > len(numbers):
                    raise ValueError(f"there are only {len(numbers)} data rows")
                add(len(numbers) + k)
            elif k in index_of:
                add(index_of[k])
            else:
                raise ValueError(f"row {k} has no data ({span})")
        else:
            m = _RANGE.match(t)
            assert m
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else numbers[-1]
            hits = [i for i, num in enumerate(numbers) if start <= num <= end]
            if not hits:
                raise ValueError(f"no data rows between {start} and {end} ({span})")
            for i in hits:
                add(i)
    return picked


def resolve(spec: Selection, count: int, what: str = "page") -> list[int]:
    """Return the selected 0-based indexes (in the order given, without duplicates)."""
    check_syntax(spec)
    picked: list[int] = []

    def add(number: int) -> None:
        if number < 0:
            number = count + 1 + number
        if not 1 <= number <= count:
            raise ValueError(f"{what} {number} does not exist (there {'is' if count == 1 else 'are'} {count} {what}{'' if count == 1 else 's'})")
        if number - 1 not in picked:
            picked.append(number - 1)

    for t in _tokens(spec):
        if t == "all":
            for n in range(1, count + 1):
                add(n)
        elif t == "first":
            add(1)
        elif t == "last":
            add(count)
        elif t in ("odd", "even"):
            for n in range(1 if t == "odd" else 2, count + 1, 2):
                add(n)
        elif _INT.match(t):
            add(int(t))
        else:
            m = _RANGE.match(t)
            assert m
            start = int(m.group(1))
            end = int(m.group(2)) if m.group(2) else count
            if start == 0:
                raise ValueError("numbering starts at 1")
            if end < start:
                raise ValueError(f"range '{t}' runs backwards")
            for n in range(start, end + 1):
                add(n)
    return picked
