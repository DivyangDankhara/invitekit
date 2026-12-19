// The Send page: every guest with their number, card and how sending went; choosing who gets
// their card now; the WhatsApp number column and message; and the sending itself, where a person
// presses Send for each guest. Sending goes on in the background: you can look at another step
// and come back to it here.

import { api } from "./api.js";
import { whatsappSettings } from "./inspector.js";
import { actionBar, setBar } from "./frame.js";
import { goStep } from "./router.js";
import { S, emit, flushSync, on, saveNow } from "./store.js";
import { busy, debounce, h, icon, plural, scrollCue, sentence as cap, shortTime, whatsappHtml } from "./util.js";

const $ = (id) => document.getElementById(id);
const SEND_LABELS = { sent: "sent", skipped: "skipped", not_on_whatsapp: "not on WhatsApp", failed: "could not attach the card" };
const LAST_LABELS = { skipped: "Skipped last time", not_on_whatsapp: "Not on WhatsApp last time", failed: "The card could not be attached last time" };
const FIX_LABELS = { column: "Choose the column", number: "Fix on the Guests page", make: "Make the cards", remake: "Make the cards again" };
const MAX_ROWS = 2000; // rows drawn in the table at once; the search finds the others
let generation = 0; // the latest view; older polling loops stop
let view = null; // the guest table: the plan, who is chosen, filter and search, its elements

export function initSend() {
  // a changed number column, country code or message shows in the table at once
  on((parts) => {
    if (parts.has("sync") && view && view.b.isConnected && !$("pageSend").hidden) reloadPlan();
  });
}

function body(narrow = false) {
  const b = h("div", { class: `pagebody send${narrow ? " pagebody--narrow" : ""}` });
  $("pageSend").replaceChildren(b);
  return b;
}

export async function showSend() {
  const mine = ++generation;
  view = null;
  const b = body(true);
  b.append(h("p", { class: "insp__note", text: "Loading…" }));
  await flushSync();
  await saveNow();
  if (S.syncError) {
    b.replaceChildren(h("p", { class: "form-error", text: `Fix this in the Design page first: ${S.syncError.join(" ")}` }));
    return;
  }
  if (!S.project.data || !S.st.rows.length) {
    b.replaceChildren(
      h("header", { class: "page__head" }, h("h1", { class: "page__title", text: "Send on WhatsApp" })),
      h("section", { class: "card emptystate" },
        h("h2", { class: "card__title", text: "No guests yet" }),
        h("p", { text: "Each card goes to one guest, on their own WhatsApp number. Add your guests first; then place their name on the card and make the cards." })));
    setBar($("pageSend"), actionBar({
      guide: h("p", { class: "guide", role: "status", text: "Add your guests first." }),
      primary: h("button", { type: "button", class: "btn btn--primary", text: "Add guests", onclick: () => goStep("guests") }),
    }));
    return;
  }
  let plan;
  try {
    plan = await api.get("/api/whatsapp");
  } catch (e) {
    b.replaceChildren(h("p", { class: "form-error", text: e.errors ? e.errors.join(" ") : String(e) }));
    return;
  }
  if (mine !== generation) return;
  if (plan.running) renderSending(b, mine);
  else renderPlan(plan);
}

const reloadPlan = debounce(async () => {
  if (!view) return;
  const mine = generation;
  let plan;
  try {
    plan = await api.get("/api/whatsapp");
  } catch {
    return; // the settings panel shows what is wrong
  }
  if (mine !== generation || !view || !view.b.isConnected || plan.running) return;
  view.plan = plan;
  drawPlan();
}, 250);

// ---------------------------------------------------------------- who is chosen
const sendable = (i) => i.status !== "problem";
// ticked unless you say otherwise: guests not sent yet (not those WhatsApp did not know last time)
const byDefault = (i) => i.status === "ready" && i.last !== "not_on_whatsapp";
const isChosen = (i) => sendable(i) && (view.picks.has(i.row) ? view.picks.get(i.row) : byDefault(i));
const chosenItems = () => view.plan.items.filter(isChosen);

