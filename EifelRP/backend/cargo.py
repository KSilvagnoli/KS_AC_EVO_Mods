"""
EifelRP — Cargo space per car, load plans, and the extra gas a load costs
==========================================================================
Read-only like the rest of EifelRP. Two switches in the phone's Settings:

- "cargo_space": every parcel has a size and a weight and is placed in the car by itself.
  The courier board only offers what fits the current car.
- "load_fuel": weight on board uses extra gas, billed at the next pump stop.

`CargoEngine.weight_on_board_kg` is the one place that knows what the load weighs.

No rule here can end a career: every destination has a pocket-sized parcel that fits with
the driver, single-seaters included. Jobs accepted before this module existed (or with the
switch off) carry no "cargo_load" mark and are never held back.
"""

from __future__ import annotations

import math
from typing import Any

from backend.car_catalog import CAR_BY_ID
from backend.contracts import CARGO_BY_DEST_CATEGORY
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.telemetry import is_eifel_free_roam

# --- Car space, in liters ---
ZONES = {
    "seat": "Passenger seat",
    "back": "Back seat",
    "shelf": "Behind the seats",
    "trunk": "Trunk",
    "front": "Front trunk",
    "driver": "With the driver",
}
DRIVER_LITERS = 2.0  # a pocket or a lap belt pouch, in every car
DRIVER_KG = 2.0

# Nobody publishes seat room in liters. These are estimates per body type for boxes on the
# seat and in its footwell, belted in, below the window line.
BODY_ROOM: dict[str, dict[str, float]] = {
    "large": {"seat": 150.0, "back": 420.0},
    "hatch": {"seat": 140.0, "back": 320.0},
    "coupe": {"seat": 140.0, "back": 200.0},
    "2+2": {"seat": 120.0, "back": 110.0},
    "two": {"seat": 120.0},
    "tight": {"seat": 85.0},
    "race": {"seat": 85.0},  # cage, tank and ducts take the rest, so no trunk
    "single": {},
}

