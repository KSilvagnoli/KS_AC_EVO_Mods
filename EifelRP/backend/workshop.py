"""
EifelRP — Workshop: the parts, wheels and paint fitted in ACE, and builds saved under a name
=============================================================================================
ACE 0.10 keeps every saved car as one small protobuf file in
`Saved Games/ACE/ProfileData/<profile>/OpenData/SavedCars`. This module only reads those files.
ACE has no field for a car or build name, so names are kept in the career save.

Parts already on a car the first time EifelRP sees it count as paid for. Parts can be ordered
from a garage on the map before they are fitted; anything fitted without that shows up as a bill.
A part is paid once per car model: every saved copy of that car may use it. EifelRP's own cargo
objects are car parts for the game, but they never reach this file's lists.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
import re
import struct
from typing import Any, Callable
import uuid

from backend.car_catalog import base_car, match_catalog_car
from backend.database import EifelDatabase
from backend.ingame_workshop import GameLog, send_builds
from backend.visible_cargo import is_cargo_part

PROFILES = Path.home() / "Saved Games" / "ACE" / "ProfileData"
SUFFIX = ".carfinalstatewithconsumable"
POLL_SEC = 5.0
MAX_BUILDS = 40
MAX_NAME = 32

# Slot numbers ACE gives each part, as seen in saved cars. Others fall back to the part's folder.
SLOTS = {
    3: ("Front lip", "body"),
    15: ("Side skirts", "body"),
    16: ("Arches", "body"),
    20: ("Rear wing", "body"),
    36: ("Steering wheel", "cabin"),
    39: ("Handbrake lever", "cabin"),
    40: ("Shift knob", "cabin"),
    504: ("Differential", "engine"),
    505: ("Engine", "engine"),
}
GROUP_LABEL = {"engine": "Performance", "body": "Body", "cabin": "Interior", "wheels": "Wheels", "paint": "Paint"}
# (words in the part's file name, group, price), first match wins
KNOWN_PARTS = (
    (("engine",), "engine", 2200.0), (("turbo", "supercharger"), "engine", 1800.0), (("gearbox", "gears"), "engine", 1400.0),
    (("susp", "damper", "coilover"), "engine", 1100.0), (("diff",), "engine", 900.0), (("exhaust",), "engine", 750.0),
    (("handbrake",), "cabin", 90.0), (("shift", "knob"), "cabin", 70.0), (("steer",), "cabin", 320.0),
    (("seat",), "cabin", 600.0), (("cage",), "cabin", 800.0), (("dash", "gauge"), "cabin", 180.0),
    (("wing", "spoiler"), "body", 520.0), (("hood", "bonnet"), "body", 480.0), (("hardtop", "roof"), "body", 700.0),
)
GROUP_PRICE = {"engine": 950.0, "body": 420.0, "cabin": 180.0, "wheels": 880.0, "paint": 650.0}
# What each garage on the map is good at: cheaper there, though every garage sells everything.
SPECIALIST_DISCOUNT = 0.15
SPECIALISTS: dict[str, dict[str, Any]] = {
    "Bilstein": {"text": "performance parts", "groups": ("engine",)},
    "Black Falcon": {"text": "body kits and wheels", "groups": ("body", "wheels")},
    "Touristenfahrten": {"text": "interiors and paint", "groups": ("cabin", "paint")},
    "Porsche": {"text": "every Porsche", "make": "Porsche"},
    "BMW M": {"text": "every BMW", "make": "BMW"},
    "Historisches": {"text": "cars up to 1995", "before": 1996},
}
TIER_PRICE_MULT = {"starter": 1.0, "street": 1.3, "sport": 1.9, "super": 3.2, "gt": 5.0}
# Words in ACE's file names that read badly as they are.
WORDS = {
    "steer": "steering wheel", "shifter": "shift knob", "sideskirt": "side skirts", "rs": "RS", "16engine": "1.6 engine", "18engine": "1.8 engine",
    "bmw": "BMW", "mx5": "MX-5", "nsx": "NSX", "gt2": "GT2", "gt3": "GT3", "gt4": "GT4", "gt": "GT",
    "amg": "AMG", "na": "NA", "nd": "ND", "sf": "SF", "cs": "CS", "mr": "MR", "ii": "II", "mc20": "MC20", "m4": "M4",
}


# --- Reading ACE's files ---
def _varint(data: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if byte < 0x80:
            return value, pos
        shift += 7
        if shift > 63:
            raise ValueError("bad number")


def _fields(data: bytes) -> dict[int, list[Any]]:
    out: dict[int, list[Any]] = {}
    pos = 0
    while pos < len(data):
        tag, pos = _varint(data, pos)
        kind = tag & 7
        if kind == 0:
            value, pos = _varint(data, pos)
        elif kind in (1, 2, 5):
            if kind == 2:
                size, pos = _varint(data, pos)
            else:
                size = 8 if kind == 1 else 4
            value = data[pos : pos + size]
            pos += size
            if len(value) != size:
                raise ValueError("file is cut short")
        else:
            raise ValueError("not a saved car")
        out.setdefault(tag >> 3, []).append(value)
    return out


def _text(fields: dict[int, list[Any]], number: int) -> str:
    values = fields.get(number)
    return values[0].decode("utf-8", "replace") if values and isinstance(values[0], bytes) else ""


def _words(stem: str, drop: tuple[str, ...] = ()) -> str:
    parts = [p for p in re.split(r"[_\-\s]+", stem) if p and p not in drop]
    text = " ".join(WORDS.get(p, p) for p in parts).replace("diff lsd", "limited-slip diff")
    return text[:1].upper() + text[1:]


def part_group(path: str, slot: int = 0) -> tuple[str, float]:
    """Which shelf a part belongs on, and its price for a starter car."""
    stem = PureWindowsPath(path).stem.lower()
    group = SLOTS.get(slot, ("", "engine" if "\\physics\\" in path.lower() else "body"))[1]
    for words, known, price in KNOWN_PARTS:
        if any(w in stem for w in words):
            return known, price
    return group, GROUP_PRICE[group]


def _own_words(folder: str) -> tuple[str, ...]:
    return (*folder.split("_"), "miata", "cntqv", "mx5na", "ampart", "m4gt3", "mcgt2", "gt4csmr")


def _rim_label(path: str) -> str:
    number = re.search(r"(\d+)$", PureWindowsPath(path).stem)
    return f"Wheel set {number.group(1)}" if number else "Wheels"


def _paint(visual: dict[int, list[Any]]) -> dict[str, Any] | None:
    """The main body colour. ACE stores it as linear light, 0 to 1."""
    for raw in visual.get(3, []):
        entry = _fields(raw)
        if _text(entry, 1) != "EXT SKIN" or 2 not in entry:
            continue
        layer = _fields(entry[2][0]).get(2)
        if not layer:
            return None
        channel = _fields(layer[0])
        colour = _fields(channel[1][0]) if channel.get(1) else {}
        rgb = []
        for number in (1, 2, 3):
            value = struct.unpack("<f", colour[number][0])[0] if number in colour else 0.0
            value = min(1.0, max(0.0, value))
            value = 12.92 * value if value <= 0.0031308 else 1.055 * value ** (1 / 2.4) - 0.055
            rgb.append(round(value * 255))
        oem = _text(channel, 10)
        return {
            "hex": "#%02x%02x%02x" % tuple(rgb),
            "finish": _text(channel, 31),
            "factory": _words(PureWindowsPath(oem).stem.split("_", 1)[-1], ("paint",)) if oem else "",
        }
    return None


def read_saved_car(data: bytes) -> dict[str, Any]:
    """Parts, wheels and paint from one saved car. Raises ValueError on anything unexpected."""
    try:
        car = _fields(_fields(data)[2][0])
        visual = _fields(car[10][0])
        folder = PureWindowsPath(_text(car, 1)).parts[2]
    except (IndexError, KeyError, struct.error, TypeError) as exc:
        raise ValueError("not a saved car") from exc
    own = _own_words(folder)
    parts = []
    for raw in car.get(30, []):
        entry = _fields(raw)
        path = _text(entry, 1)
        if is_cargo_part(path):
            continue
        slot = entry.get(102, [0])[0]
        label = SLOTS.get(slot, ("",))[0]
        group, _ = part_group(path, slot)
        parts.append(
            {"key": path, "label": _words(PureWindowsPath(path).stem, own) or label or "Part", "slot": slot,
             "slot_label": label, "group": group}
        )
    if car.get(20):
        wheels = _fields(car[20][0])
        key = _text(wheels, 1)
        parts.append(
            {"key": key, "label": _rim_label(key), "design": _text(wheels, 2), "slot": -1, "slot_label": "Wheels",
             "group": "wheels"}
        )
    paint = _paint(visual)
    if paint:
        name = paint["factory"] or "Custom color"
        parts.append(
            {"key": f"paint:{paint['hex']}:{paint['finish']}", "label": f"{name}{' ' + paint['finish'].lower() if paint['finish'] else ''}",
             "slot": -2, "slot_label": "Paint", "group": "paint",
             "hex": None if paint["factory"] else paint["hex"]}
        )
    order = list(GROUP_LABEL)
    parts.sort(key=lambda p: (order.index(p["group"]), p["slot"]))
    return {"folder": folder, "parts": parts, "page_id": _text(visual, 100)}  # what the game's pages call this car


class Workshop:
    def __init__(self, db: EifelDatabase, profiles: Path = PROFILES, log: GameLog | None = None) -> None:
        self.db = db
        self.profiles = profiles
        self.log = log or GameLog()
        self.orders: dict[str, list[str]] = db.get_meta_json("workshop_orders") or {}
        self.lists: dict[str, list[list[Any]]] = {f: self._for_sale(rows) for f, rows in (db.get_meta_json("workshop_lists") or {}).items()}
        self.power: dict[str, dict[str, float]] = db.get_meta_json("workshop_power") or {}
        self._sent: Any = None
        self.names_in_game: Callable[[], bool] = lambda: True
        self.paid: dict[str, list[str]] = db.get_meta_json("workshop_paid") or {}
        self.names: dict[str, str] = db.get_meta_json("workshop_names") or {}
        self.builds: list[dict[str, Any]] = db.get_meta_json("workshop_builds") or []
        for build in self.builds:
            build["parts"] = [p for p in build["parts"] if not is_cargo_part(p["key"])]
        self.cars: dict[str, dict[str, Any]] = {}
        self._stamps: dict[str, tuple[int, int]] = {}
        self._next_poll = 0.0

    @staticmethod
    def _of_car(found: dict[str, Any], car: dict[str, Any]) -> Any:
        """What the in-game app read for this car, or for the car it is a copy of."""
        return found.get(car["folder"]) or found.get(base_car(car["folder"]))

    @staticmethod
    def _for_sale(rows: list[list[Any]]) -> list[list[Any]]:
        return [row for row in rows if not is_cargo_part(row[0])]

    def poll(self, now: float, *, force: bool = False) -> bool:
        """Re-read saved cars that changed. Returns True when anything is different."""
        if now < self._next_poll and not force:
            return False
        self._next_poll = now + POLL_SEC
        changed = False
        seen = set()
        before = set(self.paid)
        for path in self.profiles.glob(f"*/OpenData/SavedCars/*{SUFFIX}"):
            guid = path.name[: -len(SUFFIX)][-36:]
            try:
                info = path.stat()
                stamp = (info.st_mtime_ns, info.st_size)
                seen.add(guid)
                if self._stamps.get(guid) == stamp:
                    continue
                data = path.read_bytes()
                car = read_saved_car(data)
            except (OSError, ValueError):
                continue  # ACE may be writing it; the next poll looks again
            self._stamps[guid] = stamp
            entry = match_catalog_car(base_car(car["folder"]).removeprefix("ks_").replace("_", " "))
            car.update(
                guid=guid,
                catalog_id=entry["id"] if entry else None,
                model=entry["name"] if entry else _words(car["folder"].removeprefix("ks_")),
                tier=entry["tier"] if entry else "starter",
                year=entry.get("year") if entry else None,
                saved_at=info.st_mtime,
                data=data,
            )
            old = self.cars.get(guid)
            if old is None or [p["key"] for p in old["parts"]] != [p["key"] for p in car["parts"]]:
                changed = True
            self.cars[guid] = car
        for guid in [g for g in self.cars if g not in seen]:
            del self.cars[guid]
            self._stamps.pop(guid, None)
            changed = True
        known = {base_car(car["folder"]) for guid, car in self.cars.items() if guid in before}
        for guid, car in self.cars.items():
            if guid not in before:
                # another copy of a car EifelRP already knows: new parts on it are not a gift
                first = base_car(car["folder"]) not in known
                # our cargo car comes with factory wheels and paint, also for someone who changed theirs
                cargo_car = car["folder"] != base_car(car["folder"]) and not any(
                    other["folder"] == car["folder"] for g, other in self.cars.items() if g in before)
                self.paid[guid] = [p["key"] for p in car["parts"] if first or (cargo_car and p["group"] in ("wheels", "paint"))]
                changed = True
        if set(self.paid) != before:
            self.db.set_meta_json("workshop_paid", self.paid)
        self._share_paid()

        lists, power = self.log.read()
        for folder, rows in lists.items():
            rows = self._for_sale(rows)
            if self.lists.get(folder) != rows:
                self.lists[folder] = rows
                self.db.set_meta_json("workshop_lists", self.lists)
                changed = True
        if any(self.power.get(folder) != found for folder, found in power.items()):
            self.power.update(power)
            self.db.set_meta_json("workshop_power", self.power)
            changed = True
        if changed:
            self._clear_fitted_orders()
        self._send()  # every time: the app may be installed, or the names switched off, at any moment
        return changed

    def _share_paid(self) -> None:
        """Every saved copy of a car gets what was paid for on any of them."""
        by_car: dict[str, set[str]] = {}
        for guid, car in self.cars.items():
            by_car.setdefault(base_car(car["folder"]), set()).update(self.paid.get(guid, ()))
        changed = False
        for guid, car in self.cars.items():
            if by_car[base_car(car["folder"])] - set(self.paid.get(guid, ())):
                self.paid[guid] = sorted(by_car[base_car(car["folder"])])
                changed = True
        if changed:
            self.db.set_meta_json("workshop_paid", self.paid)

    def _clear_fitted_orders(self) -> None:
        left = {}
        for guid, keys in self.orders.items():
            fitted = {p["key"] for p in self.cars[guid]["parts"]} if guid in self.cars else set()
            keys = [k for k in keys if k not in fitted]
            if keys:
                left[guid] = keys
        if left != self.orders:
            self.orders = left
            self.db.set_meta_json("workshop_orders", self.orders)

    def _send(self) -> None:
        """Hand the builds and the ordered parts to the app in the game's paint shop."""
        out = []
        for guid, keys in self.orders.items():
            if guid in self.cars:
                rims = [k for k in keys if k.endswith(".compatiblerim")]
                name = self.names.get(guid)
                out.append(
                    {"name": f"Ordered parts{f' for {name}' if name else ''}", "car": self.cars[guid]["folder"], "add": True,
                     "parts": [k for k in keys if k not in rims], "rim": rims[-1] if rims else "", "design": ""}
                )
        for build in self.builds:
            wheels = next((p for p in build["parts"] if p["group"] == "wheels"), {})
            out.append(
                {"name": build["name"], "car": build["folder"], "rim": wheels.get("key", ""), "design": wheels.get("design", ""),
                 "parts": [p["key"] for p in build["parts"] if p["group"] not in ("wheels", "paint")]}
            )
        cars = [
            {"car": car["folder"], "id": car["page_id"], "name": self.shown_name(car)} for car in self.cars.values()
        ] if self.names_in_game() else []
        if (out, cars) != self._sent and send_builds(out, cars):
            self._sent = (out, cars)

    # --- Bills ---
    @staticmethod
    def price(part: dict[str, Any], tier: str, discount: float = 0.0) -> float:
        base = GROUP_PRICE[part["group"]] if part["group"] in ("wheels", "paint") else part_group(part["key"], part["slot"])[1]
        return float(round(base * TIER_PRICE_MULT.get(tier, 1.0) * (1.0 - discount) / 10.0) * 10)

    @staticmethod
    def discount(garage: str | None, car: dict[str, Any], group: str) -> float:
        for name, spec in SPECIALISTS.items():
            if garage and name in garage:
                good = (
                    group in spec.get("groups", ())
                    or (spec.get("make") and car["model"].startswith(spec["make"]))
                    or (spec.get("before") and (car["year"] or 9999) < spec["before"])
                )
                return SPECIALIST_DISCOUNT if good else 0.0
        return 0.0

    @staticmethod
    def specialty(garage: str | None) -> str:
        return next((s["text"] for name, s in SPECIALISTS.items() if garage and name in garage), "")

    def _shelf(self, car: dict[str, Any], garage: str | None) -> list[dict[str, Any]]:
        """Everything this car can take, from the list the in-game app read in the paint shop."""
        paid = set(self.paid.get(car["guid"], ()))
        fitted = {p["key"] for p in car["parts"]}
        waiting = set(self.orders.get(car["guid"], ()))
        own = _own_words(car["folder"])
        shelf = []
        for key, description, kind, _type, _oem, _on in self._of_car(self.lists, car) or ():
            group = "wheels" if kind == "rim" else part_group(key)[0]
            part = {"key": key, "slot": 0, "group": group}
            label = _rim_label(key) if kind == "rim" else _words(PureWindowsPath(key).stem, own) or description or "Part"
            state = "fitted" if key in fitted else "ordered" if key in waiting else "owned" if key in paid else "new"
            off = self.discount(garage, car, group)
            shelf.append({**part, "label": label, "state": state, "deal": off > 0.0, "price": self.price(part, car["tier"], off)})
        order = list(GROUP_LABEL)
        return sorted(shelf, key=lambda p: (order.index(p["group"]), p["label"]))

    def quote(self, guid: str, key: str, garage: str | None) -> dict[str, Any]:
        for part in self._shelf(self.get_car(guid), garage):
            if part["key"] == key:
                if part["state"] in ("fitted", "ordered"):
                    raise ValueError("You already have that part.")
                return {**part, "price": 0.0 if part["state"] == "owned" else part["price"]}
        raise ValueError("This car can't take that part.")

    def order(self, guid: str, key: str) -> None:
        self.paid[guid] = sorted({*self.paid.get(guid, ()), key})
        self.orders[guid] = [*self.orders.get(guid, ()), key]
        self.db.set_meta_json("workshop_paid", self.paid)
        self._share_paid()
        self.db.set_meta_json("workshop_orders", self.orders)
        self._send()

    def unpaid(self, car: dict[str, Any]) -> list[dict[str, Any]]:
        paid = set(self.paid.get(car["guid"], ()))
        return [p for p in car["parts"] if p["key"] not in paid]

    def bill(self, car: dict[str, Any]) -> float:
        return sum(self.price(p, car["tier"]) for p in self.unpaid(car))

    def unpaid_for(self, catalog_id: str | None) -> float:
        """What is owed on this car model. A part on two saved copies is bought once."""
        owed = {}
        for car in self.cars.values():
            if catalog_id and car["catalog_id"] == catalog_id:
                owed |= {p["key"]: self.price(p, car["tier"]) for p in self.unpaid(car)}
        return sum(owed.values())

    def get_car(self, guid: str) -> dict[str, Any]:
        car = self.cars.get(str(guid))
        if car is None:
            raise ValueError("That car is no longer saved in ACE.")
        return car

    def mark_paid(self, guid: str) -> None:
        car = self.get_car(guid)
        self.paid[guid] = sorted({*self.paid.get(guid, ()), *(p["key"] for p in car["parts"])})
        self.db.set_meta_json("workshop_paid", self.paid)
        self._share_paid()

    def accept_fitted(self, catalog_id: str | None = None) -> None:
        """What is fitted now counts as paid: on every car, or on one model the player just bought."""
        for guid, car in self.cars.items():
            if catalog_id is None or car["catalog_id"] == catalog_id:
                self.mark_paid(guid)

    # --- Names & builds ---
    @staticmethod
    def _clean_name(name: Any) -> str:
        return re.sub(r"\s+", " ", str(name or "")).strip()[:MAX_NAME]

    def rename_car(self, guid: str, name: str) -> None:
        self.get_car(guid)
        clean = self._clean_name(name)
        if clean:
            self.names[guid] = clean
        else:
            self.names.pop(guid, None)
        self.db.set_meta_json("workshop_names", self.names)
        self._send()

    def shown_name(self, car: dict[str, Any]) -> str:
        """For the game's car lists: the newest build that is on the car now, or the car's own name."""
        now = {p["key"] for p in car["parts"]}
        fitted = (b["name"] for b in self.builds if b["guid"] == car["guid"] and {p["key"] for p in b["parts"]} == now)
        return next(fitted, self.names.get(car["guid"], ""))

    def save_build(self, guid: str, name: str) -> dict[str, Any]:
        """Keep the car as it is now under a name. The same name on the same car is replaced."""
        car = self.get_car(guid)
        clean = self._clean_name(name)
        if not clean:
            raise ValueError("Give the build a name first.")
        same = [b for b in self.builds if b["guid"] == guid and b["name"].lower() == clean.lower()]
        if not same and len(self.builds) >= MAX_BUILDS:
            raise ValueError(f"You already have {MAX_BUILDS} builds. Delete one first.")
        build = {
            "id": uuid.uuid4().hex[:10],
            "name": clean,
            "guid": guid,
            "model": car["model"],
            "folder": car["folder"],
            "parts": car["parts"],
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "data": base64.b64encode(car["data"]).decode("ascii"),
        }
        self.builds = [build, *(b for b in self.builds if b not in same)]
        self.db.set_meta_json("workshop_builds", self.builds)
        self._send()
        return build

    def delete_build(self, build_id: str) -> None:
        self.builds = [b for b in self.builds if b["id"] != build_id]
        self.db.set_meta_json("workshop_builds", self.builds)
        self._send()

    def reset_bills(self) -> None:
        """Career reset: names and builds belong to ACE's cars, so they stay."""
        self.paid = {g: [p["key"] for p in c["parts"]] for g, c in self.cars.items()}
        self.orders = {}
        self.db.set_meta_json("workshop_paid", self.paid)
        self.db.set_meta_json("workshop_orders", self.orders)
        self._share_paid()
        self._send()

    # --- What the phone sees ---
    def _build_view(self, build: dict[str, Any], car: dict[str, Any]) -> dict[str, Any]:
        now = {p["key"] for p in car["parts"]}
        then = {p["key"] for p in build["parts"]}
        return {
            "id": build["id"],
            "name": build["name"],
            "count": len(build["parts"]),
            "fitted": now == then,
            "fit": [p["label"] for p in build["parts"] if p["key"] not in now],
            "remove": [p["label"] for p in car["parts"] if p["key"] not in then and p["group"] not in ("wheels", "paint")],
        }

    def get_snapshot(self, owned_catalog_ids: set[str], billing: bool, garage: str | None) -> dict[str, Any]:
        cars = []
        for car in sorted(self.cars.values(), key=lambda c: -c["saved_at"]):
            mine = car["catalog_id"] in owned_catalog_ids
            unpaid = {p["key"] for p in self.unpaid(car)} if billing and mine else set()
            cars.append(
                {
                    "guid": car["guid"],
                    "name": self.names.get(car["guid"], ""),
                    "model": car["model"],
                    "folder": base_car(car["folder"]),  # for its picture
                    "catalog_id": car["catalog_id"],
                    "owned": mine,
                    "bill": self.bill(car) if unpaid else 0.0,
                    "parts": [
                        {
                            "label": p["label"],
                            "slot": p["slot_label"],
                            "group": GROUP_LABEL[p["group"]],
                            "hex": p.get("hex"),
                            "price": self.price(p, car["tier"]) if p["key"] in unpaid else 0.0,
                        }
                        for p in car["parts"]
                    ],
                    "power": self._of_car(self.power, car),
                    "shelf": self._shelf(car, garage) if mine else [],
                    "builds": [self._build_view(b, car) for b in self.builds if b["guid"] == car["guid"]],
                }
            )
        return {"found": self.profiles.is_dir(), "specialty": self.specialty(garage), "cars": cars}
