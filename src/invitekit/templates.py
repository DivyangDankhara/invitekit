"""Template packs: an invitation's design as one file (``.invitekit``) to reuse or share.

A pack holds the card, the boxes and their settings, the pictures and fonts it needs, and a
preview, but no guest list, no phone numbers and no made PDFs. *New from template* unpacks it
into a new invitation with an empty guest list that already has the columns the card uses.

A pack is a zip file::

    invitekit-template.json   name, description, the columns the card uses
    project.yaml              the settings, without a guest list
    card.pdf                  the card (its own file name)
    fonts/…, images/…         fonts and pictures that are not bundled with InviteKit
    preview.png               the first page, with the column names where the guest's details go
"""

from __future__ import annotations

import datetime as dt
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Optional

import pymupdf

from . import __version__, placeholders
from .build import card_columns
from .data import Row
from .errors import InviteKitError
from .fonts import BUNDLED_FONTS_DIR, find_font_file, font_faces
from .models import ImageField, Project
from .naming import safe_filename
from .project import dump_project, load_project, project_from_dict, save_project

SUFFIX = ".invitekit"
MANIFEST = "invitekit-template.json"
FORMAT = 1
MAX_FILES = 300
MAX_BYTES = 300 * 1024 * 1024  # unpacked

# The ready-made designs that come with InviteKit (made by designs/make_designs.py), in the order
# they are shown. The editor names them with READY_PREFIX, which no file name can start with.
DESIGNS_DIR = Path(__file__).resolve().parent / "designs"
READY_MADE = ("wedding-classic", "wedding-modern", "birthday", "celebration")
READY_PREFIX = "ready:"


class TemplateError(InviteKitError):
    """A template pack could not be made or used."""


@dataclass
class TemplateInfo:
    path: Path
    name: str
    description: str = ""
    columns: list[str] = field(default_factory=list)
    created: str = ""
    made_with: str = ""
    ready_made: bool = False  # comes with InviteKit (cannot be removed)

    def to_json(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "columns": self.columns,
                "created": self.created, "made_with": self.made_with, "ready_made": self.ready_made}


# ---------------------------------------------------------------- which columns a design needs
def guest_columns(project: Project) -> list[str]:
    """The guest-list columns the design uses: on the card, in file names, and for WhatsApp."""
    names = list(card_columns(project))
    if project.whatsapp is not None:
        for n in placeholders.names(project.whatsapp.phone) + placeholders.names(project.whatsapp.message):
            if n not in names:
                names.append(n)
    return [n for n in names if n not in placeholders.BUILTINS]


# ---------------------------------------------------------------- making a pack
def save_template(project: Project, target: str | Path, *, name: str, description: str = "",
                  preview_px: int = 360) -> Path:
    """Write the design of ``project`` as a template pack (no guests, no PDFs). ``preview_px`` is the
    preview picture's long side."""
    name = re.sub(r"\s+", " ", name).strip() or "Template"
    target = Path(target)
    if target.suffix.lower() != SUFFIX:
        target = target.with_name(target.name + SUFFIX)
    data = project.model_dump(mode="json", by_alias=True)
    data["data"] = None  # the guest list stays with the invitation
    data["name"] = None  # and so does the invitation's name (the design has its own, in the manifest)
    folder = Path(project.output.folder)
    if folder.is_absolute() or ".." in folder.parts:  # a folder on this computer: new invitations use their own
        data["output"]["folder"] = "output"
    files: dict[str, Path] = {}

    def take(path: Path, folder: str) -> str:
        """Put a file into the pack (under ``folder``) and return its name there."""
        for arc, src in files.items():
            if src == path:
                return arc
        base = safe_filename(path.stem, extension=path.suffix.lower()) or f"file{path.suffix.lower()}"
        arc = f"{folder}/{base}" if folder else base
        n = 2
        while arc in files or arc in (MANIFEST, "project.yaml", "preview.png"):
            arc = f"{folder + '/' if folder else ''}{Path(base).stem} ({n}){Path(base).suffix}"
            n += 1
        files[arc] = path
        return arc

    card = project.resolve(project.template)
    if not card.is_file():
        raise TemplateError(f"the card {project.template} was not found")
    data["template"] = take(card, "")

    for key, spec in project.fonts.items():
        path = find_font_file(spec, project.root)
        data["fonts"][key] = path.name if path.parent == BUNDLED_FONTS_DIR else take(path, "fonts")
        if path.parent != BUNDLED_FONTS_DIR:
            for face in font_faces(path).values():  # its bold and italic files go along, under their own names
                take(face, "fonts")

    for f, fd in zip(project.fields, data["fields"]):
        if isinstance(f, ImageField):
            if placeholders.names(f.source):
                # a different picture for each guest: those pictures belong to the guests, not the design
                if Path(f.source).is_absolute() or ".." in Path(f.source).parts:
                    fd["source"] = f"images/{Path(f.source).name}"
            else:
                pic = project.resolve(f.source)
                if pic.is_file():
                    fd["source"] = take(pic, "images")

    packed = project_from_dict(data, root=project.root, source="the template")
    columns = guest_columns(packed)
    manifest = {
        "format": FORMAT,
        "name": name,
        "description": description.strip(),
        "columns": columns,
        "created": dt.date.today().isoformat(),
        "made_with": f"InviteKit {__version__}",
    }
    preview = _preview(project, columns, preview_px)

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.stem}.saving{SUFFIX}")
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
            z.writestr("project.yaml", dump_project(packed))
            for arc, src in files.items():
                z.write(src, arc)
            if preview:
                z.writestr("preview.png", preview)
        tmp.replace(target)
    finally:
        if tmp.exists():
            tmp.unlink()
    return target


