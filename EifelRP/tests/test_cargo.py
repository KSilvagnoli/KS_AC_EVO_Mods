"""Cargo space and extra gas, on an empty save. Run: python -m unittest discover tests"""

import json
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import cargo as cargo_mod
from backend.car_catalog import CAR_BY_ID, CAR_CATALOG, has_passenger_seat
from backend.career import CareerEngine
from backend.cargo import BIG_CARGO, CARGO_SPECS, CargoEngine, car_space, extra_fuel_liters, plan_cargo, plan_person
from backend.contracts import CARGO_BY_DEST_CATEGORY, ContractEngine
from backend.database import EifelDatabase
from backend.economy import EconomyEngine
from backend.garage import GarageEngine
from backend.router import EifelRoadRouter

STATION = {"id": 900, "name": "Test Station", "category": "fuel", "x": 5000.0, "z": 5000.0, "radius_m": 40.0}
POIS = [
    {"id": i + 1, "name": f"{cat} {i}", "category": cat, "x": 1000.0 + 900.0 * i, "z": 1000.0 + 400.0 * (i % 3), "radius_m": 30.0}
    for i, cat in enumerate(["garage", "delivery", "fuel", "landmark", "custom"] * 2)
]
BIG_CAR, SMALL_CAR = "audi_rs6_avant", "mazda_mx5_na"


class CargoData(unittest.TestCase):
    def test_every_catalog_car_has_space_data(self):
        self.assertEqual(len(CAR_CATALOG), 61)
        self.assertEqual({c["id"] for c in CAR_CATALOG}, set(cargo_mod._RAW_SPACE))
        for cid in CAR_BY_ID:
            space = car_space(cid)
            self.assertEqual("seat" in space, has_passenger_seat(cid), cid)
            self.assertTrue(all(z["liters"] > 0 for z in space.values()), cid)
            self.assertFalse("back" in space and "shelf" in space, cid)

    def test_every_cargo_has_size_and_weight(self):
        for titles in (*CARGO_BY_DEST_CATEGORY.values(), *BIG_CARGO.values()):
            for title in titles:
                self.assertTrue(all(v > 0 for v in CARGO_SPECS[title]), title)
        self.assertEqual(set(BIG_CARGO), set(CARGO_BY_DEST_CATEGORY))

    def test_every_car_fits_something_for_every_destination(self):
        for cid in [*CAR_BY_ID, "", "custom:my-car"]:
            for titles in CARGO_BY_DEST_CATEGORY.values():
                self.assertTrue(any(plan_cargo(car_space(cid), CARGO_SPECS[t]) for t in titles), cid)

    def test_big_jobs_need_a_bigger_car(self):
        slicks = CARGO_SPECS["Set of Four Slicks"]
        self.assertIsNone(plan_cargo(car_space(SMALL_CAR), slicks))
        self.assertIsNone(plan_cargo(car_space("toyota_gr86"), slicks))
        self.assertEqual([p["zone"] for p in plan_cargo(car_space(BIG_CAR), slicks)], ["trunk"])
        for title in {t for ts in BIG_CARGO.values() for t in ts}:
            self.assertIsNotNone(plan_cargo(car_space("amg_g63"), CARGO_SPECS[title]), title)
            self.assertIsNone(plan_cargo(car_space("ferrari_sf25"), CARGO_SPECS[title]), title)

    def test_plans_never_overfill(self):
        for cid in CAR_BY_ID:
            space = car_space(cid)
            for title, spec in CARGO_SPECS.items():
                plan = plan_cargo(space, spec)
                if plan is None:
                    continue
                self.assertEqual(sum(p["pieces"] for p in plan), spec[0], title)
                self.assertTrue(all(p["liters"] <= space[p["zone"]]["liters"] for p in plan), (cid, title))

    def test_guests_take_the_seat(self):
        self.assertIsNone(plan_person(car_space("ferrari_f2004"), taxi=False))
        ride = plan_person(car_space(SMALL_CAR), taxi=False)
        self.assertEqual([p["zone"] for p in ride], ["seat", "trunk"])
        for cid in CAR_BY_ID:
            plan = plan_person(car_space(cid), taxi=False)
            if plan:
                self.assertEqual(sum(p["kg"] for p in plan), 75.0, cid)


