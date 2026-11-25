// Asking before something that cannot be undone. The title names the action and what it acts on;
// the buttons say what they do ("Remove column", "Cancel"), never OK or Yes.

import { h } from "./util.js";

let open = null;

/** Resolves true when the person chose the action, false when they cancelled (or pressed Esc). */
export function ask({ title, body = "", action, danger = true }) {
  if (open) return open;
  const dlg = document.getElementById("dlgAsk");
  open = new Promise((resolve) => {
    let answer = false;
    const done = (yes) => {
      answer = yes;
      dlg.close();
    };
    dlg.addEventListener("close", () => {
      open = null;
      resolve(answer);
    }, { once: true });
    const cancel = h("button", { type: "button", class: "btn", text: "Cancel", onclick: () => done(false) });
    document.getElementById("askBody").replaceChildren(...[
      h("h2", { class: "dialog__title dialog__title--small", id: "dlgAskTitle", text: title }),
      body ? h("p", { class: "dialog__lead", text: body }) : null,
      h("div", { class: "dialog__actions" },
        cancel,
        h("button", { type: "button", class: danger ? "btn btn--danger-solid" : "btn btn--primary", text: action, onclick: () => done(true) })),
    ].filter(Boolean));
    dlg.showModal();
    cancel.focus(); // the safe choice has the focus, so Enter does not remove anything by accident
  });
  return open;
}

/** Asks for a short text (a new name); resolves with it, or null when cancelled. */
export function askText({ title, label, value = "", action }) {
  if (open) return open.then(() => null);
  const dlg = document.getElementById("dlgAsk");
  open = new Promise((resolve) => {
    let answer = null;
    const input = h("input", { class: "input", value, "aria-label": label, autocomplete: "off" });
    const error = h("p", { class: "form-error", role: "alert", hidden: true });
    const ok = () => {
      const v = input.value.trim();
      if (!v) { error.textContent = `${label} cannot be empty.`; error.hidden = false; input.focus(); return; }
      answer = v;
      dlg.close();
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); ok(); } });
    dlg.addEventListener("close", () => { open = null; resolve(answer); }, { once: true });
    document.getElementById("askBody").replaceChildren(
      h("h2", { class: "dialog__title dialog__title--small", id: "dlgAskTitle", text: title }),
      h("label", { class: "field" }, h("span", { class: "field__label", text: label }), input),
      error,
      h("div", { class: "dialog__actions" },
        h("button", { type: "button", class: "btn", text: "Cancel", onclick: () => dlg.close() }),
        h("button", { type: "button", class: "btn btn--primary", text: action, onclick: ok })));
    dlg.showModal();
    input.focus();
    input.select();
  });
  return open;
}
