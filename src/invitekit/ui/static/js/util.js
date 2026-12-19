// Small helpers shared by the editor modules.

const ICONS = {
  back: '<path d="M15 18l-6-6 6-6"/>',
  prev: '<path d="M15 18l-6-6 6-6"/>',
  next: '<path d="M9 18l6-6-6-6"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.7 2.2c-.8.5-1.3 1-1.3 2"/><path d="M12 17h.01"/>',
  settings: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  more: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  undo: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 010 11H11"/>',
  redo: '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 000 11H13"/>',
  text: '<path d="M5 7V5h14v2"/><path d="M12 5v14"/><path d="M9 19h6"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 17l-5-5-9 8"/>',
  qr: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3M21 14v.01M14 21h.01M17.5 17.5H21V21h-3.5z"/>',
  rect: '<rect x="4" y="6" width="16" height="12" rx="1.5"/><path d="M4 10h16" opacity=".35"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  eyeOff: '<path d="M3 3l18 18"/><path d="M10.6 5.1A10.8 10.8 0 0112 5c6.5 0 10 7 10 7a17.7 17.7 0 01-3.2 4.1M6.6 6.6C3.9 8.4 2 12 2 12s3.5 7 10 7a9.7 9.7 0 005.4-1.6"/><path d="M9.9 9.9a3 3 0 004.2 4.2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  alignLeft: '<path d="M4 6h16M4 10h10M4 14h16M4 18h10"/>',
  alignCenter: '<path d="M4 6h16M7 10h10M4 14h16M7 18h10"/>',
  alignRight: '<path d="M4 6h16M10 10h10M4 14h16M10 18h10"/>',
  vTop: '<path d="M4 4h16"/><rect x="7" y="7" width="10" height="5" rx="1"/>',
  vMiddle: '<path d="M3 12h3M18 12h3"/><rect x="7" y="9.5" width="10" height="5" rx="1"/>',
  vBottom: '<path d="M4 20h16"/><rect x="7" y="12" width="10" height="5" rx="1"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 00-1-1H5a1 1 0 00-1 1v10a1 1 0 001 1h3"/>',
  pipette: '<path d="M14.5 5.5l4 4"/><path d="M17 3a2.1 2.1 0 013 3l-2 2-3-3z"/><path d="M15 7l-9 9-1 4 4-1 9-9"/>',
  upload: '<path d="M12 19V7M7 12l5-5 5 5M5 4h14"/>',
  folder: '<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  card: '<rect x="5" y="3" width="14" height="18" rx="1.5"/><path d="M9 15h6"/>',
};

export function icon(name, className = "icon") {
  return `<svg class="${className}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}

/** Tiny element builder: h("button", {class: "btn", onclick}, "Save"). */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") el.className = value;
    else if (key === "html") el.innerHTML = value;
    else if (key === "text") el.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") el.addEventListener(key.slice(2), value);
    else if (key === "dataset") Object.assign(el.dataset, value);
    else if (key in el && typeof value !== "string") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

export function debounce(fn, ms) {
  let timer = null;
  let lastArgs = null;
  const run = (...args) => {
    lastArgs = args;
    clearTimeout(timer);
    timer = setTimeout(() => {
      timer = null;
      fn(...lastArgs);
    }, ms);
  };
  run.flush = () => {
    if (timer) {
      clearTimeout(timer);
      timer = null;
      fn(...lastArgs);
    }
  };
  return run;
}

// ---------------------------------------------------------------- placeholders (same rules as the engine)
const TOKEN_RE = /\{\{|\}\}|\{([^{}]*)\}/g;
// {Column|url}: the value written so it can go inside a web link
const OPTIONS = { url: (v) => encodeURIComponent(v).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`) };

/** "Full Name|url" -> ["Full Name", "url"]; a name without a known option is kept whole. */
export function splitOption(inside) {
  const at = inside.lastIndexOf("|");
  if (at > 0) {
    const name = inside.slice(0, at).trim();
    const option = inside.slice(at + 1).trim().toLowerCase();
    if (name && option in OPTIONS) return [name, option];
  }
  return [inside.trim(), null];
}