# car: (body type, {zone: (liters, source)}). Source None = estimate. Trunk figures are the
# published ones with the seats up.
_RAW_SPACE: dict[str, tuple[str, dict[str, tuple[float, str | None]]]] = {
    # Starter
    "vw_golf_mk1_gti": ("hatch", {"trunk": (320, "ADAC, adac.de/rund-ums-fahrzeug/autokatalog/marken-modelle/vw/golf/i-facelift-2/257686")}),
    "mazda_mx5_na": ("two", {"trunk": (135, "auto-data.net/en/mazda-mx-5-i-na-1.6-115hp-11261")}),
    "toyota_ae86": ("2+2", {"trunk": (240, None)}),
    "abarth_695_biposto": ("two", {"trunk": (185, "Carwow (695 range), carwow.co.uk/abarth/695/specifications"), "shelf": (150, None)}),
    "mazda_mx5_nd": ("two", {"trunk": (130, "Parkers, parkers.co.uk/mazda/mx-5/review/practicality")}),
    # Encycarpedia lists "280 L" for the GTA without saying what it measures.
    "alfa_giulia_sprint_gta": ("2+2", {"trunk": (280, None)}),
    # The two-seat 260Z, same body, is quoted at 8.5 cu ft (uniquecarsandparts.com.au).
    "datsun_240z": ("two", {"trunk": (240, None)}),
    # Street
    "toyota_gr86": ("2+2", {"trunk": (226, "Parkers, parkers.co.uk/toyota/gr86/review/practicality")}),
    "hyundai_i30_n": ("hatch", {"trunk": (381, "Carbuyer, carbuyer.co.uk/hyundai/i30/i30-n/practicality")}),
    "alfa_junior_veloce": ("hatch", {"trunk": (400, "Parkers, parkers.co.uk/alfa-romeo/junior/veloce-2024/175kw-elettrica-veloce-54kwh-5dr-auto/specs")}),
    "alpine_a290": ("hatch", {"trunk": (326, "Alpine, alpine-cars.co.uk/electric-models/a290/dimensions.html")}),
    "honda_s2000": ("two", {"trunk": (143, "Honda, hondanews.com (S2000 body, 5.0 cu ft)")}),
    "vw_golf_8_gti_cs": ("hatch", {"trunk": (374, "Motor1, motor1.com/reviews/738002")}),
    "vw_golf_8_r": ("hatch", {"trunk": (341, "Motor1, motor1.com/reviews/738002")}),
    "bmw_m3_e30_evo": ("coupe", {"trunk": (420, "auto-data.net/en/bmw-m3-coupe-e30-2.5-238hp-sport-evolution-29891")}),
    "audi_rs3_8y": ("hatch", {"trunk": (282, "Top Gear, topgear.com/car-reviews/audi/rs3/interior")}),
    "alpine_a110_s": ("two", {"front": (96, "NetCarShow, netcarshow.com/alpine/2020-a110s"), "trunk": (100, "NetCarShow, netcarshow.com/alpine/2020-a110s")}),
    "amg_a45_s": ("hatch", {"trunk": (370, "Carwow, carwow.co.uk/mercedes/amg-a45/specifications")}),
    "audi_sport_quattro": ("2+2", {"trunk": (307, "auto-data.net/en/audi-quattro-typ-85-sport-2.1-20v-turbo-306hp-4901")}),
    # Sport
    "bmw_m3_e46_csl": ("coupe", {"trunk": (410, "Top Gear, topgear.com/car-reviews/bmw/m3-csl-2dr-smg-auto/spec")}),
    "bmw_m2_g87": ("coupe", {"trunk": (390, "Parkers, parkers.co.uk/bmw/2-series/m2/review")}),
    "lotus_emira": ("two", {"trunk": (151, "Carwow, carwow.co.uk/lotus/emira"), "shelf": (208, "Carwow, carwow.co.uk/lotus/emira")}),
    # What Car? lists 120 L for the Seven 270 and 310; nothing is published for the CSR.
    "caterham_485_csr": ("tight", {"trunk": (120, None)}),
    "chevy_camaro_zl1_1le": ("2+2", {"trunk": (257, "Chevrolet product guide 2019 (9.1 cu ft), automobilrevue.cz")}),
    "lotus_exige_v6_cup": ("tight", {"trunk": (112, "CompleteCar, completecar.ie (Exige Cup 430 review)")}),
    "amg_g63": ("large", {"trunk": (640, "Carwow, carwow.co.uk/mercedes/amg-g63")}),
    # CSL and GTAm: no rear seats, so the space behind the front ones is an estimate.
    "bmw_m4_csl": ("two", {"trunk": (440, "auto-data.net/en/bmw-m4-g82-csl-3.0-550hp-m-steptronic-45845"), "shelf": (200, None)}),
    "audi_rs6_avant": ("large", {"trunk": (565, "Audi, audi.com/en (RS 6 Avant, interior)")}),
    "bmw_m8_comp": ("2+2", {"trunk": (420, "Top Gear, topgear.com/car-reviews/bmw/m8-competition-2dr-dct/spec-0")}),
    "alfa_giulia_gtam": ("two", {"trunk": (480, "CarExpert, carexpert.com.au/alfa-romeo/giulia/2021-gtam"), "shelf": (280, None)}),
    "amg_gt63": ("2+2", {"trunk": (321, "CarsGuide, carsguide.com.au/luxury/mercedes-amg-gt63-coupe-97045")}),
    # Super
    # Wikipedia: 4 cu ft in all, over two bins behind the engine and two helmet bins in the seats.
    "dallara_stradale": ("tight", {"trunk": (45, None), "shelf": (65, None)}),
    "bmw_m2_cs_racing": ("race", {}),
    "porsche_718_gt4_rs": ("two", {"front": (125, "Porsche, porsche.com/uk/models/718/718-cayman-gt4-rs"), "shelf": (136, "Porsche, porsche.com/uk/models/718/718-cayman-gt4-rs")}),
    "porsche_718_gt4_cs": ("race", {}),
    "audi_r8_gt4_evo": ("race", {}),
    "ktm_xbow_gt4": ("race", {}),
    "ferrari_purosangue": ("large", {"trunk": (473, "Car Magazine, carmagazine.co.uk/car-reviews/ferrari/purosangue-suv")}),
    "lambo_countach_qv": ("two", {"trunk": (240, "Lambocars, lambocars.com/countach-lp500-quattrovalvole-specs-performance")}),
    # Porsche put a radiator where the front trunk was; published figures for the rest disagree.
    "porsche_911_gt3_rs": ("two", {"shelf": (150, None)}),
    "porsche_911_gt3_cup": ("race", {}),
    # No trunk at either end (supercarnostalgia.com/blog/ferrari-288-gto).
    "ferrari_288_gto": ("two", {"shelf": (40, None)}),
    "ferrari_296_gtb": ("two", {"front": (201, "Carsales (296 GTS), carsales.com.au/research/ferrari/296-gts/2024"), "shelf": (110, None)}),
    "lambo_huracan_sto": ("two", {"front": (38, "Kommersant, kommersant.ru/gallery/4603039")}),
    "ferrari_488_challenge": ("race", {}),
    # GT
    "ktm_xbow_gt2": ("race", {}),
    "maserati_gt2": ("race", {}),
    "amg_gt2": ("race", {}),
    "lambo_temerario": ("two", {"front": (112, "Lamborghini, lamborghini.com/en-en/news/temerario-delivers-on-numbers-at-its-dynamic-launch"), "shelf": (50, None)}),
    "porsche_911_gt2_rs_cs": ("race", {}),
    "bmw_m4_gt3_evo": ("race", {}),
    "audi_r8_gt3_evo2": ("race", {}),
    "ford_mustang_gt3": ("race", {}),
    "ferrari_296_gt3": ("race", {}),
    "lambo_huracan_gt3_evo2": ("race", {}),
    "porsche_935": ("race", {}),
    "porsche_911_rennsport": ("race", {}),
    "ferrari_f40_lm": ("race", {}),
    # Goodwood's review only says "near zero luggage space".
    "ferrari_daytona_sp3": ("two", {"front": (30, None)}),
    "ferrari_f2004": ("single", {}),
    "ferrari_sf25": ("single", {}),
}

