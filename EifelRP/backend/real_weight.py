"""
EifelRP — puts the weight of the load on the car in the game. Single player free roam only.

How much is in the car comes from `CargoEngine.weight_in_game_kg`. The KS Weight app in the game
(`ingame/ksweight`) reads the wanted kilos from one small file in its folder and asks the game
for them; see `ingame_nav` for why writing is timed. On a server the same request would be an
admin command, so two sides have to agree that this is single player: ACE's own log here, and
the page the app runs on. If either isn't sure, no weight is asked for.

The file is repeated while something is on board. When EifelRP closes, the app sees the message
get old and takes the weight off.
"""

from __future__ import annotations

from collections.abc import Callable
import json
from pathlib import Path
import re
import threading
import time
from typing import Any

from backend import ingame_nav
from backend.ingame_workshop import GAME, LOG_DIR, GameLog

APP_DIR = GAME / "mods" / "uiresources" / "ACEUIAppLoader" / "ksweight"
SWITCH = GAME / "Video" / "ACEUIAppLoader-ksweight.settingspreset"
FILE_NAME = "weight.json"
FILE_SIZE = 256
MAX_KG = 100  # what the game's command takes
RETRY_SEC = 1.0
REPEAT_SEC = 5.0  # the app calls a message old after 20
LOOK_SEC = 2.0
PAGE_LINE = re.compile(rb"Storing origin /(\w+)\.html")
SERVER_LINE = re.compile(rb"Established connection to server (\S*):(\d+)")

# The check on the wheels, as in tools/weigh_car.py
STILL_KMH = 0.5
STILL_SEC = 4.0
SETTLED_SEC = 10.0  # reading the file, asking, and the game taking the weight
GRAVITY = 9.81
FUEL_KG_PER_L = 0.75


class SessionLog(GameLog):
    """Which server the game is on, from ACE's log. Single player has a server without an address."""

    single: bool | None = None
    joining = False  # the game's last page was the multiplayer one
    on_lines: Callable[[str, bytes, bool], None] | None = None  # cargo_show.py reads the same lines; True: from before this start
    _first = True

    def look(self) -> bool | None:
        before = self._path
        lines = self._new_lines()
        servers, pages = SERVER_LINE.findall(lines), PAGE_LINE.findall(lines)
        if self._path != before:
            self.single, self.joining = None, False
        if pages:
            self.joining = pages[-1] == b"multiplayer"
        if servers:
            self.single = servers[-1] == (b"", b"0")
        if self.on_lines and self._path and (lines or self._path != before):
            self.on_lines(self._path.name, lines, self._first)
        self._first = False
        return self.single


class Scale:
    """Weighs the car from its wheel loads, once every time it stands still. One line per change of load."""

    def __init__(self) -> None:
        self._asked: tuple[str, int] | None = None
        self._asked_at = 0.0
        self._still_since: float | None = None
        self._loads: list[float] = []
        self._printed: tuple[str, int] | None = None
        self._empty: dict[str, float] = {}  # without its gas, by car
        self._weighed = False  # at this stop
        self.result: dict[str, Any] | None = None  # {"kg", "added"}; None until weighed with this load

    def update(self, frame: dict[str, Any], kg: int, now: float) -> str:
        car = frame.get("car") or {}
        load = float(car.get("wheel_load") or 0.0)
        asked = (str((frame.get("driver") or {}).get("car_model") or ""), kg)
        if asked != self._asked:
            self._asked, self._asked_at = asked, now
            self._still_since = self.result = None
        still = frame.get("status_code") == 2 and load > 0.0 and abs(float(car.get("speed_kmh") or 0.0)) < STILL_KMH
        if not still or now - self._asked_at < SETTLED_SEC:
            self._still_since = None
            return ""
        if self._still_since is None:
            self._still_since, self._loads, self._weighed = now, [], False
        if self._weighed:
            return ""
        self._loads.append(load)
        if now - self._still_since < STILL_SEC:
            return ""
        self._weighed = True
        total = sum(self._loads) / len(self._loads) / GRAVITY
        dry = total - float(car.get("fuel") or 0.0) * FUEL_KG_PER_L
        added = None
        if kg == 0:
            self._empty[asked[0]] = dry
        elif asked[0] in self._empty:
            added = round(dry - self._empty[asked[0]])
        self.result = {"kg": round(total), "added": added}
        if self._printed == asked:
            return ""
        self._printed = asked
        line = f"{total:.0f} kg on the wheels with {kg} kg asked for"
        return line if added is None else f"{line}, {added:+d} kg against the empty car"


