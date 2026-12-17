"""
EifelRP — Career consequences: license points, car wear & servicing, used car market
=====================================================================================
Read-only like the rest of EifelRP: everything here is worked out from live telemetry and
kept in the career save (`meta` rows, so older versions can still open the same file).

Each part has its own switch. Courier jobs are never blocked, so a suspended license, worn
tires or an empty account can always be driven out of.
"""

from __future__ import annotations

import math
import random
from typing import Any
import uuid

from backend.car_catalog import CAR_BY_ID, CAR_CATALOG, RESALE_RATIO
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.telemetry import is_eifel_free_roam

KM_PER_MI = 1.609344

# --- License ---
SUSPEND_AT_POINTS = 8
CLEAN_KM_PER_POINT = 15 * KM_PER_MI
SUSPENSION_KM = 25 * KM_PER_MI
POINTS_AFTER_SUSPENSION = 4
COURSE_EUR = 350.0
COURSE_POINTS = 2
COURSE_EVERY_KM = 50 * KM_PER_MI
SUSPENDED_COURSE_EUR = 1200.0

# --- Wear: km of easy driving that uses a part up, and what hard driving adds ---
PARTS: dict[str, dict[str, Any]] = {
    "oil": {"label": "Oil & filter", "life_km": 320.0, "price": 90.0},
    "tyres": {"label": "Tires", "life_km": 260.0, "price": 260.0},
    "brakes": {"label": "Brakes", "life_km": 400.0, "price": 180.0},
}
HIGH_RPM_FRAC = 0.85
HIGH_RPM_OIL_MULT = 2.5
TYRE_EASY_G = 0.45
TYRE_G_MULT = 2.5
BRAKE_PCT_PER_SEC = 0.08  # at full pedal and 100 km/h, falling with the square of speed
SERVICE_DUE_PCT = 25.0
WORN_OUT_PCT = 10.0
WORN_OUT_SURCHARGE = 1.6  # the part was run into the ground and took something with it
MOBILE_SURCHARGE = 1.4
SERVICE_TIER_MULT = {"starter": 1.0, "street": 1.5, "sport": 2.2, "super": 4.0, "gt": 7.0}
GARAGE_RADIUS_M = 45.0
PARKED_KMH = 3.0

# --- Used market ---
MARKET_SIZE = 4
MARKET_ROTATE_SEC = 45 * 60.0  # live driving time
FAULT_CHANCE = 0.4
FAULTS: dict[str, dict[str, Any]] = {
    "gearbox": {"name": "Worn gearbox synchros", "hint": "Second gear likes a slow hand.", "part": "oil", "frac": 0.10},
    "gasket": {"name": "Weeping head gasket", "hint": "Warms up nice and quickly.", "part": "oil", "frac": 0.14},
    "arm": {"name": "Bent rear suspension arm", "hint": "Tracks straight once you know how to hold it.", "part": "tyres", "frac": 0.08},
    "dampers": {"name": "Leaking dampers", "hint": "Very soft ride, like a sofa.", "part": "tyres", "frac": 0.07},
    "discs": {"name": "Warped brake discs", "hint": "The brake pedal has some character.", "part": "brakes", "frac": 0.06},
    "crash": {"name": "Badly repaired crash damage", "hint": "Fresh paint on the left side.", "part": "tyres", "frac": 0.16},
}
HONEST_LINES = (
    "Folder full of receipts.",
    "Garaged every winter.",
    "Second owner, sad to see it go.",
    "Never seen a track day.",
    "Selling because of a company car.",
    "Two keys and the original manual.",
    "Baby on the way, it has to go.",
    "Moving abroad at the end of the month.",
)
SELLERS = (
    "Jürgen from Adenau", "Sabine from Barweiler", "Autohaus Müllenbach", "Tobias from Meuspath",
    "Frau Krämer", "Ringwerk Motors", "Holger from Breidscheid", "Petra from Herschbroich",
    "Uncle Dieter", "Nico from Kelberg",
)
FAULT_WEAR_MULT = 2.5

DEFAULT_CONFIG = {"license": True, "servicing": True, "market": True, "parts_billing": True,
                  "cargo_space": True, "load_fuel": True, "car_pictures": True, "car_view": True,
                  "running_costs": True, "loans": True, "car_delivery": True, "night_work": True,
                  "real_weight": True, "visible_cargo": True, "cargo_key": True, "job_extras": True,
                  "car_sounds": True, "build_names": True, "time_trials": True, "rivals": True,
                  "company": True}
