"""Real weight: the rules on the PC, and the in-game app run by Node in a stand-in for the game."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import ingame_nav
from backend.cargo import CargoEngine
from backend.career import CareerEngine
from backend.contracts import ContractEngine
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.real_weight import FILE_SIZE, RealWeight, Scale
from backend.router import EifelRoadRouter

NODE = shutil.which("node")
LOCAL = "[server] [error] Established connection to server :0 (yay, this is good)\n"
ONLINE = "[server] [error] Established connection to server 45.136.30.30:4584 (yay, this is good)\n"
STOP = {"name": "A", "x": 0.0, "z": 0.0, "radius_m": 30.0, "category": "garage"}


def frame(load=0.0, kmh=0.0, fuel=30.0, **more):
    return {"connected": True, "status_code": 2, "driver": {"car_model": "MX-5"},
            "car": {"wheel_load": load, "speed_kmh": kmh, "fuel": fuel}, **more}


class WeightRules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        garage = GarageEngine(self.db)
        self.career = CareerEngine(self.db, garage)
        self.cargo = CargoEngine(self.db, garage, self.career)
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"))
        self.cargo.attach(self.jobs)
        self.app, self.switch, logs = self.dir / "ksweight", self.dir / "switch", self.dir / "Logs"
        self.app.mkdir()
        logs.mkdir()
        self.switch.touch()
        self.log = logs / "log-1.txt"
        self.log.write_text(LOCAL)
        self.real = self.cargo.real = RealWeight(self.cargo, self.app, self.switch, logs)
        self.now = 100.0

    def give(self, cargo="", kind="courier", stage="to_dropoff"):
        self.jobs.active = {"id": "j", "job_type": kind, "cargo": cargo, "stage": stage, "pickup": STOP, "dropoff": STOP}

    def tick(self, sec=3.0, **more):
        self.now += sec
        changed = self.real.update(frame(**more), self.now)
        if self.real.due(self.now):
            self.assertTrue(self.real.send())
        return changed

    def written(self):
        data = (self.app / "weight.json").read_bytes()
        self.assertEqual(len(data), FILE_SIZE)
        return json.loads(data)["kg"]

    def test_weight_comes_at_pickup_and_goes_at_dropoff(self):
        self.give("Crated Gearbox", stage="to_pickup")
        self.tick()
        self.assertFalse((self.app / "weight.json").exists())  # nothing on board, nothing to say
        self.assertEqual(self.jobs.get_snapshot()["active"]["real_weight"], {"state": "on", "kg": 85, "capped": False, "weighed": None})
        self.jobs.active["stage"] = "to_dropoff"
        self.assertTrue(self.tick())
        self.assertEqual(self.written(), 85)
        self.jobs.cancel_active()
        self.assertTrue(self.tick())
        self.assertEqual(self.written(), 0)

    def test_guests_weigh_too(self):
        self.give(kind="passenger")
        self.tick()
        self.assertEqual(self.written(), 75)
        self.give(kind="taxi", stage="on_lap")
        self.tick()
        self.assertEqual(self.written(), 70)

    def test_heavy_load_is_capped_and_says_so(self):
        self.give("Pallet of Washer Fluid")  # 168 kg
        self.tick()
        self.assertEqual(self.written(), 100)
        self.assertEqual(self.real.view(168.0), {"state": "on", "kg": 100, "capped": True, "weighed": None})

    def stand(self, kg, sec=20):
        return [self.tick(1.0, load=kg * 9.81) for _ in range(sec)].count(True)

    def test_phone_shows_what_the_car_weighs(self):
        view = lambda: self.jobs.get_snapshot()["active"]["real_weight"]["weighed"]
        space = lambda: self.jobs.get_snapshot()["car_space"]["weighed"]
        self.stand(1103)
        self.assertEqual(space(), {"kg": 1103, "added": None})  # without a job as well
        self.give(kind="passenger")
        self.tick(1.0, load=1103 * 9.81)
        self.assertIsNone(view())  # the old weight is gone as soon as the load changes
        self.assertEqual(self.stand(1178), 1)  # one redraw, not one per frame
        self.assertEqual(view(), {"kg": 1178, "added": 75})
        self.tick(load=9000.0, kmh=80.0)
        self.assertEqual(view(), {"kg": 1178, "added": 75})  # stays while driving
        self.stand(1170)
        self.assertEqual(view(), {"kg": 1170, "added": 67})  # weighed again at the next stop
        self.log.write_text(LOCAL + ONLINE)
        self.tick()
        self.assertEqual((view(), space()), (None, None))

    def test_never_online(self):
        self.give("Crated Gearbox")
        self.log.write_text(LOCAL + ONLINE)
        self.tick()
        self.assertEqual((self.real.state, self.real.kg), ("online", 0))
        self.assertFalse((self.app / "weight.json").exists())
        with open(self.log, "a") as log:
            log.write(LOCAL)
        self.tick()
        self.assertEqual(self.written(), 85)
        with open(self.log, "a") as log:
            log.write(ONLINE)
        self.tick()
        self.assertEqual(self.written(), 0)

    def test_own_server_on_this_pc_counts_as_online(self):
        self.log.write_text("Established connection to server 127.0.0.1:9700 (yay)\n")
        self.tick()
        self.assertEqual(self.real.state, "online")

    def test_not_sure_means_no_weight(self):
        self.give("Crated Gearbox")
        self.log.write_text("nothing yet\n")
        self.tick()
        self.assertEqual((self.real.state, self.real.kg), ("idle", 0))
        self.log.write_text("nothing yet\n" + LOCAL)
        self.tick()
        self.assertEqual(self.real.kg, 85)
        (self.log.parent / "log-2.txt").write_text("a new game\n")
        self.tick()
        self.assertEqual((self.real.state, self.real.kg), ("idle", 0))

    def test_customers_car_gets_no_weight(self):
        garage = self.cargo.garage
        garage.latest_current = {**garage.latest_current, "catalog_id": "mx5"}  # also a model the player owns
        garage.borrowed_id = "mx5"
        self.give("Crated Gearbox")
        self.tick()
        self.assertEqual((self.real.state, self.real.kg), ("borrowed", 0))
        self.jobs.active["car_delivery"] = True
        self.tick()
        self.assertEqual(self.real.kg, 0)
        self.assertNotIn("real_weight", self.cargo.view(self.jobs.active))
        garage.borrowed_id = None
        self.tick()
        self.assertEqual(self.real.kg, 0)  # a delivery never weighs anything

    def test_switch_and_missing_app(self):
        self.give("Crated Gearbox")
        self.tick()
        self.career.set_config({"real_weight": False})
        self.tick()
        self.assertEqual((self.real.state, self.written()), ("off", 0))
        self.career.set_config({"real_weight": True})
        self.switch.unlink()
        self.tick()
        self.assertEqual((self.real.state, self.real.kg), ("no_app", 0))

    def test_repeats_only_with_a_load(self):
        self.give("Crated Gearbox")
        self.tick()
        path = self.app / "weight.json"
        path.unlink()
        self.tick(1.0)
        self.assertFalse(path.exists())
        self.tick(5.0)
        self.assertEqual(self.written(), 85)
        self.jobs.active = None
        self.tick(0.1)  # the change doesn't wait for the next repeat
        self.tick(1.0)
        self.assertEqual(self.written(), 0)
        path.unlink()
        self.tick(60.0)
        self.assertFalse(path.exists())

    def test_closing_takes_the_weight_off(self):
        self.give("Crated Gearbox")
        self.tick()
        self.real.close()
        self.assertEqual(self.written(), 0)

    def test_demo_writes_nothing(self):
        self.addCleanup(setattr, ingame_nav, "game_writes", True)
        ingame_nav.game_writes = False
        self.give("Crated Gearbox")
        self.tick()
        self.real.close()
        self.assertFalse((self.app / "weight.json").exists())

    def test_courier_jobs_stay_open(self):
        for state in (LOCAL, ONLINE):
            self.log.write_text(state)
            self.tick()
            self.assertEqual(self.cargo.block_reason({"job_type": "courier", "cargo": "Priority Eifel Dispatch"}), "")


class ScaleTests(unittest.TestCase):
    def test_one_line_per_change(self):
        scale, lines, now = Scale(), [], 0.0
        for kg, newtons in ((0, 1100 * 9.81), (80, 1175 * 9.81), (0, 1105 * 9.81)):
            for _ in range(400):
                now += 0.05
                line = scale.update(frame(load=newtons), kg, now)
                if line:
                    lines.append(line)
        self.assertEqual(lines, [
            "1100 kg on the wheels with 0 kg asked for",
            "1175 kg on the wheels with 80 kg asked for, +75 kg against the empty car",
            "1105 kg on the wheels with 0 kg asked for",
        ])

    def test_moving_car_is_not_weighed(self):
        scale = Scale()
        self.assertEqual({scale.update(frame(load=10000.0, kmh=40.0), 0, t / 10) for t in range(400)}, {""})


def ask(kg):
    return f"GameMode SendChatMessage /ballast 0 {kg}"


HUD = {"page": "hud.html"}
GARAGE = {"page": "ingame.html", "path": "garage-freeroam/main"}
PICK = {"page": "ingame.html", "path": "garage-freeroam/vehicleselection", "ms": 2000}


@unittest.skipUnless(NODE, "needs Node")
class InGameAppTests(unittest.TestCase):
    def play(self, *steps):
        run = subprocess.run(
            [NODE, str(ROOT / "tests" / "ksweight_mock.js"), str(ROOT / "ingame" / "ksweight" / "ksweight.js")],
            input=json.dumps(steps), capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertEqual(out["badReads"], [])  # only in the first 40 ms of every 250
        return out

    def test_on_at_pickup_off_at_dropoff_while_driving(self):
        out = self.play({**HUD, "ms": 30000, "file": {"kg": 0}, "during": [
            {"after": 8000, "set": {"file": {"kg": 85}}}, {"after": 20000, "set": {"file": {"kg": 0}}}]})
        self.assertEqual(out["sent"], [[ask(85), ask(0)]])
        self.assertIn("KSWEIGHT sent 85 kg, driving", out["logs"])
        self.assertIn("KSWEIGHT game: /ballast 0 85", out["logs"])

    def test_empty_car_gets_no_command(self):
        self.assertEqual(self.play({**HUD, "file": {"kg": 0}}, {**GARAGE, "file": {"kg": 0}}, {**HUD, "ms": 40000})["sent"], [[], [], []])

    def test_never_on_a_server(self):
        load = {"file": {"kg": 85}, "ms": 60000}
        online = ["hud", "is-player-car", "freeroam", "multiplayer"]
        for signs in (
            {"signs": {"admin": False, "flag": 128}, "classes": online},
            {"signs": {"admin": True, "flag": 128}, "classes": online},  # admin on his own server
            {"signs": {"flag": 128 + 16}},
            {"signs": {"admin": False}},
            {"signs": {"noModels": True}},
            {"signs": {"flag": None}},
            {"signs": {"spectator": True}},
            {"signs": {"player": False}},
            {"classes": ["hud", "is-admin", "is-player-car", "freeroam", "multiplayer"]},
            {"classes": ["hud", "is-admin", "is-player-car", "freeroam", "disconnected"]},
            {"classes": ["hud", "is-admin", "is-player-car"]},  # a race, not free roam
        ):
            # With a weight remembered from single player as well: not even a 0 goes out.
            out = self.play({**HUD, **load}, {**HUD, **load, **signs, "file": {"kg": 0}}, {**HUD, **load, **signs, "file": {"kg": 40}})
            self.assertEqual(out["sent"], [[ask(85)], [], []], signs)
        for page in ({**GARAGE, "classes": ["ingame", "multiplayer", "freeroam"]}, {**GARAGE, "classes": ["ingame", "is-admin", "freeroam"]}):
            self.assertEqual(self.play({**page, **load})["sent"], [[]])

    def test_page_that_turns_out_to_be_a_server(self):
        out = self.play({**HUD, "ms": 30000, "file": {"kg": 85}, "during": [{"after": 2000, "set": {"signs": {"flag": 128}}}]})
        self.assertEqual(out["sent"], [[]])

    def test_sent_once_per_place(self):
        load = {"file": {"kg": 85}}
        out = self.play({**HUD, **load}, {**HUD, **load}, {**GARAGE, **load}, {**HUD, **load}, {**GARAGE, **load},
                        {"page": "ingame.html", "path": "pause", **load})
        self.assertEqual(out["sent"], [[ask(85)], [], [ask(85)], [], [], []])

    def test_again_after_another_car_or_session(self):
        load = {"file": {"kg": 85}}
        out = self.play({**HUD, **load}, {**GARAGE, **load}, PICK, {**GARAGE, **load}, {**HUD, **load}, {**HUD, **load, "signs": {"car": "car-2"}})
        self.assertEqual(out["sent"], [[ask(85)], [ask(85)], [], [ask(85)], [ask(85)], [ask(85)]])
        out = self.play({**HUD, **load}, {"page": "singleplayer.html"}, {**HUD, "file": {"kg": 0}}, {"page": "menu.html"}, {**HUD, **load})
        self.assertEqual(out["sent"], [[ask(85)], [], [], [], [ask(85)]])

    def test_old_message_takes_the_weight_off(self):
        out = self.play({**HUD, "ms": 30000, "file": {"kg": 85}, "during": [{"after": 10000, "set": {"file": {"kg": 85, "age": 30000}}}]})
        self.assertEqual(out["sent"], [[ask(85), ask(0)]])
        # The file is gone, for instance because EifelRP was removed.
        self.assertEqual(self.play({**HUD, "file": {"kg": 85}}, {**HUD, "ms": 30000})["sent"], [[ask(85)], [ask(0)]])

    def test_switched_off_in_the_app_drawer(self):
        out = self.play({**HUD, "ms": 30000, "file": {"kg": 85}, "during": [{"after": 10000, "set": {"switchOff": True}}]})
        self.assertEqual(out["sent"], [[ask(85), ask(0)]])

    def test_odd_numbers(self):
        for kg, sent in ((400, [ask(100)]), (-30, []), (84.6, [ask(85)])):
            self.assertEqual(self.play({**HUD, "file": {"kg": kg}})["sent"], [sent])
        for raw in ("", "{", '{"kg": "85", "at": 1}', "null"):
            self.assertEqual(self.play({**HUD, "file": {"raw": raw}})["sent"], [[]])


if __name__ == "__main__":
    unittest.main()
