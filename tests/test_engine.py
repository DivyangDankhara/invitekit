"""Rendering: every field type, style option and rule, checked in the produced PDF."""

import pymupdf
import pytest

from conftest import spans, text_bbox, write_png
from invitekit import Engine, TemplateError


def render_first(engine: Engine, row_index: int = 0, **kw):
    n, row = engine.rows()[row_index]
    return engine.render(row, n, **kw)


def test_text_in_bundled_gujarati_font_inside_its_box(ws):
    eng = ws.engine("""
        data: {file: guests.csv}
        fonts: {guj: NotoSansGujarati-Regular.ttf}
        fields:
          - {id: name, text: "{Name}", font: guj, size: 14, color: red, box: [50, 100, 250, 30]}
    """)
    doc, problems = render_first(eng, 2)  # મનોજભાઇ રોયલ
    assert problems == []
    page = doc[0]
    fonts = {f[3].split("+")[-1] for f in page.get_fonts()}
    assert "Noto Sans Gujarati Regular" in fonts
    bbox = text_bbox(page)
    assert pymupdf.Rect(50, 100, 300, 130).contains(bbox)
    assert spans(page)[0]["color"] == 0xFF0000


def test_many_fields_on_many_pages(ws):
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {id: a, text: "P1 {Name}", page: 1, box: [20, 40, 200, 20]}
          - {id: b, text: "P2 {City}", page: 2, box: [20, 40, 200, 20]}
          - {id: c, text: "EVERY", pages: all, box: [20, 200, 200, 20]}
          - {id: d, text: "LAST", page: last, box: [20, 240, 200, 20]}
    """)
    doc, problems = render_first(eng)
    assert problems == []
    p1 = doc[0].get_text()
    p2 = doc[1].get_text()
    assert "P1 Asha" in p1 and "EVERY" in p1 and "LAST" not in p1
    assert "P2 Surat" in p2 and "EVERY" in p2 and "LAST" in p2


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_horizontal_alignment(ws, align):
    eng = ws.engine(f"""
        fields: [{{text: "Hello", align: {align}, box: [100, 100, 200, 30]}}]
    """)
    doc, _ = render_first(eng)
    bbox = text_bbox(doc[0])
    if align == "left":
        assert bbox.x0 < 105
    elif align == "right":
        assert bbox.x1 > 295
    else:
        assert abs((bbox.x0 + bbox.x1) / 2 - 200) < 2


@pytest.mark.parametrize("valign", ["top", "middle", "bottom"])
def test_vertical_alignment(ws, valign):
    eng = ws.engine(f"""
        fields: [{{text: "Hello", size: 12, valign: {valign}, box: [100, 100, 200, 100]}}]
    """)
    doc, _ = render_first(eng)
    bbox = text_bbox(doc[0])
    if valign == "top":
        assert bbox.y0 < 105
    elif valign == "bottom":
        assert 195 < bbox.y1 <= 200.5
    else:
        assert abs((bbox.y0 + bbox.y1) / 2 - 150) < 3


@pytest.mark.parametrize("rotate", [90, 180, 270])
def test_rotation_stays_inside_box(ws, rotate):
    eng = ws.engine(f"""
        fields: [{{text: "Rotated text", rotate: {rotate}, valign: middle, align: center, box: [150, 50, 40, 200]}}]
    """ if rotate != 180 else """
        fields: [{text: "Rotated text", rotate: 180, valign: middle, align: center, box: [100, 100, 200, 40]}]
    """)
    doc, problems = render_first(eng)
    assert problems == []
    box = pymupdf.Rect(150, 50, 190, 250) if rotate != 180 else pymupdf.Rect(100, 100, 300, 140)
    bbox = text_bbox(doc[0])
    assert box.contains(bbox)
    if rotate != 180:
        assert bbox.height > bbox.width  # vertical text
        assert abs((bbox.x0 + bbox.x1) / 2 - 170) < 3  # valign middle centres across the narrow side


def test_too_long_is_an_error_by_default(ws):
    eng = ws.engine("""
        fields: [{id: n, text: "A very long name that cannot fit", size: 16, box: [10, 10, 60, 20]}]
    """)
    doc, problems = render_first(eng)
    assert doc is None
    assert problems[0].level == "error" and "does not fit" in problems[0].message
    assert "would fit at about" in problems[0].message


def test_shrink_and_min_size(ws):
    eng = ws.engine("""
        fields:
          - {id: s, text: "A rather long name", size: 16, if_too_long: shrink, box: [10, 40, 100, 20]}
          - {id: t, text: "A rather long name indeed, much longer", size: 16, if_too_long: shrink, min_size: 14, box: [10, 80, 100, 20]}
    """)
    n, row = eng.rows()[0]
    plan = eng.layout(row, n)
    kinds = {(p.field, p.level) for p in plan.problems}
    assert ("s", "warning") in kinds and ("t", "error") in kinds
    doc, _ = eng.render(row, n, force=True)
    sizes = [s["size"] for s in spans(doc[0])]
    assert sizes and all(s < 16 for s in sizes)


def test_wrap_and_line_breaks(ws):
    eng = ws.engine("""
        fields:
          - {text: "one two three four five six seven eight", wrap: true, box: [10, 40, 80, 100]}
          - {text: "line one\\nline two", box: [200, 40, 150, 60]}
    """)
    doc, problems = render_first(eng)
    assert problems == []
    lines_left = {round(s["origin"][1]) for s in spans(doc[0]) if s["origin"][0] < 150}
    lines_right = {round(s["origin"][1]) for s in spans(doc[0]) if s["origin"][0] > 150}
    assert len(lines_left) >= 3 and len(lines_right) == 2


def test_if_empty_rules(ws):
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {id: plain, text: "City {City}", box: [10, 20, 200, 20]}
          - {id: err, text: "City {City}", if_empty: error, box: [10, 40, 200, 20]}
          - {id: skip, text: "City {City}", if_empty: skip, box: [10, 80, 200, 20]}
          - {id: keep, text: "Kept {City}.", if_empty: keep, box: [10, 120, 200, 20]}
    """)
    n, row = eng.rows()[1]  # Bharat: City is blank
    plan = eng.layout(row, n)
    assert [(p.field, p.level) for p in plan.problems] == [("err", "error")]
    assert [p.field_id for p in plan.placements] == ["keep"]  # "plain" is left off, like "skip"
    doc, _ = eng.render(row, n, force=True)
    assert "Kept ." in doc[0].get_text() and "City" not in doc[0].get_text()


