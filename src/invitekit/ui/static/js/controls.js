// Shared controls for choosing and entering values: a floating panel, a searchable list, a − / +
// stepper, option cards, page ticks and a colour picker. They are built on native elements
// (buttons, inputs, radios), so the keyboard and screen readers work as everywhere else.

import { fmt, h, icon } from "./util.js";

// ---------------------------------------------------------------- a floating panel
let open = null;

export function closePopover() {
  if (open) open.close();
}

/** A panel under (or above) `anchor`, filled by build(panel, close). Esc, a click outside or leaving
 *  it with Tab closes it, and focus goes back to the anchor. */
export function openPopover(anchor, build, { label = "", wide = false, takeFocus = true } = {}) {
  closePopover();
  const panel = h("div", { class: `popover${wide ? " popover--wide" : ""}`, role: "dialog", "aria-label": label, tabindex: "-1" });
  let closed = false;
  const place = () => {
    const r = anchor.getBoundingClientRect();
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const left = Math.min(Math.max(8, r.left), window.innerWidth - width - 8);
    let top = r.bottom + 6;
    if (top + height > window.innerHeight - 8 && r.top - height - 6 > 8) top = r.top - height - 6;
    panel.style.left = `${Math.max(8, left)}px`;
    panel.style.top = `${Math.max(8, Math.min(top, window.innerHeight - height - 8))}px`;
  };
  const outside = (e) => { if (!panel.contains(e.target) && !anchor.contains(e.target)) close(false); };
  const close = (refocus = true) => {
    if (closed) return;
    closed = true;
    open = null;
    panel.remove();
    document.removeEventListener("pointerdown", outside, true);
    window.removeEventListener("resize", place);
    anchor.setAttribute("aria-expanded", "false");
    if (refocus) anchor.focus({ preventScroll: true });
  };
  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    }
  });
  panel.addEventListener("focusout", (e) => {
    if (e.relatedTarget && !panel.contains(e.relatedTarget) && e.relatedTarget !== anchor) close(false);
  });
  (anchor.closest("dialog[open]") || document.body).append(panel); // inside an open dialog, stay above it
  build(panel, close);
  open = { close, panel };
  anchor.setAttribute("aria-expanded", "true");
  place();
  let last = "";
  const follow = () => {
    if (closed) return;
    const r = anchor.getBoundingClientRect();
    const key = `${Math.round(r.left)},${Math.round(r.top)},${Math.round(r.bottom)}`;
    if (key !== last) { last = key; place(); }
    requestAnimationFrame(follow);
  };
  requestAnimationFrame(follow);
  document.addEventListener("pointerdown", outside, true);
  window.addEventListener("resize", place);
  if (takeFocus) {
    (panel.querySelector("[data-autofocus]") || panel.querySelector("[aria-selected='true']") || panel.querySelector("input, button") || panel)
      .focus({ preventScroll: true });
  }
  return open;
}

// ---------------------------------------------------------------- a list to choose from
/** A list in a panel, searchable when long. items: [{ value, label, hint, group, search, render(el) }].
 *  The arrow keys move, Enter chooses, typing searches. */
