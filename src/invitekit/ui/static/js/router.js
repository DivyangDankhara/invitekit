// Page addresses, so the browser's Back, Forward and refresh work:
//   #/                        your invitations (home)
//   #/new                     a new invitation: from a PDF card or a design (ready-made or saved)
//   #/i/<folder>/<step>       one invitation; step = guests | design | make | send

export const STEPS = ["guests", "design", "make", "send"];

export function parseHash(hash) {
  const parts = String(hash || "").replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts.length === 1 && parts[0] === "new") return { view: "new" };
  if (parts[0] !== "i" || parts.length < 3 || !STEPS.includes(parts[parts.length - 1])) return { view: "home" };
  const folder = parts.slice(1, -1).join("/");
  return { view: "step", folder, step: parts[parts.length - 1], path: folder === "." ? "project.yaml" : `${folder}/project.yaml` };
}

export function stepHash(folder, step) {
  return `#/i/${String(folder || ".").split("/").map(encodeURIComponent).join("/")}/${step}`;
}

/** The first step that still needs the person: where an invitation opens from the home page.
 *  s is the invitation's summary (guests, fields, cards made and out of date, cards sent). */
export function stepThatNeedsWork(s) {
  if (!s || !s.guests) return "guests";
  if (!s.fields) return "design";
  const c = s.cards || {};
  if (c.total && (c.stale || c.made < c.total)) return "make";
  return "send";
}

let current = { folder: null };
export function setCurrentFolder(folder) {
  current.folder = folder;
}

/** Go to another step of the open invitation. */
export function goStep(step) {
  if (current.folder !== null) location.hash = stepHash(current.folder, step);
}

export function goHome() {
  location.hash = "#/";
}
