// The settings panel on the right: the selected field, or the whole project when nothing is selected.

import {
  S, currentRow, currentValues, emit, fieldPages, guestLabel, mutate, on, pageCount, selectedField, snapshot,
} from "./store.js";
import { api, withToken } from "./api.js";
import { select } from "./canvas.js";
import { choiceButton, colourPicker, fieldError, listPicker, optionCards, pageTicks, pickerButton, pictureColours, stepper, tokenField } from "./controls.js";
import { goStep } from "./router.js";
import { openRsvp } from "./rsvp.js";
import { parseRule, ruleBuilder, ruleToCondition } from "./rules.js";
import { saveDialog } from "./templates.js";
import { fillTemplate, fmt, h, icon, round, sentence, TYPE_NAMES, UNIT_TO_PT, whatsappHtml } from "./util.js";

let root;
let pickUpload; // (kind) => Promise<relative path | null>
let samples = []; // functions that refresh "for this guest" previews
let pageSamples = []; // the same, for settings shown on a page (Review & make, Send)
let positionInputs = null;

const BUILTIN = { size: 12, color: "#000000", align: "left", valign: "top", rotate: 0, wrap: false, if_too_long: "error", if_empty: "skip" };
const TYPE_ICON = { text: "text", image: "image", qr: "qr", rect: "rect" };
const loadedFonts = new Map();

export function initInspector(opts) {
  root = document.getElementById("inspector");
  pickUpload = opts.pickUpload;
  on((parts) => {
    if (!S.st) return;
    if (parts.has("inspector") || parts.has("all")) {
      render();
      return;
    }
    if (parts.has("position")) syncPosition();
    if (parts.has("guest-changed") || parts.has("guest") || parts.has("sync")) [...samples, ...pageSamples].forEach((fn) => fn());
    if (parts.has("sync")) showSyncError();
    if (parts.has("problems")) showFieldProblem();
  });
}

// ---------------------------------------------------------------- small building blocks
function section(title, ...children) {
  return h("section", { class: "insp__section" }, title ? h("h3", { class: "insp__h", text: title }) : null, ...children);
}
// Settings most boxes never need (too long, which guests, blank values, exact position) are folded:
// the line shows the choice in force, and a click opens it. What the person opened stays open.
const openFolds = new Set();
function fold(key, title, now, ...children) {
  const nowEl = h("span", { class: "insp__now" });
  const box = h("details", { class: "insp__section insp__fold" },
    h("summary", { class: "insp__foldhead" }, h("h3", { class: "insp__h", text: title }), nowEl, h("span", { class: "insp__caret", html: icon("down") })),
    h("div", { class: "insp__foldbody" }, ...children.filter(Boolean)));
  const say = () => {
    nowEl.textContent = now ? now() : box.querySelector("input[type=radio]:checked")?.closest(".opt")?.querySelector(".opt__title")?.textContent || "";
  };
  box.open = openFolds.has(key);
  box.addEventListener("toggle", () => { if (box.open) openFolds.add(key); else openFolds.delete(key); });
  box.addEventListener("change", () => requestAnimationFrame(say));
  say();
  return box;
}
function labeled(label, control, extraClass = "") {
  return h("label", { class: `field ${extraClass}` }, h("span", { class: "field__label", text: label }), control);
}
function note(text) {
  return h("p", { class: "insp__note", text });
}

/** Text input/textarea where a burst of typing is one undo step. */
function bindTyping(el, onValue) {
  let started = false;
  el.addEventListener("focus", () => { started = false; });
  el.addEventListener("input", () => {
    if (!started) { snapshot(); started = true; }
    onValue(el.value);
  });
  return el;
}

function update(patch, { history = true, parts = ["canvas", "rail", "topbar"] } = {}) {
  const id = S.selected;
  mutate((p) => {
    const f = p.fields.find((x) => x.id === id);
    if (f) Object.assign(f, patch);
  }, { parts, history });
}
/** For the quick toolbar beside a box on the card: change the selected box, and what a setting is now. */
export function patchSelected(patch) {
  update(patch, { parts: ["canvas", "rail", "topbar", "inspector"] });
}
export const settingOf = (f, key) => resolved(f, key);

function updateProject(fn, { history = true, parts = ["canvas", "rail", "topbar"] } = {}) {
  mutate(fn, { parts, history });
}

function seg(options, current, onPick, label) {
  const group = h("div", { class: "seg", role: "group", "aria-label": label });
  for (const o of options) {
    const b = h("button", {
      type: "button", "aria-pressed": String(o.value === current), title: o.title || "",
      "aria-label": o.title || o.label, html: o.icon ? icon(o.icon) : "", onclick: () => {
        group.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", "false"));
        b.setAttribute("aria-pressed", "true");
        onPick(o.value);
      },
    });
    if (!o.icon) b.textContent = o.label;
    group.append(b);
  }
  return group;
}

function numberInput(value, { placeholder = "", unit = "", step = "any", min, onValue, label }) {
  const input = h("input", { class: "input input--num", type: "number", step, inputmode: "decimal", "aria-label": label });
  if (min !== undefined) input.min = String(min);
  input.value = value === null || value === undefined ? "" : fmt(value);
  if (placeholder !== "") input.placeholder = String(placeholder);
  input.addEventListener("change", () => {
    const v = input.value.trim() === "" ? null : Number(input.value);
    const bad = v !== null && (Number.isNaN(v) || (min !== undefined && v < min));
    // a wrong value says so beside the field, and the card keeps the last good one
    fieldError(input, !bad ? "" : Number.isNaN(v) ? "Type a number." : `Type a number of at least ${fmt(min)}${unit ? ` ${unit}` : ""}.`);
    if (!bad) onValue(v);
  });
  return unit ? h("span", { class: "unit", dataset: { unit } }, input) : input;
}

