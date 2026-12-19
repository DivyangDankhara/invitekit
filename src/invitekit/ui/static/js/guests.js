// The Guests page: every guest in one table, phone contacts brought in, duplicates flagged.
// Changes are saved into the Excel or CSV file as you type (a second after you stop).

import { ask } from "./ask.js";
import { api } from "./api.js";
import { choiceButton, listPicker } from "./controls.js";
import { actionBar, setBar } from "./frame.js";
import { goStep } from "./router.js";
import { S, emit, flushSync, mutate, setSaveState } from "./store.js";
import { debounce, h, icon, plural, scrollCue } from "./util.js";

const $ = (id) => document.getElementById(id);
const TITLES = ["શ્રી", "શ્રીમતી", "ભાઈ", "બેન", "કુ.", "ડૉ."];
const PRESETS = [
  { name: "Gujarati Name", hint: "The name as it is printed on the card" },
  { name: "Title", hint: "શ્રી, શ્રીમતી, ભાઈ, બેન…", kind: "title" },
  { name: "સહપરિવાર", hint: "A tick for guests invited with their family", kind: "tick" },
  { name: "Phone", hint: "For sending the cards on WhatsApp" },
];
const TITLE_RE = /^(title|prefix|salutation)$/i;

let G = null; // the list being edited
let toast = () => {};
let nextId = 1;

export function initGuests(opts) {
  toast = opts.toast;
  const page = $("pageGuests");
  page.addEventListener("keydown", (e) => { // Esc leaves the contacts list and the column matching
    if (e.key === "Escape" && G && (G.view === "contacts" || G.view === "match")) {
      e.preventDefault();
      showTable();
    }
  });
  // a click anywhere else closes the "Add a column" menu
  page.addEventListener("click", (e) => {
    page.querySelectorAll("details.menu[open]").forEach((m) => { if (!m.contains(e.target)) m.open = false; });
  });
}

/** Changes not written to the file yet (the page asks before the browser closes). */
export function guestsPending() {
  return Boolean(G && (G.dirty || saving));
}

/** Leaving the page: write what is waiting. */
export async function leaveGuests() {
  if (G && G.dirty) await saveNow();
  else if (saving) await saving;
}

export async function showGuests() {
  if (G && G.path === S.st.path && (G.dirty || G.saveError)) {
    // unsaved changes from before (e.g. the file was open in Excel): keep them on screen
    if (G.view === "contacts") showContacts();
    else if (G.view === "match" && G.importing) showMatch();
    else showTable();
    return;
  }
  $("pageGuests").replaceChildren(h("div", { class: "pagebody" }, h("p", { class: "insp__note", text: "Loading the guest list…" })));
  await flushSync();
  let g;
  try {
    g = await api.get("/api/guests");
  } catch (e) {
    $("pageGuests").replaceChildren(h("div", { class: "pagebody" }, h("p", { class: "form-error", text: e.errors ? e.errors.join(" ") : String(e) })));
    return;
  }
  const fresh = !g.columns.length;
  G = {
    path: S.st.path,
    file: g.file,
    newFile: g.new_file,
    version: g.version,
    tick: g.tick,
    countryCode: g.country_code,
    baseColumns: [...g.columns],
    columns: fresh ? ["Name", "Phone"] : [...g.columns],
    rows: g.rows.map((r) => ({ id: nextId++, number: r.number, values: { ...r.values } })),
    phoneColumn: g.phone_column || (fresh ? "Phone" : null),
    nameColumn: g.name_column || (fresh ? "Name" : null),
    ticks: new Set(),
    warnings: [],
    dirty: false,
    query: "",
    onlyWarnings: false,
    view: "table",
    removed: null,
  };
  detectTicks();
  if (fresh) G.rows.push(blankRow());
  showTable();
  check();
  if (fresh) focusCell(G.rows[0], 0);
}

/** Columns that only ever hold the tick value (હા) are shown as tick boxes. */
function detectTicks() {
  for (const c of G.columns) {
    const vals = G.rows.map((r) => (r.values[c] || "").trim()).filter(Boolean);
    if (vals.length ? vals.every((v) => v === G.tick) : /સહપરિવાર/.test(c)) G.ticks.add(c);
  }
}

function blankRow() {
  return { id: nextId++, number: null, values: {}, isNew: true };
}

function label(row) {
  return (row.values[G.nameColumn || G.columns[0]] || "").trim() || "this guest";
}

// ---------------------------------------------------------------- changes and warnings
function changed() {
  G.dirty = true;
  G.changeSeq = (G.changeSeq || 0) + 1;
  renderSummary();
  check();
  setSaveState("guests", "pending");
  scheduleSave();
}

