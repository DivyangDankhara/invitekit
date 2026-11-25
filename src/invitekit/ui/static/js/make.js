// The Review & make page: every guest's card to look through, the problems, then making the PDFs
// (all of them, or only the ones that changed). File names and print extras are set here too.

import { api, withToken } from "./api.js";
import { choiceButton } from "./controls.js";
import { outputFolderLine } from "./folders.js";
import { actionBar, setBar } from "./frame.js";
import { outputSettings } from "./inspector.js";
import { goStep } from "./router.js";
import { S, emit, flushSync, on, saveNow } from "./store.js";
import { busy, fieldLabel, h, icon, plural, rove, sentence } from "./util.js";

const $ = (id) => document.getElementById(id);
const STATE = { made: "Made", stale: "Out of date", missing: "Not made yet" };
let hooks = { refreshProgress: () => {} };
let job = null; // the build being shown, if any
let view = null; // what the page shows: review data, filter, page, search

export function initMake(opts) {
  hooks = { ...hooks, ...opts };
  // a new folder for the cards: what is made there may differ (when the cards stayed behind)
  on((parts) => {
    if (parts.has("output-folder") && view && view.data && !$("pageMake").hidden && (!job || job.finished)) loadReview();
  });
  const dlg = $("dlgCard");
  dlg.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") { e.preventDefault(); stepCard(1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); stepCard(-1); }
  });
}

const dpr = () => Math.min(2, window.devicePixelRatio || 1);
function cardUrl(g, page, dpi) {
  return withToken(`/api/card?row=${g.row}&page=${page}&dpi=${Math.round(dpi * dpr())}&key=${g.key}`);
}
const errorsOf = (g) => g.problems.filter((p) => p.level === "error");

export async function showMake() {
  const page = $("pageMake");
  view = { data: null, filter: "all", page: 0, query: "", box: {} };
  const b = view.box;
  b.summary = h("p", { class: "gl__sum" });
  b.guide = h("p", { class: "guide", role: "status", text: "Look through every guest's card, fix what needs fixing, then make one PDF for each guest." });
  const count = S.st && S.project.data ? S.st.rows.length : 1;
  const checking = count > 1 ? `Checking all ${count} guests' cards…` : "Checking the card…";
  b.problems = h("div", { class: "card", "aria-busy": "true" }, h("p", { class: "insp__note", role: "status", text: checking }));
  b.gallery = h("ul", { class: "tiles", "aria-label": "Every guest's card" });
  b.filters = h("div", { class: "seg", role: "group", "aria-label": "Show" });
  b.pageSel = choiceButton({ label: "Page shown", className: "gallery__page", value: "0", options: [{ value: "0", label: "Page 1" }] });
  b.search = h("input", { class: "input gallery__search", type: "search", placeholder: "Find a guest", "aria-label": "Find a guest" });
  b.make = h("div", { class: "card" },
    h("h2", { class: "card__title", text: "Make the invitations" }),
    h("p", { class: "insp__note", text: "Once every card is checked, the buttons to make them are in the bar below." }));
  for (const el of [b.filters, b.pageSel, b.search]) el.hidden = true; // until there is something to filter
  b.settings = h("details", { class: "card settings" }, h("summary", { class: "settings__title" }, h("span", { text: "File names and extras" }), h("span", { class: "insp__caret", html: icon("down") })));
  b.search.addEventListener("input", () => { view.query = b.search.value; drawGallery(); });
  b.pageSel.addEventListener("change", () => { view.page = Number(b.pageSel.value); drawGallery(); });

  page.replaceChildren(h("div", { class: "pagebody" },
    h("header", { class: "page__head" }, h("h1", { class: "page__title", text: "Review & make" }), b.summary),
    h("div", { class: "review" },
      h("div", { class: "review__main" },
        b.problems,
        h("section", { class: "card gallery", "aria-label": "Every guest's card" },
          h("div", { class: "gallery__head" }, h("h2", { class: "card__title", text: "Every guest's card" }), b.search),
          h("div", { class: "gallery__filters" }, b.filters, b.pageSel), // filters sit above the list, on the left
          b.gallery)),
      h("aside", { class: "review__side" }, b.make, b.settings))));
  b.bar = setBar(page, actionBar({ guide: b.guide })); // the Make and Next buttons go here

  b.settings.append(outputSettings());
  await flushSync();
  await saveNow();
  if (S.syncError) {
    b.problems.replaceChildren(h("p", { class: "form-error", text: `Fix this in the Design page first: ${S.syncError.join(" ")}` }));
    return;
  }
  await loadReview();
  if (job && !job.finished) showBuilding();
}

