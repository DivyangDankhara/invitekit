// RSVP links with no server: a Google Form "pre-filled link" becomes a link for each guest,
// with their name (or any column) already filled in. Answers go to the form owner's Google Form.

import { S, currentRow, currentValues, guestLabel, nameColumn } from "./store.js";
import { choiceButton } from "./controls.js";
import { fillTemplate, h } from "./util.js";

const $ = (id) => document.getElementById(id);
const url = (v) => encodeURIComponent(v).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);

/** Parse a pasted link: its address and every answer in it (in order; a question may repeat). */
export function parseLink(text) {
  let u;
  try {
    u = new URL(String(text).trim());
  } catch {
    return null;
  }
  if (!/^https?:$/.test(u.protocol)) return null;
  return { base: `${u.origin}${u.pathname}`, hash: u.hash, params: [...u.searchParams.entries()] };
}

/** The link with chosen answers replaced by {Column|url}; the other answers stay as they are. */
export function buildLink(parsed, choices) {
  const parts = parsed.params.map(([k, v], i) => `${url(k)}=${choices[i] ? `{${choices[i]}|url}` : url(v)}`);
  return `${parsed.base.replace(/[{}]/g, (c) => c + c)}${parts.length ? `?${parts.join("&")}` : ""}${parsed.hash.replace(/[{}]/g, (c) => c + c)}`;
}

/** Which column an answer most likely stands for: the first guest's value, or a column's name. */
function guess(value) {
  const v = value.trim().toLocaleLowerCase();
  if (!v) return "";
  const cols = S.st.columns;
  const first = S.st.rows[0];
  const byValue = first && cols.find((c) => (first.values[c] || "").trim().toLocaleLowerCase() === v);
  if (byValue) return byValue;
  const byName = cols.find((c) => c.toLocaleLowerCase() === v);
  if (byName) return byName;
  if (["name", "guest", "guest name", "નામ"].includes(v)) return nameColumn() || "";
  return "";
}

/** Open the builder; onUse(link) receives the finished link with placeholders. */
export function openRsvp(onUse) {
  const dlg = $("dlgLink");
  const body = $("linkBody");
  const input = h("textarea", { class: "textarea", rows: "3", spellcheck: "false", "aria-label": "Pre-filled link", placeholder: "https://docs.google.com/forms/d/e/…/viewform?usp=pp_url&entry.123=…" });
  const answers = h("div", { class: "rsvp__answers" });
  const preview = h("div", { class: "sample", hidden: true });
  const longHint = h("p", { class: "insp__note", hidden: true, text: "Gujarati letters make the link about three times longer, so a QR code gets finer. If the code must stay small on the card, the English name works just as well." });
  const problem = h("p", { class: "form-error", role: "alert", hidden: true });
  const use = h("button", { type: "button", class: "btn btn--primary", text: "Use this link", disabled: true });
  let parsed = null;
  let choices = [];

  const refresh = () => {
    if (!parsed) return;
    const link = buildLink(parsed, choices);
    const who = S.st.rows.length ? guestLabel(currentRow()) : "a guest";
    preview.replaceChildren(h("span", { class: "muted", text: `For ${who}: ` }), h("b", { text: fillTemplate(link, currentValues()).text }));
    preview.hidden = false;
    const values = currentValues();
    longHint.hidden = !choices.some((c) => c && /[^\x00-\x7f]/.test(values[c] || ""));
    use.disabled = !choices.some(Boolean);
    problem.hidden = !use.disabled;
    problem.textContent = "Choose which answer gets each guest's name (or another column).";
  };

  const read = () => {
    parsed = parseLink(input.value);
    answers.replaceChildren();
    preview.hidden = true;
    use.disabled = true;
    if (!input.value.trim()) {
      problem.hidden = true;
      return;
    }
    if (!parsed) {
      problem.textContent = "That is not a web link. Copy the whole link, starting with https://";
      problem.hidden = false;
      return;
    }
    // Google's own settings in the link (usp=pp_url …) are kept; every other part is an answer
    const filled = parsed.params.map((_, i) => i).filter((i) => !/^(usp|pli|authuser|hl|edit2)$/.test(parsed.params[i][0]));
    if (!filled.length) {
      problem.textContent = "This link has no answers filled in. In Google Forms use ⋮ › Get pre-filled link, type something in the name question, then Get link.";
      problem.hidden = false;
      return;
    }
    choices = parsed.params.map(([, v], i) => (filled.includes(i) ? guess(v) : ""));
    const cols = S.st.columns;
    answers.append(h("span", { class: "field__label", text: "Answers in the link" }));
    filled.forEach((i, n) => {
      const sel = choiceButton({
        label: `Answer ${n + 1}`, value: choices[i],
        options: [{ value: "", label: "The same for everyone" }, ...cols.map((c) => ({ value: c, label: `Each guest's ${c}` }))],
      });
      sel.addEventListener("change", () => { choices[i] = sel.value; refresh(); });
      answers.append(h("div", { class: "rsvp__answer" },
        h("span", { class: "rsvp__value", text: `“${parsed.params[i][1] || "(empty)"}”` }), sel));
    });
    refresh();
  };
  input.addEventListener("input", read);
  use.addEventListener("click", () => {
    onUse(buildLink(parsed, choices));
    dlg.close();
  });

  body.replaceChildren(...[
    h("h2", { class: "dialog__title", id: "dlgLinkTitle", text: "RSVP link for each guest" }),
    h("p", { class: "dialog__lead", text: "Each guest gets a link to your Google Form with their name already filled in. Their answers arrive in your form and its Google Sheet; nothing goes through InviteKit." }),
    h("ol", { class: "rsvp__steps" },
      h("li", { text: "Open your form in Google Forms, click ⋮ (top right), then Get pre-filled link." }),
      h("li", { text: "Type your first guest's name in the name question (anything works), then Get link and Copy link." }),
      h("li", { text: "Paste it here and choose which answer each guest's name goes into." })),
    h("label", { class: "field" }, h("span", { class: "field__label", text: "Pre-filled link" }), input),
    answers, preview, longHint, problem,
    S.st.columns.length ? null : h("p", { class: "form-error", text: "Add a guest list first: the link is filled in from its columns." }),
    h("div", { class: "dialog__actions" }, h("button", { type: "button", class: "btn", text: "Cancel", onclick: () => dlg.close() }), use),
  ].filter(Boolean));
  dlg.showModal();
  input.focus();
}
