"""Choosing where the cards are saved: looking through the folders of this computer, making a new
one, and moving an invitation's output (its cards, and the record of what was made and sent) there.

The editor runs in a browser, which cannot hand a real folder path to InviteKit, so the editor asks
these functions instead. They only read folder names (never file contents) and only ever create
folders or move InviteKit's own files.
"""

from __future__ import annotations

import os
import shutil
import stat
import string
import sys
import tempfile
from pathlib import Path
from typing import Optional

from .build import MANIFEST_NAME, read_made
from .errors import InviteKitError
from .models import Project
from .whatsapp import SEND_LOG_NAME

RECORDS = (MANIFEST_NAME, SEND_LOG_NAME)  # what InviteKit writes next to the cards
MAX_FOLDERS = 1000
_SKIP = {"system volume information", "recovery", "config.msi", "$recycle.bin", "__pycache__", "node_modules"}
_BAD_NAME = set('<>:"/\\|?*') | {chr(i) for i in range(32)}

# Windows known folders (they move with OneDrive, so Path.home() / "Documents" is not enough)
_KNOWN = {
    "desktop": (0xB4BFCC3A, 0xDB2C, 0x424C, (0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41)),
    "documents": (0xFDD39AD0, 0x238F, 0x46AF, (0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7)),
    "downloads": (0x374DE290, 0x123F, 0x4565, (0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B)),
}


class FolderError(InviteKitError):
    """A folder could not be used; the message says why, for the person choosing it."""


def known_folder(kind: str) -> Path:
    """The user's Desktop, Documents or Downloads folder (on Windows also when OneDrive moved it)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]

            d1, d2, d3, d4 = _KNOWN[kind]
            fid = GUID(d1, d2, d3, (ctypes.c_ubyte * 8)(*d4))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(out)) == 0:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                return path
        except Exception:  # pragma: no cover - only on unusual Windows set-ups
            pass
    return Path.home() / kind.capitalize()


def _drives() -> list[Path]:
    if sys.platform.startswith("win"):  # pragma: no cover - Windows only
        try:
            import ctypes

            mask = ctypes.windll.kernel32.GetLogicalDrives()
            return [Path(f"{c}:\\") for i, c in enumerate(string.ascii_uppercase) if mask >> i & 1]
        except Exception:
            return [Path(f"{c}:\\") for c in "CDEF" if Path(f"{c}:\\").exists()]
    if sys.platform == "darwin":  # pragma: no cover - macOS only
        vols = Path("/Volumes")
        return sorted(p for p in vols.iterdir() if p.is_dir()) if vols.is_dir() else []
    return [Path("/")]


def places(invitation: Optional[Path] = None) -> list[dict]:
    """Shortcuts for the folder chooser: this invitation, Desktop, Documents, Downloads, home, drives."""
    found: list[tuple[str, Path]] = []
    if invitation is not None:
        found.append(("This invitation", Path(invitation)))
    found += [("Desktop", known_folder("desktop")), ("Documents", known_folder("documents")),
              ("Downloads", known_folder("downloads")), ("Home", Path.home())]
    for d in _drives():
        if d.anchor != str(d):
            label = d.name  # a disk on a Mac: /Volumes/<name>
        else:
            label = d.anchor.rstrip("\\/") or "Computer"  # C: on Windows, / elsewhere
        found.append((label, d))
    out: list[dict] = []
    seen: set[str] = set()
    for label, path in found:
        try:
            if not path.is_dir():
                continue
            key = str(path.resolve())
        except OSError:
            continue
        if key not in seen:
            seen.add(key)
            out.append({"label": label, "path": key})
    return out


def _absolute(path: str | Path) -> Path:
    p = Path(str(path)).expanduser()
    if not str(path).strip() or not p.is_absolute():
        raise FolderError("Choose a folder on this computer.")
    return p.resolve()


def _hidden(entry: os.DirEntry) -> bool:
    if entry.name.startswith((".", "$")) or entry.name.lower() in _SKIP:
        return True
    try:
        attrs = getattr(entry.stat(), "st_file_attributes", 0)
    except OSError:
        return True
    return bool(attrs & (getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2) | getattr(stat, "FILE_ATTRIBUTE_SYSTEM", 4)))


def _label(p: Path) -> str:
    return p.name or p.anchor.rstrip("\\/") or "/"


def list_folder(path: str | Path) -> dict:
    """The folders inside ``path`` (hidden and system folders left out), and what is there already."""
    p = _absolute(path)
    if not p.is_dir():
        raise FolderError("That folder is not there any more.")
    folders: list[dict] = []
    pdfs = 0
    try:
        with os.scandir(p) as entries:
            for e in entries:
                try:
                    if e.is_dir():
                        if not _hidden(e):
                            folders.append({"name": e.name, "path": str(Path(e.path))})
                    elif e.name.lower().endswith(".pdf"):
                        pdfs += 1
                except OSError:
                    continue
    except PermissionError:
        raise FolderError("InviteKit may not look inside this folder. Choose another one.") from None
    except OSError as e:
        raise FolderError(f"This folder could not be read ({e.strerror or e}).") from None
    folders.sort(key=lambda f: f["name"].casefold())
    chain = [p, *p.parents][::-1]
    return {
        "path": str(p),
        "name": _label(p),
        "parent": str(p.parent) if p.parent != p else None,
        "crumbs": [{"name": _label(q), "path": str(q)} for q in chain],
        "folders": folders[:MAX_FOLDERS],
        "more": max(0, len(folders) - MAX_FOLDERS),
        "pdfs": pdfs,
        "used": any((p / name).exists() for name in RECORDS),  # another invitation's output
    }


def make_folder(parent: str | Path, name: str) -> Path:
    """A new folder called ``name`` inside ``parent``."""
    base = _absolute(parent)
    name = (name or "").strip().rstrip(".")
    if not name or name in (".", "..") or any(c in _BAD_NAME for c in name) or len(name) > 120:
        raise FolderError('A folder name cannot be empty or have any of these: < > : " / \\ | ? *')
    target = base / name
    if target.exists():
        raise FolderError(f"There is already a folder called {name} here.")
    try:
        target.mkdir()
    except OSError as e:
        raise FolderError(f"The folder could not be made here ({e.strerror or e}). Choose another place.") from None
    return target


def folder_setting(project: Project, folder: Path) -> str:
    """How ``project.yaml`` names the folder: relative inside the invitation's folder, else in full."""
    folder = Path(folder).resolve()
    try:
        return folder.relative_to(project.root.resolve()).as_posix() or "."
    except ValueError:
        return str(folder)


