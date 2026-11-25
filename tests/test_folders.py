"""Choosing where the cards are saved: looking through folders, making one, moving the cards there."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import write_csv
from invitekit import build, load_project
from invitekit.build import card_state_rows
from invitekit.engine import load_table
from invitekit.folders import FolderError, change_output_folder, list_folder, make_folder
from invitekit.templates import new_from_template, save_template
from invitekit.ui import create_app
from invitekit.whatsapp import append_log, plan_sends

PROJECT = """
    data: {file: guests.csv}
    fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
    output: {filename: "{Name}.pdf", combined: all-invitations.pdf}
    whatsapp: {phone: "{Phone}"}
"""


def _made_and_sent(ws):
    write_csv(ws.root / "guests.csv", [["Name", "Phone", "City"], ["Asha", "98765 43210", "Surat"],
                                       ["Bharat", "98765 43211", "Rajkot"]])
    project = ws.project(PROJECT)
    build(project)
    out = project.resolve(project.output.folder)
    asha = plan_sends(project, load_table(project))[0]
    append_log(out, asha, "sent")
    return project, out


def _states(project):
    return sorted(card_state_rows(project, load_table(project)).values())


def _statuses(project):
    return {i.name: i.status for i in plan_sends(project, load_table(project))}


def test_listing_shows_folders_not_hidden_ones_and_counts_pdfs(tmp_path):
    for name in ["b", "A", ".hidden", "$Recycle.Bin", "__pycache__"]:
        (tmp_path / name).mkdir()
    (tmp_path / "card.pdf").write_bytes(b"%PDF")
    (tmp_path / "notes.txt").write_text("x")
    got = list_folder(tmp_path)
    assert [f["name"] for f in got["folders"]] == ["A", "b"]
    assert got["pdfs"] == 1 and got["used"] is False and got["path"] == str(tmp_path.resolve())
    assert got["crumbs"][-1] == {"name": tmp_path.name, "path": str(tmp_path.resolve())}
    assert got["parent"] == str(tmp_path.resolve().parent)
    with pytest.raises(FolderError, match="not there"):
        list_folder(tmp_path / "gone")
    with pytest.raises(FolderError, match="on this computer"):
        list_folder("relative/folder")


def test_making_a_folder(tmp_path):
    made = make_folder(tmp_path, "  Patel cards ")
    assert made == tmp_path.resolve() / "Patel cards" and made.is_dir()
    with pytest.raises(FolderError, match="already a folder"):
        make_folder(tmp_path, "Patel cards")
    for bad in ["", "a/b", "what?", "..", "x" * 200]:
        with pytest.raises(FolderError):
            make_folder(tmp_path, bad)


def test_cards_and_records_move_to_the_chosen_folder(ws, tmp_path_factory):
    project, old = _made_and_sent(ws)
    target = tmp_path_factory.mktemp("elsewhere") / "Wedding cards"  # made when chosen
    result = change_output_folder(project, target)
    assert result == {"folder": str(target.resolve()), "path": str(target.resolve()), "moved": 2}
    assert sorted(p.name for p in target.iterdir()) == ["Asha.pdf", "Bharat.pdf", "all-invitations.pdf",
                                                         "invitations.csv", "whatsapp-log.csv"]
    assert not any(old.iterdir())
    # the cards are still made, and Asha is still sent: nobody gets theirs twice
    assert _states(project) == ["made", "made"]
    assert _statuses(project) == {"Asha": "sent", "Bharat": "ready"}


def test_a_folder_inside_the_invitation_is_kept_relative(ws):
    project, _ = _made_and_sent(ws)
    result = change_output_folder(project, ws.root / "cards" / "final")
    assert result["folder"] == "cards/final" and project.output.folder == "cards/final"
    assert (ws.root / "cards" / "final" / "Asha.pdf").is_file()


def test_leaving_the_cards_behind_still_brings_the_send_record(ws, tmp_path_factory):
    project, old = _made_and_sent(ws)
    target = tmp_path_factory.mktemp("new")
    assert change_output_folder(project, target, move_cards=False)["moved"] == 0
    assert (old / "Asha.pdf").is_file() and (target / "whatsapp-log.csv").is_file()
    assert _states(project) == ["missing", "missing"]  # made again in the new folder
    build(project)
    assert _statuses(project) == {"Asha": "sent", "Bharat": "ready"}


def test_nothing_is_overwritten(ws, tmp_path_factory):
    project, old = _made_and_sent(ws)
    other = tmp_path_factory.mktemp("other")
    (other / "invitations.csv").write_text("row,file\n")
    with pytest.raises(FolderError, match="another invitation"):
        change_output_folder(project, other)
    clash = tmp_path_factory.mktemp("clash")
    (clash / "Bharat.pdf").write_bytes(b"someone else's")
    with pytest.raises(FolderError, match="already a file called Bharat.pdf"):
        change_output_folder(project, clash)
    assert (clash / "Bharat.pdf").read_bytes() == b"someone else's"
    assert (old / "Asha.pdf").is_file() and project.output.folder == "output"  # nothing changed


def test_a_saved_design_does_not_take_a_folder_on_this_computer(ws, tmp_path_factory):
    project, _ = _made_and_sent(ws)
    change_output_folder(project, tmp_path_factory.mktemp("abs"))
    pack = save_template(project, tmp_path_factory.mktemp("lib") / "design", name="Design")
    made = new_from_template(pack, tmp_path_factory.mktemp("new") / "copy")
    assert load_project(made).output.folder == "output"


def test_api_browse_make_and_choose_the_folder(ws, tmp_path_factory):
    project, _ = _made_and_sent(ws)
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    target_parent = tmp_path_factory.mktemp("pick")
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        st = c.post("/api/open", json={"path": "project.yaml"}).json()
        assert st["output_path"] == str((ws.root / "output").resolve())

        first = c.get("/api/folders").json()  # starts at the cards' folder
        assert first["path"] == st["output_path"] and first["pdfs"] == 3 and first["used"] is True
        assert first["current"] == {"path": st["output_path"], "made": 2}
        assert first["places"][0] == {"label": "This invitation", "path": str(ws.root.resolve())}
        assert c.get("/api/folders", params={"path": str(ws.root / "nope")}).status_code == 400

        made = c.post("/api/folders/new", json={"parent": str(target_parent), "name": "Cards"}).json()["path"]
        assert c.post("/api/folders/new", json={"parent": str(target_parent), "name": "Cards"}).status_code == 400

        r = c.post("/api/output-folder", json={"path": made, "move": True}).json()
        assert r["moved"] == 2 and r["path"] == made
        # saved at once, so the invitation finds its cards next time too
        assert load_project(ws.root / "project.yaml").output.folder == made
        review = c.get("/api/review").json()
        assert [g["state"] for g in review["guests"]] == ["made", "made"]
        assert c.post("/api/output-folder", json={"path": str(ws.root / "output")}).json()["folder"] == "output"
        assert c.post("/api/output-folder", json={"path": "not/absolute"}).status_code == 400
