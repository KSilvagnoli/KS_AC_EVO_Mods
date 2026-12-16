"""Running costs and car loans, on an empty save. Run: python -m unittest discover tests
The beginner's first 20 jobs as a table: python tests/test_money.py --beginner"""

import json
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import money as money_mod
from backend.car_catalog import CAR_CATALOG
from backend.career import CareerEngine
from backend.contracts import ContractEngine
from backend.database import EifelDatabase
from backend.economy import EconomyEngine
from backend.garage import GarageEngine
from backend.money import LIVING_EUR, LOAN_TERMS, PERIOD_KM, MoneyEngine, loan_terms, premium_for, rent_for
from backend.router import EifelRoadRouter
from backend.seed_pois import build_starter_pois

MX5 = "Mazda MX-5 NA"


class World:
    """One career driven frame by frame, the way the server does it."""

    def __init__(self, folder):
        self.dir = Path(folder)
        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.x = self.now = 0.0
        self.model = MX5
        self.events = []
        self.load()

    def load(self):
        self.garage = GarageEngine(self.db)
        if not self.garage.owned:
            self.garage.buy_catalog_car("mazda_mx5_na")
        self.career = CareerEngine(self.db, self.garage, random.Random(3))
        self.money = MoneyEngine(self.db, self.garage, self.career)
        self.economy = EconomyEngine(self.db)
        self.economy.insurance = self.money

    def tick(self, step=40.0, kmh=72.0, damage=0.0, status=2):
        self.x += step
        self.now += 2.0
        frame = {
            "connected": True, "live": True, "status_code": status, "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": self.model}, "clock": {"formatted": "12:00:00"},
            "car": {"x": self.x, "z": 9999.0, "speed_kmh": kmh, "brake": 0.0, "rpms": 3000, "max_rpm": 7000,
                    "acc_g": [0, 0, 0], "fuel": 30.0, "max_fuel": 60.0, "car_damage": [0, 0, 0, 0, damage]},
        }
        self.events += self.economy.update(frame, [], now=self.now)[0]
        self.garage.update(frame)
        self.career.update(frame, [], self.now)
        event = self.money.update(frame, self.career.step_km, self.now)
        if event:
            self.events.append(event)

    def drive(self, km):
        seen = len(self.events)
        for _ in range(round(km * 25)):
            self.tick()
        return [e["kind"] for e in self.events[seen:]]

    @property
    def balance(self):
        return self.db.get_wallet()["balance"]

    def set_balance(self, eur):
        self.db.record_transaction(kind="test", amount=eur - self.balance, title="Test")

    def earn(self, eur):
        self.db.record_transaction(kind="income", amount=eur, title="Job · test")

    def paid(self, kind):
        return -sum(t["amount"] for t in self.db.list_transactions(200) if t["kind"] == kind)


class MoneyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.w = World(tmp.name)
        self.addCleanup(self.w.db.close)

    def finance(self, car="toyota_gr86", earned=20000.0, count=8):
        """Takes the smallest down payment on `car`."""
        self.w.earn(earned)
        down = self.w.money.quote(car)["offers"][0]["down"]
        self.w.money.sign(car, down, count)
        return self.w.money.state["loan"]

    # --- Numbers ---
    def test_premium_and_rent_tables(self):
        prices = [premium_for({"catalog_id": c["id"], "tier": c["tier"]}) for c in CAR_CATALOG]
        self.assertEqual(premium_for(self.w.garage.owned[0]), 120)
        self.assertEqual((min(prices), max(prices)), (112, 940))
        by_value = sorted(CAR_CATALOG, key=lambda c: c["price_eur"])
        ordered = [premium_for({"catalog_id": c["id"], "tier": c["tier"]}) for c in by_value]
        self.assertEqual(ordered, sorted(ordered))
        self.assertEqual([rent_for(n) for n in range(7)], [0, 0, 0, 40, 100, 180, 280])
        self.assertEqual(rent_for(61), 1000)

    def test_loan_arithmetic(self):
        for amount in (2000.0, 6300.0, 17340.0, 60000.0):
            for count, interest in LOAN_TERMS.items():
                t = loan_terms(amount, count)
                self.assertAlmostEqual(t["total"], amount * (1 + interest), delta=0.51)
                self.assertEqual(t["each"] * (count - 1) + t["last"], t["total"])
                self.assertEqual(t["interest"], t["total"] - amount)
                self.assertTrue(0 < t["last"] <= t["each"])

    # --- Running costs ---
    def test_bill_comes_by_distance_only(self):
        self.assertEqual(self.w.drive(1), ["costs_start"])
        for _ in range(5000):
            self.w.tick(step=0.0, kmh=0.0)  # parked for hours
            self.w.tick(step=40.0, status=3)  # paused or in a menu
        self.assertEqual(self.w.balance, 5000)
        self.assertEqual(self.w.drive(PERIOD_KM), ["bill_paid"])
        self.assertEqual(self.w.balance, 5000 - 120)
        self.w.load()  # a restart bills nothing
        self.assertEqual(self.w.drive(5), [])

    def test_rate_rises_and_falls(self):
        self.w.drive(1)
        st = self.w.money.state
        self.w.money.note_ticket(2)
        self.assertEqual(st["rate"], 120)
        self.w.money.note_crash()
        self.w.money.note_crash()  # same accident
        self.assertEqual(st["rate"], 145)
        self.w.drive(PERIOD_KM)
        self.assertEqual(st["rate"], 145)  # not a clean stretch
        self.assertAlmostEqual(self.w.paid("insurance"), 120 * 1.45, delta=2)
        self.w.drive(2 * PERIOD_KM)
        self.assertEqual(st["rate"], 105)
        self.w.drive(8 * PERIOD_KM)
        self.assertEqual(st["rate"], 60)
        for _ in range(20):
            self.w.money.note_ticket(8)
        self.assertEqual(st["rate"], 200)

    def test_insurance_pays_for_repairs(self):
        self.w.drive(1)
        self.assertEqual([self.w.money.cover(c) for c in (50, 100, 300, 1200)], [0, 0, 140, 770])
        before = self.w.balance
        for damage in (0.0, 600.0, 600.0, 0.0, 0.0, 0.0):
            self.w.tick(step=20.0, damage=damage)
        repair = next(e for e in self.w.events if e["kind"] == "repair")
        self.assertEqual(before - self.w.balance, 1200 - 770)
        self.assertIn("Insurance paid €770", repair["message"])
        self.assertEqual(self.w.money.state["rate"], 125)

    def test_a_customers_car_is_not_insured_even_when_it_is_the_same_model(self):
        w = self.w
        w.drive(1)
        before, rate = w.money.state["premium"], w.money.state["rate"]
        w.garage.borrowed_id = "mazda_mx5_na"
        w.drive(1)
        w.money.note_crash()
        self.assertEqual((w.money.state["premium"], w.money.state["rate"]), (before, rate))
        self.assertEqual(w.money.cover(1200.0), 0.0)
        w.garage.borrowed_id = None
        self.assertGreater(w.money.cover(1200.0), 0.0)

    def test_open_bill_never_grows_and_leaves_living_money(self):
        self.w.set_balance(540)
        self.assertEqual(self.w.drive(PERIOD_KM + 1), ["costs_start", "bill_open"])
        self.assertEqual(self.w.balance, 540)
        self.assertEqual(self.w.money.cover(1200), 0)
        self.assertEqual(self.w.drive(5 * PERIOD_KM), [])
        self.assertEqual(self.w.money.state["owed"], {"insurance": 120, "rent": 0})
        self.w.earn(300)
        self.assertEqual(self.w.drive(1), ["bill_paid"])
        self.assertEqual(self.w.balance, 840 - 120)
        self.assertEqual(self.w.money.cover(1200), 770)

    def test_open_bill_can_be_paid_by_hand(self):
        self.w.set_balance(-50)
        self.w.drive(PERIOD_KM + 1)
        with self.assertRaises(ValueError):
            self.w.money.pay_bill()
        self.w.set_balance(200)
        self.w.money.pay_bill()
        self.assertEqual(self.w.balance, 80)
        with self.assertRaises(ValueError):
            self.w.money.pay_bill()

    def test_rent_starts_with_the_third_car(self):
        self.w.earn(90000)
        for car in ("toyota_gr86", "hyundai_i30_n"):
            self.w.garage.buy_catalog_car(car)
        self.w.drive(PERIOD_KM + 1)
        self.assertEqual((self.w.paid("insurance"), self.w.paid("rent")), (120, 40))
        expenses = {e["key"]: e["amount"] for e in self.w.db.get_economy_summary()["expenses"]}
        self.assertEqual((expenses["insurance"], expenses["rent"]), (120, 40))

    def test_every_charge_has_its_own_notification(self):
        self.finance()
        start = len(self.w.db.list_transactions(200))
        self.w.drive(10 * PERIOD_KM + 1)
        charges = len(self.w.db.list_transactions(200)) - start
        told = [e for e in self.w.events if e["kind"] in ("bill_paid", "loan_paid", "loan_done")]
        self.assertEqual(charges, len(told))
        self.assertEqual(charges, 10 + 8)

    def test_a_notification_on_screen_delays_the_charge(self):
        self.w.drive(1)
        self.w.money.state["km"] = PERIOD_KM
        self.w.money.hold(self.w.now + 2.0)
        self.w.tick()
        self.assertEqual(self.w.paid("insurance"), 0)
        self.assertEqual(self.w.drive(0.2), ["bill_paid"])

    # --- Switches ---
    def test_switched_off_is_the_old_app(self):
        self.w.career.set_config({"running_costs": False, "loans": False})
        self.w.earn(50000)
        for car in ("toyota_gr86", "hyundai_i30_n"):
            self.w.garage.buy_catalog_car(car)
        before = self.w.balance
        self.w.money.note_ticket(8)
        self.w.money.note_crash()
        self.assertEqual(self.w.drive(3 * PERIOD_KM), [])
        self.assertEqual(self.w.balance, before)
        self.assertEqual(self.w.money.cover(1200), 0)
        self.assertEqual(self.w.money.state["rate"], 100)
        self.assertEqual(self.w.money.get_snapshot(), {"costs": None, "loan": None, "loans": None})
        self.assertTrue(self.w.money.quote("honda_s2000")["reason"])
        with self.assertRaises(ValueError):
            self.w.money.sign("honda_s2000", 3450, 8)

    def test_distance_driven_while_off_is_never_billed(self):
        self.w.drive(1)
        self.w.career.set_config({"running_costs": False})
        self.w.drive(5 * PERIOD_KM)
        self.w.career.set_config({"running_costs": True})
        self.assertEqual(self.w.drive(1), [])

    def test_switching_loans_off_gives_no_free_car_and_no_trap(self):
        loan = self.finance()
        self.w.career.set_config({"loans": False})
        self.assertIn("runs on", self.w.money.loans_off_note()["message"])
        self.assertIn("loan_paid", self.w.drive(PERIOD_KM + 1))
        self.assertIsNotNone(self.w.money.get_snapshot()["loan"])
        self.w.money.pay_off()
        self.assertEqual(self.w.paid("loan"), loan["each"] + round(6300 * 7 / 8))
        self.assertIsNone(self.w.money.state["loan"])
        self.assertIsNone(self.w.money.loans_off_note())

    # --- Loans ---
    def test_limit_follows_job_pay_not_car_sales(self):
        self.assertIn("from €2,000", self.w.money.quote("toyota_gr86")["reason"])
        self.w.db.record_transaction(kind="sale", amount=50000, title="Sold · test")
        self.assertEqual(self.w.money.loan_limit(), 0)
        self.w.earn(4000)
        quote = self.w.money.quote("toyota_gr86")
        self.assertEqual(quote["offers"][0]["down"], 5000)  # 9000 less the 4000 earned
        self.assertTrue(all(o["amount"] <= 4000 for o in quote["offers"]))
        self.w.earn(900000)
        self.assertEqual(self.w.money.loan_limit(), 60000)

    def test_signing(self):
        self.w.earn(20000)
        before = self.w.balance
        with self.assertRaises(ValueError):
            self.w.money.sign("toyota_gr86", 100, 8)  # not an offer the bank made
        car, event = self.w.money.sign("toyota_gr86", 2700, 8)
        loan = self.w.money.state["loan"]
        self.assertEqual(before - self.w.balance, 2700)
        self.assertEqual((loan["amount"], loan["total"], loan["each"]), (6300, 6615, 827))
        self.assertEqual(car["purchase_price"], 9000)
        self.assertIn("€827", event["message"])
        self.assertIn("One loan", self.w.money.quote("honda_s2000")["reason"])
        self.w.drive(8 * PERIOD_KM + 1)
        self.assertEqual(self.w.paid("loan"), 6615)
        self.assertIsNone(self.w.money.state["loan"])

    def test_down_payment_leaves_living_money(self):
        self.w.earn(20000)
        self.w.set_balance(3000)
        self.assertIn("€200 short", self.w.money.quote("toyota_gr86")["reason"])

    def test_early_payoff_saves_the_interest(self):
        self.finance()
        view = self.w.money.get_snapshot()["loan"]
        self.assertEqual((view["payoff"], view["saves"]), (6300, 315))
        self.w.drive(2 * PERIOD_KM + 1)
        before = self.w.balance
        self.w.money.pay_off()
        self.assertEqual(before - self.w.balance, 4725)  # 6 of 8 parts of 6300
        self.assertEqual(self.w.drive(2 * PERIOD_KM).count("loan_paid"), 0)

    def test_a_late_payment_is_taken_from_the_next_pay_without_a_fee(self):
        loan = self.finance()
        self.w.set_balance(700)
        self.assertIn("loan_missed", self.w.drive(PERIOD_KM + 1))
        self.assertGreaterEqual(self.w.balance, LIVING_EUR)
        self.w.earn(900)
        self.assertIn("loan_paid", self.w.drive(1))
        self.w.earn(20000)
        self.w.drive(7 * PERIOD_KM + 1)
        self.assertEqual(self.w.paid("loan"), loan["total"])

    def miss(self, times):
        kinds = []
        for _ in range(times):
            kinds += self.w.drive(PERIOD_KM + 0.4)
        return kinds

    def missed(self):
        return [e["message"] for e in self.w.events if e["kind"] == "loan_missed"]

    def test_bank_takes_the_car_after_three_misses_but_not_during_a_job(self):
        self.finance()
        self.w.set_balance(600)
        self.w.money.on_job = lambda: True
        self.miss(2)
        self.assertIn("you lose the car", self.missed()[-1])
        self.miss(2)
        self.assertIn("picking up", self.missed()[-1])
        self.assertEqual(len(self.w.garage.owned), 2)
        self.w.money.on_job = lambda: False
        self.assertIn("loan_car_taken", self.w.drive(1))
        self.assertEqual([c["name"] for c in self.w.garage.owned], [MX5])
        self.assertIsNone(self.w.money.state["loan"])
        self.assertGreaterEqual(self.w.balance, LIVING_EUR)
        self.w.earn(20000)
        self.assertIn("km of driving", self.w.money.quote("toyota_gr86")["reason"])
        self.w.drive(165)
        self.assertEqual(self.w.money.quote("toyota_gr86")["reason"], "")

    def test_the_last_car_is_never_taken(self):
        self.finance()
        self.w.garage.sell_car(next(c["id"] for c in self.w.garage.owned if c["is_starter"]))
        self.w.model = "Toyota GR86"
        self.w.set_balance(600)
        self.miss(12)
        self.assertEqual(len(self.w.garage.owned), 1)
        self.assertGreaterEqual(self.w.balance, LIVING_EUR)
        self.assertEqual(self.w.career.job_block("courier"), "")
        # All the bank ever wants is the total that was signed.
        self.assertEqual(self.w.money.get_snapshot()["loan"]["left_eur"], 6615)
        # A second car later on still brings the final warning before anything is taken.
        self.w.set_balance(5000)
        self.w.garage.buy_catalog_car("vw_golf_mk1_gti")
        self.miss(1)
        self.assertIn("you lose the car", self.missed()[-1])

    def test_selling_a_financed_car_pays_the_loan_first(self):
        loan = self.finance()
        self.w.drive(3 * PERIOD_KM + 1)
        owed = self.w.money._payoff(loan)
        before = self.w.balance
        car, event = self.w.garage.sell_car(loan["car_id"])
        self.w.money.car_sold(car, event)
        self.assertEqual(self.w.balance, before + car["resale_eur"] - owed)
        self.assertIn("paid the loan", event["message"])
        self.assertIsNone(self.w.money.state["loan"])
        self.assertEqual(self.w.money.state["break_km"], 0)

    def test_selling_a_worn_car_never_puts_the_player_in_the_red(self):
        loan = self.finance()
        self.w.career._car(next(c for c in self.w.garage.owned if c["id"] == loan["car_id"]))["wear"] = dict.fromkeys(("oil", "tyres", "brakes"), 0.0)
        self.w.garage.refresh_owned()
        self.w.set_balance(600)
        car, event = self.w.garage.sell_car(loan["car_id"])
        self.assertLess(car["resale_eur"], 6300)
        self.w.money.car_sold(car, event)
        self.assertEqual(self.w.balance, LIVING_EUR)
        self.assertIn("wrote off", event["message"])
        self.assertGreater(self.w.money.state["break_km"], 0)

    def test_buying_and_selling_on_a_loan_never_makes_money(self):
        for entry in CAR_CATALOG:
            least = money_mod.DOWN_MIN * entry["price_eur"]
            self.assertLessEqual(0.7 * entry["price_eur"] - (entry["price_eur"] - least), 0.01)

    # --- Saves ---
    def test_state_survives_a_restart(self):
        self.finance()
        self.w.drive(10)
        self.w.money.note_ticket(1)
        before = json.loads(json.dumps(self.w.money.state))
        self.w.load()
        after = self.w.money.state
        self.assertEqual((after["rate"], after["clean"], after["told"]), (115, False, True))
        self.assertAlmostEqual(after["km"], before["km"], delta=0.26)  # saved every 250 m
        self.assertEqual({**after["loan"], "km": 0}, {**before["loan"], "km": 0})

    def test_old_saves_open_and_the_original_can_still_read_ours(self):
        self.w.db.set_meta_json("career_config", {"license": False, "market": True})  # written before this update
        self.w.load()
        self.assertTrue(self.w.career.config["running_costs"] and self.w.career.config["loans"])
        self.assertFalse(self.w.career.config["license"])
        self.assertEqual(self.w.balance, 5000)
        self.finance()
        self.w.drive(PERIOD_KM + 1)
        columns = {t: [r["name"] for r in self.w.db._conn.execute(f"PRAGMA table_info({t})")] for t in ("wallet", "garage_cars", "transactions")}
        fresh = EifelDatabase(self.w.dir / "fresh.db", self.w.dir / "fresh.json")
        self.addCleanup(fresh.close)
        for table, names in columns.items():
            self.assertEqual(names, [r["name"] for r in fresh._conn.execute(f"PRAGMA table_info({table})")])
        # The original sells the car without knowing the loan: the loan goes with it.
        self.w.db.remove_garage_car(self.w.money.state["loan"]["car_id"])
        self.w.load()
        self.assertIsNone(self.w.money.state["loan"])

    # --- A beginner ---
    def test_first_20_jobs_stay_healthy(self):
        for seed in range(6):
            for careful in (True, False):
                with self.subTest(seed=seed, careful=careful), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                    rows, w = beginner(tmp, seed, careful=careful)
                    w.db.close()
                    self.assertGreaterEqual(min(r["low"] for r in rows), LIVING_EUR)
                    self.assertGreater(rows[-1]["balance"], 5000)
                    costs = w_costs(rows)
                    self.assertLess(costs, (0.04 if careful else 0.10) * rows[-1]["earned"])

    def test_first_20_jobs_with_a_loan_stay_healthy(self):
        for seed in range(6):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                rows, w = beginner(tmp, seed, loan_car="toyota_gr86")
                w.db.close()
                self.assertGreaterEqual(min(r["low"] for r in rows), LIVING_EUR)
                self.assertGreater(rows[-1]["loan"], 0)
                self.assertNotIn("loan_missed", [e["kind"] for e in w.events])


