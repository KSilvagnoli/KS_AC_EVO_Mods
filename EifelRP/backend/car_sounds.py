"""
A note for Kevin's sound mod KS Car Sounds: what is on board, who the passenger is and how worn
and damaged the car is, so its sounds fit.

The note is `on_board.json` in the mod's own folder. The mod's FOR_EIFELRP.md sets its place and
the "items" in it; "passenger" and "car" are ours and explained in research/docs_for_car_sounds.md.
The folder is never created, and a note that can't be written is skipped: no job depends on it.
The game doesn't read the file, so the timing of `write_for_game` isn't needed here.

A note older than 20 seconds means nothing to the mod, so it is repeated. That goes on in the
pause menu too, or a load would be taken out and put back in by every longer break.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import time
from typing import Any

from backend.car_room import WHEEL_RIGHT
from backend.cargo import known_car
from backend.contracts import RIDE_STYLES, RING_TAXI_STYLES, STOP_MAX_SPEED_KMH, THRILL_G
from backend.economy import MIN_DAMAGE_REPAIR_PTS, REPAIR_CONFIRM_SPEED_KMH
from backend.ingame_workshop import GAME
from backend.telemetry import is_eifel_free_roam
from backend.visible_cargo import DEFAULT_KEY

FOLDER = GAME / "ks_car_sounds"
FILE_NAME = "on_board.json"
REPEAT_SEC = 5.0
MIN_GAP_SEC = 0.5  # the mod looks once a second
NOTICEABLE = 0.03  # a smaller change waits for the next repeat
DOOR_SEC = 6.0  # getting in or out
DOOR_MAX_KMH = 3.0  # the mod starts the doors and the belt below this
EMPTY: dict[str, Any] = {"items": [], "passenger": None, "car": None}

# One voice for each made-up rider, by name, so jobs in older saves have theirs too.
VOICES = {
    # Rides
    "Hannah M.": "woman_1", "Dr. Klaus B.": "man_2", "Sofia R.": "woman_2", "Thomas W.": "man_1",
    "Lukas V.": "man_1", "Elena K.": "woman_2", "Marcus H.": "man_2", "Nadia D.": "woman_1",
    "Jonas P.": "man_1", "Maya T.": "woman_2", "Ben S.": "man_2", "Felix G.": "man_1",
    # NurbTaxi
    "Oliver H.": "man_1", "Claire D.": "woman_1", "Henrik S.": "man_2",
    "Marco B.": "man_2", "Tessa K.": "woman_2", "Daniel W.": "man_1",
    "Viktor L.": "man_2", "Hannah V.": "woman_2", "Stefan M.": "man_1",
}

# Damage points to 0..1. A light touch (1 to 5) is just audible, EifelRP's heavy hit (40) is in the
# middle and a heavy wreck (400) is full. Ears work in steps of "twice as much", so this is a log curve.
DAMAGE_SOFT, DAMAGE_FULL = 5.0, 400.0
ZONES = ("front", "rear", "left", "right")

# A car with this much on the clock is old. Wear runs about 100 times as fast here as in life (tires
# last 160 miles), so a mile the player drives ages the car like 100 of the seller's.
OLD_KM = 250_000.0
AGE_PER_DRIVEN_KM = 100.0
HINT = 0.5  # how much of a fault is heard before the player knows about it

# How loud each kind of sound should be: what causes it, and how far it gets there on its own.
# Causes add up without ever passing 1. Wear counts squared here, so the first half is hardly heard.
SOUNDS: dict[str, dict[str, float]] = {
    # Bent panels and loose trim: damage comes first, a bad repair and worn dampers shake the rest, age adds a little.
    "rattle": {"damage": 0.90, "crash": 0.35, "dampers": 0.15, "age": 0.15},
    # Squeal and scraping come from thin pads and warped discs, not from dents.
    "brakes": {"brakes": 0.60, "discs": 0.70},
    # Worn synchros crunch. Old oil and old age only make the lever a little rougher.
    "gearbox": {"gearbox": 0.80, "oil": 0.15, "age": 0.10},
    # A weeping gasket and old oil run hot: more ticking and fan. A hit in the nose damages the radiator.
    "engine": {"gasket": 0.60, "oil": 0.40, "front": 0.40},
    # Leaking dampers and a bent arm knock over bumps, a crash bends more, worn tires add a hum.
    "suspension": {"dampers": 0.70, "arm": 0.60, "damage": 0.50, "tires": 0.15},
}


def damage_level(points: float) -> float:
    """The game's damage points as 0..1, see DAMAGE_SOFT."""
    return min(1.0, math.log1p(max(0.0, points) / DAMAGE_SOFT) / math.log1p(DAMAGE_FULL / DAMAGE_SOFT))


