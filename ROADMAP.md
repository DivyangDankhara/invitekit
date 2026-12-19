# InviteKit roadmap

What may come to InviteKit next (updated 25 November 2026). What it can already do is in
[FEATURES.md](FEATURES.md). This is a direction, not a promise: plans change with what people who
send invitations need. Ideas and votes are welcome in the [issues](https://github.com/DivyangDankhara/invitekit/issues): each
item under *Next* has its own, where a 👍 counts as a vote.

## Done

| | What it gave |
|---|---|
| Cards and checks | Any card, any boxes, any pages; every problem for every guest listed before anything is made |
| The editor, one page per step | Guests, Design, Review & make, Send, with a step bar, saving as you go, and home showing each invitation's status |
| Guest list | A guest table in the editor, contacts from your phone, Excel lists with their columns matched, warnings about the same guest twice |
| Any language, any script | Names in 29 scripts, each printed in a font made for it, chosen automatically |
| Sending on WhatsApp | Each guest's card and message in WhatsApp Web, as a PDF or as a picture shown in the chat; you press Send for every guest; a few cards at a time, with pauses; a log of who has theirs |
| RSVP with no server | A Google Form link with each guest's name filled in, as a QR code or in the message |
| Saved designs | A design saved as one `.invitekit` file, to start the next invitation from or to share |
| Bold, italic, underline, strikethrough | B / I / U / S for each text box; bold and italic from the font's own files |
| Ready-made designs | Four designs for when there is no card from a designer: two weddings, a birthday, a celebration |
| Windows app | InviteKit.exe in a zip on the Releases page; no Python needed; a notice when a new version is out |

## Next

| | What it would do |
|---|---|
| **The editor in more languages** | The app's own buttons and text translated, starting with the languages people ask for. Translations are welcome. ([#1](https://github.com/DivyangDankhara/invitekit/issues/1)) |
| **Guest-list helpers for more languages** | What Gujarati has today for other languages too: title suggestions, a "with family" tick, column headings understood when importing an Excel list. ([#2](https://github.com/DivyangDankhara/invitekit/issues/2)) |
| **Names in the guest's own script** | Suggest how a name typed in English letters is written in Devanagari, Gujarati, Arabic and others, learning from your corrections. Typing by hand stays the default; anything that sends names to an online service would be a choice you turn on. ([#3](https://github.com/DivyangDankhara/invitekit/issues/3)) |
| **Client folders** | For card designers: group invitations by client, duplicate and archive them. ([#4](https://github.com/DivyangDankhara/invitekit/issues/4)) |

## Later

| | What it would do |
|---|---|
| **A phone app** | The whole job on a phone: contacts, names, making the cards and sending them, with nothing uploaded. First a test of whether the card engine runs well enough on a mid-range Android phone. |
| **Video invitations** | Each guest's name over a template video, one small MP4 per guest for WhatsApp. |
| **A Mac app** | Built the same way as the Windows one (today macOS works through Python). |
| **A signed Windows app** | No more "Windows protected your PC" the first time; a code-signing certificate costs money every year. |
| **Vertical writing and colour emoji** | Traditional Mongolian and vertical Chinese or Japanese; emoji in colour. |

## Decided

- **A person sends every message, unless they choose otherwise.** InviteKit prepares each guest's
  chat; you check it and press Send. Automatic sending is an option, off by default, with a warning
  in red, 10 to 20 seconds between cards and 200 cards a day at most: it is what WhatsApp most often
  treats as spam.
- **Everything stays on your computer.** No account and no cloud; guest lists, numbers and cards are
  not uploaded anywhere.
- **The licence.** InviteKit's own code is under the Apache License 2.0. It is built on PyMuPDF, which
  is under the GNU AGPL v3, so the Windows app as a whole follows the AGPL
  ([details](docs/GUIDE.md#licences)).
