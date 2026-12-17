"""Career and workshop rules, on an empty save. Run: python -m unittest discover tests"""

import json
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import ingame_nav, ingame_workshop
from backend.career import CareerEngine
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.workshop import Workshop

GARAGE = {"name": "Bilstein Competence Center", "category": "garage", "x": 500.0, "z": 500.0, "radius_m": 32.0}
PARTS = "content\\cars\\ks_mazda_mx5_na\\presets\\parts\\"


class CareerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car("mazda_mx5_na")
        self.career = CareerEngine(self.db, self.garage, random.Random(3))
        self.x = self.now = 0.0

    def tick(self, x=0.0, z=9999.0, kmh=80.0, **car):
        self.now += 0.18
        frame = {
            "connected": True, "live": True, "status_code": 2, "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": "Mazda MX-5 NA"}, "clock": {"formatted": "12:00:00"},
            "car": {"x": x, "z": z, "speed_kmh": kmh, "brake": 0.0, "rpms": 3000, "max_rpm": 7000, "acc_g": [0, 0, 0], **car},
        }
        self.garage.update(frame)
        return self.career.update(frame, [GARAGE], self.now)[0]

    def drive(self, km, **car):
        events = []
        for _ in range(int(km * 250)):
            self.x += 4.0
            events += self.tick(self.x, **car)
        return [e["kind"] for e in events]

    def test_license_suspends_and_comes_back(self):
        self.assertIsNone(self.career.note_ticket(4))
        self.assertEqual(self.career.note_ticket(4)["kind"], "license_suspended")
        self.assertTrue(self.career.job_block("passenger") and self.career.job_block("taxi"))
        self.assertEqual(self.career.job_block("courier"), "")
        self.assertIn("license_restored", self.drive(41))
        self.assertEqual(self.career.license["points"], 4)
        self.assertIn("license_point_cleared", self.drive(25))

    def test_switched_off_rules_do_nothing(self):
        self.career.set_config({"license": False, "servicing": False})
        self.assertIsNone(self.career.note_ticket(8))
        self.career._car(self.garage.owned[0])
        self.drive(5)
        self.assertEqual(set(self.career._car(self.garage.owned[0])["wear"].values()), {100.0})

    def test_wear_and_service(self):
        self.drive(5)
        car = self.garage.owned[0]
        wear = self.career._car(car)["wear"]
        self.assertTrue(all(90 < left < 100 for left in wear.values()))
        wear["brakes"] = 5.0
        self.assertIn("worn out", self.career.job_block("passenger"))
        away = self.career._car_view(car)["parts"][2]["price"]
        self.tick(500.0, 500.0, kmh=0.0)
        here = self.career._car_view(car)["parts"][2]["price"]
        self.assertLess(here, away)
        before = self.db.get_wallet()["balance"]
        self.career.service(car["id"], ["brakes"])
        self.assertEqual(before - self.db.get_wallet()["balance"], here)
        self.assertEqual(self.career.job_block("passenger"), "")

    def test_used_car_deal(self):
        self.db.record_transaction(kind="income", amount=900000, title="Job · test")
        while not any(entry["fault"] for entry in self.career.market["listings"]):
            self.career.rotate_market()
        listing = next(entry for entry in self.career.market["listings"] if entry["fault"])
        shown = self.career._listing_view(listing)
        self.assertNotIn("floor", shown)
        self.assertIsNone(shown["fault"])
        floor = listing["floor"]
        self.career.inspect(listing["id"])
        self.assertLess(listing["floor"], floor)
        self.assertEqual(self.career.offer(listing["id"], listing["floor"] - 20), "counter")
        self.assertEqual(self.career.offer(listing["id"], listing["floor"]), "accepted")
        car, _ = self.career.buy_used(listing["id"])
        self.assertTrue(self.career.cars[str(car["id"])]["fault"]["known"])

    def test_parts_list_and_order(self):
        logs = self.dir / "Logs"
        logs.mkdir()
        app = self.dir / "app"
        app.mkdir()
        old, ingame_workshop.send_builds.__defaults__ = ingame_workshop.send_builds.__defaults__, (app,)
        self.addCleanup(setattr, ingame_workshop.send_builds, "__defaults__", old)
        shop = Workshop(self.db, self.dir / "none", ingame_workshop.GameLog(logs))
        shop.cars["guid"] = {
            "guid": "guid", "folder": "ks_mazda_mx5_na", "model": "Mazda MX-5 NA", "catalog_id": "mazda_mx5_na",
            "tier": "starter", "year": 1990, "saved_at": 0.0, "parts": [], "data": b"", "page_id": "p",
        }
        key = PARTS + "physics\\miata_18engine.compatiblepart"
        line = json.dumps({"car": "ks_mazda_mx5_na", "i": 0, "n": 1, "rows": [[key, "x", "part", "", 0, 0]]})
        (logs / "log-1.txt").write_text(
            f"[ui] KSWPARTS {line} \n[physics] POWER CLASS INDEX: 76.8 (ks_mazda_mx5_na) PW:84404.0 (113.1 HP) W:1098.12\n"
        )
        shop._stamps["guid"] = (0, 0)
        shop.lists, shop.power = ({}, {})
        lists, power = shop.log.read()
        shop.lists.update(lists)
        self.assertEqual(power["ks_mazda_mx5_na"], {"pi": 76.8, "hp": 113, "kg": 1098})
        self.assertEqual(shop.quote("guid", key, "Bilstein Competence Center")["price"], 1870.0)
        self.assertEqual(shop.quote("guid", key, None)["price"], 2200.0)
        shop.order("guid", key)
        sent = json.loads((app / "builds.json").read_text())
        self.assertEqual(sent["builds"][0]["parts"], [key])
        with self.assertRaises(ValueError):
            shop.quote("guid", key, None)

    def test_demo_mode_never_writes_for_the_game(self):
        self.addCleanup(setattr, ingame_nav, "game_writes", True)
        ingame_nav.game_writes = False
        self.assertFalse(ingame_nav.write_for_game(self.dir / "x.json", {"v": 1}))
        self.assertFalse((self.dir / "x.json").exists())


if __name__ == "__main__":
    unittest.main()
