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

/** What a load that won't fit needs, and what this car has. Null when it fits. */
export function whyLine(job) {
  const why = job?.load?.why;
  return why ? tip(make("p", "cg-why", why), "load.no_fit") : null;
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

/** The car from above, nose to the left, with the load in it. With `press` each place is a button. */
function carPlan(load, space, press) {
  const used = new Map(load.plan.map((p) => [p.zone, p]));
  const places = new Map((load.places || []).map((p) => [p.zone, p]));
  const zone = (z) => {
    const p = used.get(z.zone);
    const place = press && places.get(z.zone);
    const el = make(place ? "button" : "div", `cg-zone${p ? " used" : ""}${place && !place.room ? " full" : ""}`);
    if (place) {
      el.type = "button";
      el.addEventListener("click", () => press(place));
      tip(el, "load.move_to");
    }
    const fill = make("i", "cg-fill");
    fill.style.height = `${p ? Math.max(12, Math.min(100, (100 * p.liters) / z.liters)) : 0}%`;
    el.append(fill, make("span", "", p && load.pieces > 1 ? `${SHORT[z.zone]} ×${p.pieces}` : SHORT[z.zone]));
    return el;
  };
  const by = Object.fromEntries(space.zones.map((z) => [z.zone, z]));
  const car = make("div", `cg-car${press ? " move" : ""}`);
  const part = (...names) => {
    const el = make("div", "cg-part");
    const here = names.filter((n) => by[n]);
    if (!here.length) el.classList.add("solid");
    for (const n of here) el.append(zone(by[n]));
    car.append(el);
  };
  part("front");
  part(...(space.right_hand ? ["driver", "seat"] : ["seat", "driver"])); // the car's left side is at the bottom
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

const IN_GAME = {
  idle: "You can see this load in single player free roam.",
  no_app: "To see this load, the KS Cargo app has to be in the game.",
  old: "The cargo objects in the game are from another version of EifelRP.",
  before: "At the pickup, press LOAD CARGO (EIFELRP) in the game to see this load.",
  load: "Press LOAD CARGO (EIFELRP) in the game.",
  without: "Not loaded in the game. The job counts anyway.",
  busy: "Loading in the game. It goes on while the car stands still and the game is in front.",
  shown: "The load is in your car.",
};

const andList = (items) => (items.length > 1 ? `${items.slice(0, -1).join(", ")} and ${items.at(-1)}` : String(items[0]));

/** What to change in the game's controls, once. */
function keyText({ missing, bad, free }) {
  const out = [];
  if (missing.length) out.push(`To see this load, set a key for Optional Animation ${andList(missing)} in the game's controls.`);
  for (const [number, why] of bad) out.push(`Optional Animation ${number} needs another key: this one ${why}.`);
  if (free) out.push(`Take the key off Optional Animation ${free} in the game's controls.`);
  return out.join(" ");
}

let seenList = []; // everything that can be in the car, for "What do you see?"
let sayProblem = "";

/** The load in the game: what to do to see it, or whether it is there. */
function objectBox(object, game, redraw) {
  const { state, name, car } = object;
  const say = async (what, at) => {
    sayProblem = "";
    try {
      await game.say(what, at);
    } catch (err) {
      sayProblem = err.message;
      redraw();
    }
  };
  const choice = (text, press) => {
    const el = make("button", "cg-pick", text);
    el.type = "button";
    el.addEventListener("click", press);
    return el;
  };
  const line = (text, cls = "cg-real on") => tip(make("p", cls, text), "load.object");
  const row = make("div", "cg-move");
  const out = [];
  if (state === "fit") out.push(line(`To see this load, fit "${name}" on the car "${car}" once, in the game's customization screen.`));
  else if (state === "other_car") out.push(line(`To see this load, take the car "${car}" in the game. It counts as the same car.`));
  else if (state === "bind") out.push(line(keyText(object), "cg-why"));
  else if (state === "press") {
    const keys = andList(object.keys.map((k) => `${k.key} ${k.times === 1 ? "once" : `${k.times} times`}`));
    const why = object.blocked ? "Windows doesn't let EifelRP press keys in the game. " : "";
    out.push(line(object.hide ? "Stop the car to move the load in the game." : `${why}Press ${keys} in the game, with the car standing still.`));
  } else if (state === "ask") {
    out.push(line("EifelRP was opened after the game loaded this car. Was an Optional Animation key pressed before that?"));
    row.append(tip(choice("No", () => say("fresh")), "load.object_fresh"));
    row.append(tip(choice("Yes, or not sure", () => say("lost")), "load.object_lost"));
  } else if (state === "lost" && !object.shown) {
    out.push(line("EifelRP lost count of the objects. Press LOAD CARGO (EIFELRP) in the game, then tell it here what you see."));
  } else if (state === "lost") {
    out.push(line("What do you see in your car?"));
    const pick = tip(make("select", "cg-select"), "load.object_seen");
    const fill = () => {
      pick.replaceChildren(new Option("Choose...", ""));
      seenList.forEach((o, i) => pick.append(new Option(`${o.name} (${o.places.map((p) => (o.places.length > 1 ? `${SHORT[p.zone]} ×${p.pieces}` : SHORT[p.zone])).join(" + ")})`, i)));
    };
    fill();
    if (!seenList.length) {
      game.list().then((list) => {
        seenList = list;
        fill();
      }, () => {});
    }
    pick.addEventListener("change", () => {
      const { at } = seenList[pick.value] || {};
      pick.blur();
      if (at) say("seen", at);
    });
    row.append(pick);
    if (!object.by_hand) row.append(tip(choice("Next object", () => say("next")), "load.object_next"));
    else out.push(line("Nothing there? Press an Optional Animation key in the game.", "cg-real"));
  } else if (IN_GAME[state]) {
    out.push(line(IN_GAME[state], state === "shown" || state === "load" || state === "before" ? "cg-real on" : "cg-real"));
    if (state === "shown") row.append(tip(choice("I see something else", () => say("lost")), "load.object_wrong"));
  }
  if (row.children.length) out.push(row);
  if (sayProblem) out.push(make("p", "cg-why", sayProblem));
  return out;
}

/** Which of our car parts shows this load in the game. */
function objectLines(job, game, redraw) {
  if (!job?.object) return [];
  const { name, state } = job.object;
  if (state) return game ? objectBox(job.object, game, redraw) : [];
  const text = name ? `To see this load, fit "${name}" in the game's car menu.` : "No cargo objects for this car yet.";
  return [tip(make("p", name ? "cg-real on" : "cg-real", text), "load.object")];
}

let oneByOne = false; // what a press on a place moves: one piece, or all that go in
let said = { job: "", text: "" }; // the last reason why a press did nothing

/** Fills the load plan on an active job card. `move(zone, pieces)` makes the places buttons, `game` is for the object in the game. */
export function renderLoad(hostId, job, space, move, game) {
  const host = document.getElementById(hostId);
  if (!host || (document.activeElement?.tagName === "SELECT" && host.contains(document.activeElement))) return;
  const load = job?.load;
  const real = realLine(job);
  const object = objectLines(job, game, () => renderLoad(hostId, job, space, move, game));
  host.classList.toggle("hidden", (!load || !space) && !real && !object.length);
  host.innerHTML = "";
  if (load && space) renderPlan(host, job, load, space, load.places && move, game);
  if (real) host.append(real);
  host.append(...object);
}

/** The choice of pieces, the way back to our own plan, and what a press does or why it didn't. */
function moveRow(job, load, send, redraw) {
  const row = make("div", "cg-move");
  const choice = (text, key, on, press) => {
    const el = tip(make("button", `cg-pick${on ? " on" : ""}`, text), key);
    el.type = "button";
    el.addEventListener("click", press);
    row.append(el);
  };
  if (load.pieces > 1) {
    for (const one of [false, true]) {
      choice(one ? "1 piece" : "All", one ? "load.move_one" : "load.move_all", one === oneByOne, () => {
        oneByOne = one;
        redraw();
      });
    }
  }
  if (load.moved) choice("Automatic", "load.move_auto", false, () => send("", 0));
  const hint = job.stage === "to_pickup" ? "Tap a place to put the load there." : "Stop the car, then tap a place to move the load.";
  const problem = said.job === job.id && said.text;
  const out = [make("p", problem ? "cg-why" : "cg-real", problem || hint)];
  if (row.children.length) out.push(row);
  return out;
}

function renderPlan(host, job, load, space, move, game) {
  const redraw = () => renderLoad(host.id, job, space, move, game);
  const say = (text) => {
    said = { job: job.id, text };
    redraw();
  };
  const send = async (zone, pieces) => {
    said = { job: "", text: "" };
    try {
      await move(zone, pieces);
    } catch (err) {
      say(err.message);
    }
  };
  const press = (place) => {
    if (place.here >= load.pieces) say("All of it is there already.");
    else if (place.room <= place.here) say(place.why);
    else send(place.zone, oneByOne ? 1 : load.pieces);
  };
  const head = tip(make("div", "cg-row"), "load.weight");
  head.append(make("span", "cg-head", job.stage === "to_pickup" ? "LOAD PLAN" : "ON BOARD"), make("strong", "", fmtMass(load.kg)));
  host.append(head, carPlan(load, space, move && press));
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
  if (move) host.append(...moveRow(job, load, send, redraw));
}
