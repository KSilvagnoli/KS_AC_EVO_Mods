/**
 * EifelOS — Time trials: the routes with their medals and best times, and the running trial.
 * The backend sends the state as `trials` in the career and, while driving, `trial_live`.
 */

import { tip } from "./tips.js";

const MEDALS = [["gold", "Gold"], ["silver", "Silver"], ["bronze", "Bronze"]];

function make(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

export function createTimeTrials({ state, apiReq, showNotif, formatEur, fmtKm, unitText, formatClock, formatLapTime, openScreen, showRoute }) {
  const data = () => state.career?.trials || {};
  const live = () => data().live || null;

  async function send(path, body) {
    try {
      const res = await apiReq("POST", path, body);
      if (res.career) state.career = res.career;
    } catch (err) {
      showNotif("Not Possible", err.message, "!", 3600, "warn");
      return;
    }
    render();
    showRoute();
  }

  function button(label, cls, onClick) {
    const btn = make("button", `nav-item ${cls}`, label);
    btn.type = "button";
    btn.addEventListener("click", onClick);
    return btn;
  }

  const rivalLine = (rival) => (rival ? [tip(make("div", "tt-rival", `${rival.name}: ${formatLapTime(rival.sec)} to beat`), "trial.rival")] : []);

  function runCard(run) {
    const card = make("div", "job-active tt-run");
    const top = make("div", "ja-top");
    const step = run.stage === "to_start" ? "DRIVE TO THE START" : run.stage === "ready" ? "READY" : `CHECKPOINT ${run.gate} OF ${run.gates}`;
    top.append(tip(make("span", "ja-stage", step), "trial.stage"), tip(make("span", "ja-pay", formatClock(run.sec)), "trial.clock"));
    const hint = run.locked
      ? unitText(run.locked)
      : run.stage === "to_start"
      ? "Stop at the start place. The clock waits for you."
      : run.stage === "ready"
      ? "Drive off along the route. The clock starts at the line."
      : "Stay on the route. Speed cameras are on.";
    const actions = make("div", "ja-actions");
    actions.append(
      tip(button("➤ Open Map", "bact-btn job-go", () => { showRoute(); openScreen("maps"); }), "job.map"),
      tip(button("Stop", "bact-btn", () => send("/api/trials/stop", {})), "trial.stop")
    );
    card.append(top, make("div", "ja-cargo", run.name), tip(make("div", "tt-goal", run.goal), "trial.goal"), ...rivalLine(run.rival), make("p", "ja-hint", hint), actions);
    return card;
  }

  function lastCard(last) {
    const card = tip(make("div", `tt-last ${last.medal}`), "trial.last");
    const name = MEDALS.find(([id]) => id === last.medal)?.[1];
    card.append(make("strong", "", `${formatLapTime(last.sec)} · ${name || "No medal"}${last.paid ? ` · +${formatEur(last.paid, 0)}` : ""}`));
    const gap = last.before ? last.sec - last.before : 0;
    const note = !last.before ? "first time in this car" : gap < 0 ? `${(-gap).toFixed(1)} s faster than before` : `${gap.toFixed(1)} s behind your best`;
    card.append(make("span", "", `${last.name} · ${last.car} · ${note}`));
    return card;
  }

  function routeCard(r, tier) {
    const card = make("div", "job-card tt-card");
    const top = make("div", "jc-top");
    top.append(make("strong", "", r.name), tip(make("span", "tt-km", fmtKm(r.km)), "trial.length"));
    const row = make("div", "tt-medals");
    const won = MEDALS.findIndex(([id]) => id === r.medals[tier]);
    MEDALS.forEach(([id, name], i) => {
      const cell = tip(make("div", `tt-medal ${id}${won >= 0 && won <= i ? " won" : ""}`), "trial.medal");
      const left = Math.max(0, r.pay[id] - r.paid);
      cell.append(make("span", "", name), make("strong", "", formatClock(r.times[id])), make("span", "", won >= 0 && won <= i ? "✓" : formatEur(left, 0)));
      row.append(cell);
    });
    const best = r.best[0];
    const foot = make("div", "jc-foot");
    foot.append(
      tip(make("span", "", best ? `${formatLapTime(best.sec)} · ${best.car}` : "No time yet"), "trial.best"),
      tip(button("Drive it", "gar-act-btn buy", () => send("/api/trials/start", { route: r.id })), "trial.start")
    );
    card.append(top, make("div", "tt-way", `${r.from} → ${r.to}`), row, ...rivalLine(r.rival), foot);
    return card;
  }

  function render() {
    const { on, routes, last, tier, tier_label: label } = data();
    document.getElementById("app-trials")?.classList.toggle("hidden", !on);
    if (!on && state.screen === "trials") openScreen("home");
    const feed = document.getElementById("trials-feed");
    if (!on || !feed) return;
    document.getElementById("trials-class").textContent = label;
    const run = live();
    const cards = run ? [runCard(run)] : [...(last ? [lastCard(last)] : []), ...routes.map((r) => routeCard(r, tier))];
    // Redrawn every second while driving: keep the button under the finger.
    const look = cards.map((el) => el.outerHTML).join("");
    if (feed.dataset.look === look && feed.childElementCount === cards.length) return;
    feed.dataset.look = look;
    feed.replaceChildren(...(cards.length ? cards : [make("div", "mini-empty", "Waiting for the road map…")]));
  }

  return {
    render,
    setLive(run) {
      if (state.career?.trials) state.career.trials.live = run;
      render();
    },
    /** The two lines of the map's bottom card during a trial, or null. */
    mapLines() {
      const run = live();
      if (!run || state.waypoint?.jobType !== "trial") return null;
      if (run.locked) return ["Car Locked", "Switch to an owned car"];
      if (run.stage === "to_start") return null;
      if (run.stage === "ready") return ["Ready", "Drive off, the clock starts at the line"];
      return [formatClock(run.sec), `${run.goal} · ${run.gate}/${run.gates}`];
    },
  };
}
