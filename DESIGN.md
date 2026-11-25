---
version: alpha
name: InviteKit
description: A local editor that makes one personal invitation card per guest and sends it on WhatsApp Web, with a person pressing Send for every guest.
colors:
  paper: "#FAF8F4"
  paper-2: "#EFEBE4"
  white: "#ffffff"
  stone: "#ECE8E1"
  stone-2: "#E0DBD2"
  hair: "#E1DDD4"
  hair-strong: "#C9C4B9"
  line-control: "#868E89"
  ink: "#1C2321"
  ink-2: "#57605C"
  action: "#1F4E8C"
  action-hover: "#173D70"
  action-tint: "#E6EEF8"
  on-action: "#ffffff"
  done: "#1E7B4F"
  amber: "#B97A00"
  amber-text: "#8A5A00"
  amber-tint: "#FBEFD3"
  blocked: "#B4182D"
  blocked-hover: "#9d1527"
  blocked-tint: "#F9E6E8"
typography:
  ui:
    fontFamily: Hind Vadodara
    fontSize: 15px
    lineHeight: 1.5
    fontWeight: 400
  display:
    fontFamily: Baloo Bhai 2
    fontWeight: 700
  t-xs:
    fontFamily: Hind Vadodara
    fontSize: 12px
  t-s:
    fontFamily: Hind Vadodara
    fontSize: 13.5px
  t-m:
    fontFamily: Hind Vadodara
    fontSize: 15px
  t-l:
    fontFamily: Hind Vadodara
    fontSize: 18.75px
  t-xl:
    fontFamily: Baloo Bhai 2
    fontSize: 23.5px
  t-2xl:
    fontFamily: Baloo Bhai 2
    fontSize: 29.25px
  t-3xl:
    fontFamily: Baloo Bhai 2
    fontSize: 36.5px
  t-4xl:
    fontFamily: Baloo Bhai 2
    fontSize: 45.75px
spacing: [2px, 4px, 6px, 8px, 12px, 16px, 20px, 24px, 32px, 40px, 48px, 64px, 80px]
rounded:
  xs: 4px
  ctl: 8px
  panel: 12px
  card: 16px
  pill: 999px
controls:
  xs: 24px
  s: 30px
  m: 36px
  l: 44px
---

# InviteKit design guidelines

The rules every screen of InviteKit follows, and the checklist a review uses. The values above are the
tokens in `src/invitekit/ui/static/app.css` (`:root`); when the two disagree, fix one of them in the
same change. Review the app against this file with the `ui-review` skill (`.claude/skills/ui-review`).

**Every size comes from a token.** Text sizes, line heights, spacing, corners, shadows and colours are
named once in `:root` and used everywhere else as `var(--…)`. `tests/test_design_tokens.py` fails on a
raw value outside `:root` and names its line, and the ui-review screenshots report any control that is
not one of the three sizes and any text off the scale. A new need gets a new token (with a comment
saying where it is used), never a one-off number.

## Overview

**What it does.** From a card PDF and a guest list, InviteKit makes one PDF per guest with their name
on it, then sends each one on WhatsApp Web while a person presses Send. It runs only on this
computer; nothing is uploaded.

**Who uses it.**
- A family preparing a wedding or another occasion, often a parent or an elder. Gujarati first,
  English second, on a Windows laptop, a few evenings before the cards must go out. Names are typed in
  Gujarati, in English, or both, and getting a name wrong is embarrassing.
- A card designer making name-wise cards for clients, faster and with more care for the details.
- Sometimes on a phone browser, to check or to send.

**How it should feel.** A calm print room: the card lies on a light work table with real rulers, and
it is the only colourful thing on screen. Pages are paper-coloured, one blue marks the thing to do
now and what is selected, and red marks only what stops a card.
Unhurried and trustworthy: nothing is sent, overwritten or lost without the person knowing.

**The signature.** The work table with rulers on the Design page, invitations dealt as tilted cards
on the table on the home page, and the same bar at the bottom of every page with the next thing to
do. Keep these; do not turn them into a generic grid of white boxes.

### Each page's one job

| Page | Address | The one job | Its primary button |
| --- | --- | --- | --- |
| Home | `#/` | Open an invitation or start one | New invitation (first card) |
| New invitation | `#/new` | Choose the card or a saved design, name it | Create the invitation |
| Guests | `#/i/<folder>/guests` | Get the right guests and their numbers | Next: Design |
| Design | `#/i/<folder>/design` | Place the names and other boxes on the card | Next: Review & make |
| Review & make | `#/i/<folder>/make` | Check every guest's card, then make the PDFs | Make the invitations |
| Send | `#/i/<folder>/send` | Choose who gets their card now, then send | Start sending |

## Colors