def _preview(project: Project, columns: list[str], long_side: int = 360) -> Optional[bytes]:
    """The first page, with each column's name where a guest's details would go."""
    from .data import DataTable
    from .engine import Engine

    try:
        sample = Row(number=2, values={c: c for c in columns})
        with Engine(project, table=DataTable(columns=columns, rows=[sample])) as engine:
            doc, _ = engine.render(sample, 1, force=True, for_output=False)
            try:
                page = doc[0]
                zoom = long_side / max(page.rect.width, page.rect.height)
                return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
            finally:
                doc.close()
    except Exception:  # a preview is a nicety; a pack without one still works
        return None


# ---------------------------------------------------------------- reading a pack
def _safe_member(name: str) -> bool:
    p = PurePosixPath(name)
    return bool(name) and not name.startswith(("/", "\\")) and ".." not in p.parts and "\\" not in name and ":" not in name


def _open(path: Path) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise TemplateError(f"{path.name} is not an InviteKit template ({e})") from None
    names = z.namelist()
    if MANIFEST not in names or "project.yaml" not in names:
        z.close()
        raise TemplateError(f"{path.name} is not an InviteKit template (it has no {MANIFEST})")
    bad = [n for n in names if not _safe_member(n)]
    if bad:
        z.close()
        raise TemplateError(f"{path.name} contains a file outside the template ({bad[0]}); it is not used")
    if len(names) > MAX_FILES or sum(i.file_size for i in z.infolist()) > MAX_BYTES:
        z.close()
        raise TemplateError(f"{path.name} is too big for a template")
    return z


