// Choosing where the cards are saved. A web page cannot hand a real folder to InviteKit, so
// InviteKit lists the folders of this computer itself: Desktop, Documents, drives, and the folders
// inside them. You can make a new folder, then save the cards there; the cards already made and the
// record of who was sent theirs come along.

import { api } from "./api.js";
import { S, emit, flushSync } from "./store.js";
import { busy, h, icon, plural } from "./util.js";

const $ = (id) => document.getElementById(id);
let open = null; // the chooser on screen, if any

/** The full path of the cards' folder, as shown in the page. */
export function outputPath() {
  return (S.st && S.st.output_path) || (S.project && S.project.output && S.project.output.folder) || "output";
}

/** A line saying where the cards go, with a button to change it. */
export function outputFolderLine({ label = "Saved in", button = "Change…" } = {}) {
  return h("div", { class: "folderline" },
    label ? h("span", { class: "folderline__label", text: label }) : null,
    h("span", { class: "folderline__path", "data-output-path": "", text: outputPath(), title: outputPath() }),
    h("button", { type: "button", class: "btn btn--small folderline__btn", html: `${icon("folder")}${button}`, onclick: () => chooseOutputFolder() }));
}

/** Shows the chooser. Resolves with { folder, path, moved } once the cards' folder changed, else null. */
export function chooseOutputFolder() {
  if (open) return open;
  const dlg = $("dlgFolder");
  const body = $("folderBody");
  open = new Promise((resolve) => {
    let at = null; // the folder being looked at
    let firstDraw = true;
    let current = null; // where the cards are now: { path, made }
    let finished = false;
    const finish = (value) => {
      if (finished) return;
      finished = true;
      open = null;
      if (dlg.open) dlg.close();
      resolve(value);
    };
    dlg.addEventListener("close", () => finish(null), { once: true });

    const places = h("div", { class: "folder__places", role: "group", "aria-label": "Places" });
    const up = h("button", { type: "button", class: "iconbtn", title: "Up one folder", "aria-label": "Up one folder", html: icon("back") });
    up.addEventListener("click", () => at && at.parent && go(at.parent));
    const crumbs = h("nav", { class: "folder__crumbs", "aria-label": "Folder" });
    const list = h("ul", { class: "folder__list", "aria-label": "Folders inside" });
    const info = h("p", { class: "folder__info", role: "status" });
    const error = h("p", { class: "form-error", role: "alert", hidden: true });
    const move = h("input", { type: "checkbox", checked: true });
    const moveRow = h("label", { class: "check", hidden: true }, move, h("span", { class: "folder__movetext" }));
    const record = h("p", { class: "insp__note", text: "The record of who was already sent their card always comes along, so nobody gets theirs twice." });
    const use = h("button", { type: "button", class: "btn btn--primary", text: "Save the cards here" });

    // a new folder inside the one shown
    const newName = h("input", { class: "input", placeholder: "Name of the new folder", "aria-label": "Name of the new folder", autocomplete: "off" });
    const newMake = h("button", { type: "button", class: "btn", text: "Make it" });
    const newRow = h("div", { class: "folder__newrow", hidden: true }, newName, newMake);
    const newBtn = h("button", { type: "button", class: "btn", html: `${icon("plus")}New folder` });
    newBtn.addEventListener("click", () => {
      newRow.hidden = !newRow.hidden;
      if (!newRow.hidden) newName.focus();
    });
    const makeNew = async () => {
      const name = newName.value.trim();
      if (!name || !at) return;
      const done = busy(newMake);
      try {
        const res = await api.post("/api/folders/new", { parent: at.path, name });
        newName.value = "";
        newRow.hidden = true;
        await go(res.path);
      } catch (e) {
        showError(e);
      } finally {
        done();
      }
    };
    newMake.addEventListener("click", makeNew);
    newName.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); makeNew(); }
    });

    function showError(e) {
      error.textContent = e ? (e.errors ? e.errors.join(" ") : String(e)) : "";
      error.hidden = !e;
    }

    async function go(path) {
      showError(null);
      list.setAttribute("aria-busy", "true");
      try {
        at = await api.get(`/api/folders${path ? `?path=${encodeURIComponent(path)}` : ""}`);
      } catch (e) {
        showError(e);
        return;
      } finally {
        list.removeAttribute("aria-busy");
      }
      if (at.current) current = at.current;
      draw();
    }

    function draw() {
      places.replaceChildren(...at.places.map((p) => h("button", {
        type: "button", class: "chip folder__place", "aria-pressed": String(p.path === at.path), title: p.path, text: p.label,
        onclick: () => go(p.path),
      })));
      up.disabled = !at.parent;
      crumbs.replaceChildren(...at.crumbs.flatMap((c, i) => [
        i ? h("span", { class: "folder__sep", "aria-hidden": "true", text: "›" }) : null,
        i === at.crumbs.length - 1
          ? h("span", { class: "folder__here", "aria-current": "location", text: c.name })
          : h("button", { type: "button", class: "folder__crumb", text: c.name, onclick: () => go(c.path) }),
      ]).filter(Boolean));
      list.replaceChildren(...at.folders.map((f) => h("li", {},
        h("button", { type: "button", class: "folder__item", html: icon("folder"), onclick: () => go(f.path) },
          h("span", { text: f.name })))));
      if (!at.folders.length) list.append(h("li", { class: "folder__empty", text: "No folders inside. Save the cards here, or make a new folder." }));
      if (at.more) list.append(h("li", { class: "folder__empty", text: `and ${at.more} more` }));
      list.scrollTop = 0;

      const here = current && at.path === current.path;
      const taken = at.used && !here;
      info.className = `folder__info${taken ? " is-warn" : ""}`;
      info.textContent = here ? "The cards are saved in this folder now."
        : taken ? "This folder holds the cards of another invitation. Choose another folder, or make a new one inside it."
          : at.pdfs ? `${plural(at.pdfs, "PDF file is", "PDF files are")} in this folder already; they are not touched.` : "";
      info.hidden = !info.textContent;
      const made = current ? current.made : 0;
      moveRow.hidden = !made || here;
      moveRow.querySelector(".folder__movetext").textContent = `Move the ${plural(made, "card", "cards")} already made into this folder`;
      use.disabled = here || taken;
      use.textContent = here ? "Saved here already" : "Save the cards here";
      if (firstDraw) { // start in the list of folders, where the choosing happens
        firstDraw = false;
        (list.querySelector("button") || (use.disabled ? up : use)).focus();
      }
    }

    use.addEventListener("click", async () => {
      if (!at) return;
      const done = busy(use, move.checked ? "Moving the cards…" : "Saving…");
      showError(null);
      await flushSync(); // the latest settings are what gets saved with the new folder
      try {
        const res = await api.post("/api/output-folder", { path: at.path, move: move.checked });
        applied(res);
        finish(res);
      } catch (e) {
        done();
        showError(e);
      }
    });

    body.replaceChildren(
      h("h2", { class: "dialog__title", id: "dlgFolderTitle", text: "Where to save the cards" }),
      h("p", { class: "dialog__lead", text: "Open the folder you want, or make a new one, then press Save the cards here." }),
      places,
      h("div", { class: "folder__bar" }, up, crumbs),
      list,
      h("div", { class: "folder__new" }, newBtn, newRow),
      info, moveRow, record, error,
      h("div", { class: "dialog__actions" },
        h("button", { type: "button", class: "btn", text: "Cancel", onclick: () => finish(null) }),
        use));
    dlg.showModal();
    go("");
  });
  return open;
}

/** The server moved the cards and saved project.yaml: show the new folder everywhere. */
function applied(res) {
  const set = (p) => { p.output = { ...(p.output || {}), folder: res.folder }; return p; };
  set(S.project);
  // undo must not take the cards back to a folder they are no longer in
  S.history = S.history.map((j) => JSON.stringify(set(JSON.parse(j))));
  S.future = S.future.map((j) => JSON.stringify(set(JSON.parse(j))));
  S.st.output_path = res.path;
  document.querySelectorAll("[data-output-path]").forEach((el) => { el.textContent = res.path; el.title = res.path; });
  emit("progress", "output-folder");
}
