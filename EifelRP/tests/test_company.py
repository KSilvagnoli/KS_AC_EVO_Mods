"""Your own company, on an empty save. Run: python -m unittest discover tests
What the drivers earn against driving yourself: python tests/test_company.py --sums"""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.car_catalog import CAR_TIERS, base_car
from backend.cargo_layout import MENU_NAMES
from backend.career import MOBILE_SURCHARGE
from backend.company import DAY_KM, DRIVERS, MAX_OUT, NEED_INCOME, NEED_JOBS, PRICE, Company, day_take
from backend.money import COURIER_PAY, LIVING_EUR, PERIOD_KM
from tests.test_money import World

GR86, S2000, E30 = "toyota_gr86", "honda_s2000", "bmw_m3_e30_evo"


class CompanyWorld(World):
    """Adds the company to the career of the money tests, in the order of the server."""

    def load(self):
        super().load()
        self.company = Company(self.db, self.garage, self.career)

    def tick(self, **kw):
        bills = len(self.events)
        super().tick(**kw)
        if len(self.events) > bills:
            self.money.hold(self.now)
        frame = {
            "connected": True, "live": True, "status_code": kw.get("status", 2), "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": self.model}, "car": {"x": self.x, "z": 9999.0}, "clock": {"formatted": "12:00:00"},
        }
        event = self.company.update(frame, self.career.step_km, self.money.quiet(self.now))
        if event:
            self.events.append({"kind": "company", **event})
            self.money.hold(self.now)

    def news(self, km):
        seen = len(self.events)
        self.drive(km)
        return [e for e in self.events[seen:] if e["kind"] == "company"]

    def car(self, catalog_id):
        return next(c for c in self.garage.owned if c["catalog_id"] == catalog_id)


class CompanyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.w = CompanyWorld(tmp.name)
        self.addCleanup(self.w.db.close)

    def jobs(self, count):
        self.w.company.jobs_done = lambda: count

    def start(self, *cars):
        """A founded company and these cars. Insurance and rent are off, so only drivers move money."""
        self.w.earn(NEED_INCOME + 100000)
        self.jobs(NEED_JOBS)
        for car in cars or (GR86,):
            self.w.garage.buy_catalog_car(car)
        self.w.career.set_config({"running_costs": False})
        self.w.company.found()
        self.w.drive(0.1)

    def send(self, driver="emre", car=GR86):
        return self.w.company.send(driver, self.w.car(car)["id"])

    # --- Founding ---
    def test_founding_needs_income_jobs_and_the_price(self):
        c = self.w.company
        self.jobs(NEED_JOBS)
        self.w.db.record_transaction(kind="sale", amount=200000.0, title="Sold · test")
        with self.assertRaises(ValueError):
            c.found()  # car sales are no job income
        self.w.earn(NEED_INCOME)
        self.jobs(NEED_JOBS - 1)
        with self.assertRaises(ValueError):
            c.found()
        self.jobs(NEED_JOBS)
        self.w.set_balance(PRICE - 1)
        with self.assertRaises(ValueError):
            c.found()
        self.w.set_balance(PRICE)
        c.found()
        self.assertEqual(self.w.balance, 0)
        with self.assertRaises(ValueError):
            c.found()

    def test_jobs_come_from_the_career(self):
        self.assertEqual(self.w.company.jobs_done(), 0)
        self.w.db.mark_quest_completed("q_marco_parts_circuit")
        self.assertEqual(self.w.company.jobs_done(), 1)

    def test_nothing_works_without_a_company(self):
        self.w.earn(20000)
        self.w.garage.buy_catalog_car(GR86)
        with self.assertRaises(ValueError):
            self.send()

    # --- The sums ---
    def test_every_driver_and_car_leaves_a_profit(self):
        """Also after the mobile mechanic has put right what the trip wore down."""
        self.start()
        for tier in CAR_TIERS:
            wear = self.w.company._wear_eur({"id": f"new-{tier}", "tier": tier, "km_driven": 0.0}) * MOBILE_SURCHARGE
            for who in DRIVERS.values():
                with self.subTest(tier=tier, who=who["name"]):
                    self.assertGreater(day_take(tier) * who["skill"] - who["wage"], wear)

    def test_all_drivers_stay_well_below_driving_yourself(self):
        for tier in CAR_TIERS:
            own = COURIER_PAY * CAR_TIERS[tier]["payout_mult"]
            self.assertLess(best_day(tier), 0.25 * own)
        self.assertLess(best_day("gt"), 0.5 * COURIER_PAY)  # three GT cars out while driving the free starter

    # --- Earning ---
    def test_payday_comes_by_distance_only(self):
        self.start()
        self.send()
        before = self.w.balance
        for _ in range(5000):
            self.w.tick(step=0.0, kmh=0.0)  # parked for hours
            self.w.tick(step=40.0, status=3)  # paused or in a menu
        self.assertEqual(self.w.balance, before)
        events = self.w.news(DAY_KM + 0.2)
        self.assertEqual(len(events), 1)
        self.assertIn("Payday", events[0]["title"])
        paid = round(day_take("street")) - 160
        self.assertAlmostEqual(self.w.balance - before, paid, delta=2)
        self.assertEqual(self.w.balance - before, events[0]["paid"])
        self.w.load()  # a restart pays nothing
        self.assertEqual(self.w.news(5), [])
        self.assertAlmostEqual(self.w.balance - before, paid, delta=2)

    def test_the_balance_never_drops_and_never_needs_money(self):
        self.start(GR86, S2000, E30)
        self.w.set_balance(-250.0)  # in the red after a ticket
        for d, car in zip(("nina", "emre", "kai"), (GR86, S2000, E30)):
            self.send(d, car)
        low = self.w.balance
        for step in range(400):
            self.w.tick(step=70.0)
            if step % 37 == 0 and "nina" in self.w.company.out:
                self.w.company.call_back("nina")  # tiny trips round down to nothing, never below
                self.send("nina")
            self.assertGreaterEqual(self.w.balance, low)
            low = self.w.balance
        self.assertTrue(all(t["amount"] >= 0 for t in self.w.db.list_transactions(40) if t["title"].startswith("Company · ") and "Founded" not in t["title"]))

    def test_calling_back_pays_up_to_there(self):
        self.start()
        self.send()
        self.w.drive(DAY_KM / 2)
        before = self.w.balance
        event = self.w.company.call_back("emre")
        self.assertAlmostEqual(event["paid"], (day_take("street") - 160) / 2, delta=3)
        self.assertEqual(self.w.balance - before, event["paid"])
        self.assertEqual(self.w.company.out, {})
        self.assertEqual(self.w.news(DAY_KM + 1), [])

    def test_company_money_is_not_job_income(self):
        self.start()
        self.send()
        jobs, limit = self.w.db.get_job_income(), self.w.money.loan_limit()
        self.w.drive(DAY_KM + 0.2)
        self.assertEqual((self.w.db.get_job_income(), self.w.money.loan_limit()), (jobs, limit))
        sums = self.w.db.get_economy_summary()
        source = next(s for s in sums["income_sources"] if s["key"] == "company")
        self.assertEqual(source["amount"], self.w.company.earned)
        self.assertEqual(sums["income_total"], sum(s["amount"] for s in sums["income_sources"]))
        self.assertEqual(sums["expense_total"], sum(s["amount"] for s in sums["expenses"]))

    # --- The cars ---
    def test_who_can_take_which_car(self):
        self.start(GR86, S2000, E30, "audi_rs3_8y")
        with self.assertRaises(ValueError):
            self.send("emre", "mazda_mx5_na")  # being driven
        self.send("emre", GR86)
        for driver, car in (("emre", S2000), ("kai", GR86), ("nobody", S2000)):
            with self.assertRaises(ValueError):
                self.send(driver, car)
        self.send("kai", S2000)
        self.send("nina", E30)
        self.assertEqual(len(self.w.company.out), MAX_OUT)
        with self.assertRaises(ValueError):
            self.send("gisela", "audi_rs3_8y")

    def test_a_trip_wears_the_car_and_ends_when_a_part_is_due(self):
        self.start()
        self.send()
        car = self.w.car(GR86)
        wear = self.w.career._car(car)["wear"]
        self.w.drive(26)
        self.assertAlmostEqual(wear["tyres"], 95.0, delta=0.1)  # half of 26 km, out of 260
        wear["tyres"] = 25.1
        events = self.w.news(2)
        self.assertIn("Tires Due", events[0]["message"])
        self.assertEqual(self.w.company.out, {})
        with self.assertRaises(ValueError):
            self.send()
        self.w.career.service(car["id"], ["tyres"])
        self.send()

    def test_without_servicing_nothing_wears(self):
        self.start()
        self.w.career.set_config({"servicing": False})
        self.send()
        wear = dict(self.w.career._car(self.w.car(GR86))["wear"])
        self.w.drive(20)
        self.assertEqual(self.w.career._car(self.w.car(GR86))["wear"], wear)

    def test_driving_a_car_that_is_out_ends_the_trip(self):
        self.start()
        self.send()
        self.w.drive(10)
        before = self.w.balance
        self.w.model = "Toyota GR86"
        events = self.w.news(0.5)
        self.assertIn("You took", events[0]["message"])
        self.assertGreater(self.w.balance, before)
        self.assertTrue(self.w.garage.latest_current["allowed_for_jobs"])
        self.assertEqual(self.w.company.out, {})

    def test_the_cargo_car_is_the_same_mx5(self):
        """The telemetry names the copy with the cargo like the game's own MX-5."""
        self.start()
        self.w.model = "Toyota GR86"
        self.w.drive(0.1)
        self.send("emre", "mazda_mx5_na")
        self.w.model = base_car(MENU_NAMES["mazda_mx5_na"])
        self.assertIn("You took", self.w.news(0.5)[0]["message"])

    def test_a_customers_car_of_the_same_model_is_not_yours(self):
        self.start()
        self.send()
        self.w.model = "Toyota GR86"
        self.w.garage.borrowed_id = GR86
        self.assertEqual(self.w.news(5), [])
        self.assertIn("emre", self.w.company.out)

    def test_a_car_that_is_out_is_not_for_sale(self):
        self.start()
        self.send()
        car = self.w.car(GR86)["id"]
        with self.assertRaises(ValueError):
            self.w.company.check_sale(car)
        self.w.company.call_back("emre")
        self.w.company.check_sale(car)

    def test_the_bank_can_still_take_its_car_back(self):
        self.w.earn(NEED_INCOME + 5000)
        self.jobs(NEED_JOBS)
        self.w.career.set_config({"running_costs": False})
        self.w.company.found()
        self.w.money.sign(GR86, self.w.money.quote(GR86)["offers"][0]["down"], 8)
        self.w.drive(0.1)
        self.send()
        self.w.money.state["loan"]["take"] = True
        events = self.w.news(1)
        self.assertEqual(len(self.w.garage.owned), 1)
        self.assertIn("no longer yours", events[0]["message"])
        self.assertEqual(self.w.company.out, {})

    def test_bills_and_paydays_each_get_their_own_notification(self):
        self.start(GR86, S2000)
        self.w.career.set_config({"running_costs": True})
        self.send()
        times = []
        self.w.money.state["km"] = self.w.company.day_km = 0.0
        for _ in range(round((PERIOD_KM + 2) * 25)):
            seen = len(self.w.events)
            self.w.tick()
            self.assertLessEqual(len(self.w.events) - seen, 1)
            times += [self.w.now] * (len(self.w.events) - seen)
        self.assertEqual({"bill_paid", "company"} - {e["kind"] for e in self.w.events}, set())
        self.assertTrue(all(b - a >= 5.0 for a, b in zip(times, times[1:])))
        self.assertGreater(self.w.paid("rent"), 0)  # a car that is out still has its place in the garage

    # --- Switch, restart, old saves ---
    def test_switched_off_everyone_is_paid_and_home(self):
        self.start()
        self.send()
        self.w.drive(10)
        before = self.w.balance
        self.w.career.set_config({"company": False})
        event = self.w.company.close_day()
        self.assertGreater(event["paid"], 0)
        self.assertEqual(self.w.balance - before, event["paid"])
        self.assertEqual(self.w.company.get_snapshot(), {"on": False})
        self.w.company.check_sale(self.w.car(GR86)["id"])
        self.assertEqual(self.w.news(DAY_KM), [])
        with self.assertRaises(ValueError):
            self.send()
        self.w.career.set_config({"company": True})
        self.send()  # still founded

    def test_a_trip_survives_a_restart(self):
        self.start()
        self.send()
        self.w.drive(10)
        self.w.load()
        self.assertAlmostEqual(self.w.company.out["emre"]["km"], 10, delta=0.5)

    def test_a_new_career_has_no_company(self):
        self.start()
        self.send()
        self.w.company.reset_all()
        self.assertFalse(self.w.company.founded)
        self.w.load()
        self.assertEqual((self.w.company.founded, self.w.company.out), (0.0, {}))

    def test_a_reset_in_the_original_takes_the_company_too(self):
        self.start()
        self.w.load()
        self.assertTrue(self.w.company.founded)
        self.w.db.reset_economy()
        self.w.load()
        self.assertFalse(self.w.company.founded)

    def test_the_save_only_gets_a_meta_row(self):
        tables = lambda: {r[0]: r[1] for r in self.w.db._conn.execute("SELECT name, sql FROM sqlite_master")}
        before = tables()
        self.start()
        self.send()
        self.w.drive(DAY_KM + 1)
        self.assertEqual(tables(), before)
        self.assertTrue(self.w.db.get_meta_json("company")["founded"])

    def test_the_living_money_rule_still_holds_for_bills(self):
        self.start(GR86, S2000)
        self.send()
        self.w.career.set_config({"running_costs": True})
        self.w.set_balance(LIVING_EUR)
        self.w.drive(PERIOD_KM * 2)
        self.assertGreaterEqual(self.w.balance, LIVING_EUR)


