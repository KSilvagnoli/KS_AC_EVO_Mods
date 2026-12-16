"""Filters on the job boards, on an empty save. Run: python -m unittest discover tests"""

from pathlib import Path
import json
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.car_catalog import CAR_BY_ID
from backend.career import CareerEngine
from backend.cargo import CargoEngine, cargo_spec
from backend.cargo_items import LOADS
from backend.contracts import ContractEngine, _classify_tier
from backend.database import EifelDatabase
from backend.economy import EconomyEngine
from backend.garage import GarageEngine
from backend.job_extras import JobExtras
from backend.job_filters import GROUP_OF, META_KEY, JobFilters
from backend.router import EifelRoadRouter
from backend.special_jobs import SpecialJobs

# Both near and far from each other, so that every trip length exists for every kind of place.
POIS = [
    {"id": i + 1, "name": f"{cat} {i}", "category": cat, "x": 1000.0 + 700.0 * i, "z": 1000.0 + 400.0 * (i % 3), "radius_m": 30.0}
    for i, cat in enumerate(["garage", "delivery", "fuel", "landmark", "custom"] * 3)
]
STRICT = {"trip": ["long"], "away": ["1"], "cargo": ["fluids"], "size": ["large"], "weight": ["heavy"], "fits": ["fits"], "pay": ["2500"],
          "need": ["trunk", "fragile"], "time": ["express"]}


