/**
 * EifelOS on a real phone: full-screen layout, touch on the map, staying connected through sleep
 * and Wi-Fi drops, and the settings that belong to this one phone (sound, text size, keeping the
 * screen on). On the PC, in the overlay and in a browser, none of this is active; there it only
 * draws the Real Phone card in Settings.
 */

import { createPhoneList } from "./real_phones.js";
import { tip } from "./tips.js";

const params = new URLSearchParams(window.location.search);
const onThisPc = ["127.0.0.1", "localhost"].includes(window.location.hostname);

/** `?phone=1` shows the real phone layout in a browser on the PC. */
export const isRealPhone = params.get("shell") !== "1" && (!onThisPc || params.has("phone"));

if (isRealPhone) document.body.classList.add("real-phone");

const STORE_KEY = "eifelrp.phone";
/** Saved on this phone, not on the PC. Sound starts off: the PC already speaks. */
const OWN_DEFAULTS = {
  text_scale: 1.2,
  sound_alerts: true,
  alert_sound: "off",
  alert_volume: 0.75,
  gps_voice: false,
  gps_voice_volume: 0.85,
  gps_voice_name: "female",
  tips: true,
};
const SILENT_MS = 4000; // the PC sends something at least twice a second
const HOLD_MS = 500;
const ZOOM_MIN = 0.08;
const ZOOM_MAX = 4.5;

