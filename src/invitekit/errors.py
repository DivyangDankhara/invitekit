"""Exceptions whose messages are written for the person running the tool."""

from __future__ import annotations


class InviteKitError(Exception):
    """Base class: ``str(error)`` is a complete, user-facing message."""


class ProjectError(InviteKitError):
    """The project settings are invalid."""

    def __init__(self, messages: list[str] | str, source: str | None = None):
        self.messages = [messages] if isinstance(messages, str) else list(messages)
        self.source = source
        head = f"Problems in {source}:" if source else "Problems in the project settings:"
        super().__init__(head + "".join(f"\n  - {m}" for m in self.messages))


class DataError(InviteKitError):
    """The spreadsheet / CSV could not be read."""


class TemplateError(InviteKitError):
    """The template PDF could not be used."""


class FontError(InviteKitError):
    """A font file could not be found or read."""
