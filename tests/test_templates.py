"""Template packs: an invitation's design in one file, without guests, to reuse or share."""

import json
import shutil
import zipfile

import pytest

from conftest import write_png
from invitekit import build, load_project
from invitekit.data import read_table
from invitekit.fonts import BUNDLED_FONTS_DIR
from invitekit.templates import (
    MANIFEST, TemplateError, guest_columns, list_templates, new_from_template, read_info, read_preview, save_template,
)


def _design(ws):
    """An invitation with a font of its own, a logo, a per-guest picture, and WhatsApp settings."""
    (ws.root / "fonts").mkdir()
    shutil.copy(BUNDLED_FONTS_DIR / "HindVadodara-Regular.ttf", ws.root / "fonts" / "Mine.ttf")
    write_png(ws.root / "logo.png")
    return ws.project("""
        data: {file: guests.csv}
        fonts: {mine: fonts/Mine.ttf, guj: NotoSansGujarati-Regular.ttf}
        fields:
          - {id: name, text: "{Name}", font: mine, box: [20, 40, 300, 30]}
          - {id: family, text: "સહપરિવાર", font: guj, show_if: {column: Family, equals: "yes"}, box: [20, 80, 300, 20]}
          - {id: logo, type: image, source: logo.png, box: [300, 200, 40, 40]}
          - {id: photo, type: image, source: "photos/{Name}.png", if_empty: skip, enabled: false, box: [0, 0, 40, 40]}
        output: {filename: "{_n} {Name}.pdf"}
        whatsapp: {phone: "{Mobile}", message: "Jai Shree Krishna {Name} from {City}"}
    """)


def test_a_pack_holds_the_design_and_no_guests(ws, tmp_path):
    project = _design(ws)
    build(project)  # PDFs and the guest list must not end up in the pack
    pack = save_template(project, tmp_path / "Patel wedding", name="Patel  wedding ", description="Red and gold")
    assert pack.name == "Patel wedding.invitekit"
    with zipfile.ZipFile(pack) as z:
        names = set(z.namelist())
        settings = z.read("project.yaml").decode("utf-8")
        manifest = json.loads(z.read(MANIFEST))
    assert names == {MANIFEST, "project.yaml", "template.pdf", "fonts/Mine.ttf", "images/logo.png", "preview.png"}
    assert "guests.csv" not in settings and "data:" not in settings and "Asha" not in settings
    assert "fonts/Mine.ttf" in settings and "NotoSansGujarati-Regular.ttf" in settings  # bundled: by name
    assert "photos/{Name}.png" in settings  # per-guest pictures are the guests', so only the path is kept
    assert manifest["name"] == "Patel wedding" and manifest["description"] == "Red and gold"
    # the card's columns, then WhatsApp's; built-ins like {_n} are not columns
    assert manifest["columns"] == ["Name", "Family", "Mobile", "City"] == guest_columns(project)

    info = read_info(pack)
    assert (info.name, info.columns) == ("Patel wedding", ["Name", "Family", "Mobile", "City"])
    assert read_preview(pack).startswith(b"\x89PNG")
    assert [t.name for t in list_templates(tmp_path)] == ["Patel wedding"]


def test_new_invitation_from_a_pack(ws, tmp_path):
    pack = save_template(_design(ws), tmp_path / "lib" / "design", name="Design")
    shutil.rmtree(ws.root / "fonts")  # the pack does not depend on the original folder
    (ws.root / "logo.png").unlink()

    project_file = new_from_template(pack, tmp_path / "projects" / "Shah wedding")
    folder = project_file.parent
    assert sorted(p.name for p in folder.iterdir()) == ["fonts", "guests.xlsx", "images", "project.yaml", "template.pdf"]
    table = read_table(folder / "guests.xlsx")
    assert table.columns == ["Name", "Family", "Mobile", "City"] and table.rows == []

    # fill in a guest and make the card
    import openpyxl

    wb = openpyxl.load_workbook(folder / "guests.xlsx")
    wb.active.append(["Asha", "yes", "98765 43210", "Surat"])
    wb.save(folder / "guests.xlsx")
    result = build(load_project(project_file))
    assert result.ok and [f.name for f in result.files] == ["1 Asha.pdf"]

    with pytest.raises(TemplateError, match="not empty"):
        new_from_template(pack, folder)