function statusOf(i) {
  if (i.fix === "column") return { text: "No number column chosen", kind: "problem" }; // the banner says more
  if (i.status === "problem") return { text: cap(i.problem), kind: "problem" };
  if (i.status === "sent") return { text: `Sent ${shortTime(i.last_time)}`.trim(), kind: "sent" };
  if (i.last === "changed") return { text: `Their card changed after it was sent ${shortTime(i.last_time)}`.trim(), kind: "again" };
  if (i.last && LAST_LABELS[i.last]) return { text: LAST_LABELS[i.last], kind: "again" };
  return { text: "Ready", kind: "ready" };
}

function shownItems() {
  const q = view.query.trim().toLocaleLowerCase();
  const digits = q.replace(/\D/g, "");
  return view.plan.items.filter((i) => {
    if (view.filter !== "all" && i.status !== view.filter) return false;
    if (!q) return true;
    return i.name.toLocaleLowerCase().includes(q) || (digits.length >= 3 && (i.phone || i.phone_text.replace(/\D/g, "")).includes(digits));
  });
}

// ---------------------------------------------------------------- the page
function renderPlan(plan) {
  const b = body();
  view = { plan, picks: new Map(), filter: "all", query: "", b, x: {} };
  const x = view.x;
  x.summary = h("p", { class: "gl__sum" });
  x.notices = h("div", { class: "send__notices" });
  x.filters = h("div", { class: "seg", role: "group", "aria-label": "Show" });
  x.search = h("input", { class: "input gallery__search", type: "search", placeholder: "Find a guest or number", "aria-label": "Find a guest or number" });
  x.search.addEventListener("input", () => { view.query = x.search.value; drawTable(); });
  x.all = h("input", { type: "checkbox", class: "gl__tick", "aria-label": "Choose every guest shown" });
  x.all.addEventListener("change", () => {
    for (const i of shownItems()) if (sendable(i)) view.picks.set(i.row, x.all.checked);
    drawTable();
    drawSide();
  });
  x.rows = h("tbody");
  // the guests are one stop for the Tab key: the arrow keys move between them, Space ticks one.
  // A guest who cannot be ticked is reached through their fix button instead.
  x.rows.addEventListener("keydown", (e) => {
    const step = { ArrowDown: 1, ArrowUp: -1, PageDown: 10, PageUp: -10 }[e.key];
    if (step === undefined && e.key !== "Home" && e.key !== "End") return;
    const items = rowStops();
    const i = items.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    const j = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : Math.max(0, Math.min(items.length - 1, i + step));
    items[i].tabIndex = -1;
    items[j].tabIndex = 0;
    items[j].focus();
    items[j].closest("tr").scrollIntoView({ block: "nearest" });
  });
  x.rows.addEventListener("focusin", (e) => { // a ticked or clicked guest becomes the Tab stop
    const items = rowStops();
    if (!items.includes(e.target)) return;
    for (const t of items) t.tabIndex = t === e.target ? 0 : -1;
  });
  x.choose = h("div", { class: "send__choose" });
  x.more = h("p", { class: "insp__note", hidden: true });

  // the side: how many, how many at a time, a sample, and the start button
  let remembered = null; // calm batches: a few cards per sitting, remembered on this computer
  try { remembered = localStorage.getItem("invitekit.batch"); } catch { /* private window */ }
  // the choices, all in view: a few cards at a time is the calm way; never more than daily_max a day
  const SIZES = plan.batch_sizes.map((v) => [String(v), String(v)]);
  x.batch = { value: remembered !== null && SIZES.some(([v]) => v === remembered) ? remembered : String(plan.batch) };
  x.batchSeg = h("div", { class: "seg send__batch", role: "group", "aria-label": "Cards to send at a time" },
    ...SIZES.map(([v, t]) => h("button", {
      type: "button", "aria-pressed": String(v === x.batch.value), text: t,
      title: Number(v) >= plan.daily_max ? `Up to ${plan.daily_max} cards: the most for one day` : `${t} cards, then a break`,
      onclick: (e) => {
        x.batch.value = v;
        for (const b of x.batchSeg.children) b.setAttribute("aria-pressed", String(b === e.currentTarget));
        try { localStorage.setItem("invitekit.batch", v); } catch { /* not kept, fine */ }
        drawSide();
      },
    })));
  // automatic sending: off unless chosen, never remembered, with a warning in red while it is on
  x.auto = h("input", { type: "checkbox", id: "sendAuto" });
  x.autoWarn = h("div", { class: "send__danger", role: "alert", hidden: true },
    h("b", { text: "Risky: WhatsApp may block your number." }),
    h("span", { text: ` InviteKit will press Send for you, waiting ${plan.auto_pause[0]}–${plan.auto_pause[1]} seconds after each card is sent, with nobody checking each chat. Messages sent this way are what WhatsApp most often treats as spam: your number can be blocked for a while or for good. Use it only for guests who know you and have saved your number, and watch the first few cards.` }));
  x.auto.addEventListener("change", () => { x.autoWarn.hidden = !x.auto.checked; drawSide(); });
  x.autoRow = h("div", { class: "send__auto" },
    h("label", { class: "check", for: "sendAuto" }, x.auto, "Keep sending without me pressing Send"), x.autoWarn);
  x.chosen = h("p", { class: "send__chosen" });
  x.chosenNote = h("p", { class: "insp__note" });
  x.sample = h("div", { class: "sample sample--message" });
  x.today = h("p", { class: "insp__note" });
  x.login = h("p", { class: "insp__note" });
  x.error = h("p", { class: "form-error", role: "alert", hidden: true });
  x.start = h("button", { type: "button", class: "btn btn--primary send__start", onclick: startSending });
  x.guide = h("p", { class: "guide", role: "status" }); // what to do now, beside the button in the bar
  x.side = h("section", { class: "card send__now", "aria-labelledby": "sendNowTitle" },
    h("h2", { class: "card__title", id: "sendNowTitle", text: "Send now" }),
    x.chosen, x.chosenNote,
    x.batchRow = h("div", { class: "send__batchrow" }, h("span", { text: "Cards at a time" }), x.batchSeg),
    x.calm = h("p", { class: "insp__note", text: "Many cards in one go, above all to people who have not saved your number, is what WhatsApp most often treats as spam. A few at a time is safer; InviteKit also waits a few seconds between cards." }),
    x.room = h("p", { class: "insp__note", hidden: true }),
    x.autoRow,
    x.sample, x.today, x.login);
  x.settings = h("details", { class: "card settings", id: "sendSettings" },
    h("summary", { class: "settings__title" }, h("span", { text: "Number, message and login" }), h("span", { class: "insp__caret", html: icon("down") })), whatsappSettings());

  b.replaceChildren(
    h("header", { class: "page__head" }, h("h1", { class: "page__title", text: "Send on WhatsApp" }), x.summary),
    h("p", { class: "page__lead", text: "InviteKit opens WhatsApp Web and shows each chosen guest's chat. You check the name and press Send, and their card goes with your message. Nothing is sent without you, unless you choose automatic sending." }),
    x.notices,
    h("div", { class: "review" },
      h("div", { class: "review__main" },
        h("section", { class: "card", "aria-labelledby": "sendWhoTitle" },
          h("div", { class: "gallery__head" }, h("h2", { class: "card__title", id: "sendWhoTitle", text: "Who gets their card" }), x.search),
          h("div", { class: "gallery__filters" }, x.filters), // filters sit above the list, on the left
          x.choose, // who is chosen, and quick choices, right above the list
          scrollCue(h("div", { class: "gl__scroll send__scroll" },
            h("table", { class: "gl__table send__table" },
              h("caption", { class: "sr-only", text: "Guests. The up and down arrow keys move between guests; Space ticks one." }),
              h("thead", {}, h("tr", {},
                h("th", { class: "send__tickcell" }, x.all),
                h("th", { text: "Guest" }), h("th", { text: "Number" }), h("th", { class: "send__cardcol", text: "Card" }), h("th", { text: "Status" }))),
              x.rows))),
          x.more)),
      h("aside", { class: "review__side" }, x.side, x.settings)));
  setBar($("pageSend"), actionBar({ guide: [x.guide, x.error], primary: x.start }));
  if (plan.items.length && plan.items.every((i) => i.fix === "column")) x.settings.open = true;
  drawPlan();
}

