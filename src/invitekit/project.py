"""Load and save project settings (``project.yaml``) with friendly error messages."""

from __future__ import annotations

import difflib
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .errors import ProjectError
from .models import FIELD_TYPES, Project, known_setting_names

# `color: #FF0000` is a YAML comment, so the value silently becomes empty. Catch it.
_UNQUOTED_HEX = re.compile(r"^\s*-?\s*[\w-]+\s*:\s*#[0-9A-Fa-f]{3,6}\b")


class _Loader(yaml.SafeLoader):
    """Safe YAML loader where only true/false are booleans.

    Plain YAML 1.1 turns yes / no / on / off into booleans, so `equals: yes` or
    `id: off` would silently mean something else. Here they stay text.
    """


_Loader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in resolvers if tag != "tag:yaml.org,2002:bool"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF")
)


def load_project(path: str | Path) -> Project:
    """Read a project file. Relative paths inside it are resolved against its folder."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ProjectError(f"project file not found: {path}")
    text = path.read_text(encoding="utf-8-sig")
    return project_from_yaml(text, root=path.parent, source=path.name)


def project_from_yaml(text: str, root: str | Path = ".", source: str = "project.yaml") -> Project:
    bad = [
        f"line {i}: colour codes must be in quotes, e.g. color: \"{line.split('#', 1)[1].split()[0]}\" "
        "(without quotes, everything after # is ignored)"
        for i, line in enumerate(text.splitlines(), start=1)
        if _UNQUOTED_HEX.match(line)
    ]
    if bad:
        raise ProjectError(bad, source)
    try:
        data = yaml.load(text, Loader=_Loader)  # noqa: S506 - _Loader is a SafeLoader
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f"line {mark.line + 1}, column {mark.column + 1}: " if mark else ""
        problem = getattr(e, "problem", None) or str(e)
        raise ProjectError(f"{where}the file is not valid YAML ({problem})", source) from None
    if data is None:
        raise ProjectError("the file is empty", source)
    if not isinstance(data, dict):
        raise ProjectError("the file must contain settings like 'template: card.pdf', not a list or a single value", source)
    return project_from_dict(data, root=root, source=source)


def project_from_dict(data: dict[str, Any], root: str | Path = ".", source: str | None = None) -> Project:
    """Build a project from plain data (e.g. sent by a UI)."""
    try:
        project = Project.model_validate(data)
    except ValidationError as e:
        raise ProjectError(format_validation_error(e, data), source) from None
    return project.set_root(root)


def dump_project(project: Project) -> str:
    """Settings as YAML text (comments are not kept)."""
    data = project.model_dump(mode="json", by_alias=True, exclude_defaults=True)
    data = {"version": project.version, **data}
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000)


def save_project(project: Project, path: str | Path) -> Path:
    path = Path(path)
    path.write_text(dump_project(project), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- messages


def _where(loc: tuple[Any, ...], data: Any) -> str:
    """Turn pydantic's error location into e.g. ``field #2 (cover_name) → color``."""
    parts: list[str] = []
    node = data
    i = 0
    while i < len(loc):
        key = loc[i]
        if isinstance(key, int):
            label = f"#{key + 1}"
            item = node[key] if isinstance(node, list) and key < len(node) else None
            if isinstance(item, dict) and item.get("id") is not None:
                label += f" ({item['id']})"
            parts[-1:] = [f"{parts[-1]} {label}" if parts else label]
            node = item
            if i + 1 < len(loc) and loc[i + 1] in FIELD_TYPES:
                i += 1  # skip the field-type tag pydantic adds after a union item
        else:
            text = str(key)
            # pydantic adds internal markers for validators and union members; they mean nothing to users
            if not (text.startswith(("function-", "union[", "list[")) or text in ("int", "str")):
                parts.append("field" if text == "fields" else text)
                node = node.get(key) if isinstance(node, dict) else None
        i += 1
    return " → ".join(parts)


def format_validation_error(err: ValidationError, data: Any) -> list[str]:
    known = sorted(known_setting_names())
    messages: list[str] = []
    for e in err.errors():
        loc = tuple(e["loc"])
        msg = e["msg"]
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        if e["type"] == "extra_forbidden":
            key = str(loc[-1])
            hint = difflib.get_close_matches(key, known, n=1, cutoff=0.6)
            msg = f"unknown setting '{key}'" + (f" — did you mean '{hint[0]}'?" if hint else "")
            loc = loc[:-1]
        elif e["type"] == "missing":
            msg = f"'{loc[-1]}' is required"
            loc = loc[:-1]
        elif e["type"] == "union_tag_invalid":
            msg = f"unknown field type; use one of: {', '.join(FIELD_TYPES)}"
        where = _where(loc, data)
        line = f"{where}: {msg}" if where else msg
        if line not in messages:
            messages.append(line)
    return messages
