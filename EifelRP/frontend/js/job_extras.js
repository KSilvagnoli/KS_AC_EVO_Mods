/**
 * EifelOS — What a courier job pays on top of its base, and the requirements some jobs have.
 * The backend sends both as `extra_pay` on the job. Without it nothing here draws anything.
 */

import { tip } from "./tips.js";

function make(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}

/** Money on top of the base. A missed requirement no longer counts. */
export function extraSum(job, live) {
  const states = live?.needs || job.needs || [];
  const missed = new Set(states.filter((n) => n.state === "missed").map((n) => n.kind));
  return (job.extra_pay || []).reduce((sum, e) => (missed.has(e.kind) ? sum : sum + Number(e.eur || 0)), 0);
}

/** On an offer: the biggest reasons in a few words, and what each requirement asks. */
export function extraLines(job) {
  const extras = job.extra_pay || [];
  const why = extras.filter((e) => !e.need).sort((a, b) => b.pct - a.pct);
  const lines = [];
  if (why.length) lines.push(tip(make("div", "jx-why", why.map((e) => `${e.name} +${e.pct}%`).join(" · ")), "extra.why"));
  for (const need of extras.filter((e) => e.need)) {
    const row = tip(make("div", "jx-need"), "extra.need");
    row.append(make("strong", "", `${need.name} +${need.pct}%`), make("span", "", need.text));
    lines.push(row);
  }
  return lines;
}

const MARKS = { ok: "✓", wait: "!", missed: "✕" };

/** On the running job: every requirement and whether it still holds. */
export function needLines(job, live, formatEur) {
  return (live?.needs || job?.needs || []).map((need) => {
    const row = tip(make("div", `jx-live ${need.state}`), "extra.state");
    const head = make("div", "jx-head");
    head.append(make("strong", "", `${MARKS[need.state]} ${need.name}`), make("span", "", `${need.state === "missed" ? "Lost " : "+"}${formatEur(need.eur, 0)}`));
    row.append(head, make("span", "", need.text));
    return row;
  });
}
