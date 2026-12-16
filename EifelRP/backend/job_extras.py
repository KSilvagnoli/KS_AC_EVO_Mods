"""
EifelRP — Job extras: what a courier job pays on top, and the requirements some jobs have
==========================================================================================
Every extra is a share of the job's base pay. Extras add up with each other, they never
multiply, and together they stop at `CAP_PCT`. The car's pay boost counts for them the way it
does for the base. Clean, streak, express and night bonuses are still worked out on the plain
base, and `base_eur` in the save is still the plain base.

- Load: by volume or by weight, whichever asks more. Pocket-sized is 0. Needs Cargo Space.
- Kind: for delicate or valuable things. The one table for it is `KINDS`.
- Road: for a bendy route, from the road map. The map has no heights, so hills don't count.
- Requirements: about one job in four has one, a rare one has two. `KINDS` says which loads can
  have which. A missed one loses its own extra and nothing else.

An offer carries what was rolled for it in `deal`. What that is worth for the current car and
load is worked out when it is shown, and written to the job as `extra_pay` when it is accepted.
From then on it is a promise: switching anything off doesn't change it. Jobs and offers without
these fields pay what they always did. Unmarked parcels and car deliveries have their own pay.
"""

from __future__ import annotations

import math
import random
from typing import Any, Iterable, NamedTuple

from backend.cargo import ZONES, car_space, cargo_spec, pieces_in
from backend.contracts import _extract_horiz_g, _round10, STOP_MIN_RADIUS_M
from backend.night_work import fair_limit_sec

CAP_PCT = 150


class Kind(NamedTuple):
    pct: int = 0
    word: str = ""  # on the card, next to the percentage
    suits: tuple[str, ...] = ()  # requirements that only make sense for some loads


# One row for each load in cargo_items.LOADS.
KINDS: dict[str, Kind] = {
    "Carbon Brake Pad Set": Kind(10, "Valuable"),
    "Telemetry Wiring Harness": Kind(15, "Delicate", ("fragile",)),
    "Forged Center-Lock Nuts": Kind(),
    "Öhlins Damper Valve Kit": Kind(15, "Valuable"),
    "Race Brake Fluid Crate": Kind(suits=("trunk",)),
    "Front Splitter Brackets": Kind(),
    "Titanium Lug Bolt Case": Kind(10, "Valuable"),
    "Hot Paddock Espresso Crate": Kind(10, "Food", ("hot",)),
    "VIP Hospitality Passes": Kind(10, "Valuable", ("tidy",)),
    "Race-Team Catering Boxes": Kind(10, "Food", ("hot", "tidy")),
    "Driver Suit Garment Bag": Kind(10, "Valuable", ("tidy",)),
    "Artisan Bakery Delivery": Kind(15, "Food", ("hot", "fragile")),
    "Signed Team Merch Parcel": Kind(15, "Valuable", ("tidy",)),
    "10W-60 Motorsport Oil Case": Kind(suits=("trunk",)),
    "Octane Additive Drums": Kind(suits=("trunk",)),
    "Digital Tyre Gauge Kit": Kind(15, "Delicate", ("fragile",)),
    "Station Relay & Fuse Pack": Kind(),
    "Brake Cleaner Bulk Carton": Kind(suits=("trunk",)),
    "Marshal Radio Batteries": Kind(suits=("trunk",)),
    "Timing Transponder Case": Kind(20, "Delicate", ("fragile",)),
    "Trackside Press Lens Box": Kind(20, "Delicate", ("fragile",)),
    "Touristenfahrten Wristbands": Kind(),
    "Steward Briefing Folder": Kind(suits=("tidy",)),
    "Urgent Courier Satchel": Kind(),
    "Sealed Motorsport Parcel": Kind(),
    "Spare Key & Logbook Drop": Kind(10, "Valuable"),
    "Priority Eifel Dispatch": Kind(10, "Valuable", ("tidy",)),
    "Set of Four Slicks": Kind(),
    "Crated Gearbox": Kind(15, "Valuable"),
    "Team Dinner for Forty": Kind(10, "Food", ("hot", "tidy")),
    "Folding Pit Lounge": Kind(),
    "Workshop Compressor": Kind(),
    "Pallet of Washer Fluid": Kind(suits=("trunk",)),
    "Grandstand Banner Rolls": Kind(),
    "Marshal Post Generator": Kind(suits=("trunk",)),
    "Village Band Drum Kit": Kind(20, "Delicate", ("fragile",)),
    "Box of Workshop Manuals": Kind(),
    "Mechanic's Tools": Kind(),
    "Unmarked Envelope": Kind(),
    "Unmarked Package": Kind(),
    "Unmarked Crate": Kind(),
}
NO_KIND = Kind()

