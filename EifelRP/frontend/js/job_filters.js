/**
 * EifelOS — Filters for the Courier, Rides and NurbTaxi boards.
 * The backend sends what can be chosen and what is chosen as `filters`, sorts the offers and
 * marks them with `match`. Here is the button, the sheet with the chips, and the lines on the board.
 */

import { moneyText } from "./units.js";
import { tip } from "./tips.js";

const PLACES = {
  courier: { screen: "jobs", button: "job-filter-btn", title: "Find jobs", rest: "Other jobs:" },
  rides: { screen: "rides", button: "ride-filter-btn", title: "Find rides", rest: "Other rides:" },
  taxi: { screen: "taxi", button: "taxi-filter-btn", title: "Find guests", rest: "Other guests:" },
};

function make(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

export function createJobFilters({ state, apiReq, showNotif, rerender }) {
  let open = null; // { section, set, sort, el } while the sheet is open

  const filter = (section) => state.contracts?.filters?.[section];

  function press(cls, text, key, onClick) {
    const btn = make("button", `nav-item ${cls}`, text);
    btn.type = "button";
    btn.addEventListener("click", onClick);
    return tip(btn, key);
  }

  function close() {
    if (!open) return false;
    open.el.remove();
    open = null;
    return true;
  }

  async function send(section, set, sort) {
    try {
      const res = await apiReq("POST", "/api/jobs/filter", { section, set, sort });
      if (res.contracts) state.contracts = res.contracts;
      close();
      rerender();
      document.getElementById(`${section === "courier" ? "jobs" : section}-feed`)?.scrollTo({ top: 0 });
    } catch (err) {
      showNotif("Filter Not Saved", err.message, "!", 3600, "warn");
    }
  }

  function chip(label, on, key, onClick) {
    const btn = press(`jf-chip${on ? " on" : ""}`, moneyText(label), key, onClick);
    btn.setAttribute("aria-pressed", String(on));
    return btn;
  }

  function row(label, chips) {
    const el = make("div", "jf-row");
    const line = make("div", "jf-chips");
    line.append(...chips);
    el.append(make("span", "jf-label", label), line);
    return el;
  }

  function draw() {
    const { section, set, sort, el } = open;
    const info = filter(section);
    const top = el.scrollTop;
    const head = make("div", "gd-head");
    head.append(make("strong", "", PLACES[section].title), press("mic-close", "✕", "filter.close", close));
    const rows = [
      row("Sort by", info.sorts.map((s) => chip(s.label, s.id === sort, "filter.sort", () => {
        open.sort = s.id;
        draw();
      }))),
      ...info.groups.map((g) =>
        row(g.label, g.choices.map((c) => {
          const chosen = set[g.key] || [];
          const on = chosen.includes(c.id);
          return chip(c.label, on, "filter.choice", () => {
            set[g.key] = on ? chosen.filter((id) => id !== c.id) : g.one ? [c.id] : [...chosen, c.id];
            draw();
          });
        }))
      ),
    ];
    const foot = make("div", "jf-foot");
    foot.append(
      press("bact-btn", "Clear", "filter.clear", () => send(section, {}, "")),
      press("bact-btn job-go", "Show", "filter.show", () => send(section, open.set, open.sort))
    );
    el.replaceChildren(head, ...rows, foot);
    el.scrollTop = top;
  }

  function show(section) {
    const info = filter(section);
    close();
    if (!info) return;
    const el = make("div", "gar-detail-sheet jf-sheet");
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-label", PLACES[section].title);
    open = { section, set: JSON.parse(JSON.stringify(info.set)), sort: info.sort, el };
    document.getElementById(`screen-${PLACES[section].screen}`).append(el);
    draw();
  }

  for (const [section, place] of Object.entries(PLACES)) {
    document.getElementById(place.button).addEventListener("click", () => show(section));
  }

  /** The button's count, and the line above the offers while a filter is on. */
  function boardTop(section, feed, offers) {
    const info = filter(section);
    const btn = document.getElementById(PLACES[section].button);
    const on = Boolean(info && (info.count || info.sort));
    btn.textContent = info?.count ? `Filter ${info.count}` : "Filter";
    btn.classList.toggle("on", on);
    if (!info?.count) return;
    const some = info.matches ? `${info.matches} of ${offers.length} match.` : "None match.";
    const strip = make("div", "jf-strip");
    strip.append(
      tip(make("span", "", moneyText(info.why ? `${some} ${info.why}` : some)), "filter.state"),
      press("jf-clear", "Clear", "filter.clear", () => send(section, {}, info.sort))
    );
    feed.append(strip);
  }

  /** Before the first offer that doesn't match: the line that says so. */
  function divider(section, feed, offer) {
    if (offer.match !== false || feed.querySelector(".jf-rest")) return;
    const n = filter(section)?.matches || 0;
    feed.append(tip(make("div", "jf-rest", `${n ? `Only ${n} ${n === 1 ? "matches" : "match"}. ` : ""}${PLACES[section].rest}`), "filter.rest"));
  }

  return { boardTop, divider, close };
}
