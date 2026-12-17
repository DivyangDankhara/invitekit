"""Sending on WhatsApp: numbers, planning, the log, the API, and the browser flow (against a stand-in page)."""

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from invitekit import build
from invitekit.engine import load_table
from invitekit.ui import create_app
from invitekit.whatsapp import (
    AUTO_DETAIL, AUTO_PAUSE, CALM_PAUSE, DAILY_MAX, SendControl, SendState, WhatsAppWeb, append_log, normalize_phone, plan_sends, read_phone, read_log, read_log_records, run_sending, sent_today,
    summarize,
)

GUESTS = [
    ["Name", "Phone", "City"],
    ["Asha", "98765 43210", "Surat"],
    ["Bharat", "+44 7700 900123", "London"],
    ["Chirag", "+1 0000000000", "Rajkot"],  # the stand-in page says this number is not on WhatsApp
    ["Dipa", "", "Vadodara"],
    ["Esha", "12", "Anand"],
    ["Farhan", "+91 98765-43210", "Surat"],
]


@pytest.mark.parametrize("raw, expected", [
    ("98765 43210", "919876543210"),
    ("098765 43210", "919876543210"),
    ("+91 98765-43210", "919876543210"),
    ("919876543210", "919876543210"),
    ("+44 7700 900123", "447700900123"),
    ("0044 7700 900123", "447700900123"),
    ("12", None),
    ("", None),
    ("call me", None),
    ("૯૮૭૬૫ ૪૩૨૧૦", "919876543210"),  # typed on a Gujarati keyboard
    ("९८७६५ ४३२१०", "919876543210"),  # typed on a Hindi keyboard
    ("9876543210.0", "919876543210"),  # a whole number written as a decimal by a spreadsheet
    ("9.88E+09", None),  # shortened by Excel: the last digits are gone
    ("98765432101", None),  # one digit too many: not a number abroad
    ("98765 4321", None),  # one digit short
    ("447700900123", None),  # abroad, but without + it cannot be told from a typo
    ("98765 43210 / 98250 11111", None),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw, "91") == expected


def test_read_phone_says_why():
    assert read_phone("9.88E+09")[1] == "‘9.88E+09’ was shortened by Excel and its last digits are lost: type the whole number again"
    assert read_phone("98765 4321")[1] == "‘98765 4321’ has 9 digits; a number in India has 10"
    assert read_phone("98765432101")[1].startswith("‘98765432101’ has 11 digits")
    assert read_phone("98765 43210 / 98250 11111")[1].endswith("holds more than one number: keep the WhatsApp number only")
    assert read_phone("7700 900123", "44") == ("447700900123", None)  # other countries: any length WhatsApp takes


def write_guests(ws, rows=GUESTS):
    with (ws.root / "guests.csv").open("w", newline="", encoding="utf-8") as fh:
        import csv

        csv.writer(fh).writerows(rows)


def wa_project(ws, extra=""):
    write_guests(ws)
    return ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "{Name}.pdf"}
        whatsapp:
          phone: "{Phone}"
          message: "નમસ્તે {Name}\\nPlease come to {City}"
    """ + extra)


def test_plan_before_and_after_making_the_pdfs(ws):
    project = wa_project(ws)
    table = load_table(project)
    items = plan_sends(project, table)
    assert all(i.problem == "no card made yet" for i in items if i.phone)

    build(project)
    items = {i.name: i for i in plan_sends(project, table)}
    assert items["Asha"].status == "ready" and items["Asha"].phone == "919876543210"
    assert items["Asha"].file.name == "Asha.pdf" and items["Asha"].message == "નમસ્તે Asha\nPlease come to Surat"
    assert items["Dipa"].problem == "no phone number"
    assert "does not look like a phone number" in items["Esha"].problem
    assert items["Farhan"].note == "same number as Asha (row 2)"
    assert summarize(list(items.values())) == {"ready": 4, "sent": 0, "problem": 2, "total": 6}


def test_missing_phone_column_is_explained(ws):
    project = wa_project(ws)
    project.whatsapp.phone = "{Mobile}"
    items = plan_sends(project, load_table(project))
    assert "no column Mobile" in items[0].problem and items[0].fix == "column"


def test_plan_says_where_each_problem_is_fixed_and_how_sending_went(ws):
    import datetime as dt

    project = wa_project(ws)
    table = load_table(project)
    fixes = {i.name: i.fix for i in plan_sends(project, table)}
    assert fixes == {"Asha": "make", "Bharat": "make", "Chirag": "make", "Dipa": "number", "Esha": "number", "Farhan": "make"}

    build(project)
    out = project.resolve(project.output.folder)
    items = {i.name: i for i in plan_sends(project, table)}
    assert items["Asha"].fix is None and items["Asha"].last is None
    append_log(out, items["Asha"], "sent")
    append_log(out, items["Bharat"], "skipped")
    append_log(out, items["Chirag"], "not_on_whatsapp")
    items = {i.name: i for i in plan_sends(project, table)}
    assert items["Asha"].status == "sent" and items["Asha"].last == "sent"
    assert items["Asha"].last_time.startswith(dt.date.today().isoformat())
    assert items["Bharat"].status == "ready" and items["Bharat"].last == "skipped"
    assert items["Chirag"].status == "ready" and items["Chirag"].last == "not_on_whatsapp"
    # same number as Asha, but another guest: not counted as sent
    assert items["Farhan"].status == "ready" and items["Farhan"].last is None

    # the card shows only the name: a new city keeps the card, a new name needs it made again
    write_guests(ws, GUESTS[:2] + [["Bharat", "+44 7700 900123", "Leeds"]] + GUESTS[3:])
    items = {i.name: i for i in plan_sends(project, load_table(project))}
    assert items["Bharat"].fix is None and items["Bharat"].status == "ready"
    write_guests(ws, GUESTS[:2] + [["Bharat Shah", "+44 7700 900123", "London"]] + GUESTS[3:])
    items = {i.name: i for i in plan_sends(project, load_table(project))}
    assert items["Bharat Shah"].fix == "remake" and items["Bharat Shah"].status == "problem"


def test_partial_build_keeps_the_other_rows_in_the_list(ws):
    project = wa_project(ws)
    build(project)
    build(project, rows="2")  # rebuild only Asha
    files = {i.name: i.file for i in plan_sends(project, load_table(project))}
    assert files["Asha"].name == "Asha.pdf" and files["Bharat"].name == "Bharat.pdf"


# ---------------------------------------------------------------- the browser flow, on a stand-in page
class FakeWhatsApp:
    """A local stand-in for WhatsApp Web.

    The "person" in front of it presses Send either after ``autosend_ms`` (for demos), or, when
    ``gated``, only once the test calls ``allow(file)``: a test does that when InviteKit says it is
    that guest's turn, exactly as a real person would. Numbers in ``manual`` never get Send pressed.
    """

    def __init__(self, autosend_ms=0, manual=(), gated=False, mode="classic"):
        page = (Path(__file__).with_name("fake_whatsapp.html").read_text(encoding="utf-8")
                .replace("__AUTOSEND_MS__", str(autosend_ms)).replace("__MANUAL__", json.dumps(list(manual)))
                .replace("__GATED__", "true" if gated else "false").replace("__MODE__", mode))
        self.sent = []
        self.config = None
        self.allowed: set[str] = set()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/may-send"):
                    from urllib.parse import parse_qs, urlparse

                    wanted = parse_qs(urlparse(self.path).query).get("file", [""])[0]
                    body = (b"yes" if wanted in fake.allowed else b"no")
                    ctype = "text/plain"
                else:
                    body = page.encode("utf-8")
                    ctype = "text/html; charset=utf-8"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path.startswith("/config"):
                    fake.config = body  # the settings InviteKit gave WA-JS (from the stand-in WA-JS)
                else:
                    fake.sent.append(body)
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


def _browser():
    found = os.environ.get("INVITEKIT_BROWSER") or next(
        (str(p) for p in sorted(Path("/opt/pw-browsers").glob("chromium-*/chrome-linux*/chrome"))), None)
    return found


@pytest.fixture
def fake():
    f = FakeWhatsApp(manual=["447700900123"], gated=True)
    yield f
    f.close()


def test_sending_flow_with_a_person_pressing_send(ws, fake, tmp_path):
    project = wa_project(ws)
    build(project)
    items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
    session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                          headless=True, wa_js=None)  # the page way
    state, control = SendState(), SendControl()

    # The person: when InviteKit says it is a guest's turn, press Send (Bharat: skip him instead).
    # Waiting for "your turn" is what a real person does, so typing speed cannot race the click.
    def person():
        skipped = set()
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline and not state.finished:
            current = state.current
            if state.phase == "your_turn" and current:
                if current["name"] == "Bharat":
                    if "Bharat" not in skipped:
                        skipped.add("Bharat")
                        control.skip(current["row"])
                else:
                    fake.allowed.add(current["file"])
            time.sleep(0.05)

    threading.Thread(target=person, daemon=True).start()
    run_sending(items, project.resolve("output"), session, state, control)
    if state.error and "No browser could be opened" in state.error:
        pytest.skip("no browser available for the stand-in WhatsApp test")

    assert state.error is None, state.error
    results = {r["name"]: r["status"] for r in state.results}
    assert results == {"Asha": "sent", "Bharat": "skipped", "Chirag": "not_on_whatsapp", "Farhan": "sent"}
    sent = {s["file"]: s for s in fake.sent}
    assert set(sent) == {"Asha.pdf", "Farhan.pdf"}
    assert sent["Asha.pdf"]["caption"].replace("\r", "") == "નમસ્તે Asha\nPlease come to Surat"
    assert sent["Asha.pdf"]["size"] == (ws.root / "output" / "Asha.pdf").stat().st_size
    assert read_log(ws.root / "output") == {2: "sent", 3: "skipped", 4: "not_on_whatsapp", 7: "sent"}

    # next time, the people already sent are not offered again
    again = {i.name: i.status for i in plan_sends(project, load_table(project))}
    assert again["Asha"] == "sent" and again["Bharat"] == "ready"


def test_stop_leaves_the_rest_for_later(ws, tmp_path):
    fake = FakeWhatsApp(autosend_ms=0)  # nobody presses Send
    try:
        project = wa_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "p", browser_path=_browser(),
                              headless=True, wa_js=None)
        state, control = SendState(), SendControl()

        def stop_when_waiting():
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline and not state.finished:
                if state.phase == "your_turn":
                    control.stop()
                    return
                time.sleep(0.1)

        threading.Thread(target=stop_when_waiting, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert state.error is None and state.results == [] and fake.sent == []
        assert read_log(ws.root / "output") == {}
    finally:
        fake.close()


TWO_GUESTS = [["Name", "Phone", "City"], ["Asha", "98765 43210", "Surat"], ["Bharat", "98765 43211", "Rajkot"]]


def _run_with(fake, ws, tmp_path):
    write_guests(ws, TWO_GUESTS)
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "{Name}.pdf"}
        whatsapp: {message: "નમસ્તે {Name}\\nPlease come to {City}"}
    """)
    build(project)
    items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
    session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                          headless=True, wa_js=None)  # the page way
    state, control = SendState(), SendControl()

    def person():  # presses Send when InviteKit says it is that guest's turn
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and not state.finished:
            if state.phase == "your_turn" and state.current:
                fake.allowed.add(state.current["file"])
            time.sleep(0.05)

    threading.Thread(target=person, daemon=True).start()
    run_sending(items, project.resolve("output"), session, state, control)
    if state.error and "No browser could be opened" in state.error:
        pytest.skip("no browser available for the stand-in WhatsApp test")
    return state