# A car the game reports that is not in the catalog: a small two-seater, so nothing is
# promised that the car might not have.
_UNKNOWN_SPACE: tuple[str, dict[str, tuple[float, str | None]]] = ("two", {"trunk": (130, None)})


def car_space(catalog_id: str | None) -> dict[str, dict[str, Any]]:
    """Zones of a car: {zone: {"liters", "source"}}; source None means estimate."""
    body, extra = _RAW_SPACE.get(str(catalog_id or ""), _UNKNOWN_SPACE)
    zones = {zone: {"liters": float(liters), "source": None} for zone, liters in BODY_ROOM[body].items()}
    zones |= {zone: {"liters": float(liters), "source": source} for zone, (liters, source) in extra.items()}
    zones["driver"] = {"liters": DRIVER_LITERS, "source": None}
    return {zone: zones[zone] for zone in ZONES if zone in zones}


# --- Cargo: (pieces, liters each, kg each). Outside sizes of the packed boxes, estimated. ---
DEFAULT_PARCEL = (1, 10.0, 5.0)  # cargo names from a save this version doesn't know
CARGO_SPECS: dict[str, tuple[int, float, float]] = {
    "Carbon Brake Pad Set": (1, 6.0, 9.0),
    "Telemetry Wiring Harness": (1, 12.0, 4.0),
    "Forged Center-Lock Nuts": (1, 2.0, 2.0),
    "Öhlins Damper Valve Kit": (1, 8.0, 6.0),
    "Race Brake Fluid Crate": (1, 18.0, 14.0),
    "Front Splitter Brackets": (1, 25.0, 5.0),
    "Titanium Lug Bolt Case": (1, 3.0, 3.0),
    "Hot Paddock Espresso Crate": (1, 30.0, 8.0),
    "VIP Hospitality Passes": (1, 1.0, 0.5),
    "Race-Team Catering Boxes": (4, 32.0, 6.0),
    "Driver Suit Garment Bag": (1, 35.0, 4.0),
    "Artisan Bakery Delivery": (2, 28.0, 5.0),
    "Signed Team Merch Parcel": (1, 20.0, 4.0),
    "10W-60 Motorsport Oil Case": (1, 18.0, 12.0),
    "Octane Additive Drums": (2, 30.0, 27.0),
    "Digital Tyre Gauge Kit": (1, 2.0, 1.0),
    "Station Relay & Fuse Pack": (1, 4.0, 2.0),
    "Brake Cleaner Bulk Carton": (1, 24.0, 12.0),
    "Marshal Radio Batteries": (1, 10.0, 11.0),
    "Timing Transponder Case": (1, 16.0, 7.0),
    "Trackside Press Lens Box": (1, 28.0, 9.0),
    "Touristenfahrten Wristbands": (1, 2.0, 1.0),
    "Steward Briefing Folder": (1, 2.0, 1.2),
    "Urgent Courier Satchel": (1, 14.0, 4.0),
    "Sealed Motorsport Parcel": (1, 22.0, 8.0),
    "Spare Key & Logbook Drop": (1, 1.0, 0.5),
    "Priority Eifel Dispatch": (1, 5.0, 2.0),
    # Big jobs, only offered with the cargo switch on
    "Set of Four Slicks": (4, 130.0, 11.0),
    "Crated Gearbox": (1, 180.0, 85.0),
    "Team Dinner for Forty": (6, 45.0, 9.0),
    "Folding Pit Lounge": (3, 150.0, 18.0),
    "Workshop Compressor": (1, 200.0, 60.0),
    "Pallet of Washer Fluid": (8, 25.0, 21.0),
    "Grandstand Banner Rolls": (5, 60.0, 12.0),
    "Marshal Post Generator": (1, 160.0, 70.0),
    "Village Band Drum Kit": (5, 75.0, 8.0),
    "Box of Workshop Manuals": (6, 24.0, 15.0),
    # Night work. Nobody says what is in them.
    "Unmarked Envelope": (1, 1.0, 0.5),
    "Unmarked Package": (1, 12.0, 6.0),
    "Unmarked Crate": (1, 60.0, 25.0),
}
UNMARKED_TITLES = ("Unmarked Envelope", "Unmarked Package", "Unmarked Crate")
BIG_CARGO: dict[str, list[str]] = {
    "garage": ["Set of Four Slicks", "Crated Gearbox"],
    "delivery": ["Team Dinner for Forty", "Folding Pit Lounge"],
    "fuel": ["Workshop Compressor", "Pallet of Washer Fluid"],
    "landmark": ["Grandstand Banner Rolls", "Marshal Post Generator"],
    "custom": ["Village Band Drum Kit", "Box of Workshop Manuals"],
}
_BIG_TITLES = {title for titles in BIG_CARGO.values() for title in titles}

