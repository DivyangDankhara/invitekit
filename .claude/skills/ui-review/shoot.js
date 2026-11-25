// Screenshots of every InviteKit page at desktop and phone width, with quick automatic checks.
//
//   node .claude/skills/ui-review/shoot.js http://127.0.0.1:8799/ OUT_DIR
//
// Expects the workspace from make_workspace.py (projects/patel-wedding, projects/new-invitation).
// Writes OUT_DIR/<width>-<page>.png and OUT_DIR/report.json. The checks are leads for the review,
// not verdicts: confirm each on the page.

const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [base, out] = process.argv.slice(2);
if (!base || !out) {
  console.error("usage: node shoot.js BASE_URL OUT_DIR");
  process.exit(2);
}
fs.mkdirSync(out, { recursive: true });

const WEDDING = "projects/patel-wedding";
const EMPTY = "projects/new-invitation";
const PAGES = [
  ["home", "#/"],
  ["new", "#/new"],
  ...["guests", "design", "make", "send"].map((s) => [`wedding-${s}`, `#/i/${WEDDING}/${s}`]),
  ...["guests", "design", "make", "send"].map((s) => [`empty-${s}`, `#/i/${EMPTY}/${s}`]),
];
const WIDTHS = [
  ["desktop", { width: 1440, height: 1000 }],
  ["phone", { width: 390, height: 844 }],
  ["small", { width: 320, height: 640 }], // checks only, no screenshot
];

// Runs inside the page: returns the problems a review should look at.
function checks() {
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && el.closest("[hidden]") === null;
  };
  const label = (el) => (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 60);
  const where = (el) => {
    const parts = [];
    for (let e = el; e && e !== document.body && parts.length < 3; e = e.parentElement) {
      parts.unshift(e.id ? `#${e.id}` : `${e.tagName.toLowerCase()}${e.classList.length ? "." + [...e.classList].slice(0, 2).join(".") : ""}`);
      if (e.id) break;
    }
    return parts.join(" > ");
  };
  const name = (el) => {
    if (el.getAttribute("aria-label")) return el.getAttribute("aria-label");
    const by = el.getAttribute("aria-labelledby");
    if (by) return by.split(/\s+/).map((id) => document.getElementById(id)?.textContent || "").join(" ").trim();
    if (["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName)) {
      if (el.type === "hidden") return "hidden";
      if (el.labels && el.labels.length) return [...el.labels].map((l) => l.textContent).join(" ").trim();
      return el.getAttribute("title") || "";
    }
    const text = (el.textContent || "").trim();
    if (text) return text;
    const img = el.querySelector("img[alt]");
    return (img && img.alt) || el.getAttribute("title") || "";
  };

  // colour helpers for contrast
  const parse = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const [r, g, b, a = 1] = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return { r, g, b, a };
  };
  const over = (fg, bg) => ({ r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a), a: 1 });
  const lum = ({ r, g, b }) => [r, g, b].map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; })
    .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  // the colour behind an element: its own and its ancestors' backgrounds, stacked on white
  const background = (el) => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const bg = parse(getComputedStyle(e).backgroundColor);
      if (bg && bg.a > 0) { layers.push(bg); if (bg.a >= 1) break; }
    }
    let acc = { r: 255, g: 255, b: 255, a: 1 };
    for (const layer of layers.reverse()) acc = over(layer, acc);
    return acc;
  };
  const hex = ({ r, g, b }) => "#" + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");

  const result = {
    sidewaysScroll: document.documentElement.scrollWidth > window.innerWidth + 1 ? document.documentElement.scrollWidth : 0,
    unnamed: [], noAlt: [], smallText: [], lowContrast: [], offSize: [], offScaleText: [], frame: [],
  };
  // the frame (DESIGN.md, Layout): inside an invitation and on New invitation, one bar at the bottom
  // with the page's one filled button in it; no native dropdowns anywhere
  if (!document.querySelector("dialog[open]")) {
    const page = [...document.querySelectorAll(".page, #newPage")].find((x) => visible(x));
    if (page) {
      const bars = [...page.querySelectorAll(".actionbar")].filter(visible);
      const filled = [...page.querySelectorAll(".btn--primary")].filter(visible);
      if (bars.length !== 1) result.frame.push(`${bars.length} action bars (one is the rule)`);
      if (filled.length > 1) result.frame.push(`${filled.length} filled buttons: ${filled.map((x) => x.textContent.trim()).join(", ")}`);
      for (const x of filled) if (!x.closest(".actionbar")) result.frame.push(`the filled button "${x.textContent.trim()}" is not in the bar`);
    }
  }
  for (const el of document.querySelectorAll("select")) if (visible(el)) result.frame.push(`a native dropdown at ${where(el)}`);
  // the size system (DESIGN.md, Components): controls are 30, 36 or 44px high (24 for the small ×
  // in a chip or a column name), with 13.5px or 15px text (16px in text boxes on phones)
  const HEIGHTS = [24, 30, 36, 44];
  const CONTROL_TEXT = [13.5, 15, 16];
  const SCALE = [12, 13.5, 15, 16, 18.75, 23.5, 29.25, 36.5, 45.75];
  const CONTROLS = ".btn, .iconbtn, .input, .pickbtn, .stepper, .seg, .chip, .tagchip, .addbtn, .colour__chip, .zoom__value, .gl__cell, .gl__x, .tagchip__x";
  const sizeSeen = new Set();
  for (const el of document.querySelectorAll(CONTROLS)) {
    if (!visible(el) || el.matches(".stepper *")) continue; // the box inside a stepper: the stepper is measured
    const h = Math.round(el.getBoundingClientRect().height);
    const fs = parseFloat(getComputedStyle(el).fontSize);
    const key = `${where(el)}|${h}|${fs}`;
    if (sizeSeen.has(key)) continue;
    sizeSeen.add(key);
    const textOk = el.matches(".iconbtn, .colour__chip, .gl__x, .tagchip__x") || CONTROL_TEXT.includes(fs);
    if (!HEIGHTS.includes(h) || !textOk) result.offSize.push({ at: where(el), text: label(el) || name(el), height: h, fontSize: fs });
  }
  for (const el of document.querySelectorAll("button, a[href], input, select, textarea, [role=button]")) {
    if (visible(el) && !name(el)) result.unnamed.push(where(el));
  }
  for (const el of document.querySelectorAll("img")) {
    if (visible(el) && !el.hasAttribute("alt")) result.noAlt.push(where(el));
  }
  const seen = new Set();
  for (const el of document.querySelectorAll("body *")) {
    if (!visible(el) || ["SCRIPT", "STYLE", "SVG", "PATH"].includes(el.tagName.toUpperCase())) continue;
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    const s = getComputedStyle(el);
    const size = parseFloat(s.fontSize);
    const text = label(el);
    // size 0 is text hidden on purpose (a done step shows ✓ instead of its number)
    if (size > 0 && size < 12 && !seen.has("s" + text)) { seen.add("s" + text); result.smallText.push({ text, size, at: where(el) }); }
    if (size > 0 && !SCALE.includes(Math.round(size * 100) / 100) && !seen.has("t" + text)) { seen.add("t" + text); result.offScaleText.push({ text, size, at: where(el) }); }
    const fg = parse(s.color);
    // transparent text is hidden on purpose (the column-tag layer behind a text box: the box shows the text)
    if (!fg || fg.a === 0) continue;
    const bg = background(el);
    const r = ratio(over(fg, bg), bg); // element opacity is not taken into account
    const large = size >= 24 || (size >= 18.66 && Number(s.fontWeight) >= 700);
    const need = large ? 3 : 4.5;
    if (r < need && !el.closest(":disabled") && !seen.has("c" + text)) {
      seen.add("c" + text);
      result.lowContrast.push({ text, ratio: Math.round(r * 100) / 100, need, color: hex(over(fg, bg)), background: hex(bg), at: where(el) });
    }
  }
  return result;
}

