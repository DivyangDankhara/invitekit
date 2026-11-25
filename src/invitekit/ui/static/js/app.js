// InviteKit: the frame around the pages. Home, then one invitation in four steps, each its own
// page with its own address: Guests, Design, Review & make, Send. Everything saves as you go.

import { api } from "./api.js";
import { initDesign, onDesignKey, showDesign } from "./design.js";
import { guestsPending, initGuests, leaveGuests, showGuests } from "./guests.js";
import { initHome, showHome } from "./home.js";
import { initMake, showMake } from "./make.js";
import { initNew, showNew } from "./newpage.js";
import { openHelp } from "./help.js";
import { STEPS, parseHash, setCurrentFolder, stepHash } from "./router.js";
import { initSend, showSend } from "./send.js";
import { S, emit, flushSync, loadState, on, saveNow, saveSummary } from "./store.js";
import { initTemplates } from "./templates.js";
import { debounce, icon, plural } from "./util.js";

const $ = (id) => document.getElementById(id);
const PAGES = { guests: "pageGuests", design: "pageDesign", make: "pageMake", send: "pageSend" };
const NAMES = { guests: "Guests", design: "Design", make: "Review & make", send: "Send" };
let step = null; // the step on screen

// ---------------------------------------------------------------- messages
let toastTimer = null;
export function toast(message, { error = false } = {}) {
  const t = $("toast");
  t.textContent = message;
  t.classList.toggle("is-error", error);
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, error ? 6000 : 2600);
}

// ---------------------------------------------------------------- moving between pages
/** Write everything that is waiting (before leaving a page, an invitation, or the app). */
async function saveAll() {
  await leaveGuests();
  await flushSync();
  await saveNow();
}

/** The step to open an invitation at: guests first while there are none, else the design. */
function firstStep(st) {
  return st.project.data && st.rows.length ? "design" : "guests";
}

/** Show an invitation the server has just opened (from home, a new PDF, or a template). */
function enterInvitation(st, at) {
  loadState(st);
  setCurrentFolder(st.folder);
  location.hash = stepHash(st.folder, at || firstStep(st));
}

let routing = Promise.resolve();
function route() {
  routing = routing.then(doRoute, doRoute);
  return routing;
}

