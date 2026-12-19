# InviteKit features

Everything InviteKit can do today (version 0.2.0, November 2026). How to use each part is in the
[guide](docs/GUIDE.md); what may come next is in the [roadmap](ROADMAP.md).

## Any language, any script

- **Names in any script.** Each guest's name is set the way its script needs: letters joined,
  conjuncts and vowel signs in place, right to left for Arabic, Urdu, Persian and Hebrew. Tested on
  every change in 29 scripts: Latin, Devanagari, Bengali, Gujarati, Gurmukhi, Odia, Tamil, Telugu,
  Kannada, Malayalam, Sinhala, Arabic, Hebrew, Chinese, Japanese, Korean, Thai, Lao, Khmer, Burmese,
  Tibetan, Cyrillic, Greek, Armenian, Georgian, Ethiopic, Cherokee, Ol Chiki and Meitei; more than 40
  languages tried.
- **A font for every script, chosen for you.** The built-in fonts pick a font made for each guest's
  script, so one invitation can go to guests who write in Hindi, Arabic and English. New invitations
  start this way; your own fonts and the bundled ones are there for a particular look.
- **Guest lists, contacts and messages in any language**, and phone numbers from any country with
  their country code, or a default code for those written without one.
- **Digits from any keyboard**: numbers typed in Gujarati, Devanagari, Bengali, Arabic, Thai or other
  digits are read as digits.
- **Extras for Gujarati invitations**: ready-made columns (Gujarati Name, a Title column that suggests
  શ્રી, શ્રીમતી…, a સહપરિવાર tick) and some Gujarati column names understood when importing. Helpers like
  these for more languages are planned.
- Not yet: vertical writing, colour emoji, and the editor's own text in other languages (it is in
  English; translations are welcome).

## Personalised cards, one for every guest

- **Any card, any layout.** Start from your own PDF card (one or many pages). Nothing about a
  particular card or event is built in: every setting lives in the project file (`project.yaml`).
- **Any number of fields, on any pages.** Text, pictures, QR codes and cover boxes; each on one page,
  several pages, every page, odd/even pages, or "the last page".
- **Text from the guest list.** `{Name}`, `{City}` or any column, in any language, with spaces in
  column names; several columns in one field; built-ins `{_n}` (1, 2, 3…), `{_row}` and `{_total}`.
- **Fonts.** Built-in fonts for every script, five bundled fonts for Gujarati and Latin letters (Noto
  Sans Gujarati, Hind Vadodara Regular, Medium and SemiBold, Baloo Bhai 2, each with a bold file), and
  your own `.ttf`/`.otf` fonts. InviteKit warns when a chosen font is missing a letter used in your list.
- **Bold, italic, underline, strikethrough** per text box, with B / I / U / S buttons. Bold and italic
  use the font's own bold and italic files, found next to it by name (the bundled fonts have bold;
  the built-in fonts have bold and italic for Latin letters, and bold for Gujarati); a check says
  when a font has none.
- **Text styling.** Font, size, colour (codes, `rgb()` or names like maroon or gold), alignment left,
  centre, right or justified, top, middle or bottom in the box, line spacing, opacity, rotation
  (0/90/180/270), wrapping onto more lines, and HTML-style markup for mixed colours in one line.
  Reusable named styles and project-wide defaults.
- **Long names handled.** Text that does not fit can shrink down to a smallest size you choose,
  or be reported so you can fix it. *Longest name* jumps to the guest most likely to overflow.
- **Blank cells handled.** A box whose guest value is blank is left off that guest's card, and nothing
  is printed for it (the default); per box you can instead make it a problem to fix, or print the rest.
- **Only some guests get a field.** Rules such as "Side is Bride", "Family is filled in",
  "City contains Dubai", combined with all / any / not. The same rules can choose which rows
  get a card at all.
- **Pictures** (PNG/JPG), the same for everyone or a different one per guest (`photos/{Photo}`).
- **QR codes** made per guest: map links, RSVP links, any text; colour, background, border and
  error correction.
- **Cover boxes** to hide something printed on the card (a sample name, a stamp) before writing
  over it; fill, outline, rounded corners and see-through.
