"""
EifelRP — Running costs (insurance and garage rent) and car loans
==================================================================
Read-only like the rest of EifelRP. Two switches in the phone's Settings:

- "running_costs": insurance for the car being driven, and rent for every car after the
  second. Insurance pays most of a big repair bill.
- "loans": buy a dealer car with a down payment and pay the rest in instalments.

Everything is counted in distance driven live in free roam, never in real time, so coming
back after a month costs nothing. The rules that keep a career alive:

- Automatic charges only take money above `LIVING_EUR`. What can't be paid stays open and is
  taken once there is enough, or with a button.
- An open bill stops the meter, so there is never more than one. Only the cover pauses.
- A loan never costs more than the total shown before signing: no late fees.
- After `TAKE_BACK_AT` missed instalments the bank takes the financed car back, but never the
  player's last car, never during a job, and never with a debt left over.
- Switching loans off only stops new ones. An open loan runs on as signed, so the switch
  doesn't hand out a free car, and paying it off or selling the car always ends it.
"""

from __future__ import annotations

import math
from typing import Any, Callable

from backend.car_catalog import CAR_BY_ID
from backend.career import KM_PER_MI, PARKED_KMH, CareerEngine
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.telemetry import is_eifel_free_roam

PERIOD_KM = 25 * KM_PER_MI  # one bill, and one instalment, per 25 miles driven
LIVING_EUR = 500.0

# --- Insurance: per period, a base for the tier plus a share of the car's value, times the driver's rate ---
PREMIUM = {"starter": (60.0, 0.015), "street": (90.0, 0.008), "sport": (130.0, 0.005), "super": (200.0, 0.003), "gt": (300.0, 0.002)}
RATE_START = 100
RATE_MIN, RATE_MAX = 60, 200
RATE_TICKET = 10
RATE_PER_POINT = 5
RATE_CRASH = 25
CRASH_APART_KM = 1.0  # one accident can arrive as several damage spikes
COVER_EXCESS = 100.0  # the player's own share of a repair comes first
COVER_SHARE = 0.7

# --- Rent: 2 cars are free, the 3rd costs 40, the 4th 60, the 5th 80, and so on ---
FREE_CARS = 2
RENT_FIRST = 40.0
RENT_STEP = 20.0
RENT_MAX = 1000.0

# --- Loans ---
LOAN_MIN = 2000.0
LOAN_MAX = 60000.0
DOWN_MIN = 0.30  # dealers pay 70% back, so the car is worth its loan from day one
DOWN_MORE = (0.5, 0.7)
LOAN_TERMS = {8: 0.05, 16: 0.09, 24: 0.13}  # instalments: interest on the whole amount
COURIER_PAY = 4300.0  # base courier pay per period in a starter car (tests/test_money.py --beginner)
TAKE_BACK_AT = 3
LOAN_BREAK_KM = 100 * KM_PER_MI

NOTICE_GAP_SEC = 5.0  # the phone shows one notification at a time, so charges wait their turn
SAVE_EVERY_KM = 0.25


def _new_state() -> dict[str, Any]:
    return {
        "told": False,
        "rate": RATE_START,
        "clean": True,
        "km": 0.0,
        "premium": 0.0,  # insurance run up since the last bill
        "owed": None,  # {"insurance": x, "rent": y} while a bill is open
        "loan": None,
        "break_km": 0.0,  # no new loan until this is driven off
    }


def rent_for(cars: int) -> float:
    """Garage rent per period for a garage of this size."""
    extra = max(0, cars - FREE_CARS)
    return min(RENT_MAX, extra * RENT_FIRST + RENT_STEP * extra * (extra - 1) / 2)


def car_value(car: dict[str, Any]) -> float:
    paid = float(car.get("purchase_price") or 0.0)
    entry = CAR_BY_ID.get(str(car.get("catalog_id")))
    return paid if paid > 0.0 or entry is None else float(entry["price_eur"])


def premium_for(car: dict[str, Any]) -> float:
    """Insurance per period at a 100% rate."""
    base, share = PREMIUM.get(str(car.get("tier")), PREMIUM["starter"])
    return round(base + car_value(car) * share)


