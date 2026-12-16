/**
 * EifelOS — Cargo: what a job weighs, where it goes in the car, and how much room is left.
 * The backend plans the load (`load` on a job, `car_space` on the snapshot); both are missing
 * while Cargo Space is switched off, and then nothing here draws anything.
 */

import { fmtMass, fmtSpace } from "./units.js";
import { tip } from "./tips.js";

const SHORT = { seat: "Seat", back: "Back", shelf: "Behind", trunk: "Trunk", front: "Front", driver: "You" };

function make(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

/** One line for an offer card: size, weight and where it goes. Null when there is nothing to say. */
export function loadLine(job) {
  const load = job?.load;
  if (!load) return null;
  const where = load.plan.map((p) => (load.plan.length > 1 && !load.person ? `${p.label} ×${p.pieces}` : p.label));
  const parts = [fmtMass(load.kg), load.fits ? where.join(" + ") : load.person ? "No seat for a guest" : "Won't fit"];
  if (load.liters != null) parts.unshift(fmtSpace(load.liters));
  return tip(make("div", `cg-line${load.fits ? "" : " bad"}`, parts.join(" · ")), load.fits ? "load.offer" : "load.no_fit");
}

/** Room in the current car, shown above the courier offers. */
export function spaceLine(space) {
  if (!space) return null;
  const rooms = space.zones.filter((z) => z.zone !== "driver" || space.zones.length === 1);
  const text = rooms.map((z) => `${z.label} ${z.estimate ? "~" : ""}${fmtSpace(z.liters)}`).join(" · ");
  const el = tip(make("div", "cg-space"), "load.space");
  el.append(make("strong", "", space.name), make("span", "", space.guess ? `${text} (car not in the list, room is a guess)` : text));
  if (space.weighed) el.append(tip(make("span", "", weighedText(space.weighed)), "load.weighed"));
  return el;
}

/** The car from above, nose to the left, with the load in it. */
function carPlan(load, space) {
  const used = new Map(load.plan.map((p) => [p.zone, p]));
  const zone = (z) => {
    const el = make("div", `cg-zone${used.has(z.zone) ? " used" : ""}`);
    const p = used.get(z.zone);
    const fill = make("i", "cg-fill");
    fill.style.height = `${p ? Math.max(12, Math.min(100, (100 * p.liters) / z.liters)) : 0}%`;
    el.append(fill, make("span", "", SHORT[z.zone]));
    return el;
  };
  const by = Object.fromEntries(space.zones.map((z) => [z.zone, z]));
  const car = make("div", "cg-car");
  const part = (...names) => {
    const el = make("div", "cg-part");
    const here = names.filter((n) => by[n]);
    if (!here.length) el.classList.add("solid");
    for (const n of here) el.append(zone(by[n]));
    car.append(el);
  };
  part("front");
  part("seat", "driver"); // left-hand drive, so the driver is at the bottom
  if (by.back || by.shelf) part("back", "shelf");
  part("trunk");
  return car;
}

const NO_REAL_WEIGHT = {
  off: "Real Weight is off in Settings.",
  online: "No real weight online, only in single player.",
  no_app: "No real weight: the KS Weight app isn't in the game yet.",
  borrowed: "No real weight in a customer's car.",
  idle: "Real weight comes on in single player free roam.",
};

/** The weight read from the car's wheels in the game, the last time it stood still. */
function weighedText({ kg, added }) {
  const more = added == null ? "" : ` (${added < 0 ? "-" : "+"}${fmtMass(Math.abs(added))})`;
  return `Car weighs ${fmtMass(kg)}${more}`;
}

/** What the car in the game really carries, or why it carries nothing. */
function realLine(job) {
  const real = job?.real_weight;
  if (!real) return null;
  if (real.state !== "on") return tip(make("p", "cg-real", NO_REAL_WEIGHT[real.state]), "load.real");
  const when = job.stage === "to_pickup" ? " after pickup" : "";
  const cap = real.capped ? `. The game carries at most ${fmtMass(real.kg)}.` : "";
  const el = tip(make("p", "cg-real on", `Real weight: +${fmtMass(real.kg)}${when}${cap}`), "load.real");
  if (real.weighed !== undefined) {
    const text = real.weighed ? weighedText(real.weighed) : "Stop on flat road for 15 seconds to weigh the car.";
    el.append(tip(make("span", "cg-weighed", text), "load.weighed"));
  }
  return el;
}

/** Fills the load plan on an active job card. */
export function renderLoad(hostId, job, space) {
  const host = document.getElementById(hostId);
  if (!host) return;
  const load = job?.load;
  const real = realLine(job);
  host.classList.toggle("hidden", (!load || !space) && !real);
  host.innerHTML = "";
  if (load && space) renderPlan(host, job, load, space);
  if (real) host.append(real);
}

function renderPlan(host, job, load, space) {
  const head = tip(make("div", "cg-row"), "load.weight");
  head.append(make("span", "cg-head", job.stage === "to_pickup" ? "LOAD PLAN" : "ON BOARD"), make("strong", "", fmtMass(load.kg)));
  host.append(head, carPlan(load, space));
  if (!load.fits) {
    host.append(tip(make("p", "cg-line bad", load.person ? "No seat for a guest in this car." : "Won't fit in this car."), "load.no_fit"));
    return;
  }
  for (const p of load.plan) {
    const room = space.zones.find((z) => z.zone === p.zone);
    const row = tip(make("div", "cg-row"), "load.row");
    const size = p.person
      ? fmtMass(p.kg)
      : `${p.pieces > 1 ? `${p.pieces} pcs · ` : ""}${fmtSpace(p.liters)} of ${room.estimate ? "~" : ""}${fmtSpace(room.liters)}`;
    row.append(make("span", "", p.person ? `${p.label}: ${job.passenger_name || "Guest"}` : load.person ? `${p.label}: bag` : p.label), make("span", "cg-mono", size));
    host.append(row);
  }
}
