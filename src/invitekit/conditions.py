"""Evaluate :class:`~invitekit.models.Condition` against one row."""

from __future__ import annotations

from collections.abc import Mapping

from .models import Condition


def evaluate(cond: Condition, values: Mapping[str, str]) -> bool:
    if cond.all is not None:
        return all(evaluate(c, values) for c in cond.all)
    if cond.any is not None:
        return any(evaluate(c, values) for c in cond.any)
    if cond.not_ is not None:
        return not evaluate(cond.not_, values)

    raw = values.get(cond.column or "", "")

    def norm(s: str) -> str:
        s = str(s).strip()
        return s.casefold() if cond.ignore_case else s

    value = norm(raw)
    if cond.empty is not None:
        return (value == "") == cond.empty
    if cond.equals is not None:
        return value == norm(cond.equals)
    if cond.not_equals is not None:
        return value != norm(cond.not_equals)
    if cond.in_ is not None:
        return value in {norm(v) for v in cond.in_}
    if cond.not_in is not None:
        return value not in {norm(v) for v in cond.not_in}
    if cond.contains is not None:
        return norm(cond.contains) in value
    raise AssertionError("condition validated without a test")  # pragma: no cover