let checkSeq = 0;
const check = debounce(async () => {
  if (!G) return;
  const seq = ++checkSeq;
  try {
    const res = await api.post("/api/guests/check", {
      columns: G.columns, phone_column: G.phoneColumn, rows: G.rows.map((r) => r.values),
    });
    if (seq !== checkSeq || !G) return;
    G.warnings = res.warnings;
    G.rows.forEach((row, i) => showWarnings(row, G.warnings[i] || []));
    renderSummary();
    applyFilter();
  } catch {
    /* warnings are a help, not a must */
  }
}, 250);

function showWarnings(row, list) {
  row.warn = list;
  if (!row.tr) return;
  row.tr.classList.toggle("has-warning", list.length > 0);
  row.warnEl.textContent = list.join(" · ");
}

// ---------------------------------------------------------------- the table view
function showTable() {
  G.view = "table";
  const body = h("div", { class: "pagebody pagebody--guests" });
  $("pageGuests").replaceChildren(body);
  const file = h("input", { type: "file", hidden: true, accept: ".vcf,.vcard,.csv" });
  file.addEventListener("change", () => file.files[0] && importContacts(file.files[0]));
  const list = h("input", { type: "file", hidden: true, accept: ".xlsx,.xlsm,.csv,.tsv" });
  list.addEventListener("change", () => list.files[0] && importList(list.files[0]));

  const search = h("input", { class: "input gl__search", type: "search", placeholder: "Find a guest", "aria-label": "Find a guest", value: G.query });
  search.addEventListener("input", () => { G.query = search.value; applyFilter(); });
  const only = h("input", { type: "checkbox", checked: G.onlyWarnings });
  only.addEventListener("change", () => { G.onlyWarnings = only.checked; applyFilter(); });

  G.error = h("p", { class: "form-error", role: "alert", hidden: true });
  G.status = h("p", { class: "gl__status", role: "status" });
  G.summary = h("p", { class: "gl__sum" });
  G.guide = h("p", { class: "guide", role: "status" }); // what to do now, in the bar at the bottom
  G.scroll = scrollCue(h("div", { class: "gl__scroll" }));
  const next = h("a", { class: "btn btn--primary", href: "#", text: "Next: Design", onclick: (e) => { e.preventDefault(); goStep("design"); } });
  // with 300 guests the table is thousands of Tab stops: one link goes past it
  const skip = h("a", { class: "skip-link", href: "#", text: "Skip the guest table", onclick: (e) => { e.preventDefault(); next.focus(); } });
  G.where = h("p", { class: "insp__note" });

  // One "Add guests" button holds the three ways in, so the row reads: add, columns, filter, search.
  const adds = [
    { value: "contacts", label: "From phone contacts…", hint: "a contacts file (.vcf) from your phone", run: () => { file.value = ""; file.click(); } },
    { value: "list", label: "From an Excel or CSV list…", hint: "names and numbers in columns", run: () => { list.value = ""; list.click(); } },
    { value: "one", label: "One guest", hint: "an empty row at the end of the table", run: () => addGuest() },
  ];
  const addBtn = h("button", {
    type: "button", class: "btn btn--menu", "aria-haspopup": "listbox", "aria-expanded": "false",
    html: `${icon("plus")}Add guests${icon("down")}`,
  });
  addBtn.addEventListener("click", () => listPicker(addBtn, {
    items: adds, label: "Add guests", search: false, onPick: (v) => adds.find((a) => a.value === v).run(),
  }));

  body.replaceChildren(
    h("header", { class: "page__head" },
      h("h1", { class: "page__title", text: "Guests" }), G.summary),
    h("div", { class: "gl__tools" },
      addBtn,
      contactsHelp(),
      columnMenu(),
      h("label", { class: "check gl__only" }, only, "Only guests to check"),
      search, file, list),
    skip,
    G.scroll,
    G.error,
    G.where);
  setBar($("pageGuests"), actionBar({ guide: [G.guide, G.status], primary: next }));
  renderWhere();
  renderTable();
  renderSummary();
  if (G.saveError) say(G.saveError);
  if (S.guestFocus) { // sent here to fix one guest (a blank name, a wrong number): go to that cell
    const want = S.guestFocus;
    S.guestFocus = null;
    const row = G.rows.find((r) => r.number === want.row);
    if (row && row.tr) {
      requestAnimationFrame(() => {
        row.tr.scrollIntoView({ block: "center" });
        focusCell(row, Math.max(0, G.columns.indexOf(want.column)));
      });
    }
  }
}

function renderWhere() {
  if (!G.where) return;
  G.where.textContent = G.file
    ? `Changes are saved into ${G.file} as you type. The first change keeps a copy of the old file as ${G.file}.bak.`
    : `Changes are saved as you type, in a new ${G.newFile} next to this invitation.`;
}