- **Output.** One PDF per guest named as you like (`{Name}.pdf`, unsafe characters removed,
  duplicates numbered), and optionally one PDF with every card for the printer, a zip of all
  the PDFs, only some of the card's pages, smaller files for WhatsApp, and each card as pictures
  (JPG, one per page) for a status, a story or any other app.
- **Positions** in points, millimetres, centimetres or inches; switching units converts every box.
- **Guest lists** from Excel (`.xlsx`, `.xlsm`, any sheet, column names on any row) or CSV/TSV.
  Numbers read the way you typed them (`11`, not `11.0`).
- **Checks before making anything.** Every problem for every guest is listed (too long, blank,
  missing column, missing font letter, unreadable picture); a problem with one guest never stops
  the others.

## The visual editor (`invitekit ui`, or InviteKit.exe)

- **Your invitations** as a deck of cards, each saying how far it is ("112 guests", "3 cards out of
  date", "40 of 112 sent") and when it last changed, the latest first. A ⋯ menu on each to rename,
  duplicate, show the folder, or remove it (into a *Removed invitations* folder; nothing is deleted).
- **New invitation** on its own page: your card (PDF), clicked or dropped in and shown with its first
  page, pages and size, or a design (ready-made or saved); then straight to the guests.
- **It leads the way.** Before the first invitation, home says what you need and how it goes. A line
  in the bar at the bottom of every page says what to do now, the one blue button beside it does it, and nothing ends in a dead
  end: a guest with a problem waits while the others are made and sent. The **?** in the top bar
  explains the page in a few lines. An invitation opens at the first step that still needs work.
- **Four steps, each its own page**: Guests, Design, Review & make, Send. The bar at the top shows how
  far each one is ("12 guests", "3 out of date", "40 of 112 sent") and goes to any step at any time.
  Each page has its own address, so Back, Forward and refresh work.
- **Everything saves as you go**, design and guest list alike: *Saving…*, then *All changes saved*.
  The first change keeps a `.bak` copy. Undo/redo (Ctrl+Z, Ctrl+Shift+Z); Ctrl+S saves at once.
- **One look everywhere**: a paper-quiet interface where the card is the only colourful thing; one
  blue for what to press and what is selected; the same control for the same kind of choice on
  every page.
- **Design: the card on a work surface with rulers**, drawn by the same engine that makes the PDFs, for
  a real guest. The Add tools sit above the card, and a selected text has a quick toolbar for size,
  side and colour. Switch guests with arrows, PgUp/PgDn, or find one by name. Zoom to fit or 50–200%.
- **Place things by hand.** Add text, a picture, a QR code or a cover box and drag it onto the card;
  move, resize with handles, nudge with the arrow keys (Shift for bigger steps), zoom.
- **Settings panel** for the selected box: what to print, with the columns shown as tags in the text
  (type `{` to choose one, or click a column chip) and a live preview for this guest; a font list with
  each font in its own letters; sizes with − / + and the common sizes; colours taken from the card
  itself, recent colours and an eyedropper; alignment; long-text and blank-cell handling as choices
  with a sentence each; which guests get it, written as a sentence ("City is Surat or Rajkot") with a
  live count of the guests; which pages, as page pictures to tick; exact position. With nothing
  selected: guest list (and its Excel sheet), card, defaults, units.
- **Review & make**: every problem for every guest in one list (click one to see that guest and box in
  the design), and a **gallery of every guest's card**, each marked made, out of date or not made yet,
  with filters, search and a large view (arrow keys for the next guest). **Make only the cards that
  changed**, or all of them; the all-cards PDF and the zip always hold every card. File names and
  extras are set here. Open the folder, download the zip or the all-cards PDF.
- **Choose where the cards are saved**: a folder chooser with Desktop, Documents, Downloads and your
  drives, and *New folder*. The cards already made move along (or stay, if you prefer), and the
  record of who was sent their card always comes too. Nothing is overwritten; another invitation's
  folder is not offered. A saved design never takes a folder from your computer with it.
- **Send**: every guest in one table with their number, card and status (ready, sent with the day and
  time, skipped or not on WhatsApp last time, or what is in the way, with a button to fix it). Tick
  who gets their card now; filter and search by name or number. The WhatsApp settings are here.
- Runs only on your computer: it answers on this computer only and needs a secret key from the page.

## The guest list

- **One page for all guests**, edited in InviteKit and saved into your Excel or CSV file as you type;
  without a list yet, InviteKit makes `guests.xlsx`.
- **Add guests**, in one menu: **from phone contacts**, a contacts file (`.vcf`) from Android, iPhone (iCloud) or Google
  Contacts, a Google Contacts CSV, or any Excel/CSV with names and numbers. Names in any language
  come through as they are in the phone. Tick who to invite; contacts already in the list are marked; numbers with
  several entries let you pick which one. The contacts file is only read, never kept.
- **From an Excel or CSV list** with column matching: each column of the guest list is matched to
  your file's column by meaning (*Guest Name* → *Name*, *Mobile No* → *Phone*), changeable, with the
  file's other columns brought along if you like and a preview first.
- **Add columns**: Phone, or any column you name, in any language; for Gujarati invitations also
  Gujarati Name, Title (suggests શ્રી, શ્રીમતી, ભાઈ, બેન, કુ., ડૉ.) and a સહપરિવાર tick box.
- **Remove columns** with the × in a column's heading, also one already in your Excel or CSV file
  (it is taken out of the file; the backup copy keeps it). A warning first says if the card, the
  file names or the WhatsApp settings use that column.
- **Fast typing**: Enter moves down a column like a spreadsheet; Enter on the last guest adds one.
  Search, "only guests to check", remove with Undo.
- **Warnings while you type**: a guest with no name, the same number twice (also when written
  differently), something that cannot be a phone number, and names that look like the same person,
  in any script (*Ana Silva* / *Anna Silva*, *Анна Петрова* / *Ана Петрова*, *Rameshbhai Patel* /
  *Ramesh Patel*; *Ramesh* / *Rakesh* are not flagged).
- **Careful saving**: only changed cells are written, so formatting, formulas and other sheets stay;
  numbers stay numbers; the first save keeps a `.bak` copy; if the file was changed in Excel
  meanwhile, InviteKit says so instead of overwriting it; a file open in Excel gives a clear message.

## Templates

- **Save as a template**: an invitation's design in one `.invitekit` file (the card, boxes and
  settings, fonts, pictures, file names, WhatsApp message), never guests, numbers or made PDFs.
