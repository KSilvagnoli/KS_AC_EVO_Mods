"""
EifelRP — Your own company: drivers who earn while you drive
=============================================================
Switch "company" in Settings. Founded once, for a price, after a good stretch of career.

A hired driver takes one of the player's own cars and works until called back. Everything is counted in the
distance the player drives live in free roam, like the bills in `money.py`: parked, paused or closed, nobody
earns. The rules that keep it fair:

- Wages come out of what the driver brought in, before anything is paid out. A payment is never below zero, so
  apart from the founding price nothing here can take money.
- The car wears by the normal rules, and the driver brings it back as soon as a part is due.
- Driving a car that is out ends that trip, with pay up to there. The player is never locked out of a car.
- Payments have their own kind, so they don't count as the player's job income (bank limit, founding).
"""

from __future__ import annotations

from typing import Any

from backend.car_catalog import tier_info
from backend.career import PARTS, SERVICE_DUE_PCT, CareerEngine
from backend.money import PERIOD_KM
from backend.telemetry import is_eifel_free_roam

META_KEY = "company"
KIND = "company"

# --- Founding: the numbers of the rank "Green Hell Pro" in phone.js, and a price ---
NEED_INCOME = 45000.0
NEED_JOBS = 20
PRICE = 10000.0

# --- Work ---
DAY_KM = PERIOD_KM  # a working day is 25 miles of the player's own driving
DAY_TAKE = 400.0  # what an average driver brings in per day with a starter car, after gas and insurance
CAR_KM_SHARE = 0.5  # the driver's distance per km of the player
MAX_OUT = 3
SAVE_EVERY_KM = 0.25

DRIVERS: dict[str, dict[str, Any]] = {
    "nina": {"name": "Nina Brandt", "about": "Passed her test last year. Very keen.", "skill": 0.85, "wage": 110.0},
    "emre": {"name": "Emre Yilmaz", "about": "Drove a taxi in Cologne for ten years.", "skill": 1.0, "wage": 160.0},
    "gisela": {"name": "Gisela Roth", "about": "Retired bus driver. Never late.", "skill": 1.1, "wage": 190.0},
    "kai": {"name": "Kai Lorenz", "about": "Knows every road and every radar.", "skill": 1.25, "wage": 240.0},
}


def day_take(tier: str) -> float:
    """What an average driver brings in per day with a car of this class."""
    return DAY_TAKE * float(tier_info(tier)["payout_mult"])


