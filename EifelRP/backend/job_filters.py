"""
EifelRP — Filters for jobs
==========================
What the player looks for on the Courier, Rides and NurbTaxi boards, and how to sort it.

A board only has a few offers, so a filter does two things:
- It marks and sorts what is there (`arrange`). Nothing disappears: jobs that match come first.
- The next jobs that are made are looked for with it in mind (`wish`). When new jobs are made, and
  how many, stays as it is: rides and NurbTaxi keep their waiting time, a courier board keeps four
  jobs that fit the car and at most two with a requirement.

The least pay only sorts, it is never a wish: rolling for the best pay would be free money.
Without a filter `wish` is None and `arrange` returns the offers as they are.
"""

from __future__ import annotations

from typing import Any, Callable

from backend.cargo import car_space, cargo_spec
from backend.contracts import CARGO_BY_DEST_CATEGORY, RIDE_STYLES, RING_TAXI_STYLES, _classify_tier, _round10
from backend.job_extras import KINDS, MAX_NEED_JOBS, NEED_NAME, NO_KIND

SECTIONS = ("courier", "rides", "taxi")
META_KEY = "job_filters"

# A few plain groups for the loads in cargo_items.LOADS.
CARGO_GROUPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "parts": ("Parts & tools", (
        "Carbon Brake Pad Set", "Telemetry Wiring Harness", "Forged Center-Lock Nuts", "Öhlins Damper Valve Kit", "Front Splitter Brackets",
        "Titanium Lug Bolt Case", "Set of Four Slicks", "Crated Gearbox", "Workshop Compressor", "Mechanic's Tools",
    )),
    "fluids": ("Fluids", (
        "Race Brake Fluid Crate", "10W-60 Motorsport Oil Case", "Octane Additive Drums", "Brake Cleaner Bulk Carton", "Pallet of Washer Fluid",
    )),
    "food": ("Food", ("Hot Paddock Espresso Crate", "Race-Team Catering Boxes", "Artisan Bakery Delivery", "Team Dinner for Forty")),
    "devices": ("Electronics", (
        "Digital Tyre Gauge Kit", "Station Relay & Fuse Pack", "Marshal Radio Batteries", "Timing Transponder Case", "Trackside Press Lens Box",
        "Marshal Post Generator",
    )),
    "event": ("Event gear", (
        "VIP Hospitality Passes", "Driver Suit Garment Bag", "Signed Team Merch Parcel", "Touristenfahrten Wristbands", "Folding Pit Lounge",
        "Grandstand Banner Rolls", "Village Band Drum Kit",
    )),
    "parcels": ("Parcels & papers", (
        "Steward Briefing Folder", "Urgent Courier Satchel", "Sealed Motorsport Parcel", "Spare Key & Logbook Drop", "Priority Eifel Dispatch",
        "Box of Workshop Manuals", "Unmarked Envelope", "Unmarked Package", "Unmarked Crate",
    )),
}
GROUP_OF = {title: key for key, (_, titles) in CARGO_GROUPS.items() for title in titles}

SIZE_L = (20.0, 80.0)  # small below the first, large from the second
LOAD_GROUPS = ("cargo", "size", "weight")
PAY = {"courier": (500, 1000, 1500, 2500), "rides": (500, 1000, 1500, 2500), "taxi": (2000, 2500, 3000, 4000)}
EXPRESS_JOBS = 2  # on a board when only express is looked for

SORTS = {
    "courier": {"": "As usual", "pay": "Pay", "rate": "", "trip": "Shortest trip", "near": "Nearest pickup"},
    "rides": {"": "As usual", "pay": "Pay", "rate": "", "trip": "Shortest trip", "near": "Nearest pickup"},
    "taxi": {"": "As usual", "pay": "Pay"},  # the same lap from the same place for everyone
}