function drawPlan() {
  const { plan, x } = view;
  const c = plan.counts;
  x.summary.textContent = [
    plural(c.total, "guest", "guests"),
    `${c.sent} sent`,
    c.ready ? `${c.ready} ready` : "",
    c.problem ? `${c.problem} can't be sent yet` : "",
  ].filter(Boolean).join(" · ");
  drawNotices();
  drawFilters();
  drawTable();
  drawSide();
}

function drawNotices() {
  const items = view.plan.items;
  const count = (fix) => items.filter((i) => i.fix === fix).length;
  const notices = [];
  if (items.length && count("column") === items.length) {
    notices.push(h("div", { class: "notice" },
      h("span", { text: "Choose which column of the guest list has the phone numbers." }),
      h("button", { type: "button", class: "btn", text: "Choose the column", onclick: openColumn })));
  }
  const remake = count("remake");
  const make = count("make");
  if (remake || make) {
    const parts = [remake ? `${plural(remake, "card is", "cards are")} out of date because the guest list changed` : "", make ? `${plural(make, "guest has", "guests have")} no card yet` : ""].filter(Boolean);
    notices.push(h("div", { class: "notice" },
      h("span", { text: `${cap(parts.join(", and "))}.` }),
      h("button", { type: "button", class: "btn", text: "Go to Review & make", onclick: () => goStep("make") })));
  }
  view.x.notices.replaceChildren(...notices);
  view.x.notices.hidden = !notices.length;
}