(async () => {
  const browser = await chromium.launch();
  const report = {};
  for (const [wname, viewport] of WIDTHS) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("dialog", (d) => d.dismiss());
    for (const [pname, hash] of PAGES) {
      errors.length = 0;
      await page.goto(base + hash, { waitUntil: "networkidle" });
      await page.waitForTimeout(900);
      if (wname !== "small") await page.screenshot({ path: path.join(out, `${wname}-${pname}.png`), fullPage: true });
      report[`${wname}/${pname}`] = { ...(await page.evaluate(checks)), errors: [...errors] };
      // the busiest panel: a text box selected on the Design page
      if (pname === "wedding-design") {
        try {
          await page.locator("#fieldList .fieldrow__main").nth(1).click();
          await page.waitForSelector("#inspector .stepper", { timeout: 5000 });
          await page.waitForTimeout(500);
          if (wname !== "small") await page.screenshot({ path: path.join(out, `${wname}-wedding-design-box.png`), fullPage: true });
          report[`${wname}/wedding-design-box`] = { ...(await page.evaluate(checks)), errors: [...errors] };
        } catch (e) {
          console.error(`could not select a box at ${wname} width: ${e.message.split("\n")[0]}`);
        }
      }
      // two dialogs worth seeing: the folder chooser and a card shown large
      if (pname === "wedding-make" && wname !== "small") {
        for (const [dname, open, dlg] of [["folder-chooser", "#pageMake .folderline__btn:visible", "#dlgFolder"], ["card-large", "#pageMake .tile__pick:visible", "#dlgCard"]]) {
          try {
            await page.locator(open).first().evaluate((el) => el.click()); // the gallery may still be loading pictures
            await page.waitForSelector(`${dlg}[open]`, { timeout: 5000 });
            await page.waitForTimeout(700);
            await page.screenshot({ path: path.join(out, `${wname}-${dname}.png`) });
            report[`${wname}/${dname}`] = { ...(await page.evaluate(checks)), errors: [] };
            await page.keyboard.press("Escape");
          } catch (e) {
            console.error(`could not open ${dname} at ${wname} width: ${e.message.split("\n")[0]}`);
          }
        }
      }
    }
    await page.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(out, "report.json"), JSON.stringify(report, null, 2));
  for (const [key, r] of Object.entries(report)) {
    const bits = [
      r.sidewaysScroll ? `sideways scroll (${r.sidewaysScroll}px)` : "",
      r.unnamed.length ? `${r.unnamed.length} unnamed controls` : "",
      r.noAlt.length ? `${r.noAlt.length} images without alt` : "",
      r.smallText.length ? `${r.smallText.length} texts under 12px` : "",
      r.lowContrast.length ? `${r.lowContrast.length} low-contrast texts` : "",
      r.offSize.length ? `${r.offSize.length} controls off the three sizes` : "",
      r.offScaleText.length ? `${r.offScaleText.length} texts off the type scale` : "",
      r.frame.length ? `frame: ${r.frame.join("; ")}` : "",
      r.errors && r.errors.length ? `${r.errors.length} page errors` : "",
    ].filter(Boolean);
    console.log(`${key.padEnd(28)} ${bits.join(", ") || "no automatic findings"}`);
  }
  console.log(`\nscreenshots and report.json in ${out}`);
})().catch((e) => { console.error(e); process.exit(1); });
