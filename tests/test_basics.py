"""Small building blocks: selections, placeholders, names, colours, conditions."""

import pytest

from invitekit import placeholders, selection
from invitekit.colors import parse_color, to_rgb
from invitekit.conditions import evaluate
from invitekit.models import Condition
from invitekit.naming import UniqueNames, safe_filename


# --------------------------------------------------------------------------- selection
@pytest.mark.parametrize("spec, expected", [
    (3, [2]),
    (-1, [5]),
    ("all", [0, 1, 2, 3, 4, 5]),
    ("first", [0]),
    ("last", [5]),
    ("2-4", [1, 2, 3]),
    ("5-", [4, 5]),
    ("1,4,6", [0, 3, 5]),
    ([1, "3-4", 1], [0, 2, 3]),
    ("odd", [0, 2, 4]),
    ("even", [1, 3, 5]),
])
def test_page_selection(spec, expected):
    assert selection.resolve(spec, 6) == expected


@pytest.mark.parametrize("spec, message", [
    (0, "starts at 1"),
    (7, "page 7 does not exist"),
    ("x", "not understood"),
    ("4-2", "backwards"),
    ("1,,2", "empty"),
])
def test_page_selection_errors(spec, message):
    with pytest.raises(ValueError, match=message):
        selection.resolve(spec, 6)


def test_row_selection_uses_spreadsheet_numbers():
    numbers = [2, 3, 5, 6]  # row 4 was blank
    assert selection.resolve_rows(5, numbers) == [2]
    assert selection.resolve_rows("3-5", numbers) == [1, 2]
    assert selection.resolve_rows("first", numbers) == [0]
    assert selection.resolve_rows(-1, numbers) == [3]
    with pytest.raises(ValueError, match="row 4 has no data .*2–6"):
        selection.resolve_rows(4, numbers)
    with pytest.raises(ValueError, match="no data rows between 10 and 12"):
        selection.resolve_rows("10-12", numbers)


# --------------------------------------------------------------------------- placeholders
def test_placeholder_names_and_fill():
    t = "{Full Name} from {City} — {{literal}} {Full Name}"
    assert placeholders.names(t) == ["Full Name", "City"]
    f = placeholders.fill(t, {"Full Name": "Asha", "City": ""})
    assert f.text == "Asha from  — {literal} Asha"
    assert f.empty == ["City"] and f.missing == []
    f = placeholders.fill("{Nope}", {})
    assert f.missing == ["Nope"]


def test_placeholder_escape_applies_to_values_only():
    f = placeholders.fill("<b>{Name}</b>", {"Name": "A & <B>"}, escape=lambda s: s.replace("&", "&amp;").replace("<", "&lt;"))
    assert f.text == "<b>A &amp; &lt;B></b>"


@pytest.mark.parametrize("bad", ["{Name", "Name}", "{}", "a { b"])
def test_placeholder_syntax_errors(bad):
    with pytest.raises(ValueError):
        placeholders.check_syntax(bad)


def test_gujarati_column_names():
    assert placeholders.fill("{પૂરું નામ}", {"પૂરું નામ": "મનોજ"}).text == "મનોજ"


def test_url_option_makes_values_safe_inside_links():
    link = "https://docs.google.com/forms/d/e/X/viewform?usp=pp_url&entry.1={Full Name|url}&entry.2={City | URL}"
    assert placeholders.names(link) == ["Full Name", "City"]
    f = placeholders.fill(link, {"Full Name": "Asha & Ravi Patel", "City": "સુરત"})
    assert f.text == ("https://docs.google.com/forms/d/e/X/viewform?usp=pp_url"
                      "&entry.1=Asha%20%26%20Ravi%20Patel&entry.2=%E0%AA%B8%E0%AB%81%E0%AA%B0%E0%AA%A4")
    # a | that is not followed by a known option is part of the column name, as before
    assert placeholders.names("{Bride|Groom}") == ["Bride|Groom"]
    assert placeholders.fill("{Bride|Groom}", {"Bride|Groom": "Bride"}).text == "Bride"
    assert placeholders.fill("{Name|url}", {}).missing == ["Name"]


# --------------------------------------------------------------------------- file names
@pytest.mark.parametrize("raw, expected", [
    ("Ram Patel 2 from ABC Family", "Ram Patel 2 from ABC Family.pdf"),  # digits & capitals kept
    ("વિઠલભાઈ vk from કૃષ્ણભાઈ પટેલ પરિવાર.pdf", "વિઠલભાઈ vk from કૃષ્ણભાઈ પટેલ પરિવાર.pdf"),
    ('a<b>c:d"e/f\\g|h?i*j', "abcdefghij.pdf"),
    ("two   spaces\tand tab", "two spaces and tab.pdf"),
    ("  trailing dots... ", "trailing dots.pdf"),
    ("CON", "_CON.pdf"),
    ("x.PDF", "x.pdf"),
    ("???", ""),
])
def test_safe_filename(raw, expected):
    assert safe_filename(raw) == expected


def test_unique_names_ignore_case():
    u = UniqueNames()
    assert u.take("Asha.pdf") == "Asha.pdf"
    assert u.take("asha.pdf") == "asha (2).pdf"
    assert u.take("Asha.pdf") == "Asha (3).pdf"


# --------------------------------------------------------------------------- colours
@pytest.mark.parametrize("raw, expected", [
    ("#ff0000", "#FF0000"), ("F00", "#FF0000"), ("red", "#FF0000"), ("Maroon", "#800000"),
    ("rgb(27, 107, 58)", "#1B6B3A"),
])
def test_colors(raw, expected):
    assert parse_color(raw) == expected


@pytest.mark.parametrize("bad", ["#12", "rgb(300,0,0)", "reddish", ""])
def test_bad_colors(bad):
    with pytest.raises(ValueError, match="not a colour"):
        parse_color(bad)


def test_to_rgb():
    assert to_rgb("#FF8000") == (1.0, 128 / 255, 0.0)


# --------------------------------------------------------------------------- conditions
def C(**kw):
    return Condition.model_validate(kw)


def test_conditions():
    row = {"Family": "Yes", "Side": "Bride", "Note": ""}
    assert evaluate(C(column="Family", equals="yes", ignore_case=True), row)
    assert not evaluate(C(column="Family", equals="yes"), row)
    assert evaluate(C(column="Side", **{"in": ["Bride", "Groom"]}), row)
    assert evaluate(C(column="Side", not_in=["Groom"]), row)
    assert evaluate(C(column="Note", empty=True), row)
    assert evaluate(C(column="Side", contains="rid"), row)
    assert evaluate(C(all=[{"column": "Side", "equals": "Bride"}, {"column": "Note", "empty": True}]), row)
    assert evaluate(C(any=[{"column": "Side", "equals": "Groom"}, {"column": "Family", "not_equals": "no"}]), row)
    assert evaluate(C(**{"not": {"column": "Side", "equals": "Groom"}}), row)
    assert evaluate(C(column="Missing", empty=True), row)  # unknown column reads as blank


@pytest.mark.parametrize("bad", [
    {"column": "A"},
    {"column": "A", "equals": "x", "empty": True},
    {"equals": "x"},
    {"column": "A", "equals": "x", "all": [{"column": "B", "empty": True}]},
])
def test_condition_validation(bad):
    with pytest.raises(ValueError):
        Condition.model_validate(bad)