def w_costs(rows):
    return rows[-1]["insurance"] + rows[-1]["rent"]


def beginner(folder, seed, *, careful=True, loan_car=None):
    """20 courier jobs off the real board, at the base pay only. Distances are straight lines
    plus 25%, the game's own fallback without road data. Pays for gas (8 L/100 km) and for a
    mobile mechanic when a part is due. `careful=False` adds a 260 fine with 2 points every
    3rd job and a full 1,200 wreck every 7th. `loan_car` is financed as soon as the bank agrees."""
    w = World(folder)
    rng = random.Random(seed)
    jobs = ContractEngine(w.db, EifelRoadRouter(w.dir / "none.json"), rng=rng)
    pois = [{**p, "id": i + 1} for i, p in enumerate(build_starter_pois())]
    here = (2950.0, 5480.0)
    rows, sums = [], {"earned": 0.0, "km": 0.0, "low": w.balance}

    def spend(kind, eur):
        w.db.record_transaction(kind=kind, amount=-round(eur, 2), title=kind)
        sums["low"] = min(sums["low"], w.balance)

    for number in range(1, 21):
        offers = jobs.generate_offers(pois, {"connected": True, "car": {"x": here[0], "z": here[1]}})
        offer = rng.choice([o for o in offers if o["tier"] != "express"])
        mult = float(w.garage.resolve_model(w.model)["payout_mult"])
        km = offer["approach_km"] * 1.25 + offer["distance_km"]
        for _ in range(round(km * 25)):
            w.tick()
            sums["low"] = min(sums["low"], w.balance)
        w.earn(offer["base_eur"] * mult)
        sums["earned"] += offer["base_eur"] * mult
        sums["km"] += km
        here = (offer["dropoff"]["x"], offer["dropoff"]["z"])
        spend("fuel", km * 0.08 * 1.89)
        if not careful and number % 3 == 0:
            w.money.note_ticket(2)
            spend("blitzer", 260.0)
        if not careful and number % 7 == 0:
            w.money.note_crash()
            spend("repair", 1200.0 - w.money.cover(1200.0))
        car = w.money._driven_car()
        due = [p["key"] for p in w.career._car_view(car)["parts"] if p["left"] < 25.0]
        if due:
            w.career.service(car["id"], due)
        if loan_car and w.money.state["loan"] is None and w.model == MX5:
            quote = w.money.quote(loan_car)
            if not quote["reason"]:
                w.money.sign(loan_car, quote["offers"][0]["down"], 16)
                w.model = next(c["name"] for c in w.garage.owned if c["catalog_id"] == loan_car)
        sums["low"] = min(sums["low"], w.balance)
        rows.append({
            "job": number, **sums, "balance": w.balance, "rate": w.money.state["rate"], "car": w.model,
            **{k: w.paid(k) for k in ("insurance", "rent", "loan", "fuel", "service", "blitzer", "repair", "purchase")},
        })
    return rows, w


def print_beginner():
    runs = (("Careful, free starter car", {}), ("Sloppy: 6 tickets, 2 wrecks", {"careful": False}),
            ("Careful, GR86 on a loan of 16 instalments", {"loan_car": "toyota_gr86"}))
    for title, options in runs:
        print(f"\n{title}\n job     km  earned  insur.  rent   loan  other  balance  lowest  rate  car")
        for seed in range(6):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                rows, w = beginner(tmp, seed, **options)
                w.db.close()
            for r in rows if seed == 0 else rows[-1:]:
                other = sum(r[k] for k in ("fuel", "service", "blitzer", "repair", "purchase"))
                print(f"{r['job']:4} {r['km']:6.1f} {r['earned']:7.0f} {r['insurance']:7.0f} {r['rent']:5.0f} {r['loan']:6.0f} {other:6.0f} {r['balance']:8.0f} {r['low']:7.0f} {r['rate']:4}%  {r['car']}")


if __name__ == "__main__":
    if "--beginner" in sys.argv:
        print_beginner()
    else:
        unittest.main()
