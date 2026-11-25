// The frame every page shares: a bar fixed to the bottom. On its left, the sentence that says what
// to do now; on its right, the one main button, with quieter buttons beside it. A person learns
// once where the next action is.

import { h } from "./util.js";

/** guide: element(s) for the sentence; start: something at the far left, away from the main button
 *  (Stop sending); extra: quieter buttons; primary: the one main button. bar.buttons holds the buttons. */
export function actionBar({ guide = [], start = null, extra = [], primary = null } = {}) {
  const buttons = h("div", { class: "actionbar__buttons" }, ...[...extra, primary].filter(Boolean));
  const bar = h("footer", { class: "actionbar" }, h("div", { class: "actionbar__in" },
    ...[start, h("div", { class: "actionbar__guide" }, ...[].concat(guide).filter(Boolean)), buttons].filter(Boolean)));
  bar.buttons = buttons;
  return bar;
}

/** Puts the bar at the bottom of a page, in place of the one that was there. */
export function setBar(page, bar) {
  for (const old of page.querySelectorAll(":scope > .actionbar")) old.remove();
  if (bar) page.append(bar);
  return bar;
}