export function listPicker(anchor, { items, current, onPick, label, search = items.length > 8, placeholder = "Search", empty = "Nothing found", allowNew = null }) {
  return openPopover(anchor, (panel, close) => {
    const input = search ? h("input", { class: "input picker__search", type: "search", placeholder, "aria-label": placeholder, autocomplete: "off", "data-autofocus": "" }) : null;
    const list = h("ul", { class: "picker__list", role: "listbox", "aria-label": label, tabindex: search ? "-1" : "0" });
    if (!search) list.dataset.autofocus = "";
    let shown = [];
    let active = 0;
    const pick = (it) => {
      close();
      onPick(it.value, it);
    };
    const highlight = (i, scroll = true) => {
      active = Math.max(0, Math.min(shown.length - 1, i));
      list.querySelectorAll(".picker__item").forEach((el, k) => el.classList.toggle("is-active", k === active));
      const el = list.querySelectorAll(".picker__item")[active];
      if (el) {
        (input || list).setAttribute("aria-activedescendant", el.id);
        if (scroll) el.scrollIntoView({ block: "nearest" });
      }
    };
    const draw = () => {
      const q = (input ? input.value : "").trim().toLocaleLowerCase();
      shown = items.filter((it) => !q || `${it.label} ${it.hint || ""} ${it.search || ""}`.toLocaleLowerCase().includes(q));
      const typed = input ? input.value.trim() : "";
      const fresh = allowNew && typed && !items.some((it) => String(it.value).toLocaleLowerCase() === typed.toLocaleLowerCase()) && allowNew(typed);
      if (fresh) shown.push({ value: typed, label: fresh, isNew: true }); // something the list does not have yet
      list.replaceChildren();
      let group = null;
      shown.forEach((it, i) => {
        if (it.group && it.group !== group) {
          group = it.group;
          list.append(h("li", { class: "picker__group", role: "presentation", text: group }));
        }
        const text = h("span", { class: "picker__label", text: it.label });
        const li = h("li", { class: "picker__item", role: "option", id: `pick-${i}`, "aria-selected": String(it.value === current) },
          text, it.hint ? h("span", { class: "picker__hint", text: it.hint }) : null);
        if (it.render) it.render(text, li);
        li.addEventListener("pointerdown", (e) => e.preventDefault()); // keep focus in the search box
        li.addEventListener("click", () => pick(it));
        li.addEventListener("pointermove", () => highlight(i, false));
        list.append(li);
      });
      if (!shown.length) list.append(h("li", { class: "picker__empty", role: "presentation", text: empty }));
      const sel = shown.findIndex((it) => it.value === current);
      highlight(q || sel < 0 ? 0 : sel);
    };
    const keys = (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); highlight(active + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); highlight(active - 1); }
      else if (e.key === "Home" && !input) { e.preventDefault(); highlight(0); }
      else if (e.key === "End" && !input) { e.preventDefault(); highlight(shown.length - 1); }
      else if (e.key === "Enter" && shown[active]) { e.preventDefault(); pick(shown[active]); }
    };
    (input || list).addEventListener("keydown", keys);
    if (input) input.addEventListener("input", draw);
    panel.append(...[input, list].filter(Boolean));
    panel.classList.add("popover--list");
    draw();
  }, { label });
}

/** A button that shows the current choice and opens a list picker. */
export function pickerButton({ label, text, render, items, current, onPick, search, placeholder, className = "" }) {
  const btn = h("button", { type: "button", class: `pickbtn ${className}`, "aria-haspopup": "listbox", "aria-expanded": "false", "aria-label": label });
  const face = h("span", { class: "pickbtn__text" });
  btn.append(face, h("span", { class: "pickbtn__caret", html: icon("down") }));
  const show = (t) => {
    face.textContent = t;
    if (render) render(face);
  };
  show(text);
  btn.addEventListener("click", () => listPicker(btn, {
    items: typeof items === "function" ? items() : items, current: btn.dataset.value ?? current, label, search, placeholder,
    onPick: (value, it) => {
      btn.dataset.value = value;
      show(it.label);
      if (it.renderFace) it.renderFace(face);
      onPick(value, it);
    },
  }));
  btn.dataset.value = current ?? "";
  return btn;
}

/** One choice from a list, as a button that opens the list: what a dropdown used to be. It keeps
 *  a .value and fires "change", so the code around it reads like a <select>. options: [{ value, label, hint }]. */
export function choiceButton({ label, options, value = "", small = false, className = "" }) {
  let opts = options;
  const labelOf = (v) => (opts.find((o) => String(o.value) === String(v)) || opts[0] || { label: "" }).label;
  const btn = pickerButton({
    label, text: labelOf(value), current: String(value), className: `${small ? "pickbtn--small " : ""}${className}`.trim(),
    items: () => opts.map((o) => ({ ...o, value: String(o.value) })),
    onPick: (v) => {
      btn.value = v;
      btn.dispatchEvent(new Event("change", { bubbles: true }));
    },
  });
  btn.value = String(value);
  /** Other options (and the one chosen), e.g. when the card has more pages than before. */
  btn.setOptions = (next, v) => {
    opts = next;
    btn.value = String(v);
    btn.dataset.value = String(v);
    btn.querySelector(".pickbtn__text").textContent = labelOf(v);
  };
  return btn;
}