def sound_levels(causes: dict[str, float]) -> dict[str, float]:
    """0..1 for each kind of sound, from the causes that are known."""
    return {
        sound: round(1.0 - math.prod(1.0 - share * causes.get(cause, 0.0) for cause, share in table.items()), 2)
        for sound, table in SOUNDS.items()
    }


def _noticeable(before: Any, after: Any) -> bool:
    if isinstance(before, dict) and isinstance(after, dict):
        return before.keys() != after.keys() or any(_noticeable(before[k], after[k]) for k in after)
    if isinstance(before, float) and isinstance(after, float):
        return abs(before - after) >= NOTICEABLE
    return before != after


class CarSounds:
    def __init__(self, cargo: Any, economy: Any, folder: Path) -> None:
        self.cargo = cargo
        self.career = cargo.career
        self.garage = cargo.garage
        self.economy = economy
        self.folder = folder
        self._note: dict[str, Any] = EMPTY
        self._sent: dict[str, Any] | None = None  # the last note that was really written
        self._tried = -REPEAT_SEC
        self._driving = False  # in free roam, also while it is paused
        self._model = ""
        self._damage: list[float] | None = None  # points: front, rear, left, right, all
        self._ride: Any = None  # id of the ride whose passenger is on board
        self._passenger: dict[str, Any] | None = None
        self._door_until = 0.0

    @property
    def available(self) -> bool:
        """Is the mod there? Without it, there is no switch and no note."""
        return self.folder.is_dir()

    # --- What is on board ---
    def _items(self, job: dict[str, Any] | None) -> list[dict[str, Any]]:
        if not job or job["stage"] == "to_pickup":
            return []
        if job.get("job_type") in ("passenger", "taxi"):  # a bag on the passenger's lap doesn't slide
            places, key = [p for p in self.cargo.plan(job) or [] if not p.get("person")], "rider_bag"
        else:
            load = self.cargo.placement(job) or {"places": [], "variant": None}
            places, key = load["places"], load["variant"] or DEFAULT_KEY
        return [{"item": key, "zone": p["zone"], "pieces": p["pieces"]} for p in places]

    def _guest(self, job: dict[str, Any] | None) -> dict[str, Any] | None:
        kind = (job or {}).get("job_type")
        if kind not in ("passenger", "taxi") or job["stage"] == "to_pickup" or not self.cargo.plan(job):
            return None
        styles, usual = (RING_TAXI_STYLES, "tourist") if kind == "taxi" else (RIDE_STYLES, "chill")
        style = str(job.get("ride_style") or "")
        rules = styles.get(style) or styles[usual]
        calm = rules.get("g_cue")  # where the phone says "Easy on the brakes!"
        return {
            "name": str(job.get("passenger_name") or ""),
            "voice": VOICES.get(str(job.get("passenger_name")), "man_1"),
            "stage": "on_board",
            "seat": "front_left" if known_car(self.cargo.car_id()) in WHEEL_RIGHT else "front_right",
            "style": rules["key"],
            "mood": round(float(job.get("satisfaction", 100.0)) / 100.0, 2),
            "react_g": float(calm or rules.get("g_target") or THRILL_G),
            "enjoys_it": calm is None,
        }

    def _who(self, job: dict[str, Any] | None, kmh: float, now: float) -> dict[str, Any] | None:
        """The passenger, with a few seconds for the doors. Nobody gets in or out of a moving car."""
        guest, stopped, before = self._guest(job), kmh < STOP_MAX_SPEED_KMH, self._passenger
        if guest is not None:
            if self._ride != job.get("id"):
                self._ride = job.get("id")
                self._door_until = now + DOOR_SEC if self._driving else now  # else they were in there already
            if not stopped:
                self._door_until = now
            elif now < self._door_until and kmh >= DOOR_MAX_KMH:  # still rolling to a stop, the doors have to wait
                self._door_until = now + DOOR_SEC
            if now < self._door_until:
                guest["stage"] = "getting_in"
            return guest
        if before is not None and before["stage"] != "getting_out":
            self._ride, self._door_until = None, now + DOOR_SEC
        return {**before, "stage": "getting_out"} if before is not None and stopped and now < self._door_until else None

    # --- The car ---
    def _points(self, frame: dict[str, Any]) -> list[float] | None:
        """
        The damage as EifelRP counts it. After a reset the game is at 0 at once, but the car is
        repaired when the bill is paid, a few meters further on. The same wait hides the zeros the
        game shows for a moment in its menus.
        """
        car, driver = frame["car"], frame.get("driver") or {}
        model = str(driver.get("car_name") or driver.get("car_model") or "")  # the mod compares it with the game's name
        if model != self._model:
            self._model, self._damage = model, None
        points = [max(0.0, float(p)) for p in car.get("car_damage") or []]
        if len(points) < 5 or frame.get("physics_valid", True) is False:
            return self._damage
        if self._damage is not None and points[4] < self._damage[4]:
            unpaid = (self.economy.counted_damage or 0.0) - points[4] >= MIN_DAMAGE_REPAIR_PTS
            if unpaid or float(car.get("speed_kmh") or 0.0) < REPAIR_CONFIRM_SPEED_KMH:
                return self._damage
        self._damage = points[:5]
        return self._damage

    def _condition(self, frame: dict[str, Any]) -> dict[str, Any] | None:
        points = self._points(frame)
        if points is None:
            return None
        zones = {zone: round(damage_level(p), 2) for zone, p in zip(ZONES, points)}
        car_id = None if self.garage.is_borrowed() else self.garage.latest_current.get("owned_car_id")
        row = next((c for c in self.garage.owned if c["id"] == car_id), None)
        ours = self.career.cars.get(str(car_id)) if row else None
        wear, faults, age = None, {}, None
        if row:
            age = round(min(1.0, (float((ours or {}).get("base_km") or 0.0) + AGE_PER_DRIVEN_KM * float(row.get("km_driven") or 0.0)) / OLD_KM), 2)
        if ours and self.career.config["servicing"]:
            wear = {name: round(1.0 - ours["wear"][part] / 100.0, 2) for name, part in (("oil", "oil"), ("tires", "tyres"), ("brakes", "brakes"))}
            fault = ours.get("fault")
            faults = {fault["key"]: 1.0 if fault["known"] else HINT} if fault else {}
        damage = round(damage_level(points[4]), 2)
        causes = {**faults, **{k: v * v for k, v in (wear or {}).items()}, "damage": damage, "front": zones["front"], "age": age or 0.0}
        return {
            "model": self._model, "own": row is not None, "damage": damage, "zones": zones,
            "wear": wear, "faults": faults, "age": age, "sounds": sound_levels(causes),
        }

    # --- The note ---
    def update(self, frame: dict[str, Any], now: float) -> None:
        """Once per frame, after the economy, the garage and the career had theirs."""
        if not self.career.config["car_sounds"]:
            self._driving, self._passenger, self._ride = False, None, None
            if self._sent not in (None, EMPTY) and now - self._tried >= MIN_GAP_SEC:
                self._write(EMPTY, now)
            return
        status = int(frame.get("status_code", 0))
        if status == 2 and is_eifel_free_roam(frame):
            job = self.cargo.jobs.active if self.cargo.jobs is not None else None
            self._passenger = self._who(job, float(frame["car"].get("speed_kmh") or 0.0), now)
            self._note = {"items": self._items(job), "passenger": self._passenger, "car": self._condition(frame)}
            self._driving = True
        elif not (self._driving and status == 3 and frame.get("connected")):
            self._driving, self._passenger, self._ride = False, None, None
            return
        if now - self._tried >= (MIN_GAP_SEC if _noticeable(self._sent, self._note) else REPEAT_SEC):
            self._write(self._note, now)

    def _write(self, note: dict[str, Any], now: float) -> None:
        self._tried = now
        path = self.folder / FILE_NAME
        draft = path.with_suffix(".tmp")
        try:
            if not self.available:
                return
            draft.write_text(json.dumps({"v": 1, "at": int(time.time() * 1000), **note}), encoding="utf-8")
            os.replace(draft, path)
        except OSError:  # the mod is reading it, or the disk says no: the next round tries again
            return
        self._sent = note