def test_a_blank_value_leaves_the_box_off_by_default(ws):
    """Nothing is printed for a guest whose value is blank, and the card is made without a problem."""
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {text: "{Name}", box: [10, 20, 200, 20]}
          - {text: "from {City}", box: [10, 40, 200, 20]}
    """)
    assert eng.check().ok and eng.check().problems == []
    n, row = eng.rows()[1]  # Bharat: City is blank
    doc, _ = eng.render(row, n)
    assert "Bharat" in doc[0].get_text() and "from" not in doc[0].get_text()


def test_defaults_can_make_a_blank_value_a_problem(ws):
    eng = ws.engine("""
        data: {file: guests.csv}
        defaults: {if_empty: error}
        fields: [{text: "{City}", box: [10, 40, 200, 20]}]
    """)
    assert not eng.check().ok


def test_show_if_and_where(ws):
    eng = ws.engine("""
        data:
          file: guests.csv
          where: {column: Family, equals: "yes"}
        fields:
          - {id: name, text: "{Name}", box: [10, 40, 300, 20]}
          - {id: city, text: "from {City}", show_if: {column: City, not_equals: Surat}, box: [10, 80, 300, 20]}
    """)
    assert [r.values["Name"] for _, r in eng.rows()] == ["Asha", "મનોજભાઇ રોયલ"]
    doc, _ = render_first(eng, 0)
    assert "from" not in doc[0].get_text()
    doc, _ = render_first(eng, 1)
    assert "from Rajkot" in doc[0].get_text()


def test_styles_layering(ws):
    eng = ws.engine("""
        defaults: {size: 10, color: blue, align: right}
        styles:
          big: {size: 20, color: maroon}
          green: {color: green}
        fields:
          - {id: a, text: x, style: big, box: [0, 0, 100, 40]}
          - {id: b, text: x, style: [big, green], align: left, box: [0, 0, 100, 40]}
    """)
    a, b = eng.style_of("a"), eng.style_of("b")
    assert (a.size, a.color, a.align, a.valign) == (20, "#800000", "right", "top")
    assert (b.size, b.color, b.align) == (20, "#008000", "left")


def test_html_is_escaped_in_plain_text_and_allowed_in_markup(ws):
    (ws.root / "g.csv").write_text("Name\nA & <B>\n", encoding="utf-8")
    eng = ws.engine("""
        data: {file: g.csv}
        fields:
          - {text: "{Name}", box: [10, 40, 300, 20]}
          - {text: "Dear <span style='color:#00FF00'>{Name}</span>", markup: html, box: [10, 80, 300, 20]}
    """)
    doc, problems = render_first(eng)
    assert problems == []
    text = doc[0].get_text()
    assert text.count("A & <B>") == 2
    assert any(s["color"] == 0x00FF00 for s in spans(doc[0]))


def test_units_mm(ws):
    eng = ws.engine("""
        units: mm
        fields: [{text: "Hi", box: [10, 20, 50, 10]}]
    """)
    rect = eng.box_rect(eng.project.fields[0].box)
    assert rect == pymupdf.Rect(10 * 72 / 25.4, 20 * 72 / 25.4, 60 * 72 / 25.4, 30 * 72 / 25.4)


def test_image_qr_and_rect_fields(ws):
    write_png(ws.root / "logo.png")
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {id: cover, type: rect, page: 1, box: [0, 0, 120, 30], fill: "#00FF00", corner_radius: 4}
          - {id: logo, type: image, pages: all, source: logo.png, box: [300, 200, 40, 40]}
          - {id: qr, type: qr, page: 2, data: "https://example.com/{Name}", box: [20, 20, 80, 80]}
    """)
    doc, problems = render_first(eng)
    assert problems == []
    assert len(doc[0].get_images()) == 1 and len(doc[1].get_images()) == 2
    fills = [d.get("fill") for d in doc[0].get_drawings()]
    assert any(f and tuple(round(c, 2) for c in f) == (0.0, 1.0, 0.0) for f in fills)