**The card is the only colourful thing on screen.** Wedding cards are red, maroon, gold, pink or
green; the interface around them is warm and quiet, so any card looks right and a colour in the
interface always means something. Every colour has one meaning across the whole app, and its token
is named by that role, never by its hue. Components use these tokens, never a new value; add a
token when a role has none (`tests/test_design_tokens.py` checks all of this).

| Token | Role | Use it for | Measured contrast |
| --- | --- | --- | --- |
| `paper` / `paper-2` | Page / quiet fill | Every page background; hover and pressed fills, table heads | — |
| `white` | Raised surface | Cards, tables, text boxes, menus, the bar at the bottom | — |
| `stone` / `stone-2` | The work surface / its rulers | Behind the card on the Design page and the cards on home | — |
| `ink` | Text | All body text and titles | 15.1:1 on paper |
| `ink-2` | Secondary text | Labels, notes, meta lines, quiet icons | 6.1:1 on paper, 5.3:1 on stone |
| `hair` | Separators | Lines between rows and sections | not for text or control edges |
| `hair-strong` | Edges | Edges of cards, buttons, chips, tables | never an input's edge |
| `line-control` | Control edges | Edges of inputs and text areas; the switch track | 3.4:1 on white, 3.2:1 on paper |
| `action` | Do this, and what is selected | The one filled button of a page (text `on-action`), links, the focus ring, tick boxes and switches, the selected box on the card, progress bars | white on it 8.3:1; on paper 7.8:1 |
| `action-tint` | Behind what is selected | A pressed segmented button, a chosen option card, a selected row, column tags in a text | `action` on it 7.1:1 |
| `done` | Done | "✓ Sent", "✓ Made", a finished step | 5.2:1 on white |
| `amber` / `amber-text` / `amber-tint` | Needs a look | The dot, the words and the strip of "out of date", "same number twice", a step that waits for the person | text 5.2:1 on the tint |
| `blocked` / `blocked-tint` | Stops a card | Errors, "can't send", an invalid value, the Delete and Stop words | 6.8:1 on white, 5.6:1 on the tint |

- **One filled button per page**, in `action`, in the bar at the bottom. Its peers are white buttons.
- **Selected is a blue edge and a blue tint**, never a second filled button: a pressed segmented
  button, a chosen option card, an armed tool, a ticked page.
- **A box on the card** has an `action` line with a white edge, so it shows on a cream card and on a
  dark red one. Blue here also keeps InviteKit apart from WhatsApp's green Send button.
