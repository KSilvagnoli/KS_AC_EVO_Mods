"""
EifelRP — link with the KS Workshop app inside ACE's paint shop.

To the game: the named builds and what each saved car is called, in one small file inside the app's folder (see `ingame_nav` for
why writing is timed). From the game: ACE's own log, where the app lists the parts each car can
take, and where ACE itself prints the power and weight of every car it loads.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from backend.ingame_nav import write_for_game

GAME = Path.home() / "Saved Games" / "ACE"
APP_DIR = GAME / "mods" / "uiresources" / "ACEUIAppLoader" / "ksworkshop"
LOG_DIR = GAME / "Logs"
MAX_READ = 64 * 1024 * 1024
PARTS_LINE = re.compile(rb"KSWPARTS (\{.*\})")
POWER_LINE = re.compile(rb"POWER CLASS INDEX: ([\d.]+) \((\w+)\) PW:[\d.]+ \(([\d.]+) HP\) W:([\d.]+)")


class GameLog:
    """Follows the newest ACE log. `read()` returns what was new since the last call."""

    def __init__(self, folder: Path = LOG_DIR) -> None:
        self.folder = folder
        self._path: Path | None = None
        self._at = 0
        self._lists: dict[str, dict[int, list[Any]]] = {}

    def _new_lines(self) -> bytes:
        """Whole lines added since the last call."""
        try:
            newest = max(self.folder.glob("log-*.txt"), key=lambda p: p.name, default=None)
            if newest is None:
                return b""
            if newest != self._path:
                self._path, self._at, self._lists = newest, 0, {}
            size = newest.stat().st_size
            if size <= self._at:
                return b""
            with open(newest, "rb") as log:
                log.seek(max(self._at, size - MAX_READ))
                data = log.read()
        except OSError:
            return b""
        end = data.rfind(b"\n") + 1  # keep a half-written last line for the next time
        self._at = size - (len(data) - end)
        return data[:end]

    def read(self) -> tuple[dict[str, list[Any]], dict[str, dict[str, float]]]:
        """(complete parts lists by car folder, power and weight by car folder)"""
        data = self._new_lines()
        lists = {}
        for raw in PARTS_LINE.findall(data):
            try:
                piece = json.loads(raw)
                car, pieces = str(piece["car"]), self._lists.setdefault(str(piece["car"]), {})
                pieces[int(piece["i"])] = [r for r in piece["rows"] if isinstance(r, list) and len(r) == 6]
                if len(pieces) == int(piece["n"]):
                    lists[car] = [r for i in sorted(pieces) for r in pieces[i]]
                    del self._lists[car]
            except (KeyError, TypeError, ValueError):
                continue
        power = {
            folder.decode(): {"pi": round(float(pi), 1), "hp": round(float(hp)), "kg": round(float(kg))}
            for pi, folder, hp, kg in POWER_LINE.findall(data)
        }
        return lists, power


def send_builds(builds: list[dict[str, Any]], cars: list[dict[str, Any]], app_dir: Path = APP_DIR) -> bool:
    """Newest builds first; the oldest are left out if they ever stop fitting in the file."""
    if not app_dir.is_dir():
        return False
    message = {"v": 1, "builds": list(builds), "cars": cars}
    while message["builds"] and len(json.dumps(message)) > 60000:
        message["builds"].pop()
    return write_for_game(app_dir / "builds.json", message)
