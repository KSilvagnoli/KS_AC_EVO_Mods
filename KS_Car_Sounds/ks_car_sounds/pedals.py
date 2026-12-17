"""The clutch pedal meeting the floor and coming back up, worn bushings in old cars, and a brake pedal let go quickly."""
from __future__ import annotations

import random

from live import Live
from sound import Sound

FLOOR, TOP = 0.95, 0.05  # of the pedal's way
FAST = 0.11  # seconds from the floor to the top
GAP = 0.09
BRAKE_FROM, BRAKE_TO, BRAKE_WITHIN = 0.35, 0.03, 0.18


class Pedals(Sound):
    SET = "pedals"
    LEVELS = {"clutch_down": 0.38, "clutch_up": 0.34, "clutch_up_fast": 0.42, "squeak": 0.19, "brake_up": 0.34}

    def reset(self) -> None:
        self.down = False
        self.on_floor_at = self.heard_at = self.braked_at = float("-inf")

    def sync(self, live: Live) -> None:
        self.down, self.braked_at = live.clutch > 0.5, float("-inf")

    def follow(self, now: float, live: Live) -> None:
        if live.brake >= BRAKE_FROM:
            self.braked_at = now
        elif live.brake <= BRAKE_TO:
            if now - self.braked_at <= BRAKE_WITHIN:
                self.play("brake_up")
            self.braked_at = float("-inf")
        if live.paddles:
            return
        if live.clutch >= FLOOR:
            self.on_floor_at = now
        if not self.down and live.clutch >= FLOOR:
            self.down = True
            self.end("clutch_down", now)
        elif self.down and live.clutch <= TOP:
            self.down = False
            self.end("clutch_up_fast" if now - self.on_floor_at < FAST else "clutch_up", now)

    def end(self, event: str, now: float) -> None:
        if now - self.heard_at < GAP:
            return
        self.heard_at = now
        self.play(event)
        if random.random() < float(self.sounds.settings.get("squeak_chance", 0)):
            self.play("squeak")

    def try_out(self) -> None:
        self.play("clutch_down" if "clutch_down" in self.sounds.clips else "brake_up")
