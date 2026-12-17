"""The whine of reverse gear while backing up, and the tone some modern cars give when you choose it."""
from __future__ import annotations

from live import REVERSE, Live
from sound import Loop, Sound

CREEP = 1.0  # km/h
FULL = 14  # km/h at which the whine is at its loudest
SLOWEST, FASTEST = 0.21, 2.05


class Reverse(Sound):
    SET = "reverse"
    LEVELS = {"whine": 0.40, "select": 0.25}

    def reset(self) -> None:
        self.loop, self.back, self.speed, self.before = Loop(self, 0.1), False, 0.0, None

    def sync(self, live: Live) -> None:
        self.back, self.speed = live.gear == REVERSE, live.kmh

    def follow(self, now: float, live: Live) -> None:
        back, self.back, was = live.gear == REVERSE, live.gear == REVERSE, self.back
        if back and not was and self.sounds.settings.get("has_select_tone"):
            self.play("select")
        seconds, self.before = min(0.1, now - self.before) if self.before is not None else 0.0, now
        self.speed += (live.kmh - self.speed) * min(1.0, seconds / 0.08)
        recorded = self.sounds.settings.get("recorded_kmh")
        # `paddles`: the whine belongs to the version with a lever
        if back and recorded and self.speed > CREEP and not live.paddles:
            level = self.sounds.settings["whine_level"] * (0.25 + 0.75 * min(1.0, self.speed / FULL))
            self.loop.set(now, "whine", level, min(FASTEST, max(SLOWEST, self.speed / recorded)))
        else:
            self.loop.stop()

    def quiet(self) -> None:
        if hasattr(self, "loop"):
            self.loop.stop()

    def try_out(self) -> None:
        voice = self.play("whine" if "whine" in self.sounds.clips else "select")
        if voice and "whine" in self.sounds.clips:
            voice.stop(1.5)
