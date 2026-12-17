"""
A passenger getting in and out, and reacting to how you drive.

EifelRP says who it is (see board_note.py), because the game has no passengers. Someone who wants a calm
ride gasps or grabs the door when you push. Someone who booked a fast one laughs after the corner.
"""
from __future__ import annotations

import math
import random

from live import Live
from sound import Sound
from soundset import SoundSet

STANDING = 3  # km/h
BETWEEN = (0.18, 0.35)  # seconds from the end of one sound to the next
SMOOTH, HELD = 0.15, 0.2  # seconds
CALM = 0.3  # g
COOLDOWN = (20, 32)  # seconds between reactions
AFTER_A_HIT, HIT = 4, 0.1  # seconds, and how much the damage has to jump
FRIGHT = 1.5  # times the force where they start to react: now everyone gasps under braking
VOICES = ("woman_1", "woman_2", "man_1", "man_2")


class Passengers(Sound):
    SET = "passengers"
    LEVELS = {"door_open": 0.83, "door_close": 0.83, "sit": 0.53, "buckle": 0.53, "unbuckle": 0.53,
              "gasp": 0.70, "laugh": 0.70, "sigh": 0.55, "brace": 0.50}

    def reset(self) -> None:
        self.person = SoundSet(self.SET, self.log, "people")
        self.stage = None
        self.force, self.pushed, self.laugh, self.before = 0.0, 0.0, False, None
        self.next, self.next_hit, self.damage = 0.0, 0.0, None

    def sync(self, live: Live) -> None:
        self.before, self.force, self.pushed, self.laugh, self.damage = None, 0.0, 0.0, False, live.damage

    def follow(self, now: float, live: Live) -> None:
        seconds = min(0.1, now - self.before) if self.before is not None else 0.0
        self.before = now
        rider = self.note.passenger
        self.doors(now, live, rider)
        if rider and rider.get("stage") == "on_board":
            self.react(now, live, rider, seconds)
        self.damage = live.damage

    def doors(self, now: float, live: Live, rider: dict | None) -> None:
        stage = str(rider.get("stage")) if rider else None
        if rider:
            self.person.load(rider["voice"] if rider.get("voice") in VOICES else None)
        if stage == self.stage:
            return
        if stage == "getting_in" and live.kmh >= STANDING:
            return  # still rolling: they wait until the car stands
        was, self.stage = self.stage, stage
        if stage == "getting_in":
            self.in_a_row(now, "door_open", "sit", "door_close", "buckle")
            self.next = now + 10
        elif stage == "getting_out" and was is not None:
            if self.note.number(rider.get("mood")) > 0.7 and random.random() < 0.5:
                self.react_with("sigh")
                now += 0.9
            self.in_a_row(now, "unbuckle", "door_open", "door_close")

    def in_a_row(self, now: float, *events: str) -> None:
        for event in events:
            clips = self.sounds.clips.get(event)
            if clips:  # the Morgan has no doors
                self.later(now, event)
                now += max(c.seconds for c in clips) + random.uniform(*BETWEEN)

    def react(self, now: float, live: Live, rider: dict, seconds: float) -> None:
        self.force += (math.hypot(live.g[0], live.g[2]) - self.force) * min(1.0, seconds / SMOOTH)
        if self.damage is not None and live.damage - self.damage >= HIT and now >= self.next_hit:
            self.next_hit, self.next = now + AFTER_A_HIT, now + random.uniform(*COOLDOWN)
            self.react_with("gasp")
            return
        enjoys, mood = rider.get("enjoys_it") is True, min(1.0, max(0.0, self.note.number(rider.get("mood"))))
        limit = self.note.number(rider.get("react_g")) or 0.6
        if not enjoys:
            limit *= 0.8 + 0.2 * mood  # an unhappy passenger is jumpy
        if self.laugh and self.force < CALM:
            self.laugh = False
            if now >= self.next and random.random() < 0.4 + 0.6 * mood:
                self.next = now + random.uniform(*COOLDOWN)
                self.react_with("laugh")
        self.pushed = self.pushed + seconds if self.force >= limit else 0.0
        if self.pushed < HELD or now < self.next:
            return
        braking = live.g[2] < 0 and abs(live.g[2]) > abs(live.g[0])
        if braking and (not enjoys or self.force >= limit * FRIGHT):
            self.react_with("gasp")
        elif not enjoys:
            self.react_with("brace" if random.random() < 0.6 else "gasp")
        else:
            self.laugh = True  # it comes out when the corner is over
            return
        self.next, self.laugh = now + random.uniform(*COOLDOWN), False

    def react_with(self, event: str) -> None:
        mine, self.sounds = self.sounds, self.person
        if self.play(event):
            self.log(f"passenger: {event}")
        self.sounds = mine

    def try_out(self) -> None:
        self.play("door_close" if "door_close" in self.sounds.clips else "buckle")
