"""The guest list helper: contacts from a phone, duplicate warnings, saving back to Excel/CSV."""

import csv
import io
import time

import openpyxl
import pytest
from fastapi.testclient import TestClient

from invitekit.build import build
from invitekit.data import read_table
from invitekit.guests import (
    GuestListError, GuestRow, guest_warnings, load_guests, name_key, parse_vcf, read_contacts, save_guests,
)
from invitekit.ui import create_app
from invitekit.whatsapp import append_log, plan_sends

# ---------------------------------------------------------------- contacts from a phone

ANDROID_VCF = (  # vCard 2.1 as Android exports it: Gujarati in quoted-printable, a soft line break
    "BEGIN:VCARD\r\n"
    "VERSION:2.1\r\n"
    "N;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=E0=AA=AA=E0=AA=9F=E0=AB=87=E0=AA=B2;=E0=AA=B0=E0=AA=AE=E0=AB=87=E0=AA=B6;;;\r\n"
    "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=E0=AA=B0=E0=AA=AE=E0=AB=87=E0=AA=B6=20=E0=AA=AA=E0=AA=9F=\r\n"
    "=E0=AB=87=E0=AA=B2\r\n"
    "TEL;HOME:0261 2345678\r\n"
    "TEL;CELL;PREF:+91 98765 43210\r\n"
    "TEL;CELL:098765-43210\r\n"
    "PHOTO;ENCODING=BASE64;JPEG:/9j/4AAQSkZJRgABAQAAAQABAAD\r\n"
    " /2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw==\r\n"
    "\r\n"
    "END:VCARD\r\n"
    "BEGIN:VCARD\r\n"
    "VERSION:2.1\r\n"
    "N:Shah;Bharat;;;\r\n"
    "TEL;CELL:9876543211\r\n"
    "TEL;FAX:0261 999999\r\n"
    "END:VCARD\r\n"
)

IPHONE_VCF = """BEGIN:VCARD
VERSION:3.0
N:Mehta;Chirag;;;
FN:Chirag Mehta\\, CA
ORG:Mehta & Co;Accounts
item1.TEL;type=CELL;type=VOICE;type=pref:+1 (555) 010-9999
END:VCARD
BEGIN:VCARD
VERSION:4.0
FN:Dipa Office
TEL;VALUE=uri;TYPE="voice,cell":tel:+91-99999-11111
END:VCARD
BEGIN:VCARD
VERSION:3.0
ORG:Sharma Caterers
TEL;TYPE=WORK:0261-555555
END:VCARD
BEGIN:VCARD
VERSION:3.0
FN:No Number
END:VCARD
"""


def test_android_contacts_with_gujarati_names():
    contacts = parse_vcf(ANDROID_VCF)
    assert [c.name for c in contacts] == ["રમેશ પટેલ", "Bharat Shah"]
    # mobile numbers first; the same number written twice is kept once; fax numbers are left out
    assert contacts[0].phones == ["+91 98765 43210", "0261 2345678"]
    assert contacts[1].phones == ["9876543211"]


def test_iphone_and_google_contacts():
    contacts = parse_vcf(IPHONE_VCF)
    assert [c.name for c in contacts] == ["Chirag Mehta, CA", "Dipa Office", "Sharma Caterers", "No Number"]
    assert contacts[0].phones == ["+1 (555) 010-9999"]
    assert contacts[1].phones == ["+91-99999-11111"]
    assert contacts[3].phones == []


def test_google_contacts_csv_and_plain_spreadsheets(tmp_path):
    google = io.StringIO()
    csv.writer(google).writerows([
        ["First Name", "Middle Name", "Last Name", "Phone 1 - Label", "Phone 1 - Value", "Phone 2 - Value"],
        ["Asha", "", "Patel", "Mobile", "+91 98765 43210 ::: +91 98765 00000", "0261 222"],
        ["", "", "", "", "9999911111", ""],
    ])
    contacts = read_contacts("contacts.csv", google.getvalue().encode("utf-8"))
    assert [(c.name, c.phones) for c in contacts] == [
        ("Asha Patel", ["+91 98765 43210", "+91 98765 00000", "0261 222"]), ("", ["9999911111"])]

    wb = openpyxl.Workbook()
    wb.active.append(["Guest", "Mobile No", "City"])
    wb.active.append(["Farhan", 9876543212, "Surat"])
    wb.save(tmp_path / "list.xlsx")
    contacts = read_contacts("list.xlsx", (tmp_path / "list.xlsx").read_bytes())
    assert [(c.name, c.phones) for c in contacts] == [("Farhan", ["9876543212"])]

    with pytest.raises(GuestListError, match="contacts file"):
        read_contacts("photo.jpg", b"\xff\xd8")


