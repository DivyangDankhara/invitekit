// The Design page: the pages and boxes rail, uploads, and the editor's keyboard.
// The card on the mat is canvas.js; the settings panel is inspector.js.

import { api, withToken } from "./api.js";
import { initCanvas, nudge, select, startDrawing, stepGuest, stopDrawing } from "./canvas.js";
import { initInspector, patchSelected, remove, settingOf } from "./inspector.js";
import { S, emit, fieldPages, fieldsOnPage, mutate, on, redo, saveNow, undo } from "./store.js";
import { fieldLabel, h, icon, plural, TYPE_NAMES } from "./util.js";

const $ = (id) => document.getElementById(id);
let toast = () => {};

export function initDesign(opts) {
  toast = opts.toast;
  initCanvas({ afterCreate, decorateSelected: boxBar });
  initInspector({ pickUpload });
  fitCardArea();
  on((parts) => {
    if (!S.st) return;
    if (parts.has("rail") || parts.has("all") || parts.has("problems")) renderRail();
  });
  document.querySelectorAll("[data-add]").forEach((b) => b.addEventListener("click", () => {
    if (S.drawMode === b.dataset.add) stopDrawing();
    else startDrawing(b.dataset.add);
  }));
  $("matSettings").addEventListener("click", () => {
    $("inspector").classList.add("is-sheet"); // on a phone the settings slide up over the card
    $("inspector").querySelector("textarea, input")?.focus({ preventScroll: true });
  });
  $("btnUndo").innerHTML = icon("undo");
  $("btnRedo").innerHTML = icon("redo");
  $("btnUndo").addEventListener("click", undo);
  $("btnRedo").addEventListener("click", redo);
}

/** A small bar under the selected text box, for the three things changed most: size, side and colour.
 *  Everything else is in the settings panel. */
function boxBar(el, f) {
  if (f.type !== "text") return;
  const size = Number(settingOf(f, "size")) || 12;
  const align = settingOf(f, "align") || "left";
  const btn = (label, html, onclick, pressed = null) => h("button", {
    type: "button", class: "boxbar__btn", "aria-label": label, title: label, html, onclick,
    ...(pressed === null ? {} : { "aria-pressed": String(pressed) }),
  });
  const colour = btn("Colour", "", () => $("inspector").querySelector(".colour__chip")?.click());
  colour.append(h("span", { class: "boxbar__dot", style: `background:${settingOf(f, "color") || "#000000"}` }));
  const bar = h("div", { class: "boxbar", role: "toolbar", "aria-label": "Quick changes to this text" },
    btn("Smaller text", icon("minus"), () => patchSelected({ size: Math.max(4, size - 1) })),
    h("span", { class: "boxbar__size", text: `${Math.round(size * 10) / 10} pt` }),
    btn("Bigger text", icon("plus"), () => patchSelected({ size: size + 1 })),
    h("span", { class: "boxbar__sep" }),
    ...[["left", "alignLeft", "Left"], ["center", "alignCenter", "Centre"], ["right", "alignRight", "Right"]]
      .map(([v, ic, t]) => btn(t, icon(ic), () => patchSelected({ align: v }), align === v)),
    h("span", { class: "boxbar__sep" }),
    colour);
  for (const ev of ["pointerdown", "mousedown", "dblclick", "keydown"]) bar.addEventListener(ev, (e) => e.stopPropagation()); // not a drag or a nudge of the box
  el.append(bar);
  requestAnimationFrame(() => keepInView(bar));
}

/** The quick bar is centred under its box. Near an edge it would hang off the card area or slip
 *  under the guest strip: there it moves sideways, or goes above the box. */
function keepInView(bar) {
  if (!bar.isConnected) return;
  const area = $("matScroll").getBoundingClientRect();
  const strip = $("guestStrip").getBoundingClientRect();
  const pad = 8;
  let r = bar.getBoundingClientRect();
  const floor = Math.min(area.bottom, strip.height ? strip.top : area.bottom) - pad;
  if (r.bottom > floor && bar.parentElement.getBoundingClientRect().top - r.height - 40 > area.top) {
    bar.classList.add("boxbar--above");
    r = bar.getBoundingClientRect();
  }
  const shift = r.left < area.left + pad ? area.left + pad - r.left : r.right > area.right - pad ? area.right - pad - r.right : 0;
  if (shift) bar.style.setProperty("--boxbar-shift", `${Math.round(shift)}px`);
}