async function doRoute() {
  const r = parseHash(location.hash);
  // an address that is not a page of InviteKit shows the home page, and says so in the address bar
  if (r.view === "home" && !/^(#\/?)?$/.test(location.hash)) history.replaceState(null, "", "#/");
  if (r.view === "home" || r.view === "new") {
    if (S.st) {
      await saveAll();
      await api.post("/api/close").catch(() => {});
    }
    step = null;
    setCurrentFolder(null);
    if (r.view === "new") {
      await showNew();
      return;
    }
    await showHome();
    $("homeMain").focus({ preventScroll: true });
    return;
  }
  if (!S.st || S.st.path !== r.path) {
    if (S.st) await saveAll();
    try {
      loadState(await api.post("/api/open", { path: r.path }));
    } catch (e) {
      S.openError = e.errors ? e.errors.join(" ") : String(e); // shown on the home page
      location.hash = "#/";
      return;
    }
  } else if (step && step !== r.step) {
    await saveAll();
  }
  setCurrentFolder(S.st.folder);
  showStep(r.step);
}

function showStep(next) {
  step = next;
  $("home").hidden = true;
  $("newPage").hidden = true;
  $("app").hidden = false;
  for (const [name, id] of Object.entries(PAGES)) $(id).hidden = name !== next;
  $("designActions").hidden = next !== "design";
  document.title = `${S.st.name} · ${NAMES[next]} | InviteKit`;
  renderTopbar();
  renderSteps();
  refreshProgress();
  refreshProgress.flush(); // at once, not after the usual short wait
  if (next === "guests") showGuests();
  else if (next === "design") showDesign();
  else if (next === "make") showMake();
  else if (next === "send") showSend();
  // keyboard and screen-reader users land on the new page, unless the page already chose a place
  const page = $(PAGES[next]);
  requestAnimationFrame(() => {
    if (!page.contains(document.activeElement)) page.focus({ preventScroll: true });
  });
}

// ---------------------------------------------------------------- top bar and steps
function renderTopbar() {
  if (!S.st) return;
  $("projName").textContent = S.st.name;
  const save = saveSummary();
  const status = $("saveStatus");
  status.textContent = save.text;
  status.classList.toggle("is-dirty", save.kind === "saving");
  status.classList.toggle("is-error", save.kind === "error");
  $("btnUndo").disabled = !S.history.length;
  $("btnRedo").disabled = !S.future.length;
}

let progress = null;
const refreshProgress = debounce(async () => {
  if (!S.st) return;
  try {
    progress = await api.get("/api/progress");
  } catch {
    return;
  }
  renderSteps();
}, 300);

function stepState(name) {
  const p = progress;
  if (!p) return { text: "", done: false, attention: false };
  if (name === "guests") {
    return p.guests ? { text: plural(p.guests, "guest", "guests"), done: true } : { text: "Add the guests" };
  }
  if (name === "design") {
    return p.fields ? { text: plural(p.fields, "box", "boxes"), done: true } : { text: "Place the names" };
  }
  if (name === "make") {
    const c = p.cards;
    if (p.has_list && !p.guests) return { text: "After the guests" };
    if (!c.total) return { text: "One card" };
    if (c.stale) return { text: `${c.stale} out of date`, attention: true };
    if (c.made === c.total) return { text: `${plural(c.total, "card", "cards")} made`, done: true };
    if (c.made) return { text: `${c.made} of ${c.total} made`, attention: true };
    return { text: "Not made yet" };
  }
  if (p.sending) return { text: "Sending…", attention: true };
  if (!p.sent.total) return { text: "After making" };
  if (p.sent.sent === p.sent.total) return { text: `All ${p.sent.total} sent`, done: true };
  return { text: `${p.sent.sent} of ${p.sent.total} sent` };
}

let shownStep = null; // the step last brought into view in the step bar
function renderSteps() {
  if (!S.st) return;
  document.querySelectorAll("#steps .step").forEach((a) => {
    const name = a.dataset.step;
    const st = stepState(name);
    a.href = stepHash(S.st.folder, name);
    a.setAttribute("aria-current", name === step ? "page" : "false");
    a.classList.toggle("is-done", Boolean(st.done) && name !== step);
    a.classList.toggle("needs-you", Boolean(st.attention));
    a.querySelector(".step__state").textContent = st.text;
    a.title = `${NAMES[name]}${st.text ? `: ${st.text}` : ""}`;
  });
  // on a phone the steps scroll sideways: the step you are on is brought into view when it changes
  const bar = $("steps");
  const now = bar.querySelector('.step[aria-current="page"]');
  if (now && shownStep !== step && bar.clientWidth) { // measured only once the bar is on screen
    if (bar.scrollWidth > bar.clientWidth) bar.scrollLeft += now.getBoundingClientRect().left - bar.getBoundingClientRect().left - (bar.clientWidth - now.offsetWidth) / 2;
    shownStep = step;
  }
  const next = STEPS[STEPS.indexOf("design") + 1];
  $("designNext").href = stepHash(S.st.folder, next);
  // the filled button is the thing to do now: with nothing on the card, that is placing the name
  $("designNext").classList.toggle("btn--primary", S.project.fields.length > 0);
}

// ---------------------------------------------------------------- start
function init() {
  document.querySelectorAll("[data-icon]").forEach((el) => { el.outerHTML = icon(el.dataset.icon); });

  initDesign({ toast });
  initGuests({ toast });
  initMake({ refreshProgress });
  initSend();
  $("btnHelp").innerHTML = icon("help");
  $("btnHelp").addEventListener("click", () => openHelp($("btnHelp"), step));
  initHome({ enterInvitation });
  initNew({ enterInvitation });
  initTemplates({ toast });

  on((parts) => {
    if (!S.st) return;
    if (parts.has("topbar") || parts.has("all") || parts.has("sync")) renderTopbar();
    if (parts.has("progress") || parts.has("sync")) refreshProgress();
  });

  $("skipLink").addEventListener("click", () => {
    const target = step ? (step === "design" ? $("main") : $(PAGES[step])) : !$("newPage").hidden ? $("newBody") : $("homeMain");
    target.focus();
  });
  document.addEventListener("keydown", (e) => {
    if (step === "design" && !$("app").hidden) onDesignKey(e);
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); saveAll(); }
  });
  window.addEventListener("beforeunload", (e) => {
    if (S.dirty || guestsPending()) { e.preventDefault(); e.returnValue = ""; }
  });
  window.addEventListener("hashchange", route);

  api.get("/api/workspace").then(async (ws) => {
    S.ws = ws;
    // a bare address: carry on with the invitation that is open, or show home
    if (parseHash(location.hash).view === "home" && ws.current && location.hash !== "#/") {
      const folder = ws.current.includes("/") ? ws.current.slice(0, ws.current.lastIndexOf("/")) : ".";
      history.replaceState(null, "", stepHash(folder, "design"));
    }
    route();
  }).catch((e) => { document.body.textContent = e.errors ? e.errors.join(" ") : String(e); });
}

init();
