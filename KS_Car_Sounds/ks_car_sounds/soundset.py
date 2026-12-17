"""
A set of sounds for one purpose, as a zip in the folder "sets": <name>.json, the WAVs it lists, and
Sources.md with the credits. The json has one entry per car ("sound" is the car's key in cars.json),
or per kind of cargo in the set "cargo". The set "passengers" also has a list of "people".
"""
from __future__ import annotations

import json
from pathlib import Path
import random
import zipfile

from mixer import Clip

SETS = Path(__file__).resolve().parent / "sets"
BROKEN = (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile)


class SoundSet:
    def __init__(self, name: str, log=print, part: str = "cars") -> None:
        self.name, self.log, self.part, self.path = name, log, part, SETS / f"{name}.zip"
        self.car: str | None = None
        self.clips: dict[str, list[Clip]] = {}
        self.settings: dict = {}
        self.last: dict[str, int] = {}

    def load(self, car: str | None) -> bool:
        """Have a car's sounds ready. False when the set has none for it."""
        if car != self.car:
            self.car, self.clips, self.settings, self.last = car, {}, {}, {}
            if car:
                try:
                    with zipfile.ZipFile(self.path) as pack:
                        data = json.loads(pack.read(f"{self.name}.json"))
                        cars = data.get(self.part) or data["cargo"]
                        entry = next((c for c in cars if c["sound"] == car), None)
                        if entry:
                            self.clips = {e: [Clip(pack.read(f)) for f in files] for e, files in entry["events"].items()}
                            self.settings = entry["settings"]
                except BROKEN as exc:
                    self.clips = {}
                    self.log(f"{self.path.name}: {exc}")
        return bool(self.clips)

    def pick(self, event: str) -> Clip | None:
        """One of the takes, never the same twice in a row."""
        takes = self.clips.get(event) or []
        if not takes:
            return None
        choice = random.choice([i for i in range(len(takes)) if len(takes) == 1 or i != self.last.get(event)])
        self.last[event] = choice
        return takes[choice]


def problems(path: Path, keys: set[str], look) -> tuple[int, int, list[str]]:
    """Cars, files and what is wrong with a set. `look(name, data)` judges one WAV."""
    wrong: list[str] = []
    try:
        with zipfile.ZipFile(path) as pack:
            data = json.loads(pack.read(f"{path.stem}.json"))
            entries = data.get("cars") or data["cargo"]
            if "cargo" in data:
                keys = {c["sound"] for c in entries}  # not about cars
                wrong += [f"{path.name}: {k} has no sound" for k, i in data.get("items", {}).items() if i["sound"] not in keys]
            listed = [c["sound"] for c in entries] + [c["sound"] for c in data.get("not_fitted", [])]
            wrong += [f"{path.name}: {key} is missing" for key in sorted(keys - set(listed))]
            wrong += [f"{path.name}: {key} is not a car of this mod" for key in sorted(set(listed) - keys)]
            files = {f for c in entries + data.get("people", []) for takes in c["events"].values() for f in takes}
            for file in sorted(files):
                if file in pack.namelist():
                    look(f"{path.name}: {file}", pack.read(file))
                else:
                    wrong.append(f"{path.name}: {file} is missing")
            return len(entries), len(files), wrong
    except BROKEN as exc:
        return 0, 0, [f"{path.name}: {exc}"]