@pytest.mark.parametrize("mode", ["classic", "chooser", "paste", "drop"])
def test_attaching_works_with_different_whatsapp_designs(ws, tmp_path, mode):
    fake = FakeWhatsApp(gated=True, mode=mode)
    try:
        state = _run_with(fake, ws, tmp_path)
        assert state.error is None, state.error
        sent = {s["file"]: s for s in fake.sent}
        assert set(sent) == {"Asha.pdf", "Bharat.pdf"}
        assert sent["Bharat.pdf"]["caption"].replace("\r", "") == "નમસ્તે Bharat\nPlease come to Rajkot"
        assert sent["Asha.pdf"]["size"] == (ws.root / "output" / "Asha.pdf").stat().st_size
    finally:
        fake.close()


def test_when_nothing_can_attach_it_stops_and_writes_a_report(ws, tmp_path):
    fake = FakeWhatsApp(gated=True, mode="none")
    try:
        state = _run_with(fake, ws, tmp_path)
        assert fake.sent == []
        assert "could not attach Asha's card" in state.error and "whatsapp-debug.txt" in state.error
        assert read_log(ws.root / "output") == {2: "failed"}  # stopped before Bharat
        report = (ws.root / "output" / "whatsapp-debug.txt").read_text(encoding="utf-8")
        assert "attach menu: no attach button found" in report and "footer_icons: ['emoji-panel', 'ptt']" in report
        for private in ("Asha", "Bharat", "98765", "નમસ્તે", "Surat"):
            assert private not in report  # no names, numbers or messages
    finally:
        fake.close()