# ---------------------------------------------------------------- warnings

def test_name_key_ignores_titles_spacing_and_bhai():
    assert name_key("Shri Rameshbhai  Patel") == name_key("ramesh patel") == "rameshpatel"
    assert name_key("શ્રી રમેશભાઈ પટેલ") == name_key("રમેશ પટેલ")
    assert name_key("Asha") != name_key("Usha")


def test_warnings_for_numbers_and_names():
    columns = ["Name", "Phone"]
    rows = [
        {"Name": "Ramesh Patel", "Phone": "98765 43210"},
        {"Name": "Rakesh Patel", "Phone": "+91 98765-43211"},  # different person: one letter changed
        {"Name": "Rameshbhai Patel", "Phone": "09876543210"},  # same person, same number
        {"Name": "Bharat", "Phone": "12"},
        {"Name": "Bharath", "Phone": ""},  # typed with an extra letter
        {"Name": "", "Phone": ""},
    ]
    w = guest_warnings(columns, rows, phone_col="Phone", country_code="91")
    assert w[0] == ["Same number as Rameshbhai Patel (#3)", "Same name as Rameshbhai Patel (#3)"]
    assert w[1] == []
    assert w[2] == ["Same number as Ramesh Patel (#1)", "Same name as Ramesh Patel (#1)"]
    assert w[3] == ["‘12’ does not look like a phone number", "Name looks like Bharath (#5)"]
    assert w[4] == ["No phone number", "Name looks like Bharat (#4)"]
    assert w[5] == []  # an empty row is not a guest


def test_numbers_that_would_go_to_the_wrong_person_are_flagged():
    rows = [{"Name": "Asha", "Phone": "૯૮૭૬૫ ૪૩૨૧૦"}, {"Name": "Bina", "Phone": "9.88E+09"}, {"Name": "Chirag", "Phone": "98765432101"}]
    w = guest_warnings(["Name", "Phone"], rows, phone_col="Phone", country_code="91")
    assert w[0] == []  # Gujarati digits are a good number
    assert w[1] == ["‘9.88E+09’ was shortened by Excel and its last digits are lost: type the whole number again"]
    assert w[2][0].startswith("‘98765432101’ has 11 digits")


def test_warnings_list_everyone_who_shares_a_name_or_number_once():
    rows = [{"Name": "Asha Patel", "Phone": "98765 43210"}, {"Name": "Asha Patel", "Phone": "98765 43211"},
            {"Name": "Ashaben Patel", "Phone": "98765 43212"}, {"Name": "Ravi", "Phone": "98765 43210"},
            {"Name": "Mina", "Phone": "+91 98765 43210"}]
    w = guest_warnings(["Name", "Phone"], rows, phone_col="Phone")
    assert w[0] == ["Same number as Ravi (#4) and Mina (#5)", "Same name as Asha Patel (#2) and Ashaben Patel (#3)"]
    assert w[1] == ["Same name as Asha Patel (#1) and Ashaben Patel (#3)"]
    assert w[2] == ["Same name as Asha Patel (#1, #2)"]


# ---------------------------------------------------------------- saving


def _project(ws, data_line="data: {file: guests.csv}"):
    return ws.project(f"""
        {data_line}
        fields:
          - {{id: name, text: "{{Name}}", box: [20, 40, 300, 30]}}
        output: {{filename: "{{Name}}.pdf"}}
    """)


def _edit(project, change):
    """Load the list, let ``change`` edit the rows, save it, and read the file back."""
    g = load_guests(project)
    rows = [GuestRow(r["number"], dict(r["values"])) for r in g["rows"]]
    columns = list(g["columns"])
    rows, columns = change(rows, columns) or (rows, columns)
    save_guests(project, columns, rows, g["version"], backup=True)
    d = project.data
    return read_table(project.resolve(d.file), d.sheet, d.header_row)


