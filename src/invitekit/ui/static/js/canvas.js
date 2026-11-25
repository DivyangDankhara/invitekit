// The mat: the card page, the live "ink" layer from the engine, draggable boxes, rulers,
// zoom and the guest switcher.

import { api, withToken } from "./api.js";
import {
  S, currentRow, emit, fieldPages, fieldsOnPage, guestLabel, longestRowIndex, mutate, nameColumn,
  on, scheduleSync, snapshot, u2pt, uniqueId,
} from "./store.js";
import { listPicker } from "./controls.js";
import { debounce, fieldLabel, h, icon, round, TYPE_NAMES } from "./util.js";

const $ = (id) => document.getElementById(id);
let scale = 1; // CSS px per pt
let overlaySeq = 0;
let drag = null;
let onCreated = () => {};
let decorate = () => {}; // adds the quick toolbar to the selected box (js/design.js)

const DEFAULT_SIZE_PT = { text: [220, 32], image: [80, 80], qr: [72, 72], rect: [120, 32] };

export function initCanvas({ afterCreate, decorateSelected = null }) {
  onCreated = afterCreate;
  if (decorateSelected) decorate = decorateSelected;
  $("btnHome").innerHTML = icon("back");
  $("guestPrev").innerHTML = icon("prev");
  $("guestNext").innerHTML = icon("next");
  $("zoomIn").innerHTML = icon("plus");
  $("zoomOut").innerHTML = icon("minus");

  $("guestPrev").addEventListener("click", () => stepGuest(-1));
  $("guestNext").addEventListener("click", () => stepGuest(1));
  // find a guest by name: a searchable list, not a dropdown of hundreds
  $("guestCount").addEventListener("click", () => {
    const rows = S.st.rows;
    if (!S.project.data || !rows.length) return;
    listPicker($("guestCount"), {
      items: rows.map((r, i) => ({ value: i, label: guestLabel(r), hint: `Guest ${i + 1}, row ${r.number}` })),
      current: S.rowIdx, label: "Show the card for", search: true, placeholder: "Find a guest",
      onPick: (i) => setGuest(Number(i)),
    });
  });
  $("guestLongest").addEventListener("click", () => setGuest(longestRowIndex()));
  $("zoomIn").addEventListener("click", () => setZoom(S.zoom * 1.25));
  $("zoomOut").addEventListener("click", () => setZoom(S.zoom / 1.25));
  $("zoomFit").addEventListener("click", () => listPicker($("zoomFit"), {
    items: [{ value: "fit", label: "Fit the page" }, ...[50, 75, 100, 150, 200].map((p) => ({ value: p, label: `${p}%`, hint: p === 100 ? "real size" : "" }))],
    current: S.zoom === 1 ? "fit" : null, label: "Zoom", search: false,
    onPick: (v) => setZoom(v === "fit" ? 1 : (v / 100) * (96 / 72) / fitScale()), // 100% is the card's real size on screen
  }));
  $("matScroll").addEventListener("scroll", drawRulers, { passive: true });
  $("sheet").addEventListener("pointerdown", sheetPointerDown);
  $("boxes").addEventListener("pointerdown", boxPointerDown);
  new ResizeObserver(() => S.st && layout()).observe($("matScroll"));

  on((parts) => {
    if (!S.st) return;
    if (parts.has("page") || parts.has("all")) layout();
    else if (parts.has("canvas")) renderBoxes();
    if (parts.has("canvas") || parts.has("page") || parts.has("all")) drawRulers();
    if (parts.has("overlay") || parts.has("page") || parts.has("all") || parts.has("guest")) refreshOverlay();
    if (parts.has("guest") || parts.has("all")) renderGuest();
  });
}

