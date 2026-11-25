// A new invitation: from your card (a PDF), or from a design (a ready-made one or one you saved). Then the guests.

import { api } from "./api.js";
import { ask } from "./ask.js";
import { listPicker } from "./controls.js";
import { actionBar, setBar } from "./frame.js";
import { S } from "./store.js";
import { addTemplateFile, downloadUrl, listTemplates, previewUrl, removeTemplate } from "./templates.js";
import { busy, h, icon } from "./util.js";

const $ = (id) => document.getElementById(id);
let hooks = { enterInvitation: () => {} };

export function initNew(opts) {
  hooks = { ...hooks, ...opts };
  $("newBack").innerHTML = icon("back");
}

export async function showNew() {
  S.st = null;
  $("app").hidden = true;
  $("home").hidden = true;
  $("newPage").hidden = false;
  document.title = "New invitation | InviteKit";

  const choice = { kind: null, file: null, template: null }; // what the invitation starts from
  let nameTyped = false;
  const name = h("input", { class: "input input--big", placeholder: "e.g. Patel wedding", autocomplete: "off", "aria-label": "Name of the invitation" });
  name.addEventListener("input", () => { nameTyped = name.value.trim() !== ""; refresh(); });
  const error = h("p", { class: "form-error", role: "alert", hidden: true });
  const create = h("button", { type: "button", class: "btn btn--primary", text: "Create the invitation", "aria-describedby": "newWhy" });
  const why = h("p", { class: "guide", id: "newWhy", role: "status" }); // what is still missing

  // ---- your card (PDF)
  const pdfInput = h("input", { type: "file", accept: ".pdf,application/pdf", hidden: true });
  const pdfName = h("span", { class: "choice__file" });
  const pdfLook = h("span", { class: "choice__icon", html: icon("card") }); // the card's first page once chosen
  const pdfHint = h("span", { class: "choice__hint", text: "The card from your designer, without names. Click to choose it, or drop it here." });
  const pdfBox = h("button", { type: "button", class: "choice choice--pdf", "aria-pressed": "false" },
    pdfLook,
    h("span", { class: "choice__title", text: "Your card (PDF)" }),
    pdfHint,
    pdfName);
  let looking = 0; // the newest preview asked for; older answers are dropped
  pdfBox.addEventListener("click", () => { pdfInput.value = ""; pdfInput.click(); });
  pdfInput.addEventListener("change", () => pdfInput.files[0] && pickPdf(pdfInput.files[0]));
  for (const ev of ["dragenter", "dragover"]) pdfBox.addEventListener(ev, (e) => { e.preventDefault(); pdfBox.classList.add("is-over"); });
  for (const ev of ["dragleave", "drop"]) pdfBox.addEventListener(ev, () => pdfBox.classList.remove("is-over"));
  pdfBox.addEventListener("drop", (e) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (!file) return;
    if (/\.invitekit$/i.test(file.name)) addDesign(file);
    else pickPdf(file);
  });

  function pickPdf(file) {
    if (!/\.pdf$/i.test(file.name)) {
      showError("The card must be a PDF file.");
      return;
    }
    showError("");
    Object.assign(choice, { kind: "pdf", file, template: null });
    pdfName.textContent = file.name;
    if (!nameTyped) name.value = file.name.replace(/\.pdf$/i, "").replace(/[_-]+/g, " ").trim();
    refresh();
    showPdf(file);
  }

  // The chosen card itself, small: its first page, how many pages and how big, so a wrong file
  // (last year's card, the version with names) is seen before anything is made from it.
  async function showPdf(file) {
    const mine = ++looking;
    pdfBox.classList.add("has-file");
    pdfLook.className = "choice__look is-loading";
    pdfLook.replaceChildren();
    pdfHint.textContent = "Reading the card…";
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await api.form("/api/pdf-preview", fd);
      if (mine !== looking) return;
      pdfLook.className = "choice__look";
      pdfLook.replaceChildren(h("img", { src: `data:image/png;base64,${res.png}`, alt: `First page of ${file.name}` }));
      pdfHint.replaceChildren(
        h("span", { text: `${res.pages === 1 ? "1 page" : `${res.pages} pages`} · ${res.size}` }),
        h("span", { class: "choice__again", text: "Choose another PDF" }));
    } catch (e) {
      if (mine !== looking) return;
      clearPdf();
      showError(e.errors ? e.errors.join(" ") : String(e));
    }
  }

  function clearPdf() {
    looking++;
    if (choice.kind === "pdf") Object.assign(choice, { kind: null, file: null });
    pdfBox.classList.remove("has-file");
    pdfLook.className = "choice__icon";
    pdfLook.innerHTML = icon("card");
    pdfHint.textContent = "The card from your designer, without names. Click to choose it, or drop it here.";
    pdfName.textContent = "";
    refresh();
  }

  // ---- a saved design
  const designs = h("ul", { class: "designs", "aria-label": "Designs" });
  const designInput = h("input", { type: "file", accept: ".invitekit", hidden: true });
  designInput.addEventListener("change", () => designInput.files[0] && addDesign(designInput.files[0]));
  const designWhere = h("p", { class: "insp__note" });

  async function addDesign(file) {
    try {
      const res = await addTemplateFile(file);
      await drawDesigns(res.file);
    } catch (e) {
      showError(e.errors ? e.errors.join(" ") : String(e));
    }
  }

  async function drawDesigns(select = null) {
    let res;
    try {
      res = await listTemplates();
    } catch {
      res = { templates: [], folder: "templates" };
    }
    const saved = res.templates.filter((t) => !t.ready_made).length;
    designWhere.textContent = saved ? `Your saved designs are kept in ${res.folder}.` : "";
    const cards = res.templates.map((t) => {
      const pick = h("button", { type: "button", class: "design__pick", "aria-pressed": "false",
        title: t.ready_made ? `${t.name}: comes with InviteKit. Change every word in the Design step.` : t.columns.length ? `Guest list: ${t.columns.join(", ")}` : t.name },
        h("img", { src: previewUrl(t), alt: "", loading: "lazy" }),
        t.ready_made ? h("span", { class: "design__tag", text: "Ready-made" }) : null,
        h("span", { class: "design__name", text: t.name }),
        h("span", { class: "design__desc", text: t.description || (t.columns.length ? `Uses ${t.columns.join(", ")}` : "") }));
      pick.addEventListener("click", () => {
        Object.assign(choice, { kind: "template", template: t, file: null });
        clearPdf();
        if (!nameTyped) name.value = "";
        refresh();
        name.focus();
      });
      // rare things for one design sit behind ⋯, with words, like the cards on the home page
      const tools = h("button", {
        type: "button", class: "iconbtn iconbtn--small design__more", html: icon("more"), "aria-haspopup": "listbox",
        title: `More for ${t.name}`, "aria-label": t.ready_made ? `More for ${t.name}: download the file` : `More for ${t.name}: download the file, remove`,
      });
      tools.addEventListener("click", () => listPicker(tools, {
        label: `More for ${t.name}`, search: false,
        items: [
          { value: "download", label: "Download the file", hint: "To give the design to someone" },
          ...(t.ready_made ? [] : [{ value: "remove", label: "Remove…", hint: "Invitations made from it are not touched" }]),
        ],
        onPick: async (v) => {
          if (v === "download") {
            location.href = downloadUrl(t);
            return;
          }
          if (!(await ask({ title: `Remove the saved design ${t.name}?`, body: "Invitations made from it are not touched.", action: "Remove design" }))) return;
          await removeTemplate(t).catch(() => {});
          if (choice.template && choice.template.file === t.file) Object.assign(choice, { kind: null, template: null });
          drawDesigns();
        },
      }));
      const li = h("li", { class: "design" }, pick, tools);
      li.dataset.file = t.file;
      return li;
    });
    const add = h("li", { class: "design design--add" },
      h("button", { type: "button", class: "design__pick", onclick: () => { designInput.value = ""; designInput.click(); } },
        h("span", { class: "design__plus", html: icon("upload") }),
        h("span", { class: "design__name", text: "Add a design file" }),
        h("span", { class: "design__desc", text: "An .invitekit file, e.g. from a designer" })));
    designs.replaceChildren(...cards, add);
    if (select) {
      const t = res.templates.find((x) => x.file === select);
      if (t) Object.assign(choice, { kind: "template", template: t, file: null });
    }
    refresh();
  }

  // ---- what is chosen, and creating it
  function refresh() {
    pdfBox.setAttribute("aria-pressed", String(choice.kind === "pdf"));
    designs.querySelectorAll(".design").forEach((li) => {
      const on = choice.kind === "template" && choice.template && li.dataset.file === choice.template.file;
      li.querySelector(".design__pick").setAttribute("aria-pressed", String(Boolean(on)));
    });
    const label = name.value.trim() || (choice.template ? choice.template.name : "");
    create.disabled = !choice.kind || !label;
    why.textContent = !choice.kind ? "Choose your card or a design first." : !label ? "Give the invitation a name." : "";
    create.textContent = choice.kind === "template" ? `Create from ${choice.template.name}` : "Create the invitation";
  }

  function showError(message) {
    error.textContent = message;
    error.hidden = !message;
  }

  create.addEventListener("click", async () => {
    showError("");
    const done = busy(create, "Creating…");
    const label = name.value.trim() || (choice.template ? choice.template.name : "");
    try {
      let st;
      if (choice.kind === "pdf") {
        const fd = new FormData();
        fd.append("name", label);
        fd.append("template", choice.file);
        st = await api.form("/api/new", fd);
      } else {
        st = await api.post("/api/templates/use", { file: choice.template.file, name: label });
      }
      hooks.enterInvitation(st, "guests"); // the guests come next
    } catch (e) {
      done();
      showError(e.errors ? e.errors.join(" ") : String(e));
      refresh();
    }
  });
  name.addEventListener("keydown", (e) => { if (e.key === "Enter" && !create.disabled) create.click(); });

  $("newBody").replaceChildren(h("div", { class: "pagebody pagebody--new" },
    h("h1", { class: "page__title", text: "New invitation" }),
    h("p", { class: "page__lead", text: "Start from your own card, or from a design: a ready-made one or one you saved before. Next you add the guests." }),
    h("div", { class: "newpage__choices" },
      h("section", { class: "newpage__col", "aria-label": "From your card" }, pdfBox, pdfInput),
      h("p", { class: "newpage__or", text: "or" }),
      h("section", { class: "newpage__col", "aria-labelledby": "designsTitle" },
        h("h2", { class: "newpage__h", id: "designsTitle", text: "A design" }),
        h("p", { class: "insp__note", text: "A card with its boxes already placed. Change any of its words in the Design step, in any language." }),
        designs, designInput, designWhere)),
    h("label", { class: "field newpage__name" }, h("span", { class: "field__label", text: "Name of the invitation" }), name),
    error));
  setBar($("newBody"), actionBar({ guide: why, extra: [h("a", { class: "btn", href: "#/", text: "Cancel" })], primary: create }));
  await drawDesigns();
  $("newBody").focus({ preventScroll: true });
}
