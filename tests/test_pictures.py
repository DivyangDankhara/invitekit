"""Cards as pictures: made from each guest's PDF, saved next to the PDFs, and sent on WhatsApp."""

import os
import threading
import time
from pathlib import Path

import pymupdf
import pytest

from invitekit import build
from invitekit.engine import load_table
from invitekit.pictures import LONG_SIDE, card_pictures, picture_names, write_pictures
from invitekit.whatsapp import SendControl, SendState, WhatsAppWeb, plan_sends, run_sending
from test_whatsapp import FAKE_WPP, TWO_GUESTS, FakeWhatsApp, _browser, write_guests


def test_pictures_are_named_after_the_pdf():
    assert picture_names(Path("out/Asha Patel.pdf"), 1) == ["Asha Patel.jpg"]
    assert picture_names(Path("Asha.pdf"), 2) == ["Asha (page 1).jpg", "Asha (page 2).jpg"]


def test_each_page_becomes_a_sharp_jpg(ws):
    write_guests(ws, TWO_GUESTS)
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30], size: 20}]
        output: {filename: "{Name}.pdf"}
    """)
    result = build(project)
    pictures = card_pictures(result.files[0])
    assert [n for n, _ in pictures] == ["Asha (page 1).jpg", "Asha (page 2).jpg"]  # the test card has 2 pages
    for _, data in pictures:
        assert data[:3] == b"\xff\xd8\xff"  # a JPG
        pix = pymupdf.Pixmap(data)
        assert max(pix.width, pix.height) == LONG_SIDE


def test_pictures_are_saved_with_the_cards_when_asked_and_kept_until_the_card_changes(ws):
    write_guests(ws, TWO_GUESTS)
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "{Name}.pdf", pictures: true}
    """)
    result = build(project)
    folder = ws.root / "output" / "pictures"
    assert sorted(p.name for p in folder.iterdir()) == [
        "Asha (page 1).jpg", "Asha (page 2).jpg", "Bharat (page 1).jpg", "Bharat (page 2).jpg"]
    assert result.pictures and all(p.parent == folder for p in result.pictures)
    first = folder / "Asha (page 1).jpg"
    first.write_bytes(b"kept")  # newer than the PDF: left alone
    write_pictures(result.files[0], folder)
    assert first.read_bytes() == b"kept"
    os.utime(result.files[0], (time.time() + 5, time.time() + 5))  # the card was made again
    write_pictures(result.files[0], folder)
    assert first.read_bytes()[:3] == b"\xff\xd8\xff"


def test_without_the_setting_no_pictures_are_saved(ws):
    write_guests(ws, TWO_GUESTS)
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "{Name}.pdf"}
    """)
    assert build(project).pictures == [] and not (ws.root / "output" / "pictures").exists()


def picture_project(ws):
    write_guests(ws, TWO_GUESTS)
    return ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "{Name}.pdf"}
        whatsapp: {message: "નમસ્તે {Name}\\nPlease come to {City}", send_as: picture}
    """)


def test_the_plan_says_how_each_card_goes(ws):
    project = picture_project(ws)
    build(project)
    assert {i.send_as for i in plan_sends(project, load_table(project))} == {"picture"}


def test_direct_sending_sends_each_page_as_a_picture_with_the_message_on_the_first(ws, tmp_path):
    fake = FakeWhatsApp(mode="none")
    try:
        project = picture_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=FAKE_WPP, wa_js_sha256=None)
        state, control = SendState(), SendControl()

        def person():
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and not state.finished:
                if state.phase == "confirm" and state.current:
                    control.confirm(state.current["row"])
                time.sleep(0.05)

        threading.Thread(target=person, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert state.error is None, state.error
        assert [r["status"] for r in state.results] == ["sent", "sent"]
        asha = [s for s in fake.sent if s["phone"] == "919876543210"]
        assert [s["file"] for s in asha] == ["Asha (page 1).jpg", "Asha (page 2).jpg"]
        assert {(s["type"], s["mimetype"]) for s in asha} == {("image", "image/jpeg")}
        assert asha[0]["caption"] == "નમસ્તે Asha\nPlease come to Surat" and asha[1]["caption"] == ""
    finally:
        fake.close()


@pytest.mark.parametrize("mode", ["classic", "chooser", "paste", "drop"])
def test_the_page_way_attaches_the_pictures(ws, tmp_path, mode):
    fake = FakeWhatsApp(gated=True, mode=mode)
    try:
        project = picture_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=None)  # the page way
        state, control = SendState(), SendControl()

        def person():  # presses Send when InviteKit says it is that guest's turn
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline and not state.finished:
                if state.phase == "your_turn" and state.current:
                    fake.allowed.add(f"{Path(state.current['file']).stem} (page 1).jpg")
                time.sleep(0.05)

        threading.Thread(target=person, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert state.error is None, state.error
        bharat = [s for s in fake.sent if s["file"].startswith("Bharat")]
        assert [s["file"] for s in bharat] == ["Bharat (page 1).jpg", "Bharat (page 2).jpg"]
        assert {s["type"] for s in bharat} == {"image/jpeg"}
        assert bharat[0]["caption"].replace("\r", "") == "નમસ્તે Bharat\nPlease come to Rajkot"
        assert (ws.root / "output" / "pictures" / "Bharat (page 2).jpg").is_file()  # the page is given files
    finally:
        fake.close()
