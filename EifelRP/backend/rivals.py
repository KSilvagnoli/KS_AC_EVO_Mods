"""
EifelRP — Rivals who text when they beat your time
===================================================
Four made-up drivers in the Messages app. Switch "rivals" in Settings.

A rival only answers a time you drove in a time trial (`time_trials.py`): the same route, a car of the same
class, up to 2.5% faster. They never get closer than 5% to the time of that class's reference car, so every
time of theirs can be beaten. The medal times play no part in it.

At most one new challenge every four hours, three open at once, and only after two quiet minutes without a
job, quest, trial or Nordschleife lap. Beating one gets an answer and, once per route and class, a little money.

Texts and challenges are kept in the `meta` table. In the message table the original EifelRP would count
texts as unread that it can't show.
"""

from __future__ import annotations

from datetime import datetime
import random
import time
from typing import Any

from backend.car_catalog import CAR_BY_ID, CAR_TIERS
from backend.contracts import _round10, compute_contract_payout
from backend.nordschleife import format_lap_time
from backend.telemetry import is_eifel_free_roam

META_KEY = "rivals"
GAP_SEC = 4 * 3600.0
QUIET_SEC = 120.0
MIN_AGE_SEC = 30 * 60.0  # a rival needs time to drive it too
MAX_OPEN = 3
FLOOR = 1.05  # over the reference car's time
MIN_LEAD = 0.003  # a rival who can't be at least this much faster stays quiet
REWARD_SHARE = 0.03  # of what a courier job over the route pays
KEEP_TEXTS = 30

# `lead`: how much faster than you they are. `cars`: what they drive in each class.
RIVALS: dict[str, dict[str, Any]] = {
    "rival_tobi": {
        "name": "Tobi Krüger", "role": "Student from Kelberg", "badge": "TK", "color": "#fb923c", "accent": "rgba(251, 146, 60, 0.16)",
        "lead": (0.003, 0.010),
        "cars": {"starter": "vw_golf_mk1_gti", "street": "hyundai_i30_n", "sport": "bmw_m2_g87", "super": "porsche_718_gt4_rs", "gt": "ktm_xbow_gt2"},
        "challenge": (
            "Ha! {route} in {time}. That's {gap} s quicker than you, and I even had a pizza on the back seat.",
            "Skipped a lecture, took the {car}, did {route} in {time}. Worth it. Your turn!",
            "Guess who is {gap} s faster than you from {route}? Me! {time}. I took a photo of the clock.",
            "{time} for {route}. I told everybody already, so please don't beat it before the weekend.",
        ),
        "reply": (
            "Nooo, {time}?! And I had just told my sister about it.",
            "{time}. OK, that was good. I'm blaming the tires.",
            "You did {time}? I need a new car. Or a new right foot.",
        ),
    },
    "rival_jonas": {
        "name": "Jonas Becker", "role": "Baker in Adenau", "badge": "JB", "color": "#a3e635", "accent": "rgba(163, 230, 53, 0.16)",
        "lead": (0.005, 0.015),
        "cars": {"starter": "mazda_mx5_nd", "street": "vw_golf_8_gti_cs", "sport": "audi_rs6_avant", "super": "ferrari_purosangue", "gt": "amg_gt2"},
        "challenge": (
            "Good morning! The bread was done early, so I drove {route}. {time}, {gap} s under yours.",
            "Took the {car} out before the shop opened. {route}: {time}. The roads are lovely when you're asleep.",
            "I had rolls to deliver and no time to lose. {route} in {time}. Still warm when I got there!",
            "My wife says I should tell you: {time} for {route}. She held the stopwatch.",
        ),
        "reply": (
            "{time}! Well driven. Come by the shop, there's a pretzel waiting for you.",
            "You beat me with {time}. I'll have to get up even earlier.",
            "Very nice, {time}. I was just getting used to being faster.",
        ),
    },
    "rival_sofie": {
        "name": "Sofie Hartmann", "role": "Mechanic in Meuspath", "badge": "SH", "color": "#22d3ee", "accent": "rgba(34, 211, 238, 0.16)",
        "lead": (0.010, 0.020),
        "cars": {"starter": "toyota_ae86", "street": "honda_s2000", "sport": "lotus_exige_v6_cup", "super": "audi_r8_gt4_evo", "gt": "porsche_935"},
        "challenge": (
            "Test drive after work: {route}, {time}. You lose the {gap} s in the slow corners, if you want to know.",
            "New brake pads in the {car}. {route} in {time}. I think they work.",
            "I looked at your time for {route} and then I drove {time}. Brake later, turn in earlier.",
            "{route}: {time}. No magic, just good tire pressures.",
        ),
        "reply": (
            "{time}. I checked it twice. Good work.",
            "OK, {time} is clean. What did you change on the car?",
            "You found the time in the slow corners, didn't you? {time}. Respect.",
        ),
    },
    "rival_renate": {
        "name": "Renate Vogt", "role": "Retired rally co-driver", "badge": "RV", "color": "#f472b6", "accent": "rgba(244, 114, 182, 0.16)",
        "lead": (0.015, 0.025),
        "cars": {"starter": "datsun_240z", "street": "audi_sport_quattro", "sport": "bmw_m3_e46_csl", "super": "ferrari_288_gto", "gt": "ferrari_f40_lm"},
        "challenge": (
            "My dear, I drove {route} in {time} today. The {car} still knows the way, and so do I.",
            "I found my old pace notes for {route}. {time}. They are from 1983, but the corners haven't moved.",
            "{route}, {time}. That is {gap} s better than you, and I stopped to let a tractor out.",
            "The doctor told me to get some fresh air, so I opened the window. {route} in {time}.",
        ),
        "reply": (
            "{time}! Wonderful. I would have read the notes for you any day.",
            "Very good, my dear. {time}. Now I have something to do again.",
            "{time}. In my day that would have won a stage. Don't let it go to your head.",
        ),
    },
}