export function placeholderNames(template) {
  const names = [];
  for (const m of String(template || "").matchAll(TOKEN_RE)) {
    if (m[1] !== undefined) {
      const [name] = splitOption(m[1]);
      if (name && !names.includes(name)) names.push(name);
    }
  }
  return names;
}

export function fillTemplate(template, values) {
  const empty = [];
  const missing = [];
  const text = String(template || "").replace(TOKEN_RE, (tok, inside) => {
    if (tok === "{{") return "{";
    if (tok === "}}") return "}";
    const [name, option] = splitOption(inside);
    if (!(name in values)) {
      missing.push(name);
      return "";
    }
    if (values[name] === "") empty.push(name);
    return option ? OPTIONS[option](values[name]) : values[name];
  });
  return { text, empty, missing };
}

export function rowValues(row, n, total) {
  return { ...(row ? row.values : {}), _n: String(n), _row: String(row ? row.number : 0), _total: String(total) };
}

// ---------------------------------------------------------------- page selections (same rules as the engine)
export function resolvePages(spec, count) {
  const out = [];
  const add = (n) => {
    if (n < 0) n = count + 1 + n;
    if (n >= 1 && n <= count && !out.includes(n - 1)) out.push(n - 1);
  };
  const tokens = [];
  const walk = (s) => {
    if (Array.isArray(s)) s.forEach(walk);
    else if (typeof s === "number") tokens.push(String(s));
    else if (typeof s === "string") s.split(",").forEach((t) => tokens.push(t.trim().toLowerCase()));
  };
  walk(spec ?? 1);
  for (const t of tokens) {
    if (t === "all") for (let i = 1; i <= count; i++) add(i);
    else if (t === "first") add(1);
    else if (t === "last") add(count);
    else if (t === "odd" || t === "even") for (let i = t === "odd" ? 1 : 2; i <= count; i += 2) add(i);
    else if (/^-?\d+$/.test(t)) add(parseInt(t, 10));
    else {
      const m = t.match(/^(\d+)\s*-\s*(\d*)$/);
      if (m) for (let i = +m[1]; i <= (m[2] ? +m[2] : count); i++) add(i);
    }
  }
  return out;
}

// ---------------------------------------------------------------- numbers & units
export const UNIT_TO_PT = { pt: 1, mm: 72 / 25.4, cm: 72 / 2.54, in: 72 };

export function round(value, units) {
  const places = units === "in" || units === "cm" ? 2 : 1;
  const f = 10 ** places;
  return Math.round(value * f) / f;
}

export function fmt(value) {
  if (value === null || value === undefined || value === "") return "";
  return String(Math.round(Number(value) * 100) / 100);
}

export function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}

export const TYPE_NAMES = { text: "Text", image: "Picture", qr: "QR code", rect: "Cover box" };

/** "today, 14:05", or "3 Nov, 14:05" (with the year when it is not this year). */
export function shortTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" }); // 7:33 PM, not 07:33 PM
  if (d.toDateString() === now.toDateString()) return `today, ${time}`;
  const day = d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: d.getFullYear() === now.getFullYear() ? undefined : "numeric" });
  return `${day}, ${time}`;
}

/** Shows a button as working: a small spinner, disabled, and optionally a new label ("Creating…").
 *  Returns done(), which puts the button back as it was. */
export function busy(btn, text = null) {
  const old = btn.innerHTML;
  btn.classList.add("is-busy");
  btn.setAttribute("aria-busy", "true");
  btn.disabled = true;
  if (text) btn.textContent = text;
  return () => {
    btn.classList.remove("is-busy");
    btn.removeAttribute("aria-busy");
    btn.disabled = false;
    if (text) btn.innerHTML = old;
  };
}

/** One Tab stop for a long list of buttons (cards, problems): the arrow keys move inside it, Home and
 *  End go to the ends. Call it again after the list is drawn again. */
/** A box that scrolls sideways shows a soft shade at the edge where there is more to see
 *  (DESIGN.md, Layout: Phones). The shades stay in place as the box scrolls, and come back when
 *  the box is filled again. */
