/**
 * EifelRP — tips: what a button, switch or number does, in one plain sentence.
 * The sentences are in tip_texts.js. Anything on the page that carries data-tip="some.key" has a tip.
 *
 * Mouse: rest the pointer on it. Keyboard: Tab to it. Touch: the "?" button switches on explain
 * mode, where a tap shows the tip and presses nothing, until "Done".
 *
 * Everything is listened for once, on the whole page, because most screens are drawn again and again.
 * Nothing runs while no tip is showing, and nothing ever runs per frame.
 */

import { TIPS } from "./tip_texts.js";
import { fmtMass, unitText } from "./units.js";

const REST_MS = 450; // how long the pointer rests before a tip comes up
const NEXT_MS = 80; // going straight from one tip to the next
const WARM_MS = 400;
const REDRAW_MS = 150; // time for a redrawn screen to put the same thing back
const GAP = 8;
const TAP_SLOP = 12;
const ROAM = 24;

/** Puts a tip on an element built in JavaScript, and hands the element back. */
export function tip(el, key) {
  if (el) el.dataset.tip = key;
  return el;
}

const textFor = (key) => unitText(TIPS[key]).replace(/(\d+) kg\b/g, (_, kg) => fmtMass(kg));

/** `frame` is what a tip must stay inside; `button` switches explain mode on and off. */
export function createTips({ frame, button = null }) {
  const box = document.createElement("div");
  box.id = "tip-box";
  box.className = "tip-box";
  box.setAttribute("role", "tooltip");
  const ring = document.createElement("div");
  ring.className = "tip-ring";
  document.body.append(ring, box);

  let on = true;
  let explaining = false;
  let shown = null; // { el, key, how, top, left, big, described }
  let wanted = null; // the same, while the pointer still has to rest on it
  let timer = 0;
  let redrawTimer = 0;
  let mutedKey = ""; // just pressed: stay quiet until the pointer has been somewhere else
  let byKeyboard = false;
  let hiddenAt = -WARM_MS;
  let x = 0;
  let y = 0;
  let down = null;

  const anchorOf = (el) => {
    const found = el?.closest?.("[data-tip]");
    return found && TIPS[found.dataset.tip] ? found : null;
  };

  const inside = (r) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;

  /** What is under the pointer, including fields and greyed-out buttons that let a tap through. */
  function anchorAtPoint() {
    const el = document.elementFromPoint(x, y);
    const through = [...(el?.querySelectorAll("input, select, textarea, :disabled") ?? [])].find((f) => inside(f.getBoundingClientRect()));
    return anchorOf(through) ?? anchorOf(el);
  }

  // --- Showing ---
  function visibleRect(el) {
    const f = frame.getBoundingClientRect();
    const r = el.getBoundingClientRect();
    return {
      f,
      r,
      top: Math.max(r.top, f.top),
      bottom: Math.min(r.bottom, f.bottom),
      left: Math.max(r.left, f.left),
      right: Math.min(r.right, f.right),
    };
  }

  const isBig = (v) => v.bottom - v.top > (v.f.bottom - v.f.top) * 0.4;

  function place(v, big) {
    const { f } = v;
    box.style.maxWidth = `${Math.min(280, f.width - 2 * GAP)}px`;
    const w = box.offsetWidth;
    const h = box.offsetHeight;
    // On something as big as the map the tip belongs to the pointer, not to the edge of the map.
    const top = big ? y - 12 : v.top;
    const bottom = big ? y + 20 : v.bottom;
    const mid = big ? x : (v.left + v.right) / 2;
    const below = bottom + GAP;
    const above = top - GAP - h;
    const fitsBelow = below + h <= f.bottom - GAP;
    const fitsAbove = above >= f.top + GAP;
    const under = fitsBelow && (!fitsAbove || v.f.bottom - bottom > h + 40);
    const want = under || !fitsAbove ? below : above;
    box.style.top = `${Math.round(Math.max(f.top + GAP, Math.min(want, f.bottom - GAP - h)))}px`;
    box.style.left = `${Math.round(Math.max(f.left + GAP, Math.min(mid - w / 2, f.right - GAP - w)))}px`;
  }

  function describe(el) {
    const before = el.getAttribute("aria-describedby");
    el.setAttribute("aria-describedby", before ? `${before} ${box.id}` : box.id);
    return () => (before ? el.setAttribute("aria-describedby", before) : el.removeAttribute("aria-describedby"));
  }

  function show(el, key, how) {
    stopWaiting();
    shown?.undescribe();
    const v = visibleRect(el);
    const big = isBig(v);
    box.textContent = textFor(key);
    place(v, big);
    box.classList.add("on");
    // A slider's tip sits on the card around it, but a screen reader is on the slider itself.
    const field = how === "focus" && el.contains(document.activeElement) ? document.activeElement : el;
    shown = { el, key, how, top: v.r.top, left: v.r.left, big, x, y, undescribe: describe(field) };
    const ringed = how !== "hover" && !big && key !== "tips.none";
    ring.classList.toggle("on", ringed);
    if (ringed) {
      Object.assign(ring.style, {
        top: `${v.top - 2}px`,
        left: `${v.left - 2}px`,
        width: `${v.right - v.left + 4}px`,
        height: `${v.bottom - v.top + 4}px`,
      });
    }
    redraws.observe(document.body, { childList: true, subtree: true });
  }

  function stopWaiting() {
    clearTimeout(timer);
    wanted = null;
  }

  function hide() {
    stopWaiting();
    clearTimeout(redrawTimer);
    redrawTimer = 0;
    if (!shown) return;
    redraws.disconnect();
    shown.undescribe();
    shown = null;
    hiddenAt = performance.now();
    box.classList.remove("on");
    ring.classList.remove("on");
  }

  // --- Screens that are drawn again under the tip ---
  // The same thing usually comes straight back as a new element: keep the tip, change its owner.
  const redraws = new MutationObserver(() => {
    if (!shown || shown.el.isConnected || redrawTimer) return;
    redrawTimer = setTimeout(() => {
      redrawTimer = 0;
      if (!shown || shown.el.isConnected) return;
      const { key, how } = shown;
      const el = how === "focus" ? anchorOf(document.activeElement) : anchorAtPoint();
      if (el?.dataset.tip === key) show(el, key, how);
      else hide();
    }, REDRAW_MS);
  });

  // --- Mouse ---
  function wait(el, key, big) {
    stopWaiting();
    const warm = !big && (shown || performance.now() - hiddenAt < WARM_MS);
    wanted = { el, key, big };
    timer = setTimeout(() => {
      const target = el.isConnected ? el : anchorAtPoint();
      if (target?.dataset.tip === key) show(target, key, "hover");
      else stopWaiting();
    }, warm ? NEXT_MS : REST_MS);
  }

  document.addEventListener("pointerover", (ev) => {
    if (!on || explaining || ev.pointerType !== "mouse" || ev.buttons) return;
    x = ev.clientX;
    y = ev.clientY;
    const el = anchorOf(ev.target);
    const key = el?.dataset.tip;
    if (key !== mutedKey) mutedKey = "";
    if (!key) {
      hide();
      return;
    }
    if (key === mutedKey) return;
    if (shown?.key === key) {
      // Redrawn in place keeps the tip where it is; the next row of a list moves it along.
      if (shown.el !== el) show(el, key, "hover");
      return;
    }
    if (wanted?.key === key && !wanted.el.isConnected) {
      wanted.el = el;
      return;
    }
    if (wanted?.el === el) return;
    const big = isBig(visibleRect(el));
    if (shown) hide();
    wait(el, key, big);
  });

  document.addEventListener(
    "pointermove",
    (ev) => {
      if (ev.pointerType !== "mouse") return;
      x = ev.clientX;
      y = ev.clientY;
      if (wanted?.big) wait(wanted.el, wanted.key, true);
      else if (shown?.big && !explaining && Math.hypot(x - shown.x, y - shown.y) > ROAM) {
        mutedKey = shown.key;
        hide();
      }
    },
    { passive: true }
  );

  function pressed(ev) {
    byKeyboard = false;
    if (explaining) return;
    mutedKey = anchorOf(ev.target)?.dataset.tip ?? "";
    hide();
  }

  // --- Keyboard ---
  document.addEventListener("focusin", (ev) => {
    if (!on || explaining || !byKeyboard) return;
    const el = anchorOf(ev.target);
    if (el) show(el, el.dataset.tip, "focus");
    else hide();
  });
  document.addEventListener("focusout", () => {
    if (shown?.how === "focus") hide();
  });

  window.addEventListener(
    "keydown",
    (ev) => {
      if (ev.key === "Escape" && (shown || explaining)) {
        ev.preventDefault();
        ev.stopImmediatePropagation();
        if (explaining) setExplaining(false);
        else hide();
        return;
      }
      byKeyboard = true;
      if (explaining) {
        if (ev.key !== "Tab") ev.stopImmediatePropagation();
      } else if (ev.key !== "Tab" && !["Shift", "Control", "Alt", "Meta"].includes(ev.key)) hide();
    },
    true
  );

  // --- Anything that moves the page away under the tip ---
  document.addEventListener(
    "scroll",
    (ev) => {
      if (!shown?.el.isConnected || !ev.target.contains(shown.el)) return;
      const r = shown.el.getBoundingClientRect();
      if (Math.abs(r.top - shown.top) > 2 || Math.abs(r.left - shown.left) > 2) hide();
    },
    { capture: true, passive: true }
  );
  window.addEventListener("resize", hide);
  window.addEventListener("blur", hide);
  document.documentElement.addEventListener("pointerleave", (ev) => {
    if (ev.pointerType === "mouse" && shown?.how !== "explain") hide();
  });

  // --- Explain mode: a tap explains and presses nothing ---
  function setExplaining(next) {
    if (!button || next === explaining) return;
    hide();
    explaining = next;
    document.body.classList.toggle("tips-explain", next);
    button.textContent = next ? "Done" : "?";
    button.setAttribute("aria-label", next ? "Done, stop explaining" : "Explain this screen");
    button.setAttribute("aria-pressed", String(next));
    box.setAttribute("role", next ? "status" : "tooltip");
    if (next) show(button, "tips.start", "explain");
    else mutedKey = "tips.button";
  }

  function explain(el) {
    if (el) show(el, el.dataset.tip, "explain");
    else {
      const bare = document.elementFromPoint(x, y);
      if (bare) show(bare, "tips.none", "explain");
    }
  }

  function swallow(ev) {
    if (!explaining || !ev.isTrusted || button.contains(ev.target)) return;
    ev.stopImmediatePropagation();
    if (ev.type === "pointerdown") down = ev.isPrimary ? { x: ev.clientX, y: ev.clientY } : null;
    else if (ev.type === "pointerup") {
      // A swipe ends in pointercancel instead, so lists can still be scrolled.
      const tapped = down && Math.hypot(ev.clientX - down.x, ev.clientY - down.y) < TAP_SLOP;
      down = null;
      if (!tapped) return;
      x = ev.clientX;
      y = ev.clientY;
      explain(anchorAtPoint());
    } else if (!ev.type.startsWith("touch")) {
      ev.preventDefault();
      // Enter or the space bar on the thing that has the focus
      if (ev.type === "click" && ev.detail === 0) explain(anchorOf(ev.target));
    }
  }
  for (const type of ["pointerdown", "pointerup", "mousedown", "mouseup", "touchstart", "touchend", "click", "dblclick", "contextmenu"]) {
    window.addEventListener(type, swallow, { capture: true, passive: type.startsWith("touch") });
  }
  window.addEventListener("pointerdown", pressed, true);
  window.addEventListener("click", pressed, true);

  button?.addEventListener("click", () => setExplaining(!explaining));

  return {
    hide,
    /** The Tips switch in Settings. */
    setOn(next) {
      if (next === on) return;
      on = next;
      setExplaining(false);
      hide();
      document.body.classList.toggle("tips-off", !on);
    },
    /** Ends explain mode; true when it was on, so "back" does only that. */
    stopExplaining() {
      const was = explaining;
      setExplaining(false);
      return was;
    },
  };
}
