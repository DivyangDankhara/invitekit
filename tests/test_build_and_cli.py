"""Building output files and the command line."""

import zipfile

import pymupdf
from typer.testing import CliRunner

from conftest import make_template
from invitekit import Engine, build
from invitekit.cli import app

runner = CliRunner()


def test_build_per_row_combined_zip_and_unique_names(ws):
    (ws.root / "g.csv").write_text("Name\nAsha\nasha\nBharat\n", encoding="utf-8")
    project = ws.project("""
        data: {file: g.csv}
        fields: [{text: "{Name}", box: [10, 40, 200, 20]}]
        output:
          filename: "{Name}.pdf"
          combined: all.pdf
          zip: cards.zip
    """)
    seen = []
    result = build(project, on_progress=lambda i, total, label: seen.append((i, total)))
    assert result.ok
    assert [f.name for f in result.files] == ["Asha.pdf", "asha (2).pdf", "Bharat.pdf"]
    assert seen == [(1, 3), (2, 3), (3, 3)]
    assert pymupdf.open(result.combined).page_count == 6
    with zipfile.ZipFile(result.zip) as z:
        assert sorted(z.namelist()) == ["Asha.pdf", "Bharat.pdf", "asha (2).pdf"]


def test_rows_with_errors_are_skipped_others_written(ws):
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name} of {City}", box: [10, 40, 300, 20], if_empty: error}]
        output: {filename: "{_n}-{Name}.pdf"}
    """)
    result = build(project, out_dir=ws.root / "out")
    assert result.failed_rows == [3]  # Bharat has no City, and this box says a blank is a problem
    assert [f.name for f in result.files] == ["1-Asha.pdf", "3-મનોજભાઇ રોયલ.pdf"]
    assert not result.ok


def test_problem_for_every_row_stops_before_writing(ws):
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Nmae}", box: [10, 40, 300, 20]}]
    """)
    result = build(project, out_dir=ws.root / "out")
    assert result.files == [] and not (ws.root / "out").exists()
    assert "did you mean 'Name'" in result.report.errors[0].message


def test_row_selection_in_build(ws):
    project = ws.project("""
        data: {file: guests.csv}
        defaults: {if_empty: keep}
        fields: [{text: "{Name}", box: [10, 40, 300, 20]}]
        output: {filename: "{_row}.pdf"}
    """)
    result = build(project, rows="3-4")
    assert [f.name for f in result.files] == ["3.pdf", "4.pdf"]


def test_compress_images_makes_files_smaller(ws):
    big = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 1600, 1200), False)
    for x in range(0, 1600, 8):  # noisy picture so it does not compress to nothing
        big.set_rect(pymupdf.IRect(x, 0, x + 4, 1200), ((x * 7) % 255, (x * 13) % 255, (x * 3) % 255))
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=300)
    page.insert_image(page.rect, stream=big.tobytes("jpg", jpg_quality=95))  # photos are usually JPEG
    doc.save(ws.root / "photo.pdf")
    body = """
        template: photo.pdf
        fields: [{text: "x", box: [10, 10, 100, 20]}]
        output: {filename: "a.pdf"%s}
    """
    plain = build(ws.project(body % ""), out_dir=ws.root / "plain").files[0]
    small = build(ws.project(body % ", compress_images: {dpi: 72, quality: 60}"), out_dir=ws.root / "small").files[0]
    assert small.stat().st_size < plain.stat().st_size * 0.6


# --------------------------------------------------------------------------- CLI
def test_cli_init_check_preview_grid_build(tmp_path):
    make_template(tmp_path / "card.pdf")
    (tmp_path / "people.csv").write_text("Guest Name\nAsha\nBharat\n", encoding="utf-8")
    proj = tmp_path / "proj" / "project.yaml"
    proj.parent.mkdir()

    r = runner.invoke(app, ["init", str(tmp_path / "card.pdf"), "--data", str(tmp_path / "people.csv"), "-o", str(proj)])
    assert r.exit_code == 0, r.output
    text = proj.read_text(encoding="utf-8")
    assert '"../card.pdf"' in text and '"{Guest Name}"' in text

    r = runner.invoke(app, ["check", str(proj)])
    assert r.exit_code == 0 and "OK — 2 row(s)" in r.output, r.output

    r = runner.invoke(app, ["preview", str(proj), "--row", "3", "--boxes", "-o", str(tmp_path / "pv")])
    assert r.exit_code == 0, r.output
    assert (tmp_path / "pv" / "row3-page1.png").stat().st_size > 1000

    r = runner.invoke(app, ["grid", str(proj), "-o", str(tmp_path / "grid.pdf")])
    assert r.exit_code == 0 and pymupdf.open(tmp_path / "grid.pdf").page_count == 2

    r = runner.invoke(app, ["build", str(proj)])
    assert r.exit_code == 0, r.output
    assert sorted(p.name for p in (proj.parent / "output").iterdir()) == ["Asha.pdf", "Bharat.pdf", "invitations.csv"]
    manifest = [line.split(",") for line in (proj.parent / "output" / "invitations.csv").read_text(encoding="utf-8").splitlines()]
    assert [m[:2] for m in manifest] == [["row", "file"], ["2", "Asha.pdf"], ["3", "Bharat.pdf"]]
    assert manifest[0][2] == "check" and all(len(m[2]) == 16 for m in manifest[1:]) and manifest[1][2] != manifest[2][2]

    r = runner.invoke(app, ["inspect", str(proj)])
    assert "columns: Guest Name" in r.output and "field_1 [text] on page 1" in r.output

    r = runner.invoke(app, ["init", str(tmp_path / "card.pdf"), "-o", str(proj)])
    assert r.exit_code == 2 and "already exists" in r.output


def test_cli_reports_errors_with_exit_codes(ws):
    ws.project("""
        data: {file: guests.csv}
        fields: [{text: "{Name} and a lot of extra words", size: 30, box: [10, 40, 100, 20]}]
    """)
    r = runner.invoke(app, ["check", str(ws.root / "project.yaml")])
    assert r.exit_code == 1 and "does not fit" in r.output
    r = runner.invoke(app, ["check", str(ws.root / "project.yaml"), "--rows", "9"])
    assert r.exit_code == 2 and "row 9 has no data" in r.output
    (ws.root / "bad.yaml").write_text("template: t.pdf\nfields: [{text: a, box: [0,0,1,1], colr: red}]\n")
    r = runner.invoke(app, ["check", str(ws.root / "bad.yaml")])
    assert r.exit_code == 2 and "did you mean 'color'" in r.output


def test_engine_is_reusable_for_a_ui(ws):
    """A UI keeps one Engine, edits the project, and re-checks without reloading files."""
    project = ws.project("""
        data: {file: guests.csv}
        fields: [{id: n, text: "{Name}", box: [10, 40, 300, 20]}]
    """)
    with Engine(project) as eng:
        assert eng.check().ok
        assert eng.longest_row()[1].values["Name"] == "મનોજભાઇ રોયલ"
