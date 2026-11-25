// Editor state, undo/redo, and keeping the server's copy of the project in step.

import { api } from "./api.js";
import { debounce, fillTemplate, placeholderNames, resolvePages, rowValues, UNIT_TO_PT } from "./util.js";

export const S = {
  ws: null, // workspace info from the server
  st: null, // last state the server accepted (pages, columns, rows, fonts…)
  project: null, // the working copy being edited
  page: 0, // 0-based page on the mat
  rowIdx: 0, // which guest is shown
  selected: null, // selected field id (null = project settings)
  zoom: 1, // relative to "fit the page"
  history: [],
  future: [],
  dirty: false,
  syncError: null,
  guestProblems: [],
  drawMode: null, // field type being drawn
  editSeq: 0, // counts changes, so a save knows whether it caught the latest one
  pushedSeq: 0, // the last change the server has
  saveState: {}, // part (design | guests) -> { state: saved | pending | saving | error, message }
};

// ---------------------------------------------------------------- saving as you go
/** What the top bar says about saving: an error wins, then "Saving…", else "Saved". */
export function setSaveState(part, state, message = "") {
  S.saveState[part] = { state, message };
  emit("topbar");
}
export function saveSummary() {
  const states = Object.values(S.saveState);
  const err = states.find((s) => s.state === "error");
  if (err) return { kind: "error", text: err.message || "Not saved" };
  if (states.some((s) => s.state === "saving" || s.state === "pending")) return { kind: "saving", text: "Saving…" };
  return { kind: "saved", text: "All changes saved" };
}

let saveTimer = null;
let saving = null;
function scheduleAutosave() {
  clearTimeout(saveTimer);
  setSaveState("design", "pending");
  saveTimer = setTimeout(() => { saveNow(); }, 700);
}
/** Write project.yaml now (the server already has the latest changes). */
export async function saveNow() {
  clearTimeout(saveTimer);
  if (saving) await saving;
  if (!S.st || !S.dirty) {
    if (S.saveState.design && S.saveState.design.state !== "error") setSaveState("design", "saved");
    return;
  }
  if (S.syncError) {
    setSaveState("design", "error", "Not saved: fix the problem shown in the settings panel");
    return;
  }
  const seq = S.pushedSeq;
  setSaveState("design", "saving");
  saving = api.post("/api/save").then(() => {
    if (S.editSeq === seq) {
      S.dirty = false;
      setSaveState("design", "saved");
    } else {
      scheduleAutosave(); // more changes came in meanwhile
    }
  }).catch((e) => {
    setSaveState("design", "error", `Not saved: ${e.errors ? e.errors.join(" ") : e.message}`);
  }).finally(() => { saving = null; });
  await saving;
}

const listeners = new Set();
export function on(fn) {
  listeners.add(fn);
}
export function emit(...parts) {
  const set = new Set(parts);
  for (const fn of listeners) fn(set);
}

// ---------------------------------------------------------------- history
export function snapshot() {
  S.history.push(JSON.stringify(S.project));
  if (S.history.length > 150) S.history.shift();
  S.future = [];
}

/** Change the project. parts = which views to redraw (the inspector redraws only when asked,
 *  so typing in it is never interrupted). */
export function mutate(fn, { parts = ["canvas", "rail", "topbar"], history = true } = {}) {
  if (history) snapshot();
  fn(S.project);
  S.dirty = true;
  S.editSeq += 1;
  if (!S.saveState.design || S.saveState.design.state !== "pending") setSaveState("design", "pending");
  emit(...parts);
  scheduleSync();
}

function jumped() {
  if (S.selected && !S.project.fields.some((f) => f.id === S.selected)) S.selected = null;
  S.dirty = true;
  S.editSeq += 1;
  setSaveState("design", "pending");
  emit("canvas", "rail", "inspector", "topbar");
  scheduleSync();
}
export function undo() {
  if (!S.history.length) return;
  S.future.push(JSON.stringify(S.project));
  S.project = JSON.parse(S.history.pop());
  jumped();
}
export function redo() {
  if (!S.future.length) return;
  S.history.push(JSON.stringify(S.project));
  S.project = JSON.parse(S.future.pop());
  jumped();
}

// ---------------------------------------------------------------- syncing with the engine
let chain = Promise.resolve();
async function push() {
  const seq = S.editSeq;
  try {
    const st = await api.put("/api/project", { project: S.project });
    const dataChanged = JSON.stringify(st.rows) !== JSON.stringify(S.st && S.st.rows);
    S.st = st;
    S.syncError = null;
    S.pushedSeq = seq;
    if (S.rowIdx >= st.rows.length) S.rowIdx = Math.max(0, st.rows.length - 1);
    emit("overlay", "sync", "progress", ...(dataChanged ? ["guest", "rail"] : []));
    if (S.dirty) scheduleAutosave();
  } catch (e) {
    S.syncError = e.errors || [e.message];
    setSaveState("design", "error", "Not saved: fix the problem shown in the settings panel");
    emit("sync");
  }
}
export const scheduleSync = debounce(() => {
  chain = chain.then(push);
}, 160);
export async function flushSync() {
  scheduleSync.flush();
  await chain;
}

export function loadState(st) {
  clearTimeout(saveTimer);
  S.st = st;
  S.project = st.project;
  S.saveState = {};
  S.editSeq = 0;
  S.pushedSeq = 0;
  S.page = 0;
  S.rowIdx = 0;
  S.selected = null;
  S.history = [];
  S.future = [];
  S.dirty = st.dirty;
  S.syncError = null;
  S.guestProblems = [];
  S.drawMode = null;
}

// ---------------------------------------------------------------- derived values
export function field(id) {
  return S.project.fields.find((f) => f.id === id) || null;
}
export function selectedField() {
  return S.selected ? field(S.selected) : null;
}
export function pageCount() {
  return S.st.pages.length;
}
export function fieldPages(f) {
  return resolvePages(f.pages, pageCount());
}
export function fieldsOnPage(page) {
  return S.project.fields.filter((f) => fieldPages(f).includes(page));
}
export function u2pt() {
  return UNIT_TO_PT[S.project.units] || 1;
}
export function rows() {
  return S.st.rows;
}
export function currentRow() {
  return S.st.rows[S.rowIdx] || null;
}
export function currentValues() {
  return rowValues(currentRow(), S.rowIdx + 1, S.st.rows.length);
}

/** The column that best names a guest: the first one the text fields use, else the first column. */
export function nameColumn() {
  for (const f of S.project.fields) {
    if (f.type !== "text" || f.enabled === false) continue;
    const col = placeholderNames(f.text).find((n) => S.st.columns.includes(n));
    if (col) return col;
  }
  return S.st.columns[0] || null;
}
export function guestLabel(row) {
  if (!row) return "No guest list";
  const col = nameColumn();
  return (col && row.values[col]) || `Row ${row.number}`;
}

export function longestRowIndex() {
  let best = 0;
  let bestLen = -1;
  S.st.rows.forEach((row, i) => {
    const values = rowValues(row, i + 1, S.st.rows.length);
    let len = 0;
    for (const f of S.project.fields) {
      if (f.type === "text" && f.enabled !== false) len += fillTemplate(f.text, values).text.length;
    }
    if (len > bestLen) {
      best = i;
      bestLen = len;
    }
  });
  return best;
}

export function uniqueId(prefix) {
  const ids = new Set(S.project.fields.map((f) => f.id));
  let n = 1;
  while (ids.has(`${prefix}_${n}`)) n++;
  return `${prefix}_${n}`;
}