async function loadReview() {
  const b = view.box;
  let data;
  try {
    data = await api.get("/api/review");
  } catch (e) {
    b.problems.replaceChildren(h("p", { class: "form-error", text: e.errors ? e.errors.join(" ") : String(e) }));
    return;
  }
  const first = !view.data;
  view.data = data;
  b.problems.removeAttribute("aria-busy");
  for (const el of [b.filters, b.search]) el.hidden = false;
  if (first) {
    view.page = data.page;
    b.pageSel.setOptions(Array.from({ length: data.pages }, (_, i) => ({ value: String(i), label: `Page ${i + 1}` })), String(view.page));
    b.pageSel.hidden = data.pages < 2;
  }
  const c = counts();
  b.summary.textContent = !S.project.data
    ? `One card, no guest list · ${c.made ? (c.stale ? "out of date" : "made") : "not made yet"}`
    : `${plural(data.guests.length, "guest", "guests")} · ${c.made} made${c.stale ? ` · ${c.stale} out of date` : ""}${c.missing && c.made ? ` · ${c.missing} not made yet` : ""}`;
  drawGuide();
  drawProblems();
  drawFilters();
  drawGallery();
  if (!job || job.finished) drawMakeBox();
}

function counts() {
  const g = view.data.guests;
  return {
    all: g.length,
    problem: g.filter((x) => errorsOf(x).length).length,
    made: g.filter((x) => x.state === "made").length,
    stale: g.filter((x) => x.state === "stale").length,
    missing: g.filter((x) => x.state === "missing").length,
    // a guest with a problem cannot be made (or made again) until it is fixed
    blocked: g.filter((x) => errorsOf(x).length && x.state !== "made").length,
  };
}

/** What to do now, in one sentence in the bar; the filled button beside it does it. */
function drawGuide() {
  const c = counts();
  const makeable = c.stale + c.missing - c.blocked;
  const waits = plural(c.blocked, "guest waits", "guests wait");
  let text;
  if (!hasBoxes()) text = "Nothing is placed on the card yet. Place the guest's name on the Design page first.";
  else if (!c.made && !makeable) text = "Every card has a problem. Fix the first one in the list; the others often go with it.";
  else if (!c.made) text = c.blocked
    ? `${waits} for a fix and will be left out. Fix them first, or make the other ${plural(makeable, "card", "cards")} now.`
    : "Look through the cards, then make them.";
  else if (makeable) text = `${plural(makeable, "card needs", "cards need")} making again, because the guest list or the design changed.`;
  else if (c.blocked) text = `${plural(c.made, "card is", "cards are")} made and can be sent. ${waits} for a fix.`;
  else text = c.all > 1 ? "Every card is made. Next, send them on WhatsApp." : "The card is made.";
  view.box.guide.textContent = text;
}

const hasBoxes = () => S.project.fields.some((f) => f.enabled !== false);