function renderSummary() {
  if (!G.summary) return;
  const n = G.rows.filter((r) => hasValues(r)).length;
  const toCheck = G.rows.filter((r) => r.warn && r.warn.length).length;
  if (G.empty) G.empty.hidden = n > 0;
  // replaceChildren() would print a left-out (null) part as the text "null"
  G.summary.replaceChildren(...[
    h("b", { text: plural(n, "guest", "guests") }),
    toCheck ? h("span", { class: "is-warn", text: ` · ${toCheck} to check` }) : null,
  ].filter(Boolean));
  if (G.guide) {
    if (!n) {
      G.guide.textContent = "Add your guests: type the first name in the list, or bring them in from your phone or an Excel list.";
    } else if (toCheck) {
      const only = h("button", {
        type: "button", class: "linkbtn", text: G.onlyWarnings ? "Show everyone" : "Show only these",
        onclick: () => { G.onlyWarnings = !G.onlyWarnings; showTable(); },
      });
      G.guide.replaceChildren(`${plural(toCheck, "guest needs", "guests need")} a look: the reason is beside their name. `, only);
    } else {
      G.guide.textContent = "The list looks right. When everyone is here, go on to Design.";
    }
  }
}

function hasValues(row) {
  return G.columns.some((c) => (row.values[c] || "").trim());
}

function renderTable() {
  const datalist = h("datalist", { id: "glTitles" }, ...TITLES.map((t) => h("option", { value: t })));
  const warnHead = h("th", { scope: "col", class: "gl__warnh", text: "To check" });
  const head = h("tr", {},
    h("th", { class: "gl__pos", scope: "col", text: "#" }),
    ...G.columns.flatMap((c, ci) => {
      const kind = G.ticks.has(c) ? "tick" : c === G.phoneColumn ? "WhatsApp" : null;
      const th = h("th", { scope: "col" },
        h("span", { class: "gl__colname", text: c }),
        kind ? h("span", { class: "gl__kind", text: kind }) : null,
        G.columns.length > 1 ? h("button", {
          type: "button", class: "gl__x", html: icon("close"), title: `Remove the column ${c}`, "aria-label": `Remove the column ${c}`,
          onclick: () => removeColumn(c),
        }) : null);
      return ci === 0 ? [th, warnHead] : [th];
    }),
    G.columns.length ? null : warnHead,
    h("th", { scope: "col", class: "gl__delh" }, h("span", { class: "sr-only", text: "Remove" })));

  const tbody = h("tbody");
  G.rows.forEach((row, i) => tbody.append(rowEl(row, i)));
  const table = h("table", { class: "gl__table" }, h("thead", {}, head), tbody);
  G.tbody = tbody;
  G.empty = h("p", { class: "gl__empty", text: "No guests yet." }); // the line under the title says how to add them
  G.scroll.replaceChildren(datalist, table, G.empty);
  renderSummary();
  applyFilter();
}

function rowEl(row, i) {
  row.pos = h("td", { class: "gl__pos", text: String(i + 1) });
  row.warnEl = h("td", { class: "gl__warn" });
  const del = h("button", {
    type: "button", class: "iconbtn iconbtn--quiet iconbtn--small gl__del", html: icon("trash"),
    title: "Remove this guest", "aria-label": `Remove ${label(row)}`, onclick: () => removeGuest(row),
  });
  const cells = G.columns.flatMap((c, ci) => (ci === 0 ? [cellEl(row, c, ci), row.warnEl] : [cellEl(row, c, ci)]));
  row.tr = h("tr", { class: row.isNew ? "is-new" : "" }, row.pos, ...cells, ...(G.columns.length ? [] : [row.warnEl]), h("td", { class: "gl__delcell" }, del));
  showWarnings(row, row.warn || []);
  return row.tr;
}

function cellEl(row, col, ci) {
  if (G.ticks.has(col)) {
    const box = h("input", { type: "checkbox", class: "gl__tick", checked: row.values[col] === G.tick, dataset: { col: String(ci) }, "aria-label": `${col} for ${label(row)}` });
    box.addEventListener("change", () => { row.values[col] = box.checked ? G.tick : ""; changed(); });
    box.addEventListener("keydown", (e) => move(e, row, ci));
    return h("td", { class: "gl__td gl__td--tick" }, box);
  }
  const input = h("input", { class: "gl__cell", value: row.values[col] || "", spellcheck: "false", autocomplete: "off", dataset: { col: String(ci) }, "aria-label": `${col} for ${label(row)}` });
  if (TITLE_RE.test(col)) input.setAttribute("list", "glTitles");
  if (col === G.phoneColumn) {
    input.inputMode = "tel";
    input.classList.add("gl__cell--phone");
  }
  if (ci === 0) { // usually the name: more room, and the whole of a long name on hover
    input.classList.add("gl__cell--first");
    input.title = input.value;
  }
  input.addEventListener("input", () => {
    row.values[col] = input.value;
    if (ci === 0) input.title = input.value;
    changed();
  });
  input.addEventListener("keydown", (e) => move(e, row, ci));
  return h("td", { class: "gl__td" }, input);
}