export function createRealPhone({ state, apiReq, showNotif, reconnect, goBack, unlockAudio, cancelMapDrag, mapCanvas, pMap }) {
  const host = document.getElementById("set-phones");

  if (!isRealPhone) {
    const list = createPhoneList({ host, apiReq, showNotif });
    return {
      keeps: () => false,
      applyOwnSettings() {},
      connecting() {},
      heard() {},
      lost() {},
      phonesChanged: list.refresh,
    };
  }

  // --- Settings of this phone ---
  const saved = loadSaved();
  const own = { ...OWN_DEFAULTS, ...saved.own };
  let keepAwake = Boolean(saved.keepAwake);

  function loadSaved() {
    try {
      return JSON.parse(localStorage.getItem(STORE_KEY)) || {};
    } catch {
      return {};
    }
  }

  function save() {
    try {
      localStorage.setItem(STORE_KEY, JSON.stringify({ own, keepAwake }));
    } catch {
      // private browsing: the choice lasts until the page closes
    }
  }

  // --- Keeping the screen on ---
  // Browsers allow the proper way (wakeLock) only over HTTPS. Over HTTP a silent video does it.
  let wakeLock = null;
  let video = null;

  async function holdAwake() {
    if (!keepAwake || document.visibilityState !== "visible") return;
    if (navigator.wakeLock) {
      if (!wakeLock || wakeLock.released) wakeLock = await navigator.wakeLock.request("screen").catch(() => null);
      return;
    }
    if (!video) {
      video = document.createElement("video");
      video.className = "rp-awake";
      video.playsInline = true;
      // Safari only plays a file from a server that can send parts of it, so hand it over whole.
      const blob = await fetch("/awake.mp4").then((res) => res.blob()).catch(() => null);
      if (!blob) {
        video = null;
        return;
      }
      video.src = URL.createObjectURL(blob);
      // Restarting by hand: a video marked as a loop does not keep an iPhone awake.
      video.addEventListener("timeupdate", () => {
        if (video.currentTime > 8) video.currentTime = 0.5;
      });
      document.body.prepend(video);
    }
    if (video.paused && keepAwake) await video.play().catch(() => {});
  }

  function releaseAwake() {
    wakeLock?.release().catch(() => {});
    wakeLock = null;
    video?.pause();
  }

  // --- Settings rows ---
  function row(tipKey, label, value, onClick, cls = "") {
    const btn = tip(document.createElement("button"), tipKey);
    btn.type = "button";
    btn.className = `set-row nav-item ${cls}`;
    const name = document.createElement("span");
    name.textContent = label;
    const val = document.createElement("strong");
    val.textContent = value;
    btn.append(name, val);
    btn.addEventListener("click", onClick);
    return btn;
  }

  let forgetArmed = 0;

  function renderSettings() {
    const standalone = navigator.standalone || window.matchMedia("(display-mode: standalone)").matches;
    const rows = [
      row("phones.awake", "Keep Screen On", keepAwake ? "ON" : "OFF", () => {
        keepAwake = !keepAwake;
        save();
        if (keepAwake) holdAwake();
        else releaseAwake();
        renderSettings();
      }),
    ];
    if (document.fullscreenEnabled && !standalone) {
      rows.push(
        row("phones.full_screen", "Full Screen", document.fullscreenElement ? "ON" : "OFF", () => {
          const change = document.fullscreenElement
            ? document.exitFullscreen()
            : document.documentElement.requestFullscreen({ navigationUI: "hide" });
          change?.catch(() => {});
        })
      );
    }
    rows.push(
      row("phones.forget", "Forget This Phone", forgetArmed ? "Confirm?" : "Unpair ›", async () => {
        if (!forgetArmed) {
          forgetArmed = setTimeout(() => {
            forgetArmed = 0;
            renderSettings();
          }, 3500);
          renderSettings();
          return;
        }
        await apiReq("POST", "/api/pair/forget", {}).catch((err) => showNotif("Not Unpaired", err.message, "!"));
        window.location.replace("/pair.html");
      })
    );
    const note = document.createElement("p");
    note.className = "rp-note";
    note.textContent = "Sound, text size and Keep Screen On are for this phone only. Everything else is shared with the phone on the PC.";
    host.replaceChildren(...rows, note);
  }
  document.addEventListener("fullscreenchange", renderSettings);
  renderSettings();

  // --- Staying connected ---
  let lastHeard = performance.now();
  const banner = document.createElement("div");
  banner.className = "rp-offline hidden";
  banner.setAttribute("role", "status");
  banner.textContent = "No connection to your PC. Trying again…";
  document.getElementById("phone-screen").append(banner);

  function wake() {
    if (document.visibilityState !== "visible") return;
    holdAwake();
    // A phone that slept often still believes in its old connection. Don't wait for it.
    if (performance.now() - lastHeard > 1500) reconnect();
  }
  document.addEventListener("visibilitychange", wake);
  window.addEventListener("pageshow", wake);
  window.addEventListener("online", wake);
  setInterval(() => {
    if (document.visibilityState === "visible" && performance.now() - lastHeard > SILENT_MS) {
      banner.classList.remove("hidden");
      reconnect();
    }
  }, 1000);

  // Browsers allow sound and video only after a touch.
  document.addEventListener("click", () => {
    if (own.gps_voice || own.alert_sound !== "off") unlockAudio();
    holdAwake();
  });

  // --- The phone's own back button or swipe goes back inside EifelOS first ---
  history.pushState({ eifelos: true }, "");
  window.addEventListener("popstate", () => {
    if (goBack()) history.pushState({ eifelos: true }, "");
  });

  // --- Touch on the map: pinch to zoom, hold to set a route ---
  const stage = document.getElementById("pm-map-stage");
  const fingers = new Map();
  let pinched = false;
  let hold = 0;

  const spread = () => {
    const [a, b] = [...fingers.values()];
    return Math.max(1, Math.hypot(a.x - b.x, a.y - b.y));
  };
  const stopHold = () => {
    clearTimeout(hold);
    hold = 0;
  };

  stage.addEventListener(
    "pointerdown",
    (ev) => {
      if (ev.target !== mapCanvas || ev.pointerType === "mouse") return;
      if (ev.isPrimary) fingers.clear();
      fingers.set(ev.pointerId, { x: ev.clientX, y: ev.clientY, x0: ev.clientX, y0: ev.clientY });
      stopHold();
      if (fingers.size > 1) {
        pinched = true;
        cancelMapDrag();
        ev.stopPropagation();
        return;
      }
      pinched = false;
      hold = setTimeout(() => {
        cancelMapDrag();
        navigator.vibrate?.(15);
        mapCanvas.dispatchEvent(
          new MouseEvent("contextmenu", { clientX: ev.clientX, clientY: ev.clientY, bubbles: true, cancelable: true })
        );
      }, HOLD_MS);
    },
    true
  );
  stage.addEventListener(
    "pointermove",
    (ev) => {
      const finger = fingers.get(ev.pointerId);
      if (!finger) return;
      const before = fingers.size === 2 ? spread() : 0;
      finger.x = ev.clientX;
      finger.y = ev.clientY;
      if (Math.hypot(finger.x - finger.x0, finger.y - finger.y0) > 8) stopHold();
      if (before) pMap.pxPerMeter = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, (pMap.pxPerMeter * spread()) / before));
      if (pinched) ev.stopPropagation();
    },
    true
  );
  for (const type of ["pointerup", "pointercancel"]) {
    stage.addEventListener(
      type,
      (ev) => {
        fingers.delete(ev.pointerId);
        stopHold();
        if (pinched) ev.stopPropagation();
      },
      true
    );
  }
  // Android also sends its own "right click" on a long press; the hold above already did the work.
  stage.addEventListener(
    "contextmenu",
    (ev) => {
      if (!ev.isTrusted || ev.pointerType === "mouse") return;
      ev.preventDefault();
      ev.stopPropagation();
    },
    true
  );
  document.addEventListener("gesturestart", (ev) => ev.preventDefault()); // iPhone page zoom

  // --- On-screen keyboard: shrink the page to the part that is still visible ---
  const view = window.visualViewport;
  function fitKeyboard() {
    const field = document.activeElement?.matches("input:not([type=range])") ? document.activeElement : null;
    const covered = field ? Math.max(0, window.innerHeight - view.height - view.offsetTop) : 0;
    document.documentElement.style.setProperty("--keyboard", `${Math.round(covered)}px`);
    if (covered) requestAnimationFrame(() => field.scrollIntoView({ block: "center" }));
    else if (!field) window.scrollTo(0, 0);
  }
  view?.addEventListener("resize", fitKeyboard);
  document.addEventListener("focusout", () => setTimeout(fitKeyboard, 60));

  return {
    /** True when this setting stays on this phone, so it isn't sent to the PC. */
    keeps(method, path, body) {
      if (method !== "POST" || path !== "/api/config/overlay" || !Object.keys(body).every((k) => k in own)) return false;
      Object.assign(own, body);
      save();
      return true;
    },
    applyOwnSettings() {
      Object.assign(state.overlayCfg, own);
    },
    /** A new connection was started; give it the usual time before trying again. */
    connecting() {
      lastHeard = performance.now();
    },
    heard() {
      lastHeard = performance.now();
      banner.classList.add("hidden");
    },
    lost() {
      banner.classList.remove("hidden");
      // Removed on the PC? Then any request leads to the pairing page.
      apiReq("GET", "/api/health").catch(() => {});
    },
    phonesChanged() {},
  };
}