// ---------------------------------------------------------------- problems
function drawProblems() {
  const box = view.box.problems;
  const { problems, guests } = view.data;
  const errors = problems.filter((p) => p.level === "error");
  const notes = problems.filter((p) => p.level !== "error");
  if (!problems.length) {
    box.replaceChildren(h("p", { class: "review__ok", html: `${icon("eye")}<span>Every card is fine for all ${plural(guests.length, "guest", "guests")}: nothing is too long, missing or empty.</span>` }));
    return;
  }
  const list = h("ul", { class: "drawer__list" }, ...[...errors, ...notes].slice(0, 300).map((p) => {
    const g = guests.find((x) => x.row === p.row);
    const box = p.field && S.project.fields.find((f) => f.id === p.field);
    // a guest without a name has no name to show: say which row of the list they are
    const who = !g || !S.project.data ? "" : /^Row \d+$/.test(g.name) ? `The guest in row ${p.row} of the list` : `${g.name} (row ${p.row})`;
    const where = [who, box ? `the box “${fieldLabel(box)}”` : "", p.page ? `page ${p.page}` : ""].filter(Boolean).join(", ");
    // a blank value is fixed in the guest list; anything else on the card
    const inList = Boolean(p.column && p.row != null && S.project.data);
    return h("li", {}, h("button", {
      type: "button", title: inList ? `Fill in ${p.column} on the Guests page` : "Show it in the Design page",
      onclick: () => (inList ? showInGuests(p.row, p.column) : showInDesign(p.row, p.field, p.page)),
    }, h("span", { class: `drawer__dot${p.level === "error" ? " drawer__dot--error" : ""}` }), h("span", { text: sentence(p.message) }), where ? h("span", { class: "drawer__where", text: where }) : null),
    // the other way to fix it: change the box (on the Design page), or the cards' file name (here)
    inList ? h("a", {
      class: "linkbtn drawer__alt", href: "#", text: p.field ? "or change the box on the Design page" : "or change the file name for each card",
      onclick: (e) => {
        e.preventDefault();
        if (p.field) { showInDesign(p.row, p.field, p.page); return; }
        const settings = view.box.settings;
        settings.open = true;
        settings.scrollIntoView({ block: "start", behavior: "smooth" });
        settings.querySelector("input, textarea")?.focus({ preventScroll: true });
      },
    }) : null);
  }));
  rove(list, "button");
  box.replaceChildren(...[
    h("h2", {
      class: `card__title${errors.length ? " is-error" : ""}`,
      text: `${errors.length ? `${plural(errors.length, "problem", "problems")} to fix` : "Nothing to fix"}${notes.length ? `; ${plural(notes.length, "note", "notes")}` : ""}`,
    }),
    errors.length ? h("p", { class: "insp__note", text: "Click one to go where it is fixed: a missing value in the guest list, anything else on the Design page. Guests with a problem are left out when the invitations are made; the others are made as usual." }) : null,
    list,
  ].filter(Boolean));
}

function showInGuests(row, column) {
  S.guestFocus = { row, column }; // the Guests page goes to this cell
  goStep("guests");
}

function showInDesign(row, field, page) {
  const i = row != null ? S.st.rows.findIndex((r) => r.number === row) : -1;
  if (i >= 0) S.rowIdx = i;
  if (page) S.page = page - 1;
  S.selected = field && S.project.fields.some((f) => f.id === field) ? field : null;
  goStep("design");
}

// ---------------------------------------------------------------- the gallery
function drawFilters() {
  const c = counts();
  const options = [["all", `All ${c.all}`], ["problem", `Problems ${c.problem}`], ["stale", `Out of date ${c.stale}`], ["missing", `Not made ${c.missing}`]];
  if (view.filter !== "all" && !c[view.filter]) view.filter = "all";
  view.box.filters.replaceChildren(...options.filter(([v]) => v === "all" || c[v]).map(([v, label]) => h("button", {
    type: "button", "aria-pressed": String(view.filter === v), text: label,
    onclick: () => { view.filter = v; drawFilters(); drawGallery(); },
  })));
}

function shownGuests() {
  const q = view.query.trim().toLocaleLowerCase();
  return view.data.guests.filter((g) => {
    if (view.filter === "problem" && !errorsOf(g).length) return false;
    if ((view.filter === "stale" || view.filter === "missing") && g.state !== view.filter) return false;
    return !q || g.name.toLocaleLowerCase().includes(q);
  });
}

function drawGallery() {
  const shown = shownGuests();
  view.shown = shown;
  view.box.gallery.replaceChildren(...shown.slice(0, 1000).map((g, i) => {
    const err = errorsOf(g);
    const state = err.length ? `Problem: ${err[0].message}` : STATE[g.state];
    return h("li", { class: `tile tile--${g.state}${err.length ? " tile--problem" : ""}` },
      h("button", { type: "button", class: "tile__pick", title: `${g.name}: ${state}`, onclick: () => openCard(i) },
        h("img", { src: cardUrl(g, view.page, 40), alt: `Card for ${g.name}`, loading: "lazy" })),
      h("span", { class: "tile__name", text: g.name }),
      h("span", { class: "tile__state", text: state }));
  }));
  if (!shown.length) view.box.gallery.append(h("li", { class: "tiles__empty", text: "No guests to show here." }));
  rove(view.box.gallery, ".tile__pick"); // 300 cards are one Tab stop; the arrow keys move between them
}

