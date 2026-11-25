"""Start InviteKit with a double click (the Windows app, ``InviteKit.exe``).

Opens the editor on the user's InviteKit folder (``Documents\\InviteKit``; the first time with an
example invitation in it). If InviteKit is already running, it only opens the browser again.
``InviteKit.exe FOLDER`` uses another folder; ``InviteKit.exe --self-test`` checks the app.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import urllib.request
import webbrowser
from pathlib import Path

from . import __version__

PORT = 8765


def resource(*parts: str) -> Path:
    """A file shipped with the app (inside the Windows app, or next to the source)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base.joinpath(*parts)


def documents_folder() -> Path:
    """The user's Documents folder (on Windows also when OneDrive moved it)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", ctypes.c_ubyte * 8)]

            # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
            fid = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(out)) == 0:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                return path
        except Exception:  # pragma: no cover - only on unusual Windows set-ups
            pass
    docs = Path.home() / "Documents"
    return docs if docs.is_dir() else Path.home()


def default_folder() -> Path:
    env = os.environ.get("INVITEKIT_HOME")
    return Path(env) if env else documents_folder() / "InviteKit"


def prepare(folder: Path) -> bool:
    """Make the folder; the first time, put the example invitation in it. True if it was new."""
    new = not folder.exists()
    folder.mkdir(parents=True, exist_ok=True)
    example = resource("examples", "showcase")
    target = folder / "projects" / "Example"
    if new and example.is_dir() and not target.exists():
        shutil.copytree(example, target, ignore=shutil.ignore_patterns("output", "*.bak"))
    return new


def already_running(port: int = PORT) -> bool:
    """Is an InviteKit editor answering on this port?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1.5) as r:
            return b'name="invitekit-token"' in r.read(4000)
    except OSError:
        return False


def self_test() -> int:
    """Check that everything the app needs came along: fonts, editor files, WA-JS, PDF making."""
    import hashlib

    from .build import build
    from .fonts import BUNDLED_FONTS_DIR, bundled_fonts
    from .project import load_project
    from .ui.server import STATIC_DIR
    from .whatsapp import WA_JS_PATH, WA_JS_SHA256

    checks = {
        "fonts": len(bundled_fonts()) >= 3 and BUNDLED_FONTS_DIR.is_dir(),
        "editor": (STATIC_DIR / "index.html").is_file() and (STATIC_DIR / "js" / "guests.js").is_file(),
        "wa-js": hashlib.sha256(WA_JS_PATH.read_bytes()).hexdigest() == WA_JS_SHA256,
    }
    try:
        from playwright._impl._driver import compute_driver_executable

        driver = compute_driver_executable()
        driver = driver[0] if isinstance(driver, tuple) else driver
        checks["whatsapp browser driver"] = Path(driver).is_file()
    except Exception as e:
        print(f"whatsapp browser driver: {e}")
        checks["whatsapp browser driver"] = False
    with tempfile.TemporaryDirectory() as tmp:
        prepare(Path(tmp) / "InviteKit")
        project = load_project(Path(tmp) / "InviteKit" / "projects" / "Example" / "project.yaml")
        result = build(project)
        checks["example invitations"] = result.ok and len(result.files) > 0
        from .templates import READY_MADE, new_from_template, ready_made

        designs = ready_made()
        made = new_from_template(designs[0].path, Path(tmp) / "from-design") if designs else None
        checks["ready-made designs"] = len(designs) == len(READY_MADE) and made is not None and made.is_file()
    for name, ok in checks.items():
        print(f"{'ok  ' if ok else 'FAIL'} {name}")
    return 0 if all(checks.values()) else 1


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("--version", "-V"):
        print(f"InviteKit {__version__}")
        return
    if args and args[0] == "--self-test":
        raise SystemExit(self_test())

    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleTitleW("InviteKit")
        except Exception:  # pragma: no cover
            pass
    print(f"InviteKit {__version__}", flush=True)
    if not args and already_running():
        print("InviteKit is already open; showing it in your browser.", flush=True)
        webbrowser.open(f"http://127.0.0.1:{PORT}/")
        return
    folder = Path(args[0]) if args else default_folder()
    if prepare(folder):
        print(f"Made your InviteKit folder: {folder}")
    print(f"Your invitations are kept in {folder}")
    print("Keep this window open while you use InviteKit. Close it to quit.\n", flush=True)

    from .ui import serve

    serve(folder, port=PORT, open_browser=not os.environ.get("INVITEKIT_NO_BROWSER"))


if __name__ == "__main__":  # pragma: no cover
    main()
