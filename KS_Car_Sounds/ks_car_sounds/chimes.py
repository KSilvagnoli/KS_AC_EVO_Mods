"""
Warning tones: low fuel, the seat belt reminder with the buckle that ends it, and headlights left on.

The game doesn't know about a seat belt, so the first ignition in a car counts as getting in: the
reminder plays a few times, then you buckle up.
"""
from __future__ import annotations

import random

from live import Live
from sound import Sound

NEW_TRIP = 60  # seconds with the ignition off after which you buckle up again
REFUELED = 3  # percent above the limit before the warning can come again
LIGHTS_AFTER, LIGHTS_GAP, LIGHTS_FOR = 0.8, 1.11, 10  # seconds
MOVING = 5  # km/h


class Chimes(Sound):
    SET = "chimes"
    LOUDEST = 0.23
    LEVELS = {"buckle": 2.3}

    def reset(self) -> None:
        self.ignition, self.off_at, self.belted = False, None, False
        self.low, self.lights_until, self.lights_next = False, None, 0.0

    def sync(self, live: Live) -> None:
        self.ignition, self.lights_until, self.due = live.ignition, None, []
        if live.ignition:
            self.belted = True

    def follow(self, now: float, live: Live) -> None:
        if not self.sounds.clips:
            return
        if live.ignition != self.ignition:
            self.ignition = live.ignition
            if live.ignition:
                self.low = False
                if live.kmh < MOVING and (not self.belted or self.off_at is not None and now - self.off_at > NEW_TRIP):
                    self.buckle_up(now)
                self.belted = True
            else:
                self.off_at, self.due = now, []
                self.lights_next, self.lights_until = now + LIGHTS_AFTER, now + LIGHTS_AFTER + LIGHTS_FOR
        self.fuel(now, live)
        self.lights_on(now, live)

    def buckle_up(self, now: float) -> None:
        settings, at = self.sounds.settings, now + 0.9
        if "belt" in self.sounds.clips:
            for _ in range(random.randint(2, max(2, int(settings["belt_repeats"])))):
                self.later(at, "belt")
                at += settings["belt_gap_s"]
        self.later(at + random.uniform(0.1, 0.5), "buckle")

    def fuel(self, now: float, live: Live) -> None:
        limit, percent = self.sounds.settings["low_fuel_percent"], live.fuel * 100
        if not limit or not live.ignition or percent <= 0:
            return
        if percent > limit + REFUELED:
            self.low = False
        elif percent <= limit and not self.low and not self.due:  # one warning at a time
            self.low = True
            self.later(now + 0.6, "low_fuel")
            self.log(f"low fuel, {percent:.0f}%")

    def lights_on(self, now: float, live: Live) -> None:
        if self.lights_until is None:
            return
        if live.ignition or not live.lights or now > self.lights_until:
            self.lights_until = None
        elif now >= self.lights_next:
            self.lights_next = now + LIGHTS_GAP
            self.play("lights_left_on")

    def try_out(self) -> None:
        self.play("belt" if "belt" in self.sounds.clips else "buckle")