function chips(onInsert) {
  const cols = S.st.columns;
  if (!cols.length) return note("Add guests on the Guests page to use their columns here.");
  return h("div", { class: "field" },
    h("span", { class: "field__label", text: "Insert from the guest list" }),
    h("div", { class: "chips" }, ...cols.map((c) => h("button", {
      type: "button", class: "chip", title: `Insert {${c}}`, html: `${icon("plus")}<span></span>`, onclick: () => onInsert(`{${c}}`),
    }, )).map((b, i) => { b.querySelector("span").textContent = cols[i]; return b; })));
}

/** WhatsApp's own text styles: wrap the chosen words in its marks (each line on its own, and the
 *  marks right against the words, as WhatsApp needs them). With nothing chosen, the marks go in
 *  with the cursor between them. */
function wrapWith(el, mark, onValue) {
  const start = el.selectionStart ?? el.value.length;
  const end = el.selectionEnd ?? start;
  const picked = el.value.slice(start, end);
  const wrapped = picked
    ? picked.split("\n").map((line) => {
      const m = line.match(/^(\s*)(.*?)(\s*)$/);
      return m[2] ? `${m[1]}${mark}${m[2]}${mark}${m[3]}` : line;
    }).join("\n")
    : mark + mark;
  el.value = el.value.slice(0, start) + wrapped + el.value.slice(end);
  el.focus();
  if (picked) el.setSelectionRange(start, start + wrapped.length);
  else el.setSelectionRange(start + mark.length, start + mark.length);
  el.dispatchEvent(new Event("tokredraw")); // repaint the tags
  snapshot();
  onValue(el.value);
}

function styleBar(el, onValue) {
  const STYLES = [
    ["*", "B", "Bold", "wa-b"], ["_", "I", "Italic", "wa-i"], ["~", "S", "Strikethrough", "wa-s"], ["```", "</>", "Monospace", "wa-m"],
  ];
  return h("div", { class: "wabar", role: "toolbar", "aria-label": "Text style in WhatsApp" },
    ...STYLES.map(([mark, face, name, cls]) => h("button", {
      type: "button", class: `wabar__btn ${cls}`, text: face, title: `${name}: WhatsApp shows ${mark}words${mark} in ${name.toLowerCase()}`,
      "aria-label": name, onmousedown: (e) => e.preventDefault(), // keep the chosen words chosen
      onclick: () => wrapWith(el, mark, onValue),
    })),
    h("span", { class: "wabar__hint", text: "Choose words, then a style" }));
}

function insertAt(el, token, onValue) {
  const start = el.selectionStart ?? el.value.length;
  const end = el.selectionEnd ?? el.value.length;
  el.value = el.value.slice(0, start) + token + el.value.slice(end);
  el.focus();
  el.setSelectionRange(start + token.length, start + token.length);
  el.dispatchEvent(new Event("tokredraw")); // repaint the tags
  snapshot();
  onValue(el.value);
}

function sample(getText, into = samples, { whatsapp = false } = {}) {
  const box = h("div", { class: `sample${whatsapp ? " sample--message" : ""}`, "aria-live": "polite" });
  const refresh = () => {
    const who = S.st.rows.length ? `For ${guestLabel(currentRow())}` : "With no guest list";
    const r = fillTemplate(getText(), currentValues());
    box.replaceChildren(h("span", { class: "muted", text: `${who}: ` }),
      whatsapp && r.text ? h("span", { class: "wa-text", html: whatsappHtml(r.text) }) : h("b", { text: r.text || "(nothing)" }));
    if (r.missing.length) box.append(h("div", { class: "muted", text: `Not in the guest list: ${r.missing.join(", ")}` }));
  };
  into.push(refresh);
  refresh();
  return box;
}

// ---------------------------------------------------------------- style resolution (same order as the engine)
function resolved(f, key) {
  if (f && f[key] !== null && f[key] !== undefined) return f[key];
  if (f && f.style) {
    const names = Array.isArray(f.style) ? [...f.style].reverse() : [f.style];
    for (const n of names) {
      const st = S.project.styles?.[n];
      if (st && st[key] !== null && st[key] !== undefined) return st[key];
    }
  }
  const d = S.project.defaults || {};
  if (d[key] !== null && d[key] !== undefined) return d[key];
  return BUILTIN[key];
}

function fontLabel(key) {
  if (!key) return "Built-in fonts (automatic)";
  const pf = S.st.fonts.find((x) => x.key === key);
  if (pf) return pf.name;
  const file = S.project.fonts && S.project.fonts[key];
  const bf = file && S.st.bundled_fonts.find((b) => b.file === file);
  return bf ? bf.name : key;
}
function fontUrl(key) {
  const pf = S.st.fonts.find((x) => x.key === key);
  if (pf) return pf.url;
  const file = S.project.fonts && S.project.fonts[key]; // just added, before the editor has heard back
  const bf = file && S.st.bundled_fonts.find((b) => b.file === file);
  return bf ? bf.url : null;
}
async function ensureFont(url) {
  if (!url) return null;
  if (!loadedFonts.has(url)) {
    const family = `ik-preview-${loadedFonts.size}`;
    const face = new FontFace(family, `url(${url.startsWith("/api/") ? withToken(url) : url})`);
    loadedFonts.set(url, face.load().then((f) => { document.fonts.add(f); return family; }).catch(() => null));
  }
  return loadedFonts.get(url);
}