# 68 kg person + 7 kg luggage: the standard 75 kg occupant in car weight figures (ISO 2416).
RIDER_KG = 68.0
RIDER_BAG = (40.0, 7.0)  # liters, kg
HELMET_KG = 2.0

# Where a piece goes first. Small parcels ride beside the driver, big ones in the trunk.
SMALL_PIECE_LITERS = 20.0
_SMALL_ORDER = ("seat", "trunk", "front", "shelf", "back", "driver")
_BIG_ORDER = ("trunk", "front", "back", "shelf", "seat", "driver")

# --- Extra gas ---
# extra liters = kg on board / 100 x km driven with it / 100 x 0.3
# ADAC: 100 kg of extra load costs up to 0.3 L per 100 km
# (presse.adac.de/regionalclubs/hessen-thueringen/spritspar-tipps.html, 30 July 2025).
# Real-world figure, so a short hop costs cents. Raise it here if the bill should bite.
LOAD_L_PER_100KG_100KM = 0.3
SAVE_EVERY_KM = 0.25
MIN_BILL_LITERS = 0.005  # about a cent; less stays on the tab


def extra_fuel_liters(kg: float, km: float) -> float:
    return max(0.0, kg) / 100.0 * max(0.0, km) / 100.0 * LOAD_L_PER_100KG_100KM