class Rivals:
    def __init__(self, db: Any, garage: Any, config: dict[str, Any], trials: Any, rng: random.Random | None = None) -> None:
        self.db = db
        self.garage = garage
        self.config = config  # the career's switches
        self.trials = trials
        self.rng = rng or random.Random()
        self.clock = time.time
        self._quiet_from: float | None = None
        self._load(db.get_meta_json(META_KEY) or {})

    def _load(self, saved: dict[str, Any]) -> None:
        self.open: dict[str, dict[str, Any]] = saved.get("open") or {}  # "route:class" -> who, sec
        self.paid: list[str] = saved.get("paid") or []  # "route:class"
        self.texts: dict[str, list[dict[str, Any]]] = saved.get("texts") or {}
        self.used: dict[str, int] = saved.get("used") or {}  # lines said so far, so that they take turns
        self.last_at = float(saved.get("last_at") or 0.0)

    def _save(self) -> None:
        self.db.set_meta_json(
            META_KEY, {"open": self.open, "paid": self.paid, "texts": self.texts, "used": self.used, "last_at": self.last_at}
        )

    def reset_all(self) -> None:
        self._load({})
        self._save()

    @property
    def on(self) -> bool:
        return bool(self.config["rivals"] and self.config["time_trials"])

    # --- Challenges ---
    def update(self, frame: dict[str, Any], now: float, busy: bool) -> dict[str, Any] | None:
        """Once per telemetry frame. Returns a message event when a rival texts."""
        if not self.on or busy or not is_eifel_free_roam(frame) or int(frame["status_code"]) != 2:
            self._quiet_from = None
            return None
        if self._quiet_from is None:
            self._quiet_from = now
        if now - self._quiet_from < QUIET_SEC:
            return None
        self._quiet_from = now  # look again in two minutes
        if len(self.open) >= MAX_OPEN or 0.0 <= self.clock() - self.last_at < GAP_SEC:
            return None
        return self._challenge(frame)

    def _your_times(self) -> list[tuple[str, str, float]]:
        """Route, class and your fastest time, where an answer would make sense."""
        tiers = {str(c["tier"]) for c in self.garage.owned} or set(CAR_TIERS)
        out = []
        for rid, cars in self.trials.best.items():
            for tier in tiers:
                times = [b for b in cars.values() if b["tier"] == tier]
                if not times or rid not in self.trials.routes or f"{rid}:{tier}" in self.open:
                    continue
                best = min(times, key=lambda b: b["sec"])
                old = self.clock() - datetime.fromisoformat(best["at"]).timestamp() >= MIN_AGE_SEC
                if old and self._floor(rid, tier) <= best["sec"] * (1.0 - MIN_LEAD):
                    out.append((rid, tier, float(best["sec"])))
        return sorted(out)

    def _floor(self, route_id: str, tier: str) -> float:
        return self.trials.routes[route_id]["ideal"][tier] * FLOOR

    def _challenge(self, frame: dict[str, Any]) -> dict[str, Any] | None:
        times = self._your_times()
        free = [r for r in RIVALS if r not in {c["who"] for c in self.open.values()}]
        if not times or not free:
            return None
        rid, tier, yours = self.rng.choice(times)
        who = self.rng.choice(free)
        sec = round(max(self._floor(rid, tier), yours * (1.0 - self.rng.uniform(*RIVALS[who]["lead"]))), 1)
        self.open[f"{rid}:{tier}"] = {"who": who, "sec": sec}
        self.last_at = self.clock()
        car = CAR_BY_ID[RIVALS[who]["cars"][tier]]["name"]
        return self._say(
            who, "challenge", frame, extra=f" ({CAR_TIERS[tier]['label']} class)",
            route=self.trials.routes[rid]["name"], time=format_lap_time(sec), gap=f"{yours - sec:.1f}", car=car,
        )

    def finished(self, run: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any] | None:
        """After every finished trial. `run` is `TimeTrials.last`. An event with "paid" changed the bank."""
        key = f"{run['route']}:{run['tier']}"
        dare = self.open.get(key)
        if not self.on or dare is None or run["sec"] >= dare["sec"]:
            return None
        del self.open[key]
        who, reward = dare["who"], 0
        if key not in self.paid:
            self.paid.append(key)
            reward = rival_reward(self.trials.routes[run["route"]]["road_m"], run["tier"])
        event = self._say(who, "reply", frame, extra=f" A bet is a bet, here's €{reward}." if reward else "", time=format_lap_time(run["sec"]))
        if reward:
            self.db.record_transaction(
                kind="income", amount=reward, title=f"Trial · Beat {RIVALS[who]['name']}", detail=f"{run['name']} in {format_lap_time(run['sec'])}",
                car_model=run["car"], game_clock=event["message"]["game_clock"],
            )
        return {**event, "paid": reward}

    def _say(self, who: str, kind: str, frame: dict[str, Any], extra: str = "", **words: str) -> dict[str, Any]:
        rival, turn = RIVALS[who], f"{who}:{kind}"
        lines, n = rival[kind], self.used.get(turn, 0)
        self.used[turn] = n + 1
        text = {
            "id": f"{turn}:{n}", "contact_id": who, "body": lines[n % len(lines)].format(**words) + extra, "quest_id": "", "read": False,
            "game_clock": str((frame.get("clock") or {}).get("formatted") or ""),
        }
        self.texts[who] = [*self.texts.get(who, []), text][-KEEP_TEXTS:]
        self._save()
        return {"type": "npc_message", "message": text, "contact": {"id": who, "name": rival["name"]}}

    # --- What the pages show ---
    def to_beat(self, route_id: str, tier: str) -> dict[str, Any] | None:
        dare = self.open.get(f"{route_id}:{tier}") if self.on else None
        return {"name": RIVALS[dare["who"]]["name"], "sec": dare["sec"]} if dare else None

    def mark_read(self, contact_id: str | None) -> None:
        for who in [contact_id] if contact_id else list(self.texts):
            for text in self.texts.get(who, ()):
                text["read"] = True
        self._save()

    def add_to(self, snap: dict[str, Any]) -> dict[str, Any]:
        """Puts the rivals who have texted at the top of the Messages app."""
        if not self.on:
            return snap
        contacts = []
        for who, texts in self.texts.items():
            unread = sum(not t["read"] for t in texts)
            snap["threads"][who] = texts
            snap["unread_total"] += unread
            contacts.append({
                "id": who, **{k: RIVALS[who][k] for k in ("name", "role", "badge", "color", "accent")},
                "unread_count": unread, "message_count": len(texts), "last_body": texts[-1]["body"], "last_clock": texts[-1]["game_clock"],
                "available_quests": 0, "completed_quests": 0,
            })
        snap["contacts"] = contacts + snap["contacts"]
        return snap


def rival_reward(road_m: float, tier: str) -> int:
    return int(_round10(compute_contract_payout(road_m)["base_eur"] * CAR_TIERS[tier]["payout_mult"] * REWARD_SHARE))