def test_csv_edit_add_delete_and_new_column(ws):
    project = _project(ws)
    original = (ws.root / "guests.csv").read_bytes()

    def change(rows, columns):
        rows[0].values["City"] = "Vadodara"  # Asha moves
        del rows[1]  # Bharat is removed
        for r in rows:
            r.values["સહપરિવાર"] = "હા" if r.values["Name"] == "Asha" else ""
        rows.append(GuestRow(None, {"Name": "નવીન", "City": "Anand", "Family": "", "સહપરિવાર": "હા"}))
        rows.append(GuestRow(None, {"Name": "  ", "City": ""}))  # empty: dropped
        return rows, columns + ["સહપરિવાર"]

    table = _edit(project, change)
    assert table.columns == ["Name", "City", "Family", "સહપરિવાર"]
    assert [(r.number, r.values["Name"], r.values["City"], r.values["સહપરિવાર"]) for r in table.rows] == [
        (2, "Asha", "Vadodara", "હા"), (3, "મનોજભાઇ રોયલ", "Rajkot", ""), (4, "નવીન", "Anand", "હા")]
    assert (ws.root / "guests.csv").read_bytes().startswith(b"\xef\xbb\xbf")  # Excel shows Gujarati correctly
    assert (ws.root / "guests.csv.bak").read_bytes() == original


def test_xlsx_keeps_formatting_formulas_and_other_sheets(ws):
    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = "List"
    sheet.append(["Wedding guests"])  # a title row above the column names
    sheet.append(["Name", "Phone", "Seats", "Total"])
    sheet.append(["Asha", 9876543210, 2, "=C3*100"])
    sheet.append(["Bharat", "+44 7700 900123", 3, "=C4*100"])
    sheet.append(["Chirag", None, 1, "=C5*100"])
    sheet["A3"].font = openpyxl.styles.Font(bold=True, color="FF0000")
    wb.create_sheet("Notes")["A1"] = "keep me"
    wb.save(ws.root / "guests.xlsx")
    project = _project(ws, "data: {file: guests.xlsx, sheet: List, header_row: 2}")

    def change(rows, columns):
        rows[0].values["Seats"] = "4"
        rows[0].values["Phone"] = "9876543219"
        del rows[1]  # Bharat
        rows.append(GuestRow(None, {"Name": "Dipa", "Phone": "+91 99999 11111"}))
        return rows, columns + ["Title"]

    _edit(project, change)
    wb = openpyxl.load_workbook(ws.root / "guests.xlsx")
    s = wb["List"]
    assert s["A1"].value == "Wedding guests" and s["E2"].value == "Title"
    assert [c.value for c in s[3]] == ["Asha", 9876543219, 4, "=C3*100", None]  # numbers stay numbers
    assert s["A3"].font.bold and s["A3"].font.color.rgb == "00FF0000"
    assert [c.value for c in s[4]][:3] == ["Chirag", None, 1]  # moved up into Bharat's place
    assert [c.value for c in s[5]][:2] == ["Dipa", "+91 99999 11111"]
    assert s.max_row == 5 and wb["Notes"]["A1"].value == "keep me"


def test_a_column_already_in_a_csv_file_can_be_removed(ws):
    project = _project(ws)

    def change(rows, columns):
        rows[0].values["City"] = "Vadodara"  # an edit in a column that stays
        return rows, [c for c in columns if c != "City"]

    table = _edit(project, change)
    assert table.columns == ["Name", "Family"]
    assert [(r.values["Name"], r.values["Family"]) for r in table.rows][0] == ("Asha", "yes")
    assert "Surat" not in (ws.root / "guests.csv").read_text(encoding="utf-8-sig")
    assert "City" in (ws.root / "guests.csv.bak").read_text(encoding="utf-8-sig")  # the copy from before keeps it