- Amber is for what needs a look and still works; red is only for what stops a card.
- An input's edge uses `line-control`, so it reaches 3:1 against its background (WCAG 1.4.11).
- Colour is never the only signal: every state also has a word or an icon (Ready, ✓ Sent,
  Out of date, Can't send yet).

## Typography

- **Two families.** Hind Vadodara for all interface text (it covers Gujarati and Latin); Baloo Bhai 2
  for display only: the wordmark, page and dialog titles, invitation names on home, the guest's name
  while sending, and the big result line ("5 cards sent"). Fonts chosen for the cards themselves are
  the user's and never appear in the interface.
- **The scale**, 1.25 steps from 15px, with 13.5px as the one in-between step:

  | Token | Size | Used for |
  | --- | --- | --- |
  | `--t-xs` | 12px | meta lines, counts, badges, the ruler's unit |
  | `--t-s` | 13.5px | notes, field labels, hints, small controls |
  | `--t-m` | 15px | body text and every control |
  | `--t-l` | 18.75px | section titles (cards, "A saved design"), invitation names on home |
  | `--t-xl` | 23.5px | panel titles (the box being edited, the guest's name), the wordmark, small dialog titles |
  | `--t-2xl` | 29.25px | dialog titles, the result line ("5 cards sent"), the guest's name while sending |
  | `--t-3xl` | 36.5px | page titles |
  | `--t-4xl` | 45.75px | the home title |

  `--t-phone-input` (16px) is the one other size: text boxes on phones, so the browser does not zoom in.
- **Roles.** Each kind of text has one style; use it rather than a new mix.

  | Role | Style | Examples |
  | --- | --- | --- |
  | Page title | display 700, `--t-3xl`, `--lh-display`, `ink` | Guests, Review & make |
  | Dialog title | display 700, `--t-2xl` | Where to save the cards |
  | Panel title | display 700, `--t-xl` | Text (the box edited), the guest's name under the card |
  | Section title | UI 600, `--t-l`, `--lh-tight` | Make the invitations, File names and extras |
  | Group title | UI 600, `--t-m`, `--lh-tight` | Look, Pages, On page 1 |
  | Body | UI 400, `--t-m`, `--lh-body` | paragraphs, table cells, controls |
  | Note | UI 400, `--t-s`, `ink-2` | hints under a field, leads in a panel |
  | Field label | UI 400, `--t-s`, `ink-2` | Font, Size, Name of the invitation |
  | Meta | UI 400, `--t-xs`, `ink-2` | "Text, some guests", "Changed today, 14:05" |
  | Overline | UI 600, `--t-xs`, `ink-2` | groups inside a list ("Numbers"), "From the card" |

  The display font is 700 at `--t-xl` and above, 600 below (invitation names on home).
- **Floors.** Body 15px. 12px only for meta lines, never for anything the person must act on. Nothing
  below 12px. The one exception is the rulers on the Design page: their numbers are drawn like a real
  ruler, and every exact position is also given in the settings panel in full-size text.
- **Weights.** 400 body, 500 buttons and list labels, 600 titles, emphasis and the primary button, 700
  display. Nothing else.
- **Line height.** `--lh-body` 1.5 for paragraphs, `--lh-tight` 1.3 for one- or two-line interface
  text (titles, list rows, buttons), `--lh-display` 1.15 for display headings. Gujarati vowel signs
  above and below the line need this room, so nothing goes tighter.
- **Numbers** that change or line up (counts, row numbers, phone numbers, progress) use
  `font-variant-numeric: tabular-nums`.
- **Case and length.** Sentence case for everything, including buttons and titles. No all-caps
  labels. Paragraphs and leads stop at about 70 characters (`max-width: 70ch`).
- **Names are sacred.** A guest's name is never cut off without a way to see all of it (a tooltip and
  the large view), and long names wrap rather than shrink to unreadable.
- **Things are called what the person sees.** A box is labelled with what it prints ("{Name}"),
  never an internal id ("text_1"); a guest without a name is "the guest in row 3 of the list".

## Layout

- **Frames.** Home and New invitation have their own top. Inside an invitation every page shares one
  top bar (56px): back to home, the invitation's name, the save status, and the step bar. Undo and
  redo appear only on the Design page.
- **The step bar** shows the four steps in order with a short state under each ("12 guests",
  "3 out of date", "4 of 12 sent"). Every step can be opened at any time; it is a map, not a locked
  wizard. The current step carries `aria-current="page"`.
- **Full pages** use `.pagebody`: at most 1240px wide, 32px top padding, 16–40px side padding,
  20px between blocks. Focused tasks such as live sending use `.pagebody--narrow` (820px).
- **The frame.** Every page ends in the same bar, fixed to the bottom (`actionBar()` in
  `js/frame.js`): on the left the sentence that says what to do now, on the right the page's one
  filled button with quieter buttons beside it. Something that must not be pressed by mistake (Stop
  sending) sits at the far left of the bar. A person learns once where the next action is. The
  sentence does not repeat a number that stands beside it (on the button, or in the card next to
  it), and while sending it says where Send is pressed right now: here, or in the WhatsApp window.
  A page with a narrow column (sending, done, nothing to send) has a bar of the same width.
- **Lists.** The title is top left with its count beside it, search is top right, filters sit
  directly above the list on the left, and adding things happens where they land ("Add guests" above
  the table, the Add tools above the card).
- **Work pages with settings** (Review & make, Send) have a main column and a 340px side column for
  the settings and the result. Below 1100px it stacks under the main column.
- **Messages.** An error sits next to its field; a page problem is a strip under the title; short
  notes ("Saved") appear bottom left, never over the main button.
- **Design page**: the pages of the card on the left (132px, and not there at all for a one-page
  card), the card on the work surface with rulers, and the settings panel (348px).
  - The Add tools (Text, Picture, QR code, Cover box) are a row above the card, on the left; zoom is
    top right of the card area; the guest switcher is under the card.
  - The settings panel lists the boxes of the page while none is selected; a selected box shows its
    settings, with "All boxes" to go back.
  - A selected text box has a small toolbar under it for size, side and colour. Near an edge of the
    card area it moves sideways to stay in view; with no room under the box it goes above it.
  - Below 880px everything stacks (card, pages, settings), and a box's settings slide up as a sheet.
    The card area is then as tall as the room between the top bar and the bar at the bottom (at least
    `--card-area-min`), so the zoom and the guest strip are never under the bar. The guest table
    likewise never gets shorter than `--table-min`; a window too short for it scrolls the page.
- **Spacing** comes from one scale, `--sp-2` … `--sp-80`: 2, 4, 6, 8, 12, 16, 20, 24, 32, 40, 48, 64, 80px
  (a 4px grid, plus 2px and 6px for the tightest pairs). 1px is only for hairlines.

  | Between | Space |
  | --- | --- |
  | an icon and its label, a label and its field | 4–8px |
  | items in a row of controls, fields in a group | 8–12px |
  | padding inside a panel or a section | 16px (cards on pages 20px, dialogs 24px) |
  | sections of a panel, blocks of a page | 16–20px |
  | the page edge and its content | 32px top, 16–40px sides |

  Inside a group the gap is smaller than between groups, at least half as much. Group with space
  first, a background second, a line last.
- **Phones.** At 390px and at 320px the page never scrolls sideways. Wide things (the step bar, guest
  tables) scroll inside their own box, and a soft shade at its edge shows there is more that way
  (`scrollCue()` in `js/util.js`). The step you are on is
  brought into view in the step bar. Search fields and the bar's buttons take the full width. A row
  of tools or filters first drops its icons and closes up, so that it fits; a list row with two
  things (a contact's name and number) puts the second under the first, so the name keeps the row.
  Anything to press is at least 24px high, text links and fold titles included.
- **Order.** What the person came to do comes first; problems come above the things they affect;
  the action sits where the eye ends: the bar at the bottom of the page.

## Elevation & Depth

- Pages are flat: paper background, white cards with a 1px border, no shadows.
- Shadows come from six tokens, by how far something stands off what is under it:

  | Token | For |
  | --- | --- |
  | `--shadow-s` | a small button on a picture (the ⋯ on a home card) |
  | `--shadow-lift` | a thumbnail when pointed at, the chosen card's preview |
  | `--shadow-paper` | paper lying on the work surface: the cards on home, the card on the Design page |
  | `--shadow-float` | things floating over the card area (the guest strip, the hint, the box toolbar) and the toast |
  | `--shadow-pop` | lists and menus that open |
  | `--shadow-dialog` | dialogs |

  Rings (a selected option, a focused box on the card) are `0 0 0 Npx` in a colour token, not shadows.
- Dialog backdrop: `--backdrop`, dark enough to set the dialog apart.
- Layers stack on a small z-index scale: 1 for sticky table headers, 2–6 for the Design page's
  canvas layers, open menus and the shade at a table's edge, 30 for the box settings sliding up on a
  phone, 50 for the toast, 60 for floating lists, 100 for the skip link. A new layer takes a value
  from this scale.

## Shapes

- **Corners** come from five tokens, growing with the size of the thing:

  | Token | Radius | For |
  | --- | --- | --- |
  | `--r-xs` | 4px | marks inside text (column tags), tags on the card, handles |
  | `--r-ctl` | 8px | every control: buttons, fields, lists, steppers, list rows |
  | `--r-panel` | 12px | floating panels, tables, notices, option cards, status boxes |
  | `--r-card` | 16px | cards on pages, dialogs, the guest strip, the New page's choices |
  | `--r-pill` | round | chips, badges, switches, progress bars |

  Dots and swatches are circles (50%).
- Nested rounded surfaces with an even inset: outer radius = inner radius + inset.
- Icons are one stroke family (1.75px, round ends) drawn with `currentColor`. Sizes: `--icon-xs` 14px
  (inside a 24px ×), `--icon-s` 16px (small controls), `--icon-m` 18px (the default, beside 15px text),
  `--icon-l` 24px (a panel title's icon), `--icon-xl` 32px (big empty choices). No emoji as icons.

## Components

Use the existing component before writing new CSS. A one-off style is a missing component.

### Sizes

Everything you click or type into is one of three sizes, so a button, a text box and a list on one
line line up, with the same text inside:

| Size | Height | Text | Side padding (button / field) | Icon | Classes | Used for |
| --- | --- | --- | --- | --- | --- | --- |
| Small | 30px (`--ctl-s`) | 13.5px (`--t-s`) | 12px / 8px | 16px | `.btn--small`, `.iconbtn--small`, `.input--small`, `.pickbtn--small`, `.seg--small`, `.chip`, `.tagchip` | inside table rows and lines: a row's remove button, rule rows, zoom, folder places |
| Medium | 36px (`--ctl-m`) | 15px (`--t-m`) | 16px / 12px | 18px | `.btn`, `.iconbtn`, `.input`, `.pickbtn`, `.stepper`, `.seg`, `.addbtn`, `.colour__chip`, table cells | everything else: the default |
| Large | 44px (`--ctl-l`) | 15px, buttons 600 | 24px / 12px | 18px | `.actionbar .btn`, `.input--big` | the buttons in the bar at the bottom of a page (Next, Create, Start sending) and the invitation's name |

- All controls have `--r-ctl` corners. Tick boxes and radios are 18px (`--tick`), lined up with the
  first line of their label.
- The small × inside a chip or a column name is 24px (`--ctl-xs`), with a 14px icon.
- List rows (menus, pickers, the folder list) are not controls of their own: 8px × 12px padding,
  `--r-ctl` corners, the label at 15px/500 and a hint at 12px.
- A size is chosen by the place, not by the label: a toolbar of medium controls stays medium even
  when one label is long. A row of buttons that is too wide for a phone scrolls sideways inside its
  box (`.seg`), it does not shrink its text.

- **Button** (`.btn`, medium). Verb first, naming what happens, with a count when it helps:
  "Make 3 invitations", "Start sending to 6 guests", "Save the cards here". `.btn--primary` (filled, `action`)
  once per page, in the bar; `.btn--small` inside rows and lines; buttons in the bar are large; `.btn--danger` (red text) apart from the
  primary. A disabled button explains itself in its label or right beside it ("Choose who to send to").
  A press gives a little (`scale(.97)`, 120ms). While it waits on the computer, `busy(btn, "Creating…")`
  in `js/util.js` shows a spinner in place of the icon, disables it and sets `aria-busy`; `done()` puts
  it back when something fails. Every button that starts work uses it (Create, Make, Start sending,
  Save the cards here, Save the template).
- **Menu button** (`.btn--menu`, a caret after the label). Several ways to do one thing ("Add guests":
  from phone contacts, from an Excel or CSV list, one guest) in one list picker, each with a hint line.
  The card menu on home (`.deck__more`, ⋯) is the same list: Rename…, Duplicate, Show in folder,
  Remove….
- **Icon button** (`.iconbtn`, square: 36px, or 30px with `.iconbtn--small`). Always an `aria-label` and a `title` naming the action and its
  object: "Remove Asha", "Download Patel wedding", never "trash".
- **Inputs** (`.input`, `.textarea` inside `.field` with `.field__label`). Every control has
  a visible label. A placeholder shows an example ("e.g. Patel wedding"), never the instruction. An
  invalid value gets `.is-invalid`, `aria-invalid="true"` and a message under it that says what a good
  value is ("Type a number from 1 to 400 pt."), all from `fieldError()` in `js/controls.js`; the card
  keeps the last good value until the new one is right.
- **Card** (`.card`, `.card__title`). A white panel that groups one task on a page.
- **Notice** (`.notice`). An amber-tint strip with one sentence and one button, for something to do
  before carrying on ("2 cards are out of date" + "Go to Review & make"). Not for errors, not for
  success.
- **Form error** (`.form-error`). `blocked-tint` with a left rule, `role="alert"`, placed where the action
  failed. Says what did not happen and how to fix it.
- **Step bar** (`.steps`, `.step`). See Layout.
- **Table** (`.gl__table` in `.gl__scroll`). Sticky header, hover row, tabular numbers.
  - On the Guests page, "To check" comes right after the first column (usually the name), so the
    reasons are always in view.
  - In a choice list the tick box comes first, and a click anywhere on the row ticks it. Rows that
    cannot be chosen say why in the row.
  - A long list is a single stop for the Tab key: the arrow keys move between rows (Home, End and
    Page Up/Down too) and Space ticks one. A row that cannot be ticked is reached through its fix
    button.
- **Filter** (`.seg`). Buttons with counts ("Ready 6"), `aria-pressed`; options with nothing in them
  are hidden, except "All".
- **Segmented choice** (`.seg` with `aria-pressed`). Two to five short choices, all in view, for a
  setting picked often: cards at a time (10 / 25 / 50 / Everyone), all or any of the conditions. More
  than five, or long labels: a list picker.

### Which control for which choice

One rule per kind of choice, the same everywhere. A new need takes the control of its row.

| The person needs to… | Control |
| --- | --- |
| pick 1 of 2–4 short options, often (alignment, filters with counts, cards at a time) | segmented buttons (`.seg`), all in view |
| pick 1 of 2–4 options that need a sentence | option cards (`optionCards()`) |
| pick 1 of many (fonts, columns, sheets, guests, pages, units, country codes) | a button showing the choice that opens a searchable list (`pickerButton()`, `choiceButton()`); never a native dropdown |
| turn something on or off at once | a switch |
| tick items in a list | tick boxes, with the count and the quick choices in a bar above the list |
| set a number by feel (text size) | − / + stepper with common values |
| set an exact number (position) | a number box with its unit inside |
| set a share (opacity) | a slider with a % box |
| pick a colour | the card's own colours first, then recent ones, then any colour |
| write text with guest values | a text box where column names show as tags |
| do a rare thing to one item | a ⋯ menu with words (`.deck__more`, `.design__more`) |

**Icon-only buttons** are kept to the ones everybody knows, each with a tooltip and a name for
screen readers: back, close and remove (×, the bin in a table row), undo and redo, zoom − and +, the
− and + of a stepper, help (?), more (⋯), and show/hide (the eye) in the list of boxes. Every other
button has a word.

### Choosing and entering values

All in `js/controls.js` (and `js/rules.js`), built on native buttons and inputs, so the keyboard and a
screen reader work as everywhere else.

- **Floating panel** (`openPopover()`). Opens under its button (above it near the bottom of the
  window), follows it when the page moves, closes on Esc, a click outside or Tab away, and gives the
  focus back to the button.
- **List picker** (`listPicker()`, `pickerButton()` for a button that shows the choice). The choice for
  any list longer than a few items: fonts (each name in its own font), columns, sheets, guests, zoom
  sizes, country codes, rule values. A search box when the list is long; the arrow keys move, Enter
  picks, typing searches. Items can carry a hint line ("23 guests", "Guest 2, row 3") and groups.
  `allowNew` lets a person use something the list does not have ("Use +852", "Use “Mumbai”").
- **Stepper** (`stepper()`). A number with − and + (arrow keys too, Shift for ten), the unit inside,
  and a ▾ of common values where there are some (text sizes). An empty box means "the default",
  shown as the placeholder.
- **Option cards** (`optionCards()`, `.opts`/`.opt`). Two to four choices that need a sentence each
  ("Too long for its box": make it smaller / wrap / let it run over). Radios underneath.
- **Colour picker** (`colourPicker()`). A swatch and a hex box; the panel offers the card's own
  colours (sampled from the page), recent colours, a "none" choice where empty is allowed, and a
  colour from the screen.
- **Page ticks** (`pageTicks()`). A small picture of each page to tick; "On every page." when all are.
- **Column tags** (`tokenField()`). In any text that can hold `{Column}`, the tags are drawn as
  blue-tint marks behind the text (`.tokfield__back`, transparent text, `aria-hidden`), so typing,
  undo and Gujarati input stay those of a plain text box. Typing `{` offers the columns as you type;
  Enter or `}` finishes the tag, Esc leaves it.
- **Rule builder** (`ruleBuilder()`). "Only some guests" as sentences: *column* · *is / is not /
  contains / is empty / is filled in* · values as removable tags, joined by "and" or "or", with a live
  count ("68 of 300 guests get this box."). A rule it cannot show as rows (written by hand in
  `project.yaml`) is shown as it is, not changed.
- **Chip** (`.chip`). Small rounded buttons that insert a guest-list column into a text, or jump to a
  place.
- **Dialog** (native `<dialog>` opened with `showModal()`). For a focused side task: choosing a
  folder, saving a design, an RSVP link, a card shown large. The steps themselves are pages, never
  dialogs. Title in the display font, one lead line, actions at the bottom right: Cancel, then the
  primary. A dialog taller than the screen scrolls, and its actions stay in view at its foot.
- **Asking first** (`ask()` in `js/ask.js`). The only way to confirm something that cannot be undone;
  never the browser's `confirm()` or `alert()`. The title names the action and the object, the
  action button says what it does in red (`.btn--danger-solid`), and Cancel has the focus.
- **Toast** (`#toast`). A short note that something finished ("Saved", "Copied"), in a polite live
  region; hides after 2.6s, errors after 6s. Never the only place an error or a decision appears.
- **Progress** (`.progress`). A bar plus words: "12 of 40: Asha".
- **Drop zone** (`.drop`, `.choice`). Click or drop a file; once chosen, shows "✓ file name". The card
  on the New page also shows its first page, "2 pages · 148 × 210 mm" and "Choose another PDF", so a
  wrong file is seen before anything is made from it; a file that cannot be read is refused there.
- **Card gallery** (`.tiles`, `.tile`). The guest's card as a picture, the name, and the state in
  words.
- **Folder line** (`.folderline`). The full path where the cards are saved and a Change… button that
  opens the folder chooser.
- **Empty state** (`.emptystate`). Says what will be here and offers one next action ("No guests yet"
  with "Add guests"). A page that needs an earlier step says so; it never shows made-up rows.
- **Guide line** (`.guide`, with `role="status"`). The one sentence in the bar at the bottom of the
  page that says what to do now; see Behaviour. At most one link in it.
- **Help** (`openHelp()` in `js/help.js`, the **?** in the top bar). A floating panel for the page
  you are on: a title, one sentence on what the page is for, four or five lines on how it works,
  and the keyboard shortcuts on Design. Text only; it never replaces a label on the page.
- **First run** (`.firstrun` on home). Shown only while there are no invitations: what you need
  (the card as a PDF, the guests' numbers, WhatsApp on your phone) and the four steps.
- **Folded settings** (`fold()` in `js/inspector.js`). Settings most boxes never need (too long,
  which guests, blank values, position) are one line each: the title, and under it the choice in
  force. A click opens it, and what the person opened stays open while they work. "What to print"
  and "Look" are always open. Everything that folds opens with the same arrow at the right of its
  title (`.insp__caret`): these settings, More, and the settings cards on Review & make and Send.
  The line under the title shows only while it is folded; open, the choices themselves say it.
- **Long lists of buttons** (`rove()` in `js/util.js`). The card gallery and the list of problems
  are one Tab stop each; the arrow keys move inside, Home and End go to the ends. A table that is
  typed into (Guests) keeps Tab between its cells and has a "Skip the guest table" link before it.
- **Guest switcher** (`#guestCount` under the card). The guest's name and "Guest 2 of 300, row 3" are
  one button that opens a list picker of every guest, searchable by name.

## Writing

- **Voice.** Calm, plain and kind, like a helper who has done this before. Short sentences, everyday
  words, "you" for the person. InviteKit speaks of itself by name ("InviteKit opens WhatsApp Web"),
  never "we". No "please", no "successfully", no "Oops", no exclamation marks.
- **One word per thing.**
  - *invitation*: the whole job, as listed on home;
  - *card*: a PDF, either the blank one from the designer ("your card") or a guest's own
    ("Asha's card");
  - *guest* and *guest list*;
  - *saved design*: a `.invitekit` file;
  - *make* (not generate, build or export);
  - *send*;
  - *folder*;
  - *WhatsApp Web*.

  Use "row" only to help find a guest in Excel.
- **Status pairs.** In-progress and done use the same verb: "Saving…" then "All changes saved";
  "Making invitations" then "12 invitations made"; "Opening WhatsApp…" then "5 cards sent".
- **Problems and notes** speak of the guest, the box and the guest list, never of rows, fields or
  setting names, and never show a technical reason (a timeout, a file path of the program). The
  technical reason goes to the log. A name or a text inside a message is in ‘quotes’, on one line.
  A problem every guest shares is said once ("300 cards get the same file name ‘card.pdf’"), not
  once per guest.
- **Errors** say what did not happen and what to do, next to where it happened: "This folder already
  holds the cards of another invitation. Choose another folder, or make a new one inside it."
- **Blocked states** name the fix and link to it ("No number column chosen" + Choose the column).
- **Confirmations** only for what cannot be undone. The title names the action and the object
  ("Remove the column City?"); the buttons say the action ("Remove column", "Cancel"), never OK/Yes.
  A short text (a new name) is asked with `askText()`, which refuses an empty answer in words.
- **Removing an invitation** moves it to the "Removed invitations" folder inside the InviteKit folder,
  with its cards and guest list; the question says so. Nothing is deleted.
- **Counts and times** go through `plural()` and `shortTime()` in `js/util.js`.
- **Whole sentences.** Write each message as one string with its values in place, never glued from
  pieces. That keeps a Gujarati interface possible later.

## Behaviour

These are promises the interface makes, and every screen keeps them.

- **It saves as you go.** Design changes are saved about 0.7s after the last change, the guest list
  about 1s after typing stops. The top bar always says Saving…, All changes saved, or what went wrong.
  There are no Save buttons (Ctrl+S saves at once).
- **Nothing is sent without a person.** For each guest the chat opens and the person presses Send.
  Skip this guest and Stop sending are always there.
- **Nothing goes to the wrong person.** Numbers are read as people type them (spaces, dashes, a
  leading 0, Gujarati or Hindi digits). A number that could reach someone else is refused, saying
  why: a digit too many or too few, two numbers in one cell, a number Excel shortened (`9.88E+09`).
- **Every guest gets the right card once.** The send log keeps which card went out. A guest whose
  card was corrected after it was sent is offered the new one ("Their card changed after it was
  sent"); one who waits for a fix still shows "Got an earlier card".
- **Nothing is overwritten or lost quietly.**
  - The first save keeps a `.bak` copy.
  - Moving the cards' folder stops if a file is in the way.
  - Removing something asks first, or can be undone.
- **Calm by default.** Cards go out a few at a time (25 the first time) with a pause between them,
  and the Send page says when today has been a lot.
- **Always a way forward.** Every problem says how to fix it and has a button that goes there.
- **The page says what to do now.** One sentence in the bar at the bottom (`.guide`) names the next
  thing from the invitation's state: "Add your guests…", "3 guests need a look", "3 cards need making again",
  "8 cards are made and can be sent. 1 guest waits for a fix." On the Design page the line is on
  the card area itself: with an empty card the Text tool is already on and the card says "Drag on the card
  where the guest's name goes". No tour and no manual; the **?** in the top bar answers "how?".
- **The main button can always work.** It is the thing the line asks for. It is never a button
  that cannot succeed (a Make button when every card left has a problem) and never greyed out with
  nothing to say: a finished Send page says "All 8 cards are sent" instead. On an empty card "Next"
  is white until a box is placed; with nothing placed, Review & make offers "Go to Design".
- **An invitation opens where the work is:** Guests while there are none, Design while nothing is
  placed, Review & make while cards are missing or out of date, Send after that.
- **A fix is one click away from its problem.** A blank value opens the guest list at that cell
  (the box can be changed instead, on the Design page); anything else opens the Design page at the
  guest and the box.
- **Work carries on in the background.** Making and sending keep going when you look at another step;
  the step bar shows it, and coming back shows the progress.
- **Names stay as typed.** An invitation keeps the name it was given, in any language and with its
  spaces (`name` in `project.yaml`); only its folder name is made safe for the disk.
- **Long lists stay quick.** With 300 guests, Review & make takes a few seconds the first time after
  InviteKit starts (each name is measured once) and well under a second after that. A page that has
  to wait says what it is doing ("Checking all 300 guests' cards…").
- **It stays on this computer,** and the page says so where personal data appears.

## Motion

- Motion only explains a change: cards dealt onto the table on home (once, staggered 70ms), a card
  lifting when pointed at, a switch sliding, a progress bar filling. Typing, filtering, switching
  steps and row hovers get no motion beyond a colour change.
- Durations: feedback 100–160ms, small transitions 150–250ms, nothing longer than 300ms except the
  one-off deal on home (450ms). A button press: `scale(.97)` for 120ms. A busy spinner turns once in
  700ms; under reduced motion it stands still as a ring.
- Entering uses ease-out, for example `cubic-bezier(0.23, 1, 0.32, 1)`. Never ease-in.
- Transition named properties only, never `all`. Move things with `transform` and `opacity`, not
  `width`, `height`, `top` or `left`.
- Hover-only effects sit inside `@media (hover: hover)`, so a tap on a phone does not leave them
  stuck.
- Under `prefers-reduced-motion: reduce` movement stops; a fade may stay.

## Accessibility

The bar is WCAG 2.2 AA, checked in the browser, not assumed.

- **Contrast**: text 4.5:1 (3:1 at 24px, or 18.7px bold); control edges, focus rings and meaningful
  icons 3:1. Measure the real pair on its real background; the Colors table has the main ones.
- **Keyboard**: everything works without a mouse, in visual order.
  - The focus ring is visible on every control (`:focus-visible`, 2px `action`), and nothing
    removes it without a replacement.
  - Esc closes dialogs. Focus moves into a dialog when it opens and back to its button when it closes.
  - When the page or step changes, focus moves to the new page and the window title says where you are.
- **Names**: every control has an accessible name that includes its visible text. Pictures of cards
  say whose card they are ("Card for Asha"); decorative pictures have `alt=""`.
- **Announcements**: the save status, sending status and result counts sit in polite live regions;
  errors that block use `role="alert"`.
- **Targets** are at least 24×24px, and 34–44px for anything used often; a tick box and its label are
  one target.
- **Zoom and reflow**: usable at 200% zoom and at 320px wide without the page scrolling sideways.
- **Language**: the page is `lang="en"`. Gujarati names display as typed and must never be clipped.
- The skip link to the main content stays the first focusable element.

## Review checklist

Go through it for every page, at 1440px and at 390px wide, with a long guest list.

1. **The one job.** Can a first-time person finish the step without help? Is the one thing to do
   obvious, with one filled button in the bar at the bottom?
2. **Every state.** Empty, loading, working, done, error; no guest list; 300 guests; a very long or
   Gujarati name; nothing to send; background work running.
3. **Words.** Verb-first buttons, one word per thing, errors that say how to fix, no glued strings.
4. **Colour.** Tokens only, one meaning per colour, measured contrast, never colour alone.
5. **Keyboard and screen reader.** Tab through it; check names, focus, dialogs and announcements.
6. **Phone and zoom.** No sideways page scroll at 390px and 320px; usable at 200%.
7. **Motion.** Each animation has a reason, stays inside the durations above, and stops under
   reduced motion.
8. **Trust.** Saving is shown, nothing is sent or overwritten without the person, background work is
   visible.
9. **Guidance.** Does the line under the title say what to do now, and does the main button do
   it? Walk the page from an empty invitation and from a finished one: no dead end, no made-up rows.
10. **Consistency.** Existing components and tokens, no one-off styles, the same spacing steps.
   Controls on one line are the same size; text uses the roles in Typography; the token test passes.

---

*Built from these skills, in our own words: ui-skills by ibelick (improve-ui, baseline-ui,
fixing-accessibility, create-design-md), UI/UX Pro Max by Next Level Builder, frontend-design by
Anthropic, improve-animations by Emil Kowalski, improve by shadcn, better-ui and its companion skills
by Jakub Krehel, interface-design by Damola Akinleye, and interaction-design by Seth Hobson.*
