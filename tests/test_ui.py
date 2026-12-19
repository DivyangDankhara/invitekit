"""The local editor's web API (what the browser UI calls)."""

import base64
import time

import pytest
from fastapi.testclient import TestClient

from conftest import make_template, write_png
from invitekit.ui import create_app

TOKEN = "test-token"


@pytest.fixture
def client(ws):
    ws.project("""
        data: {file: guests.csv}
        fields:
          - {id: name, text: "{Name}", box: [20, 40, 300, 30]}
        output: {filename: "{Name}.pdf"}
    """)
    app = create_app(ws.root, token=TOKEN, allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = TOKEN
        yield c


def opened(client):
    return client.post("/api/open", json={"path": "project.yaml"}).json()


def test_page_carries_token_and_api_needs_it(client):
    page = client.get("/")
    assert page.status_code == 200 and TOKEN in page.text
    assert client.get("/api/workspace", headers={"X-Invitekit-Token": "wrong"}).status_code == 403
    assert client.get(f"/api/workspace?token={TOKEN}", headers={"X-Invitekit-Token": ""}).status_code == 200


def test_only_answers_on_this_computer(ws):
    app = create_app(ws.root, token=TOKEN)  # default: 127.0.0.1 / localhost only
    with TestClient(app) as c:
        assert c.get("/", headers={"host": "evil.example"}).status_code == 403
        assert c.get("/", headers={"host": "127.0.0.1:8765"}).status_code == 200


def test_workspace_and_open(client):
    info = client.get("/api/workspace").json()
    assert [p["path"] for p in info["projects"]] == ["project.yaml"]
    st = opened(client)
    assert st["columns"] == ["Name", "City", "Family"]
    assert [r["number"] for r in st["rows"]] == [2, 3, 4]
    assert len(st["pages"]) == 2 and st["project"]["fields"][0]["id"] == "name"
    assert any(f["file"] == "NotoSansGujarati-Regular.ttf" for f in st["bundled_fonts"])
    assert client.get("/api/thumb?path=project.yaml").headers["content-type"] == "image/png"
    assert client.post("/api/open", json={"path": "../../etc/passwd"}).status_code == 400


def test_edit_preview_and_validation(client):
    st = opened(client)
    project = st["project"]
    project["fields"][0]["color"] = "maroon"
    project["fields"][0]["size"] = 18
    st = client.put("/api/project", json={"project": project}).json()
    assert st["dirty"] and st["project"]["fields"][0]["color"] == "#800000"

    res = client.post("/api/overlay", json={"page": 0, "row": 4, "dpi": 40}).json()
    assert base64.b64decode(res["png"]).startswith(b"\x89PNG") and res["problems"] == []
    assert client.get("/api/page?page=1&dpi=30").content.startswith(b"\x89PNG")

    project["fields"][0]["color"] = "not-a-colour"
    bad = client.put("/api/project", json={"project": project})
    assert bad.status_code == 422 and "not a colour" in bad.json()["errors"][0]


def test_overlay_reports_this_guests_problems(client):
    project = opened(client)["project"]
    project["fields"][0]["text"] = "{Name} lives in {City}"
    project["fields"][0]["if_empty"] = "error"  # "Show it as a problem" (by default a blank leaves the box off)
    client.put("/api/project", json={"project": project})
    res = client.post("/api/overlay", json={"page": 0, "row": 3, "dpi": 30}).json()  # Bharat: City blank
    assert res["problems"][0]["field"] == "name" and "blank" in res["problems"][0]["message"]
    check = client.post("/api/check").json()
    assert check["rows"] == 3 and [p["row"] for p in check["problems"]] == [3]


def test_save_keeps_a_backup(client, ws):
    project = opened(client)["project"]
    original = (ws.root / "project.yaml").read_text(encoding="utf-8")
    project["fields"][0]["size"] = 21
    client.put("/api/project", json={"project": project})
    assert client.post("/api/save").json()["ok"]
    assert "size: 21" in (ws.root / "project.yaml").read_text(encoding="utf-8")
    assert (ws.root / "project.yaml.bak").read_text(encoding="utf-8") == original
    assert client.get("/api/state").json()["dirty"] is False


def test_new_project_from_uploads(client, ws, tmp_path):
    card = make_template(tmp_path / "card.pdf", pages=1)
    with card.open("rb") as pdf, (ws.root / "guests.csv").open("rb") as csv:
        st = client.post("/api/new", data={"name": "Patel wedding"},
                         files={"template": ("card.pdf", pdf, "application/pdf"), "data": ("guests.csv", csv, "text/csv")}).json()
    folder = ws.root / "projects" / "Patel-wedding"
    assert (folder / "project.yaml").is_file() and (folder / "card.pdf").is_file()
    # the folder name is safe for the disk; the invitation keeps its name as typed
    assert st["name"] == "Patel wedding" and st["project"]["name"] == "Patel wedding"
    assert st["project"]["output"]["filename"] == "{Name}.pdf"
    listed = {p["path"]: p["name"] for p in client.get("/api/workspace").json()["projects"]}
    assert listed["projects/Patel-wedding/project.yaml"] == "Patel wedding"
    assert st["project"]["fonts"] == {"gujarati": "NotoSansGujarati-Regular.ttf"}
    assert st["project"]["defaults"].get("font") is None  # built-in fonts: a matching one for every script

    bad = client.post("/api/new", data={"name": "x"}, files={"template": ("card.txt", b"hello", "text/plain")})
    assert bad.status_code == 400 and not (ws.root / "projects" / "x").exists()


def test_upload_picture_and_use_it(client, ws, tmp_path):
    opened(client)
    png = write_png(tmp_path / "logo.png")
    with png.open("rb") as fh:
        path = client.post("/api/upload", data={"kind": "image"}, files={"file": ("logo.png", fh, "image/png")}).json()["path"]
    assert path == "images/logo.png" and (ws.root / path).is_file()
    project = client.get("/api/state").json()["project"]
    project["fields"].append({"id": "logo", "type": "image", "source": path, "box": [300, 200, 40, 40]})
    client.put("/api/project", json={"project": project})
    assert client.post("/api/overlay", json={"page": 0, "dpi": 30}).json()["problems"] == []
    assert client.post("/api/upload", data={"kind": "image"}, files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400


def test_build_job_and_downloads(client, ws):
    project = opened(client)["project"]
    project["output"]["zip"] = "all.zip"
    client.put("/api/project", json={"project": project})
    job = client.post("/api/build").json()["job"]
    for _ in range(100):
        status = client.get(f"/api/build/{job}").json()
        if status["finished"]:
            break
        time.sleep(0.05)
    assert status["ok"] and status["files"] == 3 and status["zip"] == "all.zip"
    assert client.get("/api/download?path=all.zip").content[:2] == b"PK"
    assert client.get("/api/download?path=../project.yaml").status_code == 404


def test_open_folder_failure_explains_where_the_files_are(client, ws, monkeypatch):
    from invitekit.ui import server

    opened(client)
    calls = []
    monkeypatch.setattr(server, "_reveal", lambda folder: calls.append(folder))
    assert client.post("/api/reveal").json() == {"ok": True} and calls[0].name == "output"

    def broken(folder):
        raise FileNotFoundError("xdg-open")

    monkeypatch.setattr(server, "_reveal", broken)
    r = client.post("/api/reveal")
    assert r.status_code == 500 and "You can find it here" in r.json()["errors"][0]


def test_fonts_are_served_for_the_ui(client):
    r = client.get("/fonts/HindVadodara-Regular.ttf")
    assert r.status_code == 200 and len(r.content) > 10000
    assert client.get("/fonts/../project.yaml").status_code == 404
    assert client.get("/fonts/nope.ttf").status_code == 404


def test_nothing_open_is_a_clear_error(client):
    r = client.get("/api/state")
    assert r.status_code == 409 and "No invitation is open" in r.json()["errors"][0]


def _wait(client, job):
    for _ in range(200):
        status = client.get(f"/api/build/{job}").json()
        if status["finished"]:
            return status
        time.sleep(0.05)
    raise AssertionError("the build did not finish")


def test_review_cards_and_making_only_what_changed(client, ws):
    import zipfile

    import pymupdf

    project = opened(client)["project"]
    project["output"].update(zip="all.zip", combined="all.pdf")
    client.put("/api/project", json={"project": project})
    review = client.get("/api/review").json()
    assert [(g["row"], g["name"], g["state"]) for g in review["guests"]] == [
        (2, "Asha", "missing"), (3, "Bharat", "missing"), (4, "મનોજભાઇ રોયલ", "missing")]
    assert review["pages"] == 2 and review["page"] == 0  # the page with the boxes
    png = client.get(f"/api/card?row=2&page=0&dpi=30&key={review['guests'][0]['key']}")
    assert png.content.startswith(b"\x89PNG") and "max-age" in png.headers["cache-control"]
    assert client.get("/api/card?row=99").status_code == 404

    assert _wait(client, client.post("/api/build").json()["job"])["files"] == 3
    assert client.post("/api/build", json={"only": "changed"}).status_code == 400  # all up to date

    g = client.get("/api/guests").json()
    g["rows"][1]["values"]["Name"] = "Bharat Shah"
    client.put("/api/guests", json={"version": g["version"], "columns": g["columns"], "rows": g["rows"]})
    review2 = client.get("/api/review").json()
    assert [x["state"] for x in review2["guests"]] == ["made", "stale", "made"]
    assert review2["guests"][1]["key"] != review["guests"][1]["key"]  # a changed card gets a new picture

    status = _wait(client, client.post("/api/build", json={"only": "changed"}).json()["job"])
    assert status["files"] == 1 and status["total"] == 1
    assert [x["state"] for x in client.get("/api/review").json()["guests"]] == ["made", "made", "made"]
    out = ws.root / "output"
    assert sorted(zipfile.ZipFile(out / "all.zip").namelist()) == ["Asha.pdf", "Bharat Shah.pdf", "મનોજભાઇ રોયલ.pdf"]
    assert pymupdf.open(out / "all.pdf").page_count == 3 * 2  # every guest's card, not only the new one


def test_the_invitations_own_fonts_are_served_for_the_font_list(ws):
    import shutil

    from invitekit.fonts import BUNDLED_FONTS_DIR

    (ws.root / "fonts").mkdir()
    shutil.copy(BUNDLED_FONTS_DIR / "HindVadodara-Regular.ttf", ws.root / "fonts" / "Mine.ttf")
    ws.project("""
        fonts: {mine: fonts/Mine.ttf}
        fields: [{text: "Hello", font: mine, box: [20, 20, 200, 30]}]
    """)
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        st = c.post("/api/open", json={"path": "project.yaml"}).json()
        mine = next(f for f in st["fonts"] if f["key"] == "mine")
        assert mine["url"] == "/api/font?key=mine"
        r = c.get(mine["url"])
        assert r.status_code == 200 and r.content == (ws.root / "fonts" / "Mine.ttf").read_bytes()
        assert c.get("/api/font", params={"key": "nope"}).status_code == 404
        del c.headers["X-Invitekit-Token"]
        assert c.get(mine["url"]).status_code == 403  # only for this page


def test_home_card_menu_rename_duplicate_and_remove(ws, tmp_path):
    from invitekit import build, load_project

    folder = ws.root / "projects" / "Patel-wedding"
    folder.mkdir(parents=True)
    make_template(folder / "card.pdf", pages=1)
    (folder / "project.yaml").write_text("template: card.pdf\nfields: [{text: Hello, box: [20, 20, 200, 30]}]\n", encoding="utf-8")
    build(load_project(folder / "project.yaml"))
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        path = "projects/Patel-wedding/project.yaml"
        assert c.post("/api/invitation/rename", json={"path": path, "name": "  Patel   wedding "}).json()["name"] == "Patel wedding"
        assert load_project(folder / "project.yaml").name == "Patel wedding"
        assert c.post("/api/invitation/rename", json={"path": path, "name": " "}).status_code == 400

        copy = c.post("/api/invitation/duplicate", json={"path": path}).json()
        assert copy["name"] == "Patel wedding (copy)" and copy["path"] == "projects/Patel-wedding-(copy)/project.yaml"
        copied = ws.root / "projects" / "Patel-wedding-(copy)"
        assert (copied / "card.pdf").is_file() and not (copied / "output").exists()  # the cards stay with the original
        assert load_project(copied / "project.yaml").name == "Patel wedding (copy)"

        moved = c.post("/api/invitation/remove", json={"path": copy["path"]}).json()["moved_to"]
        assert moved == "Removed invitations/Patel-wedding-(copy)" and not copied.exists()
        listed = [p["path"] for p in c.get("/api/workspace").json()["projects"]]
        assert path in listed and copy["path"] not in listed  # removed ones are not listed
        assert c.post("/api/invitation/rename", json={"path": "../x/project.yaml", "name": "x"}).status_code in (400, 404)


def test_pdf_preview_and_excel_sheets(ws, tmp_path):
    import openpyxl

    card = make_template(tmp_path / "card.pdf", pages=2, width=420, height=595)
    wb = openpyxl.Workbook()
    wb.active.title = "Bride side"
    wb.active.append(["Name"])
    wb.create_sheet("Groom side")
    wb.save(ws.root / "guests.xlsx")
    ws.project("data: {file: guests.xlsx, sheet: 1}\nfields: [{text: '{Name}', box: [20, 20, 200, 30]}]")
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        with card.open("rb") as fh:
            r = c.post("/api/pdf-preview", files={"file": ("card.pdf", fh, "application/pdf")}).json()
        assert r["pages"] == 2 and r["size"] == "148 × 210 mm" and base64.b64decode(r["png"]).startswith(b"\x89PNG")
        bad = c.post("/api/pdf-preview", files={"file": ("card.pdf", b"not a pdf", "application/pdf")})
        assert bad.status_code == 400 and "not a PDF" in bad.json()["errors"][0]
        c.post("/api/open", json={"path": "project.yaml"})
        assert c.get("/api/guests/sheets").json() == {"sheets": ["Bride side", "Groom side"]}


def test_a_new_invitation_measures_in_mm_and_names_cards_after_the_guest(client, ws, tmp_path):
    card = make_template(tmp_path / "card.pdf", pages=1)
    with card.open("rb") as pdf:
        st = client.post("/api/new", data={"name": "Rao wedding"}, files={"template": ("card.pdf", pdf, "application/pdf")}).json()
    assert st["project"]["units"] == "mm"  # what a ruler on the printed card shows
    assert st["project"]["output"]["filename"] == "{_n}.pdf"  # no guest list yet: numbers

    # the first guests arrive: the cards are named after them, so a guest does not receive "1.pdf"
    saved = client.put("/api/guests", json={"version": None, "columns": ["Name", "Phone"], "rows": [
        {"number": None, "values": {"Name": "Asha", "Phone": "98250 11111"}}]}).json()
    assert saved["created"] == "guests.xlsx"
    assert saved["state"]["project"]["output"]["filename"] == "{Name}.pdf"

    # a file name the person chose is left alone
    project = saved["state"]["project"]
    project["output"]["filename"] = "Rao - {Name}.pdf"
    client.put("/api/project", json={"project": project})
    g = client.get("/api/guests").json()
    again = client.put("/api/guests", json={"version": g["version"], "columns": g["columns"], "rows": g["rows"]}).json()
    assert again["state"]["project"]["output"]["filename"] == "Rao - {Name}.pdf"


def test_a_blank_value_problem_names_the_column_to_fill_in(client, ws):
    (ws.root / "guests.csv").write_text("Name,City\nAsha,Surat\n,Rajkot\n", encoding="utf-8")
    project = opened(client)["project"]
    project["fields"][0]["if_empty"] = "error"  # "Show it as a problem"
    client.put("/api/project", json={"project": project})
    problems = client.post("/api/check").json()["problems"]
    blank = [p for p in problems if p["column"] == "Name"]
    assert blank and all(p["row"] == 3 and p["level"] == "error" for p in blank)
    assert any("blank for this guest" in p["message"] and "guest list" in p["message"] for p in blank)
    assert not any("this row" in p["message"] or "output.filename" in p["message"] for p in problems)  # plain words


def test_a_change_while_a_card_waits_does_not_break_it(client):
    """A card picture asked for while the design is being changed is drawn from the new design;
    before, it could get the old one, already closed ("document closed")."""
    import threading

    from invitekit.ui import server

    opened(client)
    ws = client.app.state.workspace
    result = {}
    with server._pdf_lock:  # the design is being changed: the card request has to wait
        t = threading.Thread(target=lambda: result.update(r=client.get("/api/card?row=2&page=0&dpi=20")))
        t.start()
        time.sleep(0.3)
        ws._apply(ws.project)  # a new engine; the old one is closed
    t.join(10)
    assert result["r"].status_code == 200 and result["r"].headers["content-type"] == "image/png"


def test_a_missing_invitation_is_said_plainly(client):
    r = client.post("/api/open", json={"path": "projects/gone/project.yaml"})
    assert r.status_code == 404
    assert r.json()["errors"] == ["Its folder is not there any more: it may have been moved, renamed or removed."]


def test_problems_on_the_page_do_not_name_settings(client):
    opened(client)
    st = client.get("/api/state").json()
    st["project"]["output"]["filename"] = "{Nope}.pdf"
    client.put("/api/project", json={"project": st["project"]})
    messages = [p["message"] for p in client.post("/api/check").json()["problems"]]
    assert any(m.startswith("the file name for each card: column 'Nope' does not exist") for m in messages), messages
    assert not any("output.filename" in m for m in messages)