function drawFilters() {
  const c = view.plan.counts;
  const options = [["all", `All ${c.total}`], ["ready", `Ready ${c.ready}`], ["sent", `Sent ${c.sent}`], ["problem", `Can't send yet ${c.problem}`]];
  if (view.filter !== "all" && !c[view.filter]) view.filter = "all";
  view.x.filters.replaceChildren(...options.filter(([v]) => v === "all" || c[v]).map(([v, label]) => h("button", {
    type: "button", "aria-pressed": String(view.filter === v), text: label,
    onclick: () => { view.filter = v; drawFilters(); drawTable(); },
  })));
}

function fixButton(i) {
  const label = FIX_LABELS[i.fix];
  if (!label) return null;
  const go = { column: openColumn, number: () => goStep("guests"), make: () => goStep("make"), remake: () => goStep("make") }[i.fix];
  return h("button", { type: "button", class: "linkbtn send__fix", text: label, onclick: go });
}

function drawTable() {
  const { x } = view;
  const shown = shownItems();
  x.rows.replaceChildren(...shown.slice(0, MAX_ROWS).map((i) => {
    const st = statusOf(i);
    const chosen = isChosen(i);
    const tick = h("input", { type: "checkbox", class: "gl__tick", checked: chosen, disabled: !sendable(i), "aria-label": `Send to ${i.name}` });
    tick.addEventListener("change", () => {
      view.picks.set(i.row, tick.checked);
      tr.classList.toggle("is-chosen", tick.checked);
      drawHeadTick(shown);
      drawSide();
    });
    const tr = h("tr", { class: `send__row send__row--${st.kind}${chosen ? " is-chosen" : ""}` },
      h("td", { class: "send__tickcell" }, tick),
      h("td", { class: "send__guest" }, h("span", { text: i.name }), i.note ? h("span", { class: "send__note", text: cap(i.note) }) : null,
        // a guest who cannot be sent now may already have an earlier card: say so, so they are not forgotten
        i.status === "problem" && i.last === "sent" ? h("span", { class: "send__note", text: `Got an earlier card ${shortTime(i.last_time)}`.trim() } ) : null),
      h("td", { class: "send__num", text: i.phone ? i.phone_pretty : i.phone_text || "—" }),
      h("td", { class: "send__card send__cardcol", title: i.file || "", text: i.file || "—" }),
      h("td", { class: "send__statecell" }, h("span", { class: `send__state send__state--${st.kind}`, text: st.text }), i.status === "problem" ? fixButton(i) : null));
    tr.dataset.row = String(i.row);
    // a click anywhere on the row ticks it (not on the buttons in it)
    tr.addEventListener("click", (e) => {
      if (!sendable(i) || e.target.closest("input, button, a")) return;
      tick.checked = !tick.checked;
      tick.dispatchEvent(new Event("change"));
    });
    return tr;
  }));
  if (!shown.length) x.rows.append(h("tr", {}, h("td", { class: "send__empty", colspan: "5", text: "No guests to show here." })));
  rowStops().forEach((t, k) => { t.tabIndex = k === 0 ? 0 : -1; });
  x.more.hidden = shown.length <= MAX_ROWS;
  x.more.textContent = `Showing the first ${MAX_ROWS} of ${shown.length}. Find a guest to see the others.`;
  drawHeadTick(shown);

  const ready = view.plan.items.filter(byDefault).length;
  const leftOut = view.plan.items.filter((i) => i.status === "ready" && i.last === "not_on_whatsapp").length;
  const choose = (fn) => () => { for (const i of view.plan.items) if (sendable(i)) view.picks.set(i.row, fn(i)); drawTable(); drawSide(); };
  x.choose.replaceChildren(
    h("strong", { class: "send__choosecount", "aria-live": "polite" }),
    h("span", { text: "Choose:" }),
    h("button", { type: "button", class: "linkbtn", text: ready ? `Everyone not sent yet (${ready})` : "Everyone not sent yet", onclick: choose(byDefault) }),
    h("button", { type: "button", class: "linkbtn", text: "Nobody", onclick: choose(() => false) }),
    h("span", { class: "send__hint", text: [
      "Tick a guest who was already sent to send them their card again.",
      // the quick choice leaves these out, so its count is lower than "Ready": say why
      leftOut ? `${plural(leftOut, "guest who was", "guests who were")} not on WhatsApp last time ${leftOut === 1 ? "is" : "are"} left out; tick them to try again.` : "",
    ].filter(Boolean).join(" ") }));
}

