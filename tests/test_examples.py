"""The example invitation in this repository keeps working (regression tests)."""

import pymupdf

from conftest import REPO
from invitekit import Engine, build, load_project

SHOWCASE = REPO / "examples" / "showcase" / "project.yaml"


def test_showcase_example(tmp_path):
    project = load_project(SHOWCASE)
    with Engine(project) as eng:
        report = eng.check()
        assert report.ok
        assert [p.field for p in report.warnings] == ["guest_name"]  # the long name is shrunk
        result = build(project, out_dir=tmp_path, engine=eng)
    assert result.ok
    assert len(result.files) == 8 and result.combined and result.zip
    assert pymupdf.open(result.combined).page_count == 16
    first = pymupdf.open(result.files[0])
    cover = [d for d in first[0].get_drawings()
             if d.get("fill") and tuple(round(c * 255) for c in d["fill"]) == (0xFF, 0xFA, 0xED)
             and d["rect"].width < 200]  # the small rect over "DRAFT", not the page background
    assert len(cover) == 1
    page1 = first[0].get_text()
    assert "Divya Patel" in page1 and "from Surat" in page1 and "together with your family" in page1
    assert "Table A3" in first[1].get_text()
    assert len(first[1].get_images()) == 2  # logo + QR
    last = pymupdf.open(result.files[7])  # Amit: no seat, no map link
    assert "Table" not in last[1].get_text() and len(last[1].get_images()) == 1
    # no font is chosen, so each name is printed in a font made for its script
    fonts = [{f[3].split("+")[-1] for f in pymupdf.open(path)[0].get_fonts()} for path in result.files]
    assert any("Arabic" in f for f in fonts[1]) and any("Tamil" in f for f in fonts[5])
    assert any("Gujarati" in f for f in fonts[6]) and any("Devanagari" in f for f in fonts[7])


def test_measuring_the_same_text_twice_gives_the_same_layout(ws):
    """Text measurements are remembered (most boxes show the same text for many guests)."""
    from invitekit.engine import Engine

    project = ws.project("""
        data: {file: guests.csv}
        fields:
          - {id: hello, text: "Welcome", box: [20, 20, 200, 30], size: 14}
          - {id: who, text: "{Name}", box: [20, 60, 120, 20], size: 22, if_too_long: shrink}
    """)
    fresh = Engine(project)
    first = [[(p.field_id, tuple(round(v, 3) for v in p.rect)) for p in fresh.layout(row, n).placements]
             for n, row in fresh.rows()]
    assert len(fresh._measured) < 2 * len(fresh.table.rows)  # "Welcome" was measured once for all guests
    again = [[(p.field_id, tuple(round(v, 3) for v in p.rect)) for p in fresh.layout(row, n).placements]
             for n, row in fresh.rows()]
    assert again == first