- **Four ready-made designs** for when there is no card from a designer: *Wedding · classic* (deep red
  and gold, an arch and rosettes), *Wedding · modern* (warm white, olive branches), *Birthday*
  (confetti and balloons) and *Celebration* (midnight blue, string lights; a festival, an anniversary,
  a new home). A5, every word a box you can change, in any language; the guest's name in a font made
  for its script.
- **New invitation › A design**: a new invitation with an empty guest list that already has the
  columns the design uses, opened at the Guests step. A preview shows each design with its column
  names where the guest's details go.
- **Share designs**: download the file to send it; **Add a design file** brings in one you received,
  after checking it only contains its own files and stays inside its folder.
- From the command line too: `invitekit template save | new | info`.

## RSVP with a Google Form (no server)

- **Make an RSVP link…** on a QR code box, or **Add an RSVP link…** to the WhatsApp message: paste
  your Google Form's pre-filled link, and every guest gets a link with their name already filled in.
  Answers arrive in your own form and Google Sheet; nothing goes through InviteKit.
- InviteKit finds the answers in the link, matches the name you typed to the guest list, keeps
  other answers the same for everyone, and previews the link for the guest on screen.
- `{Column|url}` makes any value safe inside a link, including names in any script.

## Sending on WhatsApp

- **The card as a PDF or as a picture**: a picture shows right in the chat, with nothing to open
  (one picture per page, the message with the first); a PDF is best for printing and links.
- **Each guest's own card with your message**, sent from your WhatsApp through WhatsApp Web, in a
  browser window InviteKit opens (Microsoft Edge or Chrome). Log in once with the QR code; the
  login is remembered on this computer until you choose *Forget*.
- **You stay in charge**: for each guest InviteKit checks the number is on WhatsApp, shows their
  chat, and waits for you to press **Send to &lt;name&gt;** (Enter works). Skip or Stop at any time;
  a double click can never send to the next guest. Also from the command line (`invitekit send`).