def test_a_column_already_in_an_excel_file_can_be_removed_while_another_is_added(ws):
    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = "List"
    sheet.append(["Name", "Phone", "Seats", "Note"])
    sheet.append(["Asha", 9876543210, 2, "veg"])
    sheet.append(["Bharat", "+44 7700 900123", 3, ""])
    wb.create_sheet("Notes")["A1"] = "keep me"
    wb.save(ws.root / "guests.xlsx")
    project = _project(ws, "data: {file: guests.xlsx, sheet: List}")

    def change(rows, columns):
        rows[1].values["Note"] = "late"
        for r in rows:
            r.values["Side"] = "Bride"
        rows.append(GuestRow(None, {"Name": "Dipa", "Phone": "99999 11111", "Seats": "1", "Note": "", "Side": "Groom"}))
        return rows, ["Name", "Seats", "Note", "Side"]  # Phone removed, Side added

    table = _edit(project, change)
    assert table.columns == ["Name", "Seats", "Note", "Side"]
    s = openpyxl.load_workbook(ws.root / "guests.xlsx")["List"]
    assert [c.value for c in s[1]] == ["Name", "Seats", "Note", "Side"]
    assert [c.value for c in s[2]] == ["Asha", 2, "veg", "Bride"]
    assert [c.value for c in s[3]] == ["Bharat", 3, "late", "Bride"]
    assert [c.value for c in s[4]] == ["Dipa", "1", None, "Groom"]
    assert openpyxl.load_workbook(ws.root / "guests.xlsx")["Notes"]["A1"].value == "keep me"


def test_refuses_when_the_file_changed_meanwhile(ws):
    project = _project(ws)
    g = load_guests(project)
    with (ws.root / "guests.csv").open("a", encoding="utf-8") as fh:
        fh.write("Edited in Excel,,\n")
    with pytest.raises(GuestListError, match="changed outside InviteKit"):
        save_guests(project, g["columns"], [GuestRow(r["number"], r["values"]) for r in g["rows"]], g["version"])
    with pytest.raises(GuestListError, match="cannot be renamed"):
        g = load_guests(project)
        save_guests(project, ["Name", "Town", "Family"], [], g["version"])
    with pytest.raises(GuestListError, match="cannot contain"):
        save_guests(project, g["columns"] + ["{x}"], [], g["version"])


def test_a_new_list_is_made_when_there_is_none(ws):
    project = ws.project("""
        fields: []
    """)
    g = load_guests(project)
    assert g["file"] is None and g["new_file"] == "guests.xlsx" and g["rows"] == []
    path = save_guests(project, ["Name", "Phone"], [GuestRow(None, {"Name": "Asha", "Phone": "98765 43210"})], None)
    assert path.name == "guests.xlsx"
    assert [r.values for r in read_table(path).rows] == [{"Name": "Asha", "Phone": "98765 43210"}]


# ---------------------------------------------------------------- the cards stay with the right guest

def test_a_card_is_not_sent_after_the_guest_list_changed(ws):
    project = ws.project("""
        data: {file: guests.csv}
        fields:
          - {id: name, text: "{Name}", box: [20, 40, 300, 30]}
        output: {filename: "{_n}.pdf"}
        whatsapp: {phone: "{City}"}
    """)
    (ws.root / "guests.csv").write_text("Name,City,Note\nAsha,98765 43210,\nBharat,98765 43211,\n", encoding="utf-8")
    build(project)
    items = plan_sends(project, read_table(ws.root / "guests.csv"))
    assert [i.status for i in items] == ["ready", "ready"]
    append_log(project.resolve("output"), items[0], "sent")

    # a column the card does not print can change freely
    (ws.root / "guests.csv").write_text("Name,City,Note\nAsha,98765 43210,vegetarian\nBharat,98765 43211,\n", encoding="utf-8")
    assert [i.status for i in plan_sends(project, read_table(ws.root / "guests.csv"))] == ["sent", "ready"]

    # Asha is removed: Bharat moves up into her row and would get her PDF, so he is held back
    (ws.root / "guests.csv").write_text("Name,City,Note\nBharat,98765 43211,\n", encoding="utf-8")
    item = plan_sends(project, read_table(ws.root / "guests.csv"))[0]
    assert item.status == "problem" and "card out of date" in item.problem
    build(project)
    item = plan_sends(project, read_table(ws.root / "guests.csv"))[0]
    assert item.status == "ready" and item.file.name == "1.pdf"  # Asha's "sent" did not pass to him


