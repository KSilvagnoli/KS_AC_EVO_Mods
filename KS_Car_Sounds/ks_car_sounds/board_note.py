"""
The note another program can leave in this folder, on_board.json: what's on board, who the passenger is
and what condition the car is in. EifelRP writes it. Without it everything sounds as it did.

    {"v": 1, "at": 1797460000000,
     "items": [{"item": "box", "zone": "trunk", "pieces": 2}],
     "passenger": {"voice": "woman_1", "stage": "on_board", ...},
     "car": {"model": "Mazda MX-5 NA", "damage": 0.5, "faults": {"discs": 0.5},
             "sounds": {"rattle": 0.5, "brakes": 0.6, "gearbox": 0.1, "engine": 0.4, "suspension": 0.3}}}

"at" is the time in milliseconds. A note older than 20 seconds counts as nothing on board, no passenger
and nothing known about the car. The five numbers in "sounds" go from 0, nothing wrong, to 1.
"""
from __future__ import annotations

import json
from pathlib import Path
import time

NOTE = Path(__file__).resolve().parent / "on_board.json"
LASTS = 20  # seconds
KINDS = ("rattle", "brakes", "gearbox", "engine", "suspension")
FED_BY = {  # the numbers a fault raises
    "gearbox": ("gearbox",), "gasket": ("engine",), "arm": ("suspension",),
    "dampers": ("rattle", "suspension"), "discs": ("brakes",), "crash": ("rattle",),
}
WORTH_A_LINE = 0.05  # a smaller change doesn't go into the log


def share(value: object) -> float:
    """A number between 0 and 1; 0 for anything that isn't one."""
    return min(1.0, max(0.0, float(value))) if isinstance(value, (int, float)) and value == value else 0.0


def letters(name: object) -> str:
    """The game's name for a car, without the letters that other programs may read differently."""
    return str(name).encode("ascii", "ignore").decode().strip()


class BoardNote:
    def __init__(self, log=print) -> None:
        self.log = log
        self.said: dict = {}
        self.items: list[dict] = []
        self.passenger: dict | None = None
        self.sounds = dict.fromkeys(KINDS, 0.0)
        self.damage: float | None = None  # 0 to 1; None when nothing is known
        self.zones: dict[str, float] = {}
        self.logged: dict[str, float] = {}

    def look(self, car: str | None) -> None:
        """Once a second: read the note again. `car` is the one being driven."""
        try:
            said = json.loads(NOTE.read_text(encoding="utf-8"))
            if isinstance(said, dict):
                self.said = said
        except (OSError, ValueError):
            pass  # being replaced right now: the last one counts until it's too old
        said = self.said if abs(time.time() - self.number(self.said.get("at")) / 1000) <= LASTS else {}
        items, rider, state = said.get("items"), said.get("passenger"), said.get("car")
        self.items = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
        rider = rider if isinstance(rider, dict) else None
        was, self.passenger = self.passenger, rider
        if self.who(rider) != self.who(was):
            self.log(f"passenger: {self.who(rider) or 'none'}")
        # A note about another car was written just before the player changed cars.
        state = state if isinstance(state, dict) and car and letters(state.get("model")) == letters(car) else {}
        numbers = state.get("sounds") if isinstance(state.get("sounds"), dict) else {}
        self.sounds = {kind: share(numbers.get(kind)) for kind in KINDS}
        self.damage = share(state["damage"]) if "damage" in state else None
        zones = state.get("zones") if isinstance(state.get("zones"), dict) else {}
        self.zones = {zone: share(value) for zone, value in zones.items()}
        self.tell(state)

    @staticmethod
    def number(value: object) -> float:
        return float(value) if isinstance(value, (int, float)) else 0.0

    @staticmethod
    def who(rider: dict | None) -> str:
        return f"{str(rider.get('voice'))[:20]} {str(rider.get('stage'))[:20]}" if rider else ""

    def tell(self, state: dict) -> None:
        """What the car sounds like, for the log. A fault the player hasn't found yet must not show, so
        the numbers it raises are left out, just like the ones at 0."""
        faults = state.get("faults") if isinstance(state.get("faults"), dict) else {}
        hidden = {kind for fault, known in faults.items() if share(known) < 1 for kind in FED_BY.get(fault, KINDS)}
        shown = {kind: value for kind, value in self.sounds.items() if value > 0 and kind not in hidden}
        if any(abs(shown.get(kind, 0.0) - self.logged.get(kind, 0.0)) >= WORTH_A_LINE for kind in KINDS):
            self.logged = shown
            self.log("car: " + (", ".join(f"{kind} {value:.2f}" for kind, value in shown.items()) or "back to normal"))