let lightIdx = 0;
function openCard(i) {
  lightIdx = i;
  drawCard();
  if (!$("dlgCard").open) $("dlgCard").showModal();
}
function stepCard(d) {
  if (!view || !view.shown || !view.shown.length) return;
  lightIdx = (lightIdx + d + view.shown.length) % view.shown.length;
  drawCard();
}
function drawCard() {
  const g = view.shown[lightIdx];
  const err = g.problems;
  $("cardBody").replaceChildren(...[
    h("div", { class: "lightbox__head" },
      h("h2", { class: "dialog__title", id: "dlgCardTitle", text: g.name }),
      h("span", { class: `tile__state lightbox__state tile--${g.state}`, text: STATE[g.state] })),
    h("img", { class: "lightbox__img", src: cardUrl(g, view.page, 100), alt: `Card for ${g.name}` }),
    err.length ? h("ul", { class: "problems-mini" }, ...err.map((p) => h("li", { text: sentence(p.message) }))) : null,
    h("div", { class: "dialog__actions dialog__actions--split" },
      h("div", { class: "row" },
        h("button", { type: "button", class: "iconbtn", html: icon("prev"), "aria-label": "Previous guest", title: "Previous guest (←)", onclick: () => stepCard(-1) }),
        h("span", { class: "muted", text: `${lightIdx + 1} of ${view.shown.length}` }),
        h("button", { type: "button", class: "iconbtn", html: icon("next"), "aria-label": "Next guest", title: "Next guest (→)", onclick: () => stepCard(1) })),
      h("div", { class: "row" },
        h("button", { type: "button", class: "btn", text: "Show in Design", onclick: () => { $("dlgCard").close(); showInDesign(g.row, err[0] && err[0].field, null); } }),
        h("button", { type: "button", class: "btn btn--primary", text: "Close", onclick: () => $("dlgCard").close() }))),
  ].filter(Boolean));
}

// ---------------------------------------------------------------- making the PDFs
function drawMakeBox(result = null) {
  const box = view.box.make;
  const c = counts();
  const todo = c.stale + c.missing;
  const makeable = todo - c.blocked; // cards that making would really make
  const waits = c.blocked ? `${plural(c.blocked, "guest waits", "guests wait")} for a fix` : "";
  const next = (primary) => h("a", {
    class: `btn${primary ? " btn--primary" : ""}`, href: "#", text: "Next: Send on WhatsApp", onclick: (e) => { e.preventDefault(); goStep("send"); },
  });
  const buttons = [];
  if (!hasBoxes()) {
    // nothing on the card: making would only copy the blank card
    buttons.push(h("a", { class: "btn btn--primary", href: "#", text: "Go to Design", onclick: (e) => { e.preventDefault(); goStep("design"); } }));
    const blank = h("button", { type: "button", class: "btn", text: c.all > 1 ? "Make the blank cards anyway" : "Make the blank card anyway" });
    blank.addEventListener("click", () => runBuild(false, blank));
    buttons.push(blank);
  } else if (!c.made) {
    if (makeable) {
      const all = h("button", { type: "button", class: "btn btn--primary", text: `Make ${plural(makeable, "invitation", "invitations")}` });
      all.addEventListener("click", () => runBuild(false, all));
      buttons.push(all);
    }
  } else {
    if (makeable) {
      const changed = h("button", { type: "button", class: "btn btn--primary", text: `Make the ${makeable} that changed` });
      changed.addEventListener("click", () => runBuild(true, changed));
      buttons.push(changed);
    } else {
      buttons.push(next(true)); // everything that can be made is made: sending is next
    }
    const all = h("button", { type: "button", class: "btn", text: `Make all ${c.all - c.blocked} again` });
    all.addEventListener("click", () => runBuild(false, all));
    buttons.push(all);
  }
  const state = !c.made ? (makeable || !c.blocked ? "No cards made yet." : "No card can be made yet.")
    : !todo ? `All ${plural(c.all, "card is", "cards are")} made and up to date.`
      : makeable ? `${c.made} made; ${[c.stale ? `${c.stale} out of date` : "", c.missing ? `${c.missing} not made yet` : ""].filter(Boolean).join(", ")}.`
        : `${plural(c.made, "card is", "cards are")} made and up to date.`;
  box.replaceChildren(...[
    h("h2", { class: "card__title", text: "Make the invitations" }),
    h("p", { class: "insp__note", text: state }),
    waits ? h("p", { class: "make__waits", text: `${waits}: see the list of problems.` }) : null,
    outputFolderLine(),
    result,
  ].filter(Boolean));
  view.box.bar.buttons.replaceChildren(...buttons.reverse()); // the main button last: bottom right of the page
  drawGuide();
}

