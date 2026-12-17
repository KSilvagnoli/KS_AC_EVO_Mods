"""
The gear lever leaving one gear and going into the next, and the shift paddles.

In a car with a lever the game passes through neutral on every shift, so the two halves of the
movement sound when they happen. A quick shift gets the harder engagement, and so do some of the
others when the gearbox is worn.
"""
from __future__ import annotations

import random

from soundset import SoundSet

OFF_GEAR = 16  # physics page: 0 is reverse, 1 neutral, 2 first gear and so on
REVERSE, NEUTRAL = 0, 1
LOUDEST, PADDLES = 0.8, 0.75  # the sound at 100 %, and how loud paddles are next to the lever
QUICK = 0.2  # seconds from gear to gear
ROUGH, OFTEN = 0.3, 0.6  # how worn a gearbox has to be, and the share of hard shifts when it's worn out
SETTLED = 1.0  # seconds in a car before a change counts, so getting in plays nothing
PAUSE = 0.5  # seconds without news (the pause menu) after which a change isn't a shift
MEASURED = 8  # shifts per car that go into the log with their time, to tune QUICK

# Cars that come with a lever or with paddles: what the name holds when it has paddles.
PADDLE_WORDS = ("dct", "dkg", "auto", "automatic", "steptronic", "drive n", "n dct", "sport")


class Shifter:
    def __init__(self, mixer, log=print) -> None:
        self.mixer, self.log, self.sounds = mixer, log, SoundSet("shifter", log)
        self.volume, self.paddles = 0.0, False
        self.worn = 0.0  # 0 to 1, how worn the gearbox is
        self.gear: int | None = None
        self.last_gear = NEUTRAL  # the last one that wasn't neutral
        self.left_at = float("-inf")
        self.since: float | None = None
        self.seen, self.measured = 0.0, 0

    def load(self, car: str | None, name: str = "") -> None:
        """`name` is the car's name in plain words, with a space on both sides."""
        self.sounds.load(car)
        gearbox = self.sounds.settings.get("gearbox")
        self.paddles = gearbox == "paddle" or gearbox == "both" and any(f" {word} " in name for word in PADDLE_WORDS)
        self.gear, self.since, self.left_at, self.measured = None, None, float("-inf"), 0

    def step(self, now: float, gear: int) -> None:
        """Call this all the time while sitting in the car."""
        if not self.sounds.clips:
            return
        if self.since is None:
            self.since = now
        paused, self.seen = now - self.seen > PAUSE, now
        before, self.gear = self.gear, gear
        if gear == before:
            return
        was = self.last_gear
        if gear != NEUTRAL:
            self.last_gear = gear
        if before is None or paused or now - self.since < SETTLED:
            return
        if self.paddles:
            if min(gear, was) > NEUTRAL and gear != was:  # choosing reverse or drive is not a paddle
                self.play("paddle_up" if gear > was else "paddle_down")
            return
        if before != NEUTRAL:
            self.left_at = now
            if gear == NEUTRAL:
                self.play("out")
                return
        took = now - self.left_at
        self.play("reverse" if gear == REVERSE else "in_hard" if took < QUICK or self.catches() else "in")
        if took < 3 and self.measured < MEASURED:
            self.measured += 1
            self.log(f"shift {self.called(was)} to {self.called(gear)} in {took * 1000:.0f} ms")

    def catches(self) -> bool:
        """Does a normal shift go in hard, because the gearbox is worn?"""
        return self.worn >= ROUGH and random.random() < OFTEN * self.worn

    @staticmethod
    def called(gear: int) -> str:
        return "R" if gear == REVERSE else str(gear - 1)

    def play(self, event: str) -> None:
        clip = self.sounds.pick(event)
        if clip and self.volume > 0:
            self.mixer.play(clip, self.volume * LOUDEST * (PADDLES if self.paddles else 1.0))

    def sample(self) -> None:
        """What the volume slider plays when it's moved: the car's own, or the Miata's."""
        if not self.sounds.clips:
            mine, self.sounds = self.sounds, SoundSet(self.sounds.name, self.log)
            if self.sounds.load("mazda_mx5_na"):
                self.play("in")
            self.sounds = mine
        else:
            self.play("paddle_up" if self.paddles else "in")
