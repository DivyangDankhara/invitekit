"""The local editor: a small web server around the engine.

It only listens on 127.0.0.1, and every API call must carry a random token that is
put into the page when it is served, so other websites cannot talk to it.
PyMuPDF is not thread-safe, so every PDF operation runs under one lock.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from typing import Any, Optional

import pymupdf
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import __version__, folders, guests, templates
from ..updates import UpdateCheck
from ..build import assemble_extras, build, card_state_rows, read_made
from ..data import CSV_SUFFIXES, EXCEL_SUFFIXES, DataTable, Row
from ..engine import UNIT_TO_PT, Engine, load_table
from ..errors import DataError, InviteKitError, ProjectError
from ..fonts import BUNDLED_FONTS_DIR, FONT_SUFFIXES, bundled_fonts, find_font_file, font_faces
from ..models import Project
from ..naming import safe_filename
from ..progress import invitation_summary
from ..project import load_project, project_from_dict, save_project
from ..report import Problem
from ..tools import render_card_png, render_overlay, render_page_png
from ..whatsapp import (
    AUTO_PAUSE, BATCH_SIZES, CALM_BATCH, CALM_PAUSE, DAILY_MAX, WEB_URL, SendControl, SendState, WhatsAppWeb, default_profile_dir, forget_login,
    guest_name_column, normalize_phone, plan_sends, room_today, run_sending, sent_today, summarize,
)

STATIC_DIR = Path(__file__).with_name("static")
REMOVED_DIR = "Removed invitations"  # where an invitation removed from the home page goes (it can be put back)
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "output", "preview", "__pycache__", "build", "dist", ".pytest_cache",
             "templates", REMOVED_DIR}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff"}

_pdf_lock = threading.RLock()


NUMBERED_FILENAME = "{_n}.pdf"  # a new invitation's card names, until its guest list has a name column


def _any_card_made(project) -> bool:
    folder = project.resolve(project.output.folder)
    return folder.is_dir() and any(folder.glob("*.pdf"))


# setting names in the engine's messages (right for project.yaml), said as the editor shows them
_SETTING_WORDS = [
    ("output.filename: ", "the file name for each card: "),
    ("data.where: ", "the rule for which guests get a card: "),
    ("output.pages: ", "the pages to make: "),
    ("left out by output.pages", "left out of the cards (File names and extras)"),
]


def _problem(p: Problem) -> dict:
    message = p.message
    for setting, words in _SETTING_WORDS:
        message = message.replace(setting, words)
    return {"level": p.level, "message": message, "row": p.row, "field": p.field, "page": p.page, "column": p.column}


def _font_name(path: Path) -> str:
    try:
        name = pymupdf.Font(fontfile=str(path)).name
    except Exception:
        return path.stem
    # "NotoSansGujarati-Regular" -> "Noto Sans Gujarati Regular"
    name = name.replace("-", " ")
    return re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", name)


def _slug(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    return re.sub(r"\s+", "-", name) or "invitation"


class Workspace:
    """Everything the editor is working on. One per server (it is a single-user, local app)."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.project: Optional[Project] = None
        self.path: Optional[Path] = None
        self.engine: Optional[Engine] = None
        self.data_error: Optional[str] = None
        self.dirty = False
        self._backed_up = False
        self._guests_backed_up = False
        self._table_key: Any = None
        self._table: Optional[DataTable] = None
        self._images: dict[tuple, bytes] = {}
        self._cards: dict[tuple, bytes] = {}
        self.design_key = ""
        self._measured: dict[tuple, tuple[float, float]] = {}  # text measurements, kept across edits and invitations
        self.jobs: dict[str, dict] = {}

    # ------------------------------------------------------------------ projects
    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.resolve().as_posix()

    def discover(self, with_summary: bool = False) -> list[dict]:
        found: list[dict] = []

        def walk(folder: Path, depth: int) -> None:
            if depth > 3:
                return
            try:
                entries = sorted(folder.iterdir())
            except OSError:
                return
            for e in entries:
                if e.is_dir() and e.name not in SKIP_DIRS and not e.name.startswith("."):
                    walk(e, depth + 1)
                elif e.name == "project.yaml":
                    found.append({"path": self.rel(e), "name": e.parent.name, "folder": self.rel(e.parent)})

        walk(self.root, 0)
        if with_summary:
            for p in found:
                p.update(self.summary_of(self.root / p["path"]))
            found.sort(key=lambda p: p.pop("_mtime", 0), reverse=True)  # the latest worked on first
        return found

    def summary_of(self, path: Path) -> dict:
        """How far an invitation is, and when it was last changed (for the home screen)."""
        import datetime as dt

        out: dict[str, Any] = {"summary": None, "problem": None, "modified": None, "_mtime": 0}
        try:
            project = load_project(path)
            files = [path] + ([project.resolve(project.data.file)] if project.data else [])
            out_dir = project.resolve(project.output.folder)
            files += [out_dir / "whatsapp-log.csv", out_dir / "invitations.csv"]
            stamps = [f.stat().st_mtime for f in files if f.is_file()]
            out["_mtime"] = max(stamps) if stamps else 0
            out["modified"] = dt.datetime.fromtimestamp(max(stamps)).isoformat(timespec="minutes") if stamps else None
            if project.name:
                out["name"] = project.name
            out["summary"] = invitation_summary(project, load_table(project))
        except InviteKitError as e:
            out["problem"] = str(e).splitlines()[0]
        except Exception as e:  # one broken invitation must not break the home screen
            out["problem"] = f"could not be read ({e})"
        return out

    def resolve_in_root(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root not in p.parents and p != self.root:
            raise HTTPException(400, "That file is outside the workspace folder.")
        return p

    def open(self, path: Path) -> None:
        project = load_project(path)
        self.path = path.resolve()
        self._backed_up = False
        self._guests_backed_up = False
        self._apply(project)
        self.dirty = False

    def reload_guests(self, project: Optional[Project] = None) -> None:
        """The guest list file was written: read it again even if its time stamp looks the same."""
        self._table_key = None
        self._apply(project or self.project)

    def update(self, data: dict) -> None:
        if self.path is None:
            raise HTTPException(409, "No invitation is open.")
        project = project_from_dict(data, root=self.path.parent, source="the editor")
        self._apply(project)
        self.dirty = True

    def _apply(self, project: Project) -> None:
        with _pdf_lock:
            table = None
            self.data_error = None
            if project.data is not None:
                data_file = project.resolve(project.data.file)
                try:
                    mtime = data_file.stat().st_mtime
                except OSError:
                    mtime = None
                key = (project.data.model_dump_json(), str(data_file), mtime)
                if key == self._table_key and self._table is not None:
                    table = self._table
                else:
                    try:
                        table = load_table(project)
                    except DataError as e:
                        self.data_error = str(e)
                        table = DataTable(columns=[], rows=[], source="")
                    self._table_key, self._table = key, table
            engine = Engine(project, table=table)
            engine._measured = self._measured  # text already measured stays measured, also after closing
            if self.engine is not None:
                self.engine.close()
            self.engine, self.project = engine, project
            # thumbnails of the cards are kept until the design changes (it is part of their key)
            self.design_key = hashlib.sha256(project.model_dump_json().encode("utf-8")).hexdigest()[:12]

    def require(self) -> tuple[Project, Engine]:
        if self.project is None or self.engine is None:
            raise HTTPException(409, "No invitation is open.")
        return self.project, self.engine

    # ------------------------------------------------------------------ state for the page
    def fonts_info(self) -> tuple[list[dict], list[dict]]:
        # a bundled font's bold or italic file is part of that font, not a font to choose on its own
        faces = {p.name for f in bundled_fonts() for p in font_faces(BUNDLED_FONTS_DIR / f).values()}
        bundled = [{"file": f, "name": _font_name(BUNDLED_FONTS_DIR / f), "url": f"/fonts/{f}"}
                   for f in bundled_fonts() if f not in faces]
        project_fonts = []
        if self.project is not None:
            for key, spec in self.project.fonts.items():
                try:
                    path = find_font_file(spec, self.project.root)
                    # bundled fonts are public files; the invitation's own come through the API (with the key)
                    url = f"/fonts/{path.name}" if path.parent == BUNDLED_FONTS_DIR else f"/api/font?key={key}"
                    has = font_faces(path)  # its bold and italic files, if any
                    project_fonts.append({"key": key, "file": spec, "name": _font_name(path), "url": url,
                                          "bold": "bold" in has, "italic": "italic" in has})
                except InviteKitError:
                    project_fonts.append({"key": key, "file": spec, "name": spec, "url": None, "missing": True})
        return bundled, project_fonts

    def state(self) -> dict:
        project, engine = self.require()
        bundled, project_fonts = self.fonts_info()
        return {
            "path": self.rel(self.path),
            "folder": self.rel(self.path.parent),
            "name": project.name or self.path.parent.name,
            "project": project.model_dump(mode="json", by_alias=True),
            "dirty": self.dirty,
            "pages": [{"width": p.rect.width, "height": p.rect.height} for p in engine.template],
            "columns": engine.table.columns,
            "rows": [{"number": r.number, "values": r.values} for r in engine.table.rows],
            "data_error": self.data_error,
            "output_path": str(project.resolve(project.output.folder).resolve()),
            "unit_to_pt": UNIT_TO_PT[project.units],
            "fonts": project_fonts,
            "bundled_fonts": bundled,
        }

    # ------------------------------------------------------------------ images
    def page_png(self, page: int, dpi: int) -> bytes:
        project, _ = self.require()
        tpl = project.resolve(project.template)
        key = (str(tpl), tpl.stat().st_mtime, page, dpi)
        if key not in self._images:
            if len(self._images) > 80:
                self._images.clear()
            with _pdf_lock:
                _, engine = self.require()  # taken inside the lock: a change cannot close it meanwhile
                if not 0 <= page < engine.template.page_count:
                    raise HTTPException(404, "There is no such page.")
                self._images[key] = render_page_png(engine, page, dpi)
        return self._images[key]

    def thumb(self, project_path: Path) -> bytes:
        project = load_project(project_path)
        tpl = project.resolve(project.template)
        key = ("thumb", str(tpl), tpl.stat().st_mtime)
        if key not in self._images:
            with _pdf_lock:
                doc = pymupdf.open(tpl)
                try:
                    self._images[key] = doc[0].get_pixmap(dpi=36).tobytes("png")
                finally:
                    doc.close()
        return self._images[key]

    # ------------------------------------------------------------------ files
    def save(self) -> Path:
        project, _ = self.require()
        if self.path.exists() and not self._backed_up:
            shutil.copyfile(self.path, self.path.with_name(self.path.name + ".bak"))
            self._backed_up = True
        save_project(project, self.path)
        self.dirty = False
        return self.path

    def output_dir(self) -> Path:
        project, _ = self.require()
        return project.resolve(project.output.folder)


def _write_upload(upload: UploadFile, folder: Path, allowed: set[str], what: str) -> Path:
    name = Path(upload.filename or "").name
    suffix = Path(name).suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, f"{what} must be one of: {', '.join(sorted(allowed))}")
    stem = safe_filename(Path(name).stem, extension=suffix) or f"file{suffix}"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / stem
    n = 2
    while target.exists():
        target = folder / f"{Path(stem).stem} ({n}){suffix}"
        n += 1
    with target.open("wb") as fh:
        shutil.copyfileobj(upload.file, fh)
    return target