class Wish:
    """What to look for when offers are made. Every test is true for what wasn't asked."""

    def __init__(self, want: dict[str, set[str]], away_m: float | None, load_ok: Callable[[dict[str, Any]], bool], cargo: Any) -> None:
        self.want, self.away_m, self.load_ok, self.cargo = want, away_m, load_ok, cargo
        self.needs = set(NEED_NAME) if "any" in want.get("need", ()) else want.get("need", set()) - {"none"}
        self.no_needs = want.get("need") == {"none"}
        self.fits = "fits" in want
        time = want.get("time", set())
        self.express = EXPRESS_JOBS if time == {"express"} else 0 if time == {"relaxed"} else 1
        self.styles = want.get("style", set())
        self._dest: dict[str, int] = {}

    def suits_need(self, load: dict[str, Any]) -> bool:
        """Can this load have one of the requirements that are looked for?"""
        kinds = KINDS.get(str(load.get("cargo")), NO_KIND).suits
        return not self.needs or bool(self.needs & {"scratch", "discreet"}) or bool(self.needs & set(kinds))

    def loads(self, n: int) -> tuple[Callable[[dict[str, Any]], bool], ...]:
        """For the n-th job on the board: the best kind of load first."""
        return (lambda load: self.load_ok(load) and self.suits_need(load), self.load_ok) if n < MAX_NEED_JOBS else (self.load_ok,)

    def dest_rank(self, category: str) -> int:
        """0: something that goes there is all we want, 1: some of it, 2: nothing."""
        if self.cargo is None or not self.cargo.space_on:
            return 0
        if category not in self._dest:
            loads = self.cargo._loads(category, True)
            self._dest[category] = next((i for i, good in enumerate(self.loads(0)) if any(good(load) for load in loads)), 2)
        return self._dest[category]

    def trip_rank(self, dest_category: str, road_m: float, approach_m: float, has_car: bool, person: bool = False) -> int:
        """How far a trip is from what is looked for. 0 is right."""
        rank = 0 if person else self.dest_rank(dest_category)
        if self.want.get("trip") and _classify_tier(road_m) not in self.want["trip"]:
            rank += 3
        if self.away_m is not None and has_car and approach_m > self.away_m:
            rank += 3
        return rank


