# The InviteKit guide

Everything InviteKit does, in detail: the editor, the guest list, sending on WhatsApp, the command
line and every setting of `project.yaml`. For a short tour, see the [README](../README.md).

At its heart InviteKit fills a PDF template with data from a spreadsheet: one personalised PDF per row.
It works for guests in any language: names, messages and guest lists can be in any script (29 are
tested, from Hindi, Arabic and Chinese to Tamil, Hebrew and Amharic; see [Fonts](#fonts)), and phone
numbers can come from any country.

The engine knows nothing about any particular card or event. **Everything** — which
pages, where on the page, what text, which columns, fonts, colours, sizes, conditions,
pictures, QR codes, file names, output options — is described in a project file
(`project.yaml`). Add as many fields as you need, on any pages; no code changes.

```
projects/my-wedding/                ← one folder per job
├── project.yaml                    ← all the settings for this job
├── invitation_template.pdf
└── names.xlsx
```

The `projects/` and `templates/` folders are ignored by git: your cards, guest lists and phone
numbers stay on your computer and are never uploaded to GitHub. `examples/` holds a sample project that is shared.

**[FEATURES.md](../FEATURES.md)** lists everything InviteKit can do; **[ROADMAP.md](../ROADMAP.md)** lists
what may come next.

## The Windows app (no Python needed)

Download `InviteKit-…-windows.zip` from the repository's **Releases** page, unzip it, and
double-click `InviteKit\InviteKit.exe`. The editor opens in your browser; your invitations are
kept in `Documents\InviteKit` (the first time with an example invitation in it). A small black
window shows where they are; closing it quits InviteKit. Double-clicking again while it is open
just shows the editor again.

The first time, Windows may say **"Windows protected your PC"**: the app is not signed with a
(paid, yearly) code-signing certificate, so Windows does not know it yet. Click *More info*, then
*Run anyway*; Windows asks only once.

**Updating.** When a newer version is out, a note on the home page says so, with a button to its
download page. Unzip the new version and use its InviteKit.exe; `Documents\InviteKit` is not
touched. To find out, the editor asks GitHub's Releases page for the latest version number, at most
once a day; nothing about you, your invitations or your guests is sent. *Skip this version* hides
the note until the next one. To stop the question altogether, set the environment variable
`INVITEKIT_UPDATE_CHECK` to `off` (on Windows: Start, type *environment variables*, then *Edit
environment variables for your account*), or start the editor with `invitekit ui --no-update-check`.

**Making a release** (for whoever maintains InviteKit). The app is built on a Windows computer;
nothing is built on GitHub. Set the version in `src/invitekit/__init__.py` and `pyproject.toml`,
then, in the repository folder:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install . "pyinstaller==6.22.3"
pyinstaller packaging/InviteKit.spec --noconfirm
dist\InviteKit\InviteKit.exe --self-test
```

The self-test checks the built app. Double-click `dist\InviteKit\InviteKit.exe` once to see the
editor open, then close its black window. Put the `dist\InviteKit` folder and `packaging\Read me
first.txt` side by side in a new folder and zip them (select both, right-click, *Send to*,
*Compressed (zipped) folder*) as `InviteKit-0.2.0-windows.zip`, with your version number. On GitHub,
open **Releases**, *Draft a new release*, make a tag with the same number (`v0.2.0`), paste
`packaging/release-notes.md` as the notes, and attach the zip.

## Install from the source

Needs Python 3.10 or newer.

```bash
python -m venv .venv
```

Activate it — Windows: `.venv\Scripts\activate` · macOS/Linux: `source .venv/bin/activate` — then:

```bash
pip install -e .
```

This installs the `invitekit` command (also runnable as `python -m invitekit`). The product is
called InviteKit; the command and the Python package are written in lower case, `invitekit`.

## The visual editor

```bash
invitekit ui
```

Run it in the folder that holds your projects (this repository's root). Your browser opens
the editor; it runs only on your computer and nothing is uploaded anywhere. (Apart from WhatsApp
Web when you send, the only thing it asks the internet is whether a newer version is out; see
[Updating](#the-windows-app-no-python-needed).)

**Your invitations** (home): every `project.yaml` found in the folder, shown as cards with how far
each one is ("112 guests", "3 cards out of date", "40 of 112 sent") and when it was last changed;
the latest worked on comes first. Each card's **⋯** menu can *Rename…*, *Duplicate* (the design and
the guest list, not the cards made), *Show in folder* or *Remove…*: a removed invitation moves into a
**Removed invitations** folder in the same place, with its cards and guest list, so nothing is deleted.
**New invitation** opens its own page: start from **your card (a PDF)**, clicked or dropped in, which
then shows its first page, how many pages and how big ("2 pages · 148 × 210 mm"), or from **a design**:
one of the ready-made designs that come with InviteKit, or one you saved (see Templates); give it a
name, and it opens at the Guests step.

Before the first invitation, the home page says what you need (the card as a PDF, your guests'
numbers, WhatsApp on your phone) and how it goes. Opening an invitation goes straight to the first
step that still needs work.

**The app leads the way.** Every page ends in the same bar at the bottom: on the left a sentence
says what to do now ("3 guests need a look", "3 cards need making again", "All 8 cards are sent"),
on the right the one blue button does it. The **?** in the top bar explains the page you are on in a
few lines, with the keyboard shortcuts on Design.

**One look and one set of controls everywhere.** The interface is paper-quiet, so the card is the
only colourful thing on screen: blue is what to press and what is selected, green is done, amber
needs a look, red only stops a card. A choice from many is always the same searchable list, a choice
from a few is always a row of buttons.

An invitation then has four steps, each its own page. The bar at the top shows them with how far
each one is ("12 guests", "3 out of date", "40 of 112 sent"); click any step at any time. Every page
has its own address, so the browser's Back and Forward buttons and refreshing the page work.

1. **Guests**: the guest list (see below).
2. **Design**: the card on the work surface for a real guest, drawn by the same engine that makes the
   PDFs. *Text*, *Picture*, *QR code* and *Cover box* are a row above the card; the settings panel on
   the right lists the boxes until one is selected. A selected text has a small toolbar under it for
   size, side and colour.
   On an empty card the Text tool is already on: drag where the guest's name goes, and the box is
   filled with the name column, centred. Settings that most boxes never need (too long, which guests,
   blank values, position) are folded to one line each.
   Rulers show positions in the project's units (millimetres for a new invitation); switch guests at the bottom (or with PgUp/PgDn),
   click the guest's name to find any guest by name, and *Longest name* jumps to the guest most likely
   to overflow. The zoom value offers *Fit the page* and 50–200%. *Add* text, a picture, a QR code or a
   cover box, then drag on the card to place it; drag to move, pull the handles to resize, arrow keys
   to nudge (Shift for bigger steps). The settings on the right: what to print with the guest-list
   columns, font, size, colour, alignment, what to do when text is too long or a value is blank
   (by default, a box whose guest value is blank is left off that guest's card, with nothing printed),
   which guests get the field, exact position; with nothing selected, the settings for every card.
   Undo/redo with Ctrl+Z / Ctrl+Shift+Z.
3. **Review & make**: every problem for every guest (click one to see that guest's card in the
   design), and **every guest's card** as a picture, marked *Made*, *Out of date* or *Not made yet*;
   filter, search, or open one large (← → for the next guest). *Make* writes the PDFs; after the guest
   list changed, **Make the ones that changed** remakes only those (the all-cards PDF and the zip are
   then rebuilt with every card). File names and the extras (one PDF for printing, a zip, smaller
   files) are set here too. Open the folder or download the zip or the all-cards PDF.

   **Where the cards are saved** shows the full folder; *Change…* opens a folder chooser: Desktop,
   Documents, Downloads, your drives and the folders inside them, and *New folder*. *Save the cards
   here* moves the cards already made along (untick it to leave them where they are), and always
   the record of who was sent their card, so nobody gets theirs twice. Nothing is overwritten, and a
   folder that holds another invitation's cards is not offered.
4. **Send**: every guest with their number, card and status (*Ready*, *Sent today, 14:05*, *Skipped
   last time*, or what to fix first, with a button that goes there). Tick who gets their card now:
   the guests not sent yet are ticked; tick a guest who was already sent to send their card again.
   The WhatsApp number column, country code, message and login are set here too (see below).

**Everything saves as you go**: the top bar says *Saving…* and then *All changes saved*. The design is
written to `project.yaml` (the first change keeps the old file as `project.yaml.bak`; comments in a
hand-written file are not kept), the guest list into its Excel or CSV file. Ctrl+S saves at once.

The editor and the command line use the same `project.yaml`, so you can switch between them.

## The guest list

The **Guests** step shows every guest in one table to change there. Changes are written into the
project's Excel or CSV file as you type (a second after you stop). Without a guest list yet, a new
`guests.xlsx` is made next to the project with the first guest you add. **Add guests** holds the
three ways in:

- **From phone contacts**: choose a contacts file (`.vcf`) and tick the people to invite. Android
  (Contacts app: *Fix & manage › Export to file*), iPhone (icloud.com › Contacts › *Export vCard*) and
  Google Contacts (*Export*, as vCard or Google CSV) all work, and so does any Excel/CSV list with names
  and numbers. Names in any language and script come through as they are in the phone. Contacts already in the list are marked; the
  contacts file itself is only read, never kept.
- **From an Excel or CSV list**: InviteKit shows each column of this guest list next to the
  column of your file it takes from, matched by meaning (*Guest Name* → *Name*, *Mobile No* → *Phone*,
  and some Gujarati headings such as *ગામ* → *City*); change any of them, and choose whether the file's other columns come along. A
  preview shows the first guests before they are added. A new, empty list simply takes the file's
  columns. The file itself is only read, never kept.
- **Add a column**: *Phone*, or any column you name, in any language. For Gujarati invitations there
  are ready-made ones: *Gujarati Name*, *Title* (suggests શ્રી, શ્રીમતી, ભાઈ, બેન…) and *સહપરિવાર* (a tick
  box that writes હા, so a field can be printed only for "સહપરિવાર is filled in"). Helpers like these
  for more languages are planned.
- **Typing**: Enter moves down a column like a spreadsheet; Enter on the last guest adds another.
- **To check**: a number used twice, a number that cannot be right, and names that look like the
  same person (*Rameshbhai Patel* / *Ramesh Patel*, *Bharat* / *Bharath*) are flagged while you type.
  *Only guests to check* shows just those.

Saving changes only what you changed: other cells keep their formatting and formulas, other sheets
are left alone, and the first change keeps the old file as `guests.xlsx.bak` (or `.csv.bak`). If the
file was changed in Excel while the guest list was open, InviteKit says so instead of overwriting it;
if it is open in Excel, InviteKit says so and saves once you type again after closing it. A new
column is written once something is in it. Any column can be removed with the × in its heading,
also one that is already in the file: it is taken out of the file with everything in it (the
`.bak` copy from when you opened the list still has it), and InviteKit says first if the card, the
file names or the WhatsApp settings use it. Columns are renamed or moved in Excel, not here.

After changing the list, make the invitations again. InviteKit remembers what each PDF was made for:
"Send on WhatsApp" holds back a guest whose card no longer matches the list (a corrected name, or a
guest who moved up a row), so nobody gets someone else's or an outdated card.

## Templates: reuse a design

A template is an invitation's design in one `.invitekit` file: the card, the boxes and all their
settings, the fonts and pictures it needs, the file names and the WhatsApp message. It never holds
guest names, phone numbers or made PDFs.

- **Save as a template…** (settings panel, *Reuse this design*): saves the open invitation into the
  `templates/` folder (in the Windows app, `Documents\InviteKit\templates`). *Download the file* gives
  you the `.invitekit` file to send to someone.
- **New invitation › A design**: pick one, give the new invitation a name, and it opens at the
  Guests step with an empty guest list that already has the columns the design uses (for example
  *Name*, *Gujarati Name*, *Phone*). Bringing in an Excel list then matches its columns to these.
- **Ready-made designs** come with InviteKit, for when there is no card from a designer: *Wedding ·
  classic* (deep red and gold), *Wedding · modern* (warm white with olive branches), *Birthday*
  (confetti and balloons) and *Celebration* (midnight blue and string lights, for a festival, an
  anniversary or a new home). Each is an A5 card where every word is a box: in the Design step,
  select a box and type your own words, in any language (a box's font is used for the letters it
  has, and the built-in fonts draw the rest). The guest's name is printed in the built-in fonts,
  so it looks right in every script. They cannot be removed, and can be downloaded like any design.
  They are made by `designs/make_designs.py`, which draws their artwork.
- **Add a design file** (on the same page): adds an `.invitekit` file someone gave you. InviteKit
  checks it first: it may only contain its own files, and it cannot write anywhere outside its new
  folder. Each saved design can be downloaded or removed there too.
- Command line: `invitekit template save PROJECT`, `invitekit template new FILE FOLDER`,
  `invitekit template info FILE`.

## RSVP with a Google Form

Guests can answer with no server and no InviteKit account: each guest gets a link to your own Google
Form with their name already filled in, and the answers arrive in the form (and its Google Sheet).

1. In Google Forms, open the form, click ⋮ (top right), *Get pre-filled link*, type your first guest's
   name in the name question (anything works), click *Get link* and *Copy link*.
2. In the editor, select a QR code box and click **Make an RSVP link…** (or, under *Sending on
   WhatsApp*, **Add an RSVP link…** to put the link in the message).
3. Paste the link. InviteKit finds the answers in it and suggests the column for each (the name you
   typed is matched to the guest list); the rest stay the same for everyone. The preview shows the link
   for the guest on screen. *Use this link* writes it with `{Name|url}` in place of the name.

Names in any script work in the link. A name in Gujarati, Hindi, Arabic or another non-Latin script
makes it about three times longer (each letter is written as several characters), so a QR code gets
finer; a name in Latin letters keeps the code small.

## Sending on WhatsApp

Add a column with each guest's phone number to the guest list, make the invitations, then open the
**Send** step (or run `invitekit send PROJECT`). Under *Number, message and login* choose the column
with the numbers and write the message; the table shows at once who can be sent their card and who
cannot yet (no number, a number that does not look right, no card or an out-of-date one). Tick who
gets their card now and press **Start sending**. Sending goes on while you look at another step;
come back to the Send page to see it.

1. A separate browser window (Microsoft Edge, or Chrome) opens WhatsApp Web. The first time, scan
   the QR code with WhatsApp on your phone (Settings, Linked devices); the login is remembered on this
   computer until you click *Forget the WhatsApp login* in the settings.
2. For each guest, InviteKit checks the number is on WhatsApp and shows their chat in that window.
3. **You** check the name and press **Send to <name>** in InviteKit (Enter works too). Their card is
   sent with your message, and InviteKit moves to the next guest. *Skip this guest* and *Stop sending*
   are always available. Nothing is ever sent without that press (unless you choose automatic
   sending, below).

**Bold, italic and more in the message.** WhatsApp styles text written between its marks: `*bold*`,
`_italic_`, `~strikethrough~` and ```` ```monospace``` ````. Choose words in the message and press
**B**, **I**, **S** or **</>** above it to put the marks around them (each line on its own, as
WhatsApp needs); with nothing chosen, the marks go in with the cursor between them. You can also type
the marks yourself, and a line starting with `> ` is shown as a quote. The preview under the message
shows it as WhatsApp will.

**PDF or picture.** Under *Send the card as*, choose **The PDF** (a file the guest opens: best for
printing, and for links in the card) or **A picture** (shown right in the chat, nothing to open).
As a picture, each page of the card becomes one sharp JPG, made from the guest's PDF, so it always
says the same; the message goes with the first picture. To keep the pictures as files too, for a
status, a story or another app, tick *Also save each card as a picture* under *File names and
extras* on the Review & make page: they are saved in a `pictures` folder next to the PDFs.

**Sending automatically** (risky). Under *Cards at a time*, *Keep sending without me pressing Send*
lets InviteKit press Send for you: after WhatsApp confirms a card was sent, it waits 10 to 20 seconds
(a different time each card) and sends the next, with nobody checking each chat. It is off unless you
tick it, it is never remembered, and while it is ticked a warning in red says why: messages sent this
way are what WhatsApp most often treats as spam, and your number can be blocked for a while or for
good. Use it only for guests who know you and have saved your number, and watch the first few cards.
It stops after the batch you chose, at the first card that cannot be sent, or when you press *Stop
sending*; each card it sends is marked "sent automatically" in the log. On the command line:
`invitekit send PROJECT --auto` (it shows the warning and asks first).

### Calm batches

Many cards in one go, above all to people who have not saved your number, is what WhatsApp most
often treats as spam. So InviteKit sends a few at a time:

- **Cards at a time** on the Send page chooses how many cards this time: 10, 25 (the first time), 50,
  100 or 200. The choice is remembered on this computer. On the command line:
  `invitekit send PROJECT --batch 25` (`--batch 0` for as many as today allows).
- **200 cards a day at most**, however they are sent. The Send page says how many more can go today;
  after 200, the rest wait until tomorrow.
- After that many cards, sending stops with "time for a break". Come back to the **Send** step later
  (an hour later, or the next day) and it carries on with the next guests; nobody gets a card twice.
- Between two cards, InviteKit waits a few seconds (6 to 12, a little different each time), so the
  pace stays that of a person; sending automatically, 10 to 20 seconds after each card is sent.
- The Send page shows how many cards were sent today, and suggests waiting until tomorrow after a lot.

### How the sending works

InviteKit sends through WhatsApp Web's own functions, using **WA-JS** (WPPConnect Team, Apache-2.0),
which is bundled in `src/invitekit/vendor/wa_js/`. Only that exact, reviewed file is loaded: InviteKit
checks its SHA-256 first and refuses a changed file. Before it starts, InviteKit switches off WA-JS's usage
reporting to Google Analytics and its link-preview servers, and keeps WhatsApp's own name for the linked
device. `vendor/wa_js/README.md` lists the settings and how to update WA-JS.

If WA-JS cannot start (for example right after a WhatsApp Web update), InviteKit falls back to clicking
through the WhatsApp page: it opens each chat, attaches the PDF, writes the message, and you press
WhatsApp's own Send button. The dialog says which way is in use. If attaching fails there too, it stops
after the first guest and saves `whatsapp-debug.txt` (WhatsApp's icon and button names only; no names,
numbers or messages) so the fix is quick.

Every result is written to `whatsapp-log.csv` next to the PDFs, so you can stop and continue later:
guests already sent are not offered again (unless you ask to send again); a guest counts as sent by
their number, so it stays right when rows move. The log also keeps which card was sent: when a guest's
details on the card are corrected after it went out, the new card is offered to them again, marked
"Their card changed after it was sent", and a guest who has to wait for a fix still shows that they
got an earlier card. The guest-to-PDF list is `invitations.csv`, written
each time you make the invitations, with a fingerprint of what each card says.

Numbers are tidied for you: spaces, dashes and brackets are ignored, a leading 0 is dropped, and digits
typed on any keyboard (Gujarati, Devanagari, Bengali, Arabic, Thai…) are read as digits. A number
written with its country code (`+971 50 123 4567`, `+44…`, `+86…`) keeps it; one written without a
code gets the default code from the settings (91, India, unless you choose another country). On the
Send page each number is shown with its whole country code (`+971 501234567`). A number that could
reach the wrong person is refused with the reason: one digit too many or too few (for India, 10 digits
are expected), two numbers in one cell, or a number Excel shortened to something like `9.88E+09` (its
last digits are lost).
"Send on WhatsApp" lists guests with no number or a number that cannot be right before anything starts.

Good to know: WhatsApp's terms do not allow software to operate WhatsApp Web, and using its own
functions this way is clearly automation to WhatsApp. InviteKit keeps a person in charge of every
message (unless you choose automatic sending, which raises the risk) and does not hide that the
window is automated, which keeps the pace of normal use, but a risk
remains that WhatsApp restricts the account; the choice to use this feature is yours. When WhatsApp
changes, a newer WA-JS (or the page parts listed in `SELECTORS` in `src/invitekit/whatsapp.py`) fixes it.

## Quick start (the example project)

```bash
invitekit check examples/showcase/project.yaml
```

```bash
invitekit preview examples/showcase/project.yaml --longest --boxes
```

```bash
invitekit build examples/showcase/project.yaml
```

The PDFs are written to `examples/showcase/output/`.

## Making a new project

1. **Start a project file** from your template and spreadsheet:
   ```bash
   invitekit init my-card.pdf --data guests.xlsx -o projects/my-event/project.yaml
   ```
2. **Measure positions**: write a copy of the template with a labelled grid (and the current field boxes):
   ```bash
   invitekit grid projects/my-event/project.yaml
   ```
3. **Edit `project.yaml`**: add fields, set boxes, fonts and styles (reference below).
4. **Look at one card** (`--longest` picks the row with the most text, best for spotting overflow):
   ```bash
   invitekit preview projects/my-event/project.yaml --longest --boxes
   ```
5. **Check every row** without writing anything — unknown columns, text that does not fit, missing images, duplicate file names…
   ```bash
   invitekit check projects/my-event/project.yaml
   ```
6. **Build**:
   ```bash
   invitekit build projects/my-event/project.yaml
   ```

`examples/showcase/` has eight guests with names in six scripts (Latin, Arabic, Chinese, Tamil,
Gujarati and Devanagari) printed in the built-in fonts, and uses every feature (several fields on
two pages, styles, conditions, rotated text, a picture, a QR code, covering part of the template,
combined PDF, zip, smaller files) — copy from it. It is also the example invitation the Windows app
puts in `Documents\InviteKit` the first time.

## Commands

| Command | What it does |
|---|---|
| `invitekit ui [FOLDER] [--port 8765] [--no-browser] [--no-update-check]` | Open the visual editor |
| `invitekit init TEMPLATE [--data FILE] [-o FILE] [--units mm]` | Create a starter project file |
| `invitekit inspect PATH` | Show pages / columns / fields of a project, PDF or spreadsheet |
| `invitekit grid PATH [--pages 1,4] [--step 5] [--units mm]` | Template copy with a measuring grid and field boxes |
| `invitekit preview PROJECT [--row N \| --longest] [--pages ...] [--boxes]` | PNG images of one row |
| `invitekit check PROJECT [--rows 2-10]` | Report every problem; exit code 1 if there are errors |
| `invitekit build PROJECT [--rows 2-10] [--out DIR]` | Write the PDFs |
| `invitekit send PROJECT [--rows 2-10] [--resend] [--batch 25] [--auto]` | Send each guest their card on WhatsApp Web; you press Send (or, with `--auto`, InviteKit does: risky) |
| `invitekit template save PROJECT [-o FILE] [--name ...]` | Save the design (no guests) as an `.invitekit` template |
| `invitekit template new FILE FOLDER` | Start a new invitation from a template, with an empty guest list |
| `invitekit template info FILE` | A template's name and the guest-list columns it needs |

`--row` / `--rows` use **spreadsheet row numbers**, as Excel shows them (row 1 is usually the
header, so the first guest is row 2). Messages use the same numbers.

## Project file reference

Positions use a box: **x, y = top-left corner of the box, measured from the top-left corner of
the page**, plus width and height, in the project's `units`. Write it as
`{x: 202, y: 459, width: 225, height: 30}` or `[202, 459, 225, 30]`.

### Top level

| Key | Default | Meaning |
|---|---|---|
| `version` | `1` | Settings format version |
| `name` | the folder's name | The invitation's name as shown in the editor, e.g. `Patel wedding` (any language, spaces kept) |
| `units` | `pt` | `pt` (1/72 inch), `mm`, `cm` or `in` — for boxes, borders, corner radius. Font sizes are always pt |
| `template` | *required* | The PDF to fill in |
| `data` | none | Spreadsheet; without it you get one output |
| `fonts` | `{}` | `name: file.ttf` — see Fonts |
| `defaults` | | Text style for every text field |
| `styles` | `{}` | Named, reusable text styles |
| `fields` | `[]` | Everything to print, drawn in this order |
| `output` | | File names and output options |

Relative paths are relative to the project file.

### `data`

| Key | Default | Meaning |
|---|---|---|
| `file` | *required* | `.xlsx`, `.xlsm`, `.csv` or `.tsv` |
| `sheet` | `1` | Sheet name or number (Excel) |
| `header_row` | `1` | Row with the column names; data starts below it |
| `encoding` | `utf-8-sig` | CSV text encoding |
| `delimiter` | `,` (tab for .tsv) | CSV separator |
| `where` | none | A condition: only rows matching it are used |

Blank rows are skipped. Every value is used as text (`11`, not `11.0`; dates as `2025-11-16`).

### Fields — keys every field has

| Key | Default | Meaning |
|---|---|---|
| `id` | `field_1`, `field_2`… | Unique name, used in messages |
| `type` | `text` | `text`, `image`, `qr` or `rect` |
| `page` / `pages` | `1` | `3`, `-1` (last), `all`, `first`, `last`, `odd`, `even`, `"2-4"`, `"1,4,6"`, `[1, 4]` |
| `box` | *required* | Where to draw |
| `show_if` | none | Only draw when this condition is true |
| `enabled` | `true` | `false` switches the field off without deleting it |
| `behind` | `false` | Draw underneath the template's own content |

### `type: text`

| Key | Default | Meaning |
|---|---|---|
| `text` | *required* | What to print. `{Column Name}` is replaced by the row's value |
| `style` | none | A style name, or a list of them (later ones win) |
| `markup` | `plain` | `html` allows tags such as `<span style="color:#8B1A2B">{Name}</span>` and `<br>` |
| `font` | built-in | A name from `fonts`. Without one, built-in fonts are used (they cover most scripts) |
| `size` | `12` | Font size in pt |
| `color` | `"#000000"` | `"#RRGGBB"`, `"#RGB"`, `rgb(r, g, b)` or a name (`red`, `maroon`, `gold`, `grey`…) |
| `align` | `left` | `left`, `center`, `right`, `justify` |
| `valign` | `top` | `top`, `middle`, `bottom` inside the box |
| `line_height` | font default | Line spacing, e.g. `1.3` |
| `bold`, `italic` | `false` | Bold or italic letters, from the font's bold or italic file (see Fonts) |
| `underline`, `strikethrough` | `false` | A line under or through the text; one or the other |
| `wrap` | `false` | `true` lets long text continue on the next line inside the box |
| `rotate` | `0` | `0`, `90`, `180`, `270` |
| `opacity` | `1` | `0`–`1` |
| `if_too_long` | `error` | `error`: report it and skip that row · `shrink`: make the text smaller until it fits |
| `min_size` | half of `size` | Smallest size `shrink` may use |
| `if_empty` | `skip` | When a column used in the text is blank: `skip` (leave the field out of that guest's card: nothing is printed for it), `error` (that guest's card is not made until it is filled in), `keep` (print the rest anyway) |

A line break inside an Excel cell (Alt+Enter) or `\n` in the text starts a new line.

**Style inheritance**: built-in defaults → `defaults` → each named style → the field's own keys.
`defaults` and `styles` accept every key in the table from `font` down.

### `type: image`

| Key | Default | Meaning |
|---|---|---|
| `source` | *required* | PNG/JPG path; may use placeholders, e.g. `photos/{Photo}` |
| `fit` | `contain` | `contain` keeps proportions inside the box; `stretch` fills it |
| `rotate` | `0` | `0`, `90`, `180`, `270` |
| `if_empty` | `skip` | As for text |

### `type: qr`

| Key | Default | Meaning |
|---|---|---|
| `data` | *required* | Text or link to encode; may use placeholders |
| `color` | `"#000000"` | Colour of the code |
| `background` | transparent | Background colour |
| `quiet_zone` | `1` | Empty border, in QR modules |
| `error_correction` | `M` | `L`, `M`, `Q`, `H` |
| `rotate`, `if_empty` | | As above |

### `type: rect`

A filled and/or outlined rectangle — for example to cover something printed on the template
(use the background colour) before writing over it.

| Key | Default | Meaning |
|---|---|---|
| `fill` | `"#FFFFFF"` | Fill colour, or `null` for none |
| `border_color` | none | Outline colour |
| `border_width` | `0` | Outline thickness (project units) |
| `corner_radius` | `0` | Rounded corners (project units) |
| `opacity` | `1` | `0`–`1` |

### Conditions (`show_if`, `data.where`)

```yaml
show_if: {column: Family, equals: "હા"}
show_if: {column: Side, in: [Bride, Groom]}
show_if: {column: Note, empty: false}            # only when Note is filled
show_if: {column: Family, equals: yes, ignore_case: true}
show_if:
  all:                                           # also: any, not
    - {column: Side, equals: Bride}
    - {column: Seat, empty: false}
```

Tests: `equals`, `not_equals`, `in`, `not_in`, `contains`, `empty` (one per condition).

### Placeholders

`{Column Name}` — any column, any language, spaces allowed. Built-in values:
`{_n}` position of the row (1, 2, 3…), `{_row}` spreadsheet row number, `{_total}` number of rows.
Write `{{` and `}}` for literal braces.

`{Column Name|url}` writes the value so it works inside a web link: spaces, `&` and letters of any
script are encoded (`Asha Patel` → `Asha%20Patel`). Use it for a guest's name in an RSVP link, e.g.
`https://docs.google.com/forms/d/e/…/viewform?usp=pp_url&entry.123={Name|url}`.

### Fonts

**With no font chosen, InviteKit uses its built-in fonts**, which pick a font made for each script, so
one card can carry a name in Hindi for one guest and in Arabic or Chinese for the next, every one set
correctly: letters joined, conjuncts and vowel signs in place, right to left for Arabic, Urdu, Persian
and Hebrew. New invitations made in the editor start this way. The scripts tested on every change are
Latin, Devanagari, Bengali, Gujarati, Gurmukhi, Odia, Tamil, Telugu, Kannada, Malayalam, Sinhala,
Arabic, Hebrew, Chinese, Japanese, Korean, Thai, Lao, Khmer, Burmese, Tibetan, Cyrillic, Greek,
Armenian, Georgian, Ethiopic, Cherokee, Ol Chiki and Meitei. The built-in fonts are plain; for a
particular look, name your own font (below), or one of the bundled ones.

```yaml
fonts:
  gujarati: NotoSansGujarati-Regular.ttf     # bundled with InviteKit
  heading: fonts/MyHeading.otf                # a file in the project folder
  system: C:/Windows/Fonts/shruti.ttf         # any absolute path (forward slashes)
```

A font is looked up next to the project file first, then among the bundled fonts
(`src/invitekit/fonts/`). Use one for a field (`font: heading`) or for every text (`defaults: {font:
heading}`). A chosen font is used only for the letters it has: `check` warns when a guest's name has
letters the font lacks (a Gujarati font and a Tamil name, say), and the built-in fonts draw those.
**Bold, italic, underline and strikethrough.** In the Design step, the **B**, **I**, **U** and **S**
buttons under a text box's colour turn each on or off for that box (in `project.yaml`: `bold: true`,
`italic: true`, `underline: true`, `strikethrough: true`, also in `defaults` and `styles`).

- **Underline and strikethrough** work with every font and script. One at a time: turning one on
  turns the other off.
- **Bold and italic** come from the font's own bold and italic files; letters are never made bold by
  thickening them. The built-in fonts have bold and italic for Latin, Greek and Cyrillic letters,
  and bold for Gujarati (InviteKit brings the bold of the built-in Gujarati font, Noto Serif
  Gujarati); names in other scripts stay regular with them. A chosen font is bold or italic when its files are
  next to it, found by name: beside `MyFont-Regular.ttf` (or `MyFont.ttf`), InviteKit uses
  `MyFont-Bold.ttf` (or `MyFont-SemiBold.ttf`), `MyFont-Italic.ttf` and `MyFont-BoldItalic.ttf`.
  The bundled fonts all have a bold file, so Gujarati can be bold. When a box asks for bold or italic
  and its font has no such file, `check` says so, and the box is printed in regular letters.
- Saving a design as a template takes the font's bold and italic files along.

Bundled fonts (all cover Gujarati and English): `NotoSansGujarati-Regular.ttf`,
`HindVadodara-Regular.ttf`, `HindVadodara-Medium.ttf`, `HindVadodara-SemiBold.ttf` and
`BalooBhai2-Variable.ttf` (a rounded display face), each with a bold file
(`NotoSansGujarati-Bold.ttf`, `HindVadodara-Bold.ttf`, `BalooBhai2-Bold.ttf`).

### `output`

| Key | Default | Meaning |
|---|---|---|
| `folder` | `output` | Where files go: inside the invitation's folder, or a full path such as `D:\Wedding cards` |
| `filename` | `{_n}.pdf` | Name of each row's PDF, with placeholders. Unsafe characters are removed; duplicates get ` (2)`, ` (3)`. In the editor, a new invitation's cards are named after the guest (`{Name}.pdf`) as soon as its guest list exists, since that is the file name the guest sees on WhatsApp |
| `per_row` | `true` | One PDF per row |
| `combined` | none | Also write one PDF with every row (e.g. for the printer) |
| `zip` | none | Also pack the per-row PDFs into this zip |
| `pages` | `all` | Which template pages go into the output |
| `compress_images` | off | `{dpi: 150, quality: 80}` makes files smaller by reducing large pictures (e.g. for WhatsApp) |
| `pictures` | `false` | Also save each card as pictures (JPG, one per page, 2048 px on the long side) in a `pictures` folder next to the PDFs: `Asha.jpg`, or `Asha (page 1).jpg`, `Asha (page 2).jpg`… |

### `whatsapp`

| Key | Default | Meaning |
|---|---|---|
| `phone` | `"{Phone}"` | The guest's number: a column, or several, e.g. `"{Mobile}"` |
| `country_code` | `"91"` | Added to numbers written without one |
| `message` | none | Sent with each card; may use `{Column}` placeholders and several lines |
| `send_as` | `pdf` | `pdf`, or `picture`: each page of the card as a picture shown in the chat, the message with the first |

```yaml
whatsapp:
  phone: "{Phone}"
  message: |
    Dear {Full Name},
    please bless the couple with your presence.
```

The message can be in any language, or several: `नमस्ते {Name}`, `عزيزتي {Name}`, `જય શ્રી કૃષ્ણ {Name}`.
For guests abroad, write their numbers with the country code, or set the default:

```yaml
whatsapp:
  phone: "{Phone}"
  country_code: "971"   # numbers written without a code are in the United Arab Emirates
```

### YAML tips

- Put colour codes in quotes: `color: "#FF0000"`. Without quotes everything after `#` is a comment — `check` catches this.
- Only `true` / `false` are yes/no values; `yes`, `no`, `on`, `off` stay text.
- Windows paths: use forward slashes (`C:/Fonts/x.ttf`) or single quotes (`'C:\Fonts\x.ttf'`).

## Using it from Python (or a UI)

The CLI is a thin layer over a Python API. A future UI fills in the same `Project` model and
calls the same functions:

```python
from invitekit import Engine, build, load_project, project_from_dict, render_preview

project = load_project("projects/my-wedding/project.yaml")   # or project_from_dict(form_data, root=...)
with Engine(project) as engine:
    report = engine.check()                     # list of Problem(level, message, row, field, page)
    preview = render_preview(engine, longest=True, boxes=True)   # PNG bytes per page
    result = build(project, engine=engine, on_progress=lambda done, total, label: ...)
```

`Project.model_json_schema()` describes every setting with its default, limits and help text —
enough to generate a settings form.

## Repository layout

```
src/invitekit/          the engine (no job-specific values)
  models.py             every setting, validated (Pydantic)
  project.py            load/save project.yaml, friendly error messages
  data.py               Excel/CSV reading
  guests.py             the guest list helper: contacts import, duplicate warnings, saving back
  templates.py          template packs (.invitekit): save a design, start from one
  engine.py             layout + drawing of fields
  build.py              writing the output files
  whatsapp.py           sending the PDFs on WhatsApp Web
  folders.py            choosing where the cards are saved
  tools.py              grid, preview, starter project
  cli.py                the `invitekit` command
  app.py                the double-click start (InviteKit.exe)
  ui/                   the visual editor: server.py (local web API) + static/ (HTML, CSS, JS)
  fonts/                bundled fonts (SIL Open Font License)
  designs/              the ready-made designs (.invitekit) and their fonts' licences
designs/                how the ready-made designs are made: make_designs.py and their fonts
projects/               your own jobs (card, guest list, project.yaml); ignored by git
templates/              your saved designs (.invitekit); ignored by git
examples/showcase/      a sample project using every feature
packaging/              the Windows app recipe (PyInstaller), its icon and read-me
tests/                  pytest suite
DESIGN.md               the interface guidelines: colours, type, components, wording, review checklist
docs/                   this guide, and the pictures in the README
.claude/skills/ui-review/  a repeatable interface review against DESIGN.md (workspace + screenshots)
```

Changes to the editor follow [DESIGN.md](../DESIGN.md). To review the interface, ask Claude Code for a UI
review (the `ui-review` skill), or run its two scripts yourself:
`python .claude/skills/ui-review/make_workspace.py FOLDER --make`, then
`node .claude/skills/ui-review/shoot.js http://127.0.0.1:8799/ SHOTS` with the editor open on FOLDER.

Run the tests:

```bash
pip install -e ".[dev]"
```

```bash
pytest
```

The tests run on your computer only: there is no automatic test run on GitHub (it used up the free
monthly minutes). Run them before you push.

## Known limitations

- **Copying text out of a PDF**: names in scripts that join or reorder letters (Gujarati, Hindi and
  the other Indian scripts, Arabic, Thai…) look correct when printed or viewed, but may read back
  garbled when copied or searched. This is a limit of PDF text layers, not of the rendering.
- **Vertical writing** (traditional Mongolian, vertical Chinese or Japanese) is not supported, and
  emoji print in black and white.
- **The editor's own text** (buttons, messages, help) is in English for now; translations are welcome.
- Templates whose pages are flat images (like the wedding card) cannot be searched for blank lines,
  so each field's position is set once with `grid` / `preview`.
- Bold and italic need the font's bold and italic files (the built-in fonts have them for Latin,
  Greek and Cyrillic, and bold for Gujarati); underline and strikethrough cannot be used together; capital letters only
  and letter spacing are not available (type the text in capitals instead).

