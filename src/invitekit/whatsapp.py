"""Send each guest their invitation on WhatsApp Web; a person presses Send for every message.

InviteKit opens a browser window with WhatsApp Web (you scan the QR code once; the login is
kept in a profile folder on this computer). Then, guest by guest, it:

1. opens the chat for the guest's number,
2. attaches the guest's PDF and types the message as its caption,
3. waits until YOU press WhatsApp's Send button, records it, and moves to the next guest.

Nothing is sent without that click, and the automation is not disguised in any way.
WhatsApp changes its page from time to time: every element we rely on is listed in
SELECTORS, so a change needs a small fix there.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import logging
import math
import os
import random
import re
import shutil
import sys
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import placeholders
from .build import card_check, card_columns, read_made
from .data import DataTable
from .errors import InviteKitError
from .models import Project, TextField, WhatsAppSettings
from .pictures import FOLDER as PICTURES_FOLDER
from .pictures import card_pictures, write_pictures

log = logging.getLogger(__name__)

WEB_URL = "https://web.whatsapp.com"
SEND_LOG_NAME = "whatsapp-log.csv"
# Sending in calm batches: many cards in one go, above all to people who have not saved your
# number, is what WhatsApp most often treats as spam. The editor and `invitekit send` suggest a
# batch and wait a little between cards; both can be changed.
CALM_BATCH = 25  # cards per sitting
CALM_PAUSE = (6.0, 12.0)  # seconds between two cards (random in this range)
BATCH_SIZES = (10, 25, 50, 100, 200)  # what the editor offers
DAILY_MAX = 200  # cards in one day at most, however they are sent
# Automatic sending (off unless chosen): InviteKit presses Send itself. It waits 10 to 20 seconds after
# WhatsApp confirms each card was sent (a different time each card, so the pace is not machine-like).
AUTO_PAUSE = (10.0, 20.0)
AUTO_DETAIL = "sent automatically"  # in the log, for cards nobody pressed Send for

# WA-JS (vendor/wa_js, Apache-2.0) lets InviteKit use WhatsApp Web's own functions to check numbers and
# send documents, instead of clicking through the page. Only this exact, reviewed file is ever loaded.
WA_JS_PATH = Path(__file__).with_name("vendor") / "wa_js" / "wppconnect-wa.js"
WA_JS_SHA256 = "7083613c1b5da452b13952ab9a3ca2479a737e447f3348d5e801326f890c42db"
WA_JS_CONFIG = {
    "disableGoogleAnalytics": True,  # WA-JS otherwise reports usage to Google Analytics
    "linkPreviewApiServers": [],  # otherwise link previews come from third-party servers
    "deviceName": False,  # keep WhatsApp's own name for the linked device
    "poweredBy": None,
    "syncAllStatus": False,
}
NOT_ON_WHATSAPP = "WhatsApp says this number does not use WhatsApp; check the number"
FINAL_STATUSES = ("sent", "skipped", "not_on_whatsapp", "failed")

# Every part of WhatsApp Web we look for, most likely first. Icons (data-icon) are used rather
# than labels because labels change with the language WhatsApp is shown in.
SELECTORS: dict[str, list[str]] = {
    "logged_in": ["#pane-side", "[aria-label='Chat list']"],
    "compose": ["footer div[contenteditable='true']", "#main footer [contenteditable='true']"],
    "popup": ["[data-animate-modal-popup='true']"],
    # the attach button, only looked for inside the chat's footer (older and newer WhatsApp designs)
    "attach": [
        "footer span[data-icon='plus-rounded']", "footer span[data-icon='plus']",
        "footer span[data-icon='attach-menu-plus']", "footer span[data-icon='clip']",
        "footer [data-icon*='plus']", "footer [data-icon*='attach']", "footer [data-icon*='clip']",
        "footer button[title='Attach']", "footer [aria-label='Attach']",
    ],
    # the "Document" entry of the attach menu, when it opens a file picker instead of holding a file field
    "document_item": ["[data-icon*='document']", "[data-icon*='doc-']"],
    # the "Photos & videos" entry, likewise, for cards sent as pictures
    "photos_item": ["[data-icon*='photos']", "[data-icon*='gallery']", "[data-icon*='image']"],
    # the Send button of the file preview (the one the person presses)
    "send": [
        "span[data-icon='send']", "span[data-icon='wds-ic-send-filled']",
        "[data-icon*='send']", "[aria-label='Send']",
    ],
    "outgoing": ["div.message-out"],
}
REPORT_NAME = "whatsapp-debug.txt"


class WhatsAppError(InviteKitError):
    """Sending on WhatsApp could not continue."""


# ---------------------------------------------------------------- phone numbers
_EXCEL_SHORT = re.compile(r"^\+?\d+(\.\d+)?[eE][+-]?\d+$")  # 9.88E+09: Excel dropped the last digits
_EXCEL_WHOLE = re.compile(r"^(\+?\d+)\.0+$")  # 9876543210.0: a whole number written as a decimal
_ONE_NUMBER = re.compile(r"\d[\d\s().-]{6,}\d")


def normalize_phone(text: str, country_code: str = "91") -> Optional[str]:
    """A phone number as WhatsApp wants it: digits only, with the country code.

    ``98765 43210`` -> ``919876543210`` (country code added); ``+44 7700 900123`` and
    ``0044…`` keep their own code; a leading trunk 0 (``098765…``) is dropped.
    Returns None when it cannot be a phone number; ``read_phone`` also says why.
    """
    return read_phone(text, country_code)[0]


def read_phone(text: str, country_code: str = "91") -> tuple[Optional[str], Optional[str]]:
    """(digits, None) for a number WhatsApp can use, or (None, why not) in plain words.

    Digits typed on a Gujarati or Hindi keyboard count as digits. A number Excel shortened
    (``9.88E+09``) is refused, because its last digits are gone; one written as a decimal
    (``9876543210.0``) is read as the whole number. Without a ``+``, a number must be a
    national number (10 digits in India) or start with the country code."""
    shown = str(text).strip()
    s = "".join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in shown)
    if not s:
        return None, "no phone number"
    compact = re.sub(r"\s", "", s)
    if _EXCEL_SHORT.match(compact):
        return None, f"‘{shown}’ was shortened by Excel and its last digits are lost: type the whole number again"
    if whole := _EXCEL_WHOLE.match(compact):
        s = whole.group(1)
    if len(_ONE_NUMBER.findall(s)) > 1:
        return None, f"‘{shown}’ holds more than one number: keep the WhatsApp number only"
    international = s.startswith("+") or s.startswith("00")
    digits = re.sub(r"[^0-9]", "", s)
    if s.startswith("00"):
        digits = digits[2:]
    if not international:
        digits = digits.lstrip("0")
        if len(digits) <= 10:
            national = digits
        elif digits.startswith(country_code) and len(digits) - len(country_code) <= 10:
            national = digits[len(country_code):]
        else:
            return None, (f"‘{shown}’ has {len(digits)} digits: check for an extra digit, "
                          "or write + and the country code first")
        if len(national) < 6:
            return None, f"‘{shown}’ does not look like a phone number"
        if country_code == "91" and len(national) != 10:
            return None, f"‘{shown}’ has {len(national)} digits; a number in India has 10"
        digits = country_code + national
    if not 8 <= len(digits) <= 15:
        return None, f"‘{shown}’ does not look like a phone number"
    return digits, None


# Country calling codes are one, two or three digits long, and no code is the start of another.
# These are the one- and two-digit ones (ITU-T E.164); every other code has three digits.
_SHORT_CODES = {"1", "7"} | set("""20 27 30 31 32 33 34 36 39 40 41 43 44 45 46 47 48 49 51 52 53 54 55 56 57 58
    60 61 62 63 64 65 66 81 82 84 86 90 91 92 93 94 95 98""".split())


def country_code_of(digits: str) -> str:
    """The country calling code at the start of a number written with it (``971…`` -> ``971``)."""
    for n in (1, 2):
        if digits[:n] in _SHORT_CODES:
            return digits[:n]
    return digits[:3]


def pretty_phone(digits: Optional[str]) -> str:
    """A number for reading: ``+91 98765 43210``, ``+1 4155550100``, ``+971 501234567``."""
    if not digits:
        return ""
    if digits.startswith("91") and len(digits) == 12:
        return f"+91 {digits[2:7]} {digits[7:]}"
    code = country_code_of(digits)
    return f"+{code} {digits[len(code):]}"


# ---------------------------------------------------------------- who gets what
@dataclass
class SendItem:
    row: int  # spreadsheet row number
    name: str
    phone: Optional[str]  # digits with country code
    phone_text: str  # as written in the sheet
    file: Optional[Path]
    message: str
    problem: Optional[str] = None  # why it cannot be sent
    fix: Optional[str] = None  # where the problem is fixed: column | number | make | remake
    note: Optional[str] = None  # worth knowing, but not blocking
    status: str = "ready"  # ready | sent (earlier) | problem
    last: Optional[str] = None  # the latest logged result: sent | skipped | not_on_whatsapp | failed,
    # or "changed": sent, but the guest's card has changed since (so it is ready to send again)
    last_time: str = ""  # when that was (from the log)
    card: str = ""  # the check of the guest's made card: the log keeps which card was sent
    send_as: str = "pdf"  # pdf | picture: the PDF, or the card's pages as pictures shown in the chat

    def to_json(self) -> dict:
        d = asdict(self)
        d["file"] = self.file.name if self.file else None
        d["phone_pretty"] = pretty_phone(self.phone)
        return d


def guest_name_column(project: Project, table: DataTable) -> Optional[str]:
    for f in project.fields:
        if isinstance(f, TextField) and f.enabled:
            for name in placeholders.names(f.text):
                if name in table.columns:
                    return name
    return table.columns[0] if table.columns else None


def read_log_records(out_dir: Path) -> list[dict[str, str]]:
    """Every line of the send log, oldest first."""
    path = Path(out_dir) / SEND_LOG_NAME
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return [rec for rec in csv.DictReader(fh) if rec.get("row") and rec.get("status")]


def read_log(out_dir: Path) -> dict[int, str]:
    """Spreadsheet row -> its latest recorded result."""
    last: dict[int, str] = {}
    for rec in read_log_records(out_dir):
        try:
            last[int(rec["row"])] = rec["status"]
        except ValueError:
            continue
    return last


def sent_today(out_dir: Path, today: Optional[dt.date] = None) -> int:
    """How many cards the log says were sent today (on this computer's clock)."""
    day = (today or dt.date.today()).isoformat()
    return sum(rec["status"] == "sent" and rec.get("time", "").startswith(day) for rec in read_log_records(out_dir))


def room_today(out_dir: Path, today: Optional[dt.date] = None) -> int:
    """How many more cards may be sent today (DAILY_MAX a day at most)."""
    return max(0, DAILY_MAX - sent_today(out_dir, today))


def _last_record(records: list[dict[str, str]], row: int, name: str, phone: Optional[str]) -> Optional[dict[str, str]]:
    """The latest log line for this guest: same number, and the same row or the same name.
    Matching on the number means a guest who moved to another row (one above was removed) keeps
    their 'sent', and a new guest who took over a row does not inherit it."""
    # compared as digits: how a number is written for reading has changed over time
    # ("+97 1501…" became "+971 501…"), and a guest sent before must still count as sent
    digits = re.sub(r"\D", "", phone or "")
    found = None
    for rec in records:
        if re.sub(r"\D", "", rec.get("phone", "")) == digits and (rec.get("row") == str(row) or rec.get("name") == name):
            found = rec
    return found


LOG_COLUMNS = ["time", "row", "name", "phone", "file", "status", "detail", "card"]


def append_log(out_dir: Path, item: SendItem, status: str, detail: str = "") -> None:
    path = Path(out_dir) / SEND_LOG_NAME
    _add_card_column(path)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(LOG_COLUMNS)
        w.writerow([dt.datetime.now().isoformat(timespec="seconds"), item.row, item.name,
                    pretty_phone(item.phone), item.file.name if item.file else "", status, detail, item.card])


def _add_card_column(path: Path) -> None:
    """A log from before the "card" column gets it (empty on its old lines), so new lines can say
    which card was sent. Written to a new file first, then swapped in."""
    if not path.is_file():
        return
    with path.open(newline="", encoding="utf-8") as fh:
        lines = list(csv.reader(fh))
    if not lines or "card" in lines[0]:
        return
    width = len(lines[0])
    tmp = path.with_name(path.name + ".new")
    with tmp.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(lines[0] + ["card"])
        w.writerows((line + [""] * width)[:width] + [""] for line in lines[1:])
    os.replace(tmp, path)


def plan_sends(project: Project, table: DataTable) -> list[SendItem]:
    """Every guest, with their number, PDF and message, and why any of them cannot be sent."""
    settings = project.whatsapp or WhatsAppSettings()
    out_dir = project.resolve(project.output.folder)
    made = read_made(out_dir)
    check_columns = card_columns(project)
    log = read_log_records(out_dir)
    name_col = guest_name_column(project, table)
    first_row_with: dict[str, tuple[int, str]] = {}  # a number -> the first guest with it
    items: list[SendItem] = []
    total = len(table.rows)
    for n, row in enumerate(table.rows, start=1):
        values = {**row.values, "_n": str(n), "_row": str(row.number), "_total": str(total)}
        filled = placeholders.fill(settings.phone, values)
        phone_text = filled.text.strip()
        problem = fix = None
        phone = None
        if filled.missing:
            problem = f"the guest list has no column {', '.join(filled.missing)}; choose the number column in the WhatsApp settings"
            fix = "column"
        elif not phone_text:
            problem, fix = "no phone number", "number"
        else:
            phone, why = read_phone(phone_text, settings.country_code)
            if phone is None:
                problem, fix = why, "number"
        entry = made.get(row.number)
        pdf = entry.file if entry else None
        if problem is None and entry is None:
            problem, fix = "no card made yet", "make"
        elif problem is None and entry.check and entry.check != card_check(check_columns, values):
            problem, fix = "card out of date: the guest list changed after it was made", "remake"
        item = SendItem(
            row=row.number,
            name=(name_col and row.values.get(name_col)) or f"Row {row.number}",
            phone=phone, phone_text=phone_text, file=pdf,
            message=placeholders.fill(settings.message, values).text.strip(),
            problem=problem, fix=fix, card=(entry.check or "") if entry else "",
            send_as=settings.send_as,
        )
        if phone:
            if phone in first_row_with:
                other_row, other_name = first_row_with[phone]
                item.note = f"same number as {other_name} (row {other_row})"
            else:
                first_row_with[phone] = (row.number, item.name)
        last = _last_record(log, row.number, item.name, phone) if phone else None
        if last:
            item.last, item.last_time = last["status"], last.get("time", "")
        if problem:
            item.status = "problem"
        elif item.last == "sent":
            sent_card = (last or {}).get("card") or ""
            if sent_card and item.card and sent_card != item.card:
                item.last = "changed"  # their card was corrected after it went out: offer the new one
            else:
                item.status = "sent"
        items.append(item)
    return items


def summarize(items: list[SendItem]) -> dict[str, int]:
    return {
        "ready": sum(i.status == "ready" for i in items),
        "sent": sum(i.status == "sent" for i in items),
        "problem": sum(i.status == "problem" for i in items),
        "total": len(items),
    }


# ---------------------------------------------------------------- the browser
def default_profile_dir() -> Path:
    env = os.environ.get("INVITEKIT_WHATSAPP_PROFILE")
    if env:
        return Path(env)
    if sys.platform.startswith("win") and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "InviteKit" / "whatsapp-profile"
    return Path.home() / ".invitekit" / "whatsapp-profile"


def forget_login(profile_dir: Optional[Path] = None) -> bool:
    """Delete the saved WhatsApp Web login on this computer. True if there was one."""
    path = profile_dir or default_profile_dir()
    if path.exists():
        shutil.rmtree(path)
        return True
    return False


_FOCUS_CAPTION_JS = """(selectors) => {
  // the caption box is the nearest editable area around the preview's Send button
  for (const sel of selectors) {
    let el = document.querySelector(sel);
    while (el && el !== document.body) {
      const box = el.querySelector && el.querySelector('[contenteditable="true"]');
      if (box) { box.focus(); return true; }
      el = el.parentElement;
    }
  }
  return false;
}"""

_MAKE_FILE_JS = """
  const dt = new DataTransfer();
  for (const [name, b64, type] of files) {
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    dt.items.add(new File([bytes], name, { type }));
  }
"""

# paste the card (the PDF, or its pictures) into the message box, as Ctrl+V of copied files would
_PASTE_FILE_JS = """async (files) => {""" + _MAKE_FILE_JS + """
  const active = document.activeElement;
  const target = (active && active.isContentEditable) ? active
    : (document.querySelector('footer [contenteditable="true"]') || document.body);
  target.focus();
  target.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
  return true;
}"""

# drop the card onto the chat; WhatsApp shows its drop area only after "dragenter", so wait for it
_DROP_FILE_JS = """async (files) => {""" + _MAKE_FILE_JS + """
  const main = document.querySelector("#main") || document.body;
  const r = main.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const ev = (type) => new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: dt, clientX: x, clientY: y });
  main.dispatchEvent(ev("dragenter"));
  await new Promise((done) => setTimeout(done, 400));
  const target = document.elementFromPoint(x, y) || main;
  for (const type of ["dragenter", "dragover", "drop"]) target.dispatchEvent(ev(type));
  return true;
}"""

# what the page offers, for the report when attaching fails: icon names, file fields and button
# labels only, never chat names, numbers or messages
_DESCRIBE_PAGE_JS = """() => {
  const icons = (root) => root ? [...new Set([...root.querySelectorAll("[data-icon]")].map((e) => e.getAttribute("data-icon")))] : [];
  const footer = document.querySelector("footer");
  const labels = (root) => root ? [...root.querySelectorAll("button, [role='button']")]
    .map((b) => b.getAttribute("aria-label") || b.getAttribute("title") || "").filter(Boolean) : [];
  return {
    language: document.documentElement.lang,
    footer_icons: icons(footer),
    footer_buttons: labels(footer),
    menu_icons: icons(document.querySelector("[role='menu'], [role='application']")),
    file_fields: [...document.querySelectorAll("input[type='file']")].map((i) => i.getAttribute("accept")),
    all_icons: icons(document.body).slice(0, 120),
  };
}"""


class WhatsAppWeb:
    """One WhatsApp Web window. All calls must come from the thread that called start()."""

    def __init__(self, *, web_url: str = WEB_URL, profile_dir: Optional[Path] = None,
                 browser_path: Optional[str] = None, headless: bool = False,
                 wa_js: Optional[Path] = WA_JS_PATH, wa_js_sha256: Optional[str] = WA_JS_SHA256,
                 wa_js_timeout: float = 90):
        self.web_url = web_url.rstrip("/")
        self.profile_dir = Path(profile_dir) if profile_dir else default_profile_dir()
        self.browser_path = browser_path or os.environ.get("INVITEKIT_BROWSER")
        self.headless = headless
        self.wa_js = Path(wa_js) if wa_js else None  # None: never load WA-JS, only use the page
        self.wa_js_sha256 = wa_js_sha256  # None only for tests that load a stand-in script
        self.wa_js_timeout = wa_js_timeout
        self.browser_name = ""
        self._pw = None
        self._ctx = None
        self.page = None
        self._send_selector: Optional[str] = None  # the preview's Send button, as found when attaching
        self.notes: list[str] = []  # what each way of attaching ran into, for the report

    # ---- start & stop
    def start(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:  # pragma: no cover - it is a dependency
            raise WhatsAppError("Sending on WhatsApp needs Playwright: pip install playwright") from None
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        attempts: list[tuple[str, dict]] = []
        if self.browser_path:
            attempts.append(("your browser", {"executable_path": self.browser_path}))
        attempts += [("Microsoft Edge", {"channel": "msedge"}), ("Google Chrome", {"channel": "chrome"}), ("Chromium", {})]
        errors = []
        for label, kwargs in attempts:
            try:
                self._ctx = self._pw.chromium.launch_persistent_context(
                    str(self.profile_dir), headless=self.headless, no_viewport=not self.headless, **kwargs)
                self.browser_name = label
                break
            except Exception as e:  # try the next browser
                errors.append(f"{label}: {str(e).strip().splitlines()[0]}")
        if self._ctx is None:
            self.close()
            raise WhatsAppError("No browser could be opened for WhatsApp Web. Install Microsoft Edge or Google Chrome. "
                                f"({'; '.join(errors)})")
        self.page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        self.page.goto(self.web_url, wait_until="domcontentloaded")

    def close(self) -> None:
        for closer in (lambda: self._ctx and self._ctx.close(), lambda: self._pw and self._pw.stop()):
            try:
                closer()
            except Exception:
                pass
        self._ctx = self._pw = self.page = None

    def is_open(self) -> bool:
        return self.page is not None and not self.page.is_closed()

    # ---- finding things on the page
    def _find(self, key: str, timeout: float, visible: bool = True):
        deadline = time.monotonic() + timeout
        while True:
            for sel in SELECTORS[key]:
                loc = self.page.locator(sel)
                if loc.count() and (not visible or loc.first.is_visible()):
                    return loc.first
            if time.monotonic() >= deadline:
                return None
            self.page.wait_for_timeout(200)

    def _present(self, key: str) -> bool:
        return self._find(key, timeout=0) is not None

    @staticmethod
    def _text(locator) -> str:
        """Text of an element that may vanish at any moment (e.g. the brief 'Starting chat' box)."""
        try:
            return locator.inner_text(timeout=1000).strip()
        except Exception:
            return ""

    # ---- steps
    def wait_until_logged_in(self, timeout: float, should_stop: Callable[[], bool]) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if should_stop():
                return False
            if not self.is_open():
                raise WhatsAppError("The WhatsApp window was closed.")
            if self._present("logged_in"):
                return True
            self.page.wait_for_timeout(500)
        raise WhatsAppError("WhatsApp Web did not log in. Scan the QR code with WhatsApp on your phone "
                            "(Settings, Linked devices) and try again.")

    # ---- the direct way: WhatsApp Web's own functions, through WA-JS
    def load_wa_js(self) -> tuple[bool, str]:
        """Load WA-JS into the logged-in page. (True, "") or (False, why not)."""
        if self.wa_js is None:
            return False, "turned off"
        data = self.wa_js.read_bytes()
        if self.wa_js_sha256 and hashlib.sha256(data).hexdigest() != self.wa_js_sha256:
            return False, "the bundled WA-JS file has been changed, so it was not loaded"
        try:
            # the settings are read when WA-JS starts, so they go in first
            self.page.evaluate("(config) => { window.WPPConfig = config; }", WA_JS_CONFIG)
            self.page.evaluate(data.decode("utf-8"))
            self.page.wait_for_function("() => !!(window.WPP && window.WPP.isReady)",
                                        timeout=self.wa_js_timeout * 1000)
        except Exception as e:
            log.warning("WA-JS did not start: %s", str(e).strip().splitlines()[0][:200])
            return False, "WhatsApp Web did not answer the quick way"
        return True, ""

    def check_number(self, phone: str) -> Optional[str]:
        """The guest's WhatsApp id, or None if the number does not use WhatsApp."""
        return self.page.evaluate("""async (phone) => {
            const found = await WPP.contact.queryWidExists(phone + "@c.us");
            return found && found.wid ? (found.wid._serialized || found.wid.toString()) : null;
        }""", phone)

    def show_chat(self, wid: str) -> None:
        """Open the guest's chat in the window, so the person sees who they are sending to."""
        try:
            self.page.evaluate("(wid) => WPP.chat.openChatBottom(wid)", wid)
        except Exception:
            pass  # only for the person's benefit; sending does not need it

    def send_document(self, wid: str, pdf: Path, message: str) -> tuple[bool, str]:
        import base64

        data_url = "data:application/pdf;base64," + base64.b64encode(pdf.read_bytes()).decode("ascii")
        try:
            result = self.page.evaluate("""async ([wid, dataUrl, filename, caption]) => {
                const sent = await WPP.chat.sendFileMessage(wid, dataUrl, {
                    type: "document", filename, mimetype: "application/pdf",
                    caption: caption || undefined, waitForAck: true, markIsRead: false,
                });
                return { id: sent && sent.id ? String(sent.id) : null, ack: sent ? sent.ack : null };
            }""", [wid, data_url, pdf.name, message])
        except Exception as e:
            return False, f"WhatsApp did not accept the card ({str(e).strip().splitlines()[0][:120]})"
        if not result or not result.get("id") or (result.get("ack") is not None and result["ack"] < 0):
            return False, "WhatsApp did not confirm that the card was sent"
        return True, ""

    def send_pictures(self, wid: str, pdf: Path, message: str) -> tuple[bool, str]:
        """The card's pages as pictures, one message each; the message goes with the first."""
        import base64

        pictures = card_pictures(pdf)
        for i, (name, data) in enumerate(pictures):
            data_url = "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")
            try:
                result = self.page.evaluate("""async ([wid, dataUrl, filename, caption]) => {
                    const sent = await WPP.chat.sendFileMessage(wid, dataUrl, {
                        type: "image", filename, mimetype: "image/jpeg",
                        caption: caption || undefined, waitForAck: true, markIsRead: false,
                    });
                    return { id: sent && sent.id ? String(sent.id) : null, ack: sent ? sent.ack : null };
                }""", [wid, data_url, name, message if i == 0 else ""])
            except Exception as e:
                part = f" (picture {i + 1} of {len(pictures)})" if len(pictures) > 1 else ""
                return False, f"WhatsApp did not accept the card{part} ({str(e).strip().splitlines()[0][:120]})"
            if not result or not result.get("id") or (result.get("ack") is not None and result["ack"] < 0):
                part = f" picture {i + 1} of {len(pictures)}" if len(pictures) > 1 else ""
                return False, f"WhatsApp did not confirm that the card{part} was sent"
        return True, ""

    def wait_for_decision(self, row: int, control: "SendControl") -> str:
        """Wait for the person's choice in InviteKit for this guest: 'send' | 'skip' | 'stop' | 'closed'."""
        while True:
            if control.stopped:
                return "stop"
            if control.take_skip(row):
                return "skip"
            if control.take_confirm(row):
                return "send"
            try:
                self.page.wait_for_timeout(150)  # also notices the window being closed
            except Exception:
                return "closed"
            if not self.is_open():
                return "closed"

    # ---- the page way: clicking through WhatsApp Web
    def open_chat(self, phone: str, timeout: float = 25) -> tuple[str, str]:
        """('ok' | 'not_on_whatsapp' | 'failed', detail)."""
        self.page.goto(f"{self.web_url}/send?phone={phone}", wait_until="domcontentloaded")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._present("compose"):
                self.page.wait_for_timeout(1200)  # let the chat's earlier messages finish loading
                return "ok", ""
            popup = self._find("popup", timeout=0)
            if popup is not None and "invalid" in self._text(popup).lower():
                return "not_on_whatsapp", NOT_ON_WHATSAPP
            self.page.wait_for_timeout(250)
        popup = self._find("popup", timeout=0)
        if popup is not None and self._text(popup):
            # still showing a message after waiting: "not on WhatsApp", possibly in another language
            return "not_on_whatsapp", NOT_ON_WHATSAPP
        return "failed", "the chat did not open"

    def outgoing_count(self) -> int:
        return sum(self.page.locator(sel).count() for sel in SELECTORS["outgoing"])

    def attach(self, files: list[Path], message: str, kind: str = "pdf") -> tuple[bool, str]:
        """Put the card (the PDF, or its pictures when ``kind`` is "picture") into WhatsApp's preview
        and write the caption. Three ways are tried in turn; each counts only if the preview with its
        Send button actually appears."""
        self.notes = []
        files = [Path(f) for f in ([files] if isinstance(files, (str, Path)) else files)]
        baseline = self._visible_send_selectors()  # Send-like icons already on the page are not the preview
        for name, way in (("attach menu", self._attach_via_menu), ("paste", self._attach_via_paste),
                          ("drop", self._attach_via_drop)):
            try:
                way(files, kind)
            except Exception as e:
                self.notes.append(f"{name}: {str(e).strip().splitlines()[0][:160]}")
                self._close_menu()
                continue
            found = self._wait_for_preview(baseline, timeout=10)
            if found:
                self._send_selector = found
                self.notes.append(f"{name}: worked ({found})")
                if message:
                    self._type_caption(message)
                return True, ""
            self.notes.append(f"{name}: no file preview appeared")
            self._close_menu()
        return False, ("the card's pictures could not be attached in WhatsApp Web" if kind == "picture"
                       else "the PDF could not be attached in WhatsApp Web")

    # ---- the three ways of attaching
    def _click_nearest_visible(self, locator) -> None:
        """Click an element, or the nearest visible element around it (an icon may have no size of its
        own; the button or menu entry around it does), as a person would."""
        target = locator
        for _ in range(5):
            if target.is_visible():
                target.click(timeout=5000)
                return
            target = target.locator("xpath=..")
        raise WhatsAppError("found the control, but nothing around it can be clicked")

    def _attach_via_menu(self, files: list[Path], kind: str = "pdf") -> None:
        button = self._find("attach", timeout=6, visible=False)
        if button is None:
            raise WhatsAppError("no attach button found in the chat")
        self._click_nearest_visible(button)
        self.page.wait_for_timeout(600)
        # a field that takes pictures ("Photos & videos"), or one that takes documents
        index = self.page.evaluate("""(pictures) => [...document.querySelectorAll("input[type='file']")].findIndex((i) => {
            const accept = (i.getAttribute("accept") || "").trim();
            return pictures ? accept.startsWith("image") : (accept === "" || accept === "*" || !accept.startsWith("image"));
        })""", kind == "picture")
        paths = [str(f) for f in files]
        if index >= 0:
            self.page.locator("input[type='file']").nth(index).set_input_files(paths)
            return
        key, entry = ("photos_item", "Photos") if kind == "picture" else ("document_item", "Document")
        item = self._find(key, timeout=3, visible=False)
        if item is None:
            raise WhatsAppError(f"the attach menu has no {entry} entry InviteKit recognises")
        with self.page.expect_file_chooser(timeout=6000) as chooser:
            self._click_nearest_visible(item)
        chooser.value.set_files(paths)

    @staticmethod
    def _file_args(files: list[Path]) -> list[list[str]]:
        import base64

        types = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
        return [[f.name, base64.b64encode(f.read_bytes()).decode("ascii"), types.get(f.suffix.lower(), "application/octet-stream")]
                for f in files]

    def _attach_via_paste(self, files: list[Path], kind: str = "pdf") -> None:
        box = self._find("compose", timeout=3)
        if box is None:
            raise WhatsAppError("no message box to paste into")
        box.click(timeout=3000)
        self.page.evaluate(_PASTE_FILE_JS, self._file_args(files))

    def _attach_via_drop(self, files: list[Path], kind: str = "pdf") -> None:
        self.page.evaluate(_DROP_FILE_JS, self._file_args(files))

    # ---- the preview
    def _visible_send_selectors(self) -> set[str]:
        found = set()
        for sel in SELECTORS["send"]:
            loc = self.page.locator(sel)
            if loc.count() and loc.first.is_visible():
                found.add(sel)
        return found

    def _wait_for_preview(self, baseline: set[str], timeout: float) -> Optional[str]:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for sel in SELECTORS["send"]:
                if sel in baseline:
                    continue
                loc = self.page.locator(sel)
                if loc.count() and loc.first.is_visible():
                    return sel
            self.page.wait_for_timeout(200)
        return None

    def _preview_open(self) -> bool:
        if not self._send_selector:
            return False
        loc = self.page.locator(self._send_selector)
        return bool(loc.count()) and loc.first.is_visible()

    def _close_menu(self) -> None:
        """Close an attach menu left open. Escape is pressed only if a menu is showing, because in
        WhatsApp Web, Escape with nothing open closes the chat itself."""
        try:
            if self._present("document_item") or self.page.locator("[role='menu']").count():
                self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(300)
        except Exception:
            pass

    def write_report(self, out_dir: Path, detail: str) -> Path:
        """Save what the WhatsApp page offers (icon names, file fields, button labels; no names,
        numbers or messages), so the parts InviteKit looks for can be updated."""
        try:
            page = self.page.evaluate(_DESCRIBE_PAGE_JS) if self.is_open() else {}
        except Exception as e:
            page = {"error": str(e).splitlines()[0]}
        lines = [
            "InviteKit could not attach a card in WhatsApp Web.",
            "This report holds no names, phone numbers or messages; send it to whoever maintains InviteKit.",
            "",
            f"time: {dt.datetime.now().isoformat(timespec='seconds')}",
            f"browser: {self.browser_name}",
            f"problem: {detail}",
            "tried:",
            *[f"  - {n}" for n in self.notes],
            "page:",
            *[f"  {key}: {value}" for key, value in page.items()],
        ]
        path = Path(out_dir) / REPORT_NAME
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def _type_caption(self, message: str) -> None:
        self.page.wait_for_timeout(400)
        focused = self.page.evaluate("() => !!(document.activeElement && document.activeElement.isContentEditable)")
        if not focused:
            self.page.evaluate(_FOCUS_CAPTION_JS, [self._send_selector])
        lines = message.split("\n")
        for i, line in enumerate(lines):
            if line:
                self.page.keyboard.insert_text(line)
            if i < len(lines) - 1:
                self.page.keyboard.press("Shift+Enter")  # a new line; plain Enter would send

    def press_send(self, before: int, timeout: float = 20) -> tuple[str, str]:
        """Automatic sending: press the preview's Send button, as the person would, and wait until
        WhatsApp shows the message as sent. ('sent' | 'failed' | 'closed', detail)."""
        try:
            self.page.locator(self._send_selector).first.click(timeout=5000)
        except Exception as e:
            if not self.is_open():
                return "closed", ""
            return "failed", f"InviteKit could not press Send ({str(e).strip().splitlines()[0][:120]})"
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.is_open():
                return "closed", ""
            if not self._preview_open() and self.outgoing_count() > before:
                return "sent", AUTO_DETAIL
            self.page.wait_for_timeout(250)
        return "failed", "WhatsApp did not show the card as sent"

    def cancel_preview(self) -> None:
        if self._preview_open():
            self.page.keyboard.press("Escape")
            self.page.wait_for_timeout(500)

    def wait_for_send(self, before: int, control: "SendControl", row: int) -> str:
        """Wait for the person to press Send: 'sent' | 'skipped' | 'stopped' | 'closed'."""
        while True:
            if not self.is_open():
                return "closed"
            try:
                if control.stopped:
                    self.cancel_preview()
                    return "stopped"
                if control.take_skip(row):
                    self.cancel_preview()
                    return "skipped"
                if not self._preview_open():  # the preview closed: sent, or closed with its X
                    self.page.wait_for_timeout(1500)
                    return "sent" if self.outgoing_count() > before else "skipped"
                self.page.wait_for_timeout(250)
            except Exception:
                if not self.is_open():
                    return "closed"
                raise


# ---------------------------------------------------------------- running a session
class SendControl:
    """Send / skip / stop from the person, safe to call from any thread.

    Send and skip name the guest's row, so a double click can never act on the next guest.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._skip: Optional[int] = None
        self._confirm: Optional[int] = None
        self.stopped = False

    def skip(self, row: int) -> None:
        with self._lock:
            self._skip = row

    def take_skip(self, row: int) -> bool:
        with self._lock:
            if self._skip == row:
                self._skip = None
                return True
            return False

    def confirm(self, row: int) -> None:
        """The person pressed Send for this guest."""
        with self._lock:
            self._confirm = row

    def take_confirm(self, row: int) -> bool:
        with self._lock:
            if self._confirm == row:
                self._confirm = None
                return True
            return False

    def stop(self) -> None:
        self.stopped = True


@dataclass
class SendState:
    """What the editor shows while sending."""

    running: bool = True
    # starting | login | connecting | checking | confirm (press Send in InviteKit) | sending
    # | opening | your_turn (press Send in WhatsApp) | pause (between two cards) | done | error
    phase: str = "starting"
    message: str = "Opening WhatsApp Web…"
    method: str = ""  # "direct" (WhatsApp Web's own functions, via WA-JS) or "page" (clicking the page)
    note: Optional[str] = None  # said to the person when the page way is used, in plain words
    why_page: Optional[str] = None  # the technical reason, for the log and for tests
    current: Optional[dict] = None
    counts: dict = field(default_factory=lambda: {s: 0 for s in FINAL_STATUSES} | {"total": 0})
    results: list = field(default_factory=list)
    error: Optional[str] = None
    finished: bool = False
    batch: Optional[int] = None  # stop after this many cards sent
    batch_done: bool = False  # stopped because the batch was full; the rest wait for next time
    auto: bool = False  # automatic sending: InviteKit presses Send itself after each pause

    def to_json(self) -> dict:
        return asdict(self)


def _send_direct(item: SendItem, session: WhatsAppWeb, state: SendState, control: SendControl,
                 auto: bool = False) -> tuple[str, str]:
    """WhatsApp Web's own functions: check the number, show the chat, wait for Send in InviteKit
    (or, sending automatically, go straight on), send."""
    state.phase, state.message = "checking", f"Checking {item.name}'s number…"
    wid = session.check_number(item.phone)
    if wid is None:
        return "not_on_whatsapp", NOT_ON_WHATSAPP
    session.show_chat(wid)
    if auto:
        if control.stopped:
            return "stopped", ""
        if control.take_skip(item.row):
            return "skipped", ""
    else:
        state.phase, state.message = "confirm", f"Press Send to send {item.name} their card."
        decision = session.wait_for_decision(item.row, control)
        if decision != "send":
            return {"skip": "skipped", "stop": "stopped", "closed": "closed"}[decision], ""
    state.phase = "sending"
    state.message = f"Sending {item.name}'s card{' automatically' if auto else ''}…"
    if item.send_as == "picture":
        ok, detail = session.send_pictures(wid, item.file, item.message)
    else:
        ok, detail = session.send_document(wid, item.file, item.message)
    if ok:
        return "sent", (AUTO_DETAIL if auto else "")
    return "failed", detail


def _send_via_page(item: SendItem, session: WhatsAppWeb, state: SendState, control: SendControl,
                   auto: bool = False) -> tuple[str, str]:
    """Clicking through the page: open the chat, attach, wait for Send in WhatsApp (or, sending
    automatically, press it)."""
    state.phase, state.message = "opening", f"Opening the chat with {item.name}…"
    status, detail = session.open_chat(item.phone)
    if status != "ok":
        return status, detail
    before = session.outgoing_count()
    if item.send_as == "picture":  # the pictures are saved next to the PDFs, so the page can be given files
        attached, detail = session.attach(write_pictures(item.file, item.file.parent / PICTURES_FOLDER),
                                          item.message, kind="picture")
    else:
        attached, detail = session.attach([item.file], item.message)
    if not attached:
        return "attach_failed", detail
    if auto:
        if control.stopped:
            session.cancel_preview()
            return "stopped", ""
        state.phase, state.message = "sending", f"Sending {item.name}'s card automatically…"
        return session.press_send(before)
    state.phase, state.message = "your_turn", f"Check the chat with {item.name}, then press Send in the WhatsApp window."
    return session.wait_for_send(before, control, item.row), ""


def _calm_pause(seconds: float, state: SendState, control: SendControl) -> bool:
    """Wait between two cards, so the pace stays that of a person. False if Stop was pressed."""
    end = time.monotonic() + seconds
    state.phase = "pause"
    while (left := end - time.monotonic()) > 0:
        if control.stopped:
            return False
        state.message = (f"Next card in {math.ceil(left)} s. Sending automatically: Stop sending stops it." if state.auto
                         else f"A short pause before the next guest ({math.ceil(left)} s), to keep the pace of normal use.")
        time.sleep(min(0.2, left))
    return not control.stopped


def run_sending(items: list[SendItem], out_dir: Path, session: WhatsAppWeb,
                state: SendState, control: SendControl, *,
                batch: Optional[int] = None, pause: tuple[float, float] = (0.0, 0.0),
                auto: bool = False) -> SendState:
    """Send to ``items`` one by one. Every message needs the person's click on Send, unless
    ``auto``: then InviteKit presses Send itself after each pause (logged as sent automatically).

    ``batch``: stop after this many cards were sent (the rest wait for next time).
    ``pause``: wait a random time between these many seconds after each card sent.
    """
    state.counts["total"] = len(items)
    state.batch = batch or None
    state.auto = auto

    def record(item: SendItem, status: str, detail: str = "") -> None:
        append_log(out_dir, item, status, detail)
        state.counts[status] += 1
        state.results.insert(0, {"row": item.row, "name": item.name, "status": status, "detail": detail})
        del state.results[20:]

    try:
        session.start()
        state.phase, state.message = "login", (
            "If the WhatsApp window shows a QR code, scan it with WhatsApp on your phone (Settings, Linked devices). "
            "If it says WhatsApp is open in another window, click 'Use here'.")
        if not session.wait_until_logged_in(timeout=600, should_stop=lambda: control.stopped):
            return state

        state.phase, state.message = "connecting", "Getting WhatsApp Web ready…"
        direct, why = session.load_wa_js()
        state.method = "direct" if direct else "page"
        if not direct and why != "turned off":
            # said in plain words; the technical reason is in the log
            state.note = ("Sending the slower way, through the WhatsApp page itself. Nothing changes for you: "
                          "check the name and press Send as usual.")
            state.why_page = why
            log.info("sending through the WhatsApp page: %s", why)

        for item in items:
            if control.stopped:
                break
            state.current = item.to_json()
            status, detail = (_send_direct if direct else _send_via_page)(item, session, state, control, auto)
            if status == "attach_failed":
                # it will fail the same way for every guest, so stop and leave a report for fixing it
                record(item, "failed", detail)
                report = session.write_report(out_dir, detail)
                state.error = (f"InviteKit could not attach {item.name}'s card in WhatsApp Web, so it stopped "
                               f"before going on. A report for fixing this was saved to {report} (it holds no "
                               "names, numbers or messages).")
                break
            if status in ("stopped", "closed"):
                if status == "closed":
                    state.error = "The WhatsApp window was closed, so sending stopped."
                break
            record(item, status, detail)
            if auto and status == "failed":
                # nobody is watching each card: stop rather than go on failing
                state.error = (f"{item.name}'s card could not be sent ({detail}), so automatic sending stopped. "
                               "The others are still waiting; start again when you are ready.")
                break
            if status == "sent":
                if state.batch and state.counts["sent"] >= state.batch:
                    state.batch_done = item is not items[-1]
                    break
                if pause[1] > 0 and item is not items[-1] and not _calm_pause(random.uniform(*pause), state, control):
                    break
    except WhatsAppError as e:
        state.error = str(e)
    except Exception as e:  # report instead of dying silently in a thread
        state.error = f"Sending stopped because of an unexpected problem: {e}"
    finally:
        session.close()
        state.current = None
        state.running = False
        state.finished = True
        state.phase = "error" if state.error else "done"
        state.message = state.error or (
            f"{state.counts['sent']} cards sent: time for a break." if state.batch_done else "Finished.")
    return state
