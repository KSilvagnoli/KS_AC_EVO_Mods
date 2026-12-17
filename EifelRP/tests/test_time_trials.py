"""Time trials on a made-up road, no road map needed. Run: python -m unittest discover tests"""

import math
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.contracts import EXPRESS_AVG_KMH, compute_contract_payout
from backend.car_catalog import CAR_TIERS
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.seed_pois import build_starter_pois
from backend.shared_route import clean_waypoint
from backend.time_trials import GATE_HALF_WIDTH_M, MEDALS, REFERENCE, ROUTES, TimeTrials, crossed, drive_time, medal_for, medal_pay, medal_times
from tools.time_trials import drive, frame

MX5, GR86 = "Mazda MX-5 NA", "Toyota GR86"
RID = ROUTES[0][0]


class Road:
    """A router whose road swings from side to side between any two places."""

    vectors_path = Path("no-map")

    def route(self, sx, sz, tx, tz, **_):
        far = math.hypot(tx - sx, tz - sz)
        ux, uz = (tx - sx) / far, (tz - sz) / far
        pts = []
        for i in range(0, int(far), 20):
            off = 150.0 * math.sin(i / 160.0)
            pts.append([sx + ux * i - uz * off, sz + uz * i + ux * off])
        pts.append([tx, tz])
        return {"mode": "road", "points": pts, "distance_m": round(sum(map(math.dist, pts, pts[1:]))), "maneuvers": [{"x": 1}]}


