// "Only some guests": rules written like a sentence ("City is Surat or Rajkot"), any number of them,
// joined by "and" (or "or"), with a live count of the guests they match. They become a box's
// show_if condition, in the same form a person would write in project.yaml.

import { listPicker, pickerButton } from "./controls.js";
import { h, icon, plural } from "./util.js";

const OPS = [
  { value: "is", label: "is" },
  { value: "is_not", label: "is not" },
  { value: "contains", label: "contains" },
  { value: "empty", label: "is empty" },
  { value: "filled", label: "is filled in" },
];
const NEEDS_VALUES = new Set(["is", "is_not"]);

/** A condition as rows for the builder, or "complex" when it cannot be shown as rows, or null. */
export function parseRule(c) {
  if (!c) return null;
  const one = (x) => {
    if (!x || x.all || x.any || x.not || !x.column) return null;
    if (x.equals != null) return { column: x.column, op: "is", values: [String(x.equals)] };
    if (x.in) return { column: x.column, op: "is", values: x.in.map(String) };
    if (x.not_equals != null) return { column: x.column, op: "is_not", values: [String(x.not_equals)] };
    if (x.not_in) return { column: x.column, op: "is_not", values: x.not_in.map(String) };
    if (x.contains != null) return { column: x.column, op: "contains", values: [String(x.contains)] };
    if (x.empty === true) return { column: x.column, op: "empty", values: [] };
    if (x.empty === false) return { column: x.column, op: "filled", values: [] };
    return null;
  };
  if (c.all || c.any) {
    const list = c.all || c.any;
    const rows = list.map(one);
    if (!rows.length || rows.some((r) => !r)) return "complex";
    return { mode: c.all ? "all" : "any", rows, ignoreCase: list.some((x) => x.ignore_case) };
  }
  if (c.not) return "complex";
  const row = one(c);
  return row ? { mode: "all", rows: [row], ignoreCase: Boolean(c.ignore_case) } : "complex";
}

const complete = (r) => r.column && (NEEDS_VALUES.has(r.op) || r.op === "contains" ? r.values.some((v) => v !== "") : true);

/** The rows as a show_if condition; incomplete rows are left out (null when none is complete). */
export function ruleToCondition(rule) {
  const conds = rule.rows.filter(complete).map((r) => {
    const c = { column: r.column };
    if (rule.ignoreCase) c.ignore_case = true;
    const vals = r.values.filter((v) => v !== "");
    if (r.op === "is") vals.length === 1 ? (c.equals = vals[0]) : (c.in = vals);
    else if (r.op === "is_not") vals.length === 1 ? (c.not_equals = vals[0]) : (c.not_in = vals);
    else if (r.op === "contains") c.contains = vals[0];
    else c.empty = r.op === "empty";
    return c;
  });
  if (!conds.length) return null;
  return conds.length === 1 ? conds[0] : { [rule.mode]: conds };
}

/** The same test the engine makes (conditions.py): values are trimmed, and compared without case when asked. */
export function matches(c, values) {
  if (!c) return true;
  if (c.all) return c.all.every((x) => matches(x, values));
  if (c.any) return c.any.some((x) => matches(x, values));
  if (c.not) return !matches(c.not, values);
  const norm = (s) => { const t = String(s ?? "").trim(); return c.ignore_case ? t.toLocaleLowerCase() : t; };
  const v = norm(values[c.column]);
  if (c.empty != null) return (v === "") === c.empty;
  if (c.equals != null) return v === norm(c.equals);
  if (c.not_equals != null) return v !== norm(c.not_equals);
  if (c.in) return c.in.map(norm).includes(v);
  if (c.not_in) return !c.not_in.map(norm).includes(v);
  if (c.contains != null) return v.includes(norm(c.contains));
  return true;
}