/** The font: a list where every font shows the current guest's name in itself. */
function fontSelect(currentKey, inheritedLabel, onPick) {
  const sampleText = (S.project.data && S.st.rows.length ? guestLabel(currentRow()) : "") || "નમસ્તે, Namaste";
  const inFont = (url) => (_text, li) => {
    li.querySelector(".picker__hint")?.classList.add("picker__hint--sample");
    if (url) ensureFont(url).then((fam) => { if (fam) li.style.fontFamily = `"${fam}", var(--font-ui)`; });
  };
  const used = new Set(Object.values(S.project.fonts || {}));
  const items = [{ value: "", label: inheritedLabel !== null ? `Same as default (${inheritedLabel})` : "Built-in fonts (automatic)" }];
  for (const pf of S.st.fonts) {
    items.push({ value: pf.key, label: pf.name + (pf.missing ? " (file missing)" : ""), hint: sampleText, group: "In this invitation", render: inFont(pf.url) });
  }
  for (const key of Object.keys(S.project.fonts || {})) { // added a moment ago
    if (!items.some((it) => it.value === key)) items.push({ value: key, label: fontLabel(key), hint: sampleText, group: "In this invitation", render: inFont(fontUrl(key)) });
  }
  for (const bf of S.st.bundled_fonts) {
    if (!used.has(bf.file)) items.push({ value: `bundled:${bf.file}`, label: bf.name, hint: sampleText, group: "More fonts (Gujarati and Latin)", render: inFont(bf.url) });
  }
  const now = items.find((it) => it.value === (currentKey || "")) || items[0];
  const faceFont = (key) => (face) => {
    const url = key && key.startsWith("bundled:") ? `/fonts/${key.slice(8)}` : fontUrl(key);
    face.style.fontFamily = "";
    if (url) ensureFont(url).then((fam) => { if (fam) face.style.fontFamily = `"${fam}", var(--font-ui)`; });
  };
  const btn = pickerButton({
    label: "Font", text: now.label, render: faceFont(currentKey), items, current: currentKey || "", search: true, placeholder: "Find a font",
    className: "pickbtn--font",
    onPick: (value) => {
      faceFont(value)(btn.querySelector(".pickbtn__text"));
      if (value.startsWith("bundled:")) {
        const file = value.slice(8);
        let key = file.replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9]+/g, "-").toLowerCase();
        while (S.project.fonts[key] && S.project.fonts[key] !== file) key += "-2";
        snapshot();
        S.project.fonts = { ...S.project.fonts, [key]: file };
        onPick(key, false);
      } else onPick(value || null, true);
    },
  });
  return btn;
}

const SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 28, 32, 36, 42, 48, 60, 72];
/** The card's own colours, for the colour picker (the page shown, without the boxes). */
const cardColours = () => pictureColours(withToken(`/api/page?page=${S.page}&dpi=40`));

// ---------------------------------------------------------------- render
function render() {
  samples = [];
  positionInputs = null;
  const scrollTop = root.scrollTop;
  // the list of boxes is shown in this panel while no box is selected; it waits in the page meanwhile
  const boxList = document.getElementById("boxList");
  boxList.hidden = true;
  document.getElementById("pageDesign").append(boxList);
  root.replaceChildren();
  const f = selectedField();
  if (!f) {
    renderProject();
    boxList.hidden = false;
  } else renderField(f);
  showSyncError();
  showFieldProblem();
  root.scrollTop = scrollTop;
}

function errorSlot() {
  return h("div", { id: "syncError" });
}
let syncErrorTimer = null;
/** A change the engine cannot use yet. Shown after a short pause, so a half-typed {Column} does
 *  not flash an error; written without the engine's field numbers. */