# (liters or kg of the whole load, percent), straight lines between the points
BY_LITERS = ((10.0, 0.0), (75.0, 10.0), (270.0, 30.0), (520.0, 50.0))
BY_KG = ((3.0, 0.0), (12.0, 5.0), (63.0, 25.0), (168.0, 50.0))

# Degrees of bends per km of road, and what they add. Of the trips between the game's own places
# half have more than 283, a tenth more than 392. Short trips are all junctions, so they don't count.
BENDS = ((400.0, 15), (340.0, 10), (290.0, 5))
BENDS_FROM_M = 1500.0
BENDS_STEP_M = 40.0

# --- Requirements ---
NEED_CHANCE = 0.30  # for each job; with MAX_NEED_JOBS about one in four has one
SECOND_CHANCE = 0.12  # of the jobs that have one
MAX_NEED_JOBS = 2  # on a board, so that two of the four jobs that fit never have one
NEED_PCT = {  # from, to
    "fragile": (35, 50), "scratch": (25, 40), "discreet": (20, 35), "hot": (30, 50), "tidy": (20, 30), "trunk": (20, 30),
}
NEED_NAME = {
    "fragile": "Fragile", "scratch": "Not a Scratch", "discreet": "Discreet", "hot": "Serve Hot", "tidy": "Tidy Car", "trunk": "Trunk Only",
}
# A load that suits a requirement gets that one more often than the ones for any load.
SUITS_WEIGHT = 3
MAX_G = 0.85  # sideways and braking. Brisk driving on the road stays under it, a slide or a full stop doesn't
G_HOLD_SEC = 0.5  # it has to last this long, so a curb or a bump is over before it counts
SCRATCH_POINTS = 1.0  # the game's damage points; a light touch on a barrier is more
TIDY_POINTS = 10.0
TRUNK_MAX_KMH = 10.0  # until then the load can still be moved after the pickup
CAMERA_M = 20.0  # beside the road


def _between(points: tuple[tuple[float, float], ...], value: float) -> float:
    if value <= points[0][0]:
        return points[0][1]
    for (a, low), (b, high) in zip(points, points[1:]):
        if value <= b:
            return low + (high - low) * (value - a) / (b - a)
    return points[-1][1]


def load_extra(job: dict[str, Any]) -> tuple[int, str]:
    """(percent in steps of 5, word) for the size and the weight of a load."""
    pieces, liters, kg, *_ = cargo_spec(job)
    big, heavy = _between(BY_LITERS, pieces * liters), _between(BY_KG, pieces * kg)
    pct = int(5 * math.floor(max(big, heavy) / 5.0 + 0.5))
    return pct, "Load" if pct <= 5 else "Heavy" if heavy >= big else "Bulky"


def bends_per_km(points: list[list[float]]) -> float:
    """How much the road turns, in degrees per km, measured every 40 m so drawing detail doesn't count."""
    marks, due = [tuple(points[0])] if points else [], BENDS_STEP_M
    length = 0.0
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        step = math.hypot(bx - ax, bz - az)
        length += step
        while due <= step:
            marks.append((ax + (bx - ax) * due / step, az + (bz - az) * due / step))
            due += BENDS_STEP_M
        due -= step
    turned = 0.0
    for a, b, c in zip(marks, marks[1:], marks[2:]):
        before, after = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
        turned += abs((after - before + math.pi) % (2.0 * math.pi) - math.pi)
    return math.degrees(turned) / (length / 1000.0) if length else 0.0


