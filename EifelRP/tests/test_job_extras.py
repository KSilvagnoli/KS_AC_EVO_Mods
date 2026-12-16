"""Job extras and requirements, on an empty save. Run: python -m unittest discover tests"""

import json
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import job_extras
from backend.car_catalog import CAR_BY_ID
from backend.career import CareerEngine
from backend.cargo import CargoEngine, cargo_spec
from backend.cargo_items import LOADS
from backend.contracts import ContractEngine
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.job_extras import CAP_PCT, KINDS, MAX_G, NEED_NAME, NEED_PCT, JobExtras, bends_per_km, load_extra, passes_camera
from backend.router import EifelRoadRouter
from backend.special_jobs import SpecialJobs

POIS = [
    {"id": i + 1, "name": f"{cat} {i}", "category": cat, "x": 1000.0 + 900.0 * i, "z": 1000.0 + 400.0 * (i % 3), "radius_m": 30.0}
    for i, cat in enumerate(["garage", "delivery", "fuel", "landmark", "custom"] * 2)
]
CAMERA = {"id": 99, "name": "Camera", "category": "blitzer", "x": 5000.0, "z": 0.0, "radius_m": 30.0, "speed_limit_kmh": 50}
MX5, RS6 = "Mazda MX-5 NA", CAR_BY_ID["audi_rs6_avant"]["name"]


class Rules(unittest.TestCase):
    def test_every_load_has_a_kind_and_every_kind_a_load(self):
        self.assertEqual(set(KINDS), set(LOADS))
        for title, kind in KINDS.items():
            self.assertTrue(0 <= kind.pct <= 20 and kind.pct % 5 == 0, title)
            self.assertEqual(bool(kind.word), kind.pct > 0, title)
            self.assertLessEqual(set(kind.suits), set(NEED_NAME), title)
        for low, high in NEED_PCT.values():
            self.assertTrue(20 <= low < high <= 50)

    def test_load_extra_follows_size_and_weight(self):
        for title, size, low, high in (
            ("Unmarked Envelope", None, 0, 0), ("Steward Briefing Folder", "small", 0, 0), ("10W-60 Motorsport Oil Case", "medium", 5, 5),
            ("Pallet of Washer Fluid", "medium", 25, 25), ("Pallet of Washer Fluid", "large", 45, 50), ("Set of Four Slicks", "large", 45, 50),
        ):
            pct, word = load_extra({"cargo": title, "cargo_size": size} if size else {"cargo": title})
            self.assertTrue(low <= pct <= high, (title, pct))
        self.assertEqual(load_extra({"cargo": "Pallet of Washer Fluid", "cargo_size": "large"})[1], "Heavy")
        self.assertEqual(load_extra({"cargo": "Set of Four Slicks", "cargo_size": "large"})[1], "Bulky")
        for title, variants in LOADS.items():
            pcts = [load_extra({"cargo": title, "cargo_size": s})[0] for s, v in zip(("small", "medium", "large"), variants) if v]
            self.assertEqual(pcts, sorted(pcts), title)
            self.assertLessEqual(max(pcts), 50)

    def test_bends_come_from_the_road_not_from_its_points(self):
        self.assertEqual(bends_per_km([[0, 0], [1000, 0]]), 0.0)
        zigzag = [[i * 100.0, 100.0 * (i % 2)] for i in range(20)]
        split = [p for a, b in zip(zigzag, zigzag[1:]) for p in (a, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2])] + [zigzag[-1]]
        self.assertGreater(bends_per_km(zigzag), 400.0)
        self.assertAlmostEqual(bends_per_km(zigzag), bends_per_km(split), delta=1.0)
        self.assertEqual(bends_per_km([]), 0.0)

    def test_a_camera_counts_only_beside_the_road(self):
        self.assertTrue(passes_camera([[0, 20], [9000, 20]], [CAMERA]))
        self.assertFalse(passes_camera([[0, 80], [9000, 80]], [CAMERA]))
        self.assertFalse(passes_camera([[0, 20], [9000, 20]], [{**CAMERA, "speed_limit_kmh": None}]))


class Cameras:
    _config = {"blitzer_enabled": True}


