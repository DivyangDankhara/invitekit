---
name: ui-review
description: Review InviteKit's interface against DESIGN.md in a real browser, page by page at desktop and phone sizes, and report prioritised findings before changing anything. Use when asked to review, audit or check the UI or UX of the app, one page, or a change that touches the interface.
---

# InviteKit UI review

`DESIGN.md` at the repository root is the contract: who the app is for, the colour, type, layout and
component rules, the writing voice, the behaviour promises, and the review checklist. This skill
checks the running app against it and reports what to fix. It does not change the app; fixes come
after the person picks which findings to act on.

## 1. Read and scope

1. Read `DESIGN.md` from start to end.
2. Scope: the whole app by default, or the pages or change the person names. For a change, review
   the pages it touches and the pages next to them in the flow (Home → New → Guests → Design →
   Review & make → Send).
3. Note what is out of scope, to say so in the report.

## 2. Set up a realistic workspace

Use a scratch folder outside the repository (in a cloud session, the scratchpad).

```bash
python .claude/skills/ui-review/make_workspace.py <scratch>/review-ws --make
```

This makes two invitations:

- **`patel-wedding`** has 300 guests in Gujarati and English, including very long names. It also has
  guests with no number, a wrong number, and two guests sharing a number. With `--make`, every card
  is made, three are then out of date, and the send log has some guests sent, skipped and not on
  WhatsApp.
- **`new-invitation`** has a card and nothing else, to show the empty states.

Start the editor on it, in the background:

```bash
invitekit ui <scratch>/review-ws --port 8799 --no-browser
```

## 3. Capture every page

```bash
node .claude/skills/ui-review/shoot.js http://127.0.0.1:8799/ <scratch>/review-shots
```

It needs Playwright (`npm i -D playwright`, then `npx playwright install chromium`, unless the
machine already has it). It saves a screenshot of every page at 1440px and 390px, plus the Design
page with a text box selected, the folder chooser and a card shown large. It writes `report.json` with
automatic checks per page and width:

- sideways page scroll, including at 320px;
- controls with no accessible name;
- pictures with no `alt`;
- text under 12px;
- text below its contrast minimum;
- controls that are not one of the three sizes (30, 36 or 44px high, 24px for the small ×), or whose
  text is not 13.5px or 15px (DESIGN.md, Components: Sizes);
- text whose size is not on the type scale (DESIGN.md, Typography);
- the frame (DESIGN.md, Layout): a page without its one bar at the bottom, more than one filled
  button, a filled button outside the bar, a native dropdown;
- page errors.

Raw sizes and colours in the stylesheet, colours named by hue, unknown tokens, native dropdowns and
page footers outside the bar are caught earlier, by `pytest tests/test_design_tokens.py`.

Automatic results are leads, not findings. Confirm each one on the page.

## 4. Walk each page

Look at every screenshot yourself, then go through the page in the browser, using the review
checklist at the end of `DESIGN.md`:

- **The one job.** Is it obvious, with one filled blue button? Could a first-time person finish the step
  without help?
- **States.** Empty, loading, working, done, error, 300 guests, a long Gujarati name, background
  work running.
- **Keyboard.** Tab through in order. Is focus always visible? Does Esc close dialogs, and does focus
  go back to the button that opened them? Where does focus land after a step change?
- **Phone and zoom.** At 390px and 320px, and at 200% zoom (a 720px-wide window with
  `deviceScaleFactor: 2` is close enough).
- **Words.** Compare buttons, errors and status lines with the Writing section.
- **Motion.** Check the reason for each animation, its durations and easing, and that it stops under
  reduced motion (`page.emulateMedia({ reducedMotion: "reduce" })`).

Read the code where the page alone cannot settle a question:

- in `src/invitekit/ui/static/app.css`, hex values outside `:root`, `transition: all` and font sizes
  outside the scale;
- in `src/invitekit/ui/static/js/*.js`, `aria-label`, live regions and the wording of strings.

## 5. Vet

Keep a finding only if all three hold:

1. **Rule**: it breaks a rule in `DESIGN.md` or WCAG 2.2 AA, or a person cannot finish a real task.
2. **Evidence**: a screenshot name, a measured value, or a `file:line`.
3. **One fix**: a single correction, using the existing tokens and components.

Drop matters of taste, duplicates of the same root cause, and anything `DESIGN.md` decided on
purpose.

## 6. Report

| # | Priority | Page | Problem | Rule | Evidence | Fix | Effort |
| --- | --- | --- | --- | --- | --- | --- | --- |

- **Must fix**:
  - it blocks a task, or text is unreadable;
  - it breaks a promise in the Behaviour section;
  - it fails WCAG 2.2 A or AA.
- **Should fix**: an inconsistency, or something harder to use than it needs to be.
- **Nice to have**: polish.
- **Effort**: S (an hour or two), M (about a day), L (more).

After the table, add:

- **Fix first**: the three findings with the most value for the effort, and why.
- **What works well**: a few lines, so it is kept.
- **Not checked**: anything you could not verify, such as screen-reader speech or a real phone.

Offer to publish the report with screenshots as a page. Then stop and ask which findings to fix.

## 7. After the person chooses

Fix the chosen findings in small commits, each one following `DESIGN.md`. Then run `shoot.js` and
the test suite (`python -m pytest -q`) again. When a fix changes a rule, update `DESIGN.md` in the
same commit.

## Deeper lenses (optional)

If these skills are installed in the session, they go deeper on one area:

- `better-ui`, `better-accessibility`, `better-typography`, `better-layout` and `better-writing`
  (Jakub Krehel);
- `improve-animations` (Emil Kowalski);
- `fixing-accessibility` and `improve-ui` (ibelick);
- `interface-design`.

`DESIGN.md` already carries their rules as they apply to InviteKit. Where one of them disagrees with
`DESIGN.md`, `DESIGN.md` wins until it is changed on purpose.
