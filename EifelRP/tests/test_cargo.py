"""Cargo space and extra gas, on an empty save. Run: python -m unittest discover tests"""

import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import cargo as cargo_mod
from backend.car_catalog import CAR_BY_ID, CAR_CATALOG, has_passenger_seat
from backend.career import CareerEngine
from backend.car_room import LID_LONG, ROOM
from backend.cargo import (
    BIG_CARGO, CARGO_SPECS, LONGEST, CargoEngine, car_space, cargo_spec, extra_fuel_liters, known_car, pieces_in, plan_cargo, plan_person,
)
from backend.cargo_items import LOADS, sizes, variant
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
LONG_ROLLS = mock.patch.dict(cargo_mod.LONGEST, {"banner_pair": 1.5, "banners": 1.5})  # no real load is too long for a car it fits by liters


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
            self.assertIsNotNone(plan_cargo(car_space("amg_g63"), cargo_spec({"cargo": title})), title)
            self.assertIsNone(plan_cargo(car_space("ferrari_sf25"), cargo_spec({"cargo": title})), title)

    @LONG_ROLLS
    def test_a_piece_has_to_fit_not_only_its_liters(self):
        room = {"liters": 400.0, "box": 150.0, "long": 1.0}
        for spec, count in (((2, 150.0, 5.0), 2), ((2, 151.0, 5.0), 0), ((1, 60.0, 5.0, 1.5), 0), ((1, 60.0, 5.0, 0.9), 1), ((9, 60.0, 5.0), 6)):
            self.assertEqual(pieces_in({"trunk": room}, "trunk", spec), count, spec)
        # Two banner rolls of 60 L and 1.5 m: the liters are no problem, the length is
        rolls = {"cargo": "Grandstand Banner Rolls", "cargo_size": "medium"}
        self.assertIsNotNone(plan_cargo(car_space("vw_golf_8_r"), (2, 60.0, 12.0)))
        self.assertIsNone(plan_cargo(car_space("vw_golf_8_r"), cargo_spec(rolls)))
        self.assertIsNotNone(plan_cargo(car_space("amg_g63"), cargo_spec(rolls)))

    def test_measured_rooms_make_sense(self):
        for car, places in ROOM.items():
            self.assertEqual(known_car(car if car in CAR_BY_ID else f"custom:{car}"), car)
            for zone, (liters, size, long, at) in places.items():
                with self.subTest(car=car, zone=zone):
                    self.assertTrue(10 <= liters <= 700)
                    self.assertGreaterEqual(liters + 1, size[0] * size[1] * size[2] * 1000)
                    self.assertGreaterEqual(long + 0.001, max(size))
                    self.assertTrue(all(abs(v) < 2.5 for v in at))
            self.assertTrue("trunk" in places or LID_LONG[car] > 0.5)
        self.assertEqual(set(LONGEST) - {one.key for row in LOADS.values() for one in row if one}, set())

    def test_it_says_where_a_number_comes_from(self):
        mx5 = car_space(SMALL_CAR)
        self.assertEqual((mx5["seat"]["how"], mx5["trunk"]["how"], mx5["trunk"]["liters"]), ("measured", "published", 135.0))
        self.assertEqual(car_space("alpine_a290")["seat"]["how"], "estimate")  # the driver sits in the middle

    def test_cars_outside_the_catalog_have_their_own_room(self):
        self.assertEqual(known_car("custom:honda_nsx_r"), "honda_nsx_r")
        self.assertEqual(known_car("custom:mercedes_benz_190e_2_5_16_evo_ii"), "mercedes_190e_evo_ii")
        self.assertEqual(known_car("custom:my_car"), "custom:my_car")
        self.assertIn("back", car_space("custom:mercedes_190e_evo_ii"))
        self.assertNotIn("trunk", car_space("custom:porsche_964_turbo_3_6"))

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
                self.assertLessEqual(len(offers), 6, model)
                self.assertEqual(self.open_jobs(), 4, model)

    def open_jobs(self):
        """How many jobs on the board the current car can take."""
        return [self.cargo.block_reason(o) for o in self.jobs.offers].count("")

    def test_three_jobs_stay_open_after_any_change_of_car(self):
        self.model = CAR_BY_ID["amg_g63"]["name"]
        self.tick()
        self.jobs.generate_offers(POIS)
        rng = random.Random(1)
        for cid in rng.sample(sorted(CAR_BY_ID), len(CAR_BY_ID)):
            self.model = CAR_BY_ID[cid]["name"]
            self.tick()
            self.assertGreaterEqual(self.open_jobs(), 3, cid)
            if rng.random() < 0.3:
                self.jobs.generate_offers(POIS)
                self.tick()
                self.assertGreaterEqual(self.open_jobs(), 3, cid)

    def too_big_offer(self):
        for _ in range(20):
            self.jobs.generate_offers(POIS)
            self.tick()
            for offer in self.jobs.offers:
                if self.cargo.block_reason(offer):
                    return offer
        self.fail("no job that is too big")

    def test_jobs_that_are_too_big_say_why_and_open_in_a_bigger_car(self):
        self.tick()
        self.db.record_transaction(kind="income", amount=1e6, title="x")
        self.garage.buy_catalog_car(BIG_CAR)
        offer = self.too_big_offer()
        self.db.set_overlay_config({"units": "metric"})
        load = next(o for o in self.jobs.get_snapshot()["offers"] if o["id"] == offer["id"])["load"]
        self.assertFalse(load["fits"])
        self.assertRegex(load["why"], r"\d+ L|\d\.\d m|pieces fit")
        self.assertIn(f"It fits in your {CAR_BY_ID[BIG_CAR]['name']}", load["why"])
        self.db.set_overlay_config({"units": "imperial"})
        self.assertNotRegex(self.cargo.block_reason(offer), r"\d (L|m)\b")
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.assertTrue(self.tick()[1])
        self.assertEqual(self.cargo.block_reason(next(o for o in self.jobs.offers if o["id"] == offer["id"])), "")

    @LONG_ROLLS
    def test_the_reason_names_need_and_room(self):
        self.tick()
        self.db.set_overlay_config({"units": "metric"})
        why = lambda cargo, size=None: self.cargo.block_reason({"cargo": cargo, "cargo_size": size})
        self.assertIn("Each of its 4 pieces needs 130 L in one place. The largest piece your Mazda MX-5 NA takes is 105 L, on the passenger seat.", why("Set of Four Slicks"))
        self.assertIn("It is 1.5 m long. Your Mazda MX-5 NA takes 1.1 m at most, in the trunk.", why("Grandstand Banner Rolls", "medium"))
        self.assertIn("It needs 150 L. Only 1 of its 2 pieces fit in your Mazda MX-5 NA.", why("Village Band Drum Kit", "medium"))
        self.assertIn("None of your cars can take it.", why("Crated Gearbox"))

    def test_sizes_change_the_numbers_but_old_jobs_keep_theirs(self):
        oil = "10W-60 Motorsport Oil Case"
        self.assertEqual(self.cargo.job_kg({"cargo": oil}), 12.0)
        self.assertEqual(self.cargo.job_kg({"cargo": oil, "cargo_size": "large"}), 24.0)
        self.assertEqual(self.cargo.view({"cargo": oil})["cargo"], oil)
        self.assertEqual(self.cargo.view({"cargo": oil, "cargo_size": "large"})["cargo"], "Two Oil Cases")
        self.tick()
        offered = [(o["cargo"], o["cargo_size"]) for _ in range(20) for o in self.jobs.generate_offers(POIS)]
        self.assertTrue(all(size in sizes(title) for title, size in offered))
        self.assertEqual({size for _, size in offered}, {"small", "medium", "large"})

    # --- Moving the load ---
    def places(self):
        return {p["zone"]: p["pieces"] for p in self.cargo.placement()["places"]}

    def test_the_player_chooses_where_the_load_goes(self):
        self.tick()
        self.give("Race-Team Catering Boxes", stage="to_pickup")  # 4 boxes of 32 L
        self.assertEqual(self.places(), {"trunk": 4})
        self.cargo.move("seat", 1)
        self.assertEqual(self.places(), {"trunk": 3, "seat": 1})
        self.cargo.move("seat")
        self.assertEqual(self.places(), {"seat": 4})
        load = self.jobs.get_snapshot()["active"]["load"]
        self.assertTrue(load["moved"])
        self.assertEqual({p["zone"]: p["here"] for p in load["places"]}, {"seat": 4, "trunk": 0, "driver": 0})
        self.assertNotIn("cargo_at", self.jobs.get_snapshot()["active"])
        self.build()  # a restart
        self.tick()
        self.assertEqual(self.places(), {"seat": 4})
        with self.assertRaisesRegex(ValueError, "pocket"):
            self.cargo.move("driver")
        with self.assertRaises(ValueError):
            self.cargo.move("back")
        self.cargo.move("")
        self.assertEqual(self.places(), {"trunk": 4})

    def test_only_what_goes_in_is_moved(self):
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.tick()
        self.give("Team Dinner for Forty", stage="to_pickup")  # 6 of 45 L
        seat = pieces_in(car_space(BIG_CAR), "seat", cargo_spec(self.jobs.active))
        self.assertTrue(0 < seat < 6)
        self.cargo.move("seat")
        self.assertEqual(self.places(), {"seat": seat, "trunk": 6 - seat})
        with self.assertRaisesRegex(ValueError, f"{seat} of 6 pieces fit"):
            self.cargo.move("seat")

    def test_a_load_on_board_moves_only_while_standing_still(self):
        self.give("Race-Team Catering Boxes")
        self.tick(kmh=40.0)
        with self.assertRaisesRegex(ValueError, "Stop the car first"):
            self.cargo.move("seat")
        self.jobs.active["stage"] = "to_pickup"
        self.cargo.move("seat")
        self.jobs.active["stage"] = "to_dropoff"
        self.tick(kmh=0.4)
        self.cargo.move("trunk")
        self.assertEqual(self.places(), {"trunk": 4})

    def test_another_car_gets_its_own_plan_and_the_choice_comes_back(self):
        self.tick(kmh=0.0)
        self.give("Race-Team Catering Boxes")
        self.cargo.move("seat")
        self.model = CAR_BY_ID["porsche_911_gt3_rs"]["name"]
        self.tick()
        self.assertEqual(sum(self.places().values()), 4)
        self.model = "Mazda MX-5 NA"
        self.tick(kmh=0.0)
        self.assertEqual(self.places(), {"seat": 4})
        self.career.set_config({"cargo_space": False})
        self.assertEqual(self.places(), {"trunk": 4})
        with self.assertRaises(ValueError):
            self.cargo.move("seat")

    def test_placement_is_complete(self):
        self.tick()
        self.assertIsNone(self.cargo.placement())
        self.give("10W-60 Motorsport Oil Case", cargo_size="large")
        self.assertEqual(self.cargo.placement(), {
            "cargo": "10W-60 Motorsport Oil Case", "size": "large", "variant": "oil_stack", "pieces": 2, "on_board": True, "car": SMALL_CAR,
            "right_hand": False, "places": [{"zone": "seat", "pieces": 2, "at": ROOM[SMALL_CAR]["seat"][3]}]})
        self.give("x", job_type="passenger")
        self.assertIsNone(self.cargo.placement())
        with self.assertRaises(ValueError):
            self.cargo.move("seat")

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
        self.assertEqual(self.open_jobs(), 4)
        self.assertEqual([(o["id"], o["base_eur"]) for o in self.jobs.offers], routes)

    def test_changing_cars_pauses_the_job_and_cancel_frees_it(self):
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.tick()
        self.jobs.generate_offers(POIS)
        self.jobs.offers[0] |= {"cargo": "Set of Four Slicks", "cargo_size": "large"}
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

    @LONG_ROLLS
    def test_jobs_from_before_the_measured_rooms_are_not_held_back(self):
        """The banner rolls went in by their liters. The length is new, and must not stop a job that was running."""
        self.model = CAR_BY_ID[BIG_CAR]["name"]
        self.tick()
        self.give("Grandstand Banner Rolls", cargo_load=True)
        self.assertIsNone(self.cargo.plan(self.jobs.active))
        self.assertEqual(self.cargo.lock_reason(), "")
        self.jobs.active |= self.cargo.mark()
        self.assertNotEqual(self.cargo.lock_reason(), "")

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
        self.assertEqual(len(self.jobs.offers), 4)
        self.assertTrue(all("cargo_size" not in o for o in self.jobs.offers))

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
        self.jobs.offers[0] = {**self.jobs.offers[0], "cargo": "10W-60 Motorsport Oil Case", "cargo_size": "medium"}
        self.jobs.accept_offer(self.jobs.offers[0]["id"])
        self.tick()
        self.cargo.move("trunk")
        self.assertIn(self.jobs.active["cargo"], CARGO_SPECS)  # the title it has always had, the size apart
        self.assertEqual(tables(), before)
        json.dumps(self.db.get_meta_json("cargo_state"))
        old = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"))
        self.assertEqual(old.active["cargo"], self.jobs.active["cargo"])
        old.update(self.frame())
        self.assertIsNotNone(old.get_snapshot()["active"])


if __name__ == "__main__":
    unittest.main()
