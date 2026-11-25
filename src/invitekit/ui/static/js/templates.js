// Templates: save an invitation's design to reuse, and start new invitations from one.
// A template (.invitekit file) holds the card, boxes, fonts and pictures, never guests.

import { api, withToken } from "./api.js";
import { S, flushSync } from "./store.js";
import { busy, h, icon } from "./util.js";

const $ = (id) => document.getElementById(id);
let hooks = { toast: () => {} };

export function initTemplates(opts) {
  hooks = { ...hooks, ...opts };
}

// ---------------------------------------------------------------- the library (used by the new-invitation page)
export async function listTemplates() {
  return api.get("/api/templates");
}
export function previewUrl(t) {
  return withToken(`/api/templates/preview?file=${encodeURIComponent(t.file)}`);
}
export function downloadUrl(t) {
  return withToken(`/api/templates/download?file=${encodeURIComponent(t.file)}`);
}
export async function addTemplateFile(file) {
  const fd = new FormData();
  fd.append("file", file);
  return api.form("/api/templates/add", fd);
}
export async function removeTemplate(t) {
  return api.post("/api/templates/remove", { file: t.file });
}

// ---------------------------------------------------------------- editor: save as a template
export async function saveDialog() {
  await flushSync();
  if (S.syncError) {
    hooks.toast("Fix the problem shown in the settings panel first.", { error: true });
    return;
  }
  const name = h("input", { class: "input", value: S.st.name, autocomplete: "off", "aria-label": "Template name" });
  const desc = h("input", { class: "input", placeholder: "e.g. Red and gold, A5, 2 pages", autocomplete: "off", "aria-label": "Description" });
  const error = h("p", { class: "form-error", role: "alert", hidden: true });
  const save = h("button", { type: "button", class: "btn btn--primary", text: "Save the template" });
  save.addEventListener("click", async () => {
    const done = busy(save, "Saving…");
    try {
      const res = await api.post("/api/templates/save", { name: name.value.trim(), description: desc.value.trim() });
      $("tplBody").replaceChildren(
        h("p", { class: "done", text: "Template saved" }),
        h("p", { text: `${res.name} is ready for new invitations: choose it under "A saved design" when you start one.` }),
        h("p", { class: "insp__note", text: "To give it to someone (a client, or another computer), download the file and send it; they add it with \"Add a design file\" when they start a new invitation." }),
        h("div", { class: "dialog__actions" },
          h("a", { class: "btn", href: withToken(`/api/templates/download?file=${encodeURIComponent(res.file)}`), html: `${icon("download")}Download the file` }),
          h("button", { type: "button", class: "btn btn--primary", text: "Done", onclick: () => $("dlgTpl").close() })));
    } catch (e) {
      error.textContent = e.errors ? e.errors.join(" ") : String(e);
      error.hidden = false;
      done();
    }
  });
  $("tplBody").replaceChildren(
    h("h2", { class: "dialog__title", id: "dlgTplTitle", text: "Save as a template" }),
    h("p", { class: "dialog__lead", text: "Keeps this design to start new invitations from: the card, the boxes and their settings, the fonts and pictures, the file names and the WhatsApp message." }),
    h("p", { class: "tpl__private", html: `${icon("eyeOff")}<span>Guest names, phone numbers and made PDFs are never put in a template.</span>` }),
    h("label", { class: "field" }, h("span", { class: "field__label", text: "Name" }), name),
    h("label", { class: "field" }, h("span", { class: "field__label", text: "Description (optional)" }), desc),
    error,
    h("div", { class: "dialog__actions" }, h("button", { type: "button", class: "btn", text: "Cancel", onclick: () => $("dlgTpl").close() }), save));
  $("dlgTpl").showModal();
  name.select();
}
