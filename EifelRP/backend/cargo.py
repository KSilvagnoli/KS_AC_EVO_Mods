"""
EifelRP — Cargo space per car, load plans, and the extra gas a load costs
==========================================================================
Read-only like the rest of EifelRP. Two switches in the phone's Settings:

- "cargo_space": every parcel has a size and a weight and is placed in the car by itself; on
  an active job the player can put it somewhere else. The courier board has four jobs that fit
  the current car, and up to two that don't, with the reason.
- "load_fuel": weight on board uses extra gas, billed at the next pump stop.

`CargoEngine.weight_on_board_kg` is the one place that knows what the load weighs, and
`CargoEngine.placement` the one that knows where it is.

No rule here can end a career: every destination has a pocket-sized parcel that fits with
the driver, single-seaters included. Jobs accepted before this module existed (or with the
switch off) carry no "cargo_load" mark and are never held back.
"""

from __future__ import annotations

from collections import Counter
import math
from typing import Any

from backend.car_catalog import CAR_BY_ID, make_custom_catalog_id, normalize_car_name
from backend.car_room import LID_LONG, ROOM, WHEEL_RIGHT
from backend.cargo_items import USUAL, sizes, variant
from backend.contracts import CARGO_BY_DEST_CATEGORY, DEFAULT_OFFER_COUNT, TOO_BIG_JOBS, load_name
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
WHERE = {
    "seat": "on the passenger seat",
    "back": "on the back seat",
    "shelf": "behind the seats",
    "trunk": "in the trunk",
    "front": "in the front trunk",
    "driver": "with the driver",
}
DRIVER_LITERS = 2.0  # a pocket or a lap belt pouch, in every car
DRIVER_KG = 2.0

# Nobody publishes seat room in liters. Most cars have it in car_room.py, measured in the
# game's own models. For the rest these are estimates per body type for boxes on the seat and
# in its footwell, belted in, below the window line.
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

# Cars of the game outside the catalog, named as in car_room.py, which has their measured places.
# What is here is only what the game's models don't show, all estimates.
_OTHER_SPACE: dict[str, dict[str, tuple[float, str | None]]] = {
    "alfa_romeo_75_turbo_evo": {"trunk": (380, None)},
    "audi_r8_lms_gt2": {},
    "audi_r8_v10_performance": {"front": (110, None)},
    "caterham_academy": {},
    "dallara_exp": {},
    "ford_escort_rs_cosworth": {"trunk": (250, None)},
    "honda_nsx_r": {"trunk": (150, None)},
    "lancia_delta_hf_integrale_evo_ii": {"trunk": (200, None)},
    "mazda_rx7_fd": {},
    "mercedes_190e_evo_ii": {"trunk": (400, None)},
    "mini_jcs_1990": {"trunk": (120, None)},
    "morgan_super_3": {"trunk": (40, None)},
    "peugeot_205_t16": {},
    "porsche_964_turbo_3_6": {},
    "renault_5_gt_turbo": {"trunk": (230, None)},
    "toyota_supra_mkiv": {"trunk": (180, None)},
}

# A car that is in neither: a small two-seater, so nothing is
# promised that the car might not have.
_UNKNOWN_SPACE: tuple[str, dict[str, tuple[float, str | None]]] = ("two", {"trunk": (130, None)})

# Where the size of a place is unknown, one piece takes at most this share of its liters. In the
# trunks that could be measured, the largest box takes half of them (from a third to nearly all).
ONE_PIECE = 0.5


def known_car(car: str | None) -> str:
    """The name our tables have for a car: its catalog id, or the one car_room.py gave a car outside it."""
    car = str(car or "")
    if car in _RAW_SPACE or not car.startswith("custom:"):
        return car
    words = set(normalize_car_name(car[7:]).split())
    found = [name for name in _OTHER_SPACE if set(name.split("_")) <= words]
    return max(found, key=len, default=car)