// ---------------------------------------------------------------- geometry
function pagePt() {
  return S.st.pages[S.page] || { width: 595, height: 842 };
}
function fitScale() {
  const scroller = $("matScroll");
  const { width, height } = pagePt();
  const availW = scroller.clientWidth - 2 * 40;
  const availH = scroller.clientHeight - 44 - 120;
  return Math.max(0.1, Math.min(availW / width, availH / height));
}
function boxPt(f) {
  const k = u2pt();
  const b = f.box;
  return { x: b.x * k, y: b.y * k, w: b.width * k, h: b.height * k };
}

export function setZoom(z) {
  S.zoom = Math.min(6, Math.max(0.25, z));
  layout();
}

function layout() {
  const { width, height } = pagePt();
  scale = fitScale() * S.zoom;
  const sheet = $("sheet");
  sheet.style.width = `${width * scale}px`;
  sheet.style.height = `${height * scale}px`;
  $("zoomFit").textContent = `${Math.round((scale / (96 / 72)) * 100)}%`;
  $("zoomFit").title = "Fit the page";
  const dpr = window.devicePixelRatio || 1;
  const dpi = Math.min(288, Math.max(36, Math.ceil((scale * dpr * 72) / 24) * 24));
  const src = withToken(`/api/page?page=${S.page}&dpi=${dpi}`);
  if ($("sheetBg").dataset.src !== src) {
    $("sheetBg").dataset.src = src;
    $("sheetBg").src = src;
  }
  $("rulerUnit").textContent = S.project.units;
  renderBoxes();
  drawRulers();
  refreshOverlay();
}

// ---------------------------------------------------------------- the engine's rendering of this guest
const fetchOverlay = debounce(async () => {
  const seq = ++overlaySeq;
  const dpr = window.devicePixelRatio || 1;
  const dpi = Math.min(288, Math.max(36, Math.ceil((scale * dpr * 72) / 24) * 24));
  const row = currentRow();
  try {
    const res = await api.post("/api/overlay", { page: S.page, row: row ? row.number : null, dpi });
    if (seq !== overlaySeq) return;
    $("sheetInk").src = `data:image/png;base64,${res.png}`;
    S.guestProblems = res.problems;
    renderBoxes();
    emit("problems");
  } catch {
    /* the sync banner already explains what is wrong */
  }
}, 60);

export function refreshOverlay() {
  if (S.st) fetchOverlay();
}

// ---------------------------------------------------------------- boxes
function problemFor(id) {
  return S.guestProblems.find((p) => p.field === id && (p.page == null || p.page === S.page + 1));
}

export function renderBoxes() {
  const layer = $("boxes");
  layer.replaceChildren();
  // the phone's "Box settings" button and sheet follow the selection, however it changed
  // (another invitation opened, an undo that removed the box)
  $("matSettings").hidden = !S.selected;
  if (!S.selected) $("inspector").classList.remove("is-sheet");
  layer.style.pointerEvents = S.drawMode ? "none" : "";
  $("main").classList.toggle("is-drawing", Boolean(S.drawMode));
  for (const f of fieldsOnPage(S.page)) {
    const b = boxPt(f);
    const selected = f.id === S.selected;
    const problem = problemFor(f.id);
    const el = h("div", {
      class: `box${selected ? " is-selected" : ""}${f.enabled === false ? " is-off" : ""}${problem ? " has-problem" : ""}`,
      tabindex: "0",
      role: "button",
      "aria-label": `${TYPE_NAMES[f.type]}: ${fieldLabel(f)}${problem ? `. ${problem.message}` : ""}`,
      title: problem ? problem.message : "",
      dataset: { id: f.id },
    });
    Object.assign(el.style, { left: `${b.x * scale}px`, top: `${b.y * scale}px`, width: `${b.w * scale}px`, height: `${b.h * scale}px` });
    el.addEventListener("focus", () => {
      if (S.selected !== f.id) select(f.id);
    });
    if (selected || problem) el.append(h("span", { class: "box__tag", text: problem && !selected ? "Needs attention" : fieldLabel(f) }));
    if (problem && !selected) el.append(h("span", { class: "box__flag", text: "!" }));
    if (selected) for (const k of ["nw", "n", "ne", "e", "se", "s", "sw", "w"]) el.append(h("span", { class: "handle", dataset: { h: k } }));
    if (selected) decorate(el, f);
    layer.append(el);
  }
}