class RealWeight:
    def __init__(self, cargo: Any, app_dir: Path = APP_DIR, switch: Path = SWITCH, log_dir: Path = LOG_DIR) -> None:
        self.cargo = cargo
        self.app_dir = app_dir
        self.switch = switch
        self.log = SessionLog(log_dir)
        self.scale = Scale()
        self.kg = 0  # what the game is asked for
        self.state = "idle"
        self._seen: tuple[Any, ...] = ("idle", 0, None)
        self._next_look = 0.0
        self._installed = False
        self._lock = threading.Lock()
        self._sending = False
        self._sent_kg = 0
        self._last_send = -REPEAT_SEC

    @property
    def on(self) -> bool:
        return bool(self.cargo.career.config["real_weight"])

    def view(self, load_kg: float) -> dict[str, Any]:
        """For the phone: whether the car gets this load's weight, and how much of it."""
        return {"state": self.state, "kg": min(MAX_KG, round(load_kg)), "capped": round(load_kg) > MAX_KG, "weighed": self.weighed}

    @property
    def weighed(self) -> dict[str, Any] | None:
        """What the car weighed at its last stop, or None if it wasn't weighed with this load yet."""
        return self.scale.result if self.state == "on" else None

    def update(self, frame: dict[str, Any], now: float) -> bool:
        """Once per frame. Returns whether the phone should redraw."""
        if now >= self._next_look:
            self._next_look = now + LOOK_SEC
            self._installed = self.app_dir.is_dir() and self.switch.is_file()
            self.log.look()
        single = self.log.single if frame.get("connected") else None
        if not self.on:
            self.state = "off"
        elif single is False:
            self.state = "online"
        elif not self._installed:
            self.state = "no_app"
        elif not single:
            self.state = "idle"
        elif self.cargo.garage.is_borrowed():
            self.state = "borrowed"  # a customer's car is handed over as it came
        else:
            self.state = "on"
        self.kg = min(MAX_KG, round(self.cargo.weight_in_game_kg)) if self.state == "on" else 0
        line = self.scale.update(frame, self.kg, now) if self.state == "on" else ""
        if line:
            print(f"[Weight] {line}", flush=True)
        seen = (self.state, self.kg, self.weighed)
        changed, self._seen = seen != self._seen, seen
        return changed

    # --- The file ---
    def due(self, now: float) -> bool:
        """True when `send` should run now, on another thread: it waits for the right moment."""
        if self._sending or not self._installed or not ingame_nav.game_writes:
            return False
        if self.kg == 0 == self._sent_kg:
            return False
        if now - self._last_send < (REPEAT_SEC if self.kg == self._sent_kg else RETRY_SEC):
            return False
        self._sending, self._last_send = True, now
        return True

    def send(self) -> bool:
        try:
            with self._lock:
                kg = self.kg
                ok = ingame_nav.write_for_game(self.app_dir / FILE_NAME, {"v": 1, "at": int(time.time() * 1000), "kg": kg}, FILE_SIZE)
                if ok:
                    self._sent_kg = kg
                return ok
        finally:
            self._sending = False

    def close(self) -> None:
        """Take the weight off when EifelRP closes."""
        self.kg = 0
        if self._sent_kg or self._sending:
            self.send()