/** The builder. rule: { mode, rows: [{ column, op, values }], ignoreCase }; changed in place. */
export function ruleBuilder({ rule, columns, guests, onChange, what = "box" }) {
  const box = h("div", { class: "rules" });
  const count = h("p", { class: "rules__count", role: "status" });

  const valuesOf = (col) => {
    const seen = new Map();
    for (const g of guests) {
      const v = String(g[col] ?? "").trim();
      if (v) seen.set(v, (seen.get(v) || 0) + 1);
    }
    return [...seen.entries()].sort((a, b) => b[1] - a[1]).slice(0, 300);
  };
  const changed = (redraw = false) => {
    const cond = ruleToCondition(rule);
    const n = guests.filter((g) => matches(cond, g)).length;
    count.textContent = cond ? `${n} of ${guests.length} ${n === 1 ? "guest gets" : "guests get"} this ${what}.` : "Choose a value to see who gets it.";
    count.classList.toggle("is-warn", Boolean(cond) && n === 0);
    onChange(cond);
    if (redraw) draw();
  };

  function rowEl(r, i) {
    const col = pickerButton({
      label: "Column", text: r.column || "Choose a column", current: r.column, className: "pickbtn--small",
      items: columns.map((c) => ({ value: c, label: c })), search: columns.length > 8, placeholder: "Find a column",
      onPick: (v) => { if (v !== r.column) { r.column = v; r.values = []; } changed(true); },
    });
    const op = pickerButton({
      label: "Test", text: OPS.find((o) => o.value === r.op).label, current: r.op, className: "pickbtn--small", items: OPS, search: false,
      onPick: (v) => {
        const keep = NEEDS_VALUES.has(v) && NEEDS_VALUES.has(r.op);
        r.op = v;
        if (!keep) r.values = v === "contains" ? [r.values[0] || ""] : [];
        changed(true);
      },
    });
    const parts = [col, op];
    if (NEEDS_VALUES.has(r.op)) {
      r.values.forEach((v, k) => parts.push(h("span", { class: "tagchip" }, h("span", { text: v }),
        h("button", { type: "button", class: "tagchip__x", "aria-label": `Remove ${v}`, title: `Remove ${v}`, html: icon("close"), onclick: () => { r.values.splice(k, 1); changed(true); } }))));
      const add = h("button", {
        type: "button", class: "btn btn--small", html: `${icon("plus")}${r.values.length ? "or…" : "a value…"}`, "aria-haspopup": "listbox",
        onclick: () => listPicker(add, {
          items: valuesOf(r.column).filter(([v]) => !r.values.includes(v)).map(([v, n]) => ({ value: v, label: v, hint: plural(n, "guest", "guests") })),
          label: `Values of ${r.column}`, search: true, placeholder: `Find or type a ${r.column}`, allowNew: (t) => `Use “${t}”`,
          empty: "No such value yet: type it", onPick: (v) => { r.values.push(String(v)); changed(true); },
        }),
      });
      parts.push(add);
    } else if (r.op === "contains") {
      const t = h("input", { class: "input input--small rule__text", value: r.values[0] || "", "aria-label": `Text that ${r.column} contains`, placeholder: "e.g. bhai" });
      t.addEventListener("input", () => { r.values = [t.value]; changed(false); });
      parts.push(t);
    }
    if (rule.rows.length > 1) {
      parts.push(h("button", {
        type: "button", class: "iconbtn iconbtn--quiet iconbtn--small rule__remove", "aria-label": "Remove this condition", title: "Remove this condition", html: icon("trash"),
        onclick: () => { rule.rows.splice(i, 1); changed(true); },
      }));
    }
    return h("div", { class: "rule", role: "group", "aria-label": `Condition ${i + 1}` }, ...parts);
  }

  function draw() {
    const kids = [];
    if (rule.rows.length > 1) {
      kids.push(h("div", { class: "rules__mode" }, "Guests must match",
        h("div", { class: "seg seg--small", role: "group", "aria-label": "How the conditions combine" },
          ...[["all", "all of these"], ["any", "any of these"]].map(([v, t]) => h("button", {
            type: "button", "aria-pressed": String(rule.mode === v), text: t, onclick: () => { rule.mode = v; changed(true); },
          })))));
    }
    rule.rows.forEach((r, i) => {
      if (i) kids.push(h("span", { class: "rules__join", text: rule.mode === "all" ? "and" : "or" }));
      kids.push(rowEl(r, i));
    });
    kids.push(h("button", {
      type: "button", class: "linkbtn rules__add", text: "+ Add a condition",
      onclick: () => { rule.rows.push({ column: columns[0] || "", op: "is", values: [] }); changed(true); },
    }));
    const ic = h("input", { type: "checkbox", checked: rule.ignoreCase });
    ic.addEventListener("change", () => { rule.ignoreCase = ic.checked; changed(false); });
    kids.push(h("label", { class: "check" }, ic, "Ignore capital and small letters"), count);
    box.replaceChildren(...kids);
  }
  draw();
  const cond = ruleToCondition(rule);
  const n = guests.filter((g) => matches(cond, g)).length;
  count.textContent = cond ? `${n} of ${guests.length} ${n === 1 ? "guest gets" : "guests get"} this ${what}.` : "Choose a value to see who gets it.";
  return box;
}
