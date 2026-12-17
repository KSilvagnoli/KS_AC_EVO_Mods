/**
 * EifelOS — Running costs and car loans: the Bills tab in EifelBank, and the loan form,
 * insurance and rent on a dealer car. Everything comes from `career.money`; with both
 * switches off and no open loan nothing here draws anything.
 */

import { tip } from "./tips.js";

const LABELS = {
  insurance: ["Insurance", "INSURANCE BILL"],
  rent: ["Garage Rent", "GARAGE RENT"],
  loan: ["Loan Payment", "LOAN PAYMENT"],
  company: ["Company", "YOUR COMPANY"],
};

/** Name, receipt heading for the bank's own transaction kinds. Null for all others. */
export function billKind(kind) {
  return LABELS[kind] || null;
}

export function createMoney({ state, apiReq, formatEur, fmtKm, unitText, rerenderGarage, tools }) {
  const { make, button, payButton, send, section } = tools;
  const form = { car: null, quote: null, down: null, count: null };

  const data = () => state.career?.money || {};
  const eur = (v) => formatEur(v, 0);
  const balance = () => Number(state.economy?.wallet?.balance ?? 0);
  const perBill = (costs) => `/ ${fmtKm(costs.period_km, 0)}`;

  function row(tipKey, label, value, cls = "") {
    const el = tip(make("div", "gd-row"), tipKey);
    el.append(make("span", "", label), make("strong", cls, value));
    return el;
  }

  function card(...parts) {
    const el = make("div", "gar-card cr-static mo-card");
    el.append(...parts);
    return el;
  }

  function progress(share, cls = "") {
    const track = make("div", "veh-bar");
    const fill = make("div", `veh-bar-fill mo-fill ${cls}`);
    fill.style.width = `${Math.max(2, Math.min(100, share * 100))}%`;
    track.append(fill);
    return track;
  }

  function foot(...parts) {
    const el = make("div", "cr-btns");
    el.append(...parts);
    return el;
  }

  // --- EifelBank: Bills tab ---
  function renderCosts(feed, costs) {
    const { owed } = costs;
    if (owed) {
      tip(section(feed, "Open Bill", eur(owed.total)), "bills.open");
      const open = card();
      if (owed.insurance > 0) open.append(row("bills.open", "Insurance", eur(owed.insurance)));
      if (owed.rent > 0) open.append(row("bills.open", "Garage rent", eur(owed.rent)));
      open.append(
        make("p", "cr-note", "Repairs aren't covered until this is paid. No new bill comes before that."),
        foot(tip(payButton("bill", "Pay", owed.total, () => send("/api/money/bill", {}, "Payment Failed")), "bills.pay"))
      );
      feed.append(open);
    } else {
      tip(section(feed, "Next Bill", `in ${fmtKm(costs.next_km)}`), "bills.next");
      const rentText = costs.rent > 0 ? eur(costs.rent) : `${costs.free_cars} cars free`;
      feed.append(
        card(
          tip(progress(1 - costs.next_km / costs.period_km), "bills.next"),
          row("bills.run_up", "Insurance so far", eur(costs.run_up)),
          row("bills.rent", `Garage rent, ${costs.cars} ${costs.cars === 1 ? "car" : "cars"}`, rentText)
        )
      );
    }
    tip(section(feed, "Insurance", `Your rate ${costs.rate}%`), "bills.rate");
    const ins = tip(card(), "bills.cover");
    if (costs.car) ins.append(row("bills.premium", costs.car.name, `${eur(costs.car.premium)} ${perBill(costs)}`));
    ins.append(
      make("p", "cr-note", `Pays ${Math.round(costs.cover_share * 100)}% of a repair after your first ${eur(costs.excess)}.`),
      make(
        "p",
        "cr-hint",
        `Tickets and crashes raise your rate, up to ${costs.rate_max}%. Every ${fmtKm(costs.period_km, 0)} without one lowers it, down to ${costs.rate_min}%.`
      )
    );
    feed.append(ins);
  }

  function renderLoan(feed, loan) {
    tip(section(feed, "Car Loan", `${loan.paid} of ${loan.count} paid`), "bills.loan");
    const box = card(make("div", "gar-name", loan.name), tip(progress(loan.paid / loan.count, "loan"), "bills.loan"));
    if (loan.late > 0) {
      const late = tip(make("div", "cr-part"), "bills.late");
      late.append(make("div", "cr-flag bad", `${loan.late} late`));
      late.append(tip(payButton("loan:late", "Pay", loan.late_eur, () => send("/api/loan/late", {}, "Payment Failed")), "bills.late_pay"));
      box.append(late);
    }
    if (loan.next_eur > 0) box.append(row("bills.loan_next", `Next, in ${fmtKm(loan.next_km)}`, eur(loan.next_eur)));
    box.append(row("bills.loan_left", "Still to pay", eur(loan.left_eur)));
    box.append(
      make(
        "p",
        "cr-hint",
        loan.only_car
          ? "This is your only car, so the bank can't take it back."
          : `Miss ${loan.take_back_at} in a row and the bank takes the car back.`
      )
    );
    const off = tip(make("div", "cr-part"), "bills.payoff");
    off.append(
      make("div", "cr-flag good", loan.saves > 0 ? `Saves ${eur(loan.saves)} interest` : ""),
      tip(payButton("loan:off", "Pay off", loan.payoff, () => send("/api/loan/payoff", {}, "Payment Failed"), "link"), "bills.payoff")
    );
    box.append(off);
    feed.append(box);
  }

  /** Shows or hides the Bills tab. Returns true when it drew the feed. */
  function renderBills(feed) {
    const { costs, loan, loans } = data();
    const on = Boolean(costs || loan || loans);
    const tab = document.getElementById("btab-bills");
    tab?.classList.toggle("hidden", !on);
    tab?.classList.toggle("cr-alert", Boolean(costs?.owed || loan?.late));
    if (!on && state.bankTab === "bills") {
      state.bankTab = "activity";
      document.getElementById("btab-activity")?.classList.add("active");
    }
    if (state.bankTab !== "bills") {
      feed.dataset.tab = "";
      return false;
    }
    const at = feed.dataset.tab === "bills" ? feed.scrollTop : 0;
    feed.dataset.tab = "bills";
    feed.innerHTML = "";
    if (costs) renderCosts(feed, costs);
    if (loan) renderLoan(feed, loan);
    else if (loans) {
      tip(section(feed, "Car Loan", loans.limit > 0 ? `up to ${eur(loans.limit)}` : ""), "bills.loan_limit");
      feed.append(card(make("p", "cr-note", unitText(loans.reason) || "Open a car at the dealer and tap Finance.")));
    }
    feed.scrollTop = at;
    return true;
  }

  // --- Garage: what a sale leaves once the loan is paid ---
  const loanOn = (car) => (data().loan?.car_id === car.id ? data().loan : null);

  function sellNet(car) {
    const refund = Number(car.resale_eur || 0);
    const loan = loanOn(car);
    if (!loan) return refund;
    return Math.max(refund - loan.payoff, -Math.max(0, balance() - Number(loan.living)));
  }

  // --- Dealer: loans ---
  /** "Loan: $2,700 down" for a car that is too dear to buy outright. Empty when the bank says no. */
  function cardHint(price) {
    const { loans } = data();
    if (!loans || loans.reason) return "";
    const down = Math.ceil(Math.max(loans.down_min * price, price - loans.limit) / 10) * 10;
    return balance() >= down + loans.living ? `Loan: ${eur(down)} down` : "";
  }

  async function openForm(id) {
    Object.assign(form, { car: id, quote: null });
    rerenderGarage();
    try {
      const quote = await apiReq("POST", "/api/loan/quote", { catalog_id: id });
      if (form.car !== id) return;
      form.quote = quote;
      const downs = quote.offers.map((o) => o.down);
      if (!downs.includes(form.down)) form.down = downs[0];
      if (!quote.offers.some((o) => o.count === form.count)) form.count = quote.offers[1]?.count;
    } catch (err) {
      form.quote = { reason: err.message, offers: [] };
    }
    rerenderGarage();
    document.getElementById("gd-loan")?.scrollIntoView({ block: "nearest" });
  }

  function chips(tipKey, label, values, current, text, onPick) {
    const wrap = tip(make("div", "mo-pick"), tipKey);
    wrap.append(make("span", "cr-mono", label));
    const line = make("div", "mo-chips");
    for (const value of values) {
      const chip = make("button", `gt-pill nav-item${value === current ? " active" : ""}`, text(value));
      chip.type = "button";
      chip.addEventListener("click", () => {
        onPick(value);
        rerenderGarage();
      });
      line.append(chip);
    }
    wrap.append(line);
    return wrap;
  }

  function loanForm(entry) {
    const box = make("div", "gd-rows mo-form");
    const { quote } = form;
    if (!quote) {
      box.append(make("p", "cr-hint", "Asking the bank…"));
      return box;
    }
    if (quote.reason) {
      box.append(make("p", "cr-note", unitText(quote.reason)));
      return box;
    }
    const offer = quote.offers.find((o) => o.down === form.down && o.count === form.count) || quote.offers[0];
    const uniq = (key) => [...new Set(quote.offers.map((o) => o[key]))];
    const period = fmtKm(quote.period_km, 0);
    const share = Math.round(offer.pay_share * 100);
    box.append(
      chips("loan.down", "Down payment", uniq("down"), offer.down, eur, (v) => (form.down = v)),
      chips("loan.count", "Instalments", uniq("count"), offer.count, String, (v) => (form.count = v)),
      row("loan.borrowed", "Borrowed", eur(offer.amount)),
      row("loan.interest", "Interest", eur(offer.interest)),
      row("loan.each", `Every ${period}`, eur(offer.each), "gold"),
      row("loan.share", "Of your courier pay", `about ${share}%`, share > 50 ? "warn" : ""),
      row("loan.total", "You pay in total", eur(offer.down + offer.total)),
      make(
        "p",
        "cr-hint",
        `That is all you ever pay. The first one comes after ${period}. Miss ${quote.take_back_at} in a row and the bank takes the car back.`
      )
    );
    const btns = make("div", "gd-actions");
    btns.append(
      tip(payButton(`loan:${entry.id}:${offer.down}:${offer.count}`, "Sign and pay", offer.down, async () => {
        const res = await send("/api/loan/sign", { catalog_id: entry.id, down: offer.down, count: offer.count }, "Loan Not Signed");
        if (res) {
          form.car = null;
          state.garageTab = "owned";
          rerenderGarage();
        } else openForm(entry.id);
      }), "loan.sign")
    );
    box.append(btns);
    return box;
  }

  /** Adds insurance, rent and the loan to the car sheet. */
  function decorateDetail({ entry, ownedEntry, isFree }) {
    const rows = document.getElementById("gd-rows");
    const actions = document.getElementById("gd-actions");
    document.getElementById("gd-loan")?.remove();
    const { costs, loan, loans } = data();
    if (ownedEntry) {
      if (loan && loanOn(ownedEntry)) rows.append(row("garage.loan", "Loan", `${eur(loan.payoff)} to pay off`, "warn"));
      return;
    }
    if (!entry) return;
    if (costs) {
      const [base, part] = costs.premium[entry.tier] || costs.premium.starter;
      rows.append(row("garage.insurance", "Insurance", `${eur(((base + entry.price_eur * part) * costs.rate) / 100)} ${perBill(costs)}`));
      if (costs.rent_next > 0) rows.append(row("garage.rent", "Garage rent", `+${eur(costs.rent_next)} ${perBill(costs)}`));
    }
    if (!loans || isFree) return;
    const open = form.car === entry.id;
    actions.append(
      tip(button(open ? "Close loan" : "Finance", "link", () => {
        if (!open) return openForm(entry.id);
        form.car = null;
        return rerenderGarage();
      }), "loan.open")
    );
    if (open) {
      const box = loanForm(entry);
      box.id = "gd-loan";
      actions.before(box);
    }
  }

  return { renderBills, decorateDetail, cardHint, sellNet, loanOn };
}