async function runBuild(onlyChanged, btn = null) {
  const done = btn ? busy(btn, "Starting…") : () => {};
  await flushSync();
  await saveNow();
  const box = view.box.make;
  if (S.syncError) {
    box.replaceChildren(h("h2", { class: "card__title", text: "Not yet" }), h("p", { class: "form-error", text: S.syncError.join(" ") }));
    return;
  }
  try {
    const id = (await api.post("/api/build", onlyChanged ? { only: "changed" } : {})).job;
    job = { id, finished: false };
  } catch (e) {
    done();
    box.append(h("p", { class: "form-error", text: e.errors ? e.errors.join(" ") : String(e) }));
    return;
  }
  showBuilding();
}

async function showBuilding() {
  const box = view.box.make;
  const bar = h("div", { class: "progress__bar" });
  const label = h("p", { class: "progress__label", text: "Starting…" });
  view.box.bar.buttons.replaceChildren(); // nothing to press while the cards are being made
  view.box.guide.textContent = "Making the invitations… You can look at another step meanwhile.";
  box.replaceChildren(h("h2", { class: "card__title", text: "Making invitations" }),
    h("div", { class: "progress", role: "progressbar", "aria-valuemin": "0", "aria-valuemax": "100" }, bar), label);
  const mine = job;
  for (;;) {
    await new Promise((r) => setTimeout(r, 250));
    if (job !== mine || !box.isConnected) return; // another view took over
    let st;
    try {
      st = await api.get(`/api/build/${mine.id}`);
    } catch (e) {
      label.textContent = e.errors ? e.errors.join(" ") : String(e);
      return;
    }
    const pct = st.total ? Math.round((st.done / st.total) * 100) : 0;
    bar.style.transform = `scaleX(${pct / 100})`;
    bar.parentElement.setAttribute("aria-valuenow", String(pct));
    label.textContent = st.total ? `${st.done} of ${st.total}: ${st.label}` : "Starting…";
    if (st.finished) {
      mine.finished = true;
      hooks.refreshProgress();
      emit("progress");
      await loadReview();
      drawMakeBox(buildResult(st));
      return;
    }
  }
}

function buildResult(st) {
  const errors = (st.problems || []).filter((p) => p.level === "error");
  const revealStatus = h("p", { class: "insp__note", role: "status", hidden: true });
  const reveal = async () => {
    revealStatus.hidden = false;
    revealStatus.className = "insp__note";
    revealStatus.textContent = "Opening the folder…";
    try {
      await api.post("/api/reveal");
      revealStatus.textContent = "The folder is open in a separate window.";
    } catch (e) {
      revealStatus.className = "form-error";
      revealStatus.textContent = e.errors ? e.errors.join(" ") : String(e);
    }
  };
  const actions = [h("button", { type: "button", class: "btn", html: `${icon("folder")}Open the folder`, onclick: reveal })];
  if (st.zip) actions.push(h("a", { class: "btn", href: withToken(`/api/download?path=${encodeURIComponent(st.zip)}`), html: `${icon("download")}Download the zip` }));
  if (st.combined) actions.push(h("a", { class: "btn", href: withToken(`/api/download?path=${encodeURIComponent(st.combined)}`), html: `${icon("download")}PDF with every card` }));
  return h("div", { class: "make__result" }, ...[
    h("p", { class: "done done--small", text: st.files ? `${plural(st.files, "invitation", "invitations")} made` : "No invitations were made" }),
    st.failed_rows && st.failed_rows.length ? h("p", { class: "form-error", text: `${plural(st.failed_rows.length, "guest was", "guests were")} left out because of a problem (${st.failed_rows.length === 1 ? "row" : "rows"} ${st.failed_rows.join(", ")}). Fix it and make them again.` }) : null,
    errors.length ? h("ul", { class: "problems-mini" }, ...errors.slice(0, 20).map((p) => h("li", { text: `${p.row != null && S.project.data ? `Row ${p.row}: ` : ""}${sentence(p.message)}` }))) : null,
    h("div", { class: "row" }, ...actions),
    revealStatus,
  ].filter(Boolean));
}
