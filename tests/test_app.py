"""The double-click start (InviteKit.exe on Windows)."""

import socket

from invitekit import __version__, app


def test_first_start_makes_the_folder_with_an_example(tmp_path, monkeypatch):
    folder = tmp_path / "InviteKit"
    monkeypatch.setenv("INVITEKIT_HOME", str(folder))
    assert app.default_folder() == folder
    assert app.prepare(folder) is True
    example = folder / "projects" / "Example" / "project.yaml"
    assert example.is_file() and not (folder / "projects" / "Example" / "output").exists()

    example.write_text("# my changes\n", encoding="utf-8")
    assert app.prepare(folder) is False  # an existing folder is left alone
    assert example.read_text(encoding="utf-8") == "# my changes\n"


def test_not_running_when_nothing_answers():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    assert app.already_running(free) is False


def test_version_and_self_test(capsys):
    app.main(["--version"])
    assert capsys.readouterr().out.strip() == f"InviteKit {__version__}"
    assert app.self_test() == 0
    out = capsys.readouterr().out
    assert "ok   example invitations" in out and "FAIL" not in out