class CargoRules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car(SMALL_CAR)
        self.career = CareerEngine(self.db, self.garage, random.Random(3))
        self.model = "Mazda MX-5 NA"
        self.x = self.now = 0.0
        self.build()

    def build(self, seed=5):
        self.cargo = CargoEngine(self.db, self.garage, self.career)
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"), rng=random.Random(seed))
        self.cargo.attach(self.jobs)
        self.economy = EconomyEngine(self.db)
        self.economy.load_fuel = self.cargo

    def frame(self, x=1.0, z=1.0, kmh=80.0, fuel=30.0):
        return {
            "connected": True, "live": True, "status_code": 2, "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": self.model}, "clock": {"formatted": "12:00:00", "session_sec": int(self.now)},
            "car": {"x": x, "z": z, "speed_kmh": kmh, "fuel": fuel, "max_fuel": 60.0, "car_damage": [0, 0, 0, 0, 0]},
        }

    def tick(self, **kw):
        self.now += 0.18
        frame = self.frame(**kw)
        self.garage.update(frame)
        events = self.economy.update(frame, [STATION], now=self.now)[0]
        changed = self.cargo.update(frame)
        return events, changed

    def drive(self, km):
        for _ in range(round(km * 250)):
            self.x += 4.0
            self.tick(x=self.x)

    def give(self, cargo, stage="to_dropoff", **extra):
        stop = {"name": "A", "x": 0.0, "z": 0.0, "radius_m": 30.0, "category": "garage"}
        self.jobs.active = {"id": "j", "job_type": "courier", "cargo": cargo, "stage": stage, "pickup": stop, "dropoff": stop, **extra}

    def test_every_car_always_gets_courier_offers(self):
        cases = {cid: entry["name"] for cid, entry in CAR_BY_ID.items()}
        for model in [*cases.values(), "Some Car Nobody Knows 3000"]:
            self.model = model
            self.tick()
            for _ in range(3):
                offers = self.jobs.generate_offers(POIS)
                self.assertEqual(len(offers), 4, model)
                self.assertEqual([self.cargo.block_reason(o) for o in offers], [""] * 4, model)

    def test_model_names_reach_their_own_data(self):
        for model, cid in (("Ferrari SF-25", "ferrari_sf25"), ("Audi RS6 Avant", BIG_CAR)):
            self.model = model
            self.tick()
            self.assertEqual(self.cargo.car_id(), cid)

    def test_board_follows_the_car(self):
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.tick()
        self.jobs.generate_offers(POIS)
        self.jobs.offers = [{**o, "cargo": "Set of Four Slicks"} for o in self.jobs.offers]
        routes = [(o["id"], o["base_eur"]) for o in self.jobs.offers]
        self.tick()
        self.assertTrue(all(o["cargo"] == "Set of Four Slicks" for o in self.jobs.offers))
        self.model = CAR_BY_ID["ferrari_sf25"]["name"]
        self.assertTrue(self.tick()[1])
        self.assertEqual([self.cargo.block_reason(o) for o in self.jobs.offers], [""] * 4)
        self.assertEqual([(o["id"], o["base_eur"]) for o in self.jobs.offers], routes)

    def test_changing_cars_pauses_the_job_and_cancel_frees_it(self):
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.tick()
        self.jobs.generate_offers(POIS)
        self.jobs.offers[0]["cargo"] = "Set of Four Slicks"
        self.jobs.accept_offer(self.jobs.offers[0]["id"])
        self.assertEqual(self.cargo.lock_reason(), "")
        self.model = "Mazda MX-5 NA"
        self.tick()
        reason = self.cargo.lock_reason()
        self.assertIn("won't fit", reason)
        _, live = self.jobs.update(self.frame(), vehicle_allowed=False, lock_reason=reason)
        self.assertEqual((live["vehicle_locked"], live["lock_reason"]), (True, reason))
        self.assertIsNotNone(self.jobs.active)
        self.career.set_config({"cargo_space": False})
        self.assertEqual(self.cargo.lock_reason(), "")
        self.career.set_config({"cargo_space": True})
        self.jobs.cancel_active()
        self.assertEqual(self.cargo.lock_reason(), "")

    def test_jobs_accepted_before_the_update_are_never_held_back(self):
        self.model = CAR_BY_ID["ferrari_sf25"]["name"]
        self.tick()
        self.give("Race-Team Catering Boxes")
        self.db.set_active_contract(self.jobs.active)
        self.build()
        self.tick()
        self.assertEqual(self.cargo.lock_reason(), "")
        self.assertEqual(self.cargo.weight_on_board_kg, 24.0)
        self.assertFalse(self.jobs.get_snapshot()["active"]["load"]["fits"])
        self.give("A Cargo From Another Version")
        self.assertGreater(self.cargo.weight_on_board_kg, 0.0)

    def test_switched_off_is_the_old_board(self):
        self.career.set_config({"cargo_space": False, "load_fuel": False})
        plain = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"), rng=random.Random(5))
        names = lambda offers: [(o["cargo"], o["pickup"]["name"], o["dropoff"]["name"]) for o in offers]
        for _ in range(5):
            self.assertEqual(names(plain.generate_offers(POIS)), names(self.jobs.generate_offers(POIS)))
            self.tick()
        snap = self.jobs.get_snapshot()
        self.assertIsNone(snap["car_space"])
        self.assertTrue(all("load" not in o for o in snap["offers"]))
        active = self.jobs.accept_offer(self.jobs.offers[0]["id"])
        self.assertNotIn("cargo_load", active)
        self.jobs.active["stage"] = "to_dropoff"
        self.drive(2)
        self.assertEqual(self.cargo.fuel, {})

    def test_switching_off_takes_big_jobs_off_the_board(self):
        self.jobs.generate_offers(POIS)
        self.jobs.offers[0] = {**self.jobs.offers[0], "cargo": "Crated Gearbox"}
        self.career.set_config({"cargo_space": False})
        self.tick()
        old = {t for ts in CARGO_BY_DEST_CATEGORY.values() for t in ts}
        self.assertTrue(all(o["cargo"] in old for o in self.jobs.offers))

    def test_weight_is_on_board_only_after_pickup(self):
        self.assertEqual(self.cargo.weight_on_board_kg, 0.0)
        self.give("Octane Additive Drums", stage="to_pickup")
        self.assertEqual(self.cargo.weight_on_board_kg, 0.0)
        self.jobs.active["stage"] = "to_dropoff"
        self.assertEqual(self.cargo.weight_on_board_kg, 54.0)
        self.give("x", job_type="passenger")
        self.assertEqual(self.cargo.weight_on_board_kg, 75.0)
        self.give("x", job_type="taxi", stage="on_lap")
        self.assertEqual(self.cargo.weight_on_board_kg, 70.0)

    def refuel(self, liters=4):
        """Stops at the station, taps `liters` times and waits for the bill."""
        events, live = [], None
        for _ in range(20):
            events += self.tick(x=5000.0, z=5000.0, kmh=0.0, fuel=30.0)[0]
        for i in range(liters):
            events += self.tick(x=5000.0, z=5000.0, kmh=0.0, fuel=31.0 + i)[0]
            live = self.economy.latest_status["fuel_pump"] or live
        for _ in range(15):
            events += self.tick(x=5000.0, z=5000.0, kmh=0.0, fuel=30.0 + liters)[0]
        return [e for e in events if e["kind"] == "fuel"], live

    def test_fuel_arithmetic(self):
        self.assertAlmostEqual(extra_fuel_liters(100, 100), 0.3)
        self.assertAlmostEqual(extra_fuel_liters(50, 10), 0.015)
        self.give("Octane Additive Drums")  # 54 kg
        self.drive(20)
        self.assertAlmostEqual(self.cargo.fuel[self.model], 54 / 100 * 20 / 100 * 0.3, places=3)

    def test_extra_gas_is_its_own_line_on_the_pump_bill(self):
        self.give("Octane Additive Drums")
        self.drive(20)
        owed = self.cargo.owed_liters(self.model)
        self.assertEqual(owed, 0.032)
        before = self.db.get_wallet()["balance"]
        bills, live = self.refuel()
        self.assertEqual(len(bills), 1)
        price = float(self.economy._config["fuel_price_per_l"])
        extra = round(owed * price, 2)
        self.assertAlmostEqual(before - self.db.get_wallet()["balance"], round(4 * price, 2) + extra, places=2)
        self.assertEqual(live["load_liters"], owed)
        for text in (bills[0]["message"], bills[0]["transaction"]["detail"]):
            self.assertIn(f"Load +{owed:.3f} L (€{extra:.2f})", text)
        self.assertEqual(self.cargo.fuel, {})
        self.assertNotIn("Load", self.refuel()[0][0]["message"])

    def test_no_extra_gas_when_empty_electric_or_off(self):
        self.drive(2)
        self.assertEqual(self.cargo.fuel, {})
        self.give("Octane Additive Drums")
        self.model = CAR_BY_ID["alpine_a290"]["name"]
        self.drive(2)
        self.assertEqual(self.cargo.fuel, {})
        self.model = "Mazda MX-5 NA"
        self.drive(5)
        self.assertGreater(self.cargo.fuel[self.model], 0.0)
        self.career.set_config({"load_fuel": False})
        self.tick(x=self.x)
        self.assertEqual(self.cargo.fuel, {})

    def test_extra_gas_stays_with_the_car_and_survives_a_restart(self):
        self.give("Octane Additive Drums")
        self.drive(20)
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.tick(x=self.x)
        self.assertEqual(self.cargo.owed_liters(self.model), 0.0)
        self.build()
        self.assertEqual(self.cargo.owed_liters("Mazda MX-5 NA"), 0.032)

    def test_save_stays_readable_for_the_original(self):
        """Only JSON in `meta`, and the marked job loads in an engine that knows nothing of cargo."""
        tables = lambda: {r[0] for r in self.db._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        before = tables()
        self.jobs.generate_offers(POIS)
        self.jobs.accept_offer(self.jobs.offers[0]["id"])
        self.tick()
        self.assertEqual(tables(), before)
        json.dumps(self.db.get_meta_json("cargo_state"))
        old = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"))
        self.assertEqual(old.active["cargo"], self.jobs.active["cargo"])
        old.update(self.frame())
        self.assertIsNotNone(old.get_snapshot()["active"])


if __name__ == "__main__":
    unittest.main()