export function select(id) {
  S.selected = id;
  renderBoxes(); // also shows or hides the phone's "Box settings" button
  drawRulers();
  emit("rail", "inspector");
}

function toUnits(px) {
  return px / scale / u2pt();
}

function boxPointerDown(e) {
  const boxEl = e.target.closest(".box");
  if (!boxEl || e.button !== 0) return;
  e.stopPropagation();
  const id = boxEl.dataset.id;
  if (S.selected !== id) select(id);
  const f = S.project.fields.find((x) => x.id === id);
  const handle = e.target.closest(".handle");
  drag = { id, handle: handle ? handle.dataset.h : null, x0: e.clientX, y0: e.clientY, start: { ...f.box }, moved: false };
  const target = $("boxes").querySelector(`.box[data-id="${CSS.escape(id)}"]`) || boxEl;
  target.setPointerCapture(e.pointerId);
  target.addEventListener("pointermove", dragMove);
  target.addEventListener("pointerup", dragEnd, { once: true });
  target.addEventListener("pointercancel", dragEnd, { once: true });
}

function dragMove(e) {
  if (!drag) return;
  const dxPx = e.clientX - drag.x0;
  const dyPx = e.clientY - drag.y0;
  if (!drag.moved && Math.abs(dxPx) < 3 && Math.abs(dyPx) < 3) return;
  if (!drag.moved) {
    snapshot();
    drag.moved = true;
  }
  const f = S.project.fields.find((x) => x.id === drag.id);
  const units = S.project.units;
  const dx = toUnits(dxPx);
  const dy = toUnits(dyPx);
  const s = drag.start;
  const min = 2 / u2pt();
  const b = { ...s };
  const hd = drag.handle;
  if (!hd) {
    b.x = s.x + dx;
    b.y = s.y + dy;
  } else {
    if (hd.includes("w")) { b.x = Math.min(s.x + dx, s.x + s.width - min); b.width = s.width - (b.x - s.x); }
    if (hd.includes("e")) b.width = Math.max(min, s.width + dx);
    if (hd.includes("n")) { b.y = Math.min(s.y + dy, s.y + s.height - min); b.height = s.height - (b.y - s.y); }
    if (hd.includes("s")) b.height = Math.max(min, s.height + dy);
  }
  f.box = { x: round(b.x, units), y: round(b.y, units), width: round(b.width, units), height: round(b.height, units) };
  S.dirty = true;
  // move the element in place (re-creating it would drop pointer capture)
  const el = $("boxes").querySelector(`.box[data-id="${CSS.escape(drag.id)}"]`);
  const bp = boxPt(f);
  Object.assign(el.style, { left: `${bp.x * scale}px`, top: `${bp.y * scale}px`, width: `${bp.w * scale}px`, height: `${bp.h * scale}px` });
  drawRulers();
  emit("position");
}

function dragEnd(e) {
  e.currentTarget.removeEventListener("pointermove", dragMove);
  const moved = drag && drag.moved;
  drag = null;
  if (moved) {
    renderBoxes();
    emit("rail", "topbar");
    scheduleSync();
  }
}

/** Arrow keys move the selected box by one unit (ten with Shift). */
export function nudge(dx, dy) {
  const f = S.project.fields.find((x) => x.id === S.selected);
  if (!f) return;
  mutate((p) => {
    const t = p.fields.find((x) => x.id === f.id);
    t.box = { ...t.box, x: round(t.box.x + dx, p.units), y: round(t.box.y + dy, p.units) };
  }, { parts: ["canvas", "topbar", "position"] });
}

