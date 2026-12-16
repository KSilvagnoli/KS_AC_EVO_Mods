"""
EifelRP — Car delivery: drive a customer's car from A to B
===========================================================
EifelRP can't put the player in a car, it only sees which one they drive. So a job names a
model, the player picks it in the game's own garage, and the job starts when the telemetry
shows that model stopped at the pickup.

The rules:
- Only road cars. Race cars and single-seaters travel on a trailer. Customers trust the
  player with cars from one tier below their best car up to one tier above it.
- EifelRP can't know which cars the player has in ACE. "Don't have it" is remembered (until
  they are seen driving it), and cars known to be there come up three times as often.
- The job needs the named model and nothing else. An own car is only needed to have a
  career at all, so the free starter has to be claimed first.
- Pay is the courier price times the multiplier of the customer's car, not the player's.
- From the keys to the drop-off the car is the customer's, even when the player owns the same
  model: no odometer, wear, job count or load gas goes on the player's own car.
- Only damage done on the way counts. Repairs the player paid for on the way come off the
  bill again. Under 5 points nothing is charged, and the pay never goes below zero.
- Another car puts the job on hold. The named model picks it up again, wherever that is.
"""

from __future__ import annotations

import random
from typing import Any

from backend.car_catalog import CAR_CATALOG
from backend.cargo import _RAW_SPACE
from backend.contracts import CLEAN_DAMAGE_LIMIT, _round10, compute_contract_payout
from backend.night_work import job_bonus

TRAILER_ONLY = ("race", "single")
KNOWN_CAR_WEIGHT = 3.0
DAMAGE_EUR_PER_PT = 5.0  # times the car's pay multiplier. Paying for ACE's own repair is 2.50
MIN_DELIVERY_M = 2000.0
OFFER_COUNT = 2

ROAD_CARS = [c for c in CAR_CATALOG if _RAW_SPACE[c["id"]][0] not in TRAILER_ONLY]
CUSTOMERS = (
    ("Frau Krämer", "It has to be there today."),
    ("Dr. Klaus B.", "Please don't move the seat too far."),
    ("Autohaus Müllenbach", "The buyer is waiting for it."),
    ("Elena K.", "I will look at every panel."),
    ("Holger from Breidscheid", "My wife doesn't know yet. Drive carefully."),
    ("Ringwerk Motors", "Fresh from our workshop."),
    ("Viktor L.", "Not a scratch, and no detours."),
    ("Petra from Herschbroich", "It has a temper when it's cold."),
)


def pick_cars(
    best_rank: int, missing: set[str], known: set[str], count: int, rng: random.Random, taken: set[str] = frozenset()
) -> list[dict[str, Any]]:
    """Different cars for the next offers. Fewer than `count` when the player lacks the rest."""
    have = [c for c in ROAD_CARS if c["id"] not in missing and c["id"] not in taken and c["tier_rank"] <= best_rank + 1]
    pool = [c for c in have if c["tier_rank"] >= best_rank - 1]
    if len(pool) < count:
        pool = have
    picked: list[dict[str, Any]] = []
    while pool and len(picked) < count:
        car = rng.choices(pool, [KNOWN_CAR_WEIGHT if c["id"] in known else 1.0 for c in pool])[0]
        picked.append(car)
        pool.remove(car)
    return picked


def terms(car: dict[str, Any], road_m: float, approach_m: float, rng: random.Random) -> dict[str, Any]:
    """Everything on an offer that depends on the car."""
    pay = compute_contract_payout(road_m, approach_m)
    mult = float(car["payout_mult"])
    base, clean = _round10(pay["base_eur"] * mult), _round10(pay["clean_bonus_eur"] * mult)
    customer, quote = rng.choice(CUSTOMERS)
    return {
        "cargo": car["name"],
        "tier": "delivery",
        "base_eur": base,
        "clean_bonus_eur": clean,
        "time_bonus_eur": 0.0,
        "max_eur": base + clean,
        "target_sec": None,
        "car_delivery": {
            "catalog_id": car["id"],
            "name": car["name"],
            "car_tier": car["tier"],
            "tier_code": car["tier_code"],
            "tier_label": car["tier_label"],
            "year": car["year"],
            "power_hp": car["power_hp"],
            "customer": customer,
            "quote": quote,
            "eur_per_pt": round(DAMAGE_EUR_PER_PT * mult, 2),
            "repaired": 0.0,
        },
    }


def damage_bill(job: dict[str, Any]) -> float:
    """What the customer takes off the pay for damage that is still on the car."""
    deal = job["car_delivery"]
    points = float(job.get("damage_taken") or 0.0) - float(deal.get("repaired") or 0.0)
    if points < CLEAN_DAMAGE_LIMIT:
        return 0.0
    return min(float(round(points * float(deal["eur_per_pt"]))), float(job["base_eur"]) + job_bonus(job))
