// Home: your invitations, each with how far it is, the latest worked on first; and starting a new one.

import { api, withToken } from "./api.js";
import { ask, askText } from "./ask.js";
import { listPicker } from "./controls.js";
import { stepThatNeedsWork } from "./router.js";
import { S } from "./store.js";
import { h, icon, plural, sentence, shortTime } from "./util.js";

const $ = (id) => document.getElementById(id);
const TILTS = [-2.2, 1.4, -0.8, 2.4, -1.6, 0.9, -2.6, 1.8];
let hooks = { enterInvitation: () => {} };

export function initHome(opts) {
  hooks = { ...hooks, ...opts };
}

/** "12 guests", "3 cards out of date", "4 of 12 sent": short lines for an invitation's card. */
function statusLines(p) {
  if (p.problem) return [{ text: `Needs attention: ${p.problem}`, attention: true }];
  const s = p.summary;
  if (!s) return [];
  const lines = [{ text: s.has_list ? (s.guests ? plural(s.guests, "guest", "guests") : "No guests yet") : "No guest list yet" }];
  const c = s.cards;
  if (c.total && s.guests) {
    if (c.stale) lines.push({ text: `${plural(c.stale, "card", "cards")} out of date`, attention: true });
    else if (c.made === c.total) lines.push({ text: "Cards made", done: true });
    else if (c.made) lines.push({ text: `${c.made} of ${c.total} cards made` });
  }
  if (s.sent.sent) lines.push({ text: s.sent.sent === s.sent.total ? `All ${s.sent.total} sent` : `${s.sent.sent} of ${s.sent.total} sent`, done: s.sent.sent === s.sent.total });
  return lines;
}

export async function showHome() {
  const ws = await api.get("/api/workspace");
  S.ws = ws;
  S.st = null;
  $("app").hidden = true;
  $("newPage").hidden = true;
  $("home").hidden = false;
  document.title = "InviteKit";
  const deck = $("deck");
  deck.replaceChildren();
  ws.projects.forEach((p, i) => {
    const btn = h("button", { type: "button", class: "deck__card", title: p.folder, style: `--tilt:${TILTS[i % TILTS.length]}deg`, onclick: () => openProject(p) },
      h("span", { class: "deck__paper" }, h("img", { src: withToken(`/api/thumb?path=${encodeURIComponent(p.path)}`), alt: "", loading: "lazy" })),
      h("span", { class: "deck__name", text: p.name }),
      h("span", { class: "deck__status" }, ...statusLines(p).map((l) => h("span", { class: `deck__line${l.attention ? " is-attention" : ""}${l.done ? " is-done" : ""}`, text: l.text }))),
      p.modified ? h("span", { class: "deck__path", text: `Changed ${shortTime(p.modified)}` }) : null);
    const more = h("button", {
      type: "button", class: "iconbtn iconbtn--small deck__more", html: icon("more"), "aria-haspopup": "listbox",
      title: `More for ${p.name}`, "aria-label": `More for ${p.name}: rename, duplicate, show the folder, remove`,
      onclick: () => listPicker(more, {
        items: [
          { value: "rename", label: "Rename…" },
          { value: "duplicate", label: "Duplicate", hint: "The design and the guest list; the cards are not copied" },
          { value: "reveal", label: "Show in folder" },
          { value: "remove", label: "Remove…", hint: "Moved to the Removed invitations folder" },
        ],
        label: `More for ${p.name}`, search: false, onPick: (v) => cardAction(v, p),
      }),
    });
    deck.append(h("li", { class: "deck__item", style: `--i:${i}` }, btn, more));
  });
  const fresh = h("a", { class: "deck__card", href: "#/new" },
    h("span", { class: "deck__paper", html: `${icon("plus")}<span>New invitation</span>` }),
    h("span", { class: "deck__path", text: "From your card (PDF) or a saved design" }));
  deck.prepend(h("li", { class: "deck__item deck__new", style: "--i:0" }, fresh));
  $("homeWhere").textContent = `Looking for invitations in ${ws.root}`;
  drawFirstRun(ws.projects.length === 0);
  showUpdate(); // not awaited: the invitations never wait for GitHub
  if (S.openError) {
    showOpenError(S.openError);
    S.openError = null;
  } else {
    showOpenError("");
  }
}

/** "A newer InviteKit is out", with where to get it. The editor asks GitHub at most once a day. */
const SKIP_KEY = "invitekit.update.skip";
let update = null; // the answer, kept for this visit

