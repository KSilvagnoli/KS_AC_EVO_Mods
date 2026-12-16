/**
 * Finds everything on the page that has no tip. The app never loads this file. In the browser's console:
 *   (await import("/js/tip_check.js")).findGaps()
 * It looks at all screens at once, also the ones that aren't open, but only at what is drawn now:
 * run it with a job running, with a car opened in the garage, and so on.
 */

import { TIPS } from "./tip_texts.js";

const CONTROLS = "button, a[href], input:not([type=hidden]), select, textarea, canvas, summary, [role=button], .nav-item";
/** No tip on purpose. */
const SKIP = [
  ".tip-box, .tip-ring, .toast-container",
  "h1, h2, .section-lbl, .sum-group-title, .lap-log-sep", // headings
  ".mini-empty, .empty-state, .panel-hint, .rp-note, .set-note, .ps-tip, .gar-starter-intro", // these are explanations themselves
  ".cr-note, .cr-hint, .gd-note, .fm-note, .fm-hint, .fm-kicker, .fm-meta",
  ".rp-offline, .vector-loading",
].join(", ");

export function findGaps(root = document.body) {
  const gaps = [];
  const look = (el, what) => {
    if (el.closest(SKIP)) return;
    const key = el.closest("[data-tip]")?.dataset.tip;
    if (key && TIPS[key]) return;
    const screen = el.closest(".screen")?.id || "everywhere";
    gaps.push(`${screen}: ${what} ${el.tagName.toLowerCase()}#${el.id || "-"}.${el.getAttribute("class") || "-"} "${el.textContent.trim().slice(0, 40)}"${key ? ` unknown key ${key}` : ""}`);
  };
  for (const el of root.querySelectorAll(CONTROLS)) look(el, "control");
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const el = node.parentElement;
    if (!/\d/.test(node.nodeValue) || el.closest(`script, style, option, ${CONTROLS}`)) continue;
    look(el, "number");
  }
  for (const el of root.querySelectorAll("[title]")) gaps.push(`native title on ${el.tagName.toLowerCase()}#${el.id}`);
  return [...new Set(gaps)];
}
