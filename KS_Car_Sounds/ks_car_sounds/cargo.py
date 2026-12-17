"""
Things you carry: they slide when you corner or brake hard, knock against the side, and rattle over bumps.

Each piece is a small simulated load. It stays put until the car pulls harder than it grips, then
slides, and knocks when it reaches the side of the seat or trunk. It stays there until the force
turns around, as in a real car, so nothing repeats in a long corner.

What's on board is what you pick in the side menu, plus what another program writes in the note
on_board.json in this folder (EifelRP can do that):

    {"v": 1, "at": 1797460000000, "items": [{"item": "box", "zone": "trunk", "pieces": 2}]}

"at" is the time in milliseconds. A note older than 20 seconds counts as nothing on board. "item" is
one of the items in sets/cargo.zip, or one of its kinds of cargo.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import time
import zipfile

from soundset import BROKEN, SETS, SoundSet

NOTE = Path(__file__).resolve().parent / "on_board.json"
NOTE_LASTS = 20  # seconds
OFF_G, OFF_SPEED = 44, 28  # physics page: g-force sideways, upwards, forwards (3 floats); km/h

LOUDEST = 2.0  # the sound at 100 %; the files are quiet, and the engine is running
TRUNK_QUIETER = 0.63  # -4 dB
TRUNKS = ("trunk", "front")
ROOM = {"seat": (0.10, 0.08), "trunk": (0.28, 0.18)}  # meters it can move from the middle: sideways, lengthwise
SLIDING_GRIP = 0.7  # once it moves, it holds this much less
DECIDE = 0.08  # seconds into a slide before it's clear how hard it is
SMOOTH = 0.07  # seconds; a short kick over a curb doesn't move a load
GRAVITY = 9.81
HARD_SLIDE = 1.5  # times the force that starts it
KNOCK, HARD_KNOCK, LOUDEST_KNOCK = 0.12, 0.9, 1.8  # meters per second
CREEP = 0.02  # slower than this is standing still
BUMP, BIG_BUMP = 0.5, 1.6  # g upwards or downwards
BUMP_GAP = (0.2, 0.6)  # seconds between rattles
MOVING = 5  # km/h
MOST_PIECES, MOST_ITEMS = 3, 6  # heard at once


class Load:
    """One item: where it lies and how it moves."""

    def __init__(self, sounds: SoundSet, entry: dict, zone: str, pieces: int) -> None:
        self.sounds, self.zone, self.pieces = sounds, "trunk" if zone in TRUNKS else "seat", max(1, min(MOST_PIECES, pieces))
        self.level, self.pitch = entry.get("volume", 0.8), entry.get("pitch", 1.0)
        self.grip = sounds.settings["slide_g"]
        self.muffle = sounds.settings["trunk_lowpass_hz"] if self.zone == "trunk" else 0
        self.at, self.speed, self.sliding = [0.0, 0.0], [0.0, 0.0], False
        self.voices: list = []
        self.slide_at: float | None = None  # when to play the slide that just began, or the next one

    def near_side(self) -> bool:
        """About to knock, so another slide isn't worth starting."""
        return any(abs(p) > r - 0.03 and p * v > 0 for p, v, r in zip(self.at, self.speed, ROOM[self.zone]))

    def move(self, push: tuple[float, float], seconds: float) -> tuple[str, float] | None:
        """One step under that push in g. Returns what happened: "slide", "hit" (with its speed) or "stop"."""
        room = ROOM[self.zone]
        # A side it already leans on takes up the push towards it.
        free = [0.0 if abs(p) >= r and p * g > 0 else g for p, r, g in zip(self.at, room, push)]
        force = math.hypot(*free)
        heard = None
        if not self.sliding:
            if force <= self.grip:
                return None
            self.sliding, heard = True, ("slide", 0.0)
        speed = math.hypot(*self.speed)
        drag = self.grip * SLIDING_GRIP
        way = [v / speed for v in self.speed] if speed > CREEP else [g / force if force else 0.0 for g in free]
        for i in (0, 1):
            self.speed[i] += (free[i] - drag * way[i]) * GRAVITY * seconds
        if speed <= CREEP and force <= drag:
            self.speed, self.sliding = [0.0, 0.0], False
            return ("stop", 0.0)
        for i in (0, 1):
            self.at[i] += self.speed[i] * seconds
            if abs(self.at[i]) >= room[i]:
                knock, self.at[i] = abs(self.speed[i]), math.copysign(room[i], self.at[i])
                self.speed[i] = 0.0
                if knock >= KNOCK:
                    heard = ("hit", knock)
        if heard and heard[0] == "hit" and math.hypot(*self.speed) <= CREEP:
            self.sliding = False
        return heard