def test_rsvp_qr_link_carries_each_guests_name(ws, monkeypatch):
    import segno

    made = []
    real = segno.make
    monkeypatch.setattr(segno, "make", lambda data, **kw: made.append(data) or real(data, **kw))
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {id: rsvp, type: qr, data: "https://docs.google.com/forms/d/e/X/viewform?usp=pp_url&entry.1={Name|url}", box: [20, 20, 80, 80]}
    """)
    assert eng.check().problems == []
    for n, row in eng.rows():
        eng.render(row, n)[0].close()
    assert made == [
        "https://docs.google.com/forms/d/e/X/viewform?usp=pp_url&entry.1=Asha",
        "https://docs.google.com/forms/d/e/X/viewform?usp=pp_url&entry.1=Bharat",
        "https://docs.google.com/forms/d/e/X/viewform?usp=pp_url&entry.1="
        "%E0%AA%AE%E0%AA%A8%E0%AB%8B%E0%AA%9C%E0%AA%AD%E0%AA%BE%E0%AA%87%20%E0%AA%B0%E0%AB%8B%E0%AA%AF%E0%AA%B2",
    ]
    eng.project.field("rsvp").data = "https://example.com/?n={Nmae|url}"
    assert any("Nmae" in p.message for p in Engine(eng.project).static_problems())


def test_image_and_qr_problems(ws):
    (ws.root / "bad.png").write_bytes(b"not an image")
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {id: missing, type: image, source: "photos/{Name}.png", box: [0, 0, 40, 40]}
          - {id: broken, type: image, source: bad.png, box: [0, 0, 40, 40]}
          - {id: q, type: qr, data: "{City}", if_empty: skip, box: [0, 0, 40, 40]}
    """)
    report = eng.check()
    msgs = {(p.field, p.message.split(":")[0]) for p in report.errors}
    assert ("broken", "could not read bad.png as an image (use PNG or JPG)") in msgs
    eng.project.field("broken").enabled = False
    report = eng.check()
    assert {p.field for p in report.errors} == {"missing"}  # q is skipped on the blank City row