// ---------------------------------------------------------------- a wrong value
let errorSeq = 0;
/** Marks a field as wrong with the reason under it (also read out by a screen reader), or, with no
 *  message, clears that again. The message goes under the whole control (a stepper, a colour). */
export function fieldError(input, message = "") {
  let msg = input.errorEl;
  if (!message) {
    input.classList.remove("is-invalid");
    input.removeAttribute("aria-invalid");
    if (msg) { msg.remove(); input.errorEl = null; input.removeAttribute("aria-describedby"); }
    return;
  }
  input.classList.add("is-invalid");
  input.setAttribute("aria-invalid", "true");
  if (!msg) {
    msg = h("span", { class: "field__error", id: `fieldError${++errorSeq}`, role: "alert" });
    (input.closest(".stepper, .colour, .unit") || input).after(msg);
    input.errorEl = msg;
    input.setAttribute("aria-describedby", msg.id);
  }
  msg.textContent = message;
}

// ---------------------------------------------------------------- − value +
const decimals = (step) => (String(step).split(".")[1] || "").length;

/** A number with − and + beside it (arrow keys too, Shift for ten steps), and optional common values.
 *  An empty box means "the default", shown as the placeholder. */
export function stepper(value, { min = null, max = null, step = 1, unit = "", placeholder = "", presets = null, label, onValue }) {
  const input = h("input", { class: "input stepper__input", inputmode: "decimal", autocomplete: "off", "aria-label": label, spellcheck: "false" });
  input.value = value === null || value === undefined ? "" : fmt(value);
  if (placeholder !== "") input.placeholder = fmt(Number(placeholder));
  const clamp = (v) => {
    let x = v;
    if (min !== null) x = Math.max(min, x);
    if (max !== null) x = Math.min(max, x);
    return Number(x.toFixed(Math.max(decimals(step), 2)));
  };
  const now = () => {
    const v = input.value.trim() === "" ? Number(placeholder) : Number(input.value.replace(",", "."));
    return Number.isFinite(v) ? v : (min ?? 0);
  };
  const set = (v) => {
    const x = clamp(v);
    input.value = fmt(x);
    fieldError(input);
    onValue(x);
  };
  const range = [min !== null ? `from ${fmt(min)}` : "", max !== null ? `to ${fmt(max)}` : ""].filter(Boolean).join(" ");
  const wanted = `Type a number${range ? ` ${range}` : ""}${unit ? ` ${unit}` : ""}.`;
  const bump = (dir, big) => set(now() + dir * step * (big ? 10 : 1));
  const minus = h("button", { type: "button", class: "stepper__btn", tabindex: "-1", "aria-label": `Less (${label})`, title: "Less", html: icon("minus"), onclick: () => bump(-1) });
  const plus = h("button", { type: "button", class: "stepper__btn", tabindex: "-1", "aria-label": `More (${label})`, title: "More", html: icon("plus"), onclick: () => bump(1) });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault();
      bump(e.key === "ArrowUp" ? 1 : -1, e.shiftKey);
    }
  });
  input.addEventListener("change", () => {
    const raw = input.value.trim().replace(",", ".");
    if (raw === "") {
      fieldError(input);
      onValue(null);
      return;
    }
    const v = Number(raw);
    const bad = !Number.isFinite(v) || (min !== null && v < min) || (max !== null && v > max);
    if (bad) fieldError(input, wanted); // the card keeps the last good value until this one is right
    else set(v);
  });
  const parts = [minus, h("span", { class: "stepper__field" }, input, unit ? h("span", { class: "stepper__unit", text: unit }) : null), plus];
  if (presets) {
    const list = h("button", {
      type: "button", class: "stepper__btn stepper__more", "aria-label": `Common values (${label})`, title: "Common sizes", "aria-haspopup": "listbox", html: icon("down"),
      onclick: () => listPicker(list, {
        items: presets.map((p) => ({ value: p, label: `${fmt(p)}${unit ? ` ${unit}` : ""}` })), current: input.value === "" ? null : now(),
        label, search: false, onPick: (v) => set(v),
      }),
    });
    parts.push(list);
  }
  const wrap = h("div", { class: "stepper" }, ...parts.filter(Boolean));
  wrap.input = input;
  return wrap;
}