/** One keyboard stop per row: the tick box, or the fix button when the guest cannot be ticked. */
function rowStops() {
  return [...view.x.rows.querySelectorAll("tr")]
    .map((tr) => tr.querySelector("input.gl__tick:not(:disabled)") || tr.querySelector(".send__fix"))
    .filter(Boolean);
}

function drawHeadTick(shown) {
  const able = shown.filter(sendable);
  const on = able.filter(isChosen).length;
  view.x.all.disabled = !able.length;
  view.x.all.checked = able.length > 0 && on === able.length;
  view.x.all.indeterminate = on > 0 && on < able.length;
}

function drawSide() {
  const { plan, x } = view;
  const picked = chosenItems();
  const again = picked.filter((i) => i.status === "sent").length;
  const n = picked.length;
  const size = Number(x.batch.value);
  const room = plan.room_today;
  const bar = x.choose.querySelector(".send__choosecount");
  if (bar) bar.textContent = n ? `${n} chosen` : "Nobody chosen";
  const now = Math.min(size || room, room, n);
  for (const b of x.batchSeg.children) b.disabled = room <= 0;
  x.room.hidden = room >= plan.daily_max;
  x.room.textContent = room <= 0
    ? `${plan.daily_max} cards were sent today, the most for one day. The rest can go tomorrow.`
    : `${plural(room, "more card", "more cards")} can be sent today (${plan.daily_max} a day at most).`;
  // a finished job says so: everyone who can get their card has it
  const count = (status) => plan.items.filter((i) => i.status === status).length;
  const sent = count("sent");
  const waiting = count("problem");
  const done = !n && sent > 0 && !count("ready");
  x.side.classList.toggle("is-done", done);
  for (const el of [x.batchRow, x.calm, x.login, x.start, x.autoRow]) el.hidden = done;
  if (done) {
    x.chosen.textContent = sent === plan.items.length ? `All ${plural(sent, "card is", "cards are")} sent` : `${plural(sent, "card is", "cards are")} sent`;
    x.chosenNote.textContent = `${waiting ? `${plural(waiting, "guest", "guests")} can't be sent yet: the list says what to fix. ` : ""}To send someone their card again, tick them in the list.`;
  } else {
    x.chosen.textContent = n ? `${plural(n, "guest", "guests")} chosen` : "Nobody chosen";
    x.chosenNote.textContent = !n
      ? "Tick the guests in the list who should get their card now."
      : [again ? `${again} of them ${again === 1 ? "gets" : "get"} their card again.` : "", now < n ? `The first ${now} now; the others next time.` : ""].filter(Boolean).join(" ");
  }
  x.chosenNote.hidden = !x.chosenNote.textContent;
  x.guide.textContent = done ? `${x.chosen.textContent}.` : !n ? x.chosenNote.textContent
    : x.auto.checked ? "Start when you are ready. WhatsApp Web opens, and InviteKit sends each card by itself."
      : "Start when you are ready. WhatsApp Web opens, and you press Send for each guest.";
  const first = picked[0];
  x.sample.hidden = !first;
  if (first) {
    x.sample.replaceChildren(
      h("div", {}, h("span", { class: "muted", text: `For ${first.name}, ${first.phone_pretty}: ` }), h("b", { text: first.file || "" }),
        first.send_as === "picture" ? h("span", { class: "muted", text: ", as a picture" }) : null),
      first.message ? h("div", { class: "wa-text", html: whatsappHtml(first.message) }) : h("div", {}, "No message, only the card. ",
        h("button", { type: "button", class: "linkbtn", text: "Add a message", onclick: () => openSettings("textarea") })));
  }
  const today = plan.sent_today;
  x.today.textContent = today ? `${plural(today, "card", "cards")} sent today.${today >= plan.batch * 2 ? " That is a lot for one day: WhatsApp is more at ease if the rest wait until tomorrow." : ""}` : "";
  x.today.hidden = !today;
  x.login.textContent = plan.remembered_login
    ? "Your WhatsApp login is remembered on this computer."
    : "The first time, the WhatsApp window shows a QR code. Scan it with WhatsApp on your phone (Settings, Linked devices). It is remembered after that.";
  x.start.disabled = !n || room <= 0;
  x.start.classList.toggle("btn--danger-solid", x.auto.checked && !done);
  x.start.textContent = !n ? "Choose who to send to" : room <= 0 ? "No more cards today"
    : x.auto.checked ? `Send automatically to ${plural(now, "guest", "guests")}`
      : now < n ? `Start with ${now} of ${n}` : `Start sending to ${plural(n, "guest", "guests")}`;
}