// ---------------------------------------------------------------- drawing a new field
export function startDrawing(type) {
  S.drawMode = type;
  const hint = $("hint");
  const first = type === "text" && !S.project.fields.length;
  hint.innerHTML = first
    ? `Drag on the card where ${nameColumn() ? "the guest's name" : "your text"} goes, or click there for a standard size.`
    : `Drag on the card where the ${TYPE_NAMES[type].toLowerCase()} should go, or click for a standard size. <kbd>Esc</kbd> cancels.`;
  hint.classList.toggle("hint--first", first);
  hint.hidden = false;
  renderBoxes();
  emit("rail");
}
export function stopDrawing() {
  S.drawMode = null;
  $("hint").hidden = true;
  $("sheet").querySelector(".drawing")?.remove();
  renderBoxes();
  emit("rail");
}

function sheetPointerDown(e) {
  if (e.button !== 0) return;
  if (!S.drawMode) {
    if (e.target.closest(".box")) return;
    if (S.selected) select(null);
    return;
  }
  const sheet = $("sheet");
  const r = sheet.getBoundingClientRect();
  const x0 = e.clientX - r.left;
  const y0 = e.clientY - r.top;
  const ghost = h("div", { class: "drawing" });
  sheet.append(ghost);
  const move = (ev) => {
    const x1 = ev.clientX - r.left;
    const y1 = ev.clientY - r.top;
    Object.assign(ghost.style, { left: `${Math.min(x0, x1)}px`, top: `${Math.min(y0, y1)}px`, width: `${Math.abs(x1 - x0)}px`, height: `${Math.abs(y1 - y0)}px` });
  };
  const up = (ev) => {
    sheet.removeEventListener("pointermove", move);
    ghost.remove();
    const x1 = ev.clientX - r.left;
    const y1 = ev.clientY - r.top;
    const type = S.drawMode;
    const k = u2pt();
    let box;
    if (Math.abs(x1 - x0) < 8 || Math.abs(y1 - y0) < 6) {
      const [w, hgt] = DEFAULT_SIZE_PT[type];
      box = { x: x0 / scale - w / 2, y: y0 / scale - hgt / 2, width: w, height: hgt };
    } else {
      box = { x: Math.min(x0, x1) / scale, y: Math.min(y0, y1) / scale, width: Math.abs(x1 - x0) / scale, height: Math.abs(y1 - y0) / scale };
    }
    const units = S.project.units;
    box = { x: round(box.x / k, units), y: round(box.y / k, units), width: round(box.width / k, units), height: round(box.height / k, units) };
    stopDrawing();
    createField(type, box);
  };
  sheet.setPointerCapture(e.pointerId);
  sheet.addEventListener("pointermove", move);
  sheet.addEventListener("pointerup", up, { once: true });
}

function createField(type, box) {
  const id = uniqueId(type === "rect" ? "cover" : type === "image" ? "picture" : type);
  const col = nameColumn();
  const base = { id, type, pages: S.page + 1, box };
  const extra = {
    text: { text: col ? `{${col}}` : "Your text here", align: "center", valign: "middle" },
    image: { source: "", fit: "contain" },
    qr: { data: "https://" },
    rect: { fill: "#FFFFFF" },
  }[type];
  mutate((p) => p.fields.push({ ...base, ...extra }), { parts: ["rail", "topbar"] });
  select(id);
  onCreated(type, id);
}