class Company:
    def __init__(self, db: Any, garage: Any, career: CareerEngine) -> None:
        self.db = db
        self.garage = garage
        self.career = career
        self._news: list[dict[str, Any]] = []
        self._unsaved_km = 0.0
        self._load(db.get_meta_json(META_KEY) or {})
        if self.founded and db.get_job_income() < self.founded:
            self._load({})  # the career was reset in a version that doesn't know companies

    def _load(self, saved: dict[str, Any]) -> None:
        self.founded = float(saved.get("founded") or 0.0)  # the job income at that time
        self.out: dict[str, dict[str, Any]] = saved.get("out") or {}  # driver -> car_id, car, tier, km since the last pay
        self.day_km = float(saved.get("day_km") or 0.0)
        self.earned = float(saved.get("earned") or 0.0)

    def _save(self) -> None:
        self._unsaved_km = 0.0
        self.db.set_meta_json(META_KEY, {"founded": self.founded, "out": self.out, "day_km": self.day_km, "earned": self.earned})

    def reset_all(self) -> None:
        self._news = []
        self._load({})
        self._save()

    @property
    def on(self) -> bool:
        return bool(self.career.config["company"])

    # --- Founding ---
    def jobs_done(self) -> int:
        quests = sum(q["status"] == "completed" for q in self.db.get_quest_states().values())
        return int(self.db.get_contract_stats(kind="all")["completed"]) + quests

    def found(self, telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.on:
            raise ValueError("Your company is switched off in Settings.")
        if self.founded:
            raise ValueError("You already have a company.")
        income = self.db.get_job_income()
        if income < NEED_INCOME or self.jobs_done() < NEED_JOBS:
            raise ValueError(f"First earn €{NEED_INCOME:,.0f} with jobs and finish {NEED_JOBS} of them.")
        self.career.charge(PRICE, KIND, "Company · Founded", "Registration and a desk in Nürburg", telemetry)
        self.founded = income
        self._save()
        return self._event("Company Founded", "Send out your first driver.")

    # --- Trips ---
    @staticmethod
    def _event(title: str, message: str, variant: str = "default", paid: float = 0.0) -> dict[str, Any]:
        return {"title": title, "message": message, "icon": "€" if paid else "🔑", "variant": variant, "paid": paid}

    def out_with(self, car_id: int) -> str:
        """The name of the driver who has this car, or ''."""
        return next((DRIVERS[d]["name"] for d, trip in self.out.items() if trip["car_id"] == int(car_id)), "")

    def check_sale(self, car_id: int) -> None:
        name = self.out_with(car_id)
        if name:
            raise ValueError(f"{name} is out with this car. Call them back first.")

    def car_block(self, car: dict[str, Any]) -> str:
        """Why a driver can't take this car ('' when they can)."""
        name = self.out_with(car["id"])
        if name:
            return f"Out with {name}"
        if car["id"] == self.garage.latest_current.get("owned_car_id") and not self.garage.is_borrowed():
            return "You are driving it"
        if self.career.config["servicing"] and min(self.career._car(car)["wear"].values()) <= SERVICE_DUE_PCT:
            return "Needs service first"
        return ""

    def send(self, driver: str, car_id: int) -> dict[str, Any]:
        if not self.on or not self.founded:
            raise ValueError("You need a company first.")
        if driver not in DRIVERS or driver in self.out:
            raise ValueError("This driver is already out.")
        if len(self.out) >= MAX_OUT:
            raise ValueError(f"{MAX_OUT} drivers can be out at the same time.")
        car = next((c for c in self.garage.owned if c["id"] == int(car_id)), None)
        if car is None:
            raise ValueError("Owned vehicle not found.")
        block = self.car_block(car)
        if block:
            raise ValueError(f"{car['name']}: {block}.")
        self.out[driver] = {"car_id": car["id"], "car": car["name"], "tier": car["tier"], "km": 0.0}
        self._save()
        return self._event("Driver Out", f"{DRIVERS[driver]['name']} took your {car['name']}.")

    def call_back(self, driver: str, telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        if driver not in self.out:
            raise ValueError("This driver isn't out.")
        return self._end(driver, "", telemetry)

    def close_day(self, telemetry: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """The switch went off: everyone is paid and comes home."""
        if not self.out:
            return None
        paid = self._pay(list(self.out), telemetry)
        self.out, self.day_km = {}, 0.0
        self._save()
        self.career._save("cars")
        return self._event("Drivers Are Home", f"All your cars are free. +€{paid:,.0f}.", paid=paid)

    def _end(self, driver: str, why: str, telemetry: dict[str, Any] | None) -> dict[str, Any]:
        paid = self._pay([driver], telemetry)
        trip = self.out.pop(driver)
        if not self.out:
            self.day_km = 0.0
        self._save()
        self.career._save("cars")
        self.garage.refresh_owned()
        text = why or f"Your {trip['car']} is free."
        return self._event(
            f"{DRIVERS[driver]['name'].split()[0]} Is Back" + (f" · +€{paid:,.0f}" if paid else ""), text, "warn" if why else "default", paid
        )

    # --- Money ---
    @staticmethod
    def _account(driver: str, trip: dict[str, Any]) -> tuple[float, float]:
        """(brought in, wage) since the last pay. The wage is never more than what came in."""
        share, who = trip["km"] / DAY_KM, DRIVERS[driver]
        take = float(round(day_take(trip["tier"]) * who["skill"] * share))
        return take, min(take, float(round(who["wage"] * share)))

    def _pay(self, drivers: list[str], telemetry: dict[str, Any] | None) -> float:
        """Pays out what these drivers earned after their wages. Never below zero."""
        rows = [(d, *self._account(d, self.out[d])) for d in drivers]
        paid = sum(take - wage for _, take, wage in rows)
        for d in drivers:
            self.out[d]["km"] = 0.0
        if paid > 0.0:
            self.earned += paid
            self.db.record_transaction(
                kind=KIND,
                amount=paid,
                title=f"Company · {' & '.join(DRIVERS[d]['name'].split()[0] for d in drivers)}",
                detail=f"Brought in €{sum(r[1] for r in rows):,.0f}, wages €{sum(r[2] for r in rows):,.0f}",
                car_model=self.out[drivers[0]]["car"] if len(drivers) == 1 else "",
                game_clock=str(((telemetry or {}).get("clock") or {}).get("formatted") or ""),
            )
        return paid

    # --- Live update ---
    def update(self, frame: dict[str, Any], km: float, quiet: bool) -> dict[str, Any] | None:
        """`km` was just driven live. At most one event per call, and none while another notification is up."""
        if self.out and not self.on:
            return self.close_day(frame)
        if self.out and km > 0.0 and is_eifel_free_roam(frame):
            self._drive(frame, km)
        if quiet:
            return None
        if self._news:
            return self._news.pop(0)
        if self.out and self.day_km >= DAY_KM:
            self.day_km = 0.0
            wages = sum(self._account(d, trip)[1] for d, trip in self.out.items())
            paid = self._pay(list(self.out), frame)
            self._save()
            return self._event(f"Payday · +€{paid:,.0f}", f"From your drivers, after €{wages:,.0f} in wages.", paid=paid)
        return None

    def _drive(self, frame: dict[str, Any], km: float) -> None:
        mine = None if self.garage.is_borrowed() else self.garage.latest_current.get("owned_car_id")
        self.day_km += km
        for driver, trip in list(self.out.items()):
            car = next((c for c in self.garage.owned if c["id"] == trip["car_id"]), None)
            if car is None:
                self._news.append(self._end(driver, f"The {trip['car']} is no longer yours.", frame))
                continue
            if car["id"] == mine:
                self._news.append(self._end(driver, f"You took the {trip['car']}.", frame))
                continue
            trip["km"] += km
            if self.career.config["servicing"]:
                due = self.career._wear(car, km * CAR_KM_SHARE, 0.0, {})
                if due:
                    self._news.append(self._end(driver, f"{due[0]['title']} on your {trip['car']}.", frame))
        self._unsaved_km += km
        if self._unsaved_km >= SAVE_EVERY_KM:
            self._save()

    # --- What the phone sees ---
    def _wear_eur(self, car: dict[str, Any]) -> float:
        """What a day's wear costs at a garage."""
        if not self.career.config["servicing"]:
            return 0.0
        prices = self.career.service_prices(car)
        return float(round(sum(prices[p] * DAY_KM * CAR_KM_SHARE / spec["life_km"] for p, spec in PARTS.items())))

    def get_snapshot(self) -> dict[str, Any]:
        if not self.on:
            return {"on": False}
        return {
            "on": True,
            "founded": bool(self.founded),
            "need": None if self.founded else {
                "price": PRICE, "income": NEED_INCOME, "have_income": self.db.get_job_income(), "jobs": NEED_JOBS, "have_jobs": self.jobs_done(),
            },
            "day": {"km": DAY_KM, "next_km": round(max(0.0, DAY_KM - self.day_km), 2)},
            "earned": self.earned,
            "max_out": MAX_OUT,
            "drivers": [
                {"id": d, **who, "out": None if d not in self.out else {**self.out[d], "so_far": (a := self._account(d, self.out[d]))[0] - a[1]}}
                for d, who in DRIVERS.items()
            ],
            "cars": [
                {"id": c["id"], "name": c["name"], "take": day_take(c["tier"]), "wear": self._wear_eur(c), "block": self.car_block(c)}
                for c in self.garage.owned
            ] if self.founded else [],
        }
