"""Safe, unique output file names on Windows, macOS and Linux."""

from __future__ import annotations

import re

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_SPACES = re.compile(r"\s+")
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_STEM = 150


def safe_filename(name: str, extension: str = ".pdf") -> str:
    """Remove characters that are not allowed in file names and make sure it ends in ``extension``.

    Returns "" if nothing usable is left.
    """
    name = _SPACES.sub(" ", name)  # tabs / line breaks become spaces before control chars are dropped
    name = _ILLEGAL.sub("", name).strip().rstrip(". ")
    if name.lower().endswith(extension.lower()):
        name = name[: -len(extension)].rstrip(". ")
    if not name:
        return ""
    if name.split(".")[0].upper() in _RESERVED:
        name = f"_{name}"
    return name[:MAX_STEM].rstrip(". ") + extension


class UniqueNames:
    """Hands out names, adding " (2)", " (3)" … when one was already used.
    Comparison ignores upper/lower case, as Windows and macOS do."""

    def __init__(self) -> None:
        self._used: set[str] = set()

    def take(self, name: str) -> str:
        stem, dot, ext = name.rpartition(".")
        if not dot:
            stem, ext = name, ""
        candidate, n = name, 2
        while candidate.casefold() in self._used:
            candidate = f"{stem} ({n}).{ext}" if ext else f"{stem} ({n})"
            n += 1
        self._used.add(candidate.casefold())
        return candidate
