<p align="center">
  <img src="docs/images/logo.png" width="84" height="84" alt="">
</p>

<h1 align="center">InviteKit</h1>

<p align="center">
  <b>A personal invitation card for every guest, in their own language, sent on WhatsApp.</b><br>
  अमित गुप्ता · ليلى الحسيني · 黄静 · Carlos Ruiz · கார்த்திக் ராமன் · Анна Петрова · 高橋 大輔 · Wanjiru Kamau
</p>

<p align="center">
  <a href="../../releases"><b>Download for Windows</b></a>
  &nbsp;·&nbsp; <a href="docs/GUIDE.md">Guide</a>
  &nbsp;·&nbsp; <a href="FEATURES.md">Features</a>
  &nbsp;·&nbsp; <a href="ROADMAP.md">Roadmap</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/licence-Apache%202.0-1F4E8C" alt="Licence: Apache 2.0">
  <img src="https://img.shields.io/badge/python-3.10%2B-1F4E8C" alt="Python 3.10 or newer">
  <img src="https://img.shields.io/badge/names-any%20language-1F4E8C" alt="Names in any language">
  <img src="https://img.shields.io/badge/runs-on%20your%20computer-1E7B4F" alt="Runs on your computer">
</p>

<p align="center">
  <img src="docs/images/hero.webp" width="100%" alt="InviteKit's Design page: a wedding card on a work table with rulers, a guest's name in Hindi placed on it, the settings beside it; in front, a phone showing the guest list with names in Hindi, Arabic, Chinese, Spanish, Tamil, Russian and Japanese">
</p>

InviteKit takes the card your designer made (a PDF) and your guest list, and makes **one card for
every guest**, with their name written the way they write it: अमित गुप्ता, ليلى الحسيني, 黄静 or
Carlos Ruiz. Then it sends each guest their own card on WhatsApp, with **you pressing Send** for every
one of them.

A wedding, a birthday, a festival, a school or community event: any occasion with a guest list. It runs
on your own computer. Your guest list, the phone numbers and the cards never leave it.

## Every language, every script

<p align="center">
  <img src="docs/images/languages.webp" width="100%" alt="One card made for sixteen guests: their names in Hindi, Arabic, Chinese, Tamil, Russian, Japanese, Bengali, Korean, Hebrew, Thai, Urdu, Greek, Gujarati, Amharic, Spanish and Malayalam">
</p>

These are cards InviteKit made, from one design and one guest list. Each name is set the way its
script needs: letters joined, conjuncts and vowel signs in place, right to left where it should be.

- **Names in any script.** More than 40 languages tried, in 29 scripts that the tests check on every
  change: Latin (English, Spanish, French, German, Portuguese, Turkish, Polish, Vietnamese, Yoruba and
  more), Devanagari (Hindi, Marathi, Nepali), Bengali and Assamese, Gujarati, Gurmukhi (Punjabi), Odia,
  Tamil, Telugu, Kannada, Malayalam, Sinhala, Arabic (Arabic, Urdu, Persian), Hebrew, Chinese,
  Japanese, Korean, Thai, Lao, Khmer, Burmese, Tibetan, Cyrillic, Greek, Armenian, Georgian, Ethiopic
  (Amharic), Cherokee, Ol Chiki (Santali) and Meitei.