def read_info(path: str | Path) -> TemplateInfo:
    path = Path(path)
    with _open(path) as z:
        try:
            m = json.loads(z.read(MANIFEST).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise TemplateError(f"{path.name}: its description file cannot be read") from None
    if not isinstance(m, dict):
        raise TemplateError(f"{path.name}: its description file cannot be read")
    if int(m.get("format", 0) or 0) > FORMAT:
        raise TemplateError(f"{path.name} was made with a newer InviteKit: update InviteKit to use it")
    return TemplateInfo(path=path, name=str(m.get("name") or path.stem), description=str(m.get("description") or ""),
                        columns=[str(c) for c in m.get("columns") or []], created=str(m.get("created") or ""),
                        made_with=str(m.get("made_with") or ""))


def read_preview(path: str | Path) -> Optional[bytes]:
    with _open(Path(path)) as z:
        return z.read("preview.png") if "preview.png" in z.namelist() else None


def list_templates(folder: str | Path) -> list[TemplateInfo]:
    """Every readable pack in ``folder``, newest first."""
    folder = Path(folder)
    found = []
    for p in sorted(folder.glob(f"*{SUFFIX}"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.is_dir() else []:
        try:
            found.append(read_info(p))
        except TemplateError:
            continue
    return found


def ready_made() -> list[TemplateInfo]:
    """The designs that come with InviteKit, in their own order."""
    order = {slug: i for i, slug in enumerate(READY_MADE)}
    found = []
    packs = sorted(DESIGNS_DIR.glob(f"*{SUFFIX}"), key=lambda p: (order.get(p.stem, len(order)), p.stem)) \
        if DESIGNS_DIR.is_dir() else []
    for p in packs:
        try:
            info = read_info(p)
        except TemplateError:
            continue
        info.ready_made = True
        found.append(info)
    return found


def ready_made_file(name: str) -> Optional[Path]:
    """The pack of a ready-made design by its file name, or None."""
    path = DESIGNS_DIR / Path(name).name
    return path if path.suffix.lower() == SUFFIX and path.is_file() else None


# ---------------------------------------------------------------- using a pack
def _inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except ValueError:
        return False


def new_from_template(pack: str | Path, folder: str | Path, *, guest_list: bool = True,
                      name: Optional[str] = None) -> Path:
    """Unpack into a new invitation folder; returns its project.yaml. With ``guest_list``, an empty
    guests.xlsx with the design's columns is made and used. ``name`` is the invitation's name as typed."""
    pack, folder = Path(pack), Path(folder)
    info = read_info(pack)
    if folder.exists() and any(folder.iterdir()):
        raise TemplateError(f"{folder} is not empty")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with _open(pack) as z:
            for member in z.infolist():
                if member.is_dir() or member.filename in (MANIFEST, "preview.png"):  # the library's, not the invitation's
                    continue
                target = folder / member.filename
                if not _inside(target, folder):
                    raise TemplateError(f"{pack.name} contains a file outside the template ({member.filename})")
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(member) as src, target.open("wb") as dst:
                    dst.write(src.read())
        project_file = folder / "project.yaml"
        project = load_project(project_file)
        _check_references(project, folder, pack.name)
        if project.name != (name or None):  # the new invitation's own name, never the design's old one
            data = project.model_dump(mode="json", by_alias=True)
            data["name"] = (name or "").strip() or None
            project = project_from_dict(data, root=folder, source=project_file.name)
            save_project(project, project_file)
        if guest_list:
            from .guests import save_guests  # the same writer as the guest list editor

            columns = list(info.columns) or ["Name"]
            if project.whatsapp is not None:
                columns += [c for c in placeholders.names(project.whatsapp.phone) if c not in columns]
            data = project.model_dump(mode="json", by_alias=True)
            data["data"] = None
            made = save_guests(project_from_dict(data, root=folder), columns, [], None)  # an empty guests.xlsx
            data["data"] = {"file": made.name}
            project = project_from_dict(data, root=folder, source=project_file.name)
            save_project(project, project_file)
        return project_file
    except Exception:
        for p in sorted(folder.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
        folder.rmdir()
        raise


def _check_references(project: Project, folder: Path, source: str) -> None:
    """Everything the design uses must come from the pack (or InviteKit's own fonts)."""
    refs = [project.template]
    for spec in project.fonts.values():
        if not (BUNDLED_FONTS_DIR / spec).is_file() or Path(spec).name != spec:
            refs.append(spec)
    refs += [f.source for f in project.fields if isinstance(f, ImageField)]
    refs.append(project.output.folder)  # the PDFs must be written inside the invitation's folder
    if project.data is not None:
        refs.append(project.data.file)
    for ref in refs:
        p = Path(ref)
        if p.is_absolute() or ".." in p.parts or not _inside(folder / p, folder):
            raise TemplateError(f"{source} refers to a file outside the template ({ref}); it is not used")


def unique_folder(parent: Path, name: str) -> Path:
    base = re.sub(r"\s+", "-", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")) or "invitation"
    folder, n = parent / base, 2
    while folder.exists():
        folder = parent / f"{base}-{n}"
        n += 1
    return folder


def template_file_for(folder: Path, name: str) -> Path:
    """A new file name in the template library for ``name``."""
    base = safe_filename(name, extension=SUFFIX) or f"template{SUFFIX}"
    path, n = folder / base, 2
    while path.exists():
        path = folder / f"{Path(base).stem} ({n}){SUFFIX}"
        n += 1
    return path
