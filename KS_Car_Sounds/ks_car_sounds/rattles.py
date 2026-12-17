"""
Trim that rattles over bumps and creaks in corners: nearly nothing in a new car, plenty in a tired or
damaged one.

How much is the largest of three: the car's own level from the set, what EifelRP says about its wear
(see board_note.py), and the damage the game shows.
"""
from __future__ import annotations

import random

from live import Live
from sound import Sound

BUMPS = (("heavy", 1.3), ("medium", 0.7), ("light", 0.35))  # g upwards or downwards
SOONER = 0.35  # a car that rattles badly does so at smaller bumps
GATHER = 0.065  # seconds; front and rear wheels over the same bump
GAP = (0.11, 0.26)
MOVING = 5  # km/h
FROM_DAMAGE = 0.9
LOOSE_FROM, REAR_LOWPASS = 0.35, 1800  # damage at which something hangs loose; Hz from behind
KNOCKS_FROM = 0.3  # worn suspension
ROLL_IN, ROLL_OUT, ROLL_SMOOTH, CREAK_GAP = 0.45, 0.25, 0.3, 4.0  # g sideways, seconds
REPORT = 300  # seconds of driving between two lines in the log


class Rattles(Sound):
    SET = "trim_rattles"
    LEVELS = {"light": 0.33, "medium": 0.54, "heavy": 0.70, "creak": 0.30, "loose": 0.42}

    def reset(self) -> None:
        self.peak, self.since, self.next, self.before = 0.0, None, 0.0, None
        self.roll, self.leaning, self.next_creak = 0.0, False, 0.0
        self.played, self.driven = {}, 0.0

    def sync(self, live: Live) -> None:
        self.before, self.since = None, None

    def damage(self, live: Live) -> float:
        return self.note.damage if self.note.damage is not None else live.damage

    def level(self, live: Live) -> float:
        own = self.sounds.settings["rattle_level"]
        return max(own, self.note.sounds["rattle"], FROM_DAMAGE * self.damage(live))

    def follow(self, now: float, live: Live) -> None:
        if not self.sounds.clips:
            return
        seconds = min(0.1, now - self.before) if self.before is not None else 0.0
        self.before = now
        if live.kmh < MOVING:
            self.since = None
            return
        level = self.level(live)
        self.report(seconds, level)
        self.creak(now, live.g[0], seconds, level)
        bump, easier = abs(live.g[1]), 1 - SOONER * level
        if self.since is None:
            if bump >= BUMPS[-1][1] * easier and now >= self.next:
                self.since, self.peak = now, bump
        else:
            self.peak = max(self.peak, bump)
            if now - self.since >= GATHER:
                self.since, self.next = None, now + random.uniform(*GAP)
                self.hit(live, next(i for i, (_, g) in enumerate(BUMPS) if self.peak >= g * easier), level)

    def hit(self, live: Live, kind: int, level: float) -> None:
        share = 0.15 + 0.85 * level if level > 0 else 0.0
        rate = random.uniform(0.97, 1.03)
        if random.random() < 0.25 + 0.75 * level:
            self.one(BUMPS[kind][0], share * random.uniform(0.7, 1.0), pitch=rate)
        knocks, damage = self.note.sounds["suspension"], self.damage(live)
        if knocks >= KNOCKS_FROM and kind <= 1 and random.random() < knocks:
            self.one("heavy", 0.15 + 0.85 * knocks, pitch=rate * 0.94)
        if damage >= LOOSE_FROM and random.random() < 0.15 + 0.45 * damage:
            zones = self.note.zones
            behind = zones.get("rear", 0.0) > max(zones.get("front", 0.0), zones.get("left", 0.0), zones.get("right", 0.0))
            self.one("loose", damage, pitch=rate, lowpass=REAR_LOWPASS if behind else 0)

    def creak(self, now: float, sideways: float, seconds: float, level: float) -> None:
        self.roll += (abs(sideways) - self.roll) * min(1.0, seconds / ROLL_SMOOTH)
        if self.roll > ROLL_IN and not self.leaning or self.roll < ROLL_OUT and self.leaning:
            self.leaning = not self.leaning
            if now >= self.next_creak and level > 0 and random.random() < 0.1 + 0.6 * level:
                self.next_creak = now + CREAK_GAP
                self.one("creak", 0.15 + 0.85 * level)

    def one(self, event: str, level: float, **how) -> None:
        self.played[event] = self.played.get(event, 0) + 1
        self.play(event, level, **how)

    def report(self, seconds: float, level: float) -> None:
        """What the bumps came to, to judge the limits above by a real road."""
        self.driven += seconds
        if self.driven >= REPORT:
            self.log(f"rattles in {REPORT // 60} minutes at level {level:.2f}: "
                     + (", ".join(f"{count} {event}" for event, count in self.played.items()) or "none"))
            self.played, self.driven = {}, 0.0

    def try_out(self) -> None:
        self.play("medium")