def passes_camera(points: list[list[float]], pois: Iterable[dict[str, Any]]) -> bool:
    for poi in pois:
        if poi.get("category") != "blitzer" or not poi.get("speed_limit_kmh"):
            continue
        x, z, reach = float(poi["x"]), float(poi["z"]), float(poi.get("radius_m") or 30.0) + CAMERA_M
        for (ax, az), (bx, bz) in zip(points, points[1:]):
            dx, dz = bx - ax, bz - az
            t = max(0.0, min(1.0, ((x - ax) * dx + (z - az) * dz) / ((dx * dx + dz * dz) or 1.0)))
            if math.hypot(ax + dx * t - x, az + dz * t - z) <= reach:
                return True
    return False


def _clock(sec: float) -> str:
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


class JobExtras:
    def __init__(self, cargo: Any, economy: Any = None, rng: random.Random | None = None) -> None:
        self.cargo = cargo
        self.economy = economy  # knows if speed cameras are on
        self.rng = rng or random.Random()
        self.jobs: Any = None
        self._g: list[tuple[float, float]] = []  # (seconds on the way, g) of the last G_HOLD_SEC

    def attach(self, jobs: Any) -> None:
        self.jobs = jobs
        jobs.extras = self

    @property
    def on(self) -> bool:
        return bool(self.cargo.career.config["job_extras"])

    # --- Offers ---
    @property
    def cameras_on(self) -> bool:
        return self.economy is None or bool(self.economy._config.get("blitzer_enabled", True))

    def roll(
        self, offers: list[dict[str, Any]], routes: dict[str, tuple[dict[str, Any], float]], pois: list[dict[str, Any]], wish: Any = None
    ) -> None:
        """Adds `deal` to the fresh offers of one board. `routes`: offer id -> (route, meters). `wish`: job_filters.Wish."""
        if not self.on:
            return
        for offer in offers:
            route, road_m = routes[offer["id"]]
            points = route.get("points") or []
            bends = bends_per_km(points) if route.get("mode") == "road" and road_m >= BENDS_FROM_M else 0.0
            offer["deal"] = {
                "road": next((pct for least, pct in BENDS if bends >= least), 0),
                "limit_sec": fair_limit_sec(route, road_m, pois),
                "needs": [],
            }
            offer["deal"]["camera"] = route.get("mode") == "road" and passes_camera(points, pois)
        left = MAX_NEED_JOBS
        if wish is not None and wish.needs:
            for offer in sorted(offers, key=lambda o: bool(o.get("too_big"))):
                if left and self._add_need(offer, wish.needs):
                    left -= 1
        if wish is not None and wish.no_needs:
            left = 0
        for offer in self.rng.sample(offers, len(offers)):
            if left and not offer["deal"]["needs"] and self.rng.random() < NEED_CHANCE and self._add_need(offer):
                left -= 1
                if self.rng.random() < SECOND_CHANCE:
                    self._add_need(offer)

    def _add_need(self, offer: dict[str, Any], among: Iterable[str] = tuple(NEED_NAME)) -> bool:
        taken = {kind for kind, _ in offer["deal"]["needs"]}
        pool = [kind for kind in NEED_NAME if kind in among and kind not in taken and self._can_have(offer, kind)]
        if not pool:
            return False
        suits = KINDS.get(offer["cargo"], NO_KIND).suits
        kind = self.rng.choices(pool, [SUITS_WEIGHT if k in suits else 1 for k in pool])[0]
        low, high = NEED_PCT[kind]
        offer["deal"]["needs"].append([kind, self.rng.randrange(low, high + 1, 5)])
        return True

    def _can_have(self, offer: dict[str, Any], kind: str) -> bool:
        """Does this requirement make sense for this load, on this route and in the current car?"""
        if kind == "scratch":
            return True
        if kind == "discreet":
            return bool(offer["deal"].get("camera")) and self.cameras_on
        if kind not in KINDS.get(str(offer.get("cargo")), NO_KIND).suits:
            return False
        if kind == "hot":
            return not offer.get("target_sec")  # express has a time of its own
        if kind == "trunk":
            if not self.cargo.space_on:
                return False
            space, spec = car_space(self.cargo.car_id()), cargo_spec(offer)
            return sum(pieces_in(space, z, spec) for z in ("trunk", "front") if z in space) >= spec[0]
        return True

    def terms(self, offer: dict[str, Any]) -> list[dict[str, Any]]:
        """What this offer pays on top in the current car: [{"kind", "name", "pct", "need"}], within the cap."""
        deal = offer.get("deal")
        if not deal or not self.on:
            return []
        found: list[tuple[str, str, int, bool]] = []
        if self.cargo.space_on:
            pct, word = load_extra(offer)
            found.append(("load", word, pct, False))
        kind = KINDS.get(str(offer.get("cargo")), NO_KIND)
        found += [("type", kind.word, kind.pct, False), ("road", "Bendy Road", int(deal["road"]), False)]
        found += [(k, NEED_NAME[k], int(pct), True) for k, pct in deal["needs"] if self._can_have(offer, k)]
        out, left = [], CAP_PCT
        for key, name, pct, need in found:
            pct = min(pct, left)
            if pct > 0:
                out.append({"kind": key, "name": name, "pct": pct, "need": need})
                left -= pct
        return out

    def priced(self, offer: dict[str, Any], base_eur: float) -> list[dict[str, Any]]:
        """The terms with their money, for a base that has the car's pay boost in it."""
        out = [{**term, "eur": _round10(base_eur * term["pct"] / 100.0)} for term in self.terms(offer)]
        for term in out:
            if term["kind"] == "hot":
                term["limit_sec"] = offer["deal"]["limit_sec"]
        return out

    def view(self, offer: dict[str, Any], mult: float) -> dict[str, Any]:
        """The offer as the phone sees it: the money is what it would pay in the current car."""
        if "deal" not in offer:
            return offer
        out = {k: v for k, v in offer.items() if k != "deal"}
        extras = self.priced(offer, _round10(float(offer["base_eur"]) * mult))
        if extras:
            out["extra_pay"] = [{**e, "text": self._rule(e)} if e["need"] else e for e in extras]
        return out

    def mark(self, offer: dict[str, Any], base_eur: float) -> dict[str, Any]:
        """Added to a job when it is accepted."""
        extras = self.priced(offer, base_eur)
        return {"extra_pay": extras} if extras else {}

    # --- While driving ---
    @staticmethod
    def _rule(need: dict[str, Any]) -> str:
        return {
            "fragile": f"Drive gently: under {MAX_G:.2f} g in corners and when you brake.",
            "scratch": "No new damage on the way.",
            "discreet": "No speeding ticket on the way. There is a camera on this route.",
            "hot": f"Be there within {_clock(need.get('limit_sec') or 0)} after the pickup.",
            "tidy": f"At most {TIDY_POINTS:.0f} points of damage on your car at the pickup.",
            "trunk": "The load rides in the trunk, not in the cabin.",
        }[need["kind"]]

    def _outside_trunk(self, job: dict[str, Any]) -> str:
        """The first place in the cabin that has some of the load, '' when there is none."""
        if not self.cargo.space_on:
            return ""  # nothing can be moved then, so nothing is asked
        places = (self.cargo.placement(job) or {}).get("places") or []
        return next((ZONES[p["zone"]].lower() for p in places if p["zone"] not in ("trunk", "front")), "")

    def watch(self, job: dict[str, Any], telemetry: dict[str, Any], dist_m: float) -> list[dict[str, Any]]:
        """Once per frame with the load on board. Returns a notification for each requirement that was just missed."""
        car = telemetry.get("car") or {}
        speed, events = abs(float(car.get("speed_kmh") or 0.0)), []
        for need in job.get("extra_pay") or ():
            if not need["need"] or need.get("missed"):
                continue
            kind, why = need["kind"], ""
            if kind == "fragile":
                g = self._held_g(float(job.get("elapsed_sec") or 0.0), _extract_horiz_g(car) if speed > 3.0 else 0.0)
                need["peak"] = max(float(need.get("peak") or 0.0), round(g, 2))
                if g > MAX_G:
                    why = f"That was {g:.2f} g."
            elif kind == "scratch" and float(job.get("damage_taken") or 0.0) >= SCRATCH_POINTS:
                why = "The car got damaged."
            elif kind == "discreet" and int(job.get("tickets_hit") or 0) > 0:
                why = "You got a speeding ticket."
            elif kind == "hot" and float(job.get("elapsed_sec") or 0.0) > need["limit_sec"]:
                if dist_m > max(float(job["dropoff"].get("radius_m") or 0.0), STOP_MIN_RADIUS_M):
                    why = "The time is up."
            elif kind == "tidy" and not need.get("seen"):
                need["seen"] = True
                points = self._damage(car)
                if points > TIDY_POINTS:
                    why = f"Your car had {points:.0f} points of damage at the pickup."
            elif kind == "trunk" and speed > TRUNK_MAX_KMH:
                if where := self._outside_trunk(job):
                    why = f"You drove off with some of it here: {where}."
            if why:
                need["missed"] = True
                events.append({
                    "kind": "requirement_missed",
                    "job_type": "courier",
                    "title": f"{need['name']}: Missed",
                    "message": f"{why} Only its €{need['eur']:,.0f} is gone, the rest of the pay stays.",
                    "icon": "!",
                    "variant": "warn",
                })
        return events

    def _held_g(self, at: float, g: float) -> float:
        """The least g of the last half second: what the driving really held, without knocks."""
        if self._g and at < self._g[-1][0]:
            self._g.clear()  # another job
        self._g.append((at, g))
        while len(self._g) > 1 and at - self._g[1][0] >= G_HOLD_SEC:
            self._g.pop(0)
        return min(v for _, v in self._g) if at - self._g[0][0] >= G_HOLD_SEC else 0.0

    def picked_up(self, job: dict[str, Any], words: dict[str, str]) -> dict[str, str]:
        """The parts of the pickup notification that read differently."""
        if any(e["kind"] == "trunk" for e in job.get("extra_pay") or ()) and self._outside_trunk(job):
            return {**words, "message": "Trunk only: before you drive off, tap the trunk on the job's car drawing."}
        return words

    @staticmethod
    def _damage(car: dict[str, Any]) -> float:
        damage = car.get("car_damage") or [0.0]
        return max(0.0, float(damage[4] if len(damage) >= 5 else damage[0]))

    def live(self, job: dict[str, Any], telemetry: dict[str, Any]) -> dict[str, Any]:
        """Added to the live job status: every requirement, whether it still holds, and what to watch."""
        needs = [e for e in job.get("extra_pay") or () if e["need"]]
        if not needs:
            return {}
        on_way = job.get("stage") == "to_dropoff"
        out = []
        for need in needs:
            kind, state, text = need["kind"], "ok", self._rule(need)
            if need.get("missed"):
                state, text = "missed", "Missed. The rest of the pay stays."
            elif kind == "fragile" and on_way:
                text = f"Hardest so far {float(need.get('peak') or 0.0):.2f} g, the limit is {MAX_G:.2f} g."
            elif kind == "hot" and on_way:
                text = f"{_clock(max(0.0, need['limit_sec'] - float(job.get('elapsed_sec') or 0.0)))} left."
            elif kind == "tidy" and on_way:
                text = "Your car looked fine at the pickup."
            elif kind == "tidy" and (points := self._damage(telemetry.get("car") or {})) > TIDY_POINTS:
                state, text = "wait", f"{points:.0f} points of damage now, at most {TIDY_POINTS:.0f} at the pickup. Repair it first."
            elif kind == "trunk" and (where := self._outside_trunk(job)):
                state, text = "wait", f"Now here: {where}. Tap the trunk on the car drawing."
            out.append({"kind": kind, "name": need["name"], "pct": need["pct"], "eur": need["eur"], "state": state, "text": text})
        return {"needs": out}

    @staticmethod
    def settle(job: dict[str, Any]) -> tuple[float, list[str]]:
        """(money on top of the base, notes for the bank line) once the job is done."""
        extras = job.get("extra_pay") or []
        notes = [f"{e['name'].lower()} {'missed' if e.get('missed') else '+€%.0f' % e['eur']}" for e in extras]
        if extras:
            notes.insert(0, f"base €{float(job['base_eur']):.0f}")
        return sum(float(e["eur"]) for e in extras if not e.get("missed")), notes