class JobFilters:
    def __init__(self, db: Any, cargo: Any, extras: Any = None, special: Any = None) -> None:
        self.db, self.cargo, self.extras, self.special = db, cargo, extras, special
        self.jobs: Any = None
        saved = db.get_meta_json(META_KEY)
        self.saved = {s: self._known(s, saved.get(s) if isinstance(saved, dict) else None) for s in SECTIONS}

    def attach(self, jobs: Any) -> None:
        self.jobs = jobs
        jobs.filters = self

    # --- What can be chosen ---
    @property
    def metric(self) -> bool:
        return self.db.get_overlay_config().get("units") == "metric"

    def _away_m(self, choice: str) -> float:
        return float(choice) * (1000.0 if self.metric else 1609.344)

    def _kg(self) -> tuple[float, float]:
        return (10.0, 25.0) if self.metric else (20 / 2.204622622, 50 / 2.204622622)

    def groups(self, section: str) -> list[dict[str, Any]]:
        """The rows of chips: {"key", "label", "one" (only one at a time), "choices": [{"id", "label"}]}."""
        metric = self.metric
        km, kg = "km" if metric else "mi", "kg" if metric else "lb"
        short, long = ("2.6", "5.8") if metric else ("1.6", "3.6")
        low, high = (10, 25) if metric else (20, 50)

        def row(key: str, label: str, choices: list[tuple[str, str]], one: bool = False) -> dict[str, Any]:
            return {"key": key, "label": label, "one": one, "choices": [{"id": i, "label": text} for i, text in choices]}

        trip = row("trip", "Trip", [("short", f"Under {short} {km}"), ("mid", f"{short} to {long} {km}"), ("long", f"Over {long} {km}")])
        away = row("away", "Pickup within", [(n, f"{n} {km}") for n in ("1", "2", "4")], True)
        pay = row("pay", "Pays at least", [(str(n), f"€{n:,}") for n in PAY[section]], True)
        if section == "rides":
            return [row("style", "Guest", [(k, v["label"]) for k, v in RIDE_STYLES.items()]), trip, away, pay]
        if section == "taxi":
            return [
                row("style", "Guest", [(k, v["label"]) for k, v in RING_TAXI_STYLES.items()]),
                row("time", "Target time", [("timed", "With a target time"), ("relaxed", "Without")], True), pay,
            ]
        out = [trip, away, row("cargo", "Cargo", [(k, label) for k, (label, _) in CARGO_GROUPS.items()])]
        if self.cargo.space_on:
            out += [
                row("size", "Size", [("small", "Small"), ("medium", "Medium"), ("large", "Large")]),
                row("weight", "Weight", [("light", f"Under {low} {kg}"), ("medium", f"{low} to {high} {kg}"), ("heavy", f"Over {high} {kg}")]),
                row("fits", "Room", [("fits", "Fits this car")], True),
            ]
        out.append(pay)
        if self.extras is not None and self.extras.on:
            out.append(row("need", "Requirement", [("any", "Has one"), ("none", "None"), *NEED_NAME.items()]))
        out.append(row("time", "Time", [("express", "Express"), ("relaxed", "Not express")], True))
        types = [("normal", "Normal")]
        if self.special is not None and self.special.delivery_on:
            types.append(("delivery", "Car delivery"))
        if self.special is not None and self.special.night_on:
            types.append(("unmarked", "Unmarked"))
        return [*out, row("type", "Kind of job", types)] if len(types) > 1 else out

    def _known(self, section: str, want: Any) -> dict[str, Any]:
        """A saved or sent choice without anything this version doesn't know."""
        want = want if isinstance(want, dict) else {}
        chosen = want.get("set") if isinstance(want.get("set"), dict) else {}
        sort = str(want.get("sort") or "")
        clean = {}
        for key, ids in chosen.items():
            ids = [str(i) for i in ids] if isinstance(ids, list) else []
            if ids:
                clean[str(key)] = ids
        return {"set": clean, "sort": sort if sort in SORTS[section] else ""}

    def choose(self, section: str, want: Any) -> bool:
        """Saves what the player looks for. Returns whether new jobs would be looked for in another way."""
        if section not in SECTIONS:
            raise ValueError("There is no such list of jobs.")
        before, known = self._steers(section), self._known(section, want)
        rows = {g["key"]: g for g in self.groups(section)}
        known["set"] = {
            key: [c["id"] for c in rows[key]["choices"] if c["id"] in ids][: 1 if rows[key]["one"] else None]
            for key, ids in known["set"].items() if key in rows
        }
        known["set"] = {key: ids for key, ids in known["set"].items() if ids}
        self.saved[section] = known
        self.db.set_meta_json(META_KEY, self.saved)
        after = self._steers(section)
        return bool(after) and after != before

    def active(self, section: str) -> dict[str, set[str]]:
        """What counts now. A choice that isn't on offer, because its switch is off, waits."""
        rows = {g["key"]: {c["id"] for c in g["choices"]} for g in self.groups(section)}
        found = {key: set(ids) & rows.get(key, set()) for key, ids in self.saved[section]["set"].items()}
        return {key: ids for key, ids in found.items() if ids and ids != rows[key] or key == "fits" and ids}

    def _steers(self, section: str) -> dict[str, set[str]]:
        return {k: v for k, v in self.active(section).items() if k not in ("pay", "type")}

    def wish(self, section: str) -> Wish | None:
        want = self._steers(section)
        if not want:
            return None
        if section == "taxi" and "time" in want:
            timed = {k for k, v in RING_TAXI_STYLES.items() if bool(v["target_sec"]) == ("timed" in want["time"])}
            want["style"] = want.get("style", timed) & timed
        away = self._away_m(min(want["away"])) if "away" in want else None
        return Wish(want, away, lambda load: self._load_ok(load, want), self.cargo if section == "courier" else None)

    # --- What an offer is ---
    def _load_ok(self, load: dict[str, Any], want: dict[str, set[str]]) -> bool:
        if not any(key in want for key in LOAD_GROUPS):
            return True
        pieces, liters, kg, *_ = cargo_spec(load)
        light, heavy = self._kg()
        size = "small" if pieces * liters < SIZE_L[0] else "medium" if pieces * liters < SIZE_L[1] else "large"
        weight = "light" if pieces * kg < light else "medium" if pieces * kg < heavy else "heavy"
        found = {"cargo": GROUP_OF.get(str(load.get("cargo"))), "size": size, "weight": weight}
        return all(found[key] in want[key] for key in LOAD_GROUPS if key in want)

    def _pay(self, offer: dict[str, Any]) -> float:
        """The big number on its card."""
        base = float(offer["base_eur"])
        if offer.get("car_delivery"):
            return base
        base = _round10(base * float(self.cargo.garage.latest_current.get("payout_mult") or 1.0))
        return base + (sum(e["eur"] for e in self.extras.priced(offer, base)) if self.extras is not None else 0.0)

    def matches(self, section: str, offer: dict[str, Any], want: dict[str, set[str]]) -> bool:
        delivery = bool(offer.get("car_delivery"))
        if "trip" in want and _classify_tier(float(offer["distance_m"])) not in want["trip"]:
            return False
        if "away" in want and offer.get("has_approach") and offer["approach_km"] * 1000.0 > self._away_m(min(want["away"])):
            return False
        if "pay" in want and self._pay(offer) < float(min(want["pay"])):
            return False
        if "style" in want and offer.get("ride_style") not in want["style"]:
            return False
        if "time" in want and bool(offer.get("target_sec")) != bool(want["time"] & {"express", "timed"}):
            return False
        if section != "courier":
            return True
        if any(key in want for key in LOAD_GROUPS) and (delivery or not self._load_ok(offer, want)):
            return False
        if "fits" in want and self.cargo.block_reason(offer):
            return False
        if "need" in want:
            needs = {e["kind"] for e in self.extras.terms(offer) if e["need"]}
            if not (needs & want["need"] or ("any" if needs else "none") in want["need"]):
                return False
        return "type" not in want or ("delivery" if delivery else "unmarked" if offer.get("unmarked") else "normal") in want["type"]

    # --- What the phone sees ---
    def arrange(self, section: str, offers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The offers in the order to show. With a filter on, each one says if it is a match."""
        want, sort = self.active(section), self.saved[section]["sort"]
        if not want and not sort:
            return offers
        if want:
            offers = [{**o, "match": self.matches(section, o, want)} for o in offers]

        def order(offer: dict[str, Any]) -> tuple[bool, bool, float]:
            value = {
                "pay": lambda: -self._pay(offer),
                "rate": lambda: -self._pay(offer) / max(0.1, float(offer["distance_km"])),
                "trip": lambda: float(offer["distance_m"]),
                "near": lambda: float(offer.get("approach_km") or 0.0),
            }.get(sort, lambda: 0.0)()
            return want != {} and not offer["match"], section == "courier" and bool(self.cargo.block_reason(offer)), value

        return sorted(offers, key=order)

    def snapshot(self, section: str, offers: list[dict[str, Any]]) -> dict[str, Any]:
        """The state of one filter, for offers that went through `arrange`."""
        want = self.active(section)
        sorts = {**SORTS[section]}
        if "rate" in sorts:
            sorts["rate"] = "Pay per km" if self.metric else "Pay per mile"
        hits = [o for o in offers if o.get("match")]
        out = {
            "groups": self.groups(section), "set": {k: sorted(v) for k, v in want.items()}, "sort": self.saved[section]["sort"],
            "sorts": [{"id": k, "label": v} for k, v in sorts.items()], "count": len(want), "matches": len(hits), "why": "",
        }
        if want and not any(section != "courier" or not self.cargo.block_reason(o) for o in hits):
            out["why"] = self._why(section, offers, want, bool(hits))
        return out

    def _why(self, section: str, offers: list[dict[str, Any]], want: dict[str, set[str]], too_big: bool) -> str:
        """Why nothing on the board is what the player looks for, and what helps."""
        if section == "courier":
            types = want.get("type", set())
            if types == {"unmarked"} and not self.special.night_rate:
                return "Unmarked packages only come at night in the game, from 22:00 to 06:00."
            if types and "normal" not in types and not any(o.get("car_delivery") or o.get("unmarked") for o in offers):
                return "There is no job of that kind now."
            if self.cargo.space_on and (any(key in want for key in LOAD_GROUPS) or too_big):
                fitting = [load for cat in CARGO_BY_DEST_CATEGORY for load in self.cargo._loads(cat, True)]
                if not any(self._load_ok(load, want) for load in fitting):
                    bigger = [load for cat in CARGO_BY_DEST_CATEGORY for load in self.cargo._loads(cat, False)]
                    if not any(self._load_ok(load, want) for load in bigger):
                        return "There is no such cargo. Try fewer filters."
                    labels = {g["key"]: {c["id"]: c["label"].lower() for c in g["choices"]} for g in self.groups(section)}
                    if set(want) & set(LOAD_GROUPS) == {"size"}:
                        return f"Your car can't take {' or '.join(labels['size'][i] for i in ('medium', 'large') if i in want['size'])} loads."
                    return "Your car can't take loads like that."
            if want.get("need") == {"trunk"} and not any(z in car_space(self.cargo.car_id()) for z in ("trunk", "front")):
                return "This car has no trunk."
            if want.get("need") == {"discreet"} and not self.extras.cameras_on:
                return "Speed cameras are switched off, so no job asks for that."
        if "pay" in want and offers and max(self._pay(o) for o in offers) < float(min(want["pay"])):
            return f"The best one here pays €{max(self._pay(o) for o in offers):,.0f}."
        if section == "courier":
            return "Press New to look again."
        return "The next new ones are picked with your filter."
