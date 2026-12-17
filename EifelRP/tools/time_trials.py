"""
Prints every time trial: medal times, pace and pay next to courier work, and drives each one in a simulation.
Reads the road map in data/, writes nothing.   Run: python tools/time_trials.py [path to eifel_vectors.json]
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.car_catalog import CAR_TIERS  # noqa: E402
from backend.contracts import EXPRESS_AVG_KMH, compute_contract_payout  # noqa: E402
from backend.router import EifelRoadRouter  # noqa: E402
from backend.seed_pois import build_starter_pois  # noqa: E402
from backend.time_trials import MEDALS, REFERENCE, TimeTrials, medal_pay, sample  # noqa: E402


class NoSave:
    """Stands in for the database and the garage."""

    def __init__(self, tier: str) -> None:
        self.paid = 0
        self.latest_current = {
            "tier": tier, "allowed_for_jobs": True, "raw_model": "Test", "catalog_id": tier, "owned_car_name": "Test",
        }

    def get_meta_json(self, _key: str) -> None:
        return None

    def set_meta_json(self, _key: str, _value: object) -> None:
        pass

    def record_transaction(self, *, amount: float, **_rest: object) -> None:
        self.paid += amount


def frame(x: float, z: float, kmh: float, *, status: int = 2, damage: float = 0.0, model: str = "Test") -> dict:
    return {
        "connected": True, "live": True, "status_code": status, "game": {"mode": "Free Roam", "track": "Eifel"},
        "driver": {"car_model": model}, "clock": {"formatted": "12:00"},
        "car": {"x": x, "z": z, "speed_kmh": kmh, "car_damage": [0, 0, 0, 0, damage]},
    }


def drive(trials: TimeTrials, route_id: str, sec: float, side: float = 8.0) -> dict | None:
    """One run at a steady pace, weaving `side` meters off the road map. Returns the event that ended it."""
    trials.start(route_id)
    route, now, hz = trials.routes[route_id], 0.0, 20
    start = route["from"]
    for _ in range(40):
        trials.update(frame(start["x"], start["z"], 0.0), now, False)
        now += 1 / hz
    pts = sample(route["points"], 1.0)
    speed = (len(pts) - 241) / sec  # 120 m before the start line and after the finish line are not timed
    at, event = 0.0, None
    while trials.run and at < len(pts) - 2:
        (ax, az), (bx, bz) = pts[int(at)], pts[int(at) + 1]
        off = side * math.sin(at / 60.0)
        event = trials.update(frame(ax - (bz - az) * off, az + (bx - ax) * off, speed * 3.6), now, False) or event
        now += 1 / hz
        at += speed / hz
    return event


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    router = EifelRoadRouter(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "eifel_vectors.json")
    runs = wrong = 0
    worst = 0.0
    for tier in REFERENCE:
        bank = NoSave(tier)
        trials = TimeTrials(bank, bank, {"time_trials": True}, router)
        trials.make_routes(build_starter_pois())
        print(f"\n{CAR_TIERS[tier]['label']}")
        for rid, r in trials.routes.items():
            km, times, pay = r["road_m"] / 1000.0, r["times"][tier], medal_pay(r["road_m"], tier)
            courier = compute_contract_payout(r["road_m"])["base_eur"] * CAR_TIERS[tier]["payout_mult"] / (km / EXPRESS_AVG_KMH * 60.0)
            cells = []
            for medal in reversed(MEDALS):
                sec = times[medal]
                worst = max(worst, pay[medal] / (sec / 60.0) / courier)
                cells.append(f"{medal} {sec // 60}:{sec % 60:02d} {km / sec * 3600:3.0f} km/h €{pay[medal]:<4}")
                bank.paid, runs = 0, runs + 1
                had = trials.medals.get(rid, {}).get(tier, {}).get("paid", 0)
                drive(trials, rid, sec - 0.5)
                got = trials.last or {}
                wrong += trials.run is not None or got.get("medal") != medal or abs(got["sec"] - sec + 0.5) > 0.5 or had + bank.paid != pay[medal]
            print(f"  {r['name']:25}{km:5.1f} km  " + "  ".join(cells) + f"  courier €{courier:.0f}/min")
    print(f"\n{runs} simulated runs, {wrong} with the wrong medal, time or pay. Best paid minute: {worst:.0%} of courier work.")


if __name__ == "__main__":
    main()
