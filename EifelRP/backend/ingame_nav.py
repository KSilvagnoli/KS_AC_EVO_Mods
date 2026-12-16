"""
EifelRP — sends the phone's active route to EvoNav's in-game map.

The game's UI cannot open a connection to this server, so the route travels through one small
file inside EvoNav's app folder that the game re-reads about once a second. Replacing a file in
the same instant the game reads it can crash the game, so both sides keep to a shared rhythm:
the game reads only in the first 40 ms of every 250 ms, this side writes only around the middle.
The file always keeps the same size. Nothing is written when EvoNav's app is not installed.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import threading
import time
from typing import Any

APP_DIR = Path.home() / "Saved Games" / "ACE" / "mods" / "uiresources" / "ACEUIAppLoader" / "ksevonav"
FILE_NAME = "phone_route.json"
FILE_SIZE = 65536
PERIOD_MS = 250
WRITE_FROM_MS = 100
WRITE_TO_MS = 150
MAX_TRIES = 40
game_writes = True  # demo mode turns this off, so a preview never reaches a running game


def write_for_game(path: Path, message: dict[str, Any], size: int = FILE_SIZE) -> bool:
    """Put `message` in a file the game's UI re-reads, only at a moment when it isn't reading.

    `size` has to stay the same for a file, whatever is in it.
    """
    if not game_writes:
        return False
    data = json.dumps(message).encode("ascii")
    if len(data) > size:
        raise ValueError("Too much data for the in-game file.")
    data = data.ljust(size, b" ")
    for _ in range(MAX_TRIES):
        _wait_for_write_window()
        try:
            with open(path, "r+b" if path.is_file() else "wb", buffering=0) as out:
                out.write(data)
                out.truncate(size)
            return True
        except OSError:
            time.sleep(0.05)
    print(f"[In-game] Could not write {path.name} (file busy).", flush=True)
    return False


def _wait_for_write_window() -> None:
    while True:
        phase = int(time.time() * 1000) % PERIOD_MS
        if WRITE_FROM_MS <= phase <= WRITE_TO_MS:
            return
        wait_ms = (WRITE_FROM_MS + 5 - phase) % PERIOD_MS
        time.sleep(max(0.001, wait_ms / 1000))


class IngameNavLink:
    def __init__(self, app_dir: Path = APP_DIR) -> None:
        self.app_dir = app_dir
        self._lock = threading.Lock()
        self._run_id = format(int(time.time() * 1000), "x")
        self._seq = 0
        self._has_route = False

    @property
    def available(self) -> bool:
        return self.app_dir.is_dir()

    def set_route(self, waypoint: dict[str, Any] | None) -> bool:
        """Show `waypoint` ({x, z, name}) on the in-game map, or take the phone's route off it."""
        target = None
        if waypoint is not None:
            x, z = float(waypoint["x"]), float(waypoint["z"])
            if not (math.isfinite(x) and math.isfinite(z)):
                raise ValueError("x and z must be finite numbers.")
            target = {"x": round(x, 2), "z": round(z, 2), "name": str(waypoint.get("name") or "")[:80]}
        if not self.available:
            return False
        with self._lock:
            self._seq += 1
            self._has_route = target is not None
            return write_for_game(
                self.app_dir / FILE_NAME,
                {"v": 1, "run": self._run_id, "seq": self._seq, "at": int(time.time() * 1000), "wp": target},
            )

    def close(self) -> None:
        if self._has_route:
            self.set_route(None)