/** When the page is stacked (a phone, or 200% zoom), the card area is as tall as the room between
 *  the top bar and the bar at the bottom, so the zoom and the guest strip are never under that bar. */
function fitCardArea() {
  const page = $("pageDesign");
  const top = document.querySelector(".app > .topbar");
  const bar = $("designBar");
  if (!top || !bar || !("ResizeObserver" in window)) return;
  const measure = () => page.style.setProperty("--chrome", `${Math.round(top.offsetHeight + bar.offsetHeight)}px`);
  new ResizeObserver(measure).observe(top);
  new ResizeObserver(measure).observe(bar);
}

export function showDesign() {
  emit("all", "inspector", "rail", "topbar");
  // an empty card: the text tool is already on, and the card says where to start
  if (!S.project.fields.length && !S.drawMode) startDrawing("text");
}

// ---------------------------------------------------------------- the rail: pages and the boxes on them
function goPage(i) {
  if (i === S.page) return;
  S.page = i;
  const sel = S.selected && S.project.fields.find((f) => f.id === S.selected);
  if (sel && !fieldPages(sel).includes(i)) S.selected = null;
  emit("page", "rail", "inspector");
}

function renderRail() {
  const pages = $("pages");
  pages.replaceChildren(...S.st.pages.map((pg, i) => {
    const count = S.project.fields.filter((f) => fieldPages(f).includes(i)).length;
    const img = h("img", { src: withToken(`/api/page?page=${i}&dpi=24`), alt: "", loading: "lazy", width: "60", height: String(Math.round((60 * pg.height) / pg.width)) });
    return h("li", {}, h("button", {
      type: "button", "aria-current": String(i === S.page), "aria-label": `Page ${i + 1}, ${plural(count, "box", "boxes")}`,
      title: count ? `${plural(count, "box", "boxes")} on this page` : "Nothing placed on this page", onclick: () => goPage(i),
    }, img, h("span", { class: "pages__no", text: String(i + 1) }), count ? h("span", { class: "pages__count", text: String(count), "aria-hidden": "true" }) : null));
  }));

  const onePage = S.st.pages.length < 2;
  $("pageDesign").classList.toggle("is-onepage", onePage); // one page: no list of pages to show
  $("fieldsTitle").textContent = onePage ? "On the card" : `On page ${S.page + 1}`;
  const placed = S.project.fields.length;
  $("designGuide").textContent = !placed
    ? (S.project.data && S.st.rows.length ? "Place the guest's name: drag on the card where it goes." : "Place your text: drag on the card where it goes.")
    : `${plural(placed, "box", "boxes")} on the card. Look at a few guests with the arrows under the card, then go on.`;
  const list = $("fieldList");
  const fields = fieldsOnPage(S.page);
  if (!fields.length) {
    // an empty card with the Text tool on: the card itself and the bar below say how to start
    list.replaceChildren(h("li", { class: "fieldlist__empty", text: S.drawMode === "text"
      ? (placed ? "Nothing here yet. The Text tool is on: drag on the card where the text should go." : "No boxes yet.")
      : "Nothing here yet. Press Text above the card, then drag where it should go." }));
  } else {
    list.replaceChildren(...fields.map((f) => {
      const problem = S.guestProblems.find((p) => p.field === f.id);
      const meta = problem ? "Needs attention for this guest" : [TYPE_NAMES[f.type], f.enabled === false ? "switched off" : "", f.show_if ? "some guests" : "", fieldPages(f).length > 1 ? `${fieldPages(f).length} pages` : ""].filter(Boolean).join(", ");
      const eye = h("button", {
        type: "button", class: "iconbtn iconbtn--quiet iconbtn--small", html: icon(f.enabled === false ? "eyeOff" : "eye"),
        title: f.enabled === false ? "Switched off: click to print it" : "Printed: click to switch off",
        "aria-label": `${f.enabled === false ? "Switch on" : "Switch off"} ${f.id}`,
        onclick: () => mutate((p) => {
          const t = p.fields.find((x) => x.id === f.id);
          t.enabled = t.enabled === false;
        }, { parts: ["canvas", "rail", "topbar", "inspector"] }),
      });
      return h("li", { class: `fieldrow${f.id === S.selected ? " is-selected" : ""}${f.enabled === false ? " is-off" : ""}${problem ? " has-problem" : ""}` },
        h("button", { type: "button", class: "fieldrow__main", onclick: () => select(f.id), html: icon(f.type === "rect" ? "rect" : f.type) },
          h("span", { class: "fieldrow__text" }, h("span", { class: "fieldrow__label", text: fieldLabel(f) }), h("span", { class: "fieldrow__meta", text: meta }))),
        eye);
    }));
  }
  document.querySelectorAll("[data-add]").forEach((b) => b.setAttribute("aria-pressed", String(S.drawMode === b.dataset.add)));
}

