"""The editor says when a newer InviteKit is out, asks GitHub at most once a day, and can be turned off."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from invitekit import __version__
from invitekit.ui.server import create_app
from invitekit.updates import RELEASES_PAGE, UpdateCheck, is_newer, version_key


@pytest.fixture(autouse=True)
def check_allowed(monkeypatch):
    monkeypatch.delenv("INVITEKIT_UPDATE_CHECK", raising=False)  # conftest turns it off for other tests


@pytest.mark.parametrize("latest, current, newer", [
    ("0.2.0", "0.1.0", True), ("v0.2.0", "0.1.0", True), ("0.10.0", "0.9.3", True), ("1.0", "0.9.9", True),
    ("0.2.0", "0.2.0", False), ("0.2", "0.2.0", False), ("0.1.9", "0.2.0", False),
    ("nightly", "0.2.0", False), ("", "0.2.0", False), ("0.3.0-rc.1", "0.2.0", False),
])
def test_versions_compare_as_numbers(latest, current, newer):
    assert is_newer(latest, current) is newer


def test_version_key_reads_plain_numbers_only():
    assert version_key("v1.12.3") == (1, 12, 3)
    assert version_key("1.2.3.beta") is None


class FakeGitHub:
    def __init__(self, version="99.0.0", fail=False):
        self.version, self.fail, self.calls = version, fail, 0

    def __call__(self):
        self.calls += 1
        if self.fail:
            raise OSError("offline")
        return {"version": self.version, "url": "https://github.com/x/y/releases/tag/v" + self.version}


def test_a_newer_release_is_shown_and_github_is_asked_once_a_day():
    clock = [0.0]
    github = FakeGitHub()
    check = UpdateCheck(github, clock=lambda: clock[0])
    first = check.result()
    assert first == {"enabled": True, "current": __version__, "newer": True, "latest": "99.0.0",
                     "url": "https://github.com/x/y/releases/tag/v99.0.0"}
    clock[0] = 60 * 60 * 23
    assert check.result() == first and github.calls == 1  # remembered for a day
    clock[0] = 60 * 60 * 24
    check.result()
    assert github.calls == 2


def test_no_notice_when_up_to_date_offline_or_without_a_release():
    assert UpdateCheck(FakeGitHub(version=__version__)).result()["newer"] is False
    offline = UpdateCheck(FakeGitHub(fail=True)).result()
    assert offline["newer"] is False and offline["latest"] is None and offline["url"] == RELEASES_PAGE


def test_turned_off_never_asks_github(monkeypatch):
    github = FakeGitHub()
    assert UpdateCheck(github, enabled=False).result() == {
        "enabled": False, "current": __version__, "newer": False, "latest": None, "url": RELEASES_PAGE}
    monkeypatch.setenv("INVITEKIT_UPDATE_CHECK", "off")
    assert UpdateCheck(github).result()["enabled"] is False
    assert github.calls == 0


def test_the_editor_answers_with_the_check(ws):
    github = FakeGitHub()
    app = create_app(ws.root, token="t", allowed_hosts=("testserver",), update_check=UpdateCheck(github))
    with TestClient(app) as c:
        r = c.get("/api/update", headers={"X-Invitekit-Token": "t"}).json()
    assert r["newer"] is True and r["latest"] == "99.0.0" and github.calls == 1