def best_day(tier):
    """The three best drivers in cars of this class, before wear."""
    return sum(sorted((day_take(tier) * d["skill"] - d["wage"] for d in DRIVERS.values()), reverse=True)[:MAX_OUT])


def print_sums():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        w = CompanyWorld(tmp)
        print(f"Per {DAY_KM:.0f} km that you drive. Own pay: courier base pay, no bonuses, same class.\n")
        print("class     " + "".join(f"{d['name'].split()[0]:>8}" for d in DRIVERS.values()) + "    wear   best three   own pay  share  after wear")
        for tier, info in CAR_TIERS.items():
            wear = w.company._wear_eur({"id": tier, "tier": tier, "km_driven": 0.0})
            own, best = COURIER_PAY * info["payout_mult"], best_day(tier)
            print(f"{tier:10}" + "".join(f"{day_take(tier) * d['skill'] - d['wage']:8.0f}" for d in DRIVERS.values())
                  + f"{wear:8.0f}{best:13.0f}{own:10.0f}{best / own:7.0%}{(best - 3 * wear) / own:12.0%}")
        print(f"\nThree GT cars out while driving a starter car: {best_day('gt') / COURIER_PAY:.0%} of own pay before wear.")
        print(f"Days until the {PRICE:,.0f} are back, three starter cars: {PRICE / best_day('starter'):.0f}")
        w.db.close()


if __name__ == "__main__":
    print_sums() if "--sums" in sys.argv else unittest.main()
