"""
Visible cargo: which object of ours stands for which load, and is its package installed?

The objects are made by tools/make_cargo.py as one package for the game's mods folder. Each
one is a car part the player can fit in the game's own car menu. This file only looks: it
never writes to the game. It tells the phone what the load looks like, and warns when the
package is in the mods folder on a server, because servers check the car files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.ingame_workshop import GAME

MODS = GAME / "mods"
PACKAGE = "EifelRP_Cargo_TEST.kspkg"  # the test box's name, so a new one replaces it
PART_PREFIX = "eifelrp_cargo_"
LOOK_SEC = 2.0
WARNING = {
    "joining": ("Before You Go Online",
                f"Cargo objects are installed and servers check car files. Close the game and take {PACKAGE} out of the mods folder first."),
    "online": ("Cargo Objects on a Server",
               f"Servers check car files and may kick you. Leave, close the game and take {PACKAGE} out of the mods folder."),
}

# Load on the courier board -> (object, its name in the game's menu). One object per load.
# "box" was the first test box: a car saved with it fitted must still find it.
OBJECTS: dict[str, tuple[str, str]] = {
    "Carbon Brake Pad Set": ("brake_pads", "Brake Pads"),
    "Telemetry Wiring Harness": ("wiring", "Wiring Harness"),
    "Forged Center-Lock Nuts": ("wheel_nuts", "Center-Lock Nuts"),
    "Öhlins Damper Valve Kit": ("dampers", "Damper Kit"),
    "Race Brake Fluid Crate": ("brake_fluid", "Brake Fluid Crate"),
    "Front Splitter Brackets": ("brackets", "Splitter Brackets"),
    "Titanium Lug Bolt Case": ("bolt_case", "Bolt Case"),
    "Hot Paddock Espresso Crate": ("espresso", "Espresso Crate"),
    "VIP Hospitality Passes": ("passes", "VIP Passes"),
    "Race-Team Catering Boxes": ("catering", "Catering Boxes"),
    "Driver Suit Garment Bag": ("garment_bag", "Garment Bag"),
    "Artisan Bakery Delivery": ("bakery", "Bakery Trays"),
    "Signed Team Merch Parcel": ("merch", "Merch Parcel"),
    "10W-60 Motorsport Oil Case": ("oil", "Oil Case"),
    "Octane Additive Drums": ("octane", "Octane Drums"),
    "Digital Tyre Gauge Kit": ("gauge", "Tire Gauge Kit"),
    "Station Relay & Fuse Pack": ("fuses", "Relay and Fuse Box"),
    "Brake Cleaner Bulk Carton": ("cleaner", "Brake Cleaner Carton"),
    "Marshal Radio Batteries": ("batteries", "Radio Batteries"),
    "Timing Transponder Case": ("transponders", "Transponder Case"),
    "Trackside Press Lens Box": ("lens", "Press Lens Case"),
    "Touristenfahrten Wristbands": ("wristbands", "Wristbands"),
    "Steward Briefing Folder": ("folder", "Briefing Folder"),
    "Urgent Courier Satchel": ("satchel", "Courier Satchel"),
    "Sealed Motorsport Parcel": ("box", "Cardboard Box"),
    "Spare Key & Logbook Drop": ("logbook", "Keys and Logbook"),
    "Priority Eifel Dispatch": ("dispatch", "Priority Dispatch"),
    "Set of Four Slicks": ("slick", "Slick Tire"),
    "Crated Gearbox": ("gearbox", "Crated Gearbox"),
    "Team Dinner for Forty": ("dinner", "Team Dinner"),
    "Folding Pit Lounge": ("lounge", "Folding Chairs"),
    "Workshop Compressor": ("compressor", "Workshop Compressor"),
    "Pallet of Washer Fluid": ("washer_fluid", "Washer Fluid"),
    "Grandstand Banner Rolls": ("banners", "Banner Rolls"),
    "Marshal Post Generator": ("generator", "Generator"),
    "Village Band Drum Kit": ("drum_kit", "Drum Kit"),
    "Box of Workshop Manuals": ("manuals", "Workshop Manuals"),
    "Unmarked Envelope": ("envelope", "Unmarked Envelope"),
    "Unmarked Package": ("package", "Unmarked Package"),
    "Unmarked Crate": ("crate", "Unmarked Crate"),
}
DEFAULT_OBJECT = OBJECTS["Sealed Motorsport Parcel"]  # cargo names from an older save

# Cars the package has objects for. All of them go on the passenger seat.
CARS = ("mazda_mx5_na",)


def is_cargo_part(key: Any) -> bool:
    """Is this car part one of our objects? They are never bought, billed or put in a build."""
    return f"\\{PART_PREFIX}" in str(key or "").replace("/", "\\").lower()


def menu_name(name: str) -> str:
    return f"Cargo: {name}"


class VisibleCargo:
    """Reads the session from RealWeight's log reader, which keeps it up to date."""

    def __init__(self, cargo: Any, session: Any, mods_folder: Path = MODS) -> None:
        self.cargo = cargo
        self.session = session  # SessionLog: `single` and `joining`
        self.package = mods_folder / PACKAGE
        self.installed = False
        self.state = "ok"  # "joining": on the multiplayer page, "online": on a server; both only with the package
        self._seen: tuple[Any, ...] = (False, "ok", None)
        self._next_look = 0.0

    @property
    def on(self) -> bool:
        return bool(self.cargo.career.config["visible_cargo"])

    def update(self, frame: dict[str, Any], now: float) -> tuple[bool, dict[str, Any] | None]:
        """Once per frame: (should the phone redraw, a new warning or None). The warning ignores the switch."""
        if now >= self._next_look:
            self._next_look = now + LOOK_SEC
            self.installed = self.package.is_file()
        before = self.state
        self.state = "ok"
        if self.installed and frame.get("connected"):
            if self.session.single is False:
                self.state = "online"
            elif self.session.joining:
                self.state = "joining"
        event = None
        if self.state != before and self.state != "ok":
            event = {"title": WARNING[self.state][0], "message": WARNING[self.state][1], "icon": "!", "variant": "blitzer"}
        seen = (self.installed, self.state, self.on)
        changed, self._seen = seen != self._seen, seen
        return changed, event

    def alert(self) -> str:
        """The warning that stays on the phone, '' when all is well."""
        return ": ".join(WARNING[self.state]) if self.state in WARNING else ""

    def view(self, job: dict[str, Any], car_id: str) -> dict[str, Any] | None:
        """The object for this job's load, or None when there is nothing to say."""
        if not self.on or not self.installed or job.get("car_delivery") or job.get("job_type") in ("passenger", "taxi"):
            return None
        name = OBJECTS.get(str(job.get("cargo")), DEFAULT_OBJECT)[1]
        return {"name": menu_name(name) if car_id in CARS else ""}
