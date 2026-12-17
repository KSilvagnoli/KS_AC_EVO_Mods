"""
Brakes that squeal or groan over the last few feet of a stop, and creak as the pads let go.

Whether a stop is heard is decided once, when the car gets slow: cold brakes are likely to, warm ones
rarely. Worn pads and warped discs (EifelRP, see board_note.py) make it more likely and lower.
"""
from __future__ import annotations

import random

from live import Live
from sound import Loop, Sound

ARMED, SLOW, STANDING = 22, 16, 0.6  # km/h
COLD, WARM = 60, 150  # degrees C at the front brakes
TOUCH = 0.04  # of the pedal
GROANS = {"drum": 0.75, "comfort": 0.7, "iron": 0.5, "track": 0.15, "ceramic": 0.15}
LEVEL = {"comfort": 0.55, "iron": 1.0, "drum": 1.0, "track": 1.4, "ceramic": 1.4}
WORN, WARPED = 0.2, 0.5
LET_GO = 0.35  # how often the pads creak when the car moves off after a silent stop


class BrakeSqueal(Sound):
    SET = "brake_squeal"
    LOUDEST = 0.22
    LEVELS = {"release": 0.9}

    def reset(self) -> None:
        self.loop, self.armed, self.kind, self.stood, self.pressed = Loop(self), False, None, False, False

    def sync(self, live: Live) -> None:
        self.armed, self.kind, self.stood = live.kmh > ARMED, None, live.kmh < STANDING
        self.pressed = False

    def chance(self, brake_c: float) -> float:
        warm = min(1.0, max(0.0, (brake_c - COLD) / (WARM - COLD)))
        cold_chance, warm_chance = self.sounds.settings["chance_cold"], self.sounds.settings["chance_warm"]
        chance, worn = cold_chance + (warm_chance - cold_chance) * warm, self.note.sounds["brakes"]
        return chance + (1 - chance) * worn if worn >= WORN else chance

    def choose(self, brake_c: float) -> str | None:
        if random.random() >= self.chance(brake_c):
            return None
        groans = 0.75 if self.note.sounds["brakes"] >= WARPED else GROANS.get(self.sounds.settings["brake_type"], 0.5)
        kind = "groan" if random.random() < groans else "squeal"
        self.log(f"brakes {kind}, {brake_c * 9 / 5 + 32:.0f} °F")
        return kind

    def follow(self, now: float, live: Live) -> None:
        if not self.sounds.clips:
            return
        touched = live.brake > TOUCH
        if live.kmh > ARMED:
            self.armed, self.kind = True, None
        elif self.armed and live.kmh < SLOW and touched:
            self.armed, self.kind = False, self.choose(live.brake_c)
        if live.kmh < STANDING:
            self.loop.stop()
            if not self.stood and self.kind:
                self.later(now + 0.12, "release")
                self.pressed = False  # this stop has had its creak
            elif touched and not self.stood:
                self.pressed = True
            self.stood, self.kind = True, None
            if self.pressed and not touched:
                self.pressed = False
                if random.random() < LET_GO:
                    self.play("release")
            return
        self.stood = False
        if self.kind:
            pedal = min(1.0, live.brake / 0.25) * (1.0 if live.brake < 0.6 else 0.45)
            speed = min(1.0, max(0.0, (SLOW + 1 - live.kmh) / 4)) * min(1.0, max(0.0, (live.kmh - STANDING) / 2))
            level = LEVEL.get(self.sounds.settings["brake_type"], 1.0) * (pedal * speed if touched else 0.0)
            self.loop.set(now, self.kind, level, 0.86 + 0.19 * min(1.0, live.kmh / SLOW))
        else:
            self.loop.stop()

    def quiet(self) -> None:
        if hasattr(self, "loop"):
            self.loop.stop()

    def try_out(self) -> None:
        voice = self.play("squeal")
        if voice:
            voice.stop(1.5)  # fades out from here