def plan_cargo(space: dict[str, dict[str, Any]], spec: tuple[int, float, float]) -> list[dict[str, Any]] | None:
    """Places the pieces: all in one zone when possible, else spread. None when it won't fit."""
    pieces, liters, kg = spec
    order = [z for z in (_SMALL_ORDER if liters <= SMALL_PIECE_LITERS else _BIG_ORDER) if z in space]
    room = {
        z: (0 if z == "driver" and pieces * kg > DRIVER_KG else int((space[z]["liters"] + 1e-6) // liters)) for z in order
    }
    whole = next((z for z in order if room[z] >= pieces), None)
    if whole is not None:
        return [{"zone": whole, "pieces": pieces, "liters": pieces * liters, "kg": pieces * kg}]
    plan, left = [], pieces
    for zone in order:
        here = min(left, room[zone])
        if here > 0:
            plan.append({"zone": zone, "pieces": here, "liters": here * liters, "kg": here * kg})
            left -= here
    return plan if left == 0 else None


def plan_person(space: dict[str, dict[str, Any]], *, taxi: bool) -> list[dict[str, Any]] | None:
    """A guest takes the passenger seat. The bag goes where there is room, else on their lap."""
    if "seat" not in space:
        return None
    person = {"zone": "seat", "pieces": 1, "liters": space["seat"]["liters"], "kg": RIDER_KG, "person": True}
    if taxi:
        return [{**person, "kg": RIDER_KG + HELMET_KG}]
    liters, kg = RIDER_BAG
    zone = next((z for z in ("trunk", "front", "back", "shelf") if z in space and space[z]["liters"] >= liters), None)
    if zone is None:
        return [{**person, "kg": RIDER_KG + kg}]
    return [person, {"zone": zone, "pieces": 1, "liters": liters, "kg": kg}]


class CargoEngine:
    def __init__(self, db: EifelDatabase, garage: GarageEngine, career: Any) -> None:
        self.db = db
        self.garage = garage
        self.career = career  # its `config` holds both switches
        self.jobs: Any = None  # the ContractEngine, set by attach()
        self.real: Any = None  # RealWeight, set by the app: puts the load on the car in the game
        saved = db.get_meta_json("cargo_state") or {}
        self.last_car: str | None = saved.get("car")
        self.fuel: dict[str, float] = {str(k): float(v) for k, v in (saved.get("fuel") or {}).items()}
        self._seen: tuple[Any, ...] = ()
        self._fitted: Any = None
        self._last_xyz: tuple[float, float] | None = None
        self._unsaved_km = 0.0

    def attach(self, jobs: Any) -> None:
        self.jobs = jobs
        jobs.cargo = self

    def _save(self) -> None:
        self._unsaved_km = 0.0
        self.db.set_meta_json("cargo_state", {"car": self.last_car, "fuel": self.fuel})

    def reset_all(self) -> None:
        self.last_car, self.fuel = None, {}
        self._save()

    @property
    def space_on(self) -> bool:
        return bool(self.career.config["cargo_space"])

    @property
    def fuel_on(self) -> bool:
        return bool(self.career.config["load_fuel"])

    # --- Current car ---
    def car_id(self) -> str:
        """Catalog id of the car being driven, else the last one, else the first owned one."""
        cur = self.garage.latest_current
        if cur.get("raw_model"):
            return str(cur.get("catalog_id") or "")
        if self.last_car is not None:
            return self.last_car
        return str(self.garage.owned[0]["catalog_id"]) if self.garage.owned else ""

    def plan(self, job: dict[str, Any]) -> list[dict[str, Any]] | None:
        if job.get("car_delivery"):
            return []  # the car is the cargo
        space = car_space(self.car_id())
        kind = job.get("job_type")
        if kind in ("passenger", "taxi"):
            return plan_person(space, taxi=kind == "taxi")
        return plan_cargo(space, CARGO_SPECS.get(str(job.get("cargo")), DEFAULT_PARCEL))

    # --- Weight on board ---
    @staticmethod
    def job_kg(job: dict[str, Any]) -> float:
        if job.get("car_delivery"):
            return 0.0
        kind = job.get("job_type")
        if kind == "passenger":
            return RIDER_KG + RIDER_BAG[1]
        if kind == "taxi":
            return RIDER_KG + HELMET_KG
        pieces, _, kg = CARGO_SPECS.get(str(job.get("cargo")), DEFAULT_PARCEL)
        return pieces * kg

    @property
    def weight_on_board_kg(self) -> float:
        """What the load in the car weighs right now. Everything that needs it reads it here."""
        job = self.jobs.active if self.jobs is not None else None
        if not job or job.get("stage") == "to_pickup":
            return 0.0
        return self.job_kg(job)

    # --- Jobs ---
    def titles(self, dest_category: str, base: list[str]) -> list[str]:
        """Cargo that may be offered for a destination: what fits the current car."""
        if not self.space_on:
            return base
        pool = [*base, *BIG_CARGO.get(dest_category, BIG_CARGO["custom"])]
        return [t for t in pool if self.plan({"cargo": t}) is not None] or base

    def unmarked_titles(self) -> list[str]:
        """Unmarked parcels for the current car. The envelope goes in every car."""
        return [t for t in UNMARKED_TITLES if not self.space_on or self.plan({"cargo": t}) is not None]

    def mark(self) -> dict[str, Any]:
        """Added to a job when it is accepted: this one has to fit the car until it is done."""
        return {"cargo_load": True} if self.space_on else {}

    def block_reason(self, job: dict[str, Any] | None) -> str:
        """Why this job can't go in the current car ('' when it can)."""
        if not job or not self.space_on or self.plan(job) is not None:
            return ""
        if job.get("job_type") in ("passenger", "taxi"):
            return "No passenger seat in this car. Switch to a 2+ seat car in ACE."
        return f"{job.get('cargo') or 'This load'} won't fit in this car. Switch to a bigger one in ACE."

    def lock_reason(self) -> str:
        """Why the active job is on hold. Switching back or cancelling always clears it."""
        job = self.jobs.active if self.jobs is not None else None
        return self.block_reason(job) if job and job.get("cargo_load") else ""

    def view(self, job: dict[str, Any]) -> dict[str, Any]:
        """The job as the phone sees it, with its load plan for the current car."""
        out = {k: v for k, v in job.items() if k != "cargo_load"}
        if self.real is not None and "stage" in job and not job.get("car_delivery"):  # accepted, not just offered
            out["real_weight"] = self.real.view(self.job_kg(job))
        if not self.space_on or job.get("car_delivery"):
            return out
        person = job.get("job_type") in ("passenger", "taxi")
        pieces, liters, _ = CARGO_SPECS.get(str(job.get("cargo")), DEFAULT_PARCEL)
        plan = self.plan(job)
        out["load"] = {
            "person": person,
            "pieces": 1 if person else pieces,
            "liters": None if person else pieces * liters,
            "kg": self.job_kg(job),
            "fits": plan is not None,
            "plan": [{**p, "label": ZONES[p["zone"]]} for p in plan or []],
        }
        return out

    def space_view(self) -> dict[str, Any] | None:
        if not self.space_on:
            return None
        car = self.car_id()
        cur = self.garage.latest_current
        name = cur.get("owned_car_name") or (CAR_BY_ID.get(car) or {}).get("name") or cur.get("raw_model") or "Your car"
        return {
            "name": name,
            "guess": car not in _RAW_SPACE,
            "weighed": self.real.weighed if self.real is not None else None,
            "zones": [
                {"zone": z, "label": ZONES[z], "liters": room["liters"], "estimate": room["source"] is None}
                for z, room in car_space(car).items()
            ],
        }

    def _refit_board(self) -> bool:
        """Keeps the routes on the courier board and swaps the cargo that can't be offered."""
        offers, swapped = self.jobs.offers, False
        for i, offer in enumerate(offers):
            stale = self.plan(offer) is None if self.space_on else offer["cargo"] in _BIG_TITLES
            if not stale or offer.get("car_delivery"):
                continue
            if offer.get("unmarked"):
                offers[i] = {**offer, "cargo": self.jobs._rng.choice(self.unmarked_titles())}
                swapped = True
                continue
            dest = str((offer.get("dropoff") or {}).get("category") or "custom")
            base = list(CARGO_BY_DEST_CATEGORY.get(dest, CARGO_BY_DEST_CATEGORY["custom"]))
            titles = self.titles(dest, base)
            used = {o["cargo"] for o in offers}
            offers[i] = {**offer, "cargo": self.jobs._rng.choice([t for t in titles if t not in used] or titles)}
            swapped = True
        return swapped

    # --- Extra gas ---
    def owed_liters(self, car_model: str) -> float:
        """Extra liters to bill at the next pump stop in this car."""
        on = self.fuel_on and not self.garage.is_borrowed()  # a customer's car doesn't pay an old tab
        owed = round(self.fuel.get(str(car_model or ""), 0.0), 3) if on else 0.0
        return owed if owed >= MIN_BILL_LITERS else 0.0

    def settle(self, car_model: str) -> None:
        if self.fuel.pop(str(car_model or ""), None) is not None:
            self._save()

    def _burn(self, km: float) -> None:
        kg = self.weight_on_board_kg
        model = str(self.garage.latest_current.get("raw_model") or "")
        entry = CAR_BY_ID.get(str(self.garage.latest_current.get("catalog_id") or "")) or {}
        if kg <= 0.0 or km <= 0.0 or not model or "electric" in str(entry.get("engine") or "").lower():
            return
        self.fuel[model] = self.fuel.get(model, 0.0) + extra_fuel_liters(kg, km)
        self._unsaved_km += km
        if self._unsaved_km >= SAVE_EVERY_KM:
            self._save()

    # --- Live update ---
    def update(self, telemetry: dict[str, Any]) -> bool:
        """Once per frame. Returns whether the phone should redraw its job screens."""
        if not self.fuel_on and self.fuel:
            self.fuel = {}  # nothing is billed later for driving done before it was switched off
            self._save()

        car = telemetry.get("car") or {}
        x, z = float(car.get("x", 0.0)), float(car.get("z", 0.0))
        live = is_eifel_free_roam(telemetry) and int(telemetry.get("status_code", 0)) == 2
        if not live or (abs(x) < 1e-2 and abs(z) < 1e-2):
            self._last_xyz = None
        elif self._last_xyz is None:
            self._last_xyz = (x, z)
        else:
            step = math.hypot(x - self._last_xyz[0], z - self._last_xyz[1])
            if step >= 0.5:
                self._last_xyz = (x, z)
                if step <= 80.0 and self.fuel_on:  # more is a teleport
                    self._burn(step / 1000.0)

        car_id = self.car_id()
        if self.garage.latest_current.get("raw_model") and car_id != self.last_car:
            self.last_car = car_id
            self._save()
        seen = (self.space_on, car_id)
        changed = seen != self._seen
        if self.jobs is not None and (changed or self._fitted is not self.jobs.offers):
            # Offers are rolled on another thread, so a fresh board is checked here as well.
            changed = self._refit_board() or changed
            self._fitted = self.jobs.offers
        self._seen = seen
        return changed