# ---------------------------------------------------------------- the direct way (WA-JS)
FAKE_WPP = Path(__file__).with_name("fake_wpp.js")


def test_bundled_wa_js_is_the_reviewed_file():
    import hashlib

    from invitekit.whatsapp import WA_JS_PATH, WA_JS_SHA256

    assert hashlib.sha256(WA_JS_PATH.read_bytes()).hexdigest() == WA_JS_SHA256
    assert (WA_JS_PATH.parent / "LICENSE").read_text(encoding="utf-8").lstrip().startswith("Apache License")


def test_control_only_acts_on_the_guest_it_names():
    c = SendControl()
    c.confirm(2)
    assert not c.take_confirm(3) and c.take_confirm(2) and not c.take_confirm(2)  # a double click is used once
    c.skip(5)
    assert not c.take_skip(6) and c.take_skip(5)


def test_direct_sending_waits_for_send_in_invitekit(ws, tmp_path):
    fake = FakeWhatsApp(mode="none")  # the page offers no way to attach: the direct way does not need one
    try:
        project = wa_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=FAKE_WPP, wa_js_sha256=None)
        state, control = SendState(), SendControl()
        asked = []

        def person():  # answers when InviteKit asks: skip Bharat, send everyone else
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and not state.finished:
                current = state.current
                if state.phase == "confirm" and current and (not asked or asked[-1] != current["row"]):
                    asked.append(current["row"])
                    time.sleep(0.3)
                    assert fake.sent == [] or current["file"] not in {s["file"] for s in fake.sent}  # not sent before Send
                    if current["name"] == "Bharat":
                        control.skip(current["row"])
                    else:
                        control.confirm(current["row"])
                        control.confirm(current["row"])  # a double click must not send the next guest
                time.sleep(0.05)

        threading.Thread(target=person, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")

        assert state.error is None, state.error
        assert state.method == "direct"
        assert {r["name"]: r["status"] for r in state.results} == {
            "Asha": "sent", "Bharat": "skipped", "Chirag": "not_on_whatsapp", "Farhan": "sent"}
        assert asked == [2, 3, 7]  # asked for Asha, Bharat, Farhan; Chirag was checked out first
        sent = {s["file"]: s for s in fake.sent}
        assert set(sent) == {"Asha.pdf", "Farhan.pdf"}
        asha = sent["Asha.pdf"]
        assert asha["caption"] == "નમસ્તે Asha\nPlease come to Surat" and asha["phone"] == "919876543210"
        assert (asha["type"], asha["mimetype"], asha["opened"]) == ("document", "application/pdf", True)
        assert asha["size"] == (ws.root / "output" / "Asha.pdf").stat().st_size
        # the privacy settings were in place before WA-JS started
        assert fake.config["disableGoogleAnalytics"] is True and fake.config["linkPreviewApiServers"] == []
        assert fake.config["deviceName"] is False
    finally:
        fake.close()


def test_calm_batches_pause_between_cards_and_stop_for_a_break(ws, tmp_path):
    fake = FakeWhatsApp(mode="none")
    try:
        project = wa_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=FAKE_WPP, wa_js_sha256=None)
        state, control = SendState(), SendControl()
        phases = []

        def person():  # sends everyone it is asked about
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and not state.finished:
                if not phases or phases[-1] != state.phase:
                    phases.append(state.phase)
                if state.phase == "confirm" and state.current:
                    control.confirm(state.current["row"])
                time.sleep(0.02)

        threading.Thread(target=person, daemon=True).start()
        started = time.monotonic()
        run_sending(items, project.resolve("output"), session, state, control, batch=2, pause=(0.6, 0.6))
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")

        assert state.error is None, state.error
        assert [s["file"] for s in fake.sent] == ["Asha.pdf", "Bharat.pdf"]  # two cards, then a break
        assert state.batch_done and state.message == "2 cards sent: time for a break."
        assert phases.index("pause") > phases.index("confirm")  # waited after Asha's card
        assert time.monotonic() - started >= 0.6
        assert read_log(ws.root / "output") == {2: "sent", 3: "sent"}
        assert [i.name for i in plan_sends(project, load_table(project)) if i.status == "ready"] == ["Chirag", "Farhan"]
        assert sent_today(ws.root / "output") == 2
    finally:
        fake.close()