// ---------------------------------------------------------------- uploads
export function pickUpload(kind) {
  const accept = { image: "image/*", data: ".xlsx,.xlsm,.csv,.tsv", template: ".pdf,application/pdf", font: ".ttf,.otf" }[kind];
  const input = $("filePicker");
  input.value = "";
  input.accept = accept;
  return new Promise((resolve) => {
    const done = async () => {
      input.removeEventListener("change", done);
      input.removeEventListener("cancel", cancel);
      const file = input.files[0];
      if (!file) return resolve(null);
      const fd = new FormData();
      fd.append("kind", kind);
      fd.append("file", file);
      try {
        const res = await api.form("/api/upload", fd);
        resolve(res.path);
      } catch (e) {
        toast(e.errors ? e.errors.join(" ") : String(e), { error: true });
        resolve(null);
      }
    };
    const cancel = () => {
      input.removeEventListener("change", done);
      input.removeEventListener("cancel", cancel);
      resolve(null);
    };
    input.addEventListener("change", done);
    input.addEventListener("cancel", cancel);
    input.click();
  });
}

async function afterCreate(type, id) {
  if (type === "image") {
    const path = await pickUpload("image");
    if (path) mutate((p) => { p.fields.find((x) => x.id === id).source = path; }, { parts: ["canvas", "rail", "topbar", "inspector"] });
  } else if (type === "text" || type === "qr") {
    requestAnimationFrame(() => $("inspector").querySelector("textarea")?.focus());
  }
}

// ---------------------------------------------------------------- keyboard (only on the Design page)
function typing(e) {
  const t = e.target;
  return t instanceof HTMLElement && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName));
}

export function onDesignKey(e) {
  if (document.querySelector("dialog[open]")) return;
  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key.toLowerCase() === "s") { e.preventDefault(); saveNow(); return; }
  if (typing(e)) return;
  if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); (e.shiftKey ? redo : undo)(); return; }
  if (mod && e.key.toLowerCase() === "y") { e.preventDefault(); redo(); return; }
  if (e.key === "Escape") {
    if (S.drawMode) stopDrawing();
    else if (S.selected) select(null);
    return;
  }
  if (e.key === "PageDown") { e.preventDefault(); stepGuest(1); return; }
  if (e.key === "PageUp") { e.preventDefault(); stepGuest(-1); return; }
  if (!S.selected) return;
  // keys pressed on the settings or in a floating panel are for those, not for the selected box
  if (e.target instanceof Element && e.target.closest("#inspector, .popover")) return;
  if (e.key === "Delete" || e.key === "Backspace") {
    e.preventDefault();
    const f = S.project.fields.find((x) => x.id === S.selected);
    if (f) remove(f);
    return;
  }
  const arrows = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  if (arrows[e.key]) {
    e.preventDefault();
    const step = (["in", "cm"].includes(S.project.units) ? 0.1 : 1) * (e.shiftKey ? 10 : 1);
    nudge(arrows[e.key][0] * step, arrows[e.key][1] * step);
  }
}