// ---------------------------------------------------------------- option cards
/** One choice of a few, each with a short explanation: native radios, styled as cards. */
export function optionCards(name, options, current, onPick, label) {
  const group = h("div", { class: "opts", role: "radiogroup", "aria-label": label });
  for (const o of options) {
    const radio = h("input", { type: "radio", name, value: String(o.value), checked: o.value === current, disabled: Boolean(o.disabled) });
    radio.addEventListener("change", () => { if (radio.checked) onPick(o.value); });
    group.append(h("label", { class: "opt" }, radio,
      h("span", { class: "opt__text" }, h("span", { class: "opt__title", text: o.title }), o.desc ? h("span", { class: "opt__desc", text: o.desc }) : null)));
  }
  return group;
}

// ---------------------------------------------------------------- pages
/** The card's pages as small pictures to tick. value: "all", a page number (1…) or a list of them. */
export function pageTicks(value, { count, thumb, onValue, label = "Pages" }) {
  const chosen = new Set(value === "all" || value === undefined || value === null
    ? Array.from({ length: count }, (_, i) => i + 1)
    : (Array.isArray(value) ? value : [value]).map(Number));
  const group = h("div", { class: "pageticks", role: "group", "aria-label": label });
  const hint = h("p", { class: "insp__note", role: "status" });
  const commit = () => {
    const list = [...chosen].sort((a, b) => a - b);
    hint.textContent = list.length === count && count > 1 ? "On every page." : "";
    onValue(list.length === count && count > 1 ? "all" : list.length === 1 ? list[0] : list);
  };
  for (let i = 1; i <= count; i++) {
    const box = h("input", { type: "checkbox", checked: chosen.has(i), "aria-label": `Page ${i}` });
    box.addEventListener("change", () => {
      if (box.checked) chosen.add(i);
      else if (chosen.size > 1) chosen.delete(i);
      else { box.checked = true; return; } // a box is on at least one page
      commit();
    });
    group.append(h("label", { class: "pagetick" }, box, h("img", { src: thumb(i - 1), alt: "", loading: "lazy" }), h("span", { text: String(i) })));
  }
  hint.textContent = chosen.size === count && count > 1 ? "On every page." : "";
  return h("div", { class: "field" }, group, hint);
}

// ---------------------------------------------------------------- colour
const BASIC = [
  ["#000000", "Black"], ["#333333", "Dark grey"], ["#FF0000", "Red"], ["#B4182D", "Kumkum red"], ["#8B1A2B", "Maroon"],
  ["#1B6B3A", "Mango-leaf green"], ["#0B3D91", "Royal blue"], ["#B8860B", "Gold"], ["#FFFFFF", "White"],
];
const RECENT_KEY = "invitekit.colours";

