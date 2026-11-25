# PyInstaller recipe for the InviteKit app (a folder with InviteKit.exe in it).
#
#   pip install . pyinstaller
#   pyinstaller packaging/InviteKit.spec
#
# The result is dist/InviteKit/. Build it on Windows for the Windows app (the steps to
# check, zip and release it are in docs/GUIDE.md); it also builds on Linux and macOS for testing.

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent

datas = (
    collect_data_files("invitekit")  # fonts, the editor's pages, WA-JS
    + collect_data_files("playwright")  # the driver that opens WhatsApp Web in Edge or Chrome
    + collect_data_files("pymupdf")
    + copy_metadata("pymupdf")  # carries its licence (GNU AGPL v3, COPYING)
    + copy_metadata("playwright")
    + [(str(ROOT / "examples" / "showcase"), "examples/showcase")]  # the first-run example
    + [(str(ROOT / "LICENSE"), "."), (str(ROOT / "NOTICE"), ".")]  # InviteKit's own licence (Apache 2.0)
)
binaries = collect_dynamic_libs("pymupdf")
hiddenimports = (
    collect_submodules("uvicorn")  # uvicorn picks its parts by name at run time
    + collect_submodules("invitekit")
    + collect_submodules("playwright")
)

a = Analysis(
    [str(ROOT / "packaging" / "invitekit_app.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # not used by InviteKit; left out in case they are installed on the build machine
    excludes=["tkinter", "pytest", "numpy", "pandas", "PIL", "lxml", "onnxruntime", "pymupdf4llm", "pymupdf.layout"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="InviteKit",
    icon=str(ROOT / "packaging" / "invitekit.ico"),
    console=True,  # the window shows where the invitations are kept; closing it quits InviteKit
    upx=False,  # packed exes are more often mistaken for viruses
)
coll = COLLECT(exe, a.binaries, a.datas, name="InviteKit", upx=False)