def _bad_pack(path, files):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(MANIFEST, json.dumps({"format": 1, "name": "Bad"}))
        for name, data in files.items():
            z.writestr(name, data)
    return path


def test_unsafe_packs_are_refused(ws, tmp_path):
    card = (ws.root / "template.pdf").read_bytes()
    escape = _bad_pack(tmp_path / "escape.invitekit", {"project.yaml": "template: card.pdf\n", "../evil.txt": "x"})
    with pytest.raises(TemplateError, match="outside the template"):
        new_from_template(escape, tmp_path / "a")
    assert not (tmp_path / "evil.txt").exists() and not (tmp_path / "a").exists()

    outside = _bad_pack(tmp_path / "outside.invitekit", {
        "project.yaml": "template: card.pdf\noutput: {folder: ../../somewhere}\n", "card.pdf": card})
    with pytest.raises(TemplateError, match="outside the template"):
        new_from_template(outside, tmp_path / "b")
    assert not (tmp_path / "b").exists()  # nothing half-made is left behind

    absolute = _bad_pack(tmp_path / "absolute.invitekit", {
        "project.yaml": "template: card.pdf\nfields:\n  - {type: image, source: /etc/hostname, box: [0, 0, 9, 9]}\n",
        "card.pdf": card})
    with pytest.raises(TemplateError, match="outside the template"):
        new_from_template(absolute, tmp_path / "c")

    (tmp_path / "plain.invitekit").write_bytes(b"not a zip")
    with pytest.raises(TemplateError, match="not an InviteKit template"):
        read_info(tmp_path / "plain.invitekit")

    newer = tmp_path / "newer.invitekit"
    with zipfile.ZipFile(newer, "w") as z:
        z.writestr(MANIFEST, json.dumps({"format": 99, "name": "Future"}))
        z.writestr("project.yaml", "template: card.pdf\n")
    with pytest.raises(TemplateError, match="newer InviteKit"):
        read_info(newer)
    assert [t.name for t in list_templates(tmp_path)] == ["Bad", "Bad"]  # the unreadable ones are left out


def _saved(listed: dict) -> list[dict]:
    """The person's own designs in the editor's list (the ready-made ones come after them)."""
    return [t for t in listed["templates"] if not t["ready_made"]]


def test_editor_api_save_list_add_use_and_remove(ws, tmp_path):
    from fastapi.testclient import TestClient

    from invitekit.ui import create_app

    _design(ws)
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        c.post("/api/open", json={"path": "project.yaml"})
        saved = c.post("/api/templates/save", json={"name": "Red & gold", "description": "A5"}).json()
        assert saved["file"] == "Red & gold.invitekit" and (ws.root / "templates" / saved["file"]).is_file()

        listed = c.get("/api/templates").json()
        assert listed["folder"] == "templates"
        assert [(t["name"], t["description"], t["columns"]) for t in _saved(listed)] == [
            ("Red & gold", "A5", ["Name", "Family", "Mobile", "City"])]
        assert c.get("/api/templates/preview", params={"file": saved["file"]}).content.startswith(b"\x89PNG")
        assert c.get("/api/templates/download", params={"file": saved["file"]}).content[:2] == b"PK"
        assert c.get("/api/templates/download", params={"file": "../project.yaml"}).status_code == 404

        received = save_template(load_project(ws.root / "project.yaml"), tmp_path / "from-designer", name="Designer's")
        with received.open("rb") as fh:
            assert c.post("/api/templates/add", files={"file": (received.name, fh, "application/zip")}).json()["name"] == "Designer's"
        bad = c.post("/api/templates/add", files={"file": ("x.invitekit", b"not a zip", "application/zip")})
        assert bad.status_code == 400 and not (ws.root / "templates" / "x.invitekit").exists()
        assert len(_saved(c.get("/api/templates").json())) == 2

        st = c.post("/api/templates/use", json={"file": saved["file"], "name": "શાહ પરિવાર લગ્ન"}).json()
        assert st["path"] == "projects/શાહ-પરિવાર-લગ્ન/project.yaml" and st["name"] == "શાહ પરિવાર લગ્ન"
        assert st["columns"] == ["Name", "Family", "Mobile", "City"] and st["rows"] == []
        names = {p["path"]: p["name"] for p in c.get("/api/workspace").json()["projects"]}
        assert names["projects/શાહ-પરિવાર-લગ્ન/project.yaml"] == "શાહ પરિવાર લગ્ન"

        assert c.post("/api/templates/remove", json={"file": saved["file"]}).json() == {"ok": True}
        assert [t["name"] for t in _saved(c.get("/api/templates").json())] == ["Designer's"]