def test_static_problems(ws):
    eng = ws.engine("""
        data: {file: guests.csv}
        fields:
          - {id: typo, text: "{Nmae}", box: [10, 10, 100, 20]}
          - {id: off, text: "x", page: 3, box: [10, 10, 100, 20]}
          - {id: wide, text: "x", box: [350, 10, 100, 20]}
          - {id: out, text: "x", page: 2, box: [10, 10, 100, 20]}
        output: {pages: 1, filename: "{Nmae}.pdf"}
    """)
    report = eng.check()
    text = "\n".join(str(p) for p in report.problems)
    assert "column 'Nmae' does not exist — did you mean 'Name'?" in text
    assert "page 3 does not exist" in text
    assert "goes past the edge of the page" in text
    assert "left out by output.pages" in text
    assert "output.filename: column 'Nmae'" in text


def test_missing_glyph_warning(ws):
    eng = ws.engine("""
        fonts: {guj: NotoSansGujarati-Regular.ttf}
        fields: [{text: "નમસ્તે 漢字", font: guj, box: [10, 10, 300, 30]}]
    """)
    report = eng.check()
    assert report.ok
    assert any("no characters for: 漢 字" in p.message for p in report.warnings)


def test_no_data_file_gives_one_output(ws):
    eng = ws.engine("""
        fields: [{text: "Static {_n}/{_total}", box: [10, 10, 300, 30]}]
        output: {filename: "single.pdf"}
    """)
    assert len(eng.rows()) == 1
    doc, _ = render_first(eng)
    assert "Static 1/1" in doc[0].get_text()


def test_placeholder_without_data_is_reported(ws):
    eng = ws.engine("fields: [{text: '{Name}', box: [10, 10, 300, 30]}]")
    assert "needs a data file" in str(eng.check().errors[0])


def test_bad_template(ws, tmp_path):
    (ws.root / "notpdf.pdf").write_text("hello")
    with pytest.raises(TemplateError):
        ws.engine("template: notpdf.pdf\nfields: []")
    with pytest.raises(TemplateError, match="not found"):
        ws.engine("template: nothere.pdf\nfields: []")


def test_output_page_selection(ws):
    eng = ws.engine("""
        fields: [{text: "x", box: [10, 40, 100, 20]}]
        output: {pages: 1}
    """)
    doc, _ = render_first(eng)
    assert doc.page_count == 1
    doc, _ = render_first(eng, for_output=False)
    assert doc.page_count == 2


def test_disabled_fields_are_ignored(ws):
    eng = ws.engine("""
        fields:
          - {id: on, text: "ON", box: [10, 40, 100, 20]}
          - {id: off, enabled: false, text: "{Nope}", page: 9, box: [10, 80, 100, 20]}
    """)
    assert eng.check().ok
    doc, _ = render_first(eng)
    assert "ON" in doc[0].get_text()


def test_one_file_name_for_every_card_is_one_note(ws):
    rows = [["Name", "City"]] + [[f"Guest {i}", "Surat"] for i in range(8)]
    from conftest import write_csv
    write_csv(ws.root / "many.csv", rows)
    eng = ws.engine("""
        data: {file: many.csv}
        fields: [{text: "{Name}", box: [20, 40, 300, 30]}]
        output: {filename: "card.pdf"}
    """)
    notes = [p.message for p in eng.check().problems]
    assert notes == ["8 cards get the same file name ‘card.pdf’, so they are saved as ‘card (2).pdf’, ‘card (3).pdf’ … "
                     "Put a column such as {Name} in the file name for each card"]


def test_names_in_messages_are_quoted_on_one_line(ws):
    from conftest import write_csv
    write_csv(ws.root / "odd.csv", [["Name"], ["D'Souza Family\nand friends of the family from Surat"]])
    eng = ws.engine("""
        data: {file: odd.csv}
        fields: [{text: "{Name}", size: 30, box: [20, 40, 160, 20], if_too_long: shrink, min_size: 2}]
    """)
    msg = eng.check().problems[0].message
    assert msg.startswith("‘D'Souza Family and friends of the family from Surat’ was made smaller") and "\\n" not in msg


