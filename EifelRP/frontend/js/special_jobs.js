/**
 * EifelOS — Car deliveries and night work on the Courier screen.
 * The backend marks the jobs (`car_delivery`, `unmarked`, `night`, `night_pct`) and sends the
 * state of both switches as `special`. With a switch off its marks are missing and nothing
 * here draws anything. `phone.js` hands over its shared state and helpers.
 */

import { loadLine } from "./cargo.js";
import { extraLines, needLines } from "./job_extras.js";
import { tip } from "./tips.js";

export function createSpecialJobs({ state, apiReq, showNotif, formatEur, fmtKm, formatClock, accept, rerender }) {
  let busy = false;

  function make(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }

  function button(label, cls, onClick) {
    const btn = make("button", `gar-act-btn nav-item ${cls}`, label);
    btn.type = "button";
    btn.addEventListener("click", (ev) => {
      ev.stopPropagation();
      onClick();
    });
    return btn;
  }

  const special = () => state.contracts?.special || {};
  const round10 = (v) => Math.round(v / 10) * 10;

  async function send(path, body) {
    if (busy) return null;
    busy = true;
    try {
      const res = await apiReq("POST", path, body);
      if (res.contracts) state.contracts = res.contracts;
      return res;
    } catch (err) {
      showNotif("Not Possible", err.message, "!", 3600, "warn");
      return null;
    } finally {
      busy = false;
      rerender();
    }
  }

  async function dontHave(job) {
    const res = await send("/api/deliveries/skip", { offer_id: job.id, missing: true });
    if (res) showNotif("Noted", `No more deliveries with the ${job.car_delivery.name}.`, "🔑");
  }

  /** One line under a job: what the night adds. `mult` is the player's own car's pay multiplier. */
  function nightLine(job, mult = 1) {
    const eur = job.night ? job.night.eur : job.night_pct ? round10((round10(job.base_eur * mult) * job.night_pct) / 100) : 0;
    return eur > 0 ? tip(make("div", "sj-night", `Night rate +${formatEur(eur, 0)}`), "job.night") : null;
  }

  function stops(job) {
    const wrap = make("div", "jc-stops");
    for (const [cls, arrow, stop] of [["jc-arrow-up", "↑", job.pickup], ["jc-arrow-dn", "↓", job.dropoff]]) {
      const row = make("div");
      row.append(make("span", cls, arrow), document.createTextNode(stop?.name || "—"));
      wrap.append(row);
    }
    return wrap;
  }

  /** Extra lines for a normal courier or ride card. */
  function offerLines(job, mult) {
    const lines = extraLines(job);
    if (job.unmarked) lines.push(tip(make("div", "sj-limit", `${formatClock(job.target_sec)} from pickup to drop-off, or no pay`), "courier.unmarked_limit"));
    const night = nightLine(job, mult);
    if (night) lines.push(night);
    return lines;
  }

  function deliveryCard(job) {
    const deal = job.car_delivery;
    const card = tip(make("div", "job-card sj-card"), "delivery.tag");
    const top = make("div", "jc-top");
    const pay = make("div", "jc-pay-wrap");
    pay.append(
      tip(make("span", "jc-pay", formatEur(job.base_eur, 0)), "delivery.pay"),
      tip(make("span", "jc-bonus", `+${formatEur(job.clean_bonus_eur, 0)}`), "delivery.bonus")
    );
    top.append(tip(make("span", "jc-tier sj-tag", "Car delivery"), "delivery.tag"), pay);

    const car = tip(make("div", "sj-car"), "delivery.car");
    car.append(make("strong", "", deal.name), make("span", `gar-tier-tag ${deal.car_tier}`, deal.tier_code));
    const away = job.has_approach ? ` · ${fmtKm(job.approach_km)} away` : "";
    card.append(
      top,
      car,
      make("div", "rc-quote", `“${deal.quote}” ${deal.customer}`),
      stops(job),
      tip(make("div", "sj-mono", `${deal.year} · ${deal.power_hp} hp · ${fmtKm(job.distance_km)} road${away}`), "job.trip")
    );
    const night = nightLine(job);
    if (night) card.append(night);
    const btns = make("div", "sj-btns");
    btns.append(
      tip(button("Don't have it", "sell", () => dontHave(job)), "delivery.missing"),
      tip(button("Other car", "link", () => send("/api/deliveries/skip", { offer_id: job.id, missing: false })), "delivery.other"),
      tip(button("Accept", "buy", () => accept(job.id, "delivery")), "delivery.accept")
    );
    card.append(btns);
    return card;
  }

  function boardTop(feed) {
    const { night } = special();
    if (night?.now) {
      feed.append(tip(make("div", "sj-strip", `Night rate until ${String(night.until).padStart(2, "0")}:00: +${night.pct}% on jobs and rides`), "job.night_now"));
    }
  }

  /** A way back for cars marked as missing. */
  function boardEnd(feed) {
    const { delivery } = special();
    if (!delivery?.on || !delivery.hidden) return;
    const row = tip(make("div", "sj-row"), "delivery.hidden");
    row.append(
      make("span", "", `${delivery.hidden} ${delivery.hidden === 1 ? "car" : "cars"} marked as missing`),
      tip(button("Show again", "link", () => send("/api/deliveries/restore", {})), "delivery.restore")
    );
    feed.append(row);
  }

  function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  /** Extra lines on the active job card. Runs after phone.js has filled in the card. */
  function renderActive(hostId, job, live) {
    const host = document.getElementById(hostId);
    if (!host) return;
    const lines = needLines(job, live, formatEur);
    const driving = job?.stage === "to_dropoff";
    const deal = job?.car_delivery;
    if (deal) {
      const now = live?.delivery || {};
      const row = tip(make("div", "sj-row"), "delivery.state");
      row.append(
        make("span", `sj-state${now.in_car ? " ok" : " wait"}`, now.in_car ? `You're in the ${deal.name}` : `Needs the ${deal.name}`),
        make("span", `gar-tier-tag ${deal.car_tier}`, `${deal.tier_code} ${deal.tier_label}`)
      );
      lines.push(row);
      if (driving) {
        const bill = Number(now.bill_eur || 0);
        lines.push(
          tip(make("div", bill > 0 ? "sj-limit" : "sj-mono", bill > 0 ? `Damage ${now.damage} points: ${formatEur(bill, 0)} off the pay` : `Damage costs ${formatEur(deal.eur_per_pt, 2)} a point. None to pay so far`), "delivery.damage")
        );
        setText("ja-dwell-lbl", "Handing the car over…");
        setText("ja-hint", live?.vehicle_locked ? "On hold while you drive another car. Get back in to go on." : "Stop inside the drop-off zone for 1.5 s to hand the car over.");
      } else {
        setText("ja-dwell-lbl", "Picking up the keys…");
        setText("ja-hint", now.in_car ? "Drive it to the pickup and stop there. The job then starts." : "Drive to the pickup, change to this car in the game's garage, and the job starts by itself.");
        lines.push(tip(button("I don't have this car", "sell", () => dontHave(job)), "delivery.drop"));
      }
    }
    if (job?.unmarked) {
      setText("ja-time-chip", driving ? `${formatClock(live?.elapsed_sec ?? job.elapsed_sec ?? 0)} / ${formatClock(job.target_sec)}` : `Limit ${formatClock(job.target_sec)}`);
      lines.push(tip(make("div", "sj-limit", driving ? "Late means no pay." : "The clock starts at the pickup. Late means no pay."), "courier.unmarked_limit"));
    }
    const night = job ? nightLine({ night: job.night }) : null;
    if (night) lines.push(night);
    host.classList.toggle("hidden", !lines.length);
    // Redrawn several times a second while driving: keep the button under the finger.
    const look = lines.map((el) => el.outerHTML).join("");
    if (host.dataset.look === look && host.childElementCount === lines.length) return;
    host.dataset.look = look;
    host.replaceChildren(...lines);
  }

  return {
    deliveryCard,
    offerLines,
    boardTop,
    boardEnd,
    renderActive,
    tagText: (job) => (job.unmarked ? "Unmarked" : null),
    /** Short text for the map while the wrong car is driven, or null for any other lock. */
    mapLock: (live) => (live?.delivery ? { title: "Change Car", text: live.delivery.name } : null),
  };
}
