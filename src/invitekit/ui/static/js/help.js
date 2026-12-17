// Help for the page you are on: what it is for and how it works, in a few lines, behind the "?" in
// the top bar. No tour and no manual: the page itself says what to do now; this answers "how?".

import { openPopover } from "./controls.js";
import { h } from "./util.js";

const HELP = {
  guests: {
    title: "Guests",
    lead: "Everyone who gets a card, one row each, with the number their card goes to on WhatsApp.",
    lines: [
      "Type in the table like a spreadsheet: Enter goes down, Tab goes across, ↑ and ↓ move between guests.",
      "Add guests brings in many at once: from your phone's contacts, or from an Excel or CSV list.",
      "To check shows what would go wrong later: no name, a number that is not a phone number, the same number twice.",
      "Add a column for anything else to print on the card: a Gujarati name, a title, the city.",
      "Everything is saved into the guest list file as you type.",
    ],
  },
  design: {
    title: "Design",
    lead: "The card is shown for one real guest. What you place here is printed for every guest, each with their own name.",
    lines: [
      "Press Text, Picture, QR code or Cover box, then drag on the card where it goes.",
      "In a text, {Name} stands for the guest's name. Type { to choose a column of the guest list.",
      "Select a box to change its font, size and colour in the settings panel (on a phone, press Box settings). Drag it to move it; pull a corner to resize it.",
      "The arrows under the card show other guests. Longest name shows the guest most likely not to fit.",
    ],
    keys: [
      ["Arrow keys", "move the selected box (Shift: bigger steps)"],
      ["Delete", "remove the selected box"],
      ["PgUp, PgDn", "the guest before, the guest after"],
      ["Ctrl+Z, Ctrl+Shift+Z", "undo, redo"],
      ["Esc", "stop adding a box"],
    ],
  },
  make: {
    title: "Review & make",
    lead: "Every guest's card is checked and shown before anything is made.",
    lines: [
      "Problems come first. Click one to go where it is fixed.",
      "Click a card to see it large. ← and → go to the guest before and after.",
      "Make writes one PDF for each guest into the folder shown. A guest with a problem is left out until it is fixed.",
      "After the guest list or the design changes, only the cards that changed need making again.",
    ],
  },
  send: {
    title: "Send on WhatsApp",
    lead: "InviteKit opens WhatsApp Web on this computer and shows each guest's chat with their card. You press Send.",
    lines: [
      "The first time, the WhatsApp window shows a QR code. Scan it with WhatsApp on your phone: Settings, Linked devices.",
      "For each guest, check the name in the chat and press Send. Nothing is sent without you, unless you tick automatic sending (risky: WhatsApp may block your number).",
      "Send a few at a time. Many cards in one go is what WhatsApp treats as spam.",
      "A guest who cannot be sent says why, with a link to the fix.",
      "Tick a guest who was already sent to send their card again.",
    ],
  },
};

/** Opens the help for a step under the "?" button. */
export function openHelp(anchor, step) {
  const page = HELP[step];
  if (!page) return;
  openPopover(anchor, (panel) => {
    panel.classList.add("popover--help");
    panel.append(...[
      h("h2", { class: "help__title", text: page.title }),
      h("p", { class: "help__lead", text: page.lead }),
      h("ul", { class: "help__lines" }, ...page.lines.map((t) => h("li", { text: t }))),
      page.keys ? h("h3", { class: "help__sub", text: "Keyboard" }) : null,
      page.keys ? h("dl", { class: "help__keys" }, ...page.keys.flatMap(([k, what]) => [h("dt", { text: k }), h("dd", { text: what })])) : null,
      h("p", { class: "help__foot", text: "Everything stays on this computer." }),
    ].filter(Boolean));
  }, { label: `Help: ${page.title}`, wide: true });
}