/** Enter / arrow keys move up and down a column, like a spreadsheet; Enter on the last guest adds one. */
function move(e, row, ci) {
  const down = (e.key === "Enter" && !e.shiftKey) || e.key === "ArrowDown";
  const up = (e.key === "Enter" && e.shiftKey) || e.key === "ArrowUp";
  if (!down && !up) return;
  e.preventDefault();
  const visible = G.rows.filter((r) => r.tr && !r.tr.hidden);
  const at = visible.indexOf(row);
  const target = visible[at + (down ? 1 : -1)];
  if (target) focusCell(target, ci);
  else if (down && e.key === "Enter" && hasValues(row)) addGuest(ci);
}

function focusCell(row, ci) {
  const el = row.tr && row.tr.querySelector(`[data-col="${ci}"]`);
  if (el) {
    el.focus();
    if (el.select) el.select();
  }
}

function applyFilter() {
  if (!G.tbody) return;
  const q = G.query.trim().toLocaleLowerCase();
  for (const row of G.rows) {
    if (!row.tr) continue;
    const text = !q || G.columns.some((c) => (row.values[c] || "").toLocaleLowerCase().includes(q));
    row.tr.hidden = !text || (G.onlyWarnings && !(row.warn && row.warn.length));
  }
}

function renumber() {
  G.rows.forEach((row, i) => { if (row.pos) row.pos.textContent = String(i + 1); });
}

// ---------------------------------------------------------------- guests and columns
function addGuest(ci = 0) {
  if (G.query || G.onlyWarnings) {
    G.query = "";
    G.onlyWarnings = false;
    showTable();
  }
  const row = blankRow();
  G.rows.push(row);
  if (!G.tbody) renderTable();
  else {
    G.scroll.querySelector(".gl__empty")?.remove();
    G.tbody.append(rowEl(row, G.rows.length - 1));
  }
  changed();
  focusCell(row, typeof ci === "number" ? ci : 0);
  row.tr.scrollIntoView({ block: "nearest" });
}

function removeGuest(row) {
  const index = G.rows.indexOf(row);
  if (index < 0) return;
  G.rows.splice(index, 1);
  row.tr.remove();
  row.tr = null;
  G.removed = { row, index };
  renumber();
  changed();
  const name = label(row);
  G.status.replaceChildren(`${name === "this guest" ? "A guest" : name} removed. `,
    h("button", { type: "button", class: "linkbtn", text: "Undo", onclick: undoRemove }));
}

function undoRemove() {
  if (!G.removed) return;
  const { row, index } = G.removed;
  G.removed = null;
  G.rows.splice(Math.min(index, G.rows.length), 0, row);
  G.status.textContent = "";
  renderTable();
  changed();
}

/** A message on the page, above the footer. */
function say(message) {
  if (!G.error) return;
  G.error.textContent = message;
  G.error.hidden = !message;
}

function addColumn(name, kind) {
  name = name.replace(/\s+/g, " ").trim();
  if (!name) return false;
  if (G.columns.includes(name)) {
    say(`There is already a column called ${name}.`);
    return false;
  }
  if (/[{}]/.test(name) || name.startsWith("_")) {
    say("A column name cannot contain { or } or start with _.");
    return false;
  }
  say("");
  G.columns.push(name);
  if (kind === "tick") G.ticks.add(name);
  if (!G.phoneColumn && /phone|mobile|whats ?app|ફોન|મોબાઈલ/i.test(name)) G.phoneColumn = name;
  if (!G.nameColumn && /^name$/i.test(name)) G.nameColumn = name;
  renderTable();
  changed();
  return true;
}

/** Where the card or the WhatsApp settings use a column, in words: "the box ‘{City}’", "the message". */
function usesOf(name) {
  const p = S.project || {};
  const tag = new RegExp(`\\{\\s*${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*(\\|[^}]*)?\\}`);
  const out = [];
  for (const f of p.fields || []) {
    const text = f.text ?? f.source ?? f.data ?? "";
    if (tag.test(text) || (f.show_if && f.show_if.column === name)) out.push(`the box ‘${(f.text || f.id || "").slice(0, 40)}’`);
  }
  if (p.output && tag.test(p.output.filename || "")) out.push("the card file names");
  if (p.whatsapp && tag.test(p.whatsapp.phone || "")) out.push("the WhatsApp numbers");
  if (p.whatsapp && tag.test(p.whatsapp.message || "")) out.push("the WhatsApp message");
  return out;
}