def test_falls_back_to_the_page_when_wa_js_cannot_be_used(ws, tmp_path):
    fake = FakeWhatsApp(gated=True, mode="classic")
    try:
        write_guests(ws, TWO_GUESTS)
        project = ws.project("""
            data: {file: guests.csv}
            fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
            output: {filename: "{Name}.pdf"}
        """)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        # a file that does not match the reviewed checksum is never loaded
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=FAKE_WPP, wa_js_sha256="0" * 64)
        state, control = SendState(), SendControl()

        def person():
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline and not state.finished:
                if state.phase == "your_turn" and state.current:
                    fake.allowed.add(state.current["file"])
                time.sleep(0.05)

        threading.Thread(target=person, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert state.error is None, state.error
        assert state.method == "page" and "has been changed" in state.why_page
        assert "WA-JS" not in state.note and "press Send" in state.note  # plain words for the person
        assert fake.config is None  # the stand-in WA-JS never ran
        assert {s["file"] for s in fake.sent} == {"Asha.pdf", "Bharat.pdf"}
    finally:
        fake.close()


def test_cli_send_says_when_there_is_nobody_to_send_to(ws):
    from typer.testing import CliRunner

    from invitekit.cli import app

    wa_project(ws)  # no PDFs made yet
    r = CliRunner().invoke(app, ["send", str(ws.root / "project.yaml")])
    assert r.exit_code == 1 and "Nobody to send to" in r.output and "Dipa: no phone number" in r.output


# ---------------------------------------------------------------- the editor's API
def test_api_plan_start_status_and_forget(ws, tmp_path, monkeypatch):
    project = wa_project(ws)
    monkeypatch.setenv("INVITEKIT_WHATSAPP_PROFILE", str(tmp_path / "profile"))
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        c.post("/api/open", json={"path": "project.yaml"})
        plan = c.get("/api/whatsapp").json()
        assert plan["counts"]["ready"] == 0 and plan["counts"]["problem"] == 6
        r = c.post("/api/whatsapp/start", json={})
        assert r.status_code == 400 and "Nobody to send to" in r.json()["errors"][0]

        build(project)
        plan = c.get("/api/whatsapp").json()
        assert plan["counts"]["ready"] == 4 and plan["batch"] == 25 and plan["sent_today"] == 0
        assert plan["items"][0]["phone_pretty"] == "+91 98765 43210"
        assert c.post("/api/whatsapp/start", json={"batch": "lots"}).status_code == 400
        assert c.get("/api/whatsapp/status").json()["running"] is False

        (tmp_path / "profile").mkdir()
        assert c.post("/api/whatsapp/forget").json() == {"ok": True, "forgotten": True}
        assert not (tmp_path / "profile").exists()


def test_api_sends_only_the_guests_chosen_and_again_only_when_asked(ws, tmp_path, monkeypatch):
    import invitekit.ui.server as server_module

    project = wa_project(ws)
    build(project)
    out = project.resolve(project.output.folder)
    first = {i.name: i for i in plan_sends(project, load_table(project))}
    append_log(out, first["Asha"], "sent")

    started = []
    runs = []

    def fake_run(items, out_dir, session, state, control, **kw):
        started.append(([i.name for i in items], kw["batch"]))
        runs.append(kw)
        state.finished = True

    monkeypatch.setattr(server_module, "run_sending", fake_run)
    monkeypatch.setattr(server_module, "WhatsAppWeb", lambda **kw: None)
    monkeypatch.setenv("INVITEKIT_WHATSAPP_PROFILE", str(tmp_path / "profile"))
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))

    def wait_for(n):
        for _ in range(200):
            if len(started) >= n:
                return started[-1]
            time.sleep(0.01)
        raise AssertionError("sending did not start")

    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        c.post("/api/open", json={"path": "project.yaml"})
        plan = c.get("/api/whatsapp").json()
        rows = {i["name"]: i for i in plan["items"]}
        assert rows["Asha"]["status"] == "sent" and rows["Asha"]["last_time"] and rows["Dipa"]["fix"] == "number"
        assert plan["sent_today"] == 1

        # Asha was sent already: chosen alone, she is only sent again when asked
        r = c.post("/api/whatsapp/start", json={"rows": [rows["Asha"]["row"]]})
        assert r.status_code == 400
        r = c.post("/api/whatsapp/start", json={"rows": [rows["Asha"]["row"], rows["Chirag"]["row"]], "resend": True, "batch": 0})
        assert r.json() == {"ok": True, "count": 2, "auto": False}
        assert wait_for(1) == (["Asha", "Chirag"], 199)  # 0: as many as today allows (200 a day, 1 sent)
        assert runs[-1]["auto"] is False and runs[-1]["pause"] == CALM_PAUSE

        # chosen guests who cannot be sent (no number) are left out
        r = c.post("/api/whatsapp/start", json={"rows": [rows["Bharat"]["row"], rows["Dipa"]["row"]], "batch": 10})
        assert r.json()["count"] == 1 and wait_for(2) == (["Bharat"], 10)

        # sending automatically: chosen in the editor, with the longer pause after each card
        r = c.post("/api/whatsapp/start", json={"rows": [rows["Bharat"]["row"]], "batch": 25, "auto": True})
        assert r.json() == {"ok": True, "count": 1, "auto": True}
        assert wait_for(3) == (["Bharat"], 25) and runs[-1]["auto"] is True and runs[-1]["pause"] == AUTO_PAUSE