- **One guest list, many languages.** Each guest's name is printed in a font made for their script,
  chosen automatically, so one invitation can go to guests who write in Hindi, Arabic and English.
  For a particular look, add your own font file for any script ([fonts in the guide](docs/GUIDE.md#fonts)).
- **Phone numbers from any country**, written with their country code (`+971…`, `+44…`, `+86…`), and
  a default code for the numbers written without one. Digits typed on Arabic, Devanagari, Bengali,
  Thai or other keyboards are read as digits.
- **Messages in any language**, with the guest's own name in them: `नमस्ते {Name}`, `Querida {Name}`,
  `عزيزتي {Name}`.
- **Spotting the same guest twice** works in every script: *Ana Silva* and *Anna Silva*, *Анна Петрова*
  and *Ана Петрова*, the same number written two ways.

Good to know: the app's own buttons and text are in English for now, and translations are welcome.
Vertical writing (traditional Mongolian, vertical Chinese or Japanese) is not supported, and emoji
print in black and white. A few guest-list helpers know Gujarati especially well today, such as title
suggestions and a "with family" tick; [more languages are planned](ROADMAP.md).

## Ready-made designs

<p align="center">
  <img src="docs/images/designs.webp" width="100%" alt="The four ready-made designs: a classic wedding card in deep red and gold with an arch, a guest's name in Hindi; a modern wedding card in warm white with olive branches; a birthday card with confetti, balloons and a big 30, a guest's name in Chinese; a midnight-blue celebration card with string lights, a guest's name in Arabic">
</p>

No card from a designer? Start from one of four ready-made designs: a classic wedding in deep red and
gold, a modern wedding with olive branches, a birthday with confetti and balloons, and a midnight-blue
celebration for a festival, an anniversary or a new home. Every word on them is a box you can change,
in any language, and each guest's name is printed in a font made for its script.

## How it works

An invitation goes through four steps. The bar at the top shows how far each one is, and the bar at
the bottom always says what to do next.

**1 · Guests.** Bring in your guests from your phone's contacts or from an Excel list, or type them
in. InviteKit flags what needs a second look while you type: a missing number, the same number twice,
two spellings of one person, a number Excel shortened.

<p align="center"><img src="docs/images/guests.webp" width="100%" alt="The Guests page: guests named in Hindi, Arabic, Chinese, Spanish, Tamil, Russian, Japanese, Swahili, Bengali, Korean and Hebrew, one flagged for having no phone number"></p>

**2 · Design.** Your card lies on a work table with real rulers. Drag a box where the name goes and
see it at once for a real guest; step through the guests, or jump to the longest name to check it
fits. Add any column of the guest list, pictures, QR codes for a map or an RSVP form, and text that
only some guests get ("together with your family").

**3 · Review & make.** Every guest's card as a picture, and every problem in one list: a name too
long for its box, a blank value, a card that is out of date because the list changed. Then make the
PDFs, one per guest. After a change, only the cards that changed are made again.

<p align="center"><img src="docs/images/make.webp" width="100%" alt="The Review & make page: a gallery of every guest's card, with names in Hindi, Arabic, Chinese, Spanish, Tamil, Russian, Japanese and Swahili"></p>

**4 · Send.** Choose who gets their card now. InviteKit opens WhatsApp Web and shows each guest's
chat with their card and your message: the PDF, or a picture of the card shown right in the chat.
You check the name and press Send. It goes a few cards at a time, with a pause between them, and
remembers who already has theirs.

<p align="center"><img src="docs/images/send.webp" width="100%" alt="The Send page: guests from India, the United Arab Emirates, China and Spain with their numbers, how many cards to send at a time, and a sample of the message"></p>

## Careful by design

- **You press Send, unless you choose otherwise.** For every guest you see the chat and press Send
  yourself. *Skip this guest* and *Stop sending* are always there. Sending automatically (InviteKit
  presses Send, 10 to 20 seconds after each card goes) is an option that is off until you tick it,
  with a warning in red: it is what WhatsApp most often blocks numbers for.
- **Calm sending.** 10, 25, 50, 100 or 200 cards at a time, a few seconds apart, and never more than
  200 in a day: many cards in one go is what WhatsApp most often treats as spam.
- **Nobody gets the wrong card, or one twice.** A card that no longer matches the guest list is held
  back until it is made again. The send log remembers who got which card, so you can stop and carry
  on tomorrow.
- **Nothing is lost quietly.** Everything saves as you type, the first save keeps a copy of the old
  file, and a removed invitation goes to a *Removed invitations* folder instead of being deleted.
- **It stays on your computer.** No account, no cloud, no upload. The only question the editor asks
  the internet is whether a newer version is out, and [it can be turned off](docs/GUIDE.md#the-windows-app-no-python-needed).

> [!NOTE]
> WhatsApp's terms do not allow software to operate WhatsApp Web. InviteKit keeps a person in charge
> of every message (unless you choose automatic sending) and the pace of normal use, but WhatsApp may
> still restrict an account that sends a lot. Use it to invite people who know you. [How the sending works](docs/GUIDE.md#how-the-sending-works).

## Get started

### Windows

1. Download `InviteKit-…-windows.zip` from [Releases](../../releases) and unzip it.
2. Double-click `InviteKit.exe`. The editor opens in your browser, with an example invitation to try.

Your invitations are kept in `Documents\InviteKit`. The first time, Windows may say *"Windows
protected your PC"*, because the app is not signed: click *More info*, then *Run anyway*.

### Windows, macOS or Linux, with Python

You need Python 3.10 or newer, and Microsoft Edge or Google Chrome for sending.

```bash
git clone https://github.com/DivyangDankhara/invitekit.git invitekit
cd invitekit
python -m venv .venv
```

Activate it (Windows: `.venv\Scripts\activate`, macOS and Linux: `source .venv/bin/activate`), then:

```bash
pip install -e .
invitekit ui
```

The editor opens in your browser. Everything else is in the **[guide](docs/GUIDE.md)**.

## For card designers

- **Save a design as a template**: one `.invitekit` file with the card, the boxes, the fonts and the
  message, and never the guests. Start the next client's invitation from it in a minute, or give the
  file to the family to fill in themselves.
- **Print as well as send**: one PDF with every card for the press, a zip of all the cards, and
  smaller files for WhatsApp.
- **Any card, any layout**: as many boxes as you need on any page, rotated text, pictures per guest,
  cover boxes to hide a sample name printed on the card, positions in millimetres.

## The command line

Everything the editor does is also a command, and every invitation is a plain `project.yaml` file you
can edit by hand, keep in version control, or make from a script.

```bash
invitekit check   examples/showcase/project.yaml        # every problem for every guest, nothing written
invitekit preview examples/showcase/project.yaml --longest --boxes
invitekit build   examples/showcase/project.yaml        # one PDF per guest
invitekit send    examples/showcase/project.yaml --batch 25
```

The [guide](docs/GUIDE.md) has every command and every setting, and a Python API.

## Learn more

| | |
| --- | --- |
| **[Guide](docs/GUIDE.md)** | How to use every part, the commands, and the `project.yaml` reference |
| **[Features](FEATURES.md)** | Everything InviteKit can do today |
| **[Roadmap](ROADMAP.md)** | What may come next |
| **[Design guidelines](DESIGN.md)** | The rules every screen follows: colour, type, words, behaviour |

## Contributing

Ideas, bug reports, translations and pull requests are welcome. For anything large, open an issue
first so we can talk it through. Please report a security problem privately, as
[SECURITY.md](SECURITY.md) explains.

```bash
pip install -e ".[dev]"
pytest
```

The tests run on your own computer. Changes to the editor follow [DESIGN.md](DESIGN.md); the
`ui-review` skill in `.claude/skills/` checks every page against it in a real browser, at desktop and
phone sizes. Its demo maker, `make_workspace.py --world`, makes the invitation in these pictures:
300 guests in more than 30 languages.

## Licence

InviteKit is open source under the **Apache License 2.0** ([LICENSE](LICENSE), [NOTICE](NOTICE)).

It is built on [PyMuPDF](https://pymupdf.readthedocs.io/), which has its own licence: the GNU AGPL v3,
or a commercial licence from Artifex. So the Windows app, which includes PyMuPDF, follows the AGPL as
a whole, and if you build on InviteKit you also need to follow PyMuPDF's licence (or replace the PDF
library). InviteKit also uses [Playwright](https://playwright.dev/) and
[WA-JS](https://github.com/wppconnect-team/wa-js) (Apache 2.0), and the Noto Sans Gujarati, Hind
Vadodara and Baloo Bhai 2 fonts (SIL Open Font Licence). The details are in the
[guide](docs/GUIDE.md#licences).

InviteKit is not affiliated with WhatsApp or Meta.