## Licences

InviteKit's own code is under the **Apache License 2.0** (`LICENSE`, and `NOTICE`). The parts it is
built on keep their own licences:

- **PyMuPDF** is licensed under the GNU AGPL v3 (or a commercial licence from Artifex). The Windows
  app includes it, so the app as a whole follows the AGPL: whoever is given it can have its complete
  source code, which is this repository. If you build on InviteKit's code, PyMuPDF's licence still
  applies to what you make with it: publish your source under the AGPL, buy Artifex's commercial
  licence, or replace the PDF library. All PDF work is kept in `engine.py`, `build.py` and
  `tools.py`, so it could be replaced there.
- **WA-JS** (WPPConnect Team) and **Playwright** (Microsoft) are under the Apache License 2.0; their
  licence texts are in `src/invitekit/vendor/wa_js/` and come with the Playwright package.
- The bundled fonts — **Noto Sans Gujarati** (The Noto Project Authors), **Hind Vadodara** (Indian Type
  Foundry) and **Baloo Bhai 2** (Ek Type) — are under the SIL Open Font License 1.1; the licence texts are
  in `src/invitekit/fonts/OFL-*.txt`.
- The ready-made designs use **Cormorant Garamond** (the Cormorant Project Authors), **Great Vibes**
  (the Great Vibes Pro Project Authors), **Marcellus** (Astigmatic), **Jost** (the Jost Project Authors)
  and **Fraunces** (the Fraunces Project Authors), all under the SIL Open Font License 1.1, with their
  licence texts in `src/invitekit/designs/OFL-*.txt`. Their artwork is part of InviteKit (Apache 2.0).
