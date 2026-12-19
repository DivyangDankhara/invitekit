"""Bold, italic, underline and strikethrough for a text box, and where bold and italic come from."""

from pathlib import Path

import pymupdf
import pytest

from invitekit import Engine
from invitekit.fonts import BUNDLED_FONTS_DIR, FontSet, font_faces
from invitekit.templates import new_from_template, save_template


def fonts_of(page) -> set[str]:
    return {f[3].split("+")[-1] for f in page.get_fonts()}


def test_bold_and_italic_files_are_found_next_to_a_font(tmp_path):
    regular = BUNDLED_FONTS_DIR / "NotoSansGujarati-Regular.ttf"
    assert font_faces(regular) == {"bold": BUNDLED_FONTS_DIR / "NotoSansGujarati-Bold.ttf"}
    assert font_faces(BUNDLED_FONTS_DIR / "HindVadodara-Regular.ttf")["bold"].name == "HindVadodara-Bold.ttf"
    assert font_faces(BUNDLED_FONTS_DIR / "BalooBhai2-Variable.ttf")["bold"].name == "BalooBhai2-Bold.ttf"
    assert font_faces(BUNDLED_FONTS_DIR / "NotoSansGujarati-Bold.ttf") == {}  # a bold file has no faces of its own
    # a font of your own, with its family's files beside it (a SemiBold file stands in for Bold)
    for name in ("Mine.ttf", "Mine-SemiBold.ttf", "Mine-Italic.ttf"):
        (tmp_path / name).write_bytes(regular.read_bytes())
    assert {k: v.name for k, v in font_faces(tmp_path / "Mine.ttf").items()} == {"bold": "Mine-SemiBold.ttf", "italic": "Mine-Italic.ttf"}
    fs = FontSet({"mine": str(tmp_path / "Mine.ttf")}, tmp_path)
    assert fs.has_face("mine", bold=True, italic=False) and fs.has_face("mine", bold=False, italic=True)
    assert not fs.has_face("mine", bold=True, italic=True)  # no BoldItalic file
    assert fs.has_face(None, bold=True, italic=True)  # the built-in fonts: their own business


def test_each_style_is_printed(ws):
    (ws.root / "guests.csv").write_text("Name\nAsha Patel\nઅમિત પટેલ\n", encoding="utf-8")
    eng = ws.engine("""
        data: {file: guests.csv}
        fonts: {gu: NotoSansGujarati-Regular.ttf}
        fields:
          - {id: b, text: "{Name}", box: [10, 10, 380, 30], size: 18, bold: true}
          - {id: i, text: "{Name}", box: [10, 45, 380, 30], size: 18, italic: true}
          - {id: gu, text: "{Name}", box: [10, 80, 380, 30], size: 18, font: gu, bold: true}
          - {id: u, text: "{Name}", box: [10, 115, 380, 30], size: 18, underline: true}
          - {id: s, text: "{Name}", box: [10, 150, 380, 30], size: 18, strikethrough: true}
    """)
    with eng:
        assert eng.check().problems == []
        n, asha = eng.rows()[0]
        doc, _ = eng.render(asha, n)
        assert {"Charis SIL Bold", "Charis SIL Italic", "Noto Sans Gujarati Bold"} <= fonts_of(doc[0])
        lines = [d for d in doc[0].get_drawings() if d["rect"].height < 3 and d["rect"].width > 40]
        assert len(lines) >= 2  # the underline and the line through
        n, amit = eng.rows()[1]
        doc, _ = eng.render(amit, n)
        assert "Noto Sans Gujarati Bold" in fonts_of(doc[0])  # Gujarati in bold, from the bundled bold file


def test_underline_and_strikethrough_are_one_or_the_other(ws):
    eng = ws.engine("""
        fields: [{id: both, text: "Hello", box: [10, 10, 300, 30], size: 18, underline: true, strikethrough: true}]
    """)
    with eng:
        assert "text-decoration:underline" in eng._html("Hello", eng.style_of("both"))
        assert "line-through" not in eng._html("Hello", eng.style_of("both"))


def test_a_font_without_italic_says_so_once(ws):
    eng = ws.engine("""
        data: {file: guests.csv}
        fonts: {gu: NotoSansGujarati-Regular.ttf}
        fields: [{id: name, text: "{Name}", box: [10, 10, 380, 30], font: gu, italic: true}]
    """)
    with eng:
        warnings = [p for p in eng.check().warnings if "italic" in p.message]
    assert len(warnings) == 1 and warnings[0].row is None and "no italic letters" in warnings[0].message


def test_a_saved_design_takes_the_fonts_bold_file_along(ws, tmp_path):
    regular = BUNDLED_FONTS_DIR / "NotoSansGujarati-Regular.ttf"
    (ws.root / "Mine-Regular.ttf").write_bytes(regular.read_bytes())
    (ws.root / "Mine-Bold.ttf").write_bytes((BUNDLED_FONTS_DIR / "NotoSansGujarati-Bold.ttf").read_bytes())
    project = ws.project("""
        data: {file: guests.csv}
        fonts: {mine: Mine-Regular.ttf}
        fields: [{id: name, text: "{Name}", box: [10, 10, 380, 30], font: mine, bold: true}]
    """)
    pack = save_template(project, tmp_path / "lib" / "bold", name="Bold")
    made = new_from_template(pack, tmp_path / "new")
    assert (made.parent / "fonts" / "Mine-Bold.ttf").is_file()
    from invitekit import load_project
    with Engine(load_project(made)) as eng:
        assert not [p for p in eng.static_problems() if "bold" in p.message]


def test_gujarati_is_bold_with_the_built_in_fonts(ws):
    """The built-in fonts have Gujarati only in regular: a bold box prints it in the bundled bold of
    the same design (Noto Serif Gujarati), Latin letters in the built-in bold."""
    (ws.root / "guests.csv").write_text("Name\nશ્રી રમેશભાઈ પટેલ\nAsha & Ravi શાહ\n", encoding="utf-8")
    eng = ws.engine("""
        data: {file: guests.csv}
        fonts: {gu: NotoSansGujarati-Regular.ttf}
        fields:
          - {id: regular, text: "{Name}", box: [10, 10, 380, 40], size: 24}
          - {id: bold, text: "{Name}", box: [10, 55, 380, 40], size: 24, bold: true}
          - {id: own, text: "{Name}", box: [10, 100, 380, 40], size: 24, font: gu, bold: true}
    """)
    with eng:
        assert eng.check().problems == []
        for n, row in eng.rows():
            doc, _ = eng.render(row, n)
            fonts = fonts_of(doc[0])
            assert {"Noto Serif Gujarati Regular", "Noto Serif Gujarati Bold", "Noto Sans Gujarati Bold"} <= fonts
        assert "ikbold" not in eng._html("શાહ", eng.style_of("regular"))  # only bold boxes change
        # a font that has Gujarati keeps its own letters (its own bold file)
        assert eng.fonts.bold_scripts("શાહ", "gu") == "શાહ" and "ikbold" in eng.fonts.bold_scripts("શાહ", None)