def made_files(project: Project, out_dir: Path) -> list[Path]:
    """The files InviteKit made in ``out_dir``: each guest's card, the PDF with every card, the zip."""
    files = [m.file for m in read_made(out_dir).values()]
    for name in (project.output.combined, project.output.zip):
        if name and (out_dir / name).is_file():
            files.append(out_dir / name)
    seen: set[Path] = set()
    return [f for f in files if not (f in seen or seen.add(f))]


def _writable(folder: Path) -> None:
    try:
        folder.mkdir(parents=True, exist_ok=True)
        fd, probe = tempfile.mkstemp(prefix=".invitekit-", dir=folder)
        os.close(fd)
        os.unlink(probe)
    except OSError as e:
        raise FolderError(f"InviteKit may not save files in this folder ({e.strerror or e}). Choose another one.") from None


def change_output_folder(project: Project, new_dir: str | Path, move_cards: bool = True) -> dict:
    """Use ``new_dir`` for the cards from now on (``project.output.folder`` is set to it).

    The record of who was sent their card always comes along, so nobody gets theirs twice; with
    ``move_cards`` the cards already made (and their record) come along too, else they stay where
    they are and are made again in the new folder. Nothing is overwritten: a file already there with
    the same name stops the change before anything moves.
    """
    old = project.resolve(project.output.folder).resolve()
    new = _absolute(new_dir)
    if new == old:
        return {"folder": project.output.folder, "path": str(new), "moved": 0}
    if new.exists() and not new.is_dir():
        raise FolderError("That is a file, not a folder.")
    _writable(new)
    if any((new / name).exists() for name in RECORDS):
        raise FolderError("This folder already holds the cards of another invitation. Choose another folder, "
                          "or make a new one inside it.")

    moves: list[tuple[Path, Path]] = []
    cards = 0
    if old.is_dir():
        if move_cards:
            cards = len(read_made(old))  # the guests' cards (the print PDF and the zip come along too)
            moves += [(f, new / f.relative_to(old)) for f in made_files(project, old)]
            if (old / MANIFEST_NAME).is_file():
                moves.append((old / MANIFEST_NAME, new / MANIFEST_NAME))
        if (old / SEND_LOG_NAME).is_file():
            moves.append((old / SEND_LOG_NAME, new / SEND_LOG_NAME))
    clash = next((dst for _, dst in moves if dst.exists()), None)
    if clash is not None:
        raise FolderError(f"There is already a file called {clash.name} in that folder. Choose an empty folder, "
                          "or make a new one.")

    done: list[tuple[Path, Path]] = []
    try:
        for src, dst in moves:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            done.append((src, dst))
    except OSError as e:
        for src, dst in reversed(done):  # put back what already moved
            try:
                shutil.move(str(dst), str(src))
            except OSError:
                pass
        raise FolderError(f"The cards could not be moved ({e.strerror or e}). Nothing was changed.") from None

    project.output.folder = folder_setting(project, new)
    return {"folder": project.output.folder, "path": str(new), "moved": cards}