def test_sent_follows_the_guest_to_another_row(ws):
    project = ws.project("""
        data: {file: guests.csv}
        fields:
          - {id: name, text: "{Name}", box: [20, 40, 300, 30]}
        output: {filename: "{Name}.pdf"}
        whatsapp: {phone: "{City}"}
    """)
    (ws.root / "guests.csv").write_text("Name,City\nAsha,98765 43210\nBharat,98765 43211\n", encoding="utf-8")
    build(project)
    bharat = plan_sends(project, read_table(ws.root / "guests.csv"))[1]
    append_log(project.resolve("output"), bharat, "sent")
    (ws.root / "guests.csv").write_text("Name,City\nBharat,98765 43211\n", encoding="utf-8")
    build(project)
    assert plan_sends(project, read_table(ws.root / "guests.csv"))[0].status == "sent"


# ---------------------------------------------------------------- the editor's API

TOKEN = "test-token"


@pytest.fixture
def client(ws):
    _project(ws)
    app = create_app(ws.root, token=TOKEN, allowed_hosts=("testserver",))
    with TestClient(app) as c:
        c.headers["X-Invitekit-Token"] = TOKEN
        c.post("/api/open", json={"path": "project.yaml"})
        yield c


def test_api_load_check_import_and_save(client, ws):
    g = client.get("/api/guests").json()
    assert g["file"] == "guests.csv" and g["columns"] == ["Name", "City", "Family"] and g["tick"] == "હા"
    assert g["name_column"] == "Name" and g["phone_column"] is None

    check = client.post("/api/guests/check", json={
        "columns": ["Name", "Phone"], "phone_column": "Phone",
        "rows": [{"Name": "Asha", "Phone": "98765 43210"}, {"Name": "Asha", "Phone": "+91 9876543210"}]}).json()
    assert check["warnings"] == [["Same number as Asha (#2)", "Same name as Asha (#2)"],
                                 ["Same number as Asha (#1)", "Same name as Asha (#1)"]]

    res = client.post("/api/guests/import", data={"existing": '["9876543211"]'},
                      files={"file": ("contacts.vcf", ANDROID_VCF.encode("ascii"), "text/vcard")}).json()
    assert res["source"] == "contacts.vcf"
    assert [(c["name"], [p["known"] for p in c["phones"]]) for c in res["contacts"]] == [
        ("Bharat Shah", [True]), ("રમેશ પટેલ", [False, False])]
    assert not list(ws.root.glob("*.vcf"))  # the address book is not stored

    rows = g["rows"] + [{"number": None, "values": {"Name": "રમેશ પટેલ", "City": "", "Family": "", "Phone": "+91 98765 43210"}}]
    st = client.put("/api/guests", json={"version": g["version"], "columns": g["columns"] + ["Phone"], "rows": rows}).json()
    assert st["created"] is None
    assert st["state"]["columns"] == ["Name", "City", "Family", "Phone"] and len(st["state"]["rows"]) == 4

    again = client.put("/api/guests", json={"version": g["version"], "columns": g["columns"], "rows": []})
    assert again.status_code == 400 and "changed outside InviteKit" in again.json()["errors"][0]


def test_api_makes_a_guest_list_for_a_project_without_one(client, ws):
    project = client.get("/api/state").json()["project"]
    project["data"] = None
    client.put("/api/project", json={"project": project})
    g = client.get("/api/guests").json()
    assert g["file"] is None and g["new_file"] == "guests.xlsx"
    res = client.put("/api/guests", json={"version": None, "columns": ["Name", "Phone"],
                                          "rows": [{"number": None, "values": {"Name": "Asha", "Phone": "98765 43210"}}]}).json()
    assert res["created"] == "guests.xlsx" and (ws.root / "guests.xlsx").is_file()
    assert res["state"]["project"]["data"]["file"] == "guests.xlsx" and res["state"]["dirty"]
    assert [r["values"]["Name"] for r in res["state"]["rows"]] == ["Asha"]


def test_api_saving_reloads_what_the_card_shows(client, ws):
    g = client.get("/api/guests").json()
    rows = g["rows"]
    rows[0]["values"]["Name"] = "Asha Patel"
    time.sleep(0.01)
    st = client.put("/api/guests", json={"version": g["version"], "columns": g["columns"], "rows": rows}).json()["state"]
    assert st["rows"][0]["values"]["Name"] == "Asha Patel"
    assert client.get("/api/state").json()["rows"][0]["values"]["Name"] == "Asha Patel"



