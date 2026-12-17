/**
 * EifelOS — Career screens: license card, used car market, and the Shop tab
 * (servicing, parts fitted in ACE, the parts shop and named builds).
 * `phone.js` hands over its shared state and helpers and calls the render functions.
 */

import { tip } from "./tips.js";

const PART_STATE = { fitted: "Fitted", ordered: "Ordered", owned: "In your garage" };

export function createCareer({ state, carPictures, apiReq, showNotif, formatEur, fmtKm, fmtMass, unitText, rerenderGarage, rerenderBank, rerenderCompany }) {
  const view = { carKey: null, shelfOpen: false, armed: null, armTimer: 0, busy: false, buildName: "", carName: null };

  const data = () => state.career || {};
  const balance = () => Number(state.economy?.wallet?.balance ?? 0);

  // --- Small DOM helpers ---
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

  /** A button that spends money: the first tap asks, the second one does it. */
  function payButton(key, label, price, onPay, cls = "buy") {
    const armed = view.armed === key;
    const short = price - balance();
    const btn = button(armed ? "Confirm?" : `${label}${price > 0 ? ` ${formatEur(price, 0)}` : ""}`, armed ? "armed" : cls, () => {
      if (short > 0) {
        showNotif("Not Enough Money", `You need ${formatEur(short, 0)} more.`, "€", 2800, "warn");
        return;
      }
      clearTimeout(view.armTimer);
      if (armed || price <= 0) {
        view.armed = null;
        onPay();
        return;
      }
      view.armed = key;
      view.armTimer = setTimeout(() => {
        view.armed = null;
        rerender();
      }, 3500);
      rerender();
    });
    if (short > 0) btn.classList.add("dim");
    return btn;
  }

  async function send(path, body, failTitle) {
    if (view.busy) return null;
    view.busy = true;
    try {
      const res = await apiReq("POST", path, body);
      if (res.career) state.career = res.career;
      return res;
    } catch (err) {
      showNotif(failTitle, err.message, "!", 4200, "warn");
      return null;
    } finally {
      view.busy = false;
      rerender();
    }
  }

  function rerender() {
    if (state.screen === "garage") rerenderGarage();
    if (state.screen === "profile") renderLicense();
    if (state.screen === "company") rerenderCompany();
    rerenderBank(); // its Bills tab comes and goes with the switches
  }

  function bar(left) {
    const track = make("div", "veh-bar");
    const fill = make("div", `veh-bar-fill cr-life${left < 10 ? " low" : left < 25 ? " mid" : ""}`);
    fill.style.width = `${Math.max(2, Math.min(100, left))}%`;
    track.appendChild(fill);
    return track;
  }

  // --- Driver Profile: license ---
  function renderLicense() {
    const host = document.getElementById("prof-license");
    if (!host) return;
    const lic = data().license;
    const on = Boolean(lic && data().config?.license);
    host.classList.toggle("hidden", !on);
    if (!on) return;
    host.innerHTML = "";
    host.classList.toggle("suspended", lic.suspended);

    const top = tip(make("div", "cr-row"), "license.points");
    top.append(make("strong", "cr-title", lic.suspended ? "License Suspended" : "Driver's License"));
    top.append(make("span", "cr-mono", `${lic.points} of ${lic.limit} points`));
    const pips = tip(make("div", "cr-pips"), "license.points");
    for (let i = 0; i < lic.limit; i += 1) pips.appendChild(make("i", i < lic.points ? "on" : ""));

    let text;
    if (lic.suspended) {
      text = `No rides or NurbTaxi for ${fmtKm(lic.suspended_km)} more without a ticket. Courier jobs stay open.`;
    } else if (lic.points === 0) {
      text = `Clean. At ${lic.limit} points you lose rides and NurbTaxi for a while.`;
    } else {
      text = `Drive ${fmtKm(lic.next_point_km)} without a ticket to clear a point.`;
    }
    host.append(top, pips, tip(make("p", "cr-note", text), "license.next"));

    if (lic.points > 0 || lic.suspended) {
      const foot = tip(make("div", "cr-row"), "license.course_wait");
      if (!lic.suspended && lic.course_km > 0) {
        foot.append(make("span", "cr-mono", `Next course in ${fmtKm(lic.course_km)}`));
      } else {
        foot.append(make("span", "cr-mono", lic.suspended ? "Course ends it now" : `Course clears ${lic.course_points} points`));
        foot.append(tip(payButton("course", "Take course", lic.course_eur, () => send("/api/career/course", {}, "Course Failed")), "license.course"));
      }
      host.appendChild(foot);
    }
  }

  // --- Garage: used cars ---
  function listingCard(car) {
    const card = tip(make("div", "gar-card cr-static"), "used.about");
    const top = make("div", "gar-row-top");
    const badges = make("div", "gar-badges");
    badges.append(tip(make("span", `gar-tier-tag ${car.tier}`, `${car.tier_code} ${car.tier_label}`), "garage.tier"));
    badges.append(make("span", "gar-mult", `${car.year || ""}${car.power_hp ? ` · ${car.power_hp} hp` : ""}`));
    top.append(badges, tip(make("span", "gar-price", formatEur(car.ask, 0)), "used.ask"));
    card.append(top, make("div", "gar-name", car.name));
    card.append(make("div", "gar-stat", `${fmtKm(car.km, 0).replace(/\B(?=(\d{3})+(?!\d))/g, ",")} · ${car.claim} · New ${formatEur(car.new_price, 0)}`));
    card.append(tip(make("p", "cr-quote", `“${car.blurb}” ${car.seller}`), "used.quote"));

    if (car.wear) {
      card.append(tip(make("div", "gar-stat", car.wear.map((w) => `${w.label} ${w.left}%`).join(" · ")), "used.wear"));
      card.append(
        car.fault
          ? tip(make("div", "cr-flag bad", `${car.fault.name} · ${formatEur(car.fault.cost, 0)} to fix`), "used.fault")
          : tip(make("div", "cr-flag good", "Inspected: no hidden faults"), "used.sound")
      );
    }
    if (car.reply) card.append(tip(make("p", "cr-reply", unitText(car.reply)), "used.reply"));

    const btns = make("div", "cr-btns");
    if (!car.agreed) {
      for (const pct of [5, 10, 20]) {
        btns.append(
          tip(button(`-${pct}%`, "sell", async () => {
            const res = await send(
              "/api/market/offer",
              { listing_id: car.id, amount: car.ask * (1 - pct / 100) },
              "Offer Failed"
            );
            if (res?.outcome === "gone") showNotif("No Deal", `${car.seller} sold the ${car.name} to someone else.`, "!", 3400, "warn");
          }), "used.offer")
        );
      }
    }
    if (!car.inspected) {
      btns.append(tip(payButton(`look:${car.id}`, "Inspect", car.inspect_eur, () => send("/api/market/inspect", { listing_id: car.id }, "Inspection Failed"), "link"), "used.inspect"));
    }
    btns.append(
      tip(payButton(`used:${car.id}`, car.agreed ? "Buy" : "Pay", car.ask, async () => {
        const res = await send("/api/market/buy", { listing_id: car.id }, "Purchase Failed");
        if (res) state.garageTab = "owned";
        rerender();
      }), "used.buy")
    );
    card.append(btns);
    carPictures.addTo(card, car.catalog_id, "band");
    return card;
  }

  function renderMarket(feed) {
    const market = data().market || {};
    if (!data().config?.market) {
      feed.append(make("div", "mini-empty", "The used car market is switched off in Settings."));
      return;
    }
    if (!(state.garage?.owned || []).length) {
      feed.append(make("div", "mini-empty", "Claim your free starter in My Cars first."));
      return;
    }
    const mins = Math.max(1, Math.ceil(Number(market.left_sec || 0) / 60));
    feed.append(tip(make("div", "cr-hint", `Make an offer, inspect it, or pay up. New adverts after ${mins} min of driving.`), "used.timer"));
    for (const car of market.listings || []) feed.append(listingCard(car));
    if (!(market.listings || []).length) feed.append(make("div", "mini-empty", "Everything is sold. New adverts are on the way."));
  }

  // --- Garage: shop (service, parts, builds) ---
  /** Career cars first, then cars saved in ACE that are not part of the career. */
  function shopCars() {
    const owned = state.garage?.owned || [];
    const saved = data().workshop?.cars || [];
    const driving = state.garage?.current?.owned_car_id;
    const list = [];
    for (const car of owned) {
      const matches = saved.filter((s) => s.catalog_id === car.catalog_id);
      for (const s of matches.length ? matches : [null]) {
        list.push({ picture: s ? s.folder : car.catalog_id, key: s ? s.guid : `car:${car.id}`, label: s?.name || car.name, career: (data().cars || []).find((c) => c.id === car.id), saved: s, driving: car.id === driving });
      }
    }
    list.sort((a, b) => Number(b.driving) - Number(a.driving));
    for (const s of saved) if (!s.owned) list.push({ picture: s.folder, key: s.guid, label: s.name || s.model, career: null, saved: s, driving: false });
    return list;
  }

  function section(feed, title, right) {
    const head = make("div", "cr-sec");
    head.append(make("span", "", title));
    if (right) head.append(make("span", "cr-mono", right));
    feed.append(head);
    return head;
  }

  function renderService(feed, car) {
    if (!car || !data().config?.servicing) return;
    tip(section(feed, "Service", car.here ? "Garage price" : "Mobile mechanic +40%"), "shop.service");
    const card = make("div", "gar-card cr-static");
    const worn = car.parts.filter((p) => p.left < 99.5);
    for (const part of car.parts) {
      const row = tip(make("div", "cr-part"), "shop.wear");
      const name = make("div", "cr-part-name");
      name.append(make("span", "", part.label), make("span", "cr-mono", `${Math.round(part.left)}%`));
      const body = make("div", "cr-part-body");
      body.append(name, bar(part.left));
      row.append(body);
      if (part.left < 99.5) {
        row.append(tip(payButton(`svc:${car.id}:${part.key}`, "", part.price, () => send("/api/career/service", { car_id: car.id, jobs: [part.key] }, "Service Failed"), part.left < 25 ? "buy" : "sell"), "shop.service_pay"));
      }
      card.append(row);
    }
    if (car.fault) {
      const row = tip(make("div", "cr-part"), "shop.fault");
      row.append(make("div", "cr-flag bad", car.fault.name));
      row.append(tip(payButton(`svc:${car.id}:fault`, "Fix", car.fault.price, () => send("/api/career/service", { car_id: car.id, jobs: ["fault"] }, "Repair Failed")), "shop.fix"));
      card.append(row);
    }
    if (worn.length > 1) {
      const total = worn.reduce((sum, p) => sum + p.price, 0);
      card.append(tip(payButton(`svc:${car.id}:all`, "Service all", total, () => send("/api/career/service", { car_id: car.id, jobs: worn.map((p) => p.key) }, "Service Failed"), "link"), "shop.service_all"));
    }
    feed.append(card);
  }

  function renderParts(feed, car) {
    const power = car.power ? `${car.power.hp} hp · ${fmtMass(car.power.kg)}` : "";
    tip(section(feed, "Fitted in ACE", power), "shop.power");
    const card = make("div", "gar-card cr-static");
    for (const part of car.parts) {
      const row = tip(make("div", "cr-fit"), "shop.fitted");
      const left = make("span", "cr-fit-name");
      if (part.hex) {
        const dot = make("i", "cr-dot");
        dot.style.background = part.hex;
        left.append(dot);
      }
      left.append(make("span", "", part.label));
      row.append(left, make("span", `cr-mono${part.price > 0 ? " due" : ""}`, part.price > 0 ? formatEur(part.price, 0) : part.group));
      card.append(row);
    }
    if (car.bill > 0) {
      const foot = make("div", "cr-part");
      foot.append(make("div", "cr-flag bad", "New parts to pay for"));
      foot.append(tip(payButton(`bill:${car.guid}`, "Pay", car.bill, () => send("/api/workshop/pay", { guid: car.guid }, "Payment Failed")), "shop.bill"));
      card.append(foot);
    }
    feed.append(card);
  }

  function renderShelf(feed, car) {
    const here = data().at_garage;
    const special = data().workshop?.specialty;
    tip(section(feed, "Parts Shop", here || "Not at a garage"), "shop.garage");
    if (!car.shelf.length) {
      feed.append(make("div", "mini-empty", "Open this car in ACE's paint shop once. KS Workshop reads the parts it can take, and they show up here."));
      return;
    }
    if (here && special) feed.append(tip(make("div", "cr-hint", `15% off ${special} here.`), "shop.deal"));
    if (!here) feed.append(make("div", "cr-hint", "Park at any garage on the map to buy."));
    const ready = car.shelf.filter((p) => p.state === "new" || p.state === "owned").length;
    feed.append(tip(button(view.shelfOpen ? "Hide parts" : `Show ${ready} parts you can add`, "link", () => {
      view.shelfOpen = !view.shelfOpen;
      rerender();
    }), "shop.shelf"));
    if (!view.shelfOpen) return;
    const card = make("div", "gar-card cr-static");
    for (const part of car.shelf) {
      const row = make("div", "cr-fit");
      row.append(carPictures.tappable(make("span", "cr-fit-name", part.label), part.key, part.label));
      if (part.state === "fitted" || part.state === "ordered") row.append(tip(make("span", "cr-mono", PART_STATE[part.state]), "shop.part_state"));
      else if (!here) row.append(tip(make("span", "cr-mono", part.state === "owned" ? PART_STATE.owned : formatEur(part.price, 0)), part.state === "owned" ? "shop.use" : "shop.part_price"));
      else {
        row.append(tip(payButton(`part:${car.guid}:${part.key}`, part.state === "owned" ? "Use" : "", part.state === "owned" ? 0 : part.price, () => send("/api/workshop/order", { guid: car.guid, key: part.key }, "Order Failed"), part.deal ? "free" : "buy"), part.state === "owned" ? "shop.use" : "shop.part"));
      }
      card.append(row);
    }
    feed.append(card);
  }

  function nameField(tipKeys, placeholder, value, action, onInput, onDone) {
    const row = make("div", "cr-name");
    const input = make("input", "cr-input");
    input.type = "text";
    input.maxLength = 32;
    input.placeholder = placeholder;
    input.value = value;
    input.addEventListener("input", () => onInput(input.value));
    input.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") onDone(input.value);
      ev.stopPropagation();
    });
    input.addEventListener("blur", () => setTimeout(rerender, 150));
    row.append(tip(input, tipKeys[0]), tip(button(action, "link", () => onDone(input.value)), tipKeys[1]));
    return row;
  }

  function renderBuilds(feed, car) {
    tip(section(feed, "Named Builds", car.builds.length ? `${car.builds.length} saved` : ""), "shop.build");
    for (const build of car.builds) {
      const card = tip(make("div", `gar-card cr-static${build.fitted ? " driving" : ""}`), "shop.build");
      const top = make("div", "gar-row-top");
      top.append(make("span", "gar-name", build.name), make("span", "cr-mono", build.fitted ? "On the car now" : `${build.count} parts`));
      card.append(top);
      if (!build.fitted) {
        if (build.fit.length) card.append(make("div", "cr-note", `Fit: ${build.fit.join(", ")}`));
        if (build.remove.length) card.append(make("div", "cr-note", `Take off: ${build.remove.join(", ")}`));
      }
      const armed = view.armed === `del:${build.id}`;
      const btns = make("div", "cr-btns");
      btns.append(
        tip(button(armed ? "Delete it?" : "Delete", armed ? "armed" : "sell", () => {
          if (armed) {
            view.armed = null;
            send("/api/workshop/build/delete", { build_id: build.id }, "Delete Failed");
            return;
          }
          view.armed = `del:${build.id}`;
          rerender();
        }), "shop.build_delete")
      );
      card.append(btns);
      feed.append(card);
    }
    feed.append(
      nameField(["shop.build_name", "shop.build_save"], "Name this build…", view.buildName, "Save build", (v) => (view.buildName = v), async (v) => {
        const res = await send("/api/workshop/build", { guid: car.guid, name: v }, "Build Not Saved");
        if (!res) return;
        view.buildName = "";
        showNotif("Build Saved", `${v.trim()} is saved with everything on the car now.`, "🔧");
        rerender();
      })
    );
    feed.append(
      nameField(["shop.car_name", "shop.car_rename"], "Name this car…", view.carName ?? car.name, "Rename", (v) => (view.carName = v), async (v) => {
        const res = await send("/api/workshop/name", { guid: car.guid, name: v }, "Rename Failed");
        if (res) view.carName = null;
        rerender();
      })
    );
  }

  function renderShop(feed) {
    const cars = shopCars();
    if (!cars.length) {
      feed.append(make("div", "mini-empty", "Claim your free starter in My Cars first."));
      return;
    }
    const cur = cars.find((c) => c.key === view.carKey) || cars[0];
    if (cars.length > 1) {
      const chips = make("div", "cr-chips");
      for (const car of cars) {
        const chip = make("button", `gt-pill nav-item${car === cur ? " active" : ""}`, car.label);
        chip.type = "button";
        tip(chip, "shop.car");
        chip.addEventListener("click", () => {
          Object.assign(view, { carKey: car.key, shelfOpen: false, buildName: "", carName: null });
          rerender();
        });
        chips.append(chip);
      }
      feed.append(chips);
    }
    carPictures.stage(feed, cur.picture, cur.saved, view.shelfOpen && Boolean(cur.saved?.shelf.length));
    renderService(feed, cur.career);
    if (cur.saved) {
      renderParts(feed, cur.saved);
      if (cur.saved.owned) renderShelf(feed, cur.saved);
      renderBuilds(feed, cur.saved);
    } else {
      feed.append(make("div", "mini-empty", "Not saved in ACE yet. Customize this car once in ACE's paint shop to manage its parts here."));
    }
  }

  // --- Settings ---
  const SETTINGS = [
    ["license", "License Points"],
    ["servicing", "Wear & Servicing"],
    ["market", "Used Car Market"],
    ["parts_billing", "Pay for New Parts"],
    ["cargo_space", "Cargo Space"],
    ["job_extras", "Job Extras"],
    ["load_fuel", "Loads Use More Gas"],
    ["real_weight", "Real Weight", "Single player only. Needs the KS Weight app in the game."],
    ["car_sounds", "Car Sounds", "Works with the KS Car Sounds mod."],
    ["visible_cargo", "Visible Cargo", "Single player only. Needs the cargo package and the KS Cargo app in the game."],
    ["cargo_key", "Cargo Key", "Set a key for Optional Animation 1, 2 and 3 once in the game's controls."],
    ["time_trials", "Time Trials", "Timed routes with medals, in their own app."],
    ["rivals", "Rivals", "Needs Time Trials."],
    ["build_names", "Build Names in the Game", "Needs the KS Workshop app in the game."],
    ["car_pictures", "Car Pictures"],
    ["car_view", "3D Car in the Shop"],
    ["running_costs", "Insurance & Garage Rent"],
    ["loans", "Car Loans"],
    ["company", "Your Company", "Hire drivers who earn while you drive."],
    ["car_delivery", "Car Delivery"],
    ["night_work", "Night Work"],
  ];

  function renderSettings() {
    const host = document.getElementById("set-career");
    if (!host || !data().config) return;
    host.innerHTML = "";
    for (const [key, label, note] of SETTINGS) {
      if (key === "car_sounds" && !data().car_sounds) continue; // the mod is not installed
      const on = Boolean(data().config[key]);
      const row = make("button", "set-row nav-item");
      row.type = "button";
      row.append(make("span", "", label), make("strong", "", on ? "ON" : "OFF"));
      tip(row, `setting.${key}`);
      row.addEventListener("click", async () => {
        await send("/api/career/config", { [key]: !on }, "Setting Not Saved");
        renderSettings();
      });
      host.append(row);
      if (note) host.append(make("p", "set-note", note));
    }
  }

  return {
    /** For money.js, so its buttons ask twice and refresh the same way. */
    tools: { make, button, payButton, send, section },
    /** Draws the Used and Shop tabs. Returns false for the tabs phone.js draws itself. */
    renderTab(feed, tab) {
      if (tab !== "used" && tab !== "shop") return false;
      if (feed.contains(document.activeElement) && document.activeElement.tagName === "INPUT") return true;
      const at = feed.dataset.tab === tab ? feed.scrollTop : 0;
      feed.dataset.tab = tab;
      feed.innerHTML = "";
      if (tab === "used") renderMarket(feed);
      else renderShop(feed);
      feed.scrollTop = at;
      return true;
    },
    renderLicense,
    /** New state from the server. */
    update(career) {
      state.career = career;
      const warning = document.getElementById("cargo-alert");
      if (warning) {
        warning.textContent = career.cargo_alert || "";
        warning.classList.toggle("hidden", !career.cargo_alert);
      }
      const alert = (career.cars || []).some((c) => c.fault || c.parts.some((p) => p.left < 25)) || (career.workshop?.cars || []).some((c) => c.bill > 0);
      document.getElementById("gtab-shop")?.classList.toggle("cr-alert", alert && Boolean(career.config?.servicing || career.config?.parts_billing));
      rerender();
      renderSettings();
    },
    blockReason(jobType) {
      return unitText(data().block?.[jobType] || "");
    },
  };
}