function recentColours() {
  try {
    return JSON.parse(localStorage.getItem(RECENT_KEY) || "[]").filter((c) => /^#[0-9A-F]{6}$/.test(c)).slice(0, 8);
  } catch {
    return [];
  }
}
function remember(c) {
  if (!c) return;
  try {
    localStorage.setItem(RECENT_KEY, JSON.stringify([c, ...recentColours().filter((x) => x !== c)].slice(0, 8)));
  } catch { /* not kept, fine */ }
}

const sampled = new Map();
/** The main colours of a picture (the card): flat areas give their exact colour. */
export function pictureColours(url) {
  if (!sampled.has(url)) {
    sampled.set(url, new Promise((resolve) => {
      const img = new Image();
      img.onload = () => {
        const w = Math.min(160, img.naturalWidth);
        const hgt = Math.round((img.naturalHeight / img.naturalWidth) * w) || 1;
        const c = document.createElement("canvas");
        c.width = w;
        c.height = hgt;
        const ctx = c.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(img, 0, 0, w, hgt);
        const px = ctx.getImageData(0, 0, w, hgt).data;
        const buckets = new Map();
        for (let i = 0; i < px.length; i += 4) {
          if (px[i + 3] < 250) continue;
          const key = (px[i] >> 4) * 256 + (px[i + 1] >> 4) * 16 + (px[i + 2] >> 4);
          const b = buckets.get(key) || { n: 0, r: 0, g: 0, b: 0 };
          b.n++; b.r += px[i]; b.g += px[i + 1]; b.b += px[i + 2];
          buckets.set(key, b);
        }
        const hex = (v) => Math.round(v).toString(16).padStart(2, "0");
        const out = [];
        for (const b of [...buckets.values()].sort((x, y) => y.n - x.n)) {
          if (b.n < (w * hgt) / 400) break; // too little to be one of the card's colours
          const rgb = [b.r / b.n, b.g / b.n, b.b / b.n];
          if (out.some((o) => Math.hypot(o.rgb[0] - rgb[0], o.rgb[1] - rgb[1], o.rgb[2] - rgb[2]) < 40)) continue;
          out.push({ rgb, hex: `#${hex(rgb[0])}${hex(rgb[1])}${hex(rgb[2])}`.toUpperCase() });
          if (out.length === 8) break;
        }
        resolve(out.map((o) => o.hex));
      };
      img.onerror = () => resolve([]);
      img.src = url;
    }));
  }
  return sampled.get(url);
}

/** The colour of something: a chip that opens a panel (the card's own colours, recently used, basic
 *  colours, any colour, the screen's eyedropper) and the colour code beside it.
 *  `fallback`: the colour used when nothing is chosen ("Same as default"); `none`: a "no colour" choice. */
export function colourPicker(value, onPick, { label = "Colour", fallback = null, none = null, cardColours = null } = {}) {
  let current = value || null;
  const chip = h("button", { type: "button", class: "colour__chip", "aria-haspopup": "dialog", "aria-expanded": "false" });
  const hex = h("input", { class: "input colour__hex", "aria-label": `${label}: colour code`, spellcheck: "false", autocomplete: "off" });
  const paint = () => {
    const shown = current || fallback;
    chip.style.setProperty("--c", shown || "transparent");
    chip.classList.toggle("is-none", !shown);
    chip.title = current ? `${label}: ${current}` : fallback ? `${label}: same as default (${fallback})` : `${label}: ${none || "none"}`;
    chip.setAttribute("aria-label", `${chip.title}. Choose a colour`);
    hex.value = current || "";
    hex.placeholder = fallback || (none ? none : "#000000");
  };
  const choose = (v) => {
    current = v;
    paint();
    if (v) remember(v);
    onPick(v);
  };
  hex.addEventListener("change", () => {
    const v = hex.value.trim();
    if (v === "" && (fallback || none)) { fieldError(hex); choose(null); return; }
    const ok = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v);
    fieldError(hex, ok ? "" : "Type a colour code like #8B1A2B, or choose a colour with the square.");
    if (!ok) return;
    let c = v.replace("#", "");
    if (c.length === 3) c = c.split("").map((x) => x + x).join("");
    choose(`#${c}`.toUpperCase());
  });
  chip.addEventListener("click", () => openPopover(chip, (panel, close) => {
    const pickAndClose = (v) => { choose(v); close(); };
    const swatch = (c, name) => h("button", {
      type: "button", class: `swatch${c ? "" : " swatch--none"}`, style: c ? `background:${c}` : "", title: name, "aria-label": name,
      "aria-pressed": String((c || null) === current), onclick: () => pickAndClose(c),
    });
    const row = (title, ...kids) => h("div", { class: "colourpop__row" }, h("span", { class: "colourpop__title", text: title }), h("div", { class: "swatches" }, ...kids));
    if (fallback) panel.append(h("button", { type: "button", class: `colourpop__default${current ? "" : " is-on"}`, onclick: () => pickAndClose(null) },
      h("span", { class: "swatch swatch--small", style: `background:${fallback}` }), `Same as default (${fallback})`));
    if (none) panel.append(h("button", { type: "button", class: `colourpop__default${current ? "" : " is-on"}`, onclick: () => pickAndClose(null) },
      h("span", { class: "swatch swatch--small swatch--none" }), none));
    if (cardColours) {
      const own = h("div", { class: "swatches" }, h("span", { class: "insp__note", text: "Looking at the card…" }));
      panel.append(h("div", { class: "colourpop__row" }, h("span", { class: "colourpop__title", text: "Colours on your card" }), own));
      cardColours().then((list) => {
        own.replaceChildren(...(list.length ? list.map((c) => swatch(c, c)) : [h("span", { class: "insp__note", text: "No clear colours found." })]));
      });
    }
    const recent = recentColours();
    if (recent.length) panel.append(row("Recently used", ...recent.map((c) => swatch(c, c))));
    panel.append(row("Colours", ...BASIC.map(([c, name]) => swatch(c, name))));
    const native = h("input", { type: "color", value: /^#[0-9A-F]{6}$/i.test(current || fallback || "") ? (current || fallback) : "#000000", "aria-label": "Any colour" });
    native.addEventListener("change", () => pickAndClose(native.value.toUpperCase()));
    const more = [h("label", { class: "btn btn--small colourpop__any" }, native, "Any colour…")];
    if (window.EyeDropper) {
      more.push(h("button", {
        type: "button", class: "btn btn--small", html: `${icon("pipette")}From the screen`, title: "Pick a colour from anywhere on the screen",
        onclick: async () => {
          try { const r = await new window.EyeDropper().open(); pickAndClose(r.sRGBHex.toUpperCase()); } catch { /* cancelled */ }
        },
      }));
    }
    panel.append(h("div", { class: "colourpop__more" }, ...more));
    panel.classList.add("popover--colour");
  }, { label }));
  paint();
  return h("div", { class: "colour" }, chip, hex);
}

// ---------------------------------------------------------------- column tags in a text
const NUMBERS = [
  { value: "_n", label: "Guest number", hint: "1, 2, 3… in the order of the list", group: "Numbers" },
  { value: "_total", label: "Number of guests", hint: "the same on every card", group: "Numbers" },
];

/** A text box (or line) where each {Column} shows as a tag, in red when there is no such column.
 *  Typing { opens the list of columns. The box itself stays a normal text box: typing, Gujarati
 *  input, copy and undo work as everywhere. Returns the wrapper to put in the page. */
export function tokenField(el, { columns, numbers = true }) {
  const area = el.tagName === "TEXTAREA";
  const wrap = h("div", { class: `tokfield${area ? " tokfield--area" : " tokfield--line"}` });
  const back = h("div", { class: "tokfield__back", "aria-hidden": "true" });
  el.classList.add("tokfield__input");
  wrap.append(back, el);
  const draw = () => {
    const names = new Set([...columns(), "_n", "_row", "_total"]);
    const text = el.value;
    const parts = [];
    let last = 0;
    for (const m of text.matchAll(/\{([^{}]*)\}/g)) {
      parts.push(document.createTextNode(text.slice(last, m.index)));
      const name = m[1].split("|")[0].trim();
      parts.push(h("mark", { class: names.has(name) ? "tok" : "tok tok--unknown", text: m[0] }));
      last = m.index + m[0].length;
    }
    parts.push(document.createTextNode(text.slice(last) + (area ? "\n" : "")));
    back.replaceChildren(...parts);
    back.scrollTop = el.scrollTop;
    back.scrollLeft = el.scrollLeft;
  };
  const mirror = () => { // the layer behind uses exactly the box's own text metrics
    const cs = getComputedStyle(el);
    for (const k of ["fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing", "textAlign",
      "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth"]) {
      back.style[k] = cs[k];
    }
    if (!area) back.style.lineHeight = `${el.clientHeight}px`;
    draw();
  };
  el.addEventListener("input", draw);
  el.addEventListener("tokredraw", draw);
  el.addEventListener("scroll", () => { back.scrollTop = el.scrollTop; back.scrollLeft = el.scrollLeft; });
  new ResizeObserver(() => { back.style.height = `${el.offsetHeight}px`; back.scrollTop = el.scrollTop; }).observe(el);
  requestAnimationFrame(mirror);
  // typing { offers the columns, like @ in a chat: the cursor stays in the text, the list follows
  // what is typed after the {, the arrow keys move, Enter or Tab inserts, } or Esc closes
  let sug = null; // { start, list, items, shown, active, pop }
  const allItems = () => [...columns().map((c) => ({ value: c, label: c, group: "From the guest list" })), ...(numbers ? NUMBERS : [])];
  const closeSug = () => {
    if (!sug) return;
    const pop = sug.pop;
    sug = null;
    pop.close(false);
  };
  const insertSug = (it) => {
    const { start } = sug;
    closeSug();
    el.setRangeText(`{${it.value}}`, start, el.selectionEnd, "end");
    el.dispatchEvent(new Event("input", { bubbles: true }));
  };
  const drawSug = () => {
    const q = el.value.slice(sug.start + 1, el.selectionEnd).toLocaleLowerCase();
    sug.shown = sug.items.filter((it) => `${it.label} ${it.hint || ""}`.toLocaleLowerCase().includes(q));
    sug.active = Math.min(sug.active, Math.max(0, sug.shown.length - 1));
    sug.list.replaceChildren(...(sug.shown.length ? sug.shown.map((it, i) => {
      const li = h("li", { class: `picker__item${i === sug.active ? " is-active" : ""}`, role: "option", id: `sug-${i}`, "aria-selected": String(i === sug.active) },
        h("span", { class: "picker__label", text: it.label }), it.hint ? h("span", { class: "picker__hint picker__hint--small", text: it.hint }) : null);
      li.addEventListener("pointerdown", (e) => { e.preventDefault(); insertSug(it); });
      return li;
    }) : [h("li", { class: "picker__empty", role: "presentation", text: "No column with that name" })]));
    el.setAttribute("aria-activedescendant", sug.shown.length ? `sug-${sug.active}` : "");
  };
  el.setAttribute("aria-autocomplete", "list");
  el.addEventListener("input", (e) => {
    if (sug) {
      const caret = el.selectionEnd;
      if (caret <= sug.start || el.value[sug.start] !== "{" || /[}\n]/.test(el.value.slice(sug.start + 1, caret))) closeSug();
      else drawSug();
      return;
    }
    if (e.inputType !== "insertText" || e.data !== "{") return;
    const items = allItems();
    if (!items.length) return;
    const list = h("ul", { class: "picker__list", role: "listbox", id: `sug-list-${Math.random().toString(36).slice(2, 8)}`, "aria-label": "Columns" });
    sug = { start: el.selectionEnd - 1, list, items, shown: [], active: 0, pop: null };
    sug.pop = openPopover(el, (panel) => {
      panel.classList.add("popover--list", "popover--suggest");
      panel.append(h("p", { class: "picker__group", text: "Insert a column (Enter)" }), list);
    }, { label: "Insert a column", takeFocus: false });
    el.setAttribute("aria-controls", list.id);
    drawSug();
  });
  el.addEventListener("keydown", (e) => {
    if (!sug) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      sug.active = Math.max(0, Math.min(sug.shown.length - 1, sug.active + (e.key === "ArrowDown" ? 1 : -1)));
      drawSug();
    } else if ((e.key === "Enter" || e.key === "Tab") && sug.shown.length) {
      e.preventDefault();
      insertSug(sug.shown[sug.active]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeSug();
    }
  });
  el.addEventListener("blur", () => setTimeout(closeSug, 120));
  el.addEventListener("click", () => { if (sug) { if (el.selectionEnd <= sug.start) closeSug(); else drawSug(); } });
  return wrap;
}
