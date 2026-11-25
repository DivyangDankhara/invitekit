# The ready-made designs

InviteKit comes with four card designs (*Wedding · classic*, *Wedding · modern*, *Birthday* and
*Celebration*), offered on the New invitation page. This folder is how they are made; the packs
themselves are in `src/invitekit/designs/`.

- `make_designs.py` draws each card's artwork as an SVG picture with no words on it, prints it to a
  vector PDF with Chromium, and packs it with its text boxes and fonts as an `.invitekit` file.
  Every word on a card is a text box, so the person can change it in the editor, in any language.
  The guest's name uses InviteKit's built-in fonts, so it looks right in every script.
- `fonts/` holds the fonts the designs use: Cormorant Garamond, Great Vibes, Marcellus, Jost and
  Fraunces, all under the SIL Open Font License 1.1 (the `OFL-*.txt` files). Some are fixed weights
  made from the variable fonts with fontTools; their names are unchanged.

To make the packs again after changing a design:

```bash
python designs/make_designs.py --preview preview
```

It needs InviteKit installed (`pip install -e .`) and Playwright's Chromium
(`python -m playwright install chromium`, or set `INVITEKIT_CHROMIUM` to a Chrome or Chromium). With
`--preview`, it also writes pictures of each card with sample guests in several scripts, and lists
anything the check finds. Look at them before committing the new packs.

To add a design: write its artwork function and add a `Design(...)` to `DESIGNS`, with its slug in
`READY_MADE` in `src/invitekit/templates.py` (that list sets the order they are shown in).