def test_a_saved_design_does_not_carry_the_invitations_name(ws, tmp_path):
    project = _design(ws)
    project.name = "Patel wedding"
    pack = save_template(project, tmp_path / "lib" / "design", name="Red and gold")
    made = new_from_template(pack, tmp_path / "new" / "copy")
    assert load_project(made).name is None
    named = new_from_template(pack, tmp_path / "new" / "named", name="Shah wedding")
    assert load_project(named).name == "Shah wedding"


# ---------------------------------------------------------------- the ready-made designs
GUESTS = ["Priya Sharma", "ليلى الحسيني", "黄静", "Dr. Alexander Montgomery-Fitzgerald", "अमित गुप्ता", "Ана Петрова"]


def test_the_ready_made_designs_come_with_inviteKit_in_their_order():
    from invitekit.templates import READY_MADE, read_preview, ready_made

    found = ready_made()
    assert [t.path.stem for t in found] == list(READY_MADE)
    for t in found:
        assert t.ready_made and t.name and t.description and t.columns == ["Name"]
        assert read_preview(t.path).startswith(b"\x89PNG")


@pytest.mark.parametrize("slug", ["wedding-classic", "wedding-modern", "birthday", "celebration"])
def test_a_ready_made_design_makes_cards_for_guests_in_any_script(slug, tmp_path):
    import openpyxl
    import pymupdf

    from invitekit import Engine, build
    from invitekit.templates import DESIGNS_DIR

    project_file = new_from_template(DESIGNS_DIR / f"{slug}.invitekit", tmp_path / "inv", name="Ours")
    project = load_project(project_file)
    sheet = project.resolve(project.data.file)
    book = openpyxl.load_workbook(sheet)
    for name in GUESTS:
        book.active.append([name])
    book.save(sheet)
    project = load_project(project_file)
    with Engine(project) as engine:
        report = engine.check()
        assert report.errors == []
        # the only warning a design may give: a very long name made a little smaller
        assert all(p.field == "guest" and "made smaller" in p.message for p in report.warnings), report.warnings
        result = build(project, engine=engine)
    assert result.ok and len(result.files) == len(GUESTS)
    page = pymupdf.open(result.files[0])[0]
    assert "Priya Sharma" in page.get_text()
    assert page.rect.width == pytest.approx(419.5, abs=1) and page.rect.height == pytest.approx(595.3, abs=1)  # A5


def test_the_editor_lists_ready_made_designs_after_yours_and_keeps_them(ws):
    from fastapi.testclient import TestClient

    from invitekit.ui import create_app

    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        listed = c.get("/api/templates").json()["templates"]
        ready = [t for t in listed if t["ready_made"]]
        assert [t["file"] for t in ready] == ["ready:wedding-classic.invitekit", "ready:wedding-modern.invitekit",
                                              "ready:birthday.invitekit", "ready:celebration.invitekit"]
        first = ready[0]["file"]
        assert c.get("/api/templates/preview", params={"file": first}).content.startswith(b"\x89PNG")
        assert c.get("/api/templates/download", params={"file": first}).content[:2] == b"PK"
        assert c.get("/api/templates/preview", params={"file": "ready:../templates.py"}).status_code == 404
        removed = c.post("/api/templates/remove", json={"file": first})
        assert removed.status_code == 400 and "cannot be removed" in removed.json()["errors"][0]
        st = c.post("/api/templates/use", json={"file": first, "name": "Anaya and Rohan"}).json()
        assert st["path"] == "projects/Anaya-and-Rohan/project.yaml" and st["columns"] == ["Name"]
        assert c.get("/api/templates/preview", params={"file": first}).status_code == 200  # still there