class Extras(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "x.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car("mazda_mx5_na")
        self.career = CareerEngine(self.db, self.garage, random.Random(3))
        self.model = MX5
        self.damage, self.g, self.now = 0.0, 0.0, 100.0
        self.build()

    def build(self):
        self.cargo = CargoEngine(self.db, self.garage, self.career)
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"), rng=random.Random(5))
        self.cargo.attach(self.jobs)
        self.cameras = Cameras()
        self.extras = JobExtras(self.cargo, self.cameras, random.Random(7))
        self.extras.attach(self.jobs)

    def frame(self, x=5.0, z=5.0, kmh=60.0):
        return {
            "connected": True, "live": True, "status_code": 2, "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": self.model}, "clock": {"formatted": "12:00:00", "session_sec": int(self.now)},
            "car": {"x": x, "z": z, "speed_kmh": kmh, "fuel": 30.0, "max_fuel": 60.0, "car_damage": [0, 0, 0, 0, self.damage], "acc_g": [self.g, 0.0, 0.0]},
        }

    def tick(self, dt=0.1, **kw):
        self.now += dt
        frame = self.frame(**kw)
        self.garage.update(frame)
        self.cargo.update(frame)
        return self.jobs.update(frame, now=self.now)[0]

    def offer(self, cargo="Sealed Motorsport Parcel", needs=(), road=0, limit=300, size="small", **extra):
        """Puts one offer of 1000 base on the board."""
        self.garage.update(self.frame())
        stop = {"name": "A", "x": 0.0, "z": 0.0, "radius_m": 30.0, "category": "garage"}
        offer = {
            "id": "o1", "job_type": "courier", "cargo": cargo, "cargo_size": size, "tier": "mid", "pickup": stop,
            "dropoff": {**stop, "name": "B", "x": 5000.0}, "distance_m": 5000, "distance_km": 5.0, "approach_km": 0.0, "has_approach": False,
            "base_eur": 1000.0, "clean_bonus_eur": 200.0, "time_bonus_eur": 0.0, "max_eur": 1200.0, "target_sec": None,
            "deal": {"road": road, "limit_sec": limit, "camera": True, "needs": [list(n) for n in needs]}, **extra,
        }
        self.jobs.offers = [offer]
        return offer

    def accept(self, *args, mult=1.0, **kw):
        self.offer(*args, **kw)
        self.jobs.accept_offer("o1", payout_mult=mult)
        return self.jobs.active

    def load_up(self):
        for _ in range(20):
            self.tick(kmh=0.0)
        self.assertEqual(self.jobs.active["stage"], "to_dropoff")

    def deliver(self):
        """Drives to the drop-off and returns what the bank got for it."""
        self.g = 0.0
        self.tick(x=2000.0)
        before = self.db.get_wallet()["balance"]
        for _ in range(20):
            self.tick(x=5000.0, kmh=0.0)
        self.assertIsNone(self.jobs.active)
        return round(self.db.get_wallet()["balance"] - before, 2)

    def receipt(self):
        return next(t for t in self.db.list_transactions(limit=5) if t["title"].startswith("Job"))["detail"]

    def state(self, kind):
        return next(n for n in self.jobs.latest_live["needs"] if n["kind"] == kind)["state"]

    # --- What it adds up to ---
    def test_extras_add_up_on_the_base(self):
        view = self.extras.view(self.offer("Trackside Press Lens Box", [("fragile", 40)], road=10, size="medium"), 1.5)
        self.assertEqual([(e["name"], e["pct"], e["eur"]) for e in view["extra_pay"]], [
            ("Load", 5, 80.0), ("Delicate", 20, 300.0), ("Bendy Road", 10, 150.0), ("Fragile", 40, 600.0),
        ])
        self.assertEqual((view["base_eur"], "deal" in view), (1000.0, False))
        job = self.accept("Trackside Press Lens Box", [("fragile", 40)], road=10, size="medium", mult=1.5)
        self.assertEqual([e["eur"] for e in job["extra_pay"]], [80.0, 300.0, 150.0, 600.0])
        self.assertEqual((job["base_eur"], job["clean_bonus_eur"], job["max_eur"]), (1500.0, 300.0, 1800.0))

    def test_the_cap(self):
        self.model = RS6
        needs = [("fragile", 50), ("scratch", 40), ("discreet", 35)]
        terms = self.extras.terms(self.offer("Village Band Drum Kit", needs, road=15, size="large"))
        self.assertEqual(sum(t["pct"] for t in terms), CAP_PCT)
        self.assertTrue(all(t["pct"] > 0 for t in terms))

    def test_cargo_space_off_means_no_load_extra(self):
        offer = self.offer("Mechanic's Tools", size="medium")
        self.assertEqual([t["kind"] for t in self.extras.terms(offer)], ["load"])
        self.career.set_config({"cargo_space": False})
        self.assertEqual(self.extras.terms(offer), [])

    def test_the_switch(self):
        job = dict(self.accept("Artisan Bakery Delivery", [("scratch", 30)]))
        self.assertTrue(job["extra_pay"])
        self.career.set_config({"job_extras": False})
        self.load_up()
        self.assertEqual(self.deliver(), 1000.0 + 200.0 + sum(e["eur"] for e in job["extra_pay"]))  # promised
        for offer in self.jobs.generate_offers(POIS):
            self.assertNotIn("deal", offer)
        self.assertNotIn("extra_pay", self.extras.view(self.offer("Artisan Bakery Delivery", [("scratch", 30)]), 1.0))
        self.assertNotIn("extra_pay", self.accept("Artisan Bakery Delivery", [("scratch", 30)]))

    def test_clean_streak_and_night_stay_on_the_plain_base(self):
        special = SpecialJobs(self.garage, self.career, None, self.cargo)
        special.attach(self.jobs)
        special.night = True
        self.db.set_clean_streak(2)
        job = self.accept("Artisan Bakery Delivery", [("scratch", 30)])
        night = job["night"]["eur"]
        self.assertEqual(night, 250.0)
        self.assertEqual([e["eur"] for e in job["extra_pay"]], [150.0, 300.0])
        self.load_up()
        self.assertEqual(self.deliver(), 1000.0 + 200.0 + 100.0 + 250.0 + 450.0)

    # --- Old saves ---
    def test_old_offers_and_jobs_keep_their_pay(self):
        offer = self.offer()
        del offer["deal"]
        self.assertIs(self.extras.view(offer, 2.0), offer)
        self.jobs.accept_offer("o1")
        self.assertNotIn("extra_pay", self.jobs.active)
        self.build()  # the same save, opened again
        self.load_up()
        self.assertNotIn("needs", self.jobs.latest_live)
        self.assertEqual(self.deliver(), 1200.0)
        self.assertNotIn("base", self.receipt())

    def test_a_job_survives_a_restart_and_the_original_can_read_it(self):
        self.accept("Artisan Bakery Delivery", [("scratch", 30)])
        self.load_up()
        self.damage = 5.0
        self.tick(x=100.0)
        self.build()
        self.assertTrue(json.dumps(self.jobs.active))
        self.assertEqual(self.jobs.active["base_eur"], 1000.0)
        self.assertEqual([e.get("missed", False) for e in self.jobs.active["extra_pay"]], [False, True])
        self.jobs.extras = None  # like the original EifelRP: the plain job is complete without the extras
        self.jobs.cargo = None
        self.assertEqual(self.jobs.get_snapshot()["active"]["base_eur"], 1000.0)

    # --- Requirements ---
    def miss(self, events, name):
        self.assertEqual([e["title"] for e in events if e["kind"] == "requirement_missed"], [f"{name}: Missed"])

    def test_fragile_forgives_spikes_and_brisk_driving(self):
        self.accept("Trackside Press Lens Box", [("fragile", 40)])
        self.load_up()
        self.g = 0.8
        for _ in range(100):
            self.assertEqual(self.tick(x=500.0), [])
        self.g = 4.0  # a curb
        self.assertEqual(self.tick(x=500.0), [])
        self.g = 0.0
        for _ in range(30):
            self.assertEqual(self.tick(x=500.0), [])
        self.assertEqual(self.state("fragile"), "ok")
        self.g = 1.1
        events = [e for _ in range(20) for e in self.tick(x=600.0)]
        self.miss(events, "Fragile")
        self.assertEqual(self.state("fragile"), "missed")
        self.assertEqual(self.deliver(), 1000.0 + 200.0 + 200.0)
        self.assertIn("base €1000, delicate +€200, fragile missed".replace(", ", " · "), self.receipt())
        self.assertGreater(MAX_G, 0.8)

    def test_not_a_scratch(self):
        self.accept(needs=[("scratch", 30)])
        self.damage = 30.0  # before the pickup: not this job's business
        self.load_up()
        self.assertEqual(self.tick(x=100.0), [])
        self.damage = 32.0
        self.miss(self.tick(x=200.0), "Not a Scratch")
        self.assertEqual(self.tick(x=300.0), [])  # said once
        self.assertEqual(self.deliver(), 1200.0)

    def test_discreet(self):
        self.accept(needs=[("discreet", 30)])
        self.load_up()
        self.assertEqual(self.tick(x=100.0), [])
        self.jobs.note_blitzer_ticket()
        self.miss(self.tick(x=200.0), "Discreet")
        self.assertEqual(self.deliver(), 1000.0)  # the clean bonus is gone by its own rule

    def test_serve_hot(self):
        self.accept("Artisan Bakery Delivery", [("hot", 40)], limit=5)
        for _ in range(100):
            self.tick(x=1000.0)  # the clock starts at the pickup
        self.load_up()
        self.assertEqual([e for _ in range(40) for e in self.tick(x=1000.0)], [])
        self.miss([e for _ in range(30) for e in self.tick(x=1000.0)], "Serve Hot")

    def test_serve_hot_holds_while_stopping_at_the_dropoff(self):
        job = self.accept("Artisan Bakery Delivery", [("hot", 40)], limit=5)
        self.load_up()
        job["elapsed_sec"] = 4.9
        self.assertEqual(self.deliver() - 1200.0, sum(e["eur"] for e in job["extra_pay"]))

    def test_tidy_car_is_looked_at_once_at_the_pickup(self):
        self.accept("Steward Briefing Folder", [("tidy", 20)])
        self.damage = 25.0
        self.tick(x=500.0)
        self.assertEqual(self.state("tidy"), "wait")
        self.damage = 5.0
        self.tick(x=500.0)
        self.assertEqual(self.state("tidy"), "ok")
        self.load_up()
        self.tick(x=100.0)
        self.damage = 60.0
        self.assertEqual(self.tick(x=200.0), [])
        self.assertEqual(self.state("tidy"), "ok")

    def test_tidy_car_missed(self):
        self.accept("Steward Briefing Folder", [("tidy", 20)])
        self.damage = 25.0
        self.load_up()
        self.assertEqual(self.state("tidy"), "missed")

    def test_trunk_only(self):
        self.model = RS6
        self.db.record_transaction(kind="income", amount=1e6, title="x")
        self.garage.buy_catalog_car("audi_rs6_avant")
        self.accept("10W-60 Motorsport Oil Case", [("trunk", 25)], size="medium")
        self.load_up()
        self.assertNotIn(self.cargo.placement()["places"][0]["zone"], ("trunk", "front"))  # small things ride in the cabin
        self.assertEqual(self.tick(kmh=5.0), [])
        self.assertEqual(self.state("trunk"), "wait")
        self.tick(kmh=0.0)
        self.cargo.move("trunk", 1)
        self.tick(kmh=0.0)
        self.assertEqual(self.state("trunk"), "ok")
        self.cargo.move(next(z for z in self.zones() if z not in ("trunk", "front")), 1)
        self.miss(self.tick(x=50.0, kmh=40.0), "Trunk Only")

    def zones(self):
        return [p["zone"] for p in self.cargo.view(self.jobs.active)["load"]["places"] if p["room"]]

    # --- What is offered ---
    def test_requirements_only_where_they_make_sense(self):
        can = self.extras._can_have
        offer = self.offer("10W-60 Motorsport Oil Case", size="medium")
        self.assertTrue(can(offer, "scratch") and can(offer, "discreet") and can(offer, "trunk"))
        self.assertFalse(can(offer, "hot") or can(offer, "fragile") or can(offer, "tidy"))
        self.cameras._config = {"blitzer_enabled": False}
        self.assertFalse(can(offer, "discreet"))
        offer["deal"]["camera"] = False
        self.cameras._config = {"blitzer_enabled": True}
        self.assertFalse(can(offer, "discreet"))
        food = self.offer("Artisan Bakery Delivery")
        self.assertTrue(can(food, "hot"))
        self.assertFalse(can({**food, "target_sec": 200}, "hot"))
        self.model = CAR_BY_ID["ferrari_sf25"]["name"]  # no trunk
        self.assertFalse(can(self.offer("10W-60 Motorsport Oil Case"), "trunk"))

    def test_the_board_keeps_jobs_without_a_requirement(self):
        seen, two, jobs = 0, 0, 0
        rng = random.Random(1)
        for cid in [*CAR_BY_ID, *rng.sample(sorted(CAR_BY_ID), 40)]:
            self.model = CAR_BY_ID[cid]["name"]
            self.tick()
            for _ in range(3):
                self.jobs.generate_offers(POIS)
                self.model = CAR_BY_ID[rng.choice(sorted(CAR_BY_ID))]["name"]
                for _ in range(2):
                    fits = [o for o in self.jobs.offers if not self.cargo.block_reason(o)]
                    if _:
                        self.assertGreaterEqual(len(fits), 4, self.model)
                        self.assertGreaterEqual(sum(not o["deal"]["needs"] for o in fits), 2, self.model)
                    self.tick()
                needs = [len(o["deal"]["needs"]) for o in self.jobs.offers]
                jobs, seen, two = jobs + len(needs), seen + sum(n > 0 for n in needs), two + sum(n == 2 for n in needs)
                self.assertLessEqual(max(needs), 2)
        self.assertTrue(0.18 < seen / jobs < 0.32, seen / jobs)
        self.assertTrue(0 < two < seen / 4)

    def test_the_phone_sees_the_extras_and_the_rules(self):
        self.tick()
        for _ in range(10):
            self.jobs.generate_offers(POIS)
            for offer in self.jobs.get_snapshot()["offers"]:
                self.assertNotIn("deal", offer)
                for extra in offer.get("extra_pay", ()):
                    self.assertEqual(extra["need"], "text" in extra)
        self.offer("Artisan Bakery Delivery", [("hot", 40)], limit=305)
        shown = self.jobs.get_snapshot()["offers"][0]["extra_pay"]
        self.assertEqual([e["kind"] for e in shown], ["type", "hot"])
        self.assertIn("5:05", shown[-1]["text"])


if __name__ == "__main__":
    unittest.main()