async function removeColumn(name) {
  const used = G.rows.some((r) => (r.values[name] || "").trim());
  const saved = G.file && G.baseColumns.includes(name);
  const uses = usesOf(name);
  const body = [
    used ? "What is written in it for every guest is removed too." : "",
    saved ? `It is also taken out of ${G.file}. The copy InviteKit kept when you opened the list (.bak) still has it.` : "",
    uses.length ? `It is used by ${uses.join(", ")}: change ${uses.length === 1 ? "that" : "those"} too, or the cards will show a problem.` : "",
  ].filter(Boolean).join(" ");
  if ((used || saved || uses.length) && !(await ask({ title: `Remove the column ${name}?`, body, action: "Remove column" }))) return;
  G.columns = G.columns.filter((c) => c !== name);
  G.ticks.delete(name);
  for (const r of G.rows) delete r.values[name];
  if (G.phoneColumn === name) G.phoneColumn = null;
  if (G.nameColumn === name) G.nameColumn = null;
  renderTable();
  changed();
}

function columnMenu() {
  const menu = h("details", { class: "menu" });
  const close = () => { menu.open = false; };
  const other = h("input", { class: "input", placeholder: "Another column, e.g. City", "aria-label": "Name of the new column" });
  const addOther = () => { if (addColumn(other.value)) { other.value = ""; close(); } };
  other.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addOther(); } });
  const items = PRESETS.map((p) => {
    const hint = h("small");
    const item = h("button", { type: "button", class: "menu__item", onclick: () => { if (addColumn(p.name, p.kind)) close(); } },
      h("span", { text: p.name }), hint);
    return { p, item, hint };
  });
  const refresh = () => {
    for (const { p, item, hint } of items) {
      item.disabled = G.columns.includes(p.name);
      hint.textContent = item.disabled ? "Already in the list" : p.hint;
    }
  };
  refresh();
  menu.addEventListener("toggle", () => { if (menu.open) refresh(); });
  const panel = h("div", { class: "menu__panel" }, ...items.map((i) => i.item),
    h("div", { class: "menu__other" }, other, h("button", { type: "button", class: "btn", text: "Add", onclick: addOther })));
  menu.append(h("summary", { class: "btn", html: `${icon("plus")}Add a column` }), panel);
  return menu;
}