export function scrollCue(box) {
  const left = h("span", { class: "scrollcue scrollcue--left", "aria-hidden": "true" });
  const right = h("span", { class: "scrollcue scrollcue--right", "aria-hidden": "true" });
  const place = () => {
    if (!left.isConnected) box.append(left, right);
    const more = box.scrollWidth - box.clientWidth;
    left.hidden = box.scrollLeft <= 1;
    right.hidden = more <= 1 || box.scrollLeft >= more - 1;
    for (const s of [left, right]) { s.style.top = `${box.scrollTop}px`; s.style.height = `${box.clientHeight}px`; }
    left.style.left = `${box.scrollLeft}px`;
    right.style.left = `${box.scrollLeft + box.clientWidth - right.offsetWidth}px`;
  };
  box.addEventListener("scroll", place, { passive: true });
  if ("ResizeObserver" in window) new ResizeObserver(place).observe(box);
  new MutationObserver(() => requestAnimationFrame(place)).observe(box, { childList: true });
  requestAnimationFrame(place);
  return box;
}

export function rove(list, selector) {
  const all = () => [...list.querySelectorAll(selector)].filter((el) => !el.disabled && el.offsetParent !== null);
  const stopAt = (el) => { for (const it of list.querySelectorAll(selector)) it.tabIndex = it === el ? 0 : -1; };
  stopAt(list.querySelector(`${selector}[tabindex="0"]`) || all()[0] || null);
  if (list.dataset.rove) return;
  list.dataset.rove = "1";
  list.addEventListener("focusin", (e) => {
    const el = e.target.closest(selector);
    if (el && list.contains(el)) stopAt(el);
  });
  list.addEventListener("keydown", (e) => {
    const el = e.target.closest(selector);
    const items = all();
    const at = items.indexOf(el);
    if (at < 0) return;
    const top = Math.round(items[0].getBoundingClientRect().top);
    const perRow = Math.max(1, items.filter((x) => Math.round(x.getBoundingClientRect().top) === top).length);
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: perRow, ArrowUp: -perRow }[e.key];
    let to = null;
    if (step) to = items[at + step] || (step > 0 ? items[items.length - 1] : items[0]);
    else if (e.key === "Home") to = items[0];
    else if (e.key === "End") to = items[items.length - 1];
    if (!to || to === el) return;
    e.preventDefault();
    to.focus();
  });
}

/** "text" → "Text": messages from the engine start in lower case. */
export function sentence(text) {
  return text ? text[0].toUpperCase() + text.slice(1) : "";
}

/** The words of a text written with tags, read without running or loading anything in it. */
function plainWords(html) {
  const el = document.createElement("template");
  el.innerHTML = html.replace(/<br\s*\/?>/gi, " ");
  return el.content.textContent.replace(/\s+/g, " ").trim();
}
/** How a box is named in the interface: its text, its picture's file, its QR data, or its id. */
export function fieldLabel(f) {
  if (!f) return "";
  if (f.type === "text") {
    // a text written with tags (<b>, <span style=…>) is named by its words, not its tags
    const words = f.markup === "html" ? plainWords(f.text || "") : f.text;
    return words || "(empty text)";
  }
  if (f.type === "image") return f.source ? f.source.split("/").pop() : "Picture (none chosen)";
  if (f.type === "qr") return f.data || "QR code";
  return f.id;
}

/** A WhatsApp message as WhatsApp shows it: *bold*, _italic_, ~strikethrough~, ```monospace```,
 *  `code` and "> " quotes. Returns safe HTML (the text is escaped first). */
export function whatsappHtml(text) {
  let s = String(text || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  s = s.replace(/```([\s\S]+?)```/g, "<code>$1</code>");
  s = s.replace(/`([^`\n]+)`/g, "<code>$1</code>");
  // a mark counts only right against the words, and not inside a word (as in WhatsApp)
  s = s.replace(/(^|[^\w*])\*(?=\S)([^\n*]*?\S)\*(?![\w*])/gm, "$1<b>$2</b>");
  s = s.replace(/(^|[^\w_])_(?=\S)([^\n_]*?\S)_(?![\w_])/gm, "$1<i>$2</i>");
  s = s.replace(/(^|[^\w~])~(?=\S)([^\n~]*?\S)~(?![\w~])/gm, "$1<s>$2</s>");
  s = s.replace(/^&gt; (.*)$/gm, '<span class="wa-quote">$1</span>');
  return s;
}