def car_space(catalog_id: str | None) -> dict[str, dict[str, Any]]:
    """
    Places in a car: {zone: {...}} with "liters", "how" we know them (published, measured in the
    game's model, or an estimate) and the "source", "box": the most liters one piece can have,
    "long": the longest thing that goes in, in meters, None when unknown, and "at": the middle of
    the floor of the largest box there, in the car's own space, None when not measured.
    """
    car = known_car(catalog_id)
    measured = ROOM.get(car, {})
    rooms: dict[str, tuple[float, str | None]]
    if car in _OTHER_SPACE:
        rooms = {zone: (0.0, None) for zone in measured} | _OTHER_SPACE[car]
    else:
        body, extra = _RAW_SPACE.get(car, _UNKNOWN_SPACE)
        rooms = {zone: (liters, None) for zone, liters in BODY_ROOM[body].items()} | extra
    zones: dict[str, dict[str, Any]] = {"driver": {
        "liters": DRIVER_LITERS, "source": None, "how": "estimate", "box": DRIVER_LITERS, "long": None, "at": None}}
    for zone, (liters, source) in rooms.items():
        inside, size, long, at = measured.get(zone, (None, None, None, None))
        how = "published" if source else "measured" if inside else "estimate"
        liters = float(inside if how == "measured" else liters)
        zones[zone] = {
            "liters": liters, "source": source, "how": how,
            "box": min(liters, math.prod(size) * 1000) if size else liters * ONE_PIECE,
            "long": long or (LID_LONG.get(car) if zone == "trunk" else None), "at": at,
        }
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
# The longest side of one piece in meters, for every piece of half a meter or more, taken from its model
# in tools/cargo_objects.py (tests/test_cargo_objects.py compares them). Shorter ones go by their liters.
LONGEST: dict[str, float] = {
    "brackets": 0.52, "splitter": 0.98, "garment_bag": 0.68, "suit_trunk": 0.60, "bakery": 0.50,
    "bakery_stack": 0.50, "relay_cabinet": 0.50, "timing_rack": 0.50, "lens_trunk": 0.58, "duffel": 0.54,
    "slick_one": 0.65, "slick_two": 0.65, "slick": 0.65, "gearbox": 0.66, "chair": 0.92,
    "chairs_table": 0.92, "lounge": 0.96, "compressor": 0.94, "banner_flags": 0.64, "banner_pair": 1.00,
    "banners": 1.00, "generator": 0.64, "drum_kit": 0.90, "tool_chest": 0.56,
}
FIT_RULES = 2  # marks a job as accepted under these rules. Older ones (True) went by liters alone and are never held back
MOVE_MAX_KMH = 2.0  # faster than this, a load on board stays where it is

Spec = tuple[float, ...]  # pieces, liters each, kg each and, when known, the longest side in meters


def cargo_spec(job: dict[str, Any]) -> Spec:
    one = variant(str(job.get("cargo")), job.get("cargo_size"))
    return (*one.spec, LONGEST.get(one.key, 0.0)) if one else DEFAULT_PARCEL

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


