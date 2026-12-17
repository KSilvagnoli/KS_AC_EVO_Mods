"""
The radiator fan that keeps running, or starts by itself, after you switch off a hot engine.

The sets give real coolant temperatures, but the game's coolant stays near 185 F (85 C) however hard you
drive. So the heat from engine_ticking.py decides, and the set's temperature only says which cars need
more of it. A worn or damaged engine (see board_note.py) starts the fan earlier and for longer.
"""
from __future__ import annotations

import random

from live import Live
from sound import Loop, Sound

STOPPED, STOPPED_FOR = 60, 0.7  # revs and seconds before the engine counts as off
HEAT_AT, COOLANT_AT, HEAT_PER_C = 0.30, 96, 0.012
EARLIER = 0.1  # heat less, for a badly worn engine
JOIN = 0.06  # seconds from one recording into the next


class RadiatorFan(Sound):
    SET = "radiator_fan"
    LOUDEST = 0.18

    def reset(self) -> None:
        self.loop, self.single = Loop(self, JOIN), None
        self.ran, self.no_revs, self.before = False, 0.0, None
        self.start_at = self.loop_at = self.end_at = None

    def sync(self, live: Live) -> None:
        self.before = None

    def needs(self) -> float:
        wanted = self.sounds.settings["on_coolant_c"] or 100  # 0: cooled by oil, with no coolant to go by
        return HEAT_AT + HEAT_PER_C * (wanted - COOLANT_AT) - EARLIER * self.note.sounds["engine"]

    def follow(self, now: float, live: Live) -> None:
        if not self.sounds.clips or not live.combustion or not self.sounds.settings["runs_with_ignition_off"]:
            return
        seconds = min(0.1, now - self.before) if self.before is not None else 0.0
        self.before = now
        if live.revs > STOPPED:
            self.ran, self.no_revs = True, 0.0
            if self.start_at is not None:
                self.end(0.4)
            return
        if self.ran:
            self.no_revs += seconds
            if self.no_revs >= STOPPED_FOR:
                self.ran = False
                if live.heat >= self.needs():
                    self.start_at = now + random.uniform(0.2, 2.5)
        if self.start_at is None or now < self.start_at:
            return
        if self.end_at is None:
            over = min(1.0, (live.heat - self.needs()) / 0.4)
            lasts = self.sounds.settings["typical_s"] * (0.6 + 0.7 * over) * (1 + self.note.sounds["engine"])
            self.single = self.play("start")
            self.loop_at = now + min(c.seconds for c in self.sounds.clips["start"]) - JOIN
            self.end_at = self.loop_at + lasts
            self.log(f"radiator fan for {lasts:.0f} seconds")
        elif now >= self.end_at:
            self.loop.stop()
            self.play("stop", fade_in=JOIN)
            self.start_at = self.end_at = None
        elif now >= self.loop_at:
            self.loop.set(now, "loop", 1.0)

    def end(self, fade: float) -> None:
        self.quiet(fade)
        self.start_at = self.end_at = None

    def quiet(self, fade: float = 0.1) -> None:
        if hasattr(self, "loop"):
            self.loop.stop(fade)
            if self.single:
                self.single.stop(fade)
            self.single = None

    def try_out(self) -> None:
        self.play("stop")