function showSyncError() {
  clearTimeout(syncErrorTimer);
  const slot = document.getElementById("syncError");
  if (!slot) return;
  if (!S.syncError) {
    slot.replaceChildren();
    return;
  }
  syncErrorTimer = setTimeout(() => {
    if (!S.syncError || !slot.isConnected) return;
    if (document.querySelector(".popover--suggest")) { showSyncError(); return; } // still typing a {Column}
    const plain = (m) => sentence(String(m).replace(/^field #\d+ \([^)]*\)( → [\w ]+)*: /i, ""));
    slot.replaceChildren(h("div", { class: "form-error insp__error", role: "alert" },
      h("strong", { text: "This change can't be used yet. " }), ...S.syncError.map((m) => h("div", { text: plain(m) }))));
  }, 1200);
}
function showFieldProblem() {
  const slot = document.getElementById("fieldProblem");
  if (!slot) return;
  slot.replaceChildren();
  const p = S.guestProblems.find((x) => x.field === S.selected);
  if (p) slot.append(h("p", { class: "form-error", role: "status", text: `For this guest: ${p.message}` }));
}

function renderField(f) {
  const idInput = h("input", { class: "input", value: f.id, "aria-label": "Field name", spellcheck: "false" });
  idInput.addEventListener("change", () => {
    const v = idInput.value.trim();
    const clash = S.project.fields.some((x) => x.id === v && x !== f);
    fieldError(idInput, !v ? "Give the box a name." : clash ? `Another box is already called “${v}”.` : "");
    if (!v || clash) return;
    const old = f.id;
    mutate((p) => { p.fields.find((x) => x.id === old).id = v; }, { parts: ["rail", "topbar"] });
    S.selected = v;
    select(v);
  });
  const shown = h("input", { type: "checkbox", checked: f.enabled !== false });
  shown.addEventListener("change", () => update({ enabled: shown.checked }));

  root.append(
    h("div", { class: "insp__head" },
      h("div", { class: "insp__top" },
        h("button", { type: "button", class: "linkbtn insp__back", html: `${icon("back")}<span>All boxes</span>`, title: "Back to the list of boxes (Esc)", onclick: () => select(null) }),
        h("button", { type: "button", class: "iconbtn iconbtn--quiet iconbtn--small insp__close", "aria-label": "Close the settings", title: "Close the settings", html: icon("close"), onclick: () => root.classList.remove("is-sheet") })),
      h("div", { class: "insp__kind", html: icon(TYPE_ICON[f.type]) }, h("h2", { class: "insp__title", text: TYPE_NAMES[f.type] })),
      h("div", { class: "insp__idrow" }, h("label", { class: "switch" }, shown, "On the cards")),
      h("div", { id: "fieldProblem" })),
    errorSlot(),
  );

  if (f.type === "text") root.append(textWhat(f), textLook(f), textFit(f), whichGuests(f), ifMissing(f), position(f));
  else if (f.type === "image") root.append(picture(f), whichGuests(f), ifMissing(f), position(f));
  else if (f.type === "qr") root.append(qrWhat(f), qrLook(f), whichGuests(f), ifMissing(f), position(f));
  else root.append(coverLook(f), whichGuests(f), position(f));

  const more = fold("more", "More", () => "",
    labeled("Box name in project.yaml", idInput),
    note("Only needed when you edit project.yaml by hand."));
  more.classList.add("insp__more");
  root.append(more);
  root.append(h("div", { class: "insp__foot" },
    h("button", { type: "button", class: "btn", html: `${icon("copy")}Duplicate`, onclick: () => duplicate(f) }),
    h("button", { type: "button", class: "btn btn--danger", html: `${icon("trash")}Delete`, onclick: () => remove(f) })));
}

export function remove(f) {
  mutate((p) => { p.fields = p.fields.filter((x) => x.id !== f.id); }, { parts: ["canvas", "rail", "topbar"] });
  select(null);
}
function duplicate(f) {
  const copy = JSON.parse(JSON.stringify(f));
  const ids = new Set(S.project.fields.map((x) => x.id));
  let n = 2;
  while (ids.has(`${f.id}_${n}`)) n++;
  copy.id = `${f.id}_${n}`;
  const off = round(10 / (UNIT_TO_PT[S.project.units] || 1), S.project.units);
  copy.box = { ...copy.box, x: copy.box.x + off, y: copy.box.y + off };
  mutate((p) => p.fields.push(copy), { parts: ["canvas", "rail", "topbar"] });
  select(copy.id);
}

// ---- text
function textWhat(f) {
  const ta = h("textarea", { class: "textarea", rows: "2", "aria-label": "Text to print", spellcheck: "false" });
  ta.value = f.text;
  bindTyping(ta, (v) => update({ text: v }, { history: false }));
  return section("What to print",
    tokenField(ta, { columns: () => S.st.columns }),
    chips((tok) => insertAt(ta, tok, (v) => update({ text: v }, { history: false }))),
    sample(() => selectedField()?.text || ""));
}

/** Bold, italic, underline and strikethrough: each on or off for the box. Underline and strikethrough
 *  are one or the other (the text engine draws one line at a time). Bold and italic need a font that
 *  has them, and the note under the buttons says when it does not. */
function textStyles(f) {
  const STYLES = [
    ["bold", "B", "Bold", "wa-b"], ["italic", "I", "Italic", "wa-i"],
    ["underline", "U", "Underline", "st-u"], ["strikethrough", "S", "Strikethrough", "wa-s"],
  ];
  const state = Object.fromEntries(STYLES.map(([k]) => [k, Boolean(resolved(f, k))]));
  const hint = h("p", { class: "insp__note", hidden: true });
  const showHint = () => {
    const key = resolved(f, "font");
    const pf = key ? S.st.fonts.find((x) => x.key === key) : null;
    const lacks = [state.bold && pf && !pf.bold ? "bold" : "", state.italic && pf && !pf.italic ? "italic" : ""].filter(Boolean);
    hint.textContent = lacks.length
      ? `${pf.name} has no ${lacks.join(" or ")} letters, so this box stays regular. Choose a font that has them, or put its ${lacks.join(" and ")} file next to it (e.g. …-Bold.ttf).`
      : (state.bold || state.italic) && !key
        ? "The built-in fonts are bold and italic for Latin, Greek and Cyrillic letters, and bold for Gujarati. Names in other scripts stay regular unless you choose a font with a bold file."
        : "";
    hint.hidden = !hint.textContent;
  };
  const group = h("div", { class: "wabar", role: "group", "aria-label": "Text style" });
  const buttons = {};
  for (const [key, face, name, cls] of STYLES) {
    buttons[key] = h("button", {
      type: "button", class: `wabar__btn ${cls}`, text: face, title: name, "aria-label": name, "aria-pressed": String(state[key]),
      onclick: () => {
        state[key] = !state[key];
        const patch = { [key]: state[key] || null };
        const other = key === "underline" ? "strikethrough" : key === "strikethrough" ? "underline" : null;
        if (other && state[key] && state[other]) { state[other] = false; patch[other] = null; }
        for (const [k] of STYLES) buttons[k].setAttribute("aria-pressed", String(state[k]));
        update(patch);
        showHint();
      },
    });
    group.append(buttons[key]);
  }
  showHint();
  return h("div", { class: "field" }, group, hint);
}

function textLook(f) {
  const d = S.project.defaults || {};
  const font = fontSelect(f.font, fontLabel(d.font), (key) => {
    update({ font: key }, { history: false, parts: ["canvas", "rail", "topbar", "inspector"] });
  });
  return section("Look",
    labeled("Font", font),
    labeled("Size", stepper(f.size, { placeholder: resolved({ style: f.style }, "size"), unit: "pt", min: 1, max: 400, presets: SIZES, label: "Size in points", onValue: (v) => update({ size: v }) })),
    labeled("Colour", colourPicker(f.color, (v) => update({ color: v }), { label: "Colour", fallback: resolved({ style: f.style }, "color"), cardColours })),
    labeled("Style", textStyles(f)),
    h("div", { class: "grid2" },
      labeled("Across", seg([
        { value: "left", icon: "alignLeft", title: "Left" }, { value: "center", icon: "alignCenter", title: "Centre" },
        { value: "right", icon: "alignRight", title: "Right" }], resolved(f, "align"), (v) => update({ align: v }), "Horizontal alignment")),
      labeled("Up and down", seg([
        { value: "top", icon: "vTop", title: "Top" }, { value: "middle", icon: "vMiddle", title: "Middle" },
        { value: "bottom", icon: "vBottom", title: "Bottom" }], resolved(f, "valign"), (v) => update({ valign: v }), "Vertical alignment"))),
    labeled("Turn", seg([0, 90, 180, 270].map((r) => ({ value: r, label: `${r}°`, title: `Turn ${r}°` })), resolved(f, "rotate"), (v) => update({ rotate: v }), "Turn")),
  );
}

function textFit(f) {
  const mode = resolved(f, "if_too_long");
  const minRow = labeled("Smallest size", stepper(f.min_size, {
    placeholder: Math.round((resolved(f, "size") || 12) / 2), unit: "pt", min: 1, max: 400, label: "Smallest size", onValue: (v) => update({ min_size: v }),
  }));
  minRow.hidden = mode !== "shrink";
  const radios = optionCards(`toolong-${f.id}`, [
    { value: "error", title: "Show it as a problem", desc: "You make the box bigger or the text smaller yourself." },
    { value: "shrink", title: "Make the text smaller until it fits", desc: "Only for the guests whose text is too long, down to the smallest size." },
  ], mode, (v) => { minRow.hidden = v !== "shrink"; update({ if_too_long: v }); }, "When the text is too long");
  const wrap = h("input", { type: "checkbox", checked: Boolean(resolved(f, "wrap")) });
  const lh = labeled("Line spacing", stepper(f.line_height, {
    placeholder: 1.2, min: 0.5, max: 3, step: 0.1, label: "Line spacing", onValue: (v) => update({ line_height: v }),
  }));
  lh.hidden = !wrap.checked;
  wrap.addEventListener("change", () => { lh.hidden = !wrap.checked; update({ wrap: wrap.checked }); });
  return fold("toolong", "When the text is too long", null, radios, minRow, h("label", { class: "check" }, wrap, "Allow more than one line"), lh);
}

// ---- who gets this field
function whichGuests(f) {
  const parsed = parseRule(f.show_if);
  if (parsed === "complex") {
    return fold("who", "Which guests get it", () => "A rule written by hand",
      note("This box uses a rule written by hand in project.yaml, which the editor keeps as it is."),
      h("button", { type: "button", class: "btn", text: "Remove the rule (print for every guest)", onclick: () => update({ show_if: null }, { parts: ["canvas", "rail", "topbar", "inspector"] }) }));
  }
  const cols = S.st.columns;
  const rule = parsed || { mode: "all", rows: [{ column: cols[0] || "", op: "is", values: [] }], ignoreCase: false };
  const builder = cols.length ? ruleBuilder({
    rule, columns: cols, guests: S.st.rows.map((r) => r.values), what: "box",
    onChange: (cond) => update({ show_if: cond }),
  }) : h("div");
  builder.hidden = !parsed;
  const radios = optionCards(`who-${f.id}`, [
    { value: "all", title: "Every guest" },
    { value: "some", title: "Only some guests", desc: cols.length ? "Those whose guest list says something you choose." : "Add a guest list first.", disabled: !cols.length },
  ], parsed ? "some" : "all", (v) => {
    builder.hidden = v === "all";
    update({ show_if: v === "all" ? null : ruleToCondition(rule) });
  }, "Which guests get it");
  return fold("who", "Which guests get it", null, radios, builder);
}

function ifMissing(f) {
  const cards = optionCards(`empty-${f.id}`, [
    { value: "skip", title: "Leave this box off that guest's card", desc: "Nothing is printed for it; the rest of the card is made as usual. This is the default." },
    { value: "error", title: "Show it as a problem", desc: "That guest's card waits until the value is filled in." },
    { value: "keep", title: "Print the rest anyway", desc: "The box is printed without the missing part." },
  ], f.if_empty || resolved(null, "if_empty"), (v) => update({ if_empty: v }), "When a guest's value is blank");
  return fold("blank", "When a guest's value is blank", null, cards);
}

// ---- position
function position(f) {
  const units = S.project.units;
  const n = pageCount();
  const pages = n > 1 ? pageTicks(f.pages === "all" ? "all" : fieldPages(f).map((i) => i + 1), {
    count: n, label: "Pages this box is on", thumb: (i) => withToken(`/api/page?page=${i}&dpi=18`),
    onValue: (v) => {
      update({ pages: v }, { parts: ["canvas", "rail", "topbar"] });
      const on = fieldPages({ pages: v });
      if (!on.includes(S.page) && on.length) { S.page = on[0]; emit("page", "rail"); }
    },
  }) : null;

  const mk = (key, label) => numberInput(f.box[key], {
    unit: units, label: `${label} in ${units}`, min: key === "width" || key === "height" ? 0.1 : undefined,
    onValue: (v) => { if (v !== null) update({ box: { ...selectedField().box, [key]: v } }); },
  });
  positionInputs = { x: mk("x", "From the left"), y: mk("y", "From the top"), width: mk("width", "Width"), height: mk("height", "Height") };
  const where = () => {
    const now = selectedField();
    if (!now || n < 2) return "Exact place and size";
    const on = fieldPages(now).map((i) => i + 1);
    return on.length === n ? "On every page" : `On page ${on.join(", ")}`;
  };
  return fold("position", "Position", where,
    pages ? h("div", { class: "field" }, h("span", { class: "field__label", text: "On page" }), pages) : null,
    h("div", { class: "grid2" },
      labeled("From the left", positionInputs.x), labeled("From the top", positionInputs.y),
      labeled("Width", positionInputs.width), labeled("Height", positionInputs.height)),
    note(`Measured in ${units} from the top-left corner of the page. Drag the box or use the arrow keys (Shift for bigger steps).`));
}
function syncPosition() {
  const f = selectedField();
  if (!f || !positionInputs) return;
  for (const [key, wrap] of Object.entries(positionInputs)) {
    const input = wrap.querySelector("input");
    if (document.activeElement !== input) input.value = fmt(f.box[key]);
  }
}

// ---- picture
function picture(f) {
  const perGuest = /\{[^{}]+\}/.test(f.source || "");
  const current = h("div", { class: "sample", text: f.source ? f.source : "No picture chosen yet" });
  const choose = h("button", {
    type: "button", class: "btn", html: `${icon("upload")}Choose picture…`, onclick: async () => {
      const path = await pickUpload("image");
      if (path) { update({ source: path }); current.textContent = path; }
    },
  });
  const pattern = h("input", { class: "input", value: f.source || "", spellcheck: "false", "aria-label": "Picture file for each guest", placeholder: "photos/{Photo}.jpg" });
  bindTyping(pattern, (v) => update({ source: v }, { history: false }));
  const per = h("input", { type: "checkbox", checked: perGuest });
  const perBox = h("div", { class: "field" }, tokenField(pattern, { columns: () => S.st.columns }), chips((tok) => insertAt(pattern, tok, (v) => update({ source: v }, { history: false }))),
    note("The file name can use the guest's columns. Paths are relative to the project folder."));
  perBox.hidden = !perGuest;
  choose.hidden = perGuest;
  per.addEventListener("change", () => { perBox.hidden = !per.checked; choose.hidden = per.checked; });
  return h("div", {},
    section("Picture", current, choose, h("label", { class: "check" }, per, "Use a different picture for each guest"), perBox),
    section("Fit",
      seg([{ value: "contain", label: "Keep its shape" }, { value: "stretch", label: "Fill the box" }], f.fit || "contain", (v) => update({ fit: v }), "Fit"),
      labeled("Turn", seg([0, 90, 180, 270].map((r) => ({ value: r, label: `${r}°` })), f.rotate || 0, (v) => update({ rotate: v }), "Turn"))));
}

// ---- QR code
function qrWhat(f) {
  const ta = h("textarea", { class: "textarea", rows: "2", "aria-label": "Link or text for the QR code", spellcheck: "false" });
  ta.value = f.data;
  bindTyping(ta, (v) => update({ data: v }, { history: false }));
  const rsvp = h("button", {
    type: "button", class: "btn", text: "Make an RSVP link…", title: "A Google Form link with each guest's name filled in",
    onclick: () => openRsvp((link) => { ta.value = link; update({ data: link }); }),
  });
  return section("Link or text in the code", tokenField(ta, { columns: () => S.st.columns }),
    chips((tok) => insertAt(ta, tok, (v) => update({ data: v }, { history: false }))),
    sample(() => selectedField()?.data || ""),
    h("div", { class: "row" }, rsvp),
    note("Inside a link, write {Column|url} so names with spaces or Gujarati letters work."));
}
function qrLook(f) {
  return section("Look",
    labeled("Colour", colourPicker(f.color || "#000000", (v) => update({ color: v || "#000000" }), { label: "Colour", cardColours })),
    labeled("Background", colourPicker(f.background || null, (v) => update({ background: v }), { label: "Background", none: "See-through (no background)", cardColours })),
    labeled("Turn", seg([0, 90, 180, 270].map((r) => ({ value: r, label: `${r}°` })), f.rotate || 0, (v) => update({ rotate: v }), "Turn")));
}

// ---- cover box
function coverLook(f) {
  const units = S.project.units;
  const fill = colourPicker(f.fill === null ? null : (f.fill || "#FFFFFF"), (v) => {
    // with no fill and no border the box would be invisible: give it a thin border
    update({ fill: v, ...(v === null && !f.border_width ? { border_color: "#000000", border_width: 1 } : {}) },
      { parts: ["canvas", "rail", "topbar", ...(v === null && !f.border_width ? ["inspector"] : [])] });
  }, { label: "Fill", none: "No fill (outline only)", cardColours });
  const opacity = h("input", { type: "range", min: "0", max: "100", step: "5", value: String(Math.round((f.opacity ?? 1) * 100)), "aria-label": "See-through amount" });
  const pct = h("input", { class: "input input--num opacity__num", inputmode: "numeric", value: opacity.value, "aria-label": "Opacity in percent" });
  opacity.addEventListener("input", () => { pct.value = opacity.value; });
  opacity.addEventListener("change", () => update({ opacity: Number(opacity.value) / 100 }));
  pct.addEventListener("change", () => {
    const v = Math.max(0, Math.min(100, Math.round(Number(pct.value))));
    if (Number.isNaN(v)) { pct.value = opacity.value; return; }
    pct.value = opacity.value = String(v);
    update({ opacity: v / 100 });
  });
  return section("Look",
    note("Use the card's background colour to hide something printed on the card, then place text on top."),
    labeled("Fill", fill),
    labeled("Border colour", colourPicker(f.border_color || null, (v) => update({ border_color: v }), { label: "Border colour", none: "No border", cardColours })),
    h("div", { class: "grid2" },
      labeled("Border width", stepper(f.border_width || 0, { unit: units, min: 0, step: 0.5, label: "Border width", onValue: (v) => update({ border_width: v || 0 }) })),
      labeled("Round corners", stepper(f.corner_radius || 0, { unit: units, min: 0, step: 0.5, label: "Corner radius", onValue: (v) => update({ corner_radius: v || 0 }) }))),
    h("div", { class: "field" }, h("span", { class: "field__label", text: "How solid (100% hides what is under it)" }),
      h("div", { class: "opacity" }, opacity, pct, h("span", { class: "muted", text: "%" }))));
}

// ---------------------------------------------------------------- project settings (nothing selected)
function renderProject() {
  const p = S.project;
  root.append(
    h("div", { class: "insp__head" },
      h("div", { class: "insp__kind", html: icon("card") }, h("h2", { class: "insp__title", text: S.st.name })),
      note("Settings for every card. Select a box on the card to change it.")),
    errorSlot(),
    document.getElementById("boxList"),
    guestListSection(p), cardSection(p), defaultsSection(p), templateSection(), unitsSection(p),
    note("File names are on the Review & make page; the WhatsApp number and message on the Send page."));
}

function templateSection() {
  return section("Reuse this design",
    note("Save the card, its boxes, fonts and pictures as a template, to start new invitations from or to give to someone. Guests are never included."),
    h("button", { type: "button", class: "btn", text: "Save as a template…", onclick: saveDialog }));
}

/** The WhatsApp number column, country code, message and login: shown on the Send page. */
export function whatsappSettings() {
  pageSamples = [];
  const sec = whatsappSection(S.project, pageSamples);
  sec.classList.add("insp__section--page");
  return sec;
}

function whatsappSection(p, into = samples) {
  const w = p.whatsapp || {};
  const setW = (patch, opts) => updateProject((q) => {
    q.whatsapp = { phone: "{Phone}", country_code: "91", message: "", ...(q.whatsapp || {}), ...patch };
  }, opts);

  const cols = S.st.columns;
  const current = (w.phone || "{Phone}").match(/^\{([^{}]+)\}$/);
  const column = choiceButton({
    label: "Column with the phone numbers", value: current && cols.includes(current[1]) ? current[1] : "",
    options: [{ value: "", label: "Choose…" }, ...cols.map((c) => ({ value: c, label: c }))],
  });
  column.addEventListener("change", () => { if (column.value) setW({ phone: `{${column.value}}` }); });

  const code = countryPicker(w.country_code || "91", (v) => setW({ country_code: v }));

  const message = h("textarea", { class: "textarea", rows: "3", "aria-label": "Message sent with each card", placeholder: "e.g. Jai Shree Krishna {Full Name}, please join us…" });
  message.value = w.message || "";
  bindTyping(message, (v) => setW({ message: v }, { history: false }));

  const forgotten = h("p", { class: "insp__note", role: "status", hidden: true });
  const forget = h("button", {
    type: "button", class: "btn", text: "Forget the WhatsApp login", title: "The login saved on this computer", onclick: async () => {
      forgotten.hidden = false;
      try {
        const r = await api.post("/api/whatsapp/forget");
        forgotten.textContent = r.forgotten ? "Done. Next time you will scan the QR code again." : "There was no saved login.";
      } catch (e) {
        forgotten.textContent = e.errors ? e.errors.join(" ") : String(e);
      }
    },
  });

  const sendAs = optionCards("send-as", [
    { value: "pdf", title: "The PDF", desc: "A file the guest opens. Best for printing, and for links in the card." },
    { value: "picture", title: "A picture", desc: "Shown right in the chat, no file to open. One picture for each page of the card." },
  ], w.send_as || "pdf", (v) => setW({ send_as: v }), "Send the card as");

  const sec = section("Sending on WhatsApp",
    note("InviteKit shows each guest's chat in WhatsApp Web. When you press Send, their card goes with this message."),
    h("div", { class: "grid2" }, labeled("Phone numbers are in", column), labeled("Country code", code)),
    note("Numbers without a country code get this one (91 is India). Write +44… for other countries."),
    labeled("Send the card as", sendAs),
    labeled("Message with the card", h("div", { class: "wamsg" },
      styleBar(message, (v) => setW({ message: v }, { history: false })),
      tokenField(message, { columns: () => S.st.columns }))),
    chips((tok) => insertAt(message, tok, (v) => setW({ message: v }, { history: false }))),
    sample(() => S.project.whatsapp?.message || "", into, { whatsapp: true }),
    h("div", { class: "row" }, h("button", {
      type: "button", class: "btn", text: "Add an RSVP link…", title: "A Google Form link with each guest's name filled in",
      onclick: () => openRsvp((link) => {
        message.value = `${message.value.replace(/\s+$/, "")}${message.value.trim() ? "\n" : ""}${link}`;
        setW({ message: message.value });
      }),
    })),
    forget, forgotten);
  sec.id = "whatsappSettings";
  return sec;
}

// the country code for numbers written without one: a searchable list, or any code typed in
const COUNTRIES = [
  ["91", "India"], ["44", "United Kingdom"], ["1", "United States, Canada"], ["971", "United Arab Emirates"],
  ["61", "Australia"], ["64", "New Zealand"], ["65", "Singapore"], ["60", "Malaysia"], ["254", "Kenya"],
  ["255", "Tanzania"], ["256", "Uganda"], ["27", "South Africa"], ["974", "Qatar"], ["966", "Saudi Arabia"],
  ["968", "Oman"], ["965", "Kuwait"], ["973", "Bahrain"], ["977", "Nepal"], ["880", "Bangladesh"], ["94", "Sri Lanka"],
  ["49", "Germany"], ["33", "France"], ["31", "Netherlands"], ["39", "Italy"], ["353", "Ireland"],
];
function countryPicker(current, onPick) {
  const name = (c) => { const k = COUNTRIES.find(([v]) => v === c); return k ? `+${c} ${k[1]}` : `+${c}`; };
  const face = h("span", { class: "pickbtn__text", text: name(current) });
  const btn = h("button", { type: "button", class: "pickbtn", "aria-haspopup": "listbox", "aria-label": `Country code: ${name(current)}` },
    face, h("span", { class: "pickbtn__caret", html: icon("down") }));
  btn.addEventListener("click", () => listPicker(btn, {
    items: COUNTRIES.map(([v, n]) => ({ value: v, label: `+${v} ${n}` })), current, label: "Country code", search: true,
    placeholder: "Find a country, or type a code", empty: "Type the code, e.g. 852",
    allowNew: (t) => (/^\+?\d{1,4}$/.test(t) ? `Use +${t.replace("+", "")}` : null),
    onPick: (v) => {
      current = String(v).replace(/\D/g, "");
      face.textContent = name(current);
      btn.setAttribute("aria-label", `Country code: ${name(current)}`);
      onPick(current);
    },
  }));
  return btn;
}

/** The Excel file's sheets, to choose from; nothing for a CSV file (it has one). */
function sheetPicker(data) {
  const slot = h("div", { class: "field", hidden: true }, h("span", { class: "field__label", text: "Sheet" }));
  api.get("/api/guests/sheets").then(({ sheets }) => {
    if (!sheets.length) return;
    const now = typeof data.sheet === "number" ? sheets[data.sheet - 1] : data.sheet;
    slot.append(pickerButton({
      label: "Sheet", text: now || sheets[0], current: now || sheets[0], items: sheets.map((s) => ({ value: s, label: s })), search: sheets.length > 8,
      onPick: (v) => updateProject((q) => { q.data = { ...q.data, sheet: v }; }, { parts: ["canvas", "rail", "topbar", "inspector"] }),
    }));
    slot.hidden = false;
  }).catch(() => {});
  return slot;
}

function guestListSection(p) {
  const kids = [];
  if (S.st.data_error) kids.push(h("p", { class: "form-error", text: S.st.data_error }));
  if (p.data) {
    kids.push(h("dl", { class: "facts" },
      h("dt", { text: "File" }), h("dd", { text: p.data.file }),
      h("dt", { text: "Guests" }), h("dd", { text: String(S.st.rows.length) }),
      h("dt", { text: "Columns" }), h("dd", { text: S.st.columns.join(", ") || "none" })));
    kids.push(h("div", { class: "grid2" },
      sheetPicker(p.data),
      labeled("Names are in row", numberInput(p.data.header_row ?? 1, { min: 1, step: "1", label: "Header row", onValue: (v) => updateProject((q) => { q.data = { ...q.data, header_row: v || 1 }; }) }))));
  } else {
    kids.push(note("No guest list yet. Without one, a single PDF is made. Make one here from your phone's contacts, or use an Excel or CSV file you already have."));
  }
  kids.push(h("div", { class: "row" },
    h("button", { type: "button", class: "btn", text: p.data ? "Edit the guest list" : "Make a guest list", onclick: () => goStep("guests") }),
    h("button", {
      type: "button", class: "btn", html: `${icon("upload")}${p.data ? "Use a different file…" : "Use an Excel or CSV file…"}`,
      onclick: async () => {
        const path = await pickUpload("data");
        if (path) updateProject((q) => { q.data = { ...(q.data || {}), file: path, sheet: 1, header_row: 1 }; }, { parts: ["canvas", "rail", "topbar", "inspector"] });
      },
    })));
  return section("Guest list", ...kids);
}

function cardSection(p) {
  return section("Card",
    h("dl", { class: "facts" }, h("dt", { text: "File" }), h("dd", { text: p.template }), h("dt", { text: "Pages" }), h("dd", { text: String(pageCount()) })),
    h("button", {
      type: "button", class: "btn", html: `${icon("upload")}Replace the card…`, onclick: async () => {
        const path = await pickUpload("template");
        if (path) updateProject((q) => { q.template = path; }, { parts: ["all"] });
      },
    }),
    note("Boxes stay where they are, so use a card with the same layout."));
}

function defaultsSection(p) {
  const d = p.defaults || {};
  const setD = (patch) => updateProject((q) => { q.defaults = { ...(q.defaults || {}), ...patch }; });
  const font = fontSelect(d.font, null, (key) => {
    updateProject((q) => { q.defaults = { ...(q.defaults || {}), font: key }; }, { history: false, parts: ["canvas", "rail", "topbar", "inspector"] });
  });
  return section("Text on every card",
    note("Text boxes use these unless you change them in the box itself."),
    labeled("Font", font),
    labeled("Size", stepper(d.size, { placeholder: 12, unit: "pt", min: 1, max: 400, presets: SIZES, label: "Default size", onValue: (v) => setD({ size: v }) })),
    labeled("Colour", colourPicker(d.color || "#000000", (v) => setD({ color: v || "#000000" }), { label: "Colour", cardColours })));
}

/** File names and print/zip extras: shown on the Review & make page. */
export function outputSettings() {
  pageSamples = [];
  const sec = outputSection(S.project, pageSamples);
  sec.classList.add("insp__section--page");
  return sec;
}

function outputSection(p, into = samples) {
  const o = p.output || {};
  const setO = (patch, opts) => updateProject((q) => { q.output = { ...(q.output || {}), ...patch }; }, opts);
  const name = h("input", { class: "input", value: o.filename || "{_n}.pdf", spellcheck: "false", "aria-label": "File name for each card" });
  bindTyping(name, (v) => setO({ filename: v }, { history: false }));
  const toggle = (label, checked, on) => {
    const c = h("input", { type: "checkbox", checked });
    c.addEventListener("change", () => on(c.checked));
    return h("label", { class: "check" }, c, label);
  };
  const sec = section("Saving the PDFs",
    labeled("File name for each card", tokenField(name, { columns: () => S.st.columns })),
    chips((tok) => insertAt(name, tok, (v) => setO({ filename: v }, { history: false }))),
    sample(() => S.project.output?.filename || "", into),
    toggle("Also make one PDF with every card (for printing)", Boolean(o.combined), (v) => setO({ combined: v ? "all-invitations.pdf" : null })),
    toggle("Also put all the PDFs in a zip file", Boolean(o.zip), (v) => setO({ zip: v ? "invitations.zip" : null, per_row: true })),
    toggle("Smaller files for WhatsApp and email", Boolean(o.compress_images), (v) => setO({ compress_images: v ? { dpi: 150, quality: 80 } : null })),
    toggle("Also save each card as a picture (JPG), in a pictures folder", Boolean(o.pictures), (v) => setO({ pictures: v })));
  sec.id = "outputSettings";
  return sec;
}

function unitsSection(p) {
  const sel = choiceButton({
    label: "Measurements", value: p.units || "pt",
    options: [["mm", "Millimetres"], ["cm", "Centimetres"], ["in", "Inches"], ["pt", "Points (1/72 inch)"]].map(([v, t]) => ({ value: v, label: t })),
  });
  sel.addEventListener("change", () => {
    const from = UNIT_TO_PT[S.project.units] || 1;
    const to = UNIT_TO_PT[sel.value];
    const k = from / to;
    updateProject((q) => {
      q.units = sel.value;
      for (const f of q.fields) {
        f.box = { x: round(f.box.x * k, sel.value), y: round(f.box.y * k, sel.value), width: round(f.box.width * k, sel.value), height: round(f.box.height * k, sel.value) };
        if (f.type === "rect") { f.border_width = round((f.border_width || 0) * k, sel.value); f.corner_radius = round((f.corner_radius || 0) * k, sel.value); }
      }
    }, { parts: ["all"] });
  });
  return section("Measurements", labeled("Positions are in", sel), note("Changing this converts every box, so nothing moves."));
}