def test_a_corrected_card_is_offered_again_and_an_old_card_is_not_forgotten(ws):
    project = wa_project(ws)
    build(project)
    table = load_table(project)
    out = project.resolve(project.output.folder)
    asha = next(i for i in plan_sends(project, table) if i.name == "Asha")
    append_log(out, asha, "sent")
    assert next(i for i in plan_sends(project, table) if i.name == "Asha").status == "sent"

    # her name was written wrong: it is corrected in the guest list
    write_guests(ws, [GUESTS[0]] + [["Ashaben", r[1], r[2]] if r[0] == "Asha" else r for r in GUESTS[1:]])
    table = load_table(project)
    before = next(i for i in plan_sends(project, table) if i.phone == "919876543210" and i.row == 2)
    assert before.status == "problem" and before.fix == "remake" and before.last == "sent"  # the page says she got one

    build(project)
    after = next(i for i in plan_sends(project, load_table(project)) if i.row == 2)
    assert after.status == "ready" and after.last == "changed"  # the new card is offered, ticked by default


def test_an_old_send_log_gets_the_card_column(ws):
    out = ws.root / "output"
    out.mkdir()
    (out / "whatsapp-log.csv").write_text(
        "time,row,name,phone,file,status,detail\n2026-01-01T10:00:00,2,Asha,+91 98765 43210,Asha.pdf,sent,\n", encoding="utf-8")
    project = wa_project(ws)
    item = plan_sends(project, load_table(project))[1]
    item.card = "abc123"
    append_log(out, item, "skipped")
    lines = (out / "whatsapp-log.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "time,row,name,phone,file,status,detail,card"
    assert lines[1].endswith(",sent,,") and lines[2].endswith(",skipped,,abc123")
    assert read_log(out) == {2: "sent", item.row: "skipped"}


@pytest.mark.parametrize("digits, shown", [
    ("919876543210", "+91 98765 43210"),
    ("14155550100", "+1 4155550100"),
    ("971501234567", "+971 501234567"),  # a three-digit country code
    ("447700900123", "+44 7700900123"),
    ("79161234567", "+7 9161234567"),
    ("880171234567", "+880 171234567"),
])
def test_numbers_are_shown_with_their_whole_country_code(digits, shown):
    from invitekit.whatsapp import pretty_phone
    assert pretty_phone(digits) == shown


def test_a_guest_logged_with_the_old_way_of_writing_the_number_still_counts_as_sent(ws):
    """Numbers with a three-digit country code used to be logged as "+97 1501234567"."""
    write_guests(ws, [["Name", "Phone", "City"], ["Layla", "+971 50 123 4567", "Dubai"]])
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "{Name}.pdf"}
        whatsapp: {phone: "{Phone}"}
    """)
    build(project)
    out = project.resolve(project.output.folder)
    (out / "whatsapp-log.csv").write_text(
        "time,row,name,phone,file,status,detail\n2026-11-01T10:00:00,2,Layla,+97 1501234567,Layla.pdf,sent,\n",
        encoding="utf-8")
    item = plan_sends(project, load_table(project))[0]
    assert item.phone == "971501234567" and item.status == "sent"


def test_the_editor_offers_batches_up_to_the_daily_most_and_stops_there(ws, tmp_path, monkeypatch):
    import invitekit.ui.server as server_module

    project = wa_project(ws)
    build(project)
    out = project.resolve(project.output.folder)
    items = {i.name: i for i in plan_sends(project, load_table(project))}
    monkeypatch.setattr(server_module, "run_sending", lambda *a, **kw: None)
    monkeypatch.setattr(server_module, "WhatsAppWeb", lambda **kw: None)
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = "t"
        c.post("/api/open", json={"path": "project.yaml"})
        plan = c.get("/api/whatsapp").json()
        assert plan["batch_sizes"] == [10, 25, 50, 100, 200] and plan["daily_max"] == DAILY_MAX == 200
        assert plan["room_today"] == 200 and plan["auto_pause"] == [10.0, 20.0]
        for _ in range(DAILY_MAX):
            append_log(out, items["Farhan"], "sent")
        assert c.get("/api/whatsapp").json()["room_today"] == 0
        r = c.post("/api/whatsapp/start", json={"rows": [items["Asha"].row], "batch": 10})
        assert r.status_code == 400 and "200 cards were sent today" in r.json()["errors"][0]


def test_automatic_sending_needs_no_press_and_waits_after_each_card(ws, tmp_path):
    fake = FakeWhatsApp(mode="none")
    try:
        project = wa_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=FAKE_WPP, wa_js_sha256=None)
        state, control = SendState(), SendControl()
        pauses = []

        def watch():  # nobody presses anything; note each pause between cards
            while not state.finished:
                if state.phase == "pause" and (not pauses or pauses[-1] != state.counts["sent"]):
                    pauses.append(state.counts["sent"])
                    assert "Sending automatically" in state.message
                time.sleep(0.05)

        threading.Thread(target=watch, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control, pause=(0.4, 0.4), auto=True)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert state.error is None, state.error
        assert state.auto and {r["name"]: r["status"] for r in state.results} == {
            "Asha": "sent", "Bharat": "sent", "Chirag": "not_on_whatsapp", "Farhan": "sent"}
        assert {s["file"] for s in fake.sent} == {"Asha.pdf", "Bharat.pdf", "Farhan.pdf"}
        assert pauses == [1, 2]  # after Asha and after Bharat; none after the last card
        log = read_log_records(project.resolve("output"))
        assert {r["name"]: r["detail"] for r in log if r["status"] == "sent"} == {
            "Asha": AUTO_DETAIL, "Bharat": AUTO_DETAIL, "Farhan": AUTO_DETAIL}
    finally:
        fake.close()


@pytest.mark.parametrize("mode", ["classic", "drop"])
def test_automatic_sending_presses_send_on_the_page(ws, tmp_path, mode):
    fake = FakeWhatsApp(gated=True, mode=mode)  # gated, and nobody allows: only InviteKit's press sends
    try:
        write_guests(ws, TWO_GUESTS)
        project = ws.project("""
            data: {file: guests.csv}
            fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
            output: {filename: "{Name}.pdf"}
            whatsapp: {message: "Hello {Name}"}
        """)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=None)
        state, control = SendState(), SendControl()
        run_sending(items, project.resolve("output"), session, state, control, pause=(0.2, 0.2), auto=True)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert state.error is None, state.error
        assert [s["file"] for s in fake.sent] == ["Asha.pdf", "Bharat.pdf"]
        assert fake.sent[1]["caption"].replace("\r", "") == "Hello Bharat"
        assert [r["detail"] for r in state.results] == [AUTO_DETAIL, AUTO_DETAIL]
    finally:
        fake.close()


def test_stop_ends_automatic_sending_during_the_pause(ws, tmp_path):
    fake = FakeWhatsApp(mode="none")
    try:
        project = wa_project(ws)
        build(project)
        items = [i for i in plan_sends(project, load_table(project)) if i.status == "ready"]
        session = WhatsAppWeb(web_url=fake.url, profile_dir=tmp_path / "profile", browser_path=_browser(),
                              headless=True, wa_js=FAKE_WPP, wa_js_sha256=None)
        state, control = SendState(), SendControl()

        def stop_in_first_pause():
            while not state.finished:
                if state.phase == "pause":
                    control.stop()
                    return
                time.sleep(0.05)

        threading.Thread(target=stop_in_first_pause, daemon=True).start()
        run_sending(items, project.resolve("output"), session, state, control, pause=(30, 30), auto=True)
        if state.error and "No browser could be opened" in state.error:
            pytest.skip("no browser available for the stand-in WhatsApp test")
        assert [s["file"] for s in fake.sent] == ["Asha.pdf"] and state.counts["sent"] == 1
    finally:
        fake.close()
