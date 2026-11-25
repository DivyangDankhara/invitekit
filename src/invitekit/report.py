"""Problems found while checking or building, in a form both the CLI and a UI can show."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal, Optional


@dataclass
class Problem:
    level: Literal["error", "warning"]
    message: str
    row: Optional[int] = None  # spreadsheet row number
    field: Optional[str] = None  # field id
    page: Optional[int] = None  # 1-based template page
    column: Optional[str] = None  # the guest-list column to fill in, when that is the fix

    def where(self) -> str:
        bits = []
        if self.row is not None:
            bits.append(f"row {self.row}")
        if self.field is not None:
            bits.append(f"field '{self.field}'")
        if self.page is not None:
            bits.append(f"page {self.page}")
        return ", ".join(bits)

    def __str__(self) -> str:
        w = self.where()
        return f"{self.level.upper()}: {w + ': ' if w else ''}{self.message}"


def error(message: str, **where) -> Problem:
    return Problem("error", message, **where)


def warning(message: str, **where) -> Problem:
    return Problem("warning", message, **where)


@dataclass
class Report:
    problems: list[Problem] = field(default_factory=list)

    def add(self, problem: Problem) -> None:
        self.problems.append(problem)

    def extend(self, problems: Iterable[Problem]) -> None:
        self.problems.extend(problems)

    @property
    def errors(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "error"]

    @property
    def warnings(self) -> list[Problem]:
        return [p for p in self.problems if p.level == "warning"]

    @property
    def ok(self) -> bool:
        return not self.errors