// ---------------------------------------------------------------- rulers
/** A colour token from app.css (:root), so the rulers follow the same palette as everything else. */
const tone = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export function drawRulers() {
  if (!S.st) return;
  const k = u2pt();
  const pxPerUnit = scale * k;
  const sheetRect = $("sheet").getBoundingClientRect();
  const sel = S.project.fields.find((f) => f.id === S.selected && fieldPages(f).includes(S.page));
  const steps = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000];
  const major = steps.find((s) => s * pxPerUnit >= 64) || 1000;
  const minor = (major / 5) * pxPerUnit >= 6 ? major / 5 : major / 2;
  const { width, height } = pagePt();

  for (const horizontal of [true, false]) {
    const cv = horizontal ? $("rulerX") : $("rulerY");
    const dpr = window.devicePixelRatio || 1;
    const w = cv.clientWidth;
    const ht = cv.clientHeight;
    cv.width = w * dpr;
    cv.height = ht * dpr;
    const ctx = cv.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, ht);
    const cvRect = cv.getBoundingClientRect();
    const origin = horizontal ? sheetRect.left - cvRect.left : sheetRect.top - cvRect.top;
    const length = horizontal ? w : ht;
    const depth = horizontal ? ht : w;
    const pageLen = (horizontal ? width : height) * scale;

    const band = (from, to, color) => {
      ctx.fillStyle = color;
      if (horizontal) ctx.fillRect(origin + from, 0, to - from, depth);
      else ctx.fillRect(0, origin + from, depth, to - from);
    };
    band(0, pageLen, tone("--ruler-page"));
    if (sel) {
      const b = boxPt(sel);
      const [a, len] = horizontal ? [b.x, b.w] : [b.y, b.h];
      band(a * scale, (a + len) * scale, tone("--ruler-sel"));
    }

    ctx.strokeStyle = tone("--ruler-tick");
    ctx.fillStyle = tone("--ruler-text");
    ctx.font = "10px 'Hind Vadodara', sans-serif";
    ctx.lineWidth = 1;
    const startUnit = Math.floor(-origin / pxPerUnit / minor) * minor;
    for (let v = startUnit; ; v += minor) {
      const pos = origin + v * pxPerUnit;
      if (pos > length) break;
      const isMajor = Math.abs(v / major - Math.round(v / major)) < 1e-6;
      const tick = isMajor ? depth * 0.55 : depth * 0.25;
      const onPage = v * pxPerUnit >= -0.5 && v * pxPerUnit <= pageLen + 0.5;
      ctx.globalAlpha = onPage ? 1 : 0.35; // the page's own measurements stand out
      ctx.beginPath();
      if (horizontal) {
        ctx.moveTo(Math.round(pos) + 0.5, depth);
        ctx.lineTo(Math.round(pos) + 0.5, depth - tick);
      } else {
        ctx.moveTo(depth, Math.round(pos) + 0.5);
        ctx.lineTo(depth - tick, Math.round(pos) + 0.5);
      }
      ctx.stroke();
      if (isMajor) {
        const label = String(Math.round(v * 100) / 100);
        if (horizontal) ctx.fillText(label, pos + 3, 10);
        else {
          ctx.save();
          ctx.translate(10, pos - 3);
          ctx.rotate(-Math.PI / 2);
          ctx.fillText(label, 0, 0);
          ctx.restore();
        }
      }
    }
    ctx.globalAlpha = 1;
  }
}

// ---------------------------------------------------------------- guests
function setGuest(i) {
  const n = S.st.rows.length;
  if (!n) return;
  S.rowIdx = ((i % n) + n) % n;
  renderGuest();
  refreshOverlay();
  emit("guest-changed");
}
export function stepGuest(d) {
  setGuest(S.rowIdx + d);
}

export function renderGuest() {
  const rows = S.st.rows;
  const strip = $("guestStrip");
  strip.hidden = false;
  const has = Boolean(S.project.data) && rows.length > 0; // without a guest list there is one card, no guests
  $("guestPrev").disabled = $("guestNext").disabled = rows.length < 2;
  $("guestLongest").hidden = rows.length < 2;
  $("guestName").textContent = has ? guestLabel(rows[S.rowIdx]) : "No guest list yet";
  $("guestCountText").textContent = has ? `Guest ${S.rowIdx + 1} of ${rows.length}, row ${rows[S.rowIdx].number}` : "One card is made; add guests on the Guests page";
  $("guestCount").disabled = !has;
  $("guestCount").setAttribute("aria-label", has ? `${guestLabel(rows[S.rowIdx])}, guest ${S.rowIdx + 1} of ${rows.length}. Find a guest` : "No guest list");
}