class Cargo:
    def __init__(self, mixer, log=print) -> None:
        self.mixer, self.log = mixer, log
        self.volume, self.place = 0.0, "seat"
        self.picked: list[str] = []
        self.loads: dict[tuple, Load] = {}
        self.due: list[tuple[float, Load, object, float]] = []  # sounds that start in a moment
        self.before: float | None = None
        self.push, self.next_rattle = [0.0, 0.0], 0.0
        self.names = self.read_names()
        self.unknown: set[str] = set()

    def read_names(self) -> dict[str, dict]:
        """Every item and every kind of cargo, with its sound, loudness and pitch."""
        try:
            with zipfile.ZipFile(SETS / "cargo.zip") as pack:
                data = json.loads(pack.read("cargo.json"))
            return {**{c["sound"]: {"sound": c["sound"]} for c in data["cargo"]}, **data.get("items", {})}
        except BROKEN as exc:
            self.log(f"no cargo sounds: {exc}")
            return {}

    # --- What's on board
    def note(self) -> list[dict]:
        try:
            said = json.loads(NOTE.read_text(encoding="utf-8"))
            if abs(time.time() - float(said["at"]) / 1000) <= NOTE_LASTS:
                return [i for i in said["items"] if isinstance(i, dict)]
        except (OSError, KeyError, TypeError, ValueError):
            pass
        return []

    def look(self, now: float) -> None:
        """Once a second: take in what's on board, and play putting it in or taking it out."""
        items = self.note() + [{"item": name, "zone": self.place} for name in self.picked]
        wanted = {}
        for item in items:
            name = str(item.get("item"))
            if name not in self.names:
                if name not in self.unknown:
                    self.unknown.add(name)
                    self.log(f"cargo without a sound: {name}")
                continue
            try:
                pieces = int(item.get("pieces") or self.names[name].get("pieces", 1))
            except (TypeError, ValueError):
                pieces = 1
            if len(wanted) < MOST_ITEMS:
                wanted[(name, str(item.get("zone") or "seat"), pieces)] = None
        for key in [k for k in self.loads if k not in wanted]:
            load = self.loads.pop(key)
            self.stop(load, 0.05)
            self.due = [d for d in self.due if d[1] is not load]
            self.play(load, "unload", now)
            self.log(f"cargo out: {key[0]}")
        for key in [k for k in wanted if k not in self.loads]:
            entry = self.names[key[0]]
            sounds = SoundSet("cargo", self.log)
            if sounds.load(entry["sound"]):
                self.loads[key] = load = Load(sounds, entry, key[1], key[2])
                self.play(load, "load", now)
                self.log(f"cargo in: {key[0]} ({entry['sound']}), {key[1]}")

    # --- Sounds
    def play(self, load: Load, event: str, now: float, level: float = 1.0) -> None:
        share = level * load.level * (TRUNK_QUIETER if load.muffle else 1.0) / math.sqrt(load.pieces)
        wait = 0.0
        for _ in range(load.pieces):
            clip = load.sounds.pick(event)
            if clip:
                self.due.append((now + wait, load, clip, share))
                if event.startswith("slide"):
                    load.slide_at = now + wait + clip.seconds / load.pitch
            wait += random.uniform(0.045, 0.09)
        self.start_due(now)

    def start_due(self, now: float) -> None:
        for entry in [d for d in self.due if d[0] <= now]:
            self.due.remove(entry)
            _, load, clip, share = entry
            if self.volume > 0:
                gain = min(self.volume * LOUDEST * share, 0.95 / clip.peak)
                load.voices = [v for v in load.voices if v.playing]
                load.voices.append(self.mixer.play(clip, gain, pitch=load.pitch, lowpass=load.muffle))

    def stop(self, load: Load, fade: float) -> None:
        for voice in load.voices:
            voice.stop(fade)
        load.voices = []

    def step(self, now: float, g: tuple[float, float, float], kmh: float) -> None:
        """Call this all the time while driving. `g` is sideways, upwards and forwards."""
        self.start_due(now)
        seconds = min(0.05, now - self.before) if self.before is not None else 0.0
        self.before = now
        if not self.loads or not all(map(math.isfinite, g)):
            return
        part = 1 - math.exp(-seconds / SMOOTH)
        self.push[0] += (-g[0] - self.push[0]) * part  # the load is pushed the other way
        self.push[1] += (-g[2] - self.push[1]) * part
        for load in self.loads.values():
            heard = load.move((self.push[0], self.push[1]), seconds)
            if heard:
                self.hear(load, *heard, now)
            if load.sliding and load.slide_at is not None and now >= load.slide_at and not load.near_side():
                self.play(load, "slide_hard" if math.hypot(*self.push) > load.grip * HARD_SLIDE else "slide_soft", now)
        bump = abs(g[1])
        if bump >= BUMP and kmh >= MOVING and now >= self.next_rattle:
            self.next_rattle = now + random.uniform(*BUMP_GAP)
            for load in self.loads.values():
                if not load.sliding:
                    self.play(load, "rattle", now, 0.3 + 0.7 * min(1.0, (bump - BUMP) / (BIG_BUMP - BUMP)))

    def hear(self, load: Load, what: str, how_hard: float, now: float) -> None:
        if what == "slide":
            load.slide_at = now + DECIDE
        elif what == "hit":
            self.stop(load, 0.03)
            if how_hard >= HARD_KNOCK:
                more = min(1.0, (how_hard - HARD_KNOCK) / (LOUDEST_KNOCK - HARD_KNOCK))
                self.play(load, "hit_hard", now, 0.65 + 0.35 * more)
            else:
                self.play(load, "hit_soft", now, 0.6 + 0.4 * how_hard / HARD_KNOCK)
        else:
            self.stop(load, 0.12)

    def sample(self, now: float) -> None:
        """What the volume slider plays when it's moved: a knock of what's on board, or of a box."""
        load = next(iter(self.loads.values()), None)
        if load is None:
            sounds = SoundSet("cargo", self.log)
            if not sounds.load("cardboard"):
                return
            load = Load(sounds, self.names["cardboard"], "seat", 1)
        self.play(load, "hit_hard", now)