def _reveal(folder: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(folder)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(folder)])
    else:
        subprocess.Popen(["xdg-open", str(folder)])


def create_app(workspace: Path | str = ".", *, token: Optional[str] = None,
               allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost"),
               whatsapp_url: str = WEB_URL, whatsapp_headless: bool = False,
               whatsapp_options: Optional[dict] = None,
               whatsapp_pause: tuple[float, float] = CALM_PAUSE,
               whatsapp_auto_pause: tuple[float, float] = AUTO_PAUSE,
               update_check: Optional[UpdateCheck] = None) -> FastAPI:
    app = FastAPI(title="InviteKit", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    ws = Workspace(Path(workspace))
    app.state.workspace = ws
    app.state.token = token or secrets.token_urlsafe(24)
    app.state.updates = update_check if update_check is not None else UpdateCheck()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = request.headers.get("host", "").rsplit(":", 1)[0].strip("[]")
        if host not in allowed_hosts:
            return PlainTextResponse("This editor only answers on this computer.", status_code=403)
        if request.url.path.startswith("/api/"):
            sent = request.headers.get("x-invitekit-token") or request.query_params.get("token") or ""
            if not secrets.compare_digest(sent, app.state.token):
                return JSONResponse({"errors": ["Reload the page to reconnect."]}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ProjectError)
    async def project_error(_: Request, e: ProjectError):
        return JSONResponse({"errors": e.messages}, status_code=422)

    @app.exception_handler(InviteKitError)
    async def invitekit_error(_: Request, e: InviteKitError):
        return JSONResponse({"errors": [str(e)]}, status_code=400)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, e: HTTPException):
        return JSONResponse({"errors": [str(e.detail)]}, status_code=e.status_code)

    # ---------------------------------------------------------------- page & assets
    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        html = html.replace("__INVITEKIT_TOKEN__", app.state.token).replace("__INVITEKIT_VERSION__", __version__)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @app.get("/fonts/{name}")
    def font_file(name: str) -> FileResponse:
        if name not in bundled_fonts():
            raise HTTPException(404, "No such font.")
        return FileResponse(BUNDLED_FONTS_DIR / name, media_type="font/ttf",
                            headers={"Cache-Control": "max-age=86400"})

    @app.get("/api/font")
    def project_font(key: str) -> FileResponse:
        """One of the open invitation's own fonts, so the font list can show it."""
        project, _ = ws.require()
        spec = project.fonts.get(key)
        if spec is None:
            raise HTTPException(404, "No such font in this invitation.")
        path = find_font_file(spec, project.root)
        if path.suffix.lower() not in FONT_SUFFIXES:
            raise HTTPException(404, "No such font in this invitation.")
        return FileResponse(path, media_type="font/otf" if path.suffix.lower() == ".otf" else "font/ttf")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    # ---------------------------------------------------------------- workspace
    @app.get("/api/workspace")
    def workspace_info() -> dict:
        return {
            "root": ws.root.as_posix(),
            "version": __version__,
            "projects": ws.discover(with_summary=True),
            "current": ws.rel(ws.path) if ws.path else None,
        }

    @app.get("/api/update")
    def update_info() -> dict:
        """Whether a newer InviteKit is out: GitHub is asked at most once a day, and nothing else is sent."""
        return app.state.updates.result()

    @app.get("/api/thumb")
    def thumb(path: str) -> Response:
        return Response(ws.thumb(ws.resolve_in_root(path)), media_type="image/png",
                        headers={"Cache-Control": "max-age=300"})

    @app.post("/api/open")
    def open_project(body: dict) -> dict:
        path = ws.resolve_in_root(str(body.get("path", "")))
        if not path.is_file():  # said plainly, not with the path of its project.yaml
            raise HTTPException(404, "Its folder is not there any more: it may have been moved, renamed or removed.")
        ws.open(path)
        return ws.state()

    @app.post("/api/new")
    def new_project(name: str = Form(...), template: UploadFile = File(...),
                    data: Optional[UploadFile] = File(None)) -> dict:
        folder = ws.root / "projects" / _slug(name)
        base, n = folder, 2
        while folder.exists():
            folder = base.with_name(f"{base.name}-{n}")
            n += 1
        try:
            tpl = _write_upload(template, folder, {".pdf"}, "The card")
            data_path = None
            if data is not None and data.filename:
                data_path = _write_upload(data, folder, EXCEL_SUFFIXES | CSV_SUFFIXES, "The guest list")
            with _pdf_lock:
                doc = pymupdf.open(tpl)
                ok = doc.is_pdf and doc.page_count > 0 and not doc.needs_pass
                doc.close()
            if not ok:
                raise HTTPException(400, "The card must be a PDF with at least one page and no password.")
            settings: dict[str, Any] = {
                "name": name.strip() or None,  # as typed; the folder name is made safe for the disk
                "units": "mm",  # what a ruler on the printed card shows
                "template": tpl.name,
                # the built-in fonts by default: each guest's name in a font made for its script,
                # whatever the language; Noto Sans Gujarati is there to choose in the font list
                "fonts": {"gujarati": "NotoSansGujarati-Regular.ttf"},
                "defaults": {"size": 16, "color": "#000000"},
                "fields": [],
                "output": {"folder": "output", "filename": NUMBERED_FILENAME},
            }
            if data_path is not None:
                settings["data"] = {"file": data_path.name}
                from ..data import read_table

                cols = read_table(data_path).columns
                if cols:
                    settings["output"]["filename"] = "{" + cols[0] + "}.pdf"
            project = project_from_dict(settings, root=folder)
            save_project(project, folder / "project.yaml")
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        ws.open(folder / "project.yaml")
        return ws.state()

    @app.post("/api/close")
    def close_project() -> dict:
        with _pdf_lock:
            if ws.engine is not None:
                ws.engine.close()
            ws.project = ws.engine = ws.path = None
            ws.dirty = False
        return {"ok": True}

    # ---------------------------------------------------------------- editing
    @app.get("/api/state")
    def state() -> dict:
        return ws.state()

    @app.put("/api/project")
    def put_project(body: dict) -> dict:
        ws.update(body.get("project") or {})
        return ws.state()

    @app.get("/api/page")
    def page_image(page: int, dpi: int = 72) -> Response:
        dpi = max(10, min(int(dpi), 300))
        return Response(ws.page_png(page, dpi), media_type="image/png", headers={"Cache-Control": "max-age=60"})

    @app.post("/api/overlay")
    def overlay(body: dict) -> dict:
        page = int(body.get("page", 0))
        dpi = max(10, min(int(body.get("dpi", 96)), 300))
        number = body.get("row")
        with _pdf_lock:
            _, engine = ws.require()
            if not 0 <= page < engine.template.page_count:
                raise HTTPException(404, "There is no such page.")
            rows = engine.rows()
            pick = next(((n, r) for n, r in rows if r.number == number), rows[0] if rows else (1, Row(0, {})))
            png, problems = render_overlay(engine, pick[0], pick[1], page, dpi)
        return {"png": base64.b64encode(png).decode("ascii"), "problems": [_problem(p) for p in problems]}

    @app.post("/api/check")
    def check() -> dict:
        with _pdf_lock:
            _, engine = ws.require()
            report = engine.check()
        return {"problems": [_problem(p) for p in report.problems], "rows": len(engine.table.rows)}

    @app.post("/api/save")
    def save() -> dict:
        path = ws.save()
        return {"ok": True, "path": ws.rel(path)}

    @app.post("/api/upload")
    def upload(kind: str = Form(...), file: UploadFile = File(...)) -> dict:
        project, _ = ws.require()
        root = project.root
        if kind == "image":
            target = _write_upload(file, root / "images", IMAGE_SUFFIXES, "A picture")
        elif kind == "data":
            target = _write_upload(file, root, EXCEL_SUFFIXES | CSV_SUFFIXES, "The guest list")
        elif kind == "template":
            target = _write_upload(file, root, {".pdf"}, "The card")
        elif kind == "font":
            target = _write_upload(file, root / "fonts", FONT_SUFFIXES, "A font")
        else:
            raise HTTPException(400, "Unknown upload kind.")
        return {"path": target.relative_to(root).as_posix()}

    # ---------------------------------------------------------------- templates (designs to reuse)
    def template_dir() -> Path:
        return ws.root / "templates"

    def template_file(name: str) -> Path:
        name = str(name)
        if name.startswith(templates.READY_PREFIX):  # one of the designs that come with InviteKit
            path = templates.ready_made_file(name[len(templates.READY_PREFIX):])
            if path is None:
                raise HTTPException(404, "That design does not come with this version of InviteKit.")
            return path
        path = template_dir() / Path(name).name
        if path.suffix.lower() != templates.SUFFIX or not path.is_file():
            raise HTTPException(404, "That template is not in the library.")
        return path

    @app.get("/api/templates")
    def templates_list() -> dict:
        """Your saved designs (newest first), then the ready-made ones that come with InviteKit."""
        found = templates.list_templates(template_dir())
        ready = templates.ready_made()
        return {"folder": ws.rel(template_dir()),
                "templates": [{"file": t.path.name, **t.to_json()} for t in found]
                + [{"file": templates.READY_PREFIX + t.path.name, **t.to_json()} for t in ready]}

    @app.get("/api/templates/preview")
    def template_preview(file: str) -> Response:
        png = templates.read_preview(template_file(file))
        if png is None:
            raise HTTPException(404, "This template has no preview.")
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=60"})

    @app.get("/api/templates/download")
    def template_download(file: str) -> FileResponse:
        path = template_file(file)
        return FileResponse(path, filename=path.name, media_type="application/zip")

    @app.post("/api/templates/save")
    def template_save(body: dict) -> dict:
        project, _ = ws.require()
        name = str(body.get("name") or ws.path.parent.name).strip()
        target = templates.template_file_for(template_dir(), name)
        with _pdf_lock:  # the preview is drawn with the PDF engine
            path = templates.save_template(project, target, name=name, description=str(body.get("description") or ""))
        return {"file": path.name, "name": templates.read_info(path).name, "folder": ws.rel(template_dir())}

    @app.post("/api/templates/add")
    def template_add(file: UploadFile = File(...)) -> dict:
        target = _write_upload(file, template_dir(), {templates.SUFFIX}, "A template")
        try:
            info = templates.read_info(target)
        except templates.TemplateError:
            target.unlink()
            raise
        return {"file": target.name, "name": info.name}

    @app.post("/api/templates/use")
    def template_use(body: dict) -> dict:
        pack = template_file(str(body.get("file", "")))
        name = str(body.get("name") or templates.read_info(pack).name).strip()
        folder = templates.unique_folder(ws.root / "projects", name)
        project_file = templates.new_from_template(pack, folder, name=name)
        ws.open(project_file)
        return ws.state()

    @app.post("/api/templates/remove")
    def template_remove(body: dict) -> dict:
        file = str(body.get("file", ""))
        if file.startswith(templates.READY_PREFIX):
            raise HTTPException(400, "The ready-made designs come with InviteKit and cannot be removed.")
        template_file(file).unlink()
        return {"ok": True}

    # ---------------------------------------------------------------- the guest list
    @app.get("/api/guests")
    def guests_get() -> dict:
        project, _ = ws.require()
        return guests.load_guests(project)

    @app.post("/api/guests/check")
    def guests_check(body: dict) -> dict:
        project, _ = ws.require()
        columns = [str(c) for c in body.get("columns") or []]
        rows = [{c: str((r or {}).get(c, "")) for c in columns} for r in body.get("rows") or []]
        phone = body.get("phone_column") or guests.phone_column(project, columns)
        code = (project.whatsapp.country_code if project.whatsapp else "91")
        return {"warnings": guests.guest_warnings(columns, rows, phone_col=phone, country_code=code)}

    @app.post("/api/guests/import")
    def guests_import(file: UploadFile = File(...), existing: str = Form("[]")) -> dict:
        project, _ = ws.require()
        code = project.whatsapp.country_code if project.whatsapp else "91"
        try:
            known = {normalize_phone(str(p), code) for p in json.loads(existing)} - {None}
        except (ValueError, TypeError):
            known = set()
        # read in memory only: a phone's whole address book is not kept anywhere
        contacts = guests.read_contacts(file.filename or "", file.file.read())
        contacts.sort(key=lambda c: (not c.name, c.name.casefold()))
        return {
            "source": Path(file.filename or "").name,
            "contacts": [{"name": c.name, "phones": [{"text": p, "known": normalize_phone(p, code) in known} for p in c.phones]}
                         for c in contacts],
        }

    @app.put("/api/guests")
    def guests_put(body: dict) -> dict:
        project, _ = ws.require()
        columns = [str(c) for c in body.get("columns") or []]
        rows = []
        for r in body.get("rows") or []:
            number = r.get("number")
            rows.append(guests.GuestRow(int(number) if number is not None else None,
                                        {str(k): str(v) for k, v in (r.get("values") or {}).items()}))
        created = project.data is None
        path, numbers = guests.write_guests(project, columns, rows, body.get("version"),
                                            backup=not ws._guests_backed_up)
        ws._guests_backed_up = True
        if created:
            data = project.model_dump(mode="json", by_alias=True)
            data["data"] = {"file": path.name}
            # a card called "1.pdf" says nothing to the guest who receives it: use their name
            output = data.get("output") or {}
            if columns and output.get("filename") == NUMBERED_FILENAME and not _any_card_made(project):
                data["output"] = {**output, "filename": "{" + columns[0] + "}.pdf"}
            ws.reload_guests(project_from_dict(data, root=project.root, source="the editor"))
            ws.dirty = True
        else:
            ws.reload_guests()
        # the editor saves as you type: it needs the new version and where each guest is now
        return {"state": ws.state(), "created": path.name if created else None,
                "version": guests.file_version(path), "numbers": numbers}

    # ---------------------------------------------------------------- how far the invitation is
    @app.get("/api/progress")
    def progress() -> dict:
        project, engine = ws.require()
        return {**invitation_summary(project, engine.table), "sending": is_sending()}

    @app.post("/api/guests/read")
    def guests_read(file: UploadFile = File(...)) -> dict:
        """An Excel or CSV list to bring in: its columns and rows (read in memory, not kept)."""
        ws.require()
        table = guests.read_upload_table(file.filename or "", file.file.read())
        return {"source": Path(file.filename or "").name, "columns": table.columns,
                "rows": [r.values for r in table.rows]}

    # ---------------------------------------------------------------- making the PDFs
    # ---------------------------------------------------------------- review: every guest's card
    def card_key(project: Project, engine: Engine, n: int, row: Row) -> str:
        values = engine.values(row, n)
        return hashlib.sha256((ws.design_key + json.dumps(values, sort_keys=True, ensure_ascii=False)).encode("utf-8")).hexdigest()[:16]

    @app.get("/api/review")
    def review() -> dict:
        """Every guest: their card's state (made, out of date, not made yet) and their problems."""
        with _pdf_lock:
            project, engine = ws.require()
            report = engine.check()
            rows = engine.rows()
            keys = {row.number: card_key(project, engine, n, row) for n, row in rows}
            counts = [sum(1 for f in project.fields if f.enabled and p in (engine.pages_of(f.id) or []))
                      for p in range(engine.template.page_count)]
        states = card_state_rows(project, engine.table)
        name_col = guest_name_column(project, engine.table)
        by_row: dict[Any, list[dict]] = {}
        for p in report.problems:
            by_row.setdefault(p.row, []).append(_problem(p))
        guests = [{
            "row": row.number, "n": n, "key": keys[row.number],
            "name": (name_col and row.values.get(name_col)) or (f"Row {row.number}" if project.data else "The card"),
            "state": states.get(row.number, "missing"),
            "problems": by_row.get(row.number, []),
        } for n, row in rows]
        return {
            "guests": guests,
            "problems": [_problem(p) for p in report.problems],
            "general": by_row.get(None, []),
            "pages": engine.template.page_count,
            "page": counts.index(max(counts)) if counts else 0,  # the page with the most boxes
        }

    @app.get("/api/card")
    def card_png(row: int, page: int = 0, dpi: int = 40, key: str = "") -> Response:
        dpi = max(15, min(int(dpi), 150))
        with _pdf_lock:
            project, engine = ws.require()
            if not 0 <= page < engine.template.page_count:
                raise HTTPException(404, "There is no such page.")
            pick = next(((n, r) for n, r in engine.rows() if r.number == row), None)
            if pick is None:
                raise HTTPException(404, "There is no such guest.")
            cache = (card_key(project, engine, *pick), page, dpi)
            if cache not in ws._cards:
                if len(ws._cards) > 600:
                    ws._cards.clear()
                ws._cards[cache] = render_card_png(engine, pick[0], pick[1], page, dpi)
            png = ws._cards[cache]
        # the address carries the card's key, so a changed card is a new address
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600" if key else "no-store"})

    @app.post("/api/build")
    def start_build(body: Optional[dict] = None) -> dict:
        project, engine = ws.require()
        if any(not j["finished"] for j in ws.jobs.values()):
            raise HTTPException(409, "Invitations are already being made.")
        only_changed = bool((body or {}).get("only") == "changed")
        if only_changed:
            states = card_state_rows(project, engine.table)
            todo = [n for n, s in states.items() if s != "made"]
            if not todo:
                raise HTTPException(400, "Every card is already up to date.")
        job_id = uuid.uuid4().hex[:12]
        job = {"id": job_id, "done": 0, "total": 0, "label": "", "finished": False}
        ws.jobs = {job_id: job}

        def progress(done: int, total: int, label: str) -> None:
            job.update(done=done, total=total, label=label)

        def run() -> None:
            try:
                with _pdf_lock:
                    project, engine = ws.require()  # as it is now: a change since the click is included
                    if only_changed:
                        job["total"] = len(todo)
                        result = build(project, engine=engine, rows=todo, on_progress=progress)
                        if result.files and (project.output.combined or project.output.zip):
                            # the print PDF and the zip still hold every card, not only the new ones
                            result.combined, result.zip = assemble_extras(project, engine.table, ws.output_dir())
                    else:
                        job["total"] = len(engine.table.rows)
                        result = build(project, engine=engine, on_progress=progress)
                out = ws.output_dir()
                job.update(
                    ok=result.ok,
                    files=len(result.files),
                    folder=ws.rel(out),
                    combined=result.combined.relative_to(out).as_posix() if result.combined else None,
                    zip=result.zip.relative_to(out).as_posix() if result.zip else None,
                    failed_rows=result.failed_rows,
                    problems=[_problem(p) for p in result.report.problems],
                )
            except Exception as e:  # report instead of dying silently in a thread
                job.update(ok=False, files=0, failed_rows=[], problems=[
                    {"level": "error", "message": str(e), "row": None, "field": None, "page": None}])
            finally:
                job["finished"] = True

        threading.Thread(target=run, daemon=True).start()
        return {"job": job_id}

    @app.get("/api/build/{job_id}")
    def build_status(job_id: str) -> dict:
        job = ws.jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown job.")
        return job

    # ---------------------------------------------------------------- an invitation on the home page
    def invitation_file(path: str) -> Path:
        project_file = ws.resolve_in_root(path)
        if project_file.name != "project.yaml" or not project_file.is_file():
            raise HTTPException(404, "That invitation is not there any more.")
        return project_file.resolve()

    def keep_backup(project_file: Path) -> None:
        bak = project_file.with_name(project_file.name + ".bak")
        if not bak.exists():
            shutil.copyfile(project_file, bak)

    @app.post("/api/invitation/rename")
    def invitation_rename(body: dict) -> dict:
        project_file = invitation_file(str(body.get("path", "")))
        name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()
        if not name:
            raise HTTPException(400, "Give the invitation a name.")
        if len(name) > 120:
            raise HTTPException(400, "Use a shorter name (at most 120 letters).")
        if ws.path is not None and ws.path == project_file and ws.project is not None:
            ws.project.name = name  # the open one: the editor and the file stay the same
            ws.save()
        else:
            project = load_project(project_file)
            project.name = name
            keep_backup(project_file)
            save_project(project, project_file)
        return {"ok": True, "name": name}

    @app.post("/api/invitation/duplicate")
    def invitation_duplicate(body: dict) -> dict:
        project_file = invitation_file(str(body.get("path", "")))
        src = project_file.parent
        if src == ws.root:
            raise HTTPException(400, "This invitation is the whole InviteKit folder; copy it by hand.")
        project = load_project(project_file)
        name = f"{project.name or src.name} (copy)"
        dest = templates.unique_folder(src.parent, name)
        out = project.resolve(project.output.folder).resolve()

        def leave_out(folder: str, names: list[str]) -> set[str]:  # the cards and backups stay with the original
            here = Path(folder).resolve()
            return {n for n in names if (here / n) == out or n.endswith(".bak") or n == "__pycache__"}

        shutil.copytree(src, dest, ignore=leave_out)
        copied = load_project(dest / "project.yaml")
        copied.name = name
        if src not in out.parents and out != src:  # cards saved elsewhere: the copy gets its own folder
            copied.output.folder = "output"
        save_project(copied, dest / "project.yaml")
        return {"ok": True, "path": ws.rel(dest / "project.yaml"), "name": name}

    @app.post("/api/invitation/reveal")
    def invitation_reveal(body: dict) -> dict:
        folder = invitation_file(str(body.get("path", ""))).parent
        try:
            _reveal(folder)
        except OSError:
            raise HTTPException(500, f"The folder could not be opened automatically. You can find it here: {folder}")
        return {"ok": True}

    @app.post("/api/invitation/remove")
    def invitation_remove(body: dict) -> dict:
        project_file = invitation_file(str(body.get("path", "")))
        src = project_file.parent
        if src == ws.root:
            raise HTTPException(400, "This invitation is the whole InviteKit folder, so it cannot be removed here.")
        if is_sending():
            raise HTTPException(409, "Wait until the sending has finished.")
        if ws.path is not None and ws.path.parent == src:
            with _pdf_lock:
                if ws.engine is not None:
                    ws.engine.close()
                ws.project = ws.engine = ws.path = None
        bin_dir = ws.root / REMOVED_DIR
        bin_dir.mkdir(exist_ok=True)
        dest, n = bin_dir / src.name, 2
        while dest.exists():
            dest, n = bin_dir / f"{src.name}-{n}", n + 1
        shutil.move(str(src), str(dest))
        return {"ok": True, "moved_to": ws.rel(dest)}

    # ---------------------------------------------------------------- previews before anything is saved
    @app.post("/api/pdf-preview")
    def pdf_preview(file: UploadFile = File(...)) -> dict:
        data = file.file.read(60 * 1024 * 1024 + 1)
        if len(data) > 60 * 1024 * 1024:
            raise HTTPException(400, "This PDF is very large (over 60 MB). Ask the designer for a smaller one.")
        with _pdf_lock:
            try:
                doc = pymupdf.open(stream=data, filetype="pdf")
            except Exception:
                raise HTTPException(400, "This file is not a PDF that can be read.") from None
            try:
                if doc.needs_pass:
                    raise HTTPException(400, "This PDF has a password. Ask the designer for one without.")
                if doc.page_count == 0:
                    raise HTTPException(400, "This PDF has no pages.")
                page = doc[0]
                png = page.get_pixmap(dpi=48).tobytes("png")
                w, h = page.rect.width / 72 * 25.4, page.rect.height / 72 * 25.4
                pages = doc.page_count
            finally:
                doc.close()
        return {"png": base64.b64encode(png).decode("ascii"), "pages": pages, "size": f"{round(w)} × {round(h)} mm"}

    @app.get("/api/guests/sheets")
    def guest_sheets() -> dict:
        """The sheets of the guest list's Excel file, to choose from (none for a CSV file)."""
        project, _ = ws.require()
        if project.data is None:
            return {"sheets": []}
        path = project.resolve(project.data.file)
        if path.suffix.lower() not in {".xlsx", ".xlsm"} or not path.is_file():
            return {"sheets": []}
        import openpyxl

        try:
            wb = openpyxl.load_workbook(path, read_only=True)
            names = list(wb.sheetnames)
            wb.close()
        except Exception:
            return {"sheets": []}
        return {"sheets": names}

    @app.post("/api/reveal")
    def reveal() -> dict:
        folder = ws.output_dir()
        folder.mkdir(parents=True, exist_ok=True)
        try:
            _reveal(folder)
        except OSError:  # no file manager available (e.g. xdg-open missing)
            raise HTTPException(500, f"The folder could not be opened automatically. You can find it here: {folder.resolve()}")
        return {"ok": True}

    @app.get("/api/download")
    def download(path: str) -> FileResponse:
        out = ws.output_dir().resolve()
        target = (out / path).resolve()
        if out not in target.parents or not target.is_file():
            raise HTTPException(404, "That file is not in the output folder.")
        return FileResponse(target, filename=target.name)

    # ---------------------------------------------------------------- sending on WhatsApp
    sending: dict[str, Any] = {}

    def is_sending() -> bool:
        return bool(sending) and not sending["state"].finished

    @app.get("/api/whatsapp")
    def whatsapp_plan() -> dict:
        project, engine = ws.require()
        items = plan_sends(project, engine.table)
        return {
            "items": [i.to_json() for i in items],
            "counts": summarize(items),
            "running": is_sending(),
            "remembered_login": default_profile_dir().exists(),
            "sent_today": sent_today(project.resolve(project.output.folder)),
            "batch": CALM_BATCH,
            "batch_sizes": list(BATCH_SIZES),
            "daily_max": DAILY_MAX,
            "room_today": room_today(project.resolve(project.output.folder)),
            "auto_pause": list(whatsapp_auto_pause),
        }

    @app.post("/api/whatsapp/start")
    def whatsapp_start(body: dict) -> dict:
        project, engine = ws.require()
        if is_sending():
            raise HTTPException(409, "Invitations are already being sent.")
        resend = bool(body.get("resend"))
        items = [i for i in plan_sends(project, engine.table)
                 if i.status == "ready" or (resend and i.status == "sent")]
        if body.get("rows"):
            wanted = {int(r) for r in body["rows"]}
            items = [i for i in items if i.row in wanted]
        if not items:
            raise HTTPException(400, "Nobody to send to: every guest is already sent or needs a number or PDF first.")
        try:
            batch = max(0, int(body.get("batch", CALM_BATCH) or 0))  # 0: as many as today allows
        except (TypeError, ValueError):
            raise HTTPException(400, "The number of cards to send now must be a number.") from None
        out_dir = project.resolve(project.output.folder)
        room = room_today(out_dir)
        if room <= 0:
            raise HTTPException(400, f"{DAILY_MAX} cards were sent today, the most InviteKit sends in one day. "
                                     "The others can be sent tomorrow; nobody gets a card twice.")
        batch = min(batch or room, room, DAILY_MAX)
        auto = bool(body.get("auto"))
        state, control = SendState(), SendControl()
        session = WhatsAppWeb(web_url=whatsapp_url, headless=whatsapp_headless, **(whatsapp_options or {}))
        sending.update(state=state, control=control)
        threading.Thread(target=run_sending, args=(items, out_dir, session, state, control), daemon=True,
                         kwargs={"batch": batch, "pause": whatsapp_auto_pause if auto else whatsapp_pause,
                                 "auto": auto}).start()
        return {"ok": True, "count": min(batch, len(items)), "auto": auto}

    @app.get("/api/whatsapp/status")
    def whatsapp_status() -> dict:
        if not sending:
            return {"running": False, "finished": False}
        return sending["state"].to_json()

    @app.post("/api/whatsapp/control")
    def whatsapp_control(body: dict) -> dict:
        if not is_sending():
            raise HTTPException(409, "Nothing is being sent.")
        action = body.get("action")
        if action == "stop":
            sending["control"].stop()
            return {"ok": True}
        try:
            row = int(body["row"])  # send / skip name the guest, so a double click cannot hit the next one
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, "Say which guest (row) this is for.") from None
        if action == "send":
            sending["control"].confirm(row)
        elif action == "skip":
            sending["control"].skip(row)
        else:
            raise HTTPException(400, "Unknown action.")
        return {"ok": True}

    @app.post("/api/whatsapp/forget")
    def whatsapp_forget() -> dict:
        if is_sending():
            raise HTTPException(409, "Stop sending first.")
        return {"ok": True, "forgotten": forget_login()}

    # ---------------------------------------------------------------- where the cards are saved
    @app.get("/api/folders")
    def browse_folders(path: str = "") -> dict:
        start = Path(path) if path else None
        if start is None:  # the cards' folder, or the nearest folder above it that exists
            start = ws.output_dir() if ws.project is not None else Path.home()
            while not start.is_dir() and start.parent != start:
                start = start.parent
        try:
            listing = folders.list_folder(start)
        except folders.FolderError as e:
            raise HTTPException(400, str(e)) from None
        listing["places"] = folders.places(ws.path.parent if ws.path is not None else None)
        if ws.project is not None:  # where the cards are now, and how many are made there
            out = ws.output_dir()
            listing["current"] = {"path": str(out.resolve()), "made": len(read_made(out))}
        return listing

    @app.post("/api/folders/new")
    def new_folder(body: dict) -> dict:
        try:
            made = folders.make_folder(str(body.get("parent") or ""), str(body.get("name") or ""))
        except folders.FolderError as e:
            raise HTTPException(400, str(e)) from None
        return {"path": str(made)}

    @app.post("/api/output-folder")
    def set_output_folder(body: dict) -> dict:
        project, _ = ws.require()
        if is_sending():
            raise HTTPException(409, "Wait until the sending has finished, then choose the folder.")
        if any(not j["finished"] for j in ws.jobs.values()):
            raise HTTPException(409, "Wait until the invitations are made, then choose the folder.")
        try:
            result = folders.change_output_folder(project, str(body.get("path") or ""), bool(body.get("move", True)))
        except folders.FolderError as e:
            raise HTTPException(400, str(e)) from None
        ws.save()  # project.yaml names the new folder at once: the cards are already there
        return result

    return app


def serve(workspace: Path | str = ".", port: int = 8765, open_browser: bool = True,
          update_check: bool = True) -> None:  # pragma: no cover
    import socket
    import webbrowser

    import uvicorn

    chosen = None
    for candidate in range(port, port + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", candidate)) != 0:
                chosen = candidate
                break
    if chosen is None:
        raise SystemExit(f"No free port between {port} and {port + 49}.")
    app = create_app(workspace, update_check=UpdateCheck(enabled=update_check))
    url = f"http://127.0.0.1:{chosen}/"
    print(f"InviteKit editor running at {url}  (press Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=chosen, log_level="warning")
