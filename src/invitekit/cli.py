"""Command line interface: ``invitekit init | inspect | grid | check | preview | build``."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .build import build as run_build
from .data import CSV_SUFFIXES, EXCEL_SUFFIXES, read_table
from .engine import Engine
from .errors import InviteKitError
from .project import load_project
from .report import Report
from .tools import inspect_template, make_grid, render_preview, scaffold_project

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="InviteKit: fill a PDF template with spreadsheet data, with any number of text, image, QR and box fields on any pages.",
)

PROJECT_SUFFIXES = {".yaml", ".yml"}


def _fail(message: str, code: int = 2) -> None:
    typer.secho(str(message), fg=typer.colors.RED, err=True)
    raise typer.Exit(code)


def _engine(project_file: Path) -> Engine:
    try:
        return Engine(load_project(project_file))
    except InviteKitError as e:
        _fail(str(e))
        raise  # unreachable, keeps type checkers happy


def _print_report(report: Report, limit: int = 60) -> None:
    for level, items, color, mark in (
        ("error", report.errors, typer.colors.RED, "✗"),
        ("warning", report.warnings, typer.colors.YELLOW, "!"),
    ):
        for p in items[:limit]:
            where = p.where()
            typer.secho(f"  {mark} {where + ': ' if where else ''}{p.message}", fg=color)
        if len(items) > limit:
            typer.secho(f"  … and {len(items) - limit} more {level}s", fg=color)


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"InviteKit {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: bool = typer.Option(False, "--version", callback=_show_version, is_eager=True,
                                 help="Show the version and exit."),
) -> None:
    # Never crash on a console that cannot show some characters (e.g. Gujarati on an old Windows code page)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except Exception:  # pragma: no cover
                pass


@app.command()
def init(
    template: Path = typer.Argument(..., help="The PDF to fill in."),
    data: Optional[Path] = typer.Option(None, "--data", "-d", help="Spreadsheet (.xlsx/.csv) with one row per output."),
    output: Path = typer.Option(Path("project.yaml"), "--output", "-o", help="Project file to create."),
    units: str = typer.Option("pt", help="Units for positions: pt, mm, cm or in."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing project file."),
) -> None:
    """Create a starter project file for a template (and data file)."""
    if units not in ("pt", "mm", "cm", "in"):
        _fail("--units must be pt, mm, cm or in")
    if output.exists() and not force:
        _fail(f"{output} already exists (use --force to overwrite)")
    try:
        text = scaffold_project(template, output, data, units)
    except InviteKitError as e:
        _fail(str(e))
    output.write_text(text, encoding="utf-8")
    typer.secho(f"Created {output}", fg=typer.colors.GREEN)
    typer.echo(f"Next: invitekit grid {output}   (to measure positions)")
    typer.echo(f"      invitekit preview {output} --boxes")


@app.command()
def inspect(path: Path = typer.Argument(..., help="A project file, a PDF, or a spreadsheet.")) -> None:
    """Show pages, columns and rows."""
    suffix = path.suffix.lower()
    try:
        if suffix in PROJECT_SUFFIXES:
            with _engine(path) as eng:
                p = eng.project
                typer.echo(f"Template: {p.template} ({eng.template.page_count} pages)")
                for i, page in enumerate(eng.template, start=1):
                    typer.echo(f"  page {i}: {page.rect.width:.1f} × {page.rect.height:.1f} pt")
                typer.echo(f"Data: {eng.table.source} — {len(eng.table.rows)} row(s)")
                typer.echo(f"  columns: {', '.join(eng.table.columns) or '(none)'}")
                typer.echo(f"Fields: {len(p.fields)} ({sum(f.enabled for f in p.fields)} enabled)")
                for f in p.fields:
                    pages = ", ".join(str(i + 1) for i in eng.pages_of(f.id)) or "?"
                    typer.echo(f"  {'•' if f.enabled else '○'} {f.id} [{f.type}] on page {pages}")
        elif suffix == ".pdf":
            for info in inspect_template(path):
                typer.echo(f"page {info.number}: {info.width:.1f} × {info.height:.1f} pt "
                           f"({info.width / 72 * 25.4:.0f} × {info.height / 72 * 25.4:.0f} mm)")
        elif suffix in EXCEL_SUFFIXES | CSV_SUFFIXES:
            table = read_table(path)
            typer.echo(f"{table.source}: {len(table.rows)} row(s)")
            typer.echo(f"columns: {', '.join(table.columns)}")
            for r in table.rows[:5]:
                typer.echo(f"  row {r.number}: " + " | ".join(r.values.values()))
        else:
            _fail("give a project file (.yaml), a PDF, or a spreadsheet (.xlsx/.csv)")
    except InviteKitError as e:
        _fail(str(e))


@app.command()
def grid(
    path: Path = typer.Argument(..., help="A project file (shows its field boxes too) or a PDF."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="PDF to write (default: <name>-grid.pdf)."),
    pages: str = typer.Option("all", help='Pages to include, e.g. "1" or "1,4".'),
    step: Optional[float] = typer.Option(None, help="Distance between thin grid lines, in the units."),
    units: Optional[str] = typer.Option(None, help="pt, mm, cm or in (default: the project's units, else pt)."),
) -> None:
    """Draw a measuring grid on the template to read off x / y positions."""
    try:
        if path.suffix.lower() in PROJECT_SUFFIXES:
            with _engine(path) as eng:
                pdf = eng.project.resolve(eng.project.template)
                out = output or path.with_name(f"{path.stem}-grid.pdf")
                make_grid(pdf, out, units=units or eng.project.units, step=step, pages=pages, engine=eng)
        else:
            out = output or path.with_name(f"{path.stem}-grid.pdf")
            make_grid(path, out, units=units or "pt", step=step, pages=pages)
    except (InviteKitError, ValueError, KeyError) as e:
        _fail(f"grid: {e}")
    typer.secho(f"Wrote {out}", fg=typer.colors.GREEN)


@app.command()
def check(
    project_file: Path = typer.Argument(..., help="The project file."),
    rows: Optional[str] = typer.Option(None, help='Only these spreadsheet rows, e.g. "2-10" (default: all).'),
) -> None:
    """Find problems (unknown columns, text too long, missing images…) without writing anything."""
    with _engine(project_file) as eng:
        try:
            n = len(eng.select_rows(rows))
            report = eng.check(rows)
        except ValueError as e:
            _fail(f"--rows: {e}")
    _print_report(report)
    if report.errors:
        typer.secho(f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)", fg=typer.colors.RED)
        raise typer.Exit(1)
    typer.secho(f"OK — {n} row(s) checked, {len(report.warnings)} warning(s)", fg=typer.colors.GREEN)


@app.command()
def preview(
    project_file: Path = typer.Argument(..., help="The project file."),
    row: Optional[int] = typer.Option(None, help="Spreadsheet row number to show (default: the first data row)."),
    longest: bool = typer.Option(False, "--longest", help="Show the row with the most text (best for spotting overflow)."),
    pages: Optional[str] = typer.Option(None, help="Pages to render (default: pages that have fields)."),
    dpi: int = typer.Option(110, help="Image resolution."),
    boxes: bool = typer.Option(False, "--boxes", help="Outline each field's box."),
    output: Optional[Path] = typer.Option(None, "--output", "-o", help="Folder for the PNGs (default: preview/)."),
) -> None:
    """Render one row to PNG images so you can check positions before building."""
    with _engine(project_file) as eng:
        try:
            pv = render_preview(eng, row=row, longest=longest, pages=pages, dpi=dpi, boxes=boxes)
        except ValueError as e:
            _fail(str(e))
        folder = output or eng.project.root / "preview"
    folder.mkdir(parents=True, exist_ok=True)
    report = Report(pv.problems)
    _print_report(report)
    for page_no, png in pv.pages:
        path = folder / f"row{pv.row.number}-page{page_no}.png"
        path.write_bytes(png)
        typer.echo(f"Wrote {path}")


@app.command()
def build(
    project_file: Path = typer.Argument(..., help="The project file."),
    rows: Optional[str] = typer.Option(None, help='Only these spreadsheet rows, e.g. "2-10" (default: all).'),
    out: Optional[Path] = typer.Option(None, "--out", help="Output folder (default: output.folder from the project)."),
) -> None:
    """Generate the PDFs."""
    with _engine(project_file) as eng:
        try:
            result = run_build(eng.project, rows=rows, out_dir=out, engine=eng,
                               on_progress=lambda i, total, label: typer.echo(f"  [{i}/{total}] {label}"))
        except ValueError as e:
            _fail(f"--rows: {e}")
    _print_report(result.report)
    if result.files:
        typer.secho(f"{len(result.files)} PDF(s) written to {result.files[0].parent}", fg=typer.colors.GREEN)
    if result.combined:
        typer.secho(f"Combined PDF: {result.combined}", fg=typer.colors.GREEN)
    if result.zip:
        typer.secho(f"Zip: {result.zip}", fg=typer.colors.GREEN)
    if result.failed_rows:
        typer.secho(f"Skipped {len(result.failed_rows)} row(s) with errors: "
                    + ", ".join(map(str, result.failed_rows)), fg=typer.colors.RED)
    if not result.ok:
        raise typer.Exit(1)


@app.command()
def send(
    project_file: Path = typer.Argument(..., help="The project file."),
    rows: Optional[str] = typer.Option(None, help='Only these spreadsheet rows, e.g. "2-10" (default: everyone not sent yet).'),
    resend: bool = typer.Option(False, "--resend", help="Also send again to guests already marked as sent."),
    batch: int = typer.Option(25, min=0, max=200, help="Stop after this many cards and continue later (0 = as many as "
                              "today allows; 200 a day at most). Many cards at once is what WhatsApp most often treats as spam."),
    auto: bool = typer.Option(False, "--auto", help="Press Send automatically, 10 to 20 seconds after each card is sent. "
                              "Risky: WhatsApp may block your number."),
) -> None:
    """Send each guest their card on WhatsApp Web. You press Send for every guest (unless --auto)."""
    import threading
    import time

    from . import selection
    from .whatsapp import (
        AUTO_PAUSE, CALM_PAUSE, DAILY_MAX, SendControl, SendState, WhatsAppWeb, plan_sends, room_today, run_sending,
        sent_today,
    )

    with _engine(project_file) as eng:
        project = eng.project
        everyone = plan_sends(project, eng.table)
    for item in everyone:
        if item.status == "problem":
            typer.secho(f"  ! row {item.row}, {item.name}: {item.problem}", fg=typer.colors.YELLOW)
    items = [i for i in everyone if i.status == "ready" or (resend and i.status == "sent")]
    if rows:
        try:
            items = [items[k] for k in selection.resolve_rows(rows, [i.row for i in items])]
        except ValueError as e:
            _fail(f"--rows: {e}")
    if not items:
        _fail("Nobody to send to: everyone is already sent, or needs a phone number or PDF first.", code=1)

    out_dir = project.resolve(project.output.folder)
    today = sent_today(out_dir)
    room = room_today(out_dir)
    if room <= 0:
        _fail(f"{DAILY_MAX} cards were sent today, the most InviteKit sends in one day. Send the rest tomorrow.", code=1)
    batch = min(batch or room, room)
    now = min(batch, len(items))
    if auto:
        typer.secho("Automatic sending is risky: WhatsApp may block your number, for a while or for good. "
                    "InviteKit will press Send for every guest, with nobody checking each chat.", fg=typer.colors.RED, bold=True)
        if not typer.confirm("Send automatically?", default=False):
            raise typer.Exit(1)
    typer.echo(f"Sending to {now} of {len(items)} {'guest' if len(items) == 1 else 'guests'} now{f' ({today} sent earlier today)' if today else ''}. "
               + ("A WhatsApp window opens and each card goes by itself. " if auto else "A WhatsApp window opens; you confirm each guest. ")
               + "Press Ctrl+C here to stop.")
    state, control = SendState(), SendControl()
    worker = threading.Thread(target=run_sending, daemon=True,
                              args=(items, out_dir, WhatsAppWeb(), state, control),
                              kwargs={"batch": batch, "pause": AUTO_PAUSE if auto else CALM_PAUSE, "auto": auto})
    worker.start()
    shown = None
    try:
        while worker.is_alive():
            key = (state.phase, state.current and state.current["row"])
            if key != shown:
                shown = key
                if state.note and state.phase == "checking":
                    typer.secho(f"  {state.note}", fg=typer.colors.YELLOW)
                if state.phase == "confirm" and state.current:
                    # the direct way: you decide here, one guest at a time
                    who = state.current
                    answer = input(f"  Send to {who['name']} ({who['phone_pretty']}, {who['file']})? "
                                   "[Enter = send, s = skip, q = stop] ").strip().lower()
                    if answer == "q":
                        control.stop()
                    elif answer == "s":
                        control.skip(who["row"])
                    else:
                        control.confirm(who["row"])
                else:
                    typer.echo(f"  {state.message}")
            time.sleep(0.3)
    except KeyboardInterrupt:
        control.stop()
        typer.echo("Stopping…")
        worker.join(30)
    c = state.counts
    if state.error:
        typer.secho(state.error, fg=typer.colors.RED)
    typer.secho(f"{c['sent']} sent, {c['skipped']} skipped, {c['not_on_whatsapp']} not on WhatsApp, {c['failed']} failed",
                fg=typer.colors.GREEN if not state.error else typer.colors.YELLOW)
    if state.batch_done:
        left = c["total"] - (c["sent"] + c["skipped"] + c["not_on_whatsapp"] + c["failed"])
        typer.echo(f"Time for a break. Run the same command later to continue with the other {left} {'guest' if left == 1 else 'guests'}; "
                   "nobody gets a card twice.")
    if state.error:
        raise typer.Exit(1)


@app.command()
def ui(
    workspace: Path = typer.Argument(Path("."), help="Folder with your projects (default: the current folder)."),
    port: int = typer.Option(8765, help="Port to use; the next free one is taken if it is busy."),
    no_browser: bool = typer.Option(False, "--no-browser", help="Do not open the browser automatically."),
    no_update_check: bool = typer.Option(
        False, "--no-update-check",
        help="Do not ask GitHub whether a newer InviteKit is out (also: INVITEKIT_UPDATE_CHECK=off)."),
) -> None:
    """Open the visual editor in your browser (runs only on this computer)."""
    from .ui import serve

    if not workspace.is_dir():
        _fail(f"{workspace} is not a folder")
    serve(workspace, port=port, open_browser=not no_browser, update_check=not no_update_check)


template_app = typer.Typer(no_args_is_help=True, help="Template packs: a design in one .invitekit file, without guests.")
app.add_typer(template_app, name="template")


@template_app.command("save")
def template_save(
    project_file: Path = typer.Argument(..., help="The project file."),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="The .invitekit file to write (default: next to the project)."),
    name: Optional[str] = typer.Option(None, help="The template's name (default: the project folder's name)."),
    description: str = typer.Option("", help="A short description, e.g. 'Red and gold, A5'."),
) -> None:
    """Save a project's design (card, boxes, fonts, pictures; no guests) as a template."""
    from .templates import save_template

    try:
        project = load_project(project_file)
        name = name or project.root.name
        path = save_template(project, out or project.root / name, name=name, description=description)
    except InviteKitError as e:
        _fail(str(e))
    typer.secho(f"Template saved: {path}", fg=typer.colors.GREEN)


@template_app.command("new")
def template_new(
    template: Path = typer.Argument(..., help="The .invitekit file."),
    folder: Path = typer.Argument(..., help="The new invitation's folder (must not exist yet, or be empty)."),
) -> None:
    """Start a new invitation from a template, with an empty guest list that has the right columns."""
    from .templates import new_from_template

    try:
        project_file = new_from_template(template, folder)
    except InviteKitError as e:
        _fail(str(e))
    typer.secho(f"New invitation: {project_file}", fg=typer.colors.GREEN)
    typer.echo("Add the guests to guests.xlsx (or in the editor's Guest list), then make the invitations.")


@template_app.command("info")
def template_info(template: Path = typer.Argument(..., help="The .invitekit file.")) -> None:
    """Show what a template is and which guest-list columns it needs."""
    from .templates import read_info

    try:
        info = read_info(template)
    except InviteKitError as e:
        _fail(str(e))
    typer.echo(f"{info.name}{f' — {info.description}' if info.description else ''}")
    typer.echo(f"  guest list columns: {', '.join(info.columns) or 'none'}")
    if info.created:
        typer.echo(f"  made {info.created} with {info.made_with}")


def main() -> None:  # pragma: no cover
    app()
