"""
Visible cargo: which object of ours shows which load, and do the installed packages have it?

The objects are made by tools/make_cargo.py as a package for the game's mods folder. Each one
is a car part the player can fit in the game's own car menu. This file only looks: it never
writes to the game. It reads the packages' own file lists, tells the phone which part shows the
load, and warns when a package of ours is in the mods folder on a server, because servers check
the car files. Which loads and sizes there are is in cargo_items.py.
"""

from __future__ import annotations

from pathlib import Path
import struct
from typing import Any

from backend.car_catalog import base_car
from backend.car_files import Archive, Message
from backend.cargo_layout import FOLDERS
from backend.cargo_items import LOADS, variant
from backend.ingame_workshop import GAME

MODS = GAME / "mods"
PACKAGE = "EifelRP_Cargo_TEST.kspkg"  # the test box's name, so a new one replaces it
PACKAGE_PREFIX = "eifelrp_cargo"  # ours by its name, also when it can't be read
PART_PREFIX = "eifelrp_cargo_"
PART_END = ".compatiblepart"
LOOK_SEC = 2.0
WARNING = {
    "joining": ("Before You Go Online",
                "Cargo objects are installed and servers check car files. Close the game and take {files} out of the mods folder first."),
    "online": ("Cargo Objects on a Server",
               "Servers check car files and may kick you. Leave, close the game and take {files} out of the mods folder."),
}
DEFAULT_KEY = "box"  # for cargo names from an older save

# Cars we can make objects for, and the folder of our own copy that carries them.
CARS = FOLDERS


def carries(folder: str, car_id: str) -> bool:
    """Is this the game folder of our cargo car for this model, or of the model itself?"""
    return car_id in CARS and base_car(folder) == base_car(CARS[car_id])


def is_cargo_part(key: Any) -> bool:
    """Is this car part one of our objects? They are never bought, billed or put in a build."""
    return f"\\{PART_PREFIX}" in str(key or "").replace("/", "\\").lower()


def menu_name(name: str) -> str:
    return f"Cargo: {name}"


def object_key(job: dict[str, Any]) -> str:
    title = str(job.get("cargo"))
    return variant(title, job.get("cargo_size")).key if title in LOADS else DEFAULT_KEY


def objects_in(package: Path) -> dict[str, dict[str, str]]:
    """Car folder -> {object: its name in the game's menu}, from what this package really holds."""
    archive, out = Archive(package), {}
    for path in archive.files:
        if not (is_cargo_part(path) and path.endswith(PART_END)):
            continue
        folder, key = path.split("\\")[2], path.rsplit("\\", 1)[1][len(PART_PREFIX):-len(PART_END)]
        text = Message(archive.read(path[:-len(PART_END)] + ".carpart")).text(2)
        # the generator adds a names file that turns "Cargo Oil Case" into "Cargo: Oil Case"
        out.setdefault(folder, {})[key] = menu_name(text[6:]) if text.startswith("Cargo ") else text
    return out


class VisibleCargo:
    """Reads the session from RealWeight's log reader, which keeps it up to date."""

    def __init__(self, cargo: Any, session: Any, mods_folder: Path = MODS) -> None:
        self.cargo = cargo
        self.session = session  # SessionLog: `single` and `joining`
        self.mods = mods_folder
        self.packages: dict[str, dict[str, dict[str, str]]] = {}  # our packages in the mods folder, and what they hold
        self.show: Any = None  # cargo_show.py, for the package with all loads in one part; set by the app
        self.state = "ok"  # "joining": on the multiplayer page, "online": on a server; both only with a package
        self._read: dict[str, tuple[Any, dict[str, dict[str, str]] | None]] = {}  # file -> (its stamp, what was in it)
        self._seen: tuple[Any, ...] = ({}, "ok", None)
        self._next_look = 0.0

    @property
    def on(self) -> bool:
        return bool(self.cargo.career.config["visible_cargo"])

    def _look(self) -> None:
        """Every package is opened once, and again only after it changed."""
        read, ours = {}, {}
        try:
            files = sorted(self.mods.glob("*.kspkg"))
        except OSError:
            files = []
        for file in files:
            try:
                stat = file.stat()
                stamp = (stat.st_size, stat.st_mtime_ns)
                known = self._read.get(file.name)
                found = known[1] if known and known[0] == stamp else objects_in(file)
            except (OSError, ValueError, LookupError, struct.error):  # still being copied, or not a package
                stamp, found = None, {}
            read[file.name] = (stamp, found)
            if found or file.name.lower().startswith(PACKAGE_PREFIX):
                ours[file.name] = found
        self._read, self.packages = read, ours

    def update(self, frame: dict[str, Any], now: float) -> tuple[bool, dict[str, Any] | None]:
        """Once per frame: (should the phone redraw, a new warning or None). The warning ignores the switch."""
        if now >= self._next_look:
            self._next_look = now + LOOK_SEC
            self._look()
        before = self.state
        self.state = "ok"
        if self.packages and frame.get("connected"):
            if self.session.single is False:
                self.state = "online"
            elif self.session.joining:
                self.state = "joining"
        event = None
        if self.state != before and self.state != "ok":
            title, message = self._warning()
            event = {"title": title, "message": message, "icon": "!", "variant": "blitzer"}
        seen = (self.packages, self.state, self.on)
        changed, self._seen = seen != self._seen, seen
        return changed, event

    def _warning(self) -> tuple[str, str]:
        title, text = WARNING[self.state]
        return title, text.format(files=" and ".join(self.packages))

    def alert(self) -> str:
        """The warning that stays on the phone, '' when all is well."""
        return ": ".join(self._warning()) if self.state in WARNING else ""

    def view(self, job: dict[str, Any], car_id: str) -> dict[str, Any] | None:
        """The part that shows this job's load. None: nothing to say. An empty name: no objects for this car."""
        if not self.on or job.get("car_delivery") or job.get("job_type") in ("passenger", "taxi"):
            return None
        held = [cars for cars in self.packages.values() if cars]
        if not held:
            return None
        mine = {key: name for cars in held for folder, names in cars.items() if carries(folder, car_id) for key, name in names.items()}
        if not mine:
            return {"name": ""}
        if self.show is not None and self.show.part in mine:
            return self.show.view(job, mine[self.show.part])
        name = mine.get(object_key(job))
        return {"name": name} if name else None
