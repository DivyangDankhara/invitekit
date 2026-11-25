"""Project settings loading/validation and spreadsheet reading."""

import datetime as dt

import openpyxl
import pytest

from invitekit import (
    DataError,
    ProjectError,
    TextField,
    dump_project,
    project_from_dict,
    project_from_yaml,
    read_table,
)


def test_minimal_project_and_defaults():
    p = project_from_yaml("template: t.pdf\nfields:\n  - text: Hi\n    box: [1, 2, 3, 4]\n")
    f = p.fields[0]
    assert isinstance(f, TextField)
    assert (f.id, f.type, f.pages) == ("field_1", "text", 1)
    assert (f.box.x, f.box.y, f.box.width, f.box.height) == (1, 2, 3, 4)
    assert p.units == "pt" and p.output.folder == "output"


def test_page_alias_and_lists():
    p = project_from_yaml("template: t.pdf\nfields:\n  - {text: a, page: 2, box: [0,0,1,1]}\n"
                          "  - {text: b, pages: [1, '3-4'], box: [0,0,1,1]}\n")
    assert p.fields[0].pages == 2 and p.fields[1].pages == [1, "3-4"]


def _errors(text: str) -> str:
    with pytest.raises(ProjectError) as e:
        project_from_yaml(text)
    return str(e.value)


def test_unknown_setting_suggests_spelling():
    msg = _errors("template: t.pdf\nfields:\n  - {id: name, text: a, box: [0,0,1,1], colour: red}\n")
    assert "unknown setting 'colour'" in msg and "did you mean 'color'" in msg and "#1 (name)" in msg


def test_unquoted_hex_colour_is_caught():
    msg = _errors("template: t.pdf\ndefaults:\n  color: #FF0000\n")
    assert "line 3" in msg and "quotes" in msg


def test_missing_required_and_bad_values():
    msg = _errors("fields:\n  - {text: a, box: [0, 0, -1, 5], align: middle, size: 0}\n")
    assert "'template' is required" in msg
    assert "width" in msg and "align" in msg and "size" in msg


@pytest.mark.parametrize("body, message", [
    ("defaults: {font: nope}", "font 'nope' is not listed under 'fonts'"),
    ("fields:\n  - {text: a, box: [0,0,1,1], style: big}", "style 'big' is not listed"),
    ("fields:\n  - {id: x, text: a, box: [0,0,1,1]}\n  - {id: x, text: b, box: [0,0,1,1]}", "two fields are called 'x'"),
    ("fields:\n  - {type: circle, box: [0,0,1,1]}", "unknown field type"),
    ("fields:\n  - {type: rect, box: [0,0,1,1], fill: null}", "needs a fill or a border"),
    ("output: {per_row: false}", "nothing would be written"),
    ("version: 99", "settings version 99"),
    ("fields:\n  - {text: '{Name', box: [0,0,1,1]}", "unmatched"),
    ("fields:\n  - {text: a, box: [0,0,1,1], page: 0}", "starts at 1"),
])
def test_cross_checks(body, message):
    assert message in _errors("template: t.pdf\n" + body + "\n")


def test_yes_no_on_off_stay_text():
    p = project_from_yaml("template: t.pdf\nfields:\n  - {id: off, text: no, box: [0,0,1,1], enabled: true,"
                          " show_if: {column: Family, equals: yes}}\n")
    f = p.fields[0]
    assert (f.id, f.text, f.enabled, f.show_if.equals) == ("off", "no", True, "yes")


def test_not_yaml_and_empty():
    assert "not valid YAML" in _errors("template: [unclosed\n")
    assert "empty" in _errors("")


def test_dump_roundtrip():
    src = {
        "template": "card.pdf",
        "units": "mm",
        "fonts": {"guj": "NotoSansGujarati-Regular.ttf"},
        "styles": {"big": {"size": 20, "color": "maroon"}},
        "fields": [
            {"id": "n", "text": "{Name}", "box": [1, 2, 3, 4], "style": "big", "font": "guj",
             "show_if": {"column": "Side", "in": ["A", "B"]}},
            {"id": "q", "type": "qr", "data": "{Map}", "box": [0, 0, 9, 9], "if_empty": "skip"},
        ],
        "output": {"filename": "{Name}.pdf", "combined": "all.pdf"},
    }
    p = project_from_dict(src)
    again = project_from_yaml(dump_project(p))
    assert again.model_dump() == p.model_dump()
    assert again.styles["big"].color == "#800000"
    assert again.fields[0].show_if.in_ == ["A", "B"]


def test_json_schema_available_for_a_ui():
    from invitekit import Project

    schema = Project.model_json_schema()
    assert "fields" in schema["properties"] and "$defs" in schema


# --------------------------------------------------------------------------- data
def test_read_excel_values_and_options(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Guests"
    ws.append(["title row, not the header"])
    ws.append(["Name", "No", "Price", "Date", "Name", None])
    ws.append(["Asha", 11, 2.5, dt.datetime(2025, 11, 16), "x", None])
    ws.append([None, None, None, None, None])  # blank row is skipped
    ws.append(["  Bharat  ", 12.0, None, dt.date(2025, 1, 2), None, None])
    wb.create_sheet("Other")
    wb.save(tmp_path / "g.xlsx")
    t = read_table(tmp_path / "g.xlsx", sheet="Guests", header_row=2)
    assert t.columns == ["Name", "No", "Price", "Date", "Name (2)"]
    assert [r.number for r in t.rows] == [3, 5]
    assert t.rows[0].values == {"Name": "Asha", "No": "11", "Price": "2.5", "Date": "2025-11-16", "Name (2)": "x"}
    assert t.rows[1].values["Name"] == "Bharat" and t.rows[1].values["No"] == "12"
    with pytest.raises(DataError, match="no row 1"):
        read_table(tmp_path / "g.xlsx", sheet=2)  # the empty second sheet
    with pytest.raises(DataError, match="no sheet called 'Nope'"):
        read_table(tmp_path / "g.xlsx", sheet="Nope")
    with pytest.raises(DataError, match="no sheet 5"):
        read_table(tmp_path / "g.xlsx", sheet=5)


def test_read_csv_tsv_and_errors(tmp_path):
    (tmp_path / "a.csv").write_text("﻿Name,City\nમનોજ,Surat\n", encoding="utf-8")
    t = read_table(tmp_path / "a.csv")
    assert t.columns == ["Name", "City"] and t.rows[0].values["Name"] == "મનોજ" and t.rows[0].number == 2
    (tmp_path / "b.tsv").write_text("A\tB\n1\t2\n", encoding="utf-8")
    assert read_table(tmp_path / "b.tsv").rows[0].values == {"A": "1", "B": "2"}
    (tmp_path / "c.xls").write_bytes(b"x")
    with pytest.raises(DataError, match="save as .xlsx"):
        read_table(tmp_path / "c.xls")
    (tmp_path / "d.csv").write_bytes("Name\nRené\n".encode("cp1252"))
    with pytest.raises(DataError, match="CSV UTF-8"):
        read_table(tmp_path / "d.csv")
    assert read_table(tmp_path / "d.csv", encoding="cp1252").rows[0].values["Name"] == "René"
    with pytest.raises(DataError, match="not found"):
        read_table(tmp_path / "missing.csv")