- **Sending automatically, if you choose it**: *Keep sending without me pressing Send* (off by default,
  never remembered) presses Send for you, 10 to 20 seconds after WhatsApp confirms each card was sent.
  A warning in red says the risk: WhatsApp may block the number. It stops at the first card that
  cannot be sent, *Stop sending* stops it at once, and the log marks each card "sent automatically".
  Command line: `invitekit send --auto`, after a warning and a question.
- **Choose who gets their card**: the guests not sent yet are ticked; untick anyone to leave them
  for later, or tick a guest who was already sent to send their card again.
- **The message** may be in any language and use any column (`Dear {Name}`, `नमस्ते {Name}`,
  `عزيزتي {Name}`, `જય શ્રી કૃષ્ણ {Name}`) and several lines; a preview shows
  it for the first chosen guest before anything starts. **Bold**, *italic*, ~~strikethrough~~ and
  `monospace` with buttons above the message (WhatsApp's own `*…*`, `_…_`, `~…~`, ```` ```…``` ````
  marks), shown styled in the preview.
- **Numbers tidied**: spaces, dashes and brackets ignored, a leading 0 dropped, digits from any
  keyboard read as digits; numbers from any country keep their code (`+971…`, `+44…`), and numbers
  written without one get the default (91 unless you choose another). Each number is shown with its
  whole country code. A number with a digit too many or too few, two numbers in one cell, or one
  Excel shortened (`9.88E+09`) is refused, saying why. Guests with no number, a wrong number or no
  PDF yet are listed before sending starts.
- **Calm batches**: choose how many cards to send now (10, 25, 50, 100 or 200); InviteKit stops after
  that many with "time for a break", waits a few seconds between cards, and never sends more than
  200 in one day. Many cards in one go is what WhatsApp most often treats as spam.
- **Stop and continue later**: every result is written to `whatsapp-log.csv`; guests already sent
  are not offered again (unless you ask), also when rows moved.
- **The right card, always**: InviteKit remembers what each PDF was made for, and holds back a
  guest whose card no longer matches the list (a corrected name, a guest who moved up a row).
- **Reviewed and private**: the WhatsApp helper (WA-JS, Apache-2.0) is bundled and checked
  against its known checksum before loading; its usage reporting and outside link-preview
  servers are switched off. If it cannot start after a WhatsApp update, InviteKit falls back to
  clicking through the page (attach, paste or drop) and writes a debug file with no personal data.

## The Windows app

- **InviteKit.exe**: unzip and double-click; no Python needed. Opens the editor on
  `Documents\InviteKit` (also when OneDrive moved Documents), with an example invitation the first
  time; double-clicking again while it is open just shows it.
- A self-test (`InviteKit.exe --self-test`) checks each build before it is released.
- **A new version is out**: a note on the home page with a button to its download page. The editor
  asks GitHub for the latest version number at most once a day, and sends nothing else; *Skip this
  version* hides the note, and the question can be turned off.
- A read-me explains the "Windows protected your PC" step for an unsigned app, and updating.

## Command line

`invitekit ui`, `init` (starter project from a PDF), `inspect` (pages, columns, fields), `grid`
(card with a measuring grid and the field boxes), `preview` (PNG of one guest, with boxes),
`check`, `build` (all guests or some rows), `send` (WhatsApp, in batches), `template`
(save, new, info). Usable from Python too
(`load_project`, `Engine`, `build`), with a schema of every setting for building forms.

## Privacy, safety and licence

- Your cards, guest lists and phone numbers stay on your computer; the `projects/` and `templates/`
  folders are never uploaded to GitHub. Apart from WhatsApp Web when you send, the editor's only
  question to the internet is whether a newer version is out (it can be turned off).
- Backups before overwriting: `project.yaml.bak`, `guests.xlsx.bak`.
- A test suite (`pytest`, run before every change is pushed) covers making cards, the guest list,
  sending and the editor, including a card in each of the 29 scripts; each Windows build checks
  itself before it is released.
- Open source under the Apache License 2.0. It is built on PyMuPDF (GNU AGPL v3), so the Windows app,
  which includes it, follows the AGPL as a whole; see [Licences](docs/GUIDE.md#licences).