class Filters(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "f.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car("mazda_mx5_na")
        self.career = CareerEngine(self.db, self.garage, random.Random(3))
        self.car("audi_rs6_avant")
        self.build()

    def build(self, filters=True):
        self.cargo = CargoEngine(self.db, self.garage, self.career)
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"), rng=random.Random(5))
        self.cargo.attach(self.jobs)
        self.extras = JobExtras(self.cargo, EconomyEngine(self.db), random.Random(7))
        self.extras.attach(self.jobs)
        self.special = SpecialJobs(self.garage, self.career, None, self.cargo, random.Random(4))
        self.special.attach(self.jobs)
        self.filters = JobFilters(self.db, self.cargo, self.extras, self.special)
        if filters:
            self.filters.attach(self.jobs)
        self.roll()

    def car(self, cid):
        self.frame = {
            "connected": True, "live": True, "status_code": 2, "game": {"mode": "Free Roam", "track": "Eifel"},
            "driver": {"car_model": CAR_BY_ID[cid]["name"]}, "clock": {"formatted": "12:00:00", "session_sec": 1},
            "car": {"x": 6000.0, "z": 1500.0, "speed_kmh": 50.0, "fuel": 30.0, "max_fuel": 60.0, "car_damage": [0, 0, 0, 0, 0]},
        }
        self.garage.update(self.frame)

    def roll(self):
        self.jobs.generate_offers(POIS, self.frame)
        self.jobs.generate_ride_offers(POIS, self.frame)
        self.jobs.generate_taxi_offers(POIS)

    def choose(self, section="courier", sort="", **rows):
        return self.filters.choose(section, {"set": rows, "sort": sort})

    def ours(self):
        """The plain courier jobs on the board."""
        return [o for o in self.jobs.offers if not o.get("car_delivery") and not o.get("unmarked")]

    def board(self, section="courier"):
        snap = self.jobs.get_snapshot()
        return snap[{"courier": "offers", "rides": "ride_offers", "taxi": "taxi_offers"}[section]], snap["filters"][section]

    def share(self, rounds=15, **rows):
        """How much of the new jobs that fit is a match."""
        self.choose(**rows)
        want, hits, total = self.filters.active("courier"), 0, 0
        for _ in range(rounds):
            self.roll()
            fits = [o for o in self.ours() if not self.cargo.block_reason(o)]
            hits, total = hits + sum(self.filters.matches("courier", o, want) for o in fits), total + len(fits)
        return hits / total

    # --- Nothing set ---
    def test_no_filter_means_the_same_jobs_as_before(self):
        def made(filters):
            self.build(filters)
            out = []
            for _ in range(12):
                self.roll()
                out.append([
                    [{k: v for k, v in o.items() if k != "id"} for o in pool] for pool in (self.ours(), self.jobs.ride_offers, self.jobs.taxi_offers)
                ])
            return json.dumps(out)

        self.assertEqual(made(False), made(True))
        offers, info = self.board()
        self.assertEqual([o["id"] for o in offers], [o["id"] for o in self.jobs.offers])
        self.assertTrue(all("match" not in o for o in offers))
        self.assertEqual((info["count"], info["set"], info["sort"], info["why"]), (0, {}, "", ""))

    # --- Each filter ---
    def test_every_load_is_in_one_group(self):
        self.assertEqual(set(GROUP_OF), set(LOADS))

    def test_the_board_looks_for_what_is_chosen(self):
        for rows, least in (
            ({"trip": ["long"]}, 1.0), ({"trip": ["short", "mid"]}, 1.0), ({"away": ["2"]}, 1.0), ({"cargo": ["food"]}, 1.0), ({"size": ["large"]}, 1.0),
            ({"weight": ["heavy"]}, 1.0), ({"time": ["relaxed"]}, 1.0), ({"time": ["express"]}, 0.45), ({"need": ["none"]}, 1.0),
            ({"need": ["fragile"]}, 0.4), ({"need": ["scratch"]}, 0.45), ({"need": ["trunk"]}, 0.4), ({"need": ["any"]}, 0.48), ({"trip": ["long"], "need": ["fragile"]}, 0.4),
            ({"cargo": ["fluids"], "size": ["large"], "trip": ["mid"]}, 0.9),
        ):
            got = self.share(**rows)
            self.assertGreaterEqual(got, least - 0.02, (rows, got))

    def test_matches_are_what_they_say(self):
        self.choose(size=["large"], trip=["mid", "long"])
        self.roll()
        offers, info = self.board()
        hits = [o for o in offers if o["match"]]
        self.assertEqual(info["matches"], len(hits))
        for shown in hits:
            offer = self.jobs.find_offer(shown["id"])
            pieces, liters, *_ = cargo_spec(offer)
            self.assertGreaterEqual(pieces * liters, 80.0)
            self.assertIn(_classify_tier(offer["distance_m"]), ("mid", "long"))

    def test_matches_come_first_and_nothing_disappears(self):
        self.choose(pay=["1000"], sort="pay")
        offers, _ = self.board()
        self.assertEqual({o["id"] for o in offers}, {o["id"] for o in self.jobs.offers})
        self.assertEqual([o["match"] for o in offers], sorted((o["match"] for o in offers), reverse=True))

    def test_the_least_pay_never_changes_what_is_made(self):
        def made():
            self.build()
            for _ in range(5):
                self.roll()
            return [(o["base_eur"], o["cargo"], o["deal"]) for o in self.ours()], [o["base_eur"] for o in self.jobs.ride_offers]

        before = made()
        for section in ("courier", "rides", "taxi"):
            self.assertFalse(self.choose(section, sort="pay", pay=["2500"]))
            self.assertIsNone(self.filters.wish(section))
        self.assertEqual(made(), before)

    def test_sorting(self):
        mult = self.garage.latest_current["payout_mult"]

        def pay(offer):
            base = round(offer["base_eur"] * mult / 10) * 10 if not offer.get("car_delivery") else offer["base_eur"]
            return base + sum(e["eur"] for e in offer.get("extra_pay", ()))

        for sort, key in (
            ("pay", lambda o: -pay(o)), ("rate", lambda o: -pay(o) / o["distance_km"]), ("trip", lambda o: o["distance_m"]), ("near", lambda o: o["approach_km"]),
        ):
            for section in ("courier", "rides"):
                self.choose(section, sort=sort)
                offers = [o for o in self.board(section)[0] if section != "courier" or o.get("load", {"fits": True})["fits"]]
                self.assertEqual([o["id"] for o in offers], [o["id"] for o in sorted(offers, key=key)], (section, sort))

    def test_car_deliveries_and_unmarked_packages_can_be_found(self):
        self.choose(type=["delivery"])
        offers, info = self.board()
        self.assertTrue(all(o["match"] == bool(o.get("car_delivery")) for o in offers))
        self.assertGreater(info["matches"], 0)
        self.choose(type=["unmarked"])
        self.assertIn("at night", self.board()[1]["why"])
        self.special.night = True
        self.roll()
        offers, info = self.board()
        self.assertGreater(info["matches"], 0)
        self.assertTrue(all(o["match"] == bool(o.get("unmarked")) for o in offers))

    # --- The limits ---
    def test_four_jobs_fit_every_car_with_the_strictest_filters(self):
        for cid in CAR_BY_ID:
            self.car(cid)
            for rows in (STRICT, {"need": ["fragile", "scratch", "discreet", "hot", "tidy", "trunk"]}, {"size": ["large"]}):
                self.choose(**rows)
                self.roll()
                self.cargo.update(self.frame)
                fits = [o for o in self.ours() if not self.cargo.block_reason(o)]
                self.assertGreaterEqual(len(fits), 4, (cid, rows))
                self.assertGreaterEqual(sum(not o["deal"]["needs"] for o in fits), 2, (cid, rows))
                self.assertGreaterEqual(len(self.board()[0]), 4)

    def test_why_nothing_can_match(self):
        self.car("ferrari_sf25")
        self.choose(size=["large"])
        self.roll()
        self.assertEqual(self.board()[1]["why"], "Your car can't take large loads.")
        self.choose(size=["small"], weight=["heavy"], cargo=["event"])
        self.assertEqual(self.board()[1]["why"], "There is no such cargo. Try fewer filters.")
        self.choose("taxi", pay=["4000"])
        self.assertIn("The best one here pays €", self.board("taxi")[1]["why"])

    def test_rides(self):
        self.assertTrue(self.choose("rides", style=["thrill"], trip=["long"]))
        before = [o["id"] for o in self.jobs.ride_offers]
        self.jobs._ride_refresh_rem_sec = 600.0
        with self.assertRaises(ValueError):  # still has to wait
            self.jobs.refresh_ride_offers(POIS, self.frame)
        self.assertEqual([o["id"] for o in self.jobs.ride_offers], before)
        self.jobs._ride_refresh_rem_sec = 0.0
        self.jobs.refresh_ride_offers(POIS, self.frame)
        self.assertEqual({o["ride_style"] for o in self.jobs.ride_offers}, {"thrill"})
        self.assertEqual({_classify_tier(o["distance_m"]) for o in self.jobs.ride_offers}, {"long"})
        self.assertEqual(len({o["passenger_name"] for o in self.jobs.ride_offers}), 3)
        self.assertEqual(self.jobs.ride_refresh_remaining_sec, 1200)
        self.jobs.ride_offers.pop()
        self.choose("rides", style=["vip"])
        self.jobs.replace_single_ride_offer(POIS, self.frame, style_key="thrill")
        self.assertEqual(sorted(o["ride_style"] for o in self.jobs.ride_offers), ["thrill", "thrill", "vip"])

    def test_nurbtaxi(self):
        self.choose("taxi", style=["pro"])
        self.jobs._taxi_refresh_rem_sec = 600.0
        with self.assertRaises(ValueError):
            self.jobs.refresh_taxi_offers(POIS)
        self.jobs._taxi_refresh_rem_sec = 0.0
        for _ in range(6):
            self.jobs.generate_taxi_offers(POIS)
            styles = [o["ride_style"] for o in self.jobs.taxi_offers]
            self.assertIn("pro", styles)
            self.assertEqual(len(set(styles)), 2)
        self.jobs.taxi_offers = [o for o in self.jobs.taxi_offers if o["ride_style"] != "pro"]
        self.jobs.replace_single_taxi_offer(POIS, style_key="pro")  # the guest who was just driven waits
        self.assertNotIn("pro", [o["ride_style"] for o in self.jobs.taxi_offers])
        self.choose("taxi", time=["relaxed"])
        self.jobs.generate_taxi_offers(POIS)
        self.assertEqual([o["ride_style"] for o in self.jobs.taxi_offers], ["tourist", "hotlap"])

    def test_the_running_job_is_left_alone(self):
        self.jobs.accept_offer(self.ours()[0]["id"])
        before = json.dumps(self.jobs.active, sort_keys=True)
        self.choose(**STRICT)
        self.roll()
        self.assertEqual(json.dumps(self.jobs.active, sort_keys=True), before)
        self.assertNotIn("match", self.jobs.get_snapshot()["active"])

    # --- Saving ---
    def test_choices_are_remembered_for_each_section(self):
        self.choose(trip=["long"], sort="pay")
        self.choose("rides", style=["vip"])
        self.build()
        self.assertEqual(self.board()[1]["set"], {"trip": ["long"]})
        self.assertEqual(self.board()[1]["sort"], "pay")
        self.assertEqual(self.board("rides")[1]["set"], {"style": ["vip"]})
        self.assertEqual(self.board("taxi")[1]["count"], 0)
        self.choose()
        self.build()
        self.assertEqual(self.board()[1]["count"], 0)

    def test_old_or_broken_saves_open(self):
        for saved in (None, [], "x", {"courier": 3}, {"courier": {"set": {"trip": "long", "gone": ["x"], "size": ["huge"]}, "sort": "?"}}):
            self.db.set_meta_json(META_KEY, saved)
            self.build()
            self.assertEqual(self.board()[1]["count"], 0)
        with self.assertRaises(ValueError):
            self.filters.choose("trucks", {})

    def test_a_choice_whose_switch_is_off_waits(self):
        self.choose(size=["large"], need=["fragile"], trip=["long"])
        self.career.set_config({"cargo_space": False, "job_extras": False})
        self.roll()
        offers, info = self.board()
        self.assertEqual(info["set"], {"trip": ["long"]})
        self.career.set_config({"cargo_space": True, "job_extras": True})
        self.assertEqual(self.board()[1]["count"], 3)

    def test_units(self):
        def labels():
            return " ".join(c["label"] for g in self.filters.groups("courier") for c in g["choices"])

        self.db.set_overlay_config({"units": "metric"})
        self.assertRegex(labels(), r"km.*kg")
        self.assertNotRegex(labels(), r"\b(mi|lb)\b")
        self.db.set_overlay_config({"units": "imperial"})
        self.assertNotRegex(labels(), r"\b(km|kg)\b")


if __name__ == "__main__":
    unittest.main()
