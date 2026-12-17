/**
 * EifelOS — Your own company: founding it, the drivers, and which car each one takes.
 * Everything comes from `career.company`. Buttons and sending are shared with career.js.
 */

import { tip } from "./tips.js";

export function createCompany({ state, formatEur, fmtKm, openScreen, tools }) {
  const { make, button, payButton, send, section } = tools;
  let picking = null; // the driver whose cars are on the list

  const data = () => state.career?.company || {};
  const eur = (v) => formatEur(v, 0);

  function row(tipKey, label, value, cls = "") {
    const el = tip(make("div", "gd-row"), tipKey);
    el.append(make("span", "", label), make("strong", cls, value));
    return el;
  }

  function bar(share) {
    const track = make("div", "veh-bar");
    const fill = make("div", "veh-bar-fill mo-fill");
    fill.style.width = `${Math.max(2, Math.min(100, share * 100))}%`;
    track.append(fill);
    return track;
  }

  function foundCard({ price, income, have_income: earned, jobs, have_jobs: done }) {
    const card = make("div", "gar-card cr-static mo-card");
    const ready = earned >= income && done >= jobs;
    card.append(
      make("div", "gar-name", "Start your own company"),
      make("p", "cr-note", "Hire drivers who earn money with your spare cars while you drive."),
      row("company.need", "Earned with jobs", `${eur(Math.min(earned, income))} of ${eur(income)}`, earned >= income ? "pos" : ""),
      row("company.need", "Jobs done", `${Math.min(done, jobs)} of ${jobs}`, done >= jobs ? "pos" : ""),
      tip(bar(Math.min(earned / income, done / jobs)), "company.need")
    );
    if (ready) {
      const foot = make("div", "cr-btns");
      foot.append(tip(payButton("company", "Found it", price, () => send("/api/company/found", {}, "Not Possible")), "company.found"));
      card.append(foot);
    } else {
      card.append(row("company.found", "Then it costs", eur(price)));
    }
    return card;
  }

  const net = (driver, car) => Math.round(car.take * driver.skill) - driver.wage;

  function carRow(driver, car) {
    const el = make("div", "co-car");
    const text = make("div", "co-text");
    text.append(
      make("strong", "", car.name),
      make("span", "", car.block || `+${eur(net(driver, car))} a day${car.wear ? `, about ${eur(car.wear)} of wear` : ""}`)
    );
    el.append(tip(text, "company.car"));
    if (!car.block) {
      el.append(
        tip(button("Send", "buy", () => {
          picking = null;
          send("/api/company/send", { driver: driver.id, car_id: car.id }, "Not Possible");
        }), "company.send")
      );
    }
    return el;
  }

  function driverCard(driver, cars, full) {
    const card = make("div", `gar-card cr-static mo-card${driver.out ? " co-out" : ""}`);
    card.append(make("div", "gar-name", driver.name), make("p", "cr-note", driver.about));
    const { out } = driver;
    if (out) {
      card.append(row("company.so_far", out.car, `+${eur(out.so_far)} so far`, "pos"));
    } else {
      card.append(
        row("company.skill", "Skill", `${Math.round(driver.skill * 100)}%`),
        row("company.wage", "Wage", `${eur(driver.wage)} a day`)
      );
    }
    const foot = make("div", "cr-btns");
    if (out) foot.append(tip(button("Call back", "link", () => send("/api/company/back", { driver: driver.id }, "Not Possible")), "company.back"));
    else if (!full) {
      foot.append(
        tip(button(picking === driver.id ? "Close" : "Hire", "link", () => {
          picking = picking === driver.id ? null : driver.id;
          render();
        }), "company.pick")
      );
    }
    card.append(foot);
    if (!out && !full && picking === driver.id) card.append(...cars.map((car) => carRow(driver, car)));
    return card;
  }

  function render() {
    const { on, founded, need, day, earned, drivers, cars, max_out: most } = data();
    document.getElementById("app-company")?.classList.toggle("hidden", !on);
    if (!on && state.screen === "company") openScreen("home");
    const feed = document.getElementById("company-feed");
    if (!on || !feed) return;
    const out = drivers.filter((d) => d.out).length;
    const pill = document.getElementById("company-pill");
    pill.classList.toggle("hidden", !founded);
    pill.textContent = `${out} of ${most} out`;

    const next = make("div");
    if (founded) {
      tip(section(next, "Payday", out ? `in ${fmtKm(day.next_km)}` : "Nobody is out"), "company.payday");
      const card = make("div", "gar-card cr-static mo-card");
      card.append(
        tip(bar(out ? 1 - day.next_km / day.km : 0), "company.payday"),
        row("company.earned", "Earned for you so far", eur(earned)),
        make("p", "cr-hint", `A working day is ${fmtKm(day.km, 0)} that you drive. Parked or with EifelRP closed, nobody earns.`)
      );
      next.append(card);
      tip(section(next, "Drivers", `Up to ${most} at a time`), "company.drivers");
      next.append(...drivers.map((d) => driverCard(d, cars, out >= most)));
    } else {
      next.append(foundCard(need));
    }
    // Redrawn while driving: only when something changed, so the button stays under the finger.
    if (feed.dataset.look === next.innerHTML) return;
    feed.dataset.look = next.innerHTML;
    const at = feed.scrollTop;
    feed.replaceChildren(...next.children);
    feed.scrollTop = at;
  }

  return {
    render,
    /** "Nina Brandt" while a driver has this car, or "". */
    outWith: (car) => data().drivers?.find((d) => d.out?.car_id === car.id)?.name || "",
  };
}