/** Opens "Number, message and login" at one of its controls. */
function openSettings(control) {
  const d = view && view.x.settings;
  if (!d) return;
  d.open = true;
  d.scrollIntoView({ block: "start", behavior: "smooth" });
  d.querySelector(control)?.focus({ preventScroll: true });
}

function openColumn() {
  const d = view && view.x.settings;
  if (!d) return;
  d.open = true;
  d.scrollIntoView({ block: "start", behavior: "smooth" });
  d.querySelector(".pickbtn")?.focus({ preventScroll: true }); // the column with the phone numbers
}

async function startSending() {
  const { x } = view;
  const picked = chosenItems();
  if (!picked.length) return;
  const done = busy(x.start, "Opening WhatsApp…");
  x.error.hidden = true;
  try {
    await api.post("/api/whatsapp/start", { rows: picked.map((i) => i.row), resend: picked.some((i) => i.status === "sent"), batch: Number(x.batch.value), auto: x.auto.checked });
    view = null;
    renderSending(body(true), ++generation);
    emit("progress");
  } catch (e) {
    done();
    x.error.textContent = e.errors ? e.errors.join(" ") : String(e);
    x.error.hidden = false;
    drawSide();
  }
}

function renderSending(b, mine) {
  const name = h("span", { class: "send__name", text: "Opening WhatsApp…" });
  const phone = h("span", { class: "send__phone" });
  const file = h("span", { class: "send__file" });
  const status = h("p", { class: "send__status", role: "status", "aria-live": "polite" });
  const bar = h("div", { class: "progress__bar" });
  const counts = h("p", { class: "send__counts" });
  const results = h("ul", { class: "send__results", "aria-label": "Latest" });
  const note = h("p", { class: "insp__note", hidden: true });
  const guide = h("p", { class: "guide", role: "status" }); // where Send is to be pressed right now
  let currentRow = null; // send and skip always name the guest they are for
  let askedRow = null; // the guest whose Send button was last offered
  let pressedRow = null; // the guest whose Send or Skip was already pressed
  const press = (action) => {
    pressedRow = currentRow;
    send.disabled = skip.disabled = true;
    api.post("/api/whatsapp/control", { action, row: currentRow }).catch(() => {});
  };
  const send = h("button", { type: "button", class: "btn btn--primary", hidden: true, onclick: () => press("send") });
  const skip = h("button", { type: "button", class: "btn", text: "Skip this guest", onclick: () => press("skip") });
  const stop = h("button", { type: "button", class: "btn actionbar__stop", text: "Stop sending", onclick: () => { stop.disabled = true; api.post("/api/whatsapp/control", { action: "stop" }).catch(() => {}); } });

  b.replaceChildren(
    h("header", { class: "page__head" }, h("h1", { class: "page__title", text: "Sending on WhatsApp" })),
    h("div", { class: "card" },
      h("div", { class: "send__who" }, name, phone, file),
      status,
      note,
      h("div", { class: "progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100" }, bar),
      counts,
      results));
  setBar($("pageSend"), actionBar({
    guide, start: stop, extra: [skip], primary: send,
  }));

  const poll = async () => {
    if (mine !== generation || !b.isConnected) return; // a newer view took over
    let st;
    try {
      st = await api.get("/api/whatsapp/status");
    } catch (e) {
      status.textContent = e.errors ? e.errors.join(" ") : String(e);
      return;
    }
    if (st.finished) {
      emit("progress");
      return renderSendDone(b, st);
    }
    if (st.current) {
      currentRow = st.current.row;
      name.textContent = st.current.name;
      phone.textContent = st.current.phone_pretty;
      file.textContent = st.current.file ? `${st.current.file}${st.current.send_as === "picture" ? ", as a picture" : ""}` : "";
    }
    status.textContent = st.message;
    note.textContent = st.note || "";
    note.hidden = !st.note;
    const yourTurn = st.phase === "confirm" || st.phase === "your_turn";
    status.classList.toggle("is-your-turn", yourTurn);
    // direct way: the Send button is here; page way: it is in the WhatsApp window
    send.hidden = st.phase !== "confirm";
    const say = st.auto && !["login", "connecting", "starting"].includes(st.phase) ? "Sending automatically. Stop sending stops it at once."
      : st.phase === "confirm" ? "Check the name and number, then press Send."
      : st.phase === "your_turn" ? "Check the name in the WhatsApp window, then press Send there."
        : st.phase === "login" ? "Look at the WhatsApp window: it may ask you to log in."
          : "Nothing to press for now.";
    if (guide.textContent !== say) guide.textContent = say; // said once, not on every check
    const pressed = pressedRow === currentRow;
    send.disabled = pressed;
    skip.disabled = pressed || !["checking", "confirm", "opening", "your_turn"].includes(st.phase);
    if (st.phase === "confirm" && askedRow !== currentRow) {
      askedRow = currentRow;
      send.textContent = `Send to ${st.current.name}`;
      if ($("pageSend").contains(document.activeElement) || document.activeElement === document.body) send.focus(); // Enter sends
      emit("progress");
    }
    const c = st.counts;
    const done = c.sent + c.skipped + c.not_on_whatsapp + c.failed;
    const goal = st.batch ? Math.min(st.batch, c.total) : c.total; // in a batch, progress is cards sent
    const pct = goal ? Math.round(((st.batch ? c.sent : done) / goal) * 100) : 0;
    bar.style.transform = `scaleX(${pct / 100})`;
    bar.parentElement.setAttribute("aria-valuenow", String(pct));
    counts.textContent = st.batch ? `${c.sent} of ${goal} cards sent in this group${c.total > goal ? ` (${c.total} guests waiting in all)` : ""}` : sendCounts(c, done);
    results.replaceChildren(...st.results.slice(0, 6).map((r) => h("li", {},
      h("span", { class: `send__dot send__dot--${r.status}` }), `${r.name}: ${SEND_LABELS[r.status] || r.status}`)));
    setTimeout(poll, 400);
  };
  poll();
}

