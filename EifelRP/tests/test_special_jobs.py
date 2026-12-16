"""Car delivery and night work, on an empty save. Run: python -m unittest discover tests"""

import asyncio
import contextlib
import io
import json
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import car_delivery, ingame_nav, night_work, server
from backend.car_catalog import CAR_BY_ID, CAR_CATALOG
from backend.career import CareerEngine
from backend.cargo import UNMARKED_TITLES, CargoEngine
from backend.contracts import ContractEngine
from backend.database import EifelDatabase
from backend.economy import EconomyEngine
from backend.garage import GarageEngine
from backend.router import EifelRoadRouter
from backend.special_jobs import SpecialJobs, is_special
from backend.ws_server import HttpRequest

POIS = [
    {"id": i + 1, "name": f"{cat} {i}", "category": cat, "x": 1000.0 + 900.0 * i, "z": 1000.0 + 400.0 * (i % 3), "radius_m": 30.0}
    for i, cat in enumerate(["garage", "delivery", "fuel", "landmark", "custom"] * 2)
]
CAMERA = {"id": 99, "name": "Cam", "category": "blitzer", "x": 5000.0, "z": 0.0, "radius_m": 28.0, "speed_limit_kmh": 50}
MX5, GR86 = "Mazda MX-5 NA", "Toyota GR86"