SAVE_EVERY_KM = 0.25


def _round10(value: float) -> float:
    return float(round(value / 10.0) * 10)


def _km_text(km: float) -> str:
    return f"{max(0.1, km):.1f} km"


class CareerEngine:
    def __init__(self, db: EifelDatabase, garage: GarageEngine, rng: random.Random | None = None) -> None:
        self.db = db
        self.garage = garage
        self.rng = rng or random.Random()
        self.config: dict[str, bool] = {**DEFAULT_CONFIG, **(db.get_meta_json("career_config") or {})}
        self.license: dict[str, Any] = db.get_meta_json("career_license") or self._new_license()
        self.cars: dict[str, dict[str, Any]] = db.get_meta_json("career_cars") or {}
        self.market: dict[str, Any] = db.get_meta_json("career_market") or {"listings": [], "left_sec": 0.0}
        self.workshop: Any = None  # set by the app; None when only the engine runs (tests)
        self.at_garage: str | None = None
        self.step_km = 0.0  # driven live since the last frame
        self._last_xyz: tuple[float, float] | None = None
        self._last_ts: float | None = None
        self._unsaved_km = 0.0
        garage.set_resale_hook(self.resale_value)

    # --- Saving ---
    def _save(self, *names: str) -> None:
        for name in names or ("license", "cars", "market"):
            self.db.set_meta_json(f"career_{name}", getattr(self, name))

    def set_config(self, updates: dict[str, Any]) -> None:
        for key in DEFAULT_CONFIG:
            if key in updates:
                self.config[key] = bool(updates[key])
        self._save("config")
        self.garage.refresh_owned()

    def reset_all(self) -> None:
        self.license = {"points": 0, "clean_km": 0.0, "suspended_km": 0.0, "course_km": 0.0}
        self.cars = {}
        self.market = {"listings": [], "left_sec": 0.0}
        self._save()

    # --- License ---
    def _new_license(self) -> dict[str, Any]:
        """First run on an existing career: keep its points, but never start out suspended."""
        points = int(self.db.get_wallet().get("points") or 0)
        return {"points": min(points, SUSPEND_AT_POINTS - 1), "clean_km": 0.0, "suspended_km": 0.0, "course_km": 0.0}

    @property
    def suspended(self) -> bool:
        return bool(self.config["license"]) and float(self.license["suspended_km"]) > 0.0

    def note_ticket(self, points: int) -> dict[str, Any] | None:
        """A real speed camera ticket: adds points and restarts the clean distance."""
        if not self.config["license"]:
            return None
        lic = self.license
        lic["clean_km"] = 0.0
        event = None
        if lic["suspended_km"] > 0.0:
            lic["suspended_km"] = SUSPENSION_KM
            event = {
                "kind": "license_restarted",
                "title": "Caught While Suspended",
                "message": f"Your suspension starts over: {_km_text(SUSPENSION_KM)} without a ticket.",
                "icon": "⚠",
                "variant": "blitzer",
            }
        else:
            lic["points"] = min(SUSPEND_AT_POINTS, int(lic["points"]) + max(0, int(points)))
            if lic["points"] >= SUSPEND_AT_POINTS:
                lic["suspended_km"] = SUSPENSION_KM
                event = {
                    "kind": "license_suspended",
                    "title": "License Suspended",
                    "message": f"No rides or NurbTaxi for {_km_text(SUSPENSION_KM)} of ticket-free driving. Courier jobs stay open.",
                    "icon": "⚠",
                    "variant": "blitzer",
                }
        self._save("license")
        return event

    def _drive_license(self, km: float) -> dict[str, Any] | None:
        lic = self.license
        lic["course_km"] = max(0.0, float(lic["course_km"]) - km)
        if lic["suspended_km"] > 0.0:
            lic["suspended_km"] = max(0.0, float(lic["suspended_km"]) - km)
            if lic["suspended_km"] <= 0.0:
                return self._restore_license()
            return None
        if lic["points"] <= 0:
            lic["clean_km"] = 0.0
            return None
        lic["clean_km"] = float(lic["clean_km"]) + km
        if lic["clean_km"] < CLEAN_KM_PER_POINT:
            return None
        lic["clean_km"] -= CLEAN_KM_PER_POINT
        lic["points"] -= 1
        self._save("license")
        left = lic["points"]
        return {
            "kind": "license_point_cleared",
            "title": "Point Cleared",
            "message": "Your license is clean again." if left == 0 else f"{left} {'point' if left == 1 else 'points'} left on your license.",
            "icon": "✓",
            "variant": "clear",
        }

    def _restore_license(self) -> dict[str, Any]:
        self.license.update(suspended_km=0.0, clean_km=0.0, points=POINTS_AFTER_SUSPENSION)
        self._save("license")
        return {
            "kind": "license_restored",
            "title": "License Restored",
            "message": f"Rides and NurbTaxi are open again. You carry {POINTS_AFTER_SUSPENSION} points.",
            "icon": "✓",
            "variant": "clear",
        }

    def take_course(self, telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        lic = self.license
        if not self.config["license"]:
            raise ValueError("License rules are switched off in Settings.")
        if self.suspended:
            self.charge(SUSPENDED_COURSE_EUR, "course", "Course · License reinstatement", "Suspension ended early", telemetry)
            return self._restore_license()
        if lic["points"] <= 0:
            raise ValueError("Your license is already clean.")
        if lic["course_km"] > 0.0:
            raise ValueError(f"The next course opens after {_km_text(lic['course_km'])} more driving.")
        cleared = min(COURSE_POINTS, int(lic["points"]))
        self.charge(COURSE_EUR, "course", "Course · Safe driving", f"-{cleared} license points", telemetry)
        lic["points"] -= cleared
        lic["course_km"] = COURSE_EVERY_KM
        self._save("license")
        return {
            "kind": "license_course",
            "title": "Course Passed",
            "message": f"{cleared} {'point' if cleared == 1 else 'points'} removed from your license.",
            "icon": "✓",
            "variant": "clear",
        }

    # --- Cars: wear & servicing ---
    def _car(self, owned: dict[str, Any]) -> dict[str, Any]:
        key = str(owned["id"])
        car = self.cars.get(key)
        if car is None:
            km = float(owned.get("km_driven") or 0.0)
            car = {
                "wear": {p: round(max(40.0, 100.0 - 100.0 * km / spec["life_km"]), 3) for p, spec in PARTS.items()},
                "base_km": 0.0,
                "used": False,
                "fault": None,
                "warned": [],
            }
            self.cars[key] = car
        return car

    def _owned(self, car_id: int) -> dict[str, Any]:
        for row in self.garage.owned:
            if int(row["id"]) == int(car_id):
                return row
        raise ValueError("Owned vehicle not found.")

    def _wear(self, owned: dict[str, Any], km: float, sec: float, frame_car: dict[str, Any]) -> list[dict[str, Any]]:
        car = self._car(owned)
        wear = car["wear"]
        rpm, max_rpm = float(frame_car.get("rpms") or 0.0), float(frame_car.get("max_rpm") or 0.0)
        acc = frame_car.get("acc_g") or (0.0, 0.0, 0.0)
        side_g = min(3.0, math.hypot(float(acc[0]), float(acc[2]))) if len(acc) >= 3 else 0.0
        speed = float(frame_car.get("speed_kmh") or 0.0)
        use = {
            "oil": 100.0 * km / PARTS["oil"]["life_km"]
            * (HIGH_RPM_OIL_MULT if max_rpm > 0.0 and rpm / max_rpm > HIGH_RPM_FRAC else 1.0),
            "tyres": 100.0 * km / PARTS["tyres"]["life_km"] * (1.0 + TYRE_G_MULT * max(0.0, side_g - TYRE_EASY_G)),
            "brakes": 100.0 * km / PARTS["brakes"]["life_km"]
            + BRAKE_PCT_PER_SEC * sec * float(frame_car.get("brake") or 0.0) * (speed / 100.0) ** 2,
        }
        fault = car.get("fault")
        if fault:
            use[FAULTS[fault["key"]]["part"]] *= FAULT_WEAR_MULT

        events = []
        for part, used in use.items():
            wear[part] = max(0.0, wear[part] - used)
            for limit, word in ((WORN_OUT_PCT, "worn out"), (SERVICE_DUE_PCT, "due")):
                tag = f"{part}:{word}"
                if wear[part] > limit or tag in car["warned"]:
                    continue
                car["warned"] = [*car["warned"], tag, f"{part}:due"]
                label = PARTS[part]["label"]
                events.append(
                    {
                        "kind": "service_due",
                        "title": f"{label} {'Worn Out' if word == 'worn out' else 'Due'}",
                        "message": f"{owned['name']}: {wear[part]:.0f}% left. Stop at a garage to service it."
                        if word == "due"
                        else f"{owned['name']} needs a garage before it carries passengers again.",
                        "icon": "🔧",
                        "variant": "warn",
                    }
                )
                break
        if fault and not fault["known"]:
            fault["km_left"] = float(fault["km_left"]) - km
            if fault["km_left"] <= 0.0:
                fault["known"] = True
                events.append(
                    {
                        "kind": "fault_found",
                        "title": "Something Is Wrong",
                        "message": f"{owned['name']}: {FAULTS[fault['key']]['name'].lower()}. The seller never mentioned it.",
                        "icon": "🔧",
                        "variant": "warn",
                    }
                )
        return events

    def service_prices(self, owned: dict[str, Any]) -> dict[str, float]:
        """Garage price for each part right now, before any mobile mechanic surcharge."""
        car = self._car(owned)
        mult = SERVICE_TIER_MULT.get(str(owned.get("tier")), 1.0)
        out = {}
        for part, spec in PARTS.items():
            worn = WORN_OUT_SURCHARGE if car["wear"][part] < WORN_OUT_PCT else 1.0
            out[part] = _round10(spec["price"] * mult * worn)
        fault = car.get("fault")
        if fault and fault["known"]:
            out["fault"] = float(fault["cost"])
        return out

    def _is_here(self, owned: dict[str, Any]) -> bool:
        return self.at_garage is not None and self.garage.latest_current.get("owned_car_id") == owned["id"]

    def service(self, car_id: int, jobs: list[str], telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.config["servicing"]:
            raise ValueError("Servicing is switched off in Settings.")
        owned = self._owned(car_id)
        car = self._car(owned)
        prices = self.service_prices(owned)
        jobs = [j for j in dict.fromkeys(jobs) if j in prices and (j == "fault" or car["wear"][j] < 99.5)]
        if not jobs:
            raise ValueError("Nothing to service on this car.")
        here = self._is_here(owned)
        total = _round10(sum(prices[j] for j in jobs) * (1.0 if here else MOBILE_SURCHARGE))
        done = [FAULTS[car["fault"]["key"]]["name"] if j == "fault" else PARTS[j]["label"] for j in jobs]
        where = self.at_garage if here else "Mobile mechanic"
        self.charge(total, "service", f"Service · {owned['name']}", f"{', '.join(done)} · {where}", telemetry)
        for job in jobs:
            if job == "fault":
                car["fault"] = None
            else:
                car["wear"][job] = 100.0
                car["warned"] = [w for w in car["warned"] if not w.startswith(f"{job}:")]
        self._save("cars")
        self.garage.refresh_owned()
        return {
            "kind": "serviced",
            "title": "Service Done",
            "message": f"{owned['name']}: {', '.join(done)} (€{total:,.0f})",
            "icon": "🔧",
            "variant": "default",
        }

    def resale_value(self, owned: dict[str, Any], base: float) -> float:
        """What a dealer pays: `base` is EifelRP's own figure (70% of the price paid)."""
        if owned.get("is_starter"):
            return 0.0
        car = self.cars.get(str(owned["id"]))
        if car is None:
            return base
        entry = CAR_BY_ID.get(str(owned.get("catalog_id")))
        value = RESALE_RATIO * float(entry["price_eur"]) if car["used"] and entry else base
        if car["used"]:
            value *= 1.0 - min(0.15, float(car["base_km"]) / 1_500_000.0)
        if self.config["servicing"]:
            value *= 0.6 + 0.4 * (sum(car["wear"].values()) / (100.0 * len(PARTS)))
            fault = car.get("fault")
            if fault and fault["known"]:
                value -= 1.2 * float(fault["cost"])
        return float(round(max(0.0, value), 0))

    def forget_car(self, car_id: int) -> None:
        if self.cars.pop(str(car_id), None) is not None:
            self._save("cars")

    # --- Jobs ---
    def job_block(self, job_type: str) -> str:
        """Why the current car or driver can't take this kind of job ('' when they can)."""
        if job_type not in ("passenger", "taxi"):
            return ""
        if self.suspended:
            return (
                f"License suspended: {_km_text(self.license['suspended_km'])} of ticket-free driving left, "
                "or take the course in your Driver Profile."
            )
        if self.config["servicing"]:
            car_id = self.garage.latest_current.get("owned_car_id")
            car = self.cars.get(str(car_id)) if car_id is not None else None
            for part in ("brakes", "tyres"):
                if car and car["wear"][part] < WORN_OUT_PCT:
                    return f"{PARTS[part]['label']} worn out. Passengers won't get in until this car is serviced."
        if self.config["parts_billing"] and self.workshop is not None:
            cur = self.garage.latest_current
            bill = self.workshop.unpaid_for(cur.get("catalog_id")) if cur.get("owned") else 0.0
            if bill > 0.0:
                return f"Workshop bill of €{bill:,.0f} open on this car. Pay it in Garage first."
        return ""

    # --- Used market ---
    def _make_listing(self, taken: set[str]) -> dict[str, Any] | None:
        richest = max((int(c.get("tier_rank") or 1) for c in self.garage.owned), default=1)
        pool = [c for c in CAR_CATALOG if c["id"] not in taken]
        if not pool:
            return None
        # Mostly cars at or just above what the player drives, so there is always something in reach.
        weights = [1.0 / (1.0 + 2.2 * max(0, int(c["tier_rank"]) - richest) + 0.5 * max(0, richest - int(c["tier_rank"]))) for c in pool]
        entry = self.rng.choices(pool, weights)[0]
        new_price = float(entry["price_eur"])
        wear = {p: round(self.rng.uniform(12.0, 92.0), 1) for p in PARTS}
        cond = sum(wear.values()) / (100.0 * len(wear))
        key = self.rng.choice(list(FAULTS)) if self.rng.random() < FAULT_CHANCE else None
        ask = _round10(new_price * (0.50 + 0.30 * cond + self.rng.uniform(-0.04, 0.06)))
        lines = self.rng.sample(HONEST_LINES, 2)
        if key:
            lines[self.rng.randrange(2)] = FAULTS[key]["hint"]
        return {
            "id": uuid.uuid4().hex[:10],
            "catalog_id": entry["id"],
            "seller": self.rng.choice(SELLERS),
            "blurb": " ".join(lines),
            "km": float(self.rng.randrange(18, 210) * 1000),
            "wear": wear,
            "ask": ask,
            "first_ask": ask,
            "floor": _round10(ask * self.rng.uniform(0.85, 0.96)),
            "patience": 3,
            "reply": "",
            "inspected": False,
            "fault": {"key": key, "cost": max(120.0, _round10(FAULTS[key]["frac"] * new_price))} if key else None,
        }

    def rotate_market(self) -> None:
        taken = {str(c["catalog_id"]) for c in self.garage.owned}
        listings = []
        for _ in range(MARKET_SIZE):
            listing = self._make_listing(taken)
            if listing is None:
                break
            taken.add(listing["catalog_id"])
            listings.append(listing)
        self.market = {"listings": listings, "left_sec": MARKET_ROTATE_SEC}
        self._save("market")

    def _listing(self, listing_id: str) -> dict[str, Any]:
        for listing in self.market["listings"]:
            if listing["id"] == listing_id:
                return listing
        raise ValueError("That car has been sold.")

    @staticmethod
    def inspection_price(listing: dict[str, Any]) -> float:
        return _round10(60.0 * SERVICE_TIER_MULT.get(CAR_BY_ID[listing["catalog_id"]]["tier"], 1.0))

    def inspect(self, listing_id: str, telemetry: dict[str, Any] | None = None) -> None:
        listing = self._listing(listing_id)
        if listing["inspected"]:
            return
        name = CAR_BY_ID[listing["catalog_id"]]["name"]
        self.charge(self.inspection_price(listing), "service", f"Inspection · {name}", listing["seller"], telemetry)
        listing["inspected"] = True
        fault = listing["fault"]
        if fault:
            listing["floor"] = _round10(max(0.3 * listing["floor"], listing["floor"] - 0.7 * fault["cost"]))
            listing["reply"] = "Ah. I was going to tell you about that. Make me an offer."
        else:
            listing["reply"] = "See? I told you it was a good one."
        self._save("market")

    def offer(self, listing_id: str, amount: float) -> str:
        """Haggle. Returns 'accepted', 'counter' or 'gone'; the seller's answer is on the listing."""
        listing = self._listing(listing_id)
        amount = _round10(float(amount))
        if not amount > 0.0:
            raise ValueError("Make a real offer.")
        ask, floor = float(listing["ask"]), float(listing["floor"])
        if amount >= floor:
            listing["ask"] = min(ask, amount)
            listing["floor"] = listing["ask"]
            listing["reply"] = f"Deal. €{listing['ask']:,.0f} and it is yours."
            self._save("market")
            return "accepted"
        listing["patience"] -= 2 if amount < 0.85 * floor else 1
        if listing["patience"] <= 0:
            self.market["listings"].remove(listing)
            self._save("market")
            return "gone"
        listing["ask"] = max(floor, _round10(ask - 0.4 * (ask - floor)))
        listing["reply"] = (
            f"Are you joking? €{listing['ask']:,.0f}, and I mean it."
            if amount < 0.85 * floor
            else f"I can't do that. €{listing['ask']:,.0f}?"
        )
        self._save("market")
        return "counter"

    def buy_used(self, listing_id: str, telemetry: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        listing = self._listing(listing_id)
        car, event = self.garage.buy_used_car(listing["catalog_id"], float(listing["ask"]), telemetry=telemetry)
        fault = listing["fault"]
        self.cars[str(car["id"])] = {
            "wear": dict(listing["wear"]),
            "base_km": float(listing["km"]),
            "used": True,
            "fault": {**fault, "known": bool(listing["inspected"]), "km_left": round(self.rng.uniform(8.0, 25.0), 1)} if fault else None,
            "warned": [f"{p}:due" for p, left in listing["wear"].items() if left <= SERVICE_DUE_PCT],
        }
        self.market["listings"].remove(listing)
        self._save("cars", "market")
        self.garage.refresh_owned()
        return car, event

    # --- Money ---
    def check_funds(self, amount: float) -> None:
        short = amount - float(self.db.get_wallet()["balance"])
        if short > 0.0:
            raise ValueError(f"Need €{short:,.0f} more.")

    def charge(self, amount: float, kind: str, title: str, detail: str, telemetry: dict[str, Any] | None) -> None:
        self.check_funds(amount)
        telemetry = telemetry or {}
        self.db.record_transaction(
            kind=kind,
            amount=-amount,
            title=title,
            detail=detail,
            car_model=str((telemetry.get("driver") or {}).get("car_model") or ""),
            game_clock=str((telemetry.get("clock") or {}).get("formatted") or ""),
        )

    # --- Live update ---
    def update(self, telemetry: dict[str, Any], pois: list[dict[str, Any]], now: float) -> tuple[list[dict[str, Any]], bool]:
        """Returns (events to notify, whether the phone should redraw)."""
        changed = False
        self.step_km = 0.0
        if not self.market["listings"] and self.market["left_sec"] <= 0.0 and self.config["market"] and self.garage.owned:
            self.rotate_market()
            changed = True

        car = telemetry.get("car") or {}
        live = is_eifel_free_roam(telemetry) and int(telemetry.get("status_code", 0)) == 2 and bool(car)
        x, z = float(car.get("x", 0.0)), float(car.get("z", 0.0))
        if not live or (abs(x) < 1e-2 and abs(z) < 1e-2):
            self._last_xyz = self._last_ts = None
            if self.at_garage is not None and not is_eifel_free_roam(telemetry):
                self.at_garage, changed = None, True
            return [], changed

        sec = min(0.5, max(0.0, now - self._last_ts)) if self._last_ts is not None else 0.0
        self._last_ts = now
        km = 0.0
        if self._last_xyz is None:
            self._last_xyz = (x, z)
        else:
            step = math.hypot(x - self._last_xyz[0], z - self._last_xyz[1])
            if step >= 0.5:
                self._last_xyz = (x, z)
                km = self.step_km = step / 1000.0 if step <= 80.0 else 0.0

        here = None
        if float(car.get("speed_kmh") or 0.0) < PARKED_KMH:
            for poi in pois:
                if poi.get("category") == "garage" and math.hypot(x - float(poi["x"]), z - float(poi["z"])) <= max(
                    GARAGE_RADIUS_M, float(poi.get("radius_m") or 0.0)
                ):
                    here = str(poi["name"])
                    break
        if here != self.at_garage:
            self.at_garage, changed = here, True

        events: list[dict[str, Any]] = []
        if self.config["market"] and self.garage.owned:
            self.market["left_sec"] = float(self.market["left_sec"]) - sec
            if self.market["left_sec"] <= 0.0:
                self.rotate_market()
                changed = True
                events.append(
                    {
                        "kind": "market_rotated",
                        "title": "New Used Cars",
                        "message": f"{len(self.market['listings'])} new adverts in Garage.",
                        "icon": "🔑",
                        "variant": "default",
                    }
                )
        if self.config["license"] and km > 0.0:
            event = self._drive_license(km)
            if event:
                events.append(event)
        car_id = None if self.garage.is_borrowed() else self.garage.latest_current.get("owned_car_id")
        if self.config["servicing"] and car_id is not None and (km > 0.0 or sec > 0.0):
            owned = next((c for c in self.garage.owned if c["id"] == car_id), None)
            if owned is not None:
                events.extend(self._wear(owned, km, sec, car))

        self._unsaved_km += km
        if self._unsaved_km >= SAVE_EVERY_KM or events:
            self._unsaved_km = 0.0
            self._save()
            self.garage.refresh_owned()
            changed = True
        return events, changed or bool(events)

    # --- What the phone sees ---
    def _listing_view(self, listing: dict[str, Any]) -> dict[str, Any]:
        entry = CAR_BY_ID[listing["catalog_id"]]
        seen = bool(listing["inspected"])
        fault = listing["fault"]
        cond = sum(listing["wear"].values()) / len(listing["wear"])
        return {
            **{k: listing[k] for k in ("id", "catalog_id", "seller", "blurb", "km", "ask", "first_ask", "reply", "inspected")},
            "name": entry["name"],
            "tier": entry["tier"],
            "tier_code": entry["tier_code"],
            "tier_label": entry["tier_label"],
            "year": entry.get("year"),
            "power_hp": entry.get("power_hp"),
            "new_price": entry["price_eur"],
            "claim": "Good condition" if cond >= 65 else "Fair condition" if cond >= 40 else "Needs some love",
            "agreed": listing["floor"] >= listing["ask"],
            "inspect_eur": self.inspection_price(listing),
            "wear": [{"label": PARTS[p]["label"], "left": round(v)} for p, v in listing["wear"].items()] if seen else None,
            "fault": {"name": FAULTS[fault["key"]]["name"], "cost": fault["cost"]} if seen and fault else None,
        }

    def _car_view(self, owned: dict[str, Any]) -> dict[str, Any]:
        car = self._car(owned)
        prices = self.service_prices(owned)
        here = self._is_here(owned)
        mult = 1.0 if here else MOBILE_SURCHARGE
        fault = car.get("fault")
        return {
            "id": owned["id"],
            "name": owned["name"],
            "here": here,
            "used": car["used"],
            "odo_km": round(float(car["base_km"]) + float(owned.get("km_driven") or 0.0), 1),
            "parts": [
                {"key": p, "label": spec["label"], "left": round(car["wear"][p], 1), "price": _round10(prices[p] * mult)}
                for p, spec in PARTS.items()
            ],
            "fault": {"name": FAULTS[fault["key"]]["name"], "price": _round10(prices["fault"] * mult)}
            if fault and fault["known"]
            else None,
        }

    def get_snapshot(self) -> dict[str, Any]:
        lic = self.license
        return {
            "config": dict(self.config),
            "at_garage": self.at_garage,
            "license": {
                "points": int(lic["points"]),
                "limit": SUSPEND_AT_POINTS,
                "suspended": self.suspended,
                "suspended_km": round(float(lic["suspended_km"]), 2),
                "suspension_km": SUSPENSION_KM,
                "next_point_km": round(CLEAN_KM_PER_POINT - float(lic["clean_km"]), 2) if lic["points"] > 0 else 0.0,
                "course_km": round(float(lic["course_km"]), 2),
                "course_eur": SUSPENDED_COURSE_EUR if self.suspended else COURSE_EUR,
                "course_points": COURSE_POINTS,
            },
            "cars": [self._car_view(c) for c in self.garage.owned],
            "block": {t: self.job_block(t) for t in ("passenger", "taxi")},
            "market": {
                "listings": [self._listing_view(entry) for entry in self.market["listings"]],
                "left_sec": max(0, round(float(self.market["left_sec"]))),
            },
        }