// ---------------------------------------------------------------- an Excel or CSV list, column by column
// Words people use for the same column, so "Mobile No" lands in "Phone" and "Guest Name" in "Name".
const SAME = [
  ["name", "guest", "guest name", "full name", "naam", "નામ", "names"],
  ["phone", "mobile", "mobile no", "mobile number", "phone no", "phone number", "contact", "contact no", "contact number", "whatsapp", "whatsapp number", "number", "cell", "ફોન", "મોબાઈલ", "મોબાઇલ", "નંબર"],
  ["gujarati name", "ગુજરાતી નામ", "name gujarati", "name in gujarati", "gujarati"],
  ["title", "prefix", "salutation", "ટાઇટલ"],
  ["city", "village", "place", "town", "gaam", "gam", "ગામ", "શહેર"],
  ["family", "with family", "sahparivar", "saparivar", "સહપરિવાર", "પરિવાર"],
];
const norm = (s) => String(s).normalize("NFKC").toLocaleLowerCase().replace(/[\s._\-:()/#]+/g, " ").trim();

function matchScore(target, source) {
  const a = norm(target);
  const b = norm(source);
  if (!a || !b) return 0;
  if (a === b) return 3;
  if (SAME.some((group) => group.includes(a) && group.includes(b))) return 2;
  if (a.length >= 3 && b.length >= 3 && (a.includes(b) || b.includes(a))) return 1;
  return 0;
}

/** For each column of this list, the file's column that most likely holds it (each used once). */
export function autoMatch(targets, sources) {
  const pairs = [];
  targets.forEach((t) => sources.forEach((s) => {
    const score = matchScore(t, s);
    if (score) pairs.push({ t, s, score });
  }));
  pairs.sort((x, y) => y.score - x.score);
  const map = {};
  const used = new Set();
  for (const p of pairs) {
    if (p.t in map || used.has(p.s)) continue;
    map[p.t] = p.s;
    used.add(p.s);
  }
  return map;
}

async function importList(file) {
  G.status.textContent = "Reading the list…";
  const fd = new FormData();
  fd.append("file", file);
  try {
    const res = await api.form("/api/guests/read", fd);
    G.status.textContent = "";
    say("");
    if (!res.rows.length) {
      say(`${res.source} has no guests in it (the first row should hold the column names).`);
      return;
    }
    G.importing = res;
    showMatch();
  } catch (e) {
    G.status.textContent = "";
    say(e.errors ? e.errors.join(" ") : String(e));
  }
}

function showMatch() {
  G.view = "match";
  const imp = G.importing;
  const body = h("div", { class: "pagebody pagebody--guests pagebody--match" });
  $("pageGuests").replaceChildren(body);
  // a list with no guests and nothing in the file yet simply takes the file's columns
  const blank = !G.file && G.rows.every((r) => !hasValues(r));
  const targets = blank ? [...imp.columns] : [...G.columns];
  const map = blank ? Object.fromEntries(imp.columns.map((c) => [c, c])) : autoMatch(targets, imp.columns);
  const first = imp.rows[0] || {};
  const extra = h("input", { type: "checkbox", checked: true });
  const extraLabel = h("label", { class: "check" }, extra, h("span"));
  const preview = scrollCue(h("div", { class: "gl__scroll match__preview" }));
  const add = h("button", { type: "button", class: "btn btn--primary" });

  const unmatched = () => imp.columns.filter((c) => !Object.values(map).includes(c));
  const refresh = () => {
    const others = unmatched();
    extraLabel.hidden = blank || !others.length;
    extraLabel.querySelector("span").textContent = `Also bring the file's other columns as new columns: ${others.join(", ")}`;
    const cols = [...targets, ...(extra.checked && !blank ? others : [])];
    const rows = mapped(cols).slice(0, 4);
    preview.replaceChildren(h("table", { class: "gl__table" },
      h("thead", {}, h("tr", {}, ...cols.map((c) => h("th", { scope: "col", text: c })))),
      h("tbody", {}, ...rows.map((r) => h("tr", {}, ...cols.map((c) => h("td", { class: "match__cell", text: r[c] || "" })))))));
    const n = mapped(cols).length;
    add.textContent = n ? `Add ${plural(n, "guest", "guests")}` : "Nothing to add";
    add.disabled = !n;
  };
  const mapped = (cols) => imp.rows.map((row) => Object.fromEntries(cols.map((c) => [c, row[map[c] ?? (unmatched().includes(c) ? c : "")] ?? ""])))
    .filter((r) => Object.values(r).some((v) => String(v).trim()));

  const rowsUi = targets.map((t) => {
    const sel = choiceButton({
      label: `Column of the file for ${t}`, value: map[t] || "",
      options: [{ value: "", label: "Leave empty" }, ...imp.columns.map((c) => ({ value: c, label: c }))],
    });
    const sample = h("span", { class: "match__sample", text: map[t] ? first[map[t]] || "" : "" });
    sel.addEventListener("change", () => {
      if (sel.value) map[t] = sel.value;
      else delete map[t];
      sample.textContent = sel.value ? first[sel.value] || "" : "";
      refresh();
    });
    return h("div", { class: "match__row" },
      h("span", { class: "match__target", text: t }),
      h("span", { class: "match__arrow", "aria-hidden": "true", text: "←" }),
      sel, sample);
  });
  extra.addEventListener("change", refresh);
  add.addEventListener("click", () => {
    const others = blank ? [] : extra.checked ? unmatched() : [];
    const cols = [...targets, ...others];
    if (blank) {
      G.columns = [...imp.columns];
      G.nameColumn = imp.columns.find((c) => /^name$|guest|નામ/i.test(c) && !/gujarati|ગુજરાતી/i.test(c)) || G.nameColumn;
      G.phoneColumn = imp.columns.find((c) => /phone|mobile|whats ?app|ફોન|મોબાઈલ|મોબાઇલ/i.test(c)) || null;
    } else {
      for (const c of others) if (!G.columns.includes(c)) G.columns.push(c);
    }
    G.rows = G.rows.filter((r) => r.number !== null || hasValues(r));
    const added = mapped(cols);
    for (const values of added) G.rows.push({ id: nextId++, number: null, isNew: true, values });
    G.importing = null;
    detectTicks();
    showTable();
    changed();
    G.status.textContent = `${plural(added.length, "guest", "guests")} added from ${imp.source}.`;
  });

  body.replaceChildren(
    h("header", { class: "page__head" },
      h("h1", { class: "page__title", text: "Bring in guests" }),
      h("p", { class: "gl__sum", text: `${plural(imp.rows.length, "guest", "guests")} in ${imp.source}` })),
    h("p", { class: "page__lead", text: blank
      ? "This list takes the file's columns as they are. Check the first guests below, then add them."
      : "Choose which column of your file goes into each column of this guest list. InviteKit guessed from the names; the first guest's value is shown on the right." }),
    blank ? h("span") : h("div", { class: "card match__map" }, ...rowsUi, extraLabel),
    preview,
  );
  setBar($("pageGuests"), actionBar({
    guide: h("p", { class: "guide", text: "The guests are added after the ones already in the list. The file itself is not kept." }),
    extra: [h("button", { type: "button", class: "btn", text: "Back to the guest list", onclick: () => { G.importing = null; showTable(); } })],
    primary: add,
  }));
  refresh();
}

// ---------------------------------------------------------------- contacts from the phone
function contactsHelp() {
  return h("details", { class: "menu menu--help" },
    h("summary", { class: "linkbtn", text: "How do I get my contacts?" }),
    h("div", { class: "menu__panel menu__panel--text" },
      h("p", { text: "Your phone can save all its contacts as one file (.vcf):" }),
      h("ul", {},
        h("li", { text: "Android, Contacts app: Fix & manage › Export to file. On Samsung: Manage contacts › Import or export › Export." }),
        h("li", { text: "iPhone: on icloud.com open Contacts, select all, then Export vCard." }),
        h("li", { text: "Google Contacts (contacts.google.com): Export, as vCard or Google CSV." })),
      h("p", { text: "Send the file to this computer (for example on WhatsApp to yourself), then choose it here. An Excel or CSV list with names and numbers works too." })));
}

async function importContacts(file) {
  G.status.textContent = "Reading the contacts…";
  const fd = new FormData();
  fd.append("file", file);
  fd.append("existing", JSON.stringify(G.phoneColumn ? G.rows.map((r) => r.values[G.phoneColumn] || "").filter(Boolean) : []));
  let res;
  try {
    res = await api.form("/api/guests/import", fd);
  } catch (e) {
    G.status.textContent = "";
    G.error.textContent = e.errors ? e.errors.join(" ") : String(e);
    G.error.hidden = false;
    return;
  }
  G.status.textContent = "";
  G.error.hidden = true;
  G.contacts = res.contacts.map((c) => ({ ...c, picked: false, phone: 0, known: c.phones.some((p) => p.known) }));
  G.contactsSource = res.source;
  G.cQuery = "";
  showContacts();
}

function showContacts() {
  G.view = "contacts";
  const body = h("div", { class: "pagebody pagebody--guests" });
  $("pageGuests").replaceChildren(body);
  const list = h("ul", { class: "gl__contacts", "aria-label": "Contacts" });
  const add = h("button", { type: "button", class: "btn btn--primary", onclick: addPicked });
  const all = h("input", { type: "checkbox" });
  const search = h("input", { class: "input gl__search", type: "search", placeholder: "Find a contact", "aria-label": "Find a contact" });

  const visible = () => {
    const q = G.cQuery.trim().toLocaleLowerCase();
    return G.contacts.filter((c) => !q || c.name.toLocaleLowerCase().includes(q) || c.phones.some((p) => p.text.includes(q)));
  };
  const count = () => {
    const n = G.contacts.filter((c) => c.picked).length;
    add.textContent = n ? `Add ${plural(n, "guest", "guests")}` : "Tick the people to invite";
    add.disabled = !n;
    const shown = visible();
    all.checked = shown.length > 0 && shown.every((c) => c.picked);
  };
  const draw = () => {
    list.replaceChildren(...visible().slice(0, 3000).map((c) => {
      const box = h("input", { type: "checkbox", checked: c.picked, "aria-label": c.name || "No name" });
      const li = h("li", { class: `gl__contact${c.picked ? " is-picked" : ""}` });
      box.addEventListener("change", () => { c.picked = box.checked; li.classList.toggle("is-picked", c.picked); count(); });
      let phone;
      if (c.phones.length > 1) {
        phone = choiceButton({
          label: `Number for ${c.name}`, small: true, className: "gl__cselect", value: String(c.phone),
          options: c.phones.map((p, i) => ({ value: String(i), label: p.text })),
        });
        phone.addEventListener("change", () => { c.phone = Number(phone.value); });
      } else {
        phone = h("span", { class: "gl__cphone", text: c.phones[0] ? c.phones[0].text : "no number" });
      }
      li.append(h("label", { class: "gl__cpick" }, box, h("span", { class: "gl__cname", text: c.name || "(no name)" })),
        phone, c.known ? h("span", { class: "gl__known", text: "Already in your list" }) : h("span"));
      return li;
    }));
    count();
  };
  search.addEventListener("input", () => { G.cQuery = search.value; draw(); });
  all.addEventListener("change", () => { for (const c of visible()) c.picked = all.checked && !c.known; draw(); });

  const known = G.contacts.filter((c) => c.known).length;
  body.replaceChildren(
    h("header", { class: "page__head" },
      h("h1", { class: "page__title", text: "Add from your contacts" }),
      h("p", { class: "gl__sum", text: `${plural(G.contacts.length, "contact", "contacts")} in ${G.contactsSource}${known ? `, ${known} already in your list` : ""}` })),
    h("div", { class: "gl__tools" },
      h("label", { class: "check" }, all, "Tick everyone shown"),
      search),
    h("div", { class: "gl__scroll" }, list));
  setBar($("pageGuests"), actionBar({
    guide: h("p", { class: "guide", text: "Only the people you tick are added. The contacts file itself is not kept." }),
    extra: [h("button", { type: "button", class: "btn", text: "Back to the guest list", onclick: showTable })],
    primary: add,
  }));
  draw();
  search.focus();
}

function addPicked() {
  const picked = G.contacts.filter((c) => c.picked);
  if (!G.nameColumn) {
    G.nameColumn = "Name";
    if (!G.columns.includes("Name")) G.columns.push("Name");
  }
  if (!G.phoneColumn) {
    G.phoneColumn = "Phone";
    if (!G.columns.includes("Phone")) G.columns.push("Phone");
  }
  // drop the empty row a new list starts with
  G.rows = G.rows.filter((r) => r.number !== null || hasValues(r));
  const first = G.rows.length;
  for (const c of picked) {
    const p = c.phones[c.phone];
    G.rows.push({ id: nextId++, number: null, isNew: true, values: { [G.nameColumn]: c.name, [G.phoneColumn]: p ? p.text : "" } });
  }
  G.query = "";
  G.onlyWarnings = false;
  showTable();
  changed();
  G.status.textContent = `${plural(picked.length, "guest", "guests")} added.`;
  const row = G.rows[first];
  if (row && row.tr) {
    row.tr.scrollIntoView({ block: "center" });
    focusCell(row, Math.max(0, G.columns.findIndex((c) => c !== G.nameColumn && c !== G.phoneColumn && !G.ticks.has(c))));
  }
}

// ---------------------------------------------------------------- saving as you type
let saving = null; // the save in progress
const scheduleSave = debounce(() => { saveNow(); }, 1000);

/** The columns to write: those already in the file, then new ones once something is in them
 *  (so a column added by mistake can still be removed until it is used). */
function columnsToWrite() {
  if (!G.file) return [...G.columns]; // a new list: every column it was started with
  const used = (c) => G.rows.some((r) => (r.values[c] || "").trim());
  // those already in the file (less any removed here), then new ones once something is in them
  return [...G.baseColumns.filter((c) => G.columns.includes(c)), ...G.columns.filter((c) => !G.baseColumns.includes(c) && used(c))];
}

async function saveNow() {
  if (saving) await saving;
  if (!G || !G.dirty) return;
  const g = G;
  const seq = g.changeSeq;
  const sent = g.rows.slice();
  const columns = columnsToWrite();
  setSaveState("guests", "saving");
  saving = (async () => {
    try {
      await flushSync();
      const res = await api.put("/api/guests", {
        version: g.version, columns,
        rows: sent.map((r) => ({ number: r.number, values: Object.fromEntries(columns.map((c) => [c, r.values[c] || ""])) })),
      });
      res.numbers.forEach((n, i) => { sent[i].number = n; });
      g.version = res.version;
      g.saveError = null;
      if (G === g) say("");
      const order = [...columns, ...g.columns.filter((c) => !columns.includes(c))];
      const reordered = order.join("\u0000") !== g.columns.join("\u0000");
      g.baseColumns = columns;
      g.columns = order;
      if (res.created) {
        g.file = res.created;
        // the server also names the cards after the guest ("Asha.pdf", not "1.pdf"): keep its choice
        const named = res.state.project.output && res.state.project.output.filename;
        mutate((p) => {
          p.data = { file: res.created };
          if (named) p.output = { ...(p.output || {}), filename: named };
        }, { parts: ["topbar"] });
        if (G === g) renderWhere();
      }
      S.st = res.state;
      if (S.rowIdx >= S.st.rows.length) S.rowIdx = Math.max(0, S.st.rows.length - 1);
      emit("guest", "overlay", "rail", "inspector", "progress");
      if (G === g && g.view === "table" && reordered) renderTable();
      else if (G === g && g.view === "table") refreshHeads();
      if (g.changeSeq === seq) {
        g.dirty = false;
        setSaveState("guests", "saved");
      } else {
        scheduleSave(); // more changes came in while saving
      }
    } catch (e) {
      const msg = e.errors ? e.errors.join(" ") : String(e);
      g.saveError = `Not saved yet: ${msg}`;
      setSaveState("guests", "error", "Guest list not saved");
      if (G === g) say(g.saveError);
    } finally {
      saving = null;
    }
  })();
  await saving;
}

/** After a save: nothing in the column headings changes (every column can still be removed). */
function refreshHeads() {}
