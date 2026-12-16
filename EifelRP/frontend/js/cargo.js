/**
 * EifelOS — Cargo: what a job weighs, where it goes in the car, and how much room is left.
 * The backend plans the load (`load` on a job, `car_space` on the snapshot); both are missing
 * while Cargo Space is switched off, and then nothing here draws anything.
 */

import { fmtMass, fmtSpace } from "./units.js";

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
  return make("div", `cg-line${load.fits ? "" : " bad"}`, parts.join(" · "));
}

/** Room in the current car, shown above the courier offers. */
export function spaceLine(space) {
  if (!space) return null;
  const rooms = space.zones.filter((z) => z.zone !== "driver" || space.zones.length === 1);
  const text = rooms.map((z) => `${z.label} ${z.estimate ? "~" : ""}${fmtSpace(z.liters)}`).join(" · ");
  const el = make("div", "cg-space");
  el.append(make("strong", "", space.name), make("span", "", space.guess ? `${text} (car not in the list, room is a guess)` : text));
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

/** Fills the load plan on an active job card. */
export function renderLoad(hostId, job, space) {
  const host = document.getElementById(hostId);
  if (!host) return;
  const load = job?.load;
  host.classList.toggle("hidden", !load || !space);
  host.innerHTML = "";
  if (!load || !space) return;

  const head = make("div", "cg-row");
  head.append(make("span", "cg-head", job.stage === "to_pickup" ? "LOAD PLAN" : "ON BOARD"), make("strong", "", fmtMass(load.kg)));
  host.append(head, carPlan(load, space));
  if (!load.fits) {
    host.append(make("p", "cg-line bad", load.person ? "No seat for a guest in this car." : "Won't fit in this car."));
    return;
  }
  for (const p of load.plan) {
    const room = space.zones.find((z) => z.zone === p.zone);
    const row = make("div", "cg-row");
    const size = p.person
      ? fmtMass(p.kg)
      : `${p.pieces > 1 ? `${p.pieces} pcs · ` : ""}${fmtSpace(p.liters)} of ${room.estimate ? "~" : ""}${fmtSpace(room.liters)}`;
    row.append(make("span", "", p.person ? `${p.label}: ${job.passenger_name || "Guest"}` : load.person ? `${p.label}: bag` : p.label), make("span", "cg-mono", size));
    host.append(row);
  }
}