async function showUpdate() {
  const box = $("homeUpdate");
  try {
    update ??= await api.get("/api/update");
  } catch {
    update = { newer: false }; // offline or an older editor: simply no notice
  }
  let skipped = "";
  try { skipped = localStorage.getItem(SKIP_KEY) || ""; } catch { /* private window */ }
  box.hidden = !update.newer || update.latest === skipped;
  if (box.hidden) return;
  box.replaceChildren(
    h("span", { text: `InviteKit ${update.latest} is out; you have ${update.current}. Updating keeps your invitations.` }),
    h("span", { class: "notice__actions" },
      h("a", { class: "btn", href: update.url, target: "_blank", rel: "noopener", text: `Get version ${update.latest}` }),
      h("button", {
        type: "button", class: "linkbtn", text: "Skip this version", title: "Shown again when a newer version is out",
        onclick: () => {
          try { localStorage.setItem(SKIP_KEY, update.latest); } catch { /* not kept, fine */ }
          box.hidden = true;
        },
      })));
}

/** Before the first invitation: what you need and how it goes, so the first click is not a guess. */
function drawFirstRun(first) {
  document.querySelector("#homeMain .home__lead").textContent = first
    ? "One card for every guest, with their own name on it, sent to them on WhatsApp. Start with your first invitation."
    : "Carry on with one, or start a new one from your card or a saved design.";
  const box = $("homeFirst");
  box.hidden = !first;
  if (!first) return;
  const steps = [
    ["Guests", "Add who is invited: type them, or bring them from your phone or Excel."],
    ["Design", "Drag on the card where the guest's name goes."],
    ["Review & make", "Look at every guest's card, then make the PDFs."],
    ["Send", "Each guest's WhatsApp chat opens with their card. You press Send."],
  ];
  box.replaceChildren(
    h("div", { class: "firstrun__col" },
      h("h2", { class: "firstrun__h", text: "You need" }),
      h("ul", { class: "firstrun__list" },
        h("li", { text: "Your card as a PDF, without names, from your designer. Or choose one of the ready-made designs." }),
        h("li", { text: "Your guests' names and WhatsApp numbers. Your phone's contacts or an Excel list will do." }),
        h("li", { text: "WhatsApp on your phone, to send the cards." }))),
    h("div", { class: "firstrun__col" },
      h("h2", { class: "firstrun__h", text: "How it goes" }),
      h("ol", { class: "firstrun__steps" }, ...steps.map(([name, what], i) => h("li", {},
        h("span", { class: "firstrun__no", text: String(i + 1) }),
        h("span", {}, h("b", { text: name }), h("span", { text: ` ${what}` })))))),
    h("p", { class: "firstrun__foot", text: "Everything stays on this computer. Nothing is uploaded." }));
}

async function cardAction(action, p) {
  try {
    if (action === "rename") {
      const name = await askText({ title: `Rename ${p.name}`, label: "Name of the invitation", value: p.name, action: "Rename" });
      if (!name || name === p.name) return;
      await api.post("/api/invitation/rename", { path: p.path, name });
    } else if (action === "duplicate") {
      await api.post("/api/invitation/duplicate", { path: p.path });
    } else if (action === "reveal") {
      await api.post("/api/invitation/reveal", { path: p.path });
      return;
    } else if (action === "remove") {
      const yes = await ask({
        title: `Remove ${p.name}?`, action: "Remove invitation",
        body: "It moves to the Removed invitations folder inside your InviteKit folder, with its cards and guest list. Nothing is deleted; move it back to see it here again.",
      });
      if (!yes) return;
      await api.post("/api/invitation/remove", { path: p.path });
    }
    await showHome();
  } catch (e) {
    showOpenError(e.errors ? e.errors.join(" ") : String(e), "");
  }
}

async function openProject(p) {
  try {
    const st = await api.post("/api/open", { path: p.path });
    hooks.enterInvitation(st, stepThatNeedsWork(p.summary)); // straight to where the work is
  } catch (e) {
    showOpenError(e.errors ? e.errors.join(" ") : String(e));
  }
}

/** Why an invitation could not be opened, shown above the cards (also when another page sent us here). */
export function showOpenError(message, lead = "This invitation could not be opened. ") {
  const el = $("homeError");
  el.textContent = message ? `${lead}${sentence(message)}` : "";
  el.hidden = !message;
  if (message) el.scrollIntoView({ block: "nearest" });
}