def pieces_in(space: dict[str, dict[str, Any]], zone: str, spec: Spec) -> int:
    """How many pieces go in this place: each one has to fit, then the liters count."""
    pieces, liters, kg, *longest = spec
    room = space[zone]
    if zone == "driver" and pieces * kg > DRIVER_KG:
        return 0
    if liters > room["box"] + 1e-6 or (longest and room["long"] and longest[0] > room["long"]):
        return 0
    return min(int(pieces), int((room["liters"] + 1e-6) // liters))


def _placed(zone: str, pieces: int, spec: Spec) -> dict[str, Any]:
    return {"zone": zone, "pieces": pieces, "liters": pieces * spec[1], "kg": pieces * spec[2]}


def plan_cargo(space: dict[str, dict[str, Any]], spec: Spec) -> list[dict[str, Any]] | None:
    """Places the pieces: all in one zone when possible, else spread. None when it won't fit."""
    pieces, liters = int(spec[0]), spec[1]
    order = [z for z in (_SMALL_ORDER if liters <= SMALL_PIECE_LITERS else _BIG_ORDER) if z in space]
    room = {z: pieces_in(space, z, spec) for z in order}
    whole = next((z for z in order if room[z] >= pieces), None)
    if whole is not None:
        return [_placed(whole, pieces, spec)]
    plan, left = [], pieces
    for zone in order:
        here = min(left, room[zone])
        if here > 0:
            plan.append(_placed(zone, here, spec))
            left -= here
    return plan if left == 0 else None


def chosen_plan(space: dict[str, dict[str, Any]], spec: Spec, at: Any) -> list[dict[str, Any]] | None:
    """The places the player chose ({zone: pieces}), or None when that can't be done in this car."""
    if not isinstance(at, dict) or not all(isinstance(n, int) and n > 0 for n in at.values()):
        return None
    if sum(at.values()) != spec[0] or not all(z in space and n <= pieces_in(space, z, spec) for z, n in at.items()):
        return None
    return [_placed(zone, at[zone], spec) for zone in space if zone in at]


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
        self.visible: Any = None  # VisibleCargo, set by the app: the objects in the game
        self.show: Any = None  # CargoShow, set by the app: shows the load in the game
        self.real: Any = None  # RealWeight, set by the app: puts the load on the car in the game
        saved = db.get_meta_json("cargo_state") or {}
        self.last_car: str | None = saved.get("car")
        self.fuel: dict[str, float] = {str(k): float(v) for k, v in (saved.get("fuel") or {}).items()}
        self._seen: tuple[Any, ...] = ()
        self._fitted: Any = None
        self._last_xyz: tuple[float, float] | None = None
        self._unsaved_km = 0.0
        self._moving = False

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
            return str(cur.get("catalog_id") or make_custom_catalog_id(cur["raw_model"]))
        if self.last_car is not None:
            return self.last_car
        return str(self.garage.owned[0]["catalog_id"]) if self.garage.owned else ""

    def car_name(self) -> str:
        cur = self.garage.latest_current
        car = self.car_id()
        return str(cur.get("owned_car_name") or (CAR_BY_ID.get(car) or {}).get("name") or cur.get("raw_model") or "")

    def plan(self, job: dict[str, Any], car: str | None = None) -> list[dict[str, Any]] | None:
        """Where the load goes in this car (the current one when not given). None: it won't fit."""
        if job.get("car_delivery"):
            return []  # the car is the cargo
        space = car_space(self.car_id() if car is None else car)
        kind = job.get("job_type")
        if kind in ("passenger", "taxi"):
            return plan_person(space, taxi=kind == "taxi")
        spec = cargo_spec(job)
        return (chosen_plan(space, spec, job.get("cargo_at")) if self.space_on else None) or plan_cargo(space, spec)

    def placement(self, job: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """
        What the load is and where it is, for anything that shows it. The active job when none is
        given; None without a load (no job, a guest, or a customer's car). "places" is empty when
        the load doesn't fit this car. "at" is the middle of the floor of the largest box in that
        place, in the car's own space (x to its left, y up, z to the front), None when not measured.
        """
        job = job or (self.jobs.active if self.jobs is not None else None)
        if not job or job.get("car_delivery") or job.get("job_type") in ("passenger", "taxi"):
            return None
        car = known_car(self.car_id())
        space, one = car_space(car), variant(str(job.get("cargo")), job.get("cargo_size"))
        return {
            "cargo": str(job.get("cargo")),
            "size": job.get("cargo_size") or USUAL.get(str(job.get("cargo")), "medium"),
            "variant": one.key if one else None,
            "pieces": int(cargo_spec(job)[0]),
            "on_board": "stage" in job and job["stage"] != "to_pickup",
            "car": car,
            "right_hand": car in WHEEL_RIGHT,
            "places": [{"zone": p["zone"], "pieces": p["pieces"], "at": space[p["zone"]]["at"]} for p in self.plan(job) or []],
        }

    def move(self, zone: str, pieces: int | None = None) -> None:
        """Puts this many pieces of the active load, or all that go in, in this place. Zone "": our own plan again."""
        job = self.jobs.active if self.jobs is not None else None
        if not self.space_on or self.placement(job) is None:
            raise ValueError("There is no load to move.")
        if self._moving and job["stage"] != "to_pickup":
            raise ValueError("Stop the car first, then move the load.")
        if not zone:
            job.pop("cargo_at", None)
        else:
            space, spec, plan = car_space(self.car_id()), cargo_spec(job), self.plan(job)
            if plan is None:
                raise ValueError(self.block_reason(job))
            if zone not in space:
                raise ValueError("This car doesn't have that place.")
            at = Counter({p["zone"]: p["pieces"] for p in plan})
            free = pieces_in(space, zone, spec) - at[zone]
            count = min(free, int(spec[0]) - at[zone], max(1, int(pieces or spec[0])))
            if count <= 0:
                raise ValueError(self._no_room(space, zone, spec) or "All of it is there already.")
            for other, here in sorted(at.items(), key=lambda p: -p[1]):
                if other != zone and count:
                    taken = min(here, count)
                    at[other] -= taken
                    at[zone] += taken
                    count -= taken
            job["cargo_at"] = {z: n for z, n in at.items() if n}
        self.db.set_active_contract(job)

    # --- Words ---
    def _metric(self) -> bool:
        return self.db.get_overlay_config().get("units") == "metric"

    def _liters(self, liters: float) -> str:
        if self._metric():
            return f"{liters:.0f} L"
        feet = liters / 28.3168
        return f"{max(0.1, feet):.1f} cu ft" if feet < 10 else f"{feet:.0f} cu ft"

    def _length(self, meters: float) -> str:
        return f"{meters:.1f} m" if self._metric() else f"{meters / 0.3048:.1f} ft"

    def _no_room(self, space: dict[str, dict[str, Any]], zone: str, spec: Spec) -> str:
        """Why not one more piece goes in this place, '' when one does with the place empty."""
        pieces, liters, kg, *longest = spec
        room = space[zone]
        if pieces_in(space, zone, spec) >= pieces:
            return ""
        if zone == "driver" and (liters > DRIVER_LITERS or pieces * kg > DRIVER_KG):
            return "Only something for a pocket goes with the driver."
        if longest and room["long"] and longest[0] > room["long"]:
            return f"{ZONES[zone]}: too short. It is {self._length(longest[0])} long, {self._length(room['long'])} fits."
        if liters > room["box"] + 1e-6:
            one = "One piece" if pieces > 1 else "It"
            return f"{ZONES[zone]}: too small. {one} is {self._liters(liters)}, the largest piece there is {self._liters(room['box'])}."
        return f"{ZONES[zone]}: {pieces_in(space, zone, spec)} of {pieces:.0f} pieces fit."

    def _why_not(self, job: dict[str, Any]) -> str:
        """What this load needs, what the car has, and which car of the player can take it."""
        space, spec, name = car_space(self.car_id()), cargo_spec(job), self.car_name() or "car"
        pieces, liters, _, *longest = spec
        best = max(space, key=lambda z: space[z]["box"])
        fits = sum(pieces_in(space, z, spec) for z in space)
        each = f"each of its {pieces:.0f} pieces needs" if pieces > 1 else "it needs"
        if liters > space[best]["box"] + 1e-6:
            why = f"{each} {self._liters(liters)} in one place. The largest piece your {name} takes is {self._liters(space[best]['box'])}, {WHERE[best]}."
        elif not fits:
            room = max((z for z in space if space[z]["long"]), key=lambda z: space[z]["long"], default=best)
            if longest and space[room]["long"] and longest[0] > space[room]["long"]:
                why = f"it is {self._length(longest[0])} long. Your {name} takes {self._length(space[room]['long'])} at most, {WHERE[room]}."
            else:  # long enough in one place, big enough in another
                why = f"{each} {self._liters(liters)} and {self._length(longest[0] if longest else 0)} in one place. Your {name} has no such place."
        else:
            why = f"it needs {self._liters(pieces * liters)}. Only {fits} of its {pieces:.0f} pieces fit in your {name}."
        other = next((c["name"] for c in self.garage.owned if c["catalog_id"] != self.car_id() and self.plan(job, str(c["catalog_id"]))), None)
        return f"{why[0].upper()}{why[1:]} " + (f"It fits in your {other}." if other else "None of your cars can take it.")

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
        spec = cargo_spec(job)
        return spec[0] * spec[2]

    @property
    def weight_on_board_kg(self) -> float:
        """What the load in the car weighs right now. Everything that needs it reads it here."""
        job = self.jobs.active if self.jobs is not None else None
        if not job or job.get("stage") == "to_pickup":
            return 0.0
        return self.job_kg(job)

    @property
    def weight_in_game_kg(self) -> float:
        """The same for the car in the game, where it waits for LOAD CARGO when the object does too."""
        kg = self.show.weight_kg() if self.show is not None else None
        return self.weight_on_board_kg if kg is None else kg

    # --- Jobs ---
    def _loads(self, dest_category: str, fits: bool) -> list[dict[str, str]]:
        """Every load and size for a destination that does, or doesn't, fit the current car."""
        base = CARGO_BY_DEST_CATEGORY.get(dest_category, CARGO_BY_DEST_CATEGORY["custom"])
        every = [{"cargo": t, "cargo_size": size} for t in [*base, *BIG_CARGO.get(dest_category, BIG_CARGO["custom"])] for size in sizes(t)]
        return [load for load in every if (self.plan(load) is not None) == fits]

    def pick_load(self, dest_category: str, used: set[str], rng: Any, wanted: tuple[Any, ...] = ()) -> dict[str, str]:
        """
        A load that fits the current car, not one of the titles in `used` when that can be avoided.
        `wanted`: tests for a load, the best first; the first one that leaves something counts.
        """
        loads = self._loads(dest_category, True)
        loads = next((good for test in wanted if (good := [load for load in loads if test(load)])), loads)
        titles = sorted({load["cargo"] for load in loads} - used) or sorted({load["cargo"] for load in loads})
        title = rng.choice(titles)
        return rng.choice([load for load in loads if load["cargo"] == title])

    def pick_too_big(self, dest_category: str, used: set[str], rng: Any, wanted: tuple[Any, ...] = ()) -> dict[str, str] | None:
        """A load the current car can't take, rather one that another car of the player can."""
        loads = [load for load in self._loads(dest_category, False) if load["cargo"] not in used]
        loads = next((good for test in wanted if (good := [load for load in loads if test(load)])), loads)
        cars = [str(c["catalog_id"]) for c in self.garage.owned]
        good = [load for load in loads if any(self.plan(load, car) for car in cars)]
        return rng.choice(good or loads) if loads else None

    def unmarked_titles(self) -> list[str]:
        """Unmarked parcels for the current car. The envelope goes in every car."""
        return [t for t in UNMARKED_TITLES if not self.space_on or self.plan({"cargo": t}) is not None]

    def mark(self) -> dict[str, Any]:
        """Added to a job when it is accepted: this one has to fit the car until it is done."""
        return {"cargo_load": FIT_RULES} if self.space_on else {}

    def block_reason(self, job: dict[str, Any] | None) -> str:
        """Why this job can't go in the current car ('' when it can)."""
        if not job or not self.space_on or self.plan(job) is not None:
            return ""
        if job.get("job_type") in ("passenger", "taxi"):
            return "No passenger seat in this car. Switch to a 2+ seat car in ACE."
        return f"{load_name(job)} won't fit. {self._why_not(job)}"

    def lock_reason(self) -> str:
        """Why the active job is on hold. Switching back or cancelling always clears it."""
        job = self.jobs.active if self.jobs is not None else None
        return self.block_reason(job) if job and job.get("cargo_load") == FIT_RULES else ""

    def view(self, job: dict[str, Any]) -> dict[str, Any]:
        """The job as the phone sees it, with its load plan for the current car."""
        out = {k: v for k, v in job.items() if k not in ("cargo_load", "cargo_at", "too_big")}
        out["cargo"] = load_name(job)
        if self.real is not None and "stage" in job and not job.get("car_delivery"):  # accepted, not just offered
            out["real_weight"] = self.real.view(self.job_kg(job))
        if self.visible is not None and "stage" in job:
            found = self.visible.view(job, self.car_id())
            if found:
                out["object"] = found
        if not self.space_on or job.get("car_delivery"):
            return out
        person = job.get("job_type") in ("passenger", "taxi")
        spec = cargo_spec(job)
        plan = self.plan(job)
        out["load"] = load = {
            "person": person,
            "pieces": 1 if person else int(spec[0]),
            "liters": None if person else spec[0] * spec[1],
            "kg": self.job_kg(job),
            "fits": plan is not None,
            "why": "" if plan is not None or person else self._why_not(job),
            "plan": [{**p, "label": ZONES[p["zone"]]} for p in plan or []],
        }
        if "stage" in job and not person and plan is not None:  # the player can put it somewhere else
            space, here = car_space(self.car_id()), {p["zone"]: p["pieces"] for p in plan}
            load["moved"] = chosen_plan(space, spec, job.get("cargo_at")) is not None
            load["places"] = [
                {"zone": z, "room": pieces_in(space, z, spec), "here": here.get(z, 0), "why": self._no_room(space, z, spec)} for z in space
            ]
        return out

    def space_view(self) -> dict[str, Any] | None:
        if not self.space_on:
            return None
        car = self.car_id()
        known = known_car(car)
        return {
            "name": self.car_name() or "Your car",
            "guess": known not in _RAW_SPACE and known not in _OTHER_SPACE,
            "right_hand": known in WHEEL_RIGHT,
            "weighed": self.real.weighed if self.real is not None else None,
            "zones": [
                {"zone": z, "label": ZONES[z], "liters": room["liters"], "estimate": room["how"] == "estimate", "how": room["how"]}
                for z, room in car_space(car).items()
            ],
        }

    def _refit_board(self) -> bool:
        """Keeps the routes on the courier board and swaps the cargo that can't be offered.

        Four jobs fit the current car, whatever it is. Only what is on the board beyond those
        may be too big for it.
        """
        offers, on = list(self.jobs.offers), self.space_on
        wish = self.jobs.filters.wish("courier") if self.jobs.filters is not None else None
        if not on:
            offers = [o for o in offers if not o.get("too_big")]
        ours = [o for o in offers if not o.get("car_delivery") and not o.get("unmarked")]
        locked = [o["id"] for o in ours if self.plan(o) is None] if on else []
        may_stay = set(locked[: max(0, min(TOO_BIG_JOBS, len(ours) - DEFAULT_OFFER_COUNT))])
        for i, offer in enumerate(offers):
            if offer.get("car_delivery") or offer["id"] in may_stay:
                continue
            if on:
                stale = self.plan(offer) is None
            else:
                stale = offer["cargo"] in _BIG_TITLES or "cargo_size" in offer
            if not stale:
                continue
            if offer.get("unmarked"):
                offers[i] = {**offer, "cargo": self.jobs._rng.choice(self.unmarked_titles())}
                continue
            dest = str((offer.get("dropoff") or {}).get("category") or "custom")
            used = {o["cargo"] for o in offers}
            if on:
                offers[i] = {**offer, **self.pick_load(dest, used, self.jobs._rng, wish.loads(i) if wish else ())}
                continue
            plain = {k: v for k, v in offer.items() if k != "cargo_size"}
            if offer["cargo"] in _BIG_TITLES:
                titles = CARGO_BY_DEST_CATEGORY.get(dest, CARGO_BY_DEST_CATEGORY["custom"])
                plain["cargo"] = self.jobs._rng.choice([t for t in titles if t not in used] or titles)
            offers[i] = plain
        if offers == self.jobs.offers:
            return False
        self.jobs.offers = offers
        return True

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
        self._moving = live and abs(float(car.get("speed_kmh") or 0.0)) > MOVE_MAX_KMH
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
        seen = (self.space_on, car_id, len(self.garage.owned), self.career.config["job_extras"])
        changed = seen != self._seen
        if self.jobs is not None and (changed or self._fitted is not self.jobs.offers):
            # Offers are rolled on another thread, so a fresh board is checked here as well.
            changed = self._refit_board() or changed
            self._fitted = self.jobs.offers
        self._seen = seen
        return changed
