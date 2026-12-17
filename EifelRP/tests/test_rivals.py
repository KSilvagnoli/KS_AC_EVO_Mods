"""Rivals who text when they beat a time trial of yours."""

from datetime import datetime, timedelta
from pathlib import Path
import random
import tempfile
import unittest
from unittest import mock

from backend import time_trials
from backend.car_catalog import CAR_BY_ID, CAR_TIERS
from backend.contracts import compute_contract_payout
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.messages import CONTACTS, MessagesEngine
from backend.rivals import FLOOR, GAP_SEC, MAX_OPEN, QUIET_SEC, RIVALS, Rivals, rival_reward
from backend.seed_pois import build_starter_pois
from backend.time_trials import REFERENCE, ROUTES, TimeTrials
from tests.test_time_trials import Road
from tools.time_trials import frame

RID, RID2 = ROUTES[0][0], ROUTES[1][0]


class RivalTexts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.db = EifelDatabase(Path(tmp.name) / "c.db", Path(tmp.name) / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car("mazda_mx5_na")
        self.config = {"time_trials": True, "rivals": True}
        self.trials = TimeTrials(self.db, self.garage, self.config, Road())
        self.trials.make_routes(build_starter_pois())
        self.now, self.wall = 0.0, datetime.now().timestamp()
        self.rivals = self.open()
        self.messages = MessagesEngine(self.db)
        self.messages.rivals = self.rivals

    def open(self, seed=1):
        """Also what a restart does."""
        rivals = Rivals(self.db, self.garage, self.config, self.trials, random.Random(seed))
        rivals.clock = lambda: self.wall
        return rivals

    def drove(self, over=1.3, rid=RID, tier="starter", car="a", hours_ago=2.0):
        sec = round(self.trials.routes[rid]["ideal"][tier] * over, 2)
        at = datetime.fromtimestamp(self.wall).astimezone() - timedelta(hours=hours_ago)
        self.trials.best.setdefault(rid, {})[car] = {"sec": sec, "car": "X", "tier": tier, "medal": "", "clock": "", "at": at.isoformat()}
        return sec

    def cruise(self, sec=2 * QUIET_SEC, busy=False, **kw):
        """Free driving for a while. Returns the texts that came in."""
        texts = []
        for _ in range(int(sec)):
            self.now += 1.0
            self.wall += 1.0
            event = self.rivals.update(frame(5.0, 5.0, 80.0, **kw), self.now, busy)
            if event:
                texts.append(event)
        return texts

    def finish(self, sec, rid=RID, tier="starter"):
        run = {"route": rid, "name": "R", "car_id": "a", "car": "Mazda MX-5 NA", "tier": tier, "sec": sec}
        return self.rivals.finished(run, frame(5.0, 5.0, 80.0))

    def balance(self):
        return self.db.get_wallet()["balance"]

    # --- The time they drive ---
    def test_a_rival_is_a_little_faster_and_never_near_the_reference_car(self):
        ideal = self.trials.routes[RID]["ideal"]["starter"]
        for seed in range(150):
            self.rivals.reset_all()
            yours, rivals = self.drove(1.0 + seed / 200.0), self.open(seed)
            rivals._challenge(frame(5.0, 5.0, 0.0))
            dare = rivals.open.get(f"{RID}:starter")
            if dare is None:
                self.assertLess(yours, ideal * FLOOR * 1.004)
                continue
            self.assertLess(dare["sec"], yours)
            self.assertGreaterEqual(dare["sec"], yours * 0.975 - 0.05)
            self.assertGreaterEqual(dare["sec"], ideal * FLOOR - 0.05)

    def test_a_time_they_cannot_beat_stays_yours(self):
        self.drove(1.04)
        self.assertEqual(self.cruise(), [])

    def test_other_medal_times_change_nothing(self):
        def dare(medals):
            with mock.patch.object(time_trials, "MEDALS", medals):
                self.trials.make_routes([*build_starter_pois()])
                self.rivals = self.open()
                self.rivals.reset_all()
                self.drove()
                self.rivals._challenge(frame(5.0, 5.0, 0.0))
            return self.rivals.open
        one = dare(time_trials.MEDALS)
        self.trials._made_for = None
        self.assertEqual(one, dare({"gold": (2.0, 0.3), "silver": (2.2, 0.2), "bronze": (2.5, 0.1)}))
        self.assertTrue(one)

    def test_only_your_times_in_a_class_you_still_own(self):
        self.assertEqual(self.cruise(), [])
        self.drove(tier="gt")
        self.assertEqual(self.cruise(), [])
        self.drove()
        self.drove(1.2, car="b")
        self.assertEqual(len(self.cruise()), 1)
        self.assertEqual(list(self.rivals.open), [f"{RID}:starter"])
        self.assertLess(self.rivals.open[f"{RID}:starter"]["sec"], self.trials.best[RID]["b"]["sec"])

    def test_a_fresh_time_gets_no_answer_yet(self):
        self.drove(hours_ago=0.1)
        self.assertEqual(self.cruise(), [])
        self.assertEqual(len(self.cruise(1800)), 1)

    # --- How often ---
    def test_one_challenge_per_session(self):
        self.drove()
        self.drove(rid=RID2)
        self.assertEqual(len(self.cruise(3600)), 1)
        self.rivals = self.open()  # a restart doesn't bring another one
        self.assertEqual(self.cruise(3600), [])
        self.wall += GAP_SEC
        self.assertEqual(len(self.cruise(3600)), 1)

    def test_three_open_at_most_and_all_from_different_people(self):
        for rid, *_ in ROUTES:
            self.drove(rid=rid)
        for _ in range(6):
            self.wall += GAP_SEC
            self.cruise()
        self.assertEqual(len(self.rivals.open), MAX_OPEN)
        self.assertEqual(len({d["who"] for d in self.rivals.open.values()}), MAX_OPEN)

    def test_never_while_busy_or_out_of_the_game(self):
        self.drove()
        self.assertEqual(self.cruise(600, busy=True), [])
        self.assertEqual(self.cruise(600, status=3), [])
        self.assertEqual(self.cruise(QUIET_SEC - 5), [])
        self.cruise(1, busy=True)
        self.assertEqual(self.cruise(QUIET_SEC - 5), [])
        self.assertEqual(len(self.cruise(10)), 1)

    def test_the_switches(self):
        self.drove()
        self.cruise()
        self.assertTrue(self.rivals.to_beat(RID, "starter"))
        for key in self.config:
            self.config[key] = False
            self.wall += GAP_SEC
            self.drove(rid=RID2)
            self.assertEqual(self.cruise(), [])
            self.assertIsNone(self.rivals.to_beat(RID, "starter"))
            self.assertIsNone(self.finish(1.0))
            self.assertEqual(self.messages.get_snapshot()["unread_total"], 0)
            self.config[key] = True

    # --- Beating them ---
    def test_beating_them_gets_an_answer_and_pays_once(self):
        self.drove()
        who = self.cruise()[0]["contact"]["id"]
        dare, start = self.rivals.open[f"{RID}:starter"]["sec"], self.balance()
        self.assertIsNone(self.finish(dare))
        self.assertIsNone(self.finish(dare - 5.0, tier="gt"))
        self.assertIsNone(self.finish(dare - 5.0, rid=RID2))
        event = self.finish(dare - 0.1)
        self.assertEqual(event["contact"]["id"], who)
        self.assertEqual(self.balance() - start, event["paid"])
        self.assertGreater(event["paid"], 0)
        self.assertIsNone(self.finish(dare - 1.0))

        self.rivals = self.open()
        self.wall += GAP_SEC
        self.drove(1.2)
        self.assertEqual(len(self.cruise()), 1)
        self.assertEqual(self.finish(1.0)["paid"], 0)
        self.assertEqual(self.balance() - start, event["paid"])

    def test_the_reward_is_small(self):
        for route in self.trials.routes.values():
            for tier in REFERENCE:
                job = compute_contract_payout(route["road_m"])["base_eur"] * CAR_TIERS[tier]["payout_mult"]
                self.assertLess(0, rival_reward(route["road_m"], tier))
                self.assertLess(rival_reward(route["road_m"], tier), job * 0.06)

    # --- The texts ---
    def test_every_line_is_short_and_complete(self):
        words = {"route": max((r[1] for r in ROUTES), key=len), "time": "10:08.40", "gap": "12.3"}
        for rival in RIVALS.values():
            self.assertEqual(set(rival["cars"]), set(REFERENCE))
            for tier, car in rival["cars"].items():
                self.assertEqual(CAR_BY_ID[car]["tier"], tier)
            longest = max((CAR_BY_ID[c]["name"] for c in rival["cars"].values()), key=len)
            for line in rival["challenge"] + rival["reply"]:
                self.assertIn("{time}", line)
                self.assertLess(len(line.format(**words, car=longest)), 160, line)
            for line in rival["challenge"]:
                self.assertIn("{route}", line)

    def test_they_show_in_messages_and_can_be_read(self):
        before = self.messages.get_snapshot()
        self.assertEqual({c["id"] for c in before["contacts"]}, set(CONTACTS))
        self.drove()
        event = self.cruise()[0]
        who = event["contact"]["id"]
        snap = self.messages.get_snapshot()
        self.assertEqual(snap["unread_total"], before["unread_total"] + 1)
        self.assertEqual(snap["contacts"][0]["id"], who)
        self.assertEqual(snap["threads"][who][-1]["body"], event["message"]["body"])
        self.messages.mark_read("marco")
        self.assertEqual(self.messages.get_snapshot()["contacts"][0]["unread_count"], 1)
        self.messages.mark_read(who)
        self.assertEqual(self.messages.get_snapshot()["contacts"][0]["unread_count"], 0)

    def test_the_original_never_sees_them(self):
        """Its message table stays as it was, so it doesn't count texts that it can't show."""
        self.drove()
        self.assertEqual(len(self.cruise()), 1)
        original = MessagesEngine(self.db).get_snapshot()
        self.assertEqual({c["id"] for c in original["contacts"]}, set(CONTACTS))
        self.assertEqual(original["unread_total"], 0)

    def test_a_new_career_forgets_them(self):
        self.drove()
        self.assertEqual(len(self.cruise()), 1)
        self.rivals.reset_all()
        self.assertEqual((self.open().open, self.open().texts, self.open().last_at), ({}, {}, 0.0))


if __name__ == "__main__":
    unittest.main()