function sendCounts(c, done) {
  const parts = [`${c.sent} sent`];
  if (c.skipped) parts.push(`${c.skipped} skipped`);
  if (c.not_on_whatsapp) parts.push(`${c.not_on_whatsapp} not on WhatsApp`);
  if (c.failed) parts.push(`${c.failed} could not be attached`);
  return `${done} of ${c.total} done: ${parts.join(", ")}`;
}

function renderSendDone(b, st) {
  const c = st.counts;
  const left = st.results.filter((r) => r.status !== "sent");
  const remaining = c.total - (c.sent + c.skipped + c.not_on_whatsapp + c.failed);
  b.replaceChildren(h("div", { class: "card" }, ...[
    h("p", { class: "done", text: c.sent ? `${plural(c.sent, "card", "cards")} sent` : "No cards were sent" }),
    st.error ? h("p", { class: "form-error", role: "alert", text: st.error }) : null,
    h("p", { class: "send__counts", text: sendCounts(c, c.total - remaining) }),
    left.length ? h("ul", { class: "send__results" }, ...left.map((r) => h("li", {},
      h("span", { class: `send__dot send__dot--${r.status}` }), `${r.name}: ${r.detail || SEND_LABELS[r.status] || r.status}`))) : null,
    st.batch_done
      ? h("p", { class: "send__break", text: `Time for a break. Later, come back to this page to carry on with the other ${plural(c.total - c.sent, "guest", "guests")}; nobody gets a card twice.` })
      : remaining > 0 || c.skipped ? h("p", { class: "insp__note", text: "Come back to this page later to continue: guests already sent are not offered again." }) : null,
  ].filter(Boolean)));
  setBar($("pageSend"), actionBar({
    guide: h("p", { class: "guide", role: "status", text: c.sent ? `${plural(c.sent, "card", "cards")} sent.` : "No cards were sent." }),
    primary: h("button", { type: "button", class: "btn btn--primary", text: "Done", onclick: () => showSend() }),
  }));
}