class Rig(unittest.TestCase):
    """The engines in the order the server runs them, with a clock the test controls."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car("mazda_mx5_na")
        self.model, self.hour, self.damage = MX5, 12, 0.0
        self.x, self.z, self.now = 50.0, 50.0, 100.0
        self.news = []
        self.build()

    def build(self):
        """Also what a restart of EifelRP does."""
        self.career = CareerEngine(self.db, self.garage, random.Random(3))
        self.economy = EconomyEngine(self.db)
        self.cargo = CargoEngine(self.db, self.garage, self.career)
        self.economy.load_fuel = self.cargo
        self.special = SpecialJobs(self.garage, self.career, self.economy, self.cargo, random.Random(4))
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"), rng=random.Random(5))
        self.cargo.attach(self.jobs)
        self.special.attach(self.jobs)

    def frame(self, kmh):
        return {
            "connected": True, "live": True, "status_code": 2, "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": self.model}, "clock": {"hour": self.hour, "minute": 0, "second": 0, "formatted": "x"},
            "car": {"x": self.x, "z": self.z, "speed_kmh": kmh, "fuel": 30.0, "max_fuel": 60.0,
                    "car_damage": [0, 0, 0, 0, self.damage]},
        }

    def tick(self, kmh=0.0, dt=0.2):
        self.now += dt
        frame = self.frame(kmh)
        for event in self.economy.update(frame, [], now=self.now)[0]:
            if event["kind"] == "repair":
                self.special.note_repair(event["points"])
            self.news.append(event.get("title", event["kind"]))
        self.garage.update(frame)
        events, _ = self.special.update(frame)
        self.career.update(frame, [], self.now)
        self.cargo.update(frame)
        ok, why = self.garage.latest_current["allowed_for_jobs"], ""
        ok, why = self.special.vehicle_rule(self.garage.latest_current, frame, self.now) or (ok, why)
        jobs, live = self.jobs.update(frame, vehicle_allowed=ok and not why, lock_reason=why, now=self.now)
        for event in jobs:
            if event["kind"] == "contract_completed":
                self.garage.record_job_completed(self.model)
        self.news += [e["title"] for e in (*events, *jobs)]
        return jobs, live

    def wait(self, sec, kmh=0.0):
        out, live = [], None
        for _ in range(round(sec / 0.2)):
            events, live = self.tick(kmh)
            out += events
        return out, live

    def drive(self, km):
        for _ in range(round(km * 200)):
            self.x += 5.0
            self.tick(90.0)

    def go(self, stop):
        """Teleport: the engines reject the jump as distance."""
        self.x, self.z = stop["x"], stop["z"]

    def board(self, kind):
        self.jobs.generate_offers(POIS, self.frame(0.0))
        return [o for o in self.jobs.offers if o.get(kind)]

    def balance(self):
        return self.db.get_wallet()["balance"]

    def deliver(self, car=GR86, **deal):
        """Accepts a delivery of `car` and hands over the keys."""
        cid = next(c["id"] for c in CAR_CATALOG if c["name"] == car)
        self.tick()
        offer = self.board("car_delivery")[0]
        offer.update(car_delivery.terms(CAR_BY_ID[cid], 5000.0, 0.0, random.Random(1)))
        job = self.jobs.accept_offer(offer["id"])
        self.model = car
        self.go(job["pickup"])
        events, _ = self.wait(4)
        self.assertEqual([e["title"] for e in events], ["Keys Handed Over"])
        return self.jobs.active

    def finish(self):
        self.go(self.jobs.active["dropoff"])
        return self.wait(3)[0][-1]


class CarDelivery(Rig):
    def test_only_road_cars_the_player_can_be_trusted_with(self):
        ids = {c["id"] for c in car_delivery.ROAD_CARS}
        self.assertEqual(len(ids), 41)
        self.assertFalse(ids & {"ferrari_sf25", "porsche_911_gt3_cup", "bmw_m4_gt3_evo"})
        rng = random.Random(1)
        for best in range(1, 6):
            ranks = {c["tier_rank"] for _ in range(200) for c in car_delivery.pick_cars(best, set(), set(), 2, rng)}
            self.assertTrue(ranks <= {best - 1, best, best + 1}, best)
            self.assertIn(best, ranks)

    def test_known_cars_come_up_more_often(self):
        rng = random.Random(1)
        count = lambda known: sum(car_delivery.pick_cars(1, set(), known, 1, rng)[0]["id"] == "toyota_ae86" for _ in range(2000))
        self.assertGreater(count({"toyota_ae86"}), 1.8 * count(set()))

    def test_deliveries_come_on_top_of_four_courier_jobs(self):
        offers = self.board("car_delivery")
        self.assertEqual(len(offers), 2)
        self.assertEqual(len({o["car_delivery"]["catalog_id"] for o in offers}), 2)
        self.assertEqual(sum(not is_special(o) and not o.get("too_big") for o in self.jobs.offers), 4)
        self.assertTrue(all(o["pickup"]["category"] == "garage" for o in offers))

    def test_missing_cars_are_remembered_until_they_are_driven(self):
        first = self.board("car_delivery")[0]
        cid = first["car_delivery"]["catalog_id"]
        self.special.skip(first["id"], True)
        new = [o for o in self.jobs.offers if o.get("car_delivery")]
        self.assertEqual(len(new), 2)
        self.assertEqual(new[0]["pickup"], first["pickup"])
        self.assertNotIn(cid, {o["car_delivery"]["catalog_id"] for o in new})
        self.build()
        for _ in range(40):
            self.assertNotIn(cid, {o["car_delivery"]["catalog_id"] for o in self.board("car_delivery")})
        self.model = CAR_BY_ID[cid]["name"]
        self.tick()
        self.assertEqual(self.special.missing, set())

    def test_no_cars_left_leaves_only_courier_jobs(self):
        self.special.missing = {c["id"] for c in CAR_CATALOG}
        self.assertEqual(self.board("car_delivery"), [])
        self.assertEqual(sum(not o.get("too_big") for o in self.jobs.offers), 4)
        self.special.forget_missing()
        self.assertTrue(self.special.wants_refill)
        self.special.refill(POIS, None)
        self.tick()
        self.assertEqual(sum(not o.get("too_big") for o in self.jobs.offers), 6)

    def test_starts_only_in_the_named_car_at_the_pickup(self):
        self.tick()
        offer = self.board("car_delivery")[0]
        job = self.jobs.accept_offer(offer["id"])
        _, live = self.tick()
        self.assertFalse(live["vehicle_locked"])  # the way to the pickup is free in any car
        self.go(job["pickup"])
        events, live = self.wait(5)
        self.assertEqual(events, [])
        self.assertTrue(live["vehicle_locked"])
        self.assertIn(f"Change to the {job['cargo']}", live["lock_reason"])
        self.model = job["cargo"]
        events, live = self.wait(3)
        self.assertEqual([e["title"] for e in events], ["Keys Handed Over"])
        self.assertTrue(live["delivery"]["in_car"])

    def test_pay_follows_the_customers_car(self):
        job = self.deliver()
        self.assertEqual((job["base_eur"], job["clean_bonus_eur"]), (990.0, 200.0))  # 860 and 170, x 1.15
        before = self.balance()
        self.assertEqual(self.finish()["amount"], 1190.0)
        self.assertEqual(self.balance() - before, 1190.0)

    def test_damage_comes_out_of_the_pay(self):
        self.damage = 30.0  # was there before
        job = self.deliver()
        self.assertEqual(job["damage_taken"], 0.0)
        self.damage = 34.0
        _, live = self.tick()
        self.assertEqual(live["delivery"]["bill_eur"], 0.0)  # under 5 points
        self.damage = 70.0
        _, live = self.tick()
        self.assertEqual((live["delivery"]["damage"], live["delivery"]["bill_eur"]), (40, 230.0))
        self.tick()
        self.assertEqual(self.news.count("That Costs You"), 1)
        done = self.finish()
        self.assertEqual(done["amount"], 760.0)
        self.assertIn("€230 off for damage", done["message"])
        self.assertIn("damage -€230", done["transaction"]["detail"])
        self.assertFalse(done["record"]["clean"])

    def test_pay_never_goes_below_zero(self):
        self.deliver()
        before = self.balance()
        self.damage = 5000.0
        self.tick()
        self.assertEqual(self.finish()["amount"], 0.0)
        self.assertEqual(self.balance(), before)

    def test_a_paid_repair_is_not_charged_twice(self):
        self.deliver()
        self.damage = 60.0
        self.wait(1)
        self.damage = 0.0
        before = self.balance()
        self.drive(0.1)
        self.assertEqual(before - self.balance(), 150.0)  # EifelRP's normal repair bill
        _, live = self.tick()
        self.assertEqual(live["delivery"]["bill_eur"], 0.0)
        done = self.finish()
        self.assertEqual(done["amount"], 990.0)  # the clean bonus stays lost

    def test_repair_after_the_drop_off_is_the_customers(self):
        self.deliver()
        self.damage = 60.0
        self.wait(1)
        self.finish()
        before = self.balance()
        self.damage = 0.0
        self.drive(0.2)
        self.assertEqual(self.balance(), before)
        self.damage = 50.0  # anything after that is the player's again
        self.wait(1)
        self.damage = 0.0
        self.drive(0.2)
        self.assertLess(self.balance(), before)

    def test_leaving_the_car_puts_the_job_on_hold(self):
        self.deliver()
        self.model, self.damage = MX5, 80.0
        _, live = self.wait(2)
        self.assertTrue(live["vehicle_locked"])
        self.assertEqual(self.news.count("Delivery On Hold"), 1)
        self.go(self.jobs.active["dropoff"])
        self.assertEqual(self.wait(4)[0], [])
        self.model, self.damage = GR86, 25.0  # back in, and the game gave it some old damage
        self.x += 500.0
        _, live = self.wait(4)
        self.assertEqual((live["vehicle_locked"], live["delivery"]["damage"]), (False, 0))
        self.assertEqual(self.finish()["amount"], 1190.0)

    def test_old_damage_after_a_restart_is_not_new(self):
        self.deliver()
        self.build()
        self.tick()  # ACE's first frames can still read zero
        self.damage = 25.0
        _, live = self.wait(4)
        self.assertEqual(live["delivery"]["damage"], 0)
        self.assertTrue(self.garage.is_borrowed())

    def test_cancelling_costs_nothing(self):
        self.deliver()
        self.damage = 200.0
        self.wait(1)
        before = self.balance()
        self.jobs.cancel_active()
        self.wait(1)
        self.assertEqual(self.balance(), before)
        self.assertFalse(self.garage.is_borrowed())

    def test_a_customers_car_like_your_own_leaves_yours_alone(self):
        self.drive(1)
        self.cargo.fuel[MX5] = 2.0
        self.deliver(MX5)
        own = self.garage.owned[0]
        before = (own["km_driven"], own["jobs_completed"], dict(self.career._car(own)["wear"]))
        self.drive(3)
        self.assertEqual(self.cargo.owed_liters(MX5), 0.0)
        self.finish()
        own = self.garage.owned[0]
        self.assertEqual((own["km_driven"], own["jobs_completed"], self.career._car(own)["wear"]), before)
        self.drive(1)
        self.assertGreater(self.garage.owned[0]["km_driven"], before[0])
        self.assertEqual(self.cargo.owed_liters(MX5), 2.0)

    def test_switching_off_clears_the_board_and_keeps_the_accepted_job(self):
        self.deliver()
        self.career.set_config({"car_delivery": False})
        self.tick()
        self.assertFalse(any(o.get("car_delivery") for o in self.jobs.offers))
        self.assertEqual(self.finish()["amount"], 1190.0)
        self.assertEqual(self.board("car_delivery"), [])


class NightWork(Rig):
    def test_hours(self):
        for hour, night in ((21, False), (22, True), (0, True), (5, True), (6, False), (12, False)):
            self.hour = hour
            self.assertEqual(night_work.is_night(self.frame(0.0)), night, hour)
        menu = {**self.frame(0.0), "status_code": 0, "clock": {"hour": 0}}
        self.assertFalse(night_work.is_night(menu) or night_work.is_night({}) or night_work.is_night(None))

    def test_the_bonus_is_what_the_card_says(self):
        for base, bonus in ((1460.0, 370.0), (1380.0, 350.0), (1000.0, 250.0), (770.0, 190.0)):
            self.assertEqual(night_work.bonus_eur(base), bonus)  # Math.round in special_jobs.js

    def run_job(self, accept, pickup, dropoff, kind="offers"):
        """Pay with and without the night bonus for a job taken at these hours."""
        self.hour = accept
        self.tick()
        if kind == "offers":
            self.jobs.generate_offers(POIS, self.frame(0.0))
        else:
            self.jobs.generate_ride_offers(POIS, self.frame(0.0))
        job = self.jobs.accept_offer(next(o for o in getattr(self.jobs, kind) if not is_special(o))["id"])
        self.hour = pickup
        self.tick()
        self.go(job["pickup"])
        self.wait(3)
        self.hour = dropoff
        done = self.finish()
        rec = done["record"]
        streak = done["streak_bonus_eur"]
        return done, job["base_eur"], rec["total_eur"] - rec["base_eur"] - rec["clean_bonus_eur"] - rec["time_bonus_eur"] - streak

    def test_crossing_the_boundary(self):
        for hours, night in (((12, 12, 12), False), ((21, 21, 22), False), ((21, 22, 22), True), ((5, 6, 6), True), ((23, 23, 7), True)):
            done, base, extra = self.run_job(*hours)
            self.assertEqual(extra, night_work.bonus_eur(base) if night else 0.0, hours)
            self.assertEqual("Night +€" in done["message"], night)

    def test_rides_pay_the_night_rate_too(self):
        _, base, extra = self.run_job(23, 23, 23, "ride_offers")
        self.assertEqual(extra, night_work.bonus_eur(base))
        self.assertGreater(extra, 0.0)

    def test_unmarked_parcels_only_at_night_and_always_fit(self):
        self.assertEqual(self.board("unmarked"), [])
        for model in [c["name"] for c in CAR_CATALOG]:
            self.model, self.hour = model, 23
            self.tick()
            offers = [o for o in self.jobs.offers if o.get("unmarked")]
            self.assertEqual(len(offers), 2, model)
            for offer in offers:
                self.assertIn(offer["cargo"], UNMARKED_TITLES)
                self.assertEqual(self.cargo.block_reason(offer), "", model)
            self.assertEqual(sum(not is_special(o) and not o.get("too_big") for o in self.jobs.offers), 4)
        self.hour = 6
        self.tick()
        self.assertFalse(any(o.get("unmarked") for o in self.jobs.offers))

    def take_unmarked(self):
        self.hour = 23
        self.tick()
        offer = self.board("unmarked")[0]
        job = self.jobs.accept_offer(offer["id"])
        self.tick()
        self.assertNotIn(offer["id"], {o["id"] for o in self.jobs.offers})
        self.go(job["pickup"])
        self.wait(3)
        self.x, self.z = -9000.0, -9000.0
        return self.jobs.active

    def test_unmarked_pays_in_time(self):
        job = self.take_unmarked()
        plain = night_work.compute_contract_payout(job["distance_m"], job["approach_km"] * 1000.0)["base_eur"]
        self.assertAlmostEqual(job["base_eur"], plain * 1.5, delta=15.0)
        done = self.finish()
        self.assertEqual(done["amount"], job["base_eur"] + job["clean_bonus_eur"] + night_work.bonus_eur(job["base_eur"]))

    def test_unmarked_too_late_pays_nothing(self):
        job = self.take_unmarked()
        before = self.balance()
        events, _ = self.wait(job["target_sec"] - 5)
        self.assertEqual(events, [])
        self.assertEqual(self.news.count("One Minute Left"), 1)
        events, live = self.wait(10)
        self.assertEqual([e["kind"] for e in events], ["contract_failed"])
        self.assertIsNone(self.jobs.active)
        self.assertIsNone(self.db.get_active_contract())
        self.assertEqual(self.balance(), before)

    def test_being_in_the_zone_in_time_is_enough(self):
        job = self.take_unmarked()
        self.go(job["dropoff"])
        self.wait(job["target_sec"] + 10, kmh=20.0)
        self.assertGreater(self.wait(3)[0][-1]["amount"], 0.0)

    def test_the_limit_is_fair(self):
        route = {"points": [[0.0, 0.0], [5000.0, 0.0], [10000.0, 0.0]], "maneuvers": [{}, {}]}
        free = night_work.fair_limit_sec(route, 10000.0, [])
        self.assertEqual(free, 570)  # 450 s at 80 km/h + 2 turns, then 15% and 30 s, in steps of 15
        dense = {**route, "points": [[x * 100.0, 0.0] for x in range(101)]}
        self.assertGreater(night_work.fair_limit_sec(dense, 10000.0, [CAMERA]), night_work.fair_limit_sec(dense, 10000.0, []))
        for km in (0.5, 1, 3, 8, 15):  # never needs more than an average of 70 km/h
            line = {"points": [[0.0, 0.0], [km * 1000.0, 0.0]], "maneuvers": []}
            self.assertLess(km / (night_work.fair_limit_sec(line, km * 1000.0, []) / 3600.0), 70.0)

    def test_switching_off_mid_job(self):
        job = self.take_unmarked()
        self.career.set_config({"night_work": False})
        self.tick()
        self.assertFalse(any(o.get("unmarked") for o in self.jobs.offers))
        self.assertNotIn("night_pct", self.jobs.get_snapshot()["offers"][0])
        self.assertEqual(self.finish()["amount"], job["base_eur"] * 1 + job["clean_bonus_eur"] + night_work.bonus_eur(job["base_eur"]))


class Saves(Rig):
    def test_switched_off_is_the_old_board(self):
        self.career.set_config({"car_delivery": False, "night_work": False})
        self.hour = 23
        plain = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"), rng=random.Random(5))
        plain.cargo = self.cargo
        strip = lambda offers: [{k: v for k, v in o.items() if k != "id"} for o in offers]
        for _ in range(5):
            self.assertEqual(strip(plain.generate_offers(POIS)), strip(self.jobs.generate_offers(POIS)))
            self.tick()
            self.assertFalse(self.special.wants_refill)
        active = self.jobs.accept_offer(self.jobs.offers[0]["id"])
        self.assertFalse({"night", "car_delivery", "unmarked"} & set(active))
        self.assertEqual(set(self.jobs.get_snapshot()) - set(plain.get_snapshot()), set())

    def test_jobs_accepted_before_the_update_finish_as_they_were(self):
        stop = {"name": "A", "x": 2000.0, "z": 0.0, "radius_m": 30.0, "category": "garage"}
        self.db.set_active_contract({
            "id": "old", "job_type": "courier", "cargo": "Race Brake Fluid Crate", "stage": "to_dropoff", "pickup": stop, "dropoff": stop,
            "base_eur": 500.0, "clean_bonus_eur": 100.0, "time_bonus_eur": 0.0, "target_sec": None, "distance_km": 3.0, "clean": True,
        })
        self.hour = 23
        self.build()
        self.assertEqual(self.finish()["amount"], 600.0)

    def test_the_original_opens_the_save(self):
        tables = lambda: {r[0] for r in self.db._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        before = tables()
        self.hour = 23
        job = self.deliver(MX5)
        self.assertEqual(tables(), before)
        json.dumps(self.db.get_meta_json("delivery_state"))
        old = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"))
        self.assertEqual((old.active["job_type"], old.active["cargo"]), ("courier", MX5))
        self.go(job["dropoff"])
        events = []
        for _ in range(20):
            self.now += 0.2
            events += old.update(self.frame(0.0), now=self.now)[0]
        self.assertEqual(events[-1]["amount"], job["base_eur"] + job["clean_bonus_eur"])
        self.assertEqual(old.get_snapshot()["history"][0]["cargo"], MX5)


class Endpoints(unittest.TestCase):
    """The rules that live in the app itself: who may accept, and what a delivery pays."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "data").mkdir()
        self.addCleanup(setattr, ingame_nav, "game_writes", ingame_nav.game_writes)
        with mock.patch.object(server, "REPO_ROOT", Path(tmp.name)), contextlib.redirect_stdout(io.StringIO()):
            self.app = server.EifelCompanionApp(demo_mode=True, enable_beep=False)
        self.addCleanup(self.app.db.close)
        self.app.contracts.generate_offers(self.app._cached_pois, self.app.latest_telemetry)

    def post(self, handler, **body):
        req = mock.Mock(spec=HttpRequest)
        req.json.return_value = body
        with contextlib.redirect_stdout(io.StringIO()):
            return asyncio.run(handler(req, {}))[1]

    def offer(self, special):
        return next(o for o in self.app.contracts.offers if bool(o.get("car_delivery")) == special)

    def test_a_delivery_needs_no_owned_car_but_a_career(self):
        app = self.app  # demo mode sits in a Temerario
        with self.assertRaisesRegex(ValueError, "starter"):
            self.post(app._api_accept_contract, offer_id=self.offer(True)["id"])
        app.garage.buy_catalog_car("mazda_mx5_na")
        with self.assertRaisesRegex(ValueError, "Unowned"):
            self.post(app._api_accept_contract, offer_id=self.offer(False)["id"])
        offer = self.offer(True)
        res = self.post(app._api_accept_contract, offer_id=offer["id"])
        self.assertEqual(res["contract"]["base_eur"], offer["base_eur"])
        self.assertEqual(res["contract"]["payout_mult"], 1.0)
        res = self.post(app._api_delivery_skip, offer_id=offer["id"], missing=True)
        self.assertTrue(res["cancelled"])
        self.assertEqual(app.special.missing, {offer["car_delivery"]["catalog_id"]})

    def test_the_own_cars_multiplier_stays_out_of_it(self):
        self.app.db.record_transaction(kind="income", amount=900000, title="Job · test")
        self.app.garage.buy_catalog_car("mazda_mx5_na")
        self.app.garage.buy_catalog_car("lambo_temerario")
        offer = self.offer(True)
        self.assertEqual(self.post(self.app._api_accept_contract, offer_id=offer["id"])["contract"]["base_eur"], offer["base_eur"])


if __name__ == "__main__":
    unittest.main()