class Trials(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = EifelDatabase(Path(tmp.name) / "c.db", Path(tmp.name) / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car("mazda_mx5_na")
        self.config = {"time_trials": True}
        self.trials = self.open()
        self.sit(MX5)
        self.times = self.trials.routes[RID]["times"]["starter"]

    def open(self):
        """Also what a restart does."""
        trials = TimeTrials(self.db, self.garage, self.config, Road())
        trials.make_routes(build_starter_pois())
        return trials

    def sit(self, model):
        self.garage.get_current({"connected": True, "driver": {"car_model": model}})

    def balance(self):
        return self.db.get_wallet()["balance"]

    def run_to(self, gate):
        """Starts a run and drives on the road up to a checkpoint. Returns the time and the place."""
        t = self.trials
        t.start(RID)
        route, now = t.routes[RID], 0.0
        self.assertEqual(t.waypoint()["name"], route["from"]["name"])
        for _ in range(40):
            t.update(frame(route["from"]["x"], route["from"]["z"], 0.0, model=MX5), now, False)
            now += 0.05
        self.assertEqual(t.run["stage"], "ready")
        self.assertEqual(t.waypoint()["name"], route["to"]["name"])
        for x, z, dx, dz in route["gates"][: gate + 1]:
            for d in (-3.0, 1.0):
                now += 2.0
                self.assertEqual((t.update(frame(x + dx * d, z + dz * d, 180.0, model=MX5), now, False) or {"title": "Go!"})["title"], "Go!")
        self.assertEqual(t.run["gate"], gate + 1)
        return now, (x + dx, z + dz)

    def ends(self, why, now, pos, *, busy=False, **kw):
        event = self.trials.update(frame(*pos, 100.0, **{"model": MX5, **kw}), now, busy)
        self.assertIsNone(self.trials.run)
        self.assertIn(why, event["message"])
        self.assertEqual(self.trials.best, {})

    def steady(self, sec):
        self.trials.garage.latest_current["raw_model"] = "Test"  # what the simulated frames say
        return drive(self.trials, RID, sec)

    # --- Times and money ---
    def test_a_faster_class_gets_shorter_times(self):
        for r in self.trials.routes.values():
            for medal in MEDALS:
                row = [r["times"][tier][medal] for tier in REFERENCE]
                self.assertEqual(row, sorted(row, reverse=True))
            for t in r["times"].values():
                self.assertLess(t["gold"], t["silver"])
                self.assertLess(t["silver"], t["bronze"])

    def test_a_car_needs_the_time_it_should(self):
        straight = [[0.0, 0.0], [5000.0, 0.0]]
        car = REFERENCE["street"]
        base = drive_time(straight, car)
        self.assertGreater(base, 4760.0 / (car[2] / 3.6))
        self.assertLess(base, 4760.0 / (car[2] / 3.6) * 1.4)
        camera = {"x": 2500.0, "z": 0.0, "radius_m": 30.0, "speed_limit_kmh": 50}
        self.assertGreater(drive_time(straight, car, [camera]), base + 5.0)
        corner = [[0.0, 0.0], [2500.0, 0.0], [2500.0, 2500.0]]
        self.assertGreater(drive_time(corner, car), base + 3.0)

    def test_pay_stays_below_courier_work(self):
        for r in self.trials.routes.values():
            for tier, times in r["times"].items():
                pay = medal_pay(r["road_m"], tier)
                courier = compute_contract_payout(r["road_m"])["base_eur"] * CAR_TIERS[tier]["payout_mult"]
                for medal in MEDALS:
                    self.assertLess(pay[medal] / times[medal], courier / (r["road_m"] / (EXPRESS_AVG_KMH / 3.6)))

    def test_medal_borders(self):
        times = {"gold": 100, "silver": 110, "bronze": 120}
        self.assertEqual([medal_for(s, times) for s in (100.0, 100.1, 120.0, 120.1)], ["gold", "silver", "bronze", ""])

    def test_a_medal_pays_once_and_a_better_one_the_difference(self):
        pay, start = medal_pay(self.trials.routes[RID]["road_m"], "starter"), self.balance()
        event = self.steady(self.times["bronze"] - 1)
        self.assertEqual(event["title"], "Bronze Medal")
        self.assertEqual(self.balance() - start, pay["bronze"])
        self.assertEqual(self.steady(self.times["bronze"] - 2)["paid"], 0)
        self.assertEqual(self.steady(self.times["gold"] - 1)["paid"], pay["gold"] - pay["bronze"])
        self.assertEqual(self.steady(self.times["silver"] - 1)["paid"], 0)
        self.assertEqual(self.balance() - start, pay["gold"])
        self.assertIn("Time Trials", [s["label"] for s in self.db.get_economy_summary()["income_sources"]])

    def test_every_class_has_its_own_medals_and_every_car_its_best_time(self):
        self.steady(self.times["gold"] - 1)
        slow = self.times["bronze"] + 5
        self.assertEqual(self.steady(slow)["title"], "Finished")
        self.db.record_transaction(kind="income", amount=90000, title="Job · test")
        self.garage.buy_catalog_car("toyota_gr86")
        self.sit(GR86)
        street = self.trials.routes[RID]["times"]["street"]
        self.assertGreater(self.steady(street["gold"] - 1)["paid"], 0)
        best = self.open().best[RID]  # from the save
        self.assertEqual(set(best), {"mazda_mx5_na", "toyota_gr86"})
        self.assertAlmostEqual(best["mazda_mx5_na"]["sec"], self.times["gold"] - 1, delta=0.3)
        self.assertEqual((best["toyota_gr86"]["tier"], best["toyota_gr86"]["medal"]), ("street", "gold"))

    def test_a_new_career_starts_empty(self):
        self.steady(self.times["gold"] - 1)
        self.trials.reset_all()
        self.assertEqual((self.open().best, self.open().medals), ({}, {}))

    # --- The run ---
    def test_the_lines_count_in_one_direction_and_on_the_road_only(self):
        gate = (0.0, 0.0, 1.0, 0.0)
        self.assertEqual(crossed((-1.0, 0.0), (3.0, 0.0), gate), 0.25)
        self.assertIsNone(crossed((3.0, 0.0), (-1.0, 0.0), gate))
        off = GATE_HALF_WIDTH_M + 1
        self.assertIsNone(crossed((-1.0, off), (3.0, off), gate))

    def test_a_shortcut_ends_the_run(self):
        now, pos = self.run_to(5)
        goal = self.trials.routes[RID]["gates"][20]
        event, steps = None, 0
        while self.trials.run:  # straight through the fields
            now, steps = now + 0.5, steps + 1
            far = math.dist(pos, goal[:2])
            pos = tuple(p + (g - p) * min(1.0, 15.0 / far) for p, g in zip(pos, goal[:2]))
            event = self.trials.update(frame(*pos, 108.0, model=MX5), now, False) or event
            self.assertLess(steps, 200)
        self.assertIn("left the route at checkpoint", event["message"])
        self.assertEqual(self.trials.best, {})

    def test_a_pause_stops_the_clock(self):
        now, pos = self.run_to(3)
        before = self.trials.run["sec"]
        for _ in range(100):
            now += 0.1
            self.trials.update(frame(*pos, 0.0, status=3, model=MX5), now, False)
        self.assertEqual(self.trials.run["sec"], before)
        self.trials.update(frame(pos[0] + 1.0, pos[1], 60.0, status=3, model=MX5), now + 0.1, False)  # online the car rolls on
        self.assertAlmostEqual(self.trials.run["sec"], before + 0.1)

    def test_what_ends_a_run(self):
        for why, change in (
            ("changed cars", {"model": GR86}),
            ("took a job", {"busy": True}),
            ("left free roam", {"status": 0}),
        ):
            with self.subTest(why):
                now, pos = self.run_to(3)
                self.ends(why, now + 0.05, pos, **change)
        now, pos = self.run_to(3)
        self.ends("was moved", now + 0.05, (pos[0] + 90.0, pos[1]))
        now, pos = self.run_to(3)
        self.assertIsNone(self.trials.update(frame(*pos, 100.0, damage=60.0, model=MX5), now + 0.05, False))
        self.ends("reset or repaired", now + 0.1, pos, damage=0.0)
        now, pos = self.run_to(3)
        self.config["time_trials"] = False
        self.ends("switched off", now + 0.05, pos)
        with self.assertRaisesRegex(ValueError, "switched off"):
            self.trials.start(RID)

    def test_the_start_needs_an_own_car_that_stands(self):
        t, here = self.trials, self.trials.routes[RID]["from"]
        t.start(RID)
        self.sit(GR86)
        for i in range(60):
            t.update(frame(here["x"], here["z"], 0.0, model=GR86), i * 0.05, False)
        self.assertEqual(t.run["stage"], "to_start")
        self.assertIn("Unowned", t.live()["locked"])
        self.sit(MX5)
        for i in range(60, 120):
            t.update(frame(here["x"], here["z"], 40.0, model=MX5), i * 0.05, False)
        self.assertEqual(t.run["stage"], "to_start")

    def test_the_map_shows_the_rest_of_this_route(self):
        self.run_to(4)
        route = self.trials.routes[RID]
        goal = clean_waypoint(self.trials.waypoint())
        way = self.trials.nav(1.0, 2.0, goal["x"], goal["z"])
        self.assertEqual(way["points"][0], [1.0, 2.0])
        self.assertLess(math.dist(way["points"][1], route["gates"][5][:2]), 0.1)
        self.assertEqual(way["points"][-1], route["points"][-1])
        self.assertIsNone(self.trials.nav(1.0, 2.0, 5.0, 5.0))


if __name__ == "__main__":
    unittest.main()
