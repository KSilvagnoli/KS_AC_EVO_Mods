"""
EifelRP — Night work: late jobs pay more, and some parcels have no name on them
================================================================================
All times are the game's own clock, read from the telemetry.

The rules:
- Night is 22:00 to 06:00. Courier jobs, car deliveries and passenger rides then pay 25% of
  their base pay on top. NurbTaxi keeps its fixed price.
- The whole job counts as night work when it is night at the moment it is accepted or at the
  moment it is picked up. What the card promised stays promised: a job taken at 05:50 and
  finished at 06:20 pays the bonus. Picking up before 22:00 and arriving after it does not.
- Unmarked parcels are only offered at night. They pay half as much again as the same trip
  with a normal parcel, and nothing at all when the time runs out.
- The time limit starts at the pickup and is worked out from the route (`fair_limit_sec`).
"""

from __future__ import annotations

import math
from typing import Any

from backend.contracts import _round10, compute_contract_payout
from backend.telemetry import is_eifel_free_roam

NIGHT_FROM_H, NIGHT_TO_H = 22, 6
NIGHT_PCT = 25
NIGHT_JOBS = ("courier", "passenger")

UNMARKED_PAY = 1.5
UNMARKED_COUNT = 2

# Time limit: the route at legal speeds, then some air. Open roads allow 100 km/h, but their
# bends don't, so 80 is what a careful driver averages there. Near a speed camera its own
# limit counts. The road map itself carries no speed limits.
OPEN_ROAD_KMH = 80.0
CAMERA_ZONE_M = 400.0
TURN_SEC = 6.0
LIMIT_SLACK = 1.15
LIMIT_EXTRA_SEC = 30.0
LIMIT_STEP_SEC = 15


def is_night(telemetry: dict[str, Any] | None) -> bool:
    """False as well when no free roam is running: the clock means nothing in the menus."""
    if not is_eifel_free_roam(telemetry):
        return False
    try:
        hour = int((telemetry.get("clock") or {})["hour"])
    except (KeyError, TypeError, ValueError):
        return False
    return hour >= NIGHT_FROM_H or hour < NIGHT_TO_H


def bonus_eur(base_eur: float) -> float:
    """In steps of 10, halves up: the phone works out the same number for the offer card."""
    return float(math.floor(base_eur * NIGHT_PCT / 100.0 / 10.0 + 0.5) * 10)


def job_bonus(job: dict[str, Any]) -> float:
    """The night bonus an accepted job carries."""
    return float((job.get("night") or {}).get("eur") or 0.0)


def legal_sec(route: dict[str, Any], road_m: float, pois: list[dict[str, Any]]) -> float:
    """How long the route takes at legal speeds."""
    cameras = [
        (float(p["x"]), float(p["z"]), float(p["speed_limit_kmh"]))
        for p in pois
        if p.get("category") == "blitzer" and p.get("speed_limit_kmh")
    ]
    points = route.get("points") or []
    length = sec = 0.0
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        step = math.hypot(bx - ax, bz - az)
        mx, mz = (ax + bx) / 2.0, (az + bz) / 2.0
        kmh = min([OPEN_ROAD_KMH, *(lim for x, z, lim in cameras if math.hypot(x - mx, z - mz) <= CAMERA_ZONE_M)])
        length += step
        sec += step / (kmh / 3.6)
    # The drawn line cuts corners, and without map data it is a straight one.
    sec = sec * road_m / length if length > 0.0 else road_m / (OPEN_ROAD_KMH / 3.6)
    return sec + TURN_SEC * len(route.get("maneuvers") or [])


def fair_limit_sec(route: dict[str, Any], road_m: float, pois: list[dict[str, Any]]) -> int:
    sec = legal_sec(route, road_m, pois) * LIMIT_SLACK + LIMIT_EXTRA_SEC
    return int(math.ceil(sec / LIMIT_STEP_SEC) * LIMIT_STEP_SEC)


def terms(route: dict[str, Any], road_m: float, approach_m: float, pois: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything on an unmarked offer except the parcel itself."""
    pay = compute_contract_payout(road_m, approach_m)
    base = _round10(pay["base_eur"] * UNMARKED_PAY)
    return {
        "tier": "unmarked",
        "unmarked": True,
        "base_eur": base,
        "clean_bonus_eur": pay["clean_bonus_eur"],
        "time_bonus_eur": 0.0,
        "max_eur": base + pay["clean_bonus_eur"],
        "target_sec": fair_limit_sec(route, road_m, pois),
    }
