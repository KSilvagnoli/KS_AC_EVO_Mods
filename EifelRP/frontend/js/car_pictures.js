/**
 * EifelOS — Car pictures: ACE's own studio picture on every car card, and the Shop's 3D car,
 * where parts can be tried on before paying. Both come from the player's own game files; when the
 * server has none, or the switch in Settings is off, nothing is added and the page looks as it always did.
 */

import { CarView } from "./car_view.js";
import { tip } from "./tips.js";

const MECHANICAL = 500; // ACE's part types from here up sit inside the car
const MANY = new Set([0, 47, 102]); // part types a car can have several of, such as stickers
const keyOf = (path) => path.replace(/\//g, "\\").toLowerCase();
const toLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

export function createCarPictures({ state, rerenderGarage }) {
  const list = { asked: false, found: false, version: "", cars: {}, folders: [] };
  const images = new Map();
  const shop = { car: "", guid: "", look: "", model: null, status: "", tried: null, note: "", view: null, stage: null };

  const config = () => state.career?.config || {};

  // --- Pictures ---
  async function refresh() {
    list.asked = true;
    try {
      const res = await (await fetch("/api/car-pictures")).json();
      const before = Object.keys(list.cars).length + list.folders.length;
      Object.assign(list, { found: res.found, version: res.version || "", cars: res.cars || {}, folders: res.folders || [] });
      if (res.working) setTimeout(refresh, 2500);
      if (Object.keys(list.cars).length + list.folders.length !== before && state.screen === "garage") rerenderGarage();
    } catch {
      setTimeout(() => (list.asked = false), 15000);
    }
  }

  function has(car) {
    if (!car || !config().car_pictures) return false;
    if (!list.asked) refresh();
    // `car` is a catalogue id or a game folder. Of other cars only the server knows whether it has a picture.
    return Boolean(list.cars[car] || list.folders.includes(car) || (car.startsWith("custom:") && list.folders.length));
  }

  /** The same element every time, so a redrawn page does not flash. */
  function image(car, place) {
    const key = `${place} ${car}`;
    let img = images.get(key);
    if (!img) {
      img = document.createElement("img");
      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      img.draggable = false;
      img.addEventListener("error", () => img.remove());
      img.src = `/api/car-picture/${encodeURIComponent(car)}?v=${list.version}`;
      images.set(key, img);
    }
    img.className = `cp-img cp-${place}`;
    return img;
  }

  /** Puts the car's picture on a card: "side" beside the text, "band" across the top. */
  function addTo(card, car, place = "side") {
    if (!has(car)) return;
    card.classList.add(`cp-on-${place}`);
    card.prepend(image(car, place));
  }

  function showIn(host, car) {
    if (!host) return;
    const img = has(car) ? image(car, "sheet") : null;
    host.classList.toggle("hidden", !img);
    if (host.firstChild !== img) host.replaceChildren(...(img ? [img] : []));
  }

  // --- The Shop's car ---
  function make(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }

  async function open(car, saved) {
    const look = saved ? JSON.stringify(saved.parts.map((p) => [p.label, p.hex])) : "";
    const guid = saved?.guid || "";
    if (shop.car === car && shop.guid === guid && shop.look === look) return;
    const same = shop.car === car && shop.model;
    Object.assign(shop, { car, guid, look, tried: null, note: "", status: same ? shop.status : "working" });
    if (!same) shop.model = null;
    const current = () => shop.car === car && shop.guid === guid && shop.look === look;
    try {
      await null; // never redraw in the middle of drawing
      shop.view ||= new CarView();
      const res = await fetch(`/api/car-model/${encodeURIComponent(car)}${guid ? `?guid=${encodeURIComponent(guid)}` : ""}`);
      if (!res.ok) throw new Error("no model");
      const model = await res.json();
      if (!current()) return;
      if (!same) {
        shop.view.setModel(model, async (n) => {
          const mesh = await fetch(`/api/car-mesh/${model.car}/${n}?v=${model.version}`);
          if (!mesh.ok) throw new Error("no mesh");
          return mesh.arrayBuffer();
        });
      }
      shop.model = model;
      redraw();
      await shop.view.show(outfit());
      if (!current()) return;
      shop.status = shop.view.size ? "ready" : "none";
    } catch {
      if (current()) shop.status = "none";
    }
    redraw();
  }

  /** What the car wears: as saved in ACE, or as sold, plus the part being tried on. */
  function outfit() {
    const { model, tried } = shop;
    const saved = model.saved;
    const out = { rim: saved?.rim || model.rim, parts: [...(saved ? saved.parts : model.fitted)], paints: { ...(saved?.paints || {}) } };
    if (!tried) return out;
    if (tried.paint) {
      const skin = [...Object.keys(model.paints), ...Object.keys(out.paints)].filter((m) => /\\ext_skin[^\\]*\.material$/.test(m));
      for (const material of skin) out.paints[material] = tried.paint;
    } else if (tried.rim) out.rim = tried.key;
    else {
      const part = model.parts.find((p) => p.key === tried.key);
      // One part per place: a second steering wheel, or one ACE says cannot be combined, comes off.
      out.parts = out.parts.filter((key) => {
        const other = model.parts.find((p) => p.key === key);
        return other && key !== tried.key && !other.hides.some((b) => part.hides.includes(b)) && !part.not_with.includes(other.part) && !other.not_with.includes(part.part) && !(other.type === part.type && !MANY.has(other.type));
      });
      out.parts.push(tried.key);
    }
    return out;
  }

  /** Try a part on by its ACE path (or a `paint:` key); the same one again takes it off. */
  async function tryOn(path, label) {
    const { model } = shop;
    if (!model || shop.status !== "ready") return;
    const key = keyOf(path);
    if (shop.tried?.key === key) {
      shop.tried = null;
      shop.note = "";
    } else {
      const part = model.parts.find((p) => p.key === key);
      const rim = model.rims.find((r) => r.key === key);
      const paint = /^paint:#([0-9a-f]{6}):(.*)$/.exec(key);
      shop.note = "";
      if (paint) {
        const rgb = [0, 2, 4].map((i) => toLinear(parseInt(paint[1].slice(i, i + 2), 16) / 255));
        shop.tried = { key, label, paint: { rgb, metal: /metal|pearl|chrome/.test(paint[2]) ? 0.7 : 0, rough: /matte/.test(paint[2]) ? 0.75 : 0.35 } };
      } else if (rim || part?.items.length) shop.tried = { key, label, rim: Boolean(rim) };
      else {
        shop.tried = null;
        shop.note = part && part.type >= MECHANICAL ? `${label}: works inside the car, nothing to see.` : `${label}: no picture of this part.`;
      }
    }
    redraw();
    const tried = shop.tried;
    await shop.view.show(outfit());
    if (shop.tried === tried) shop.view.focus(tried && !tried.paint ? tried.key : "");
  }

  function redraw() {
    if (state.screen === "garage" && state.garageTab === "shop") rerenderGarage();
  }

  function chip(thing, label) {
    const el = make("button", `gt-pill nav-item${shop.tried?.key === thing.key ? " active" : ""}`, label);
    el.type = "button";
    tip(el, "shop.try");
    el.addEventListener("click", () => tryOn(thing.key, label));
    return el;
  }

  /** The car at the top of the Shop. `saved` is the car saved in ACE, if there is one; with `listed`, its parts are on the page already. */
  function stage(feed, car, saved, listed) {
    if (!has(car)) return;
    const in3d = config().car_view && shop.status !== "none";
    if (config().car_view) open(car, saved);
    const host = tip(make("div", `gar-card cr-static cp-stage${shop.tried ? " trying" : ""}${listed ? " stay" : ""}`), "shop.picture");
    if (in3d && shop.status === "ready") host.append(shop.view.canvas);
    else host.append(image(car, "band"));
    feed.append(host);
    if (!config().car_view || shop.status === "none") return;

    const line = make("div", "cp-line");
    if (shop.status !== "ready") line.append(make("span", "cr-mono", "Getting the 3D car from your game…"));
    else if (shop.tried) {
      line.append(make("span", "cp-trying", `Trying on: ${shop.tried.label}`));
      const back = make("button", "gar-act-btn nav-item link", "Take off");
      back.type = "button";
      tip(back, "shop.take_off");
      back.addEventListener("click", () => tryOn(shop.tried.key, ""));
      line.append(back);
    } else line.append(make("span", "cr-mono", shop.note || "Drag to turn it. Tap a part to try it on."));
    host.append(line);
    if (shop.status !== "ready" || listed) return;

    const { model } = shop;
    const worn = new Set([model.saved?.rim || model.rim, ...(model.saved ? model.saved.parts : model.fitted)]);
    const strip = make("div", "cr-chips cp-parts");
    for (const rim of model.rims) if (rim.label && !worn.has(rim.key)) strip.append(chip(rim, rim.label));
    for (const part of model.parts) if (part.items.length && !worn.has(part.key)) strip.append(chip(part, part.label || "Part"));
    if (!strip.childElementCount) return;
    strip.scrollLeft = shop.scroll || 0;
    strip.addEventListener("scroll", () => (shop.scroll = strip.scrollLeft), { passive: true });
    host.append(strip);
    requestAnimationFrame(() => (strip.scrollLeft = shop.scroll || 0));
  }

  /** Makes the name of a part in the Parts Shop a button that tries it on. */
  function tappable(el, path, label) {
    if (shop.status !== "ready" || !config().car_view || !config().car_pictures) return el;
    el.classList.add("cp-tap", "nav-item");
    el.classList.toggle("active", shop.tried?.key === keyOf(path));
    el.setAttribute("role", "button");
    tip(el, "shop.try");
    el.addEventListener("click", () => tryOn(path, label));
    return el;
  }

  return { addTo, showIn, stage, tappable };
}