# A name in each writing system the README lists, and a word of the name of the font made for it
# that the card must carry (the built-in fonts: no font chosen).
SCRIPTS = [
    ("Latin", "Bà Nguyễn Thị Hương", "Charis"), ("Devanagari", "श्रीमती क्षितिज त्रिवेदी", "Devanagari"),
    ("Bengali", "শ্রীমতী ঋতুপর্ণা চক্রবর্তী", "Bengali"), ("Gujarati", "શ્રીમતી ક્ષિતિજા ત્રિવેદી", "Gujarati"),
    ("Gurmukhi", "ਹਰਪ੍ਰੀਤ ਕੌਰ", "Gurmukhi"), ("Odia", "ଲକ୍ଷ୍ମୀପ୍ରିୟା ମହାପାତ୍ର", "Oriya"),
    ("Tamil", "லக்ஷ்மி ஸ்ரீநிவாசன்", "Tamil"), ("Telugu", "లక్ష్మి శ్రీనివాస్", "Telugu"),
    ("Kannada", "ಲಕ್ಷ್ಮಿ ಕೃಷ್ಣಮೂರ್ತಿ", "Kannada"), ("Malayalam", "ലക്ഷ്മി കൃഷ്ണൻ", "Malayalam"),
    ("Sinhala", "නිමාලි පෙරේරා", "Sinhala"), ("Arabic", "فاطمة الزهراء", "Arabic"), ("Urdu", "عائشہ خان", "Arabic"),
    ("Hebrew", "שרה כהן", "Hebrew"), ("Chinese", "王小明", "Fallback"), ("Japanese", "山田 さくら", "Fallback"),
    ("Korean", "김민준", "Fallback"), ("Thai", "สมศรี ใจดี", "Thai"), ("Lao", "ສົມພອນ", "Lao"), ("Khmer", "សុខា", "Khmer"),
    ("Burmese", "အောင်စန်းစုကြည်", "Myanmar"), ("Tibetan", "བཀྲ་ཤིས་བདེ་ལེགས", "Tibetan"),
    ("Cyrillic", "Анна Петрова", "Charis"), ("Greek", "Ελένη Παπαδοπούλου", "Charis"),
    ("Armenian", "Անի Պետրոսյան", "Armenian"), ("Georgian", "ნინო ბერიძე", "Georgian"), ("Ethiopic", "አበበች ተሰማ", "Ethiopic"),
    ("Cherokee", "ᏣᎳᎩ", "Cherokee"), ("Ol Chiki", "ᱥᱟᱱᱛᱟᱲᱤ", "Ol Chiki"), ("Meitei", "ꯃꯩꯇꯩꯂꯣꯟ", "Meetei"),
]


@pytest.mark.parametrize("script, name, font", SCRIPTS, ids=[s[0] for s in SCRIPTS])
def test_a_name_in_any_script_is_printed_in_a_font_made_for_it(ws, script, name, font):
    from conftest import write_csv
    write_csv(ws.root / "world.csv", [["Name"], [name]])
    eng = ws.engine("""
        data: {file: world.csv}
        fields: [{id: name, text: "{Name}", size: 20, align: center, box: [20, 60, 380, 40]}]
    """)
    assert eng.check().problems == []
    n, row = eng.rows()[0]
    doc, problems = eng.render(row, n)
    assert problems == []
    fonts = {f[3].split("+")[-1] for f in doc[0].get_fonts()}
    assert any(font in f for f in fonts), f"{script}: no font for it among {sorted(fonts)}"


def test_a_box_with_the_same_words_for_every_guest_warns_once(ws):
    """Words typed on the card (not from the guest list) give one warning, not one per guest."""
    project = ws.project("""
        data: {file: guests.csv}
        fields:
          - {id: couple, text: "Anaya and Rohan", box: [20, 20, 120, 30], size: 30, if_too_long: shrink}
          - {id: who, text: "{Name}", box: [20, 60, 300, 20], size: 14}
    """)
    with Engine(project) as engine:
        report = engine.check()
    couple = [p for p in report.warnings if p.field == "couple"]
    assert len(engine.table.rows) > 1 and len(couple) == 1 and couple[0].row is None
