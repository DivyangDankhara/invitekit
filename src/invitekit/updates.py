"""Is there a newer InviteKit? One small question to GitHub's Releases page, at most once a day.

The editor asks for the number of the latest release, and nothing else: nothing about you, your
invitations or your guests is sent. GitHub sees the request come from your internet address, as
with any web page. Turn it off with ``invitekit ui --no-update-check``, or by setting the
environment variable ``INVITEKIT_UPDATE_CHECK=off`` (this also works for the Windows app).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from typing import Callable, Optional

from . import __version__

# The public repository the releases come from (change it here if the project moves).
REPOSITORY = "DivyangDankhara/invitekit"
RELEASES_PAGE = f"https://github.com/{REPOSITORY}/releases/latest"
LATEST_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ONE_DAY = 24 * 60 * 60


def version_key(text: str) -> Optional[tuple[int, ...]]:
    """``"v0.10.1"`` → ``(0, 10, 1)``; ``None`` for anything that is not a plain version number."""
    m = re.fullmatch(r"\s*[vV]?(\d+(?:\.\d+)*)\s*", text or "")
    return tuple(int(part) for part in m.group(1).split(".")) if m else None


def is_newer(latest: str, current: str = __version__) -> bool:
    a, b = version_key(latest), version_key(current)
    if a is None or b is None:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def turned_off() -> bool:
    return os.environ.get("INVITEKIT_UPDATE_CHECK", "").strip().lower() in {"off", "0", "no", "false"}


def fetch_latest(timeout: float = 5.0) -> dict:
    """The latest published release on GitHub: ``{"version": "0.3.0", "url": ...}``."""
    request = urllib.request.Request(LATEST_API, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"InviteKit/{__version__}",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 (fixed https address)
        release = json.load(response)
    tag = str(release.get("tag_name") or "")
    url = str(release.get("html_url") or "")
    return {"version": tag.lstrip("vV"), "url": url if url.startswith("https://github.com/") else RELEASES_PAGE}


class UpdateCheck:
    """Remembers the answer for a day, so opening the editor many times asks GitHub once."""

    def __init__(self, fetch: Callable[[], dict] = fetch_latest, *, enabled: bool = True,
                 max_age: float = ONE_DAY, clock: Callable[[], float] = time.monotonic):
        self._fetch = fetch
        self.enabled = enabled and not turned_off()
        self._max_age = max_age
        self._clock = clock
        self._lock = threading.Lock()
        self._latest: Optional[dict] = None
        self._asked_at: Optional[float] = None

    def result(self) -> dict:
        """What the editor shows: whether a newer version is out, which, and where to get it."""
        answer = {"enabled": self.enabled, "current": __version__, "newer": False, "latest": None, "url": RELEASES_PAGE}
        if not self.enabled:
            return answer
        with self._lock:
            now = self._clock()
            if self._asked_at is None or now - self._asked_at >= self._max_age:
                self._asked_at = now
                try:
                    self._latest = self._fetch()
                except Exception:  # offline, GitHub busy, no release yet: simply no notice
                    self._latest = None
            latest = self._latest
        if latest and is_newer(latest.get("version", "")):
            answer.update(newer=True, latest=latest["version"], url=latest.get("url") or RELEASES_PAGE)
        return answer