@pytest.mark.parametrize("kind", ["csv", "xlsx"])
def test_saving_as_you_type_reports_where_each_guest_is_now(ws, kind):
    from invitekit.guests import write_guests

    if kind == "xlsx":
        wb = openpyxl.Workbook()
        for r in read_table(ws.root / "guests.csv").columns, *([*r.values.values()] for r in read_table(ws.root / "guests.csv").rows):
            wb.active.append(list(r))
        wb.save(ws.root / "guests.xlsx")
    project = _project(ws, f"data: {{file: guests.{kind}}}")
    g = load_guests(project)
    rows = [GuestRow(r["number"], dict(r["values"])) for r in g["rows"]]  # Asha 2, Bharat 3, Manoj 4
    rows[1].values = {c: "" for c in g["columns"]}  # Bharat emptied: removed
    rows.insert(1, GuestRow(None, {"Name": "New One"}))
    rows.append(GuestRow(None, {"Name": "Last"}))
    rows.append(GuestRow(None, {"Name": ""}))
    path, numbers = write_guests(project, g["columns"], rows, g["version"])
    assert numbers == [2, 4, None, 3, 5, None]  # Manoj moved up into Bharat's row; new guests at the end
    table = read_table(path)
    assert {r.number: r.values["Name"] for r in table.rows} == {2: "Asha", 3: "મનોજભાઇ રોયલ", 4: "New One", 5: "Last"}


def test_progress_counts_guests_cards_and_sent(client, ws):
    from invitekit import load_project

    p = client.get("/api/progress").json()
    assert p["guests"] == 3 and p["has_list"] and p["fields"] == 1
    assert p["cards"] == {"made": 0, "stale": 0, "missing": 3, "total": 3} and p["sent"]["sent"] == 0
    build(load_project(ws.root / "project.yaml"))
    assert client.get("/api/progress").json()["cards"] == {"made": 3, "stale": 0, "missing": 0, "total": 3}
    g = client.get("/api/guests").json()
    g["rows"][0]["values"]["Name"] = "Asha Patel"
    saved = client.put("/api/guests", json={"version": g["version"], "columns": g["columns"], "rows": g["rows"]}).json()
    assert saved["numbers"] == [2, 3, 4] and saved["version"] != g["version"]
    assert client.get("/api/progress").json()["cards"] == {"made": 2, "stale": 1, "missing": 0, "total": 3}


def test_api_reads_an_uploaded_list_for_column_matching(client, ws):
    wb = openpyxl.Workbook()
    wb.active.append(["Guest Name", "Mobile No", "Village"])
    wb.active.append(["Asha", 9876543210, "Surat"])
    buf = io.BytesIO()
    wb.save(buf)
    res = client.post("/api/guests/read", files={"file": ("list.xlsx", buf.getvalue(), "application/octet-stream")}).json()
    assert res == {"source": "list.xlsx", "columns": ["Guest Name", "Mobile No", "Village"],
                   "rows": [{"Guest Name": "Asha", "Mobile No": "9876543210", "Village": "Surat"}]}
    assert not list(ws.root.glob("list.xlsx"))  # read in memory, not kept
    bad = client.post("/api/guests/read", files={"file": ("photo.jpg", b"\xff\xd8", "image/jpeg")})
    assert bad.status_code == 400 and "Excel" in bad.json()["errors"][0]


def test_home_lists_invitations_with_how_far_they_are(client, ws):
    from invitekit import load_project

    build(load_project(ws.root / "project.yaml"))
    (ws.root / "broken").mkdir()
    (ws.root / "broken" / "project.yaml").write_text("template: [unclosed\n", encoding="utf-8")
    projects = {p["path"]: p for p in client.get("/api/workspace").json()["projects"]}
    ok = projects["project.yaml"]
    assert ok["summary"]["guests"] == 3 and ok["summary"]["cards"]["made"] == 3 and ok["modified"]
    assert projects["broken/project.yaml"]["summary"] is None and projects["broken/project.yaml"]["problem"]


def test_a_guest_with_a_number_but_no_name_is_flagged():
    from invitekit.guests import guest_warnings

    rows = [{"Name": "Asha", "Phone": "98250 11111"}, {"Name": " ", "Phone": "98250 22222"}, {"Name": "", "Phone": ""}]
    out = guest_warnings(["Name", "Phone"], rows, phone_col="Phone")
    assert out[0] == [] and out[1] == ["No name"]
    assert out[2] == []  # an empty row is not a guest