def loan_terms(amount: float, count: int) -> dict[str, float]:
    """What a loan costs, in whole euros. The last instalment takes the rounding."""
    total = float(round(amount * (1.0 + LOAN_TERMS[count])))
    each = float(math.ceil(total / count))
    return {"amount": amount, "count": count, "interest": total - amount, "total": total, "each": each, "last": total - each * (count - 1)}


class MoneyEngine:
    def __init__(self, db: EifelDatabase, garage: GarageEngine, career: CareerEngine) -> None:
        self.db = db
        self.garage = garage
        self.career = career
        self.state: dict[str, Any] = {**_new_state(), **(db.get_meta_json("career_money") or {})}
        loan = self.state["loan"]
        if loan and all(c["id"] != loan["car_id"] for c in garage.owned):
            self.state["loan"] = None  # sold, or the career reset, in a version that doesn't know loans
        self.on_job: Callable[[], bool] = lambda: False  # set by the app
        self._quiet_until = 0.0
        self._crash_km = CRASH_APART_KM
        self._unsaved_km = 0.0

    def _save(self) -> None:
        self._unsaved_km = 0.0
        self.db.set_meta_json("career_money", self.state)

    def reset_all(self) -> None:
        self.state = _new_state()
        self._save()

    @property
    def costs_on(self) -> bool:
        return bool(self.career.config["running_costs"])

    @property
    def loans_on(self) -> bool:
        return bool(self.career.config["loans"])

    def _balance(self) -> float:
        return float(self.db.get_wallet()["balance"])

    def _pay(self, amount: float, kind: str, title: str, detail: str, telemetry: dict[str, Any] | None) -> None:
        if amount > 0.0:
            self.career.charge(amount, kind, title, detail, telemetry)

    def _driven_car(self) -> dict[str, Any] | None:
        if self.garage.is_borrowed():
            return None  # a customer's car, even when it is the same model
        car_id = self.garage.latest_current.get("owned_car_id")
        return next((c for c in self.garage.owned if c["id"] == car_id), None)

    def hold(self, now: float) -> None:
        """Another notification is on screen: no charge until it has been read."""
        self._quiet_until = now + NOTICE_GAP_SEC

    def quiet(self, now: float) -> bool:
        return now < self._quiet_until

    # --- Insurance ---
    def note_ticket(self, points: int) -> None:
        self._raise_rate(RATE_TICKET + RATE_PER_POINT * max(0, int(points)))

    def note_crash(self) -> None:
        if self._crash_km >= CRASH_APART_KM:
            self._crash_km = 0.0
            self._raise_rate(RATE_CRASH)

    def _raise_rate(self, percent: int) -> None:
        if not self.costs_on or self._driven_car() is None:
            return
        self.state["rate"] = min(RATE_MAX, int(self.state["rate"]) + percent)
        self.state["clean"] = False
        self._save()

    @property
    def covered(self) -> bool:
        return self.costs_on and self.state["owed"] is None and self._driven_car() is not None

    def cover(self, repair_eur: float) -> float:
        """What insurance pays of this repair bill."""
        return float(round(max(0.0, repair_eur - COVER_EXCESS) * COVER_SHARE)) if self.covered else 0.0

    # --- Bills ---
    def _bill_lines(self, bill: dict[str, float]) -> str:
        names = (("insurance", "Insurance"), ("rent", "Garage rent"))
        return " · ".join(f"{label} €{bill[key]:,.0f}" for key, label in names if bill[key] > 0.0)

    def _pay_bill(self, bill: dict[str, float], telemetry: dict[str, Any] | None) -> None:
        car = self._driven_car()
        self._pay(bill["insurance"], "insurance", f"Insurance · {car['name'] if car else 'Your cars'}", f"Rate {self.state['rate']}%", telemetry)
        self._pay(bill["rent"], "rent", "Rent · Garage", f"{len(self.garage.owned)} cars, {FREE_CARS} free", telemetry)

    def _bill_due(self, telemetry: dict[str, Any]) -> dict[str, Any] | None:
        st = self.state
        st["km"] -= PERIOD_KM
        bill = {"insurance": float(round(st["premium"])), "rent": rent_for(len(self.garage.owned))}
        st["premium"] = 0.0
        total = sum(bill.values())
        event = None
        if total > 0.0 and self._balance() - total >= LIVING_EUR:
            self._pay_bill(bill, telemetry)
            event = {
                "kind": "bill_paid",
                "title": f"Bill Paid · -€{total:,.0f}",
                "message": self._bill_lines(bill),
                "icon": "€",
                "variant": "default",
            }
        elif total > 0.0:
            st["owed"] = bill
            event = {
                "kind": "bill_open",
                "title": f"Bill Open · €{total:,.0f}",
                "message": "Repairs aren't covered until it's paid.",
                "icon": "€",
                "variant": "warn",
            }
        if st["clean"]:
            st["rate"] = max(RATE_MIN, st["rate"] - (20 if st["rate"] > RATE_START else 10))
        st["clean"] = True
        return event

    def _close_bill(self, telemetry: dict[str, Any] | None) -> dict[str, Any]:
        bill = self.state["owed"]
        total = sum(bill.values())
        self.career.check_funds(total)
        self._pay_bill(bill, telemetry)
        self.state["owed"] = None
        self._save()
        return {
            "kind": "bill_paid",
            "title": f"Open Bill Paid · -€{total:,.0f}",
            "message": f"Repairs are covered again. {self._bill_lines(bill)}",
            "icon": "€",
            "variant": "clear",
        }

    def pay_bill(self, telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.costs_on or self.state["owed"] is None:
            raise ValueError("No open bill.")
        return self._close_bill(telemetry)

    # --- Loans: the offer ---
    def loan_limit(self) -> float:
        """The bank lends as much as the player's jobs have earned so far."""
        return float(math.floor(min(LOAN_MAX, self.db.get_job_income()) / 10.0) * 10)

    def _loan_block(self) -> str:
        """Why the bank won't lend at all right now ('' when it will)."""
        st = self.state
        if not self.loans_on:
            return "Car loans are switched off in Settings."
        if not self.garage.owned:
            return "Claim your free starter car first."
        if st["loan"]:
            return f"One loan at a time. Pay off your {st['loan']['name']} first."
        if st["break_km"] > 0.0:
            return f"The bank wants {st['break_km']:.1f} km of driving before it lends again."
        if self.costs_on and st["owed"]:
            return "Pay your open bill first."
        if self.loan_limit() < LOAN_MIN:
            return f"The bank lends what your jobs have earned, from €{LOAN_MIN:,.0f} up. So far: €{self.loan_limit():,.0f}."
        return ""

    def quote(self, catalog_id: str) -> dict[str, Any]:
        """Every loan on offer for a dealer car, with its full cost."""
        entry = CAR_BY_ID.get(str(catalog_id))
        if entry is None:
            raise ValueError("The bank only finances cars from the dealer.")
        price, limit = float(entry["price_eur"]), self.loan_limit()
        least = float(math.ceil(max(DOWN_MIN * price, price - limit) / 10.0) * 10)
        reason = self._loan_block()
        short = least + LIVING_EUR - self._balance()
        if not reason and short > 0.0:
            reason = f"Needs €{least:,.0f} down and €{LIVING_EUR:,.0f} left over. You are €{short:,.0f} short."
        downs = [least] + [d for d in (float(round(price * p)) for p in DOWN_MORE) if d > least and price - d >= LOAN_MIN]
        return {
            "catalog_id": entry["id"],
            "price": price,
            "limit": limit,
            "reason": reason,
            "period_km": PERIOD_KM,
            "take_back_at": TAKE_BACK_AT,
            "offers": [] if reason else [self._offer(entry, price - d, n) for d in downs for n in LOAN_TERMS],
        }

    @staticmethod
    def _offer(entry: dict[str, Any], amount: float, count: int) -> dict[str, Any]:
        terms = loan_terms(amount, count)
        pay = COURIER_PAY * float(entry["payout_mult"])
        return {"down": float(entry["price_eur"]) - amount, **terms, "pay_share": round(terms["each"] / pay, 3)}

    def sign(self, catalog_id: str, down: float, count: int, telemetry: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
        quote = self.quote(catalog_id)
        if quote["reason"]:
            raise ValueError(quote["reason"])
        offer = next((o for o in quote["offers"] if o["down"] == float(down) and o["count"] == int(count)), None)
        if offer is None:
            raise ValueError("That offer has changed. Look at the loan again.")
        left = self._balance() - offer["down"]
        if left < LIVING_EUR:
            raise ValueError(f"Keep €{LIVING_EUR:,.0f} for yourself. You are €{LIVING_EUR - left:,.0f} short.")
        car, event = self.garage.buy_catalog_car(quote["catalog_id"], telemetry=telemetry, loan_eur=offer["amount"])
        self.state["loan"] = {
            **offer, "car_id": car["id"], "name": car["name"], "price": quote["price"], "paid": 0, "late": 0, "missed": 0, "km": 0.0, "take": False,
        }
        self._save()
        event["message"] = f"{car['name']}: €{offer['each']:,.0f} every {PERIOD_KM:.0f} km."
        return car, event

    # --- Loans: paying ---
    @staticmethod
    def _instalments(loan: dict[str, Any], start: int, count: int) -> float:
        """Sum of `count` instalments from number `start` (0-based)."""
        return loan["each"] * count + (loan["last"] - loan["each"] if count and start + count == loan["count"] else 0.0)

    def _late_eur(self, loan: dict[str, Any]) -> float:
        return self._instalments(loan, loan["paid"], loan["late"])

    def _payoff(self, loan: dict[str, Any]) -> float:
        """Late instalments in full, the rest without its interest."""
        ahead = loan["count"] - loan["paid"] - loan["late"]
        return self._late_eur(loan) + float(round(loan["amount"] * ahead / loan["count"]))

    def _pay_instalments(self, count: int, telemetry: dict[str, Any] | None) -> float:
        loan = self.state["loan"]
        amount = self._instalments(loan, loan["paid"], count)
        done = loan["paid"] + count
        self._pay(amount, "loan", f"Loan · {loan['name']}", f"Instalment {done} of {loan['count']}", telemetry)
        loan.update(paid=done, late=max(0, loan["late"] - count), missed=0, take=False)
        if done == loan["count"]:
            self.state["loan"] = None
        self._save()
        return amount

    def _paid_event(self, loan: dict[str, Any], amount: float) -> dict[str, Any]:
        left = loan["count"] - loan["paid"]
        return {
            "kind": "loan_paid" if left else "loan_done",
            "title": f"Loan Payment · -€{amount:,.0f}" if left else f"Loan Paid Off · -€{amount:,.0f}",
            "message": f"{left} of {loan['count']} left on your {loan['name']}." if left else f"The {loan['name']} is all yours.",
            "icon": "€",
            "variant": "default" if left else "clear",
        }

    def _instalment_due(self, frame: dict[str, Any]) -> dict[str, Any]:
        loan = self.state["loan"]
        loan["km"] -= PERIOD_KM
        if loan["paid"] + loan["late"] < loan["count"]:
            loan["late"] += 1
        if self._balance() - self._late_eur(loan) >= LIVING_EUR:
            return self._paid_event(loan, self._pay_instalments(loan["late"], frame))
        # The phone's banner shows about 50 characters, so the news comes first.
        late = f"€{self._late_eur(loan):,.0f} late."
        loan["missed"] += 1
        if len(self.garage.owned) <= 1:
            loan["missed"] = 1  # so a second car later on still brings a warning first
            text = f"{late} You keep your only car. The bank waits for the money."
        elif loan["missed"] >= TAKE_BACK_AT:
            loan["take"] = True
            text = f"{late} The bank is picking up your {loan['name']}."
        elif loan["missed"] == TAKE_BACK_AT - 1:
            text = f"{late} Miss one more and you lose the car: {loan['name']}."
        else:
            text = f"{late} Taken once you can spare it, no extra fee."
        return {"kind": "loan_missed", "title": "Loan Payment Missed", "message": text, "icon": "!", "variant": "warn"}

    def pay_late(self, telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        loan = self.state["loan"]
        if not loan or not loan["late"]:
            raise ValueError("No late payment.")
        return self._paid_event(loan, self._pay_instalments(loan["late"], telemetry))

    def pay_off(self, telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
        loan = self.state["loan"]
        if not loan:
            raise ValueError("No open loan.")
        amount = self._payoff(loan)
        saved = self._instalments(loan, loan["paid"], loan["count"] - loan["paid"]) - amount
        self._pay(amount, "loan", f"Loan · {loan['name']}", "Paid off early", telemetry)
        self.state["loan"] = None
        self._save()
        return {
            "kind": "loan_done",
            "title": f"Loan Paid Off · -€{amount:,.0f}",
            "message": f"€{saved:,.0f} interest saved. The {loan['name']} is all yours.",
            "icon": "€",
            "variant": "clear",
        }

    # --- Loans: the car goes ---
    def _close_with_car(self, refund: float, own: float, telemetry: dict[str, Any] | None) -> tuple[float, float]:
        """The car's price goes to the loan first, then up to `own` from the account. Returns (paid, written off)."""
        loan = self.state["loan"]
        owed = self._payoff(loan)
        paid = min(owed, refund + max(0.0, own))
        if paid > 0.0:
            # Not through `charge`: the sale money covers it even when the account is in the red.
            self.db.record_transaction(
                kind="loan",
                amount=-paid,
                title=f"Loan · {loan['name']}",
                detail="Paid from the car",
                car_model=loan["name"],
                game_clock=str(((telemetry or {}).get("clock") or {}).get("formatted") or ""),
            )
        if paid < owed:
            self.state["break_km"] = LOAN_BREAK_KM
        self.state["loan"] = None
        self._save()
        return paid, owed - paid

    def car_sold(self, car: dict[str, Any], event: dict[str, Any], telemetry: dict[str, Any] | None = None) -> None:
        """The player sold a car. A financed one pays its loan first; the notification says so."""
        loan = self.state["loan"]
        if not loan or loan["car_id"] != car["id"]:
            return
        refund = float(car["resale_eur"])
        paid, written_off = self._close_with_car(refund, self._balance() - refund - LIVING_EUR, telemetry)
        net = refund - paid
        event["title"] = f"Sold · {'+' if net >= 0 else '-'}€{abs(net):,.0f}"
        event["message"] = f"€{refund:,.0f} for the car, €{paid:,.0f} paid the loan."
        if written_off > 0.0:
            event["message"] += f" The bank wrote off €{written_off:,.0f}."

    def _take_back(self, frame: dict[str, Any]) -> dict[str, Any]:
        loan = self.state["loan"]
        car, _ = self.garage.sell_car(loan["car_id"], telemetry=frame)
        self.career.forget_car(car["id"])
        refund = float(car["resale_eur"])
        paid, _ = self._close_with_car(refund, 0.0, frame)
        self.state["break_km"] = LOAN_BREAK_KM
        self._save()
        rest = f"€{refund - paid:,.0f} left over is yours." if refund > paid else "You owe nothing more."
        return {
            "kind": "loan_car_taken",
            "title": "Bank Took the Car Back",
            "message": f"{rest} The {loan['name']} went for €{refund:,.0f}.",
            "icon": "!",
            "variant": "warn",
        }

    def loans_off_note(self) -> dict[str, Any] | None:
        """Said when loans are switched off while one is open."""
        loan = self.state["loan"]
        if not loan:
            return None
        return {
            "kind": "loan_runs_on",
            "title": "No New Loans",
            "message": f"Your open loan runs on as signed: {loan['name']}.",
            "icon": "€",
            "variant": "default",
        }

    # --- Live update ---
    def update(self, frame: dict[str, Any], km: float, now: float) -> dict[str, Any] | None:
        """`km` was just driven live. At most one thing happens per call, so each gets its notification."""
        st, loan = self.state, self.state["loan"]
        if not (is_eifel_free_roam(frame) and int(frame.get("status_code", 0)) == 2 and frame.get("car")) or not self.garage.owned:
            return None
        if km > 0.0:
            self._crash_km += km
            st["break_km"] = max(0.0, st["break_km"] - km)
            if self.costs_on and st["owed"] is None:
                st["km"] += km
                car = self._driven_car()
                if car is not None:
                    st["premium"] += premium_for(car) * st["rate"] / 100.0 * km / PERIOD_KM
            if loan:
                loan["km"] += km
            self._unsaved_km += km
            if self._unsaved_km >= SAVE_EVERY_KM:
                self._save()
        if self.quiet(now):
            return None
        event = self._next_event(frame)
        if event:
            self._save()
            self.hold(now)
        return event

    def _next_event(self, frame: dict[str, Any]) -> dict[str, Any] | None:
        st, loan = self.state, self.state["loan"]
        if self.costs_on and not st["told"]:
            st["told"] = True
            return {
                "kind": "costs_start",
                "title": "Insurance & Rent",
                "message": f"Billed every {PERIOD_KM:.0f} km of driving. See EifelBank.",
                "icon": "€",
                "variant": "default",
            }
        if loan:
            if loan["km"] >= PERIOD_KM:
                return self._instalment_due(frame)
            if loan["late"] and self._balance() - self._late_eur(loan) >= LIVING_EUR:
                return self._paid_event(loan, self._pay_instalments(loan["late"], frame))
            if loan["take"] and len(self.garage.owned) > 1 and not self.on_job():
                driving = self.garage.latest_current.get("owned_car_id") == loan["car_id"]
                if not driving or float(frame["car"].get("speed_kmh") or 0.0) < PARKED_KMH:
                    return self._take_back(frame)
        if self.costs_on:
            if st["km"] >= PERIOD_KM:
                return self._bill_due(frame)
            if st["owed"] and self._balance() - sum(st["owed"].values()) >= LIVING_EUR:
                return self._close_bill(frame)
        return None

    # --- What the phone sees ---
    def get_snapshot(self) -> dict[str, Any]:
        st, loan = self.state, self.state["loan"]
        car = self._driven_car()
        cars = len(self.garage.owned)
        costs = None
        if self.costs_on and cars:
            costs = {
                "next_km": round(max(0.0, PERIOD_KM - st["km"]), 2),
                "period_km": PERIOD_KM,
                "run_up": round(st["premium"]),
                "rate": st["rate"],
                "rate_min": RATE_MIN,
                "rate_max": RATE_MAX,
                "car": {"name": car["name"], "premium": round(premium_for(car) * st["rate"] / 100.0)} if car else None,
                "cars": cars,
                "free_cars": FREE_CARS,
                "rent": rent_for(cars),
                "rent_next": rent_for(cars + 1) - rent_for(cars),
                "owed": {**st["owed"], "total": sum(st["owed"].values())} if st["owed"] else None,
                "excess": COVER_EXCESS,
                "cover_share": COVER_SHARE,
                "premium": PREMIUM,
            }
        view = None
        if loan:
            left = loan["count"] - loan["paid"]
            payoff = self._payoff(loan)
            rest = self._instalments(loan, loan["paid"], left)
            view = {
                **{k: loan[k] for k in ("car_id", "name", "price", "down", "amount", "interest", "total", "count", "each", "paid", "late")},
                "left_eur": rest,
                "late_eur": self._late_eur(loan),
                "next_eur": self._instalments(loan, loan["paid"] + loan["late"], 1) if left > loan["late"] else 0.0,
                "next_km": round(max(0.0, PERIOD_KM - loan["km"]), 2),
                "payoff": payoff,
                "saves": rest - payoff,
                "only_car": cars <= 1,
                "living": LIVING_EUR,
                "take_back_at": TAKE_BACK_AT,
            }
        return {
            "costs": costs,
            "loan": view,
            "loans": {"limit": self.loan_limit(), "reason": self._loan_block(), "living": LIVING_EUR, "down_min": DOWN_MIN} if self.loans_on else None,
        }
