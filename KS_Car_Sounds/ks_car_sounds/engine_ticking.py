"""
The exhaust and engine ticking as they cool after a hard drive.

How hot they got is worked out from the gas pedal and the revs, because the metal that ticks heats and
cools much faster than the coolant the game reports. After switching off, single ticks, pings and
clunks follow with random gaps: short ones at first, long ones at the end (the timing is the sound
set's, see its Sources.md). A worn or damaged engine ticks longer and faster.
"""
from __future__ import annotations

import math
import random

from soundset import SoundSet

# Physics page: first byte of the gas pedal, revs and highest revs.
PHYSICS = ("Local\\acevo_pmf_physics", 800)
OFF_GAS, OFF_REVS, OFF_MAX_REVS = 4, 20, 588

RUNNING, STOPPED = 250, 60  # revs per minute
STOPPED_FOR = 0.7  # seconds of no revs before the engine counts as switched off
IDLE_HEAT, HEAT_PER_POWER = 0.15, 2.5  # idling barely warms; about a third of full power is fully hot
WARMING, COOLING, ENGINE_OFF = 100, 150, 240  # seconds to get most of the way
WARM, HOT = 0.25, 0.65  # no ticking below the first, all of it above the second
LOUDEST = 0.42  # the sound at 100 %; at 60 % that's about twice what the set suggests, to be judged in the game
LONGER, SOONER = 0.5, 0.4  # how much more and how much shorter a gap at first, with a badly worn engine
GAIN = {"tick": 1.0, "ping": 0.85, "clunk": 0.72}


class Heat:
    """0 is cold, 1 is as hot as an exhaust gets."""

    def __init__(self) -> None:
        self.value = 0.0

    def step(self, seconds: float, running: bool, gas: float, revs: float, max_revs: float) -> None:
        if running:
            power = min(1.0, max(0.0, gas)) * min(1.0, revs / (max_revs if max_revs > 1000 else 7000))
            aim = min(1.0, IDLE_HEAT + HEAT_PER_POWER * power)
            slow = WARMING if aim > self.value else COOLING
        else:
            aim, slow = 0.0, ENGINE_OFF
        self.value += (aim - self.value) * (1 - math.exp(-seconds / slow))


class EngineTicking:
    def __init__(self, mixer, log=print) -> None:
        self.mixer, self.log, self.sounds = mixer, log, SoundSet("engine_ticking", log)
        self.volume = 0.0
        self.trouble = 0.0  # 0 to 1, how worn or damaged the engine is
        self.heat, self.before, self.was_running, self.no_revs = Heat(), None, False, 0.0
        self.began: float | None = None
        self.lasts, self.first, self.stretch, self.next = 0.0, 1.0, 1.0, 0.0

    def load(self, car: str | None) -> None:
        """Another car: cold, and quiet until it has been driven."""
        self.sounds.load(car)
        self.heat, self.before, self.was_running, self.no_revs = Heat(), None, False, 0.0
        self.began = None

    def step(self, now: float, gas: float, revs: int, max_revs: int) -> None:
        """Call this while driving or sitting in the car, about ten times a second or more."""
        seconds = min(1.0, now - self.before) if self.before is not None else 0.0
        self.before = now
        self.heat.step(seconds, revs > STOPPED, gas, revs, max_revs)
        if revs > RUNNING:
            self.was_running, self.no_revs = True, 0.0
            if self.began is not None:
                self.began = None
                self.log("engine on, the ticking stops")
        elif revs <= STOPPED and self.was_running:
            self.no_revs += seconds
            if self.no_revs >= STOPPED_FOR:
                self.was_running = False
                self.start(now)
        if self.began is not None and now >= self.next:
            self.tick(now)

    def start(self, now: float) -> None:
        strength = min(1.0, (self.heat.value - WARM) / (HOT - WARM))
        if not self.sounds.clips or strength <= 0:
            self.log(f"engine off, heat {self.heat.value:.0%}: no ticking")
            return
        self.began = now
        self.lasts = self.sounds.settings["minutes"] * 60 * (0.35 + 0.65 * strength) * (1 + LONGER * self.trouble)
        self.first = self.sounds.settings["first_gap_s"] * (1 - SOONER * self.trouble)
        self.stretch = 1 / (0.35 + 0.65 * strength)
        self.next = now + self.gap(0)
        self.log(f"engine off, heat {self.heat.value:.0%}: ticking for up to {self.lasts / 60:.0f} minutes")

    def gap(self, since: float) -> float:
        first, last = self.first, self.sounds.settings["last_gap_s"]
        progress = math.log(1 + since / 55) / math.log(1 + self.lasts / 55)
        return first * (last / first) ** progress * self.stretch * random.uniform(0.22, 1.78)

    def tick(self, now: float) -> None:
        since = now - self.began
        if since >= self.lasts:
            self.began = None
            self.log("cooled down")
            return
        chance, settings = random.random(), self.sounds.settings
        kind = "clunk" if chance < settings["share_clunk"] else "ping" if chance < settings["share_clunk"] + settings["share_ping"] else "tick"
        self.play(kind, random.uniform(0.52, 1.0) * (1 - 0.5 * since / self.lasts))
        self.next = now + self.gap(since)

    def play(self, kind: str, level: float) -> None:
        clip = self.sounds.pick(kind)
        if clip and self.volume > 0:
            self.mixer.play(clip, self.volume * LOUDEST * GAIN[kind] * level)

    def sample(self) -> None:
        """What the volume slider plays when it's moved."""
        self.play("ping" if random.random() < 0.3 else "tick", 1.0)
