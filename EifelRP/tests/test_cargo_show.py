"""LOAD CARGO in the game: the count of the keys, the right object in the right place, the key presses and the app.
A small stand-in for the game keeps its own count and notes every object that was really on show."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

from backend import cargo_key, cargo_show, ingame_nav
from backend.cargo import CargoEngine
from backend.cargo_layout import FOLDERS, LAYOUT_ID, PART, presses, stops
from backend.cargo_show import CargoShow
from backend.career import CareerEngine
from backend.contracts import ContractEngine
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from backend.real_weight import RealWeight
from backend.router import EifelRoadRouter
from backend.visible_cargo import PACKAGE, VisibleCargo
from make_cargo import blob, number, package

NODE = shutil.which("node")
APP = ROOT / "ingame" / "kscargo" / "kscargo.js"
MX5, ID, DASHED = "mazda_mx5_na", "4812ac0f479210a94e3db75135ddc891", "4812ac0f-4792-10a9-4e3d-b75135ddc891"
LOCAL = "[2026-12-16 18:00:00.000] [server] [error] Established connection to server :0 (yay, this is good)\n"
ONLINE = LOCAL.replace(":0", "45.136.30.30:4584")
OWN, STOCK = FOLDERS[MX5], "ks_mazda_mx5_na"
PART_FILE = f"content\\cars\\{OWN}\\presets\\parts\\eifelrp_cargo_{PART}"
OIL = "10W-60 Motorsport Oil Case"
KEYS = {1: 0xDB, 2: 0xDD, 3: 0xDC}


def command(key, payload=1, action=cargo_key.ACTION, modifiers=b""):
    return blob(2, blob(1, number(1, action) + number(2, 1) + number(3, payload)) + number(2, key) + (blob(3, modifiers) if modifiers else b""))


def all_loads(layout=LAYOUT_ID, folder=OWN):
    part = PART_FILE.replace(OWN, folder)
    return package({part + ".compatiblepart": b"x", part + ".carpart": blob(2, "Cargo All Loads") + blob(105, f"EifelRP {layout}")}, 1)


class Clock:
    """Stands in for the `time` module. Nothing here waits for real."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    time = monotonic

    def sleep(self, seconds):
        self.now += seconds


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.logs, self.app = self.dir / "Logs", self.dir / "kscargo"
        self.logs.mkdir()
        self.app.mkdir()
        (self.dir / "switch").touch()
        (self.dir / PACKAGE).write_bytes(all_loads())
        (self.dir / "keys").write_bytes(b"".join(command(key, n) for n, key in KEYS.items()))
        self.clock = Clock()
        for what in (mock.patch.object(cargo_show, "time", self.clock), mock.patch.object(ingame_nav, "game_writes", True),
                     mock.patch.object(ingame_nav, "write_for_game", self.write), mock.patch.object(cargo_key.KeyWatch, "start")):
            what.start()
            self.addCleanup(what.stop)

        # the game
        self.log = self.logs / "log-261216-180000.txt"
        self.lines, self.file = "", None
        self.up, self.on, self.ready = [0, 0, 0], False, False
        self.kmh, self.status, self.at, self.front, self.stuck = 0.0, 2, (500.0, 500.0), True, False
        self.sightings, self.pressed_keys = [], []
        self.seconds = 0

        self.db = EifelDatabase(self.dir / "c.db", self.dir / "pois.json")
        self.addCleanup(self.db.close)
        self.garage = GarageEngine(self.db)
        self.garage.buy_catalog_car(MX5)
        self.fitted = {"g": {"folder": OWN, "data": PART_FILE.encode() + b".compatiblepart"}}
        self.jobs = ContractEngine(self.db, EifelRoadRouter(self.dir / "none.json"))
        self.write_log(LOCAL)
        self.open()

    def open(self):
        """EifelRP starts."""
        self.career = CareerEngine(self.db, self.garage)
        self.cargo = CargoEngine(self.db, self.garage, self.career)
        self.cargo.attach(self.jobs)
        self.real = self.cargo.real = RealWeight(self.cargo, self.app, self.dir / "switch", self.logs)
        self.visible = self.cargo.visible = VisibleCargo(self.cargo, self.real.log, self.dir)
        self.show = self.cargo.show = self.visible.show = CargoShow(
            self.cargo, self.real.log, self.visible, mock.Mock(cars=self.fitted), self.app, self.dir / "switch", self.dir / "keys",
            self.press, lambda: self.front)

    # --- The game ---
    def write(self, path, message, size):
        self.assertLessEqual(len(json.dumps(message)), size)
        self.file = message
        return True

    def write_log(self, text):
        with open(self.log, "a", newline="\n") as log:
            log.write(text)

    def stamp(self):
        self.seconds += 1
        return f"[2026-12-16 18:{self.seconds // 60:02d}:{self.seconds % 60:02d}.000]"

    def say(self, text):
        self.write_log(f"{self.stamp()} [gameface] [info] KSCARGO {text} \n")

    def load_car(self, model=OWN, car=ID):
        """What the game does when it loads a car: hidden, and every key at its first stop."""
        self.up, self.on, self.ready = [0, 0, 0], False, False
        self.write_log(f"{self.stamp()} [dataUtils] [info] Loaded car {car[:16]}-{car[16:]} ({model})\n")

    def page(self):
        """The page in the game loads, also after a teleport and the garage."""
        self.ready = True
        self.say(f"ready {ID} {'on' if self.on else 'off'}")

    def press(self, key):
        """A key on the keyboard, for 0.2 seconds. The game doesn't care who presses it."""
        self.clock.now += cargo_key.PRESS_SEC
        self.pressed_keys.append(key)
        n = next(n for n, k in KEYS.items() if k == key) - 1
        self.assertFalse(self.on and self.picking, "EifelRP pressed while the cargo was showing")
        self.up[n] = (self.up[n] + 1) % stops(MX5)[n]

    picking = False

    def player_presses(self, number):
        self.press(KEYS[number])
        self.show._player_pressed(number)

    def frame(self):
        return {"connected": True, "live": True, "status_code": self.status, "physics_valid": self.status == 2,
                "game": {"mode": "Free Roam", "track": "Eifel"}, "driver": {"car_model": "Mazda MX-5 NA"},
                "car": {"x": self.at[0], "z": self.at[1], "speed_kmh": self.kmh, "fuel": 30.0}}

    def run_for(self, seconds=3.0):
        """EifelRP and the app in the game, 20 times a second."""
        end = self.clock.now + seconds
        while self.clock.now < end:
            self.clock.now += 0.05
            now = self.clock.now
            self.visible.update(self.frame(), now)
            self.real.update(self.frame(), now)
            self.show.update(self.frame(), now)
            if self.show.send_due(now):
                self.show.send(now)
            if self.show.pick_due():
                self.picking = True
                self.show.pick()
                self.picking = False
            # the app flips the switch only while the car stands still
            if self.ready and self.file and self.file["car"] == ID and self.file["on"] != self.on and self.kmh < 1 and not self.stuck:
                self.on = self.file["on"]
                self.say(f"{'on' if self.on else 'off'} {ID}")
                if self.on:
                    self.sightings.append(tuple(self.up))

    def button(self, which):
        self.run_for(1.0)
        self.assertEqual(self.file["button"], which)
        self.say(f"press {which} {ID}")
        self.run_for(6.0)

    # --- The player ---
    def accept(self, cargo=OIL, size="large", **more):
        self.jobs.active = {"id": "job", "job_type": "courier", "cargo": cargo, "cargo_size": size, "stage": "to_pickup",
                            "pickup": {"name": "A", "x": 0.0, "z": 10.0, "radius_m": 30.0},
                            "dropoff": {"name": "B", "x": 5000.0, "z": 10.0, "radius_m": 30.0}, **more}

    def pick_up(self):
        self.at = (1.0, 10.0)
        self.jobs.active["stage"] = "to_dropoff"

    def drive_to(self, x, z=10.0, stop=True):
        self.kmh, self.at = 60.0, (x, z)
        self.run_for(1.0)
        if stop:
            self.kmh = 0.0

    def wanted(self):
        return self.show.wanted(self.jobs.active)

    def state(self):
        return self.jobs.get_snapshot()["active"]["object"]["state"]

    def start(self, **job):
        self.load_car()
        self.run_for(0.1)
        self.load_car()  # the game does this twice
        self.page()
        self.run_for(2.5)
        self.accept(**job)
        self.pick_up()

    def loaded(self, **job):
        self.start(**job)
        self.button("load")
        self.assertTrue(self.on)
        self.assertEqual(tuple(self.up), self.wanted())


class Job(Base):
    def test_one_press_does_everything_and_one_undoes_it(self):
        self.start()
        self.run_for(2.5)
        self.assertEqual((self.on, self.real.kg, self.pressed_keys), (False, 0, []))  # nothing before the button
        self.assertEqual(self.state(), "load")
        self.button("load")
        self.assertTrue(self.on)
        self.assertEqual(tuple(self.up), self.wanted())
        self.assertNotEqual(self.wanted(), (0, 0, 0))
        self.assertEqual((self.real.kg, self.state()), (round(self.cargo.job_kg(self.jobs.active)), "shown"))
        self.drive_to(2500.0)
        self.run_for()
        self.assertEqual((self.file["button"], self.on), ("", True))  # only at the job's own stops
        self.drive_to(5001.0)
        kg, self.jobs.active = self.real.kg, None  # the job pays by itself
        self.run_for()
        self.assertEqual((self.on, self.real.kg), (True, kg))
        self.button("unload")
        self.assertEqual((self.on, self.real.kg, self.file["button"]), (False, 0, ""))
        self.assertIsNone(self.show.load)

    def test_every_object_that_shows_is_the_right_one(self):
        self.loaded()
        for size in ("small", "medium", "large"):
            self.accept(size=size, id=size)
            self.pick_up()
            self.run_for()
            self.button("load")
            self.assertEqual(self.sightings[-1], self.wanted())
        self.assertEqual(len(self.sightings), 4)

    def test_moving_the_load_on_the_phone_moves_the_object(self):
        self.loaded()
        before = self.wanted()
        self.cargo.move("trunk", 1)
        after = self.wanted()
        self.assertNotIn(after, (None, before))
        self.assertEqual(len(self.jobs.active["cargo_at"]), 2)  # over two places
        kg = self.real.kg
        self.kmh = 50.0
        self.run_for()
        self.assertTrue(self.on)  # not while driving
        self.kmh = 0.0
        self.run_for(6.0)
        self.assertEqual((self.sightings, self.real.kg), ([before, after], kg))

    def test_driving_off_without_loading_is_fine(self):
        self.start()
        self.run_for()
        self.drive_to(2500.0)
        self.run_for()
        self.assertEqual((self.on, self.state()), (False, "without"))
        self.assertEqual(self.real.kg, round(self.cargo.job_kg(self.jobs.active)))  # the weight as before

    def test_driving_off_without_unloading(self):
        self.loaded()
        self.drive_to(5001.0)
        self.jobs.active = None
        self.run_for()
        self.drive_to(7000.0, stop=False)
        self.run_for()
        self.assertTrue(self.on and self.real.kg)
        self.kmh = 0.0
        self.run_for()
        self.assertEqual((self.on, self.real.kg, self.show.load), (False, 0, None))

    def test_a_cancelled_job(self):
        self.loaded()
        self.drive_to(2500.0)
        self.jobs.active = None
        self.run_for()
        self.assertEqual((self.on, self.show.load), (False, None))

    def test_unloading_before_the_job_is_paid(self):
        self.loaded()
        self.drive_to(5001.0)
        self.button("unload")
        self.assertEqual((self.on, self.real.kg, self.file["button"]), (False, 0, ""))

    def test_a_job_without_an_object_says_nothing(self):
        self.start(job_type="passenger")
        self.run_for()
        self.assertNotIn("object", self.jobs.get_snapshot()["active"])
        self.assertEqual((self.file["button"], self.show.weight_kg()), ("", None))

    def test_nothing_of_it_is_saved_in_the_job(self):
        self.loaded()
        self.assertEqual(set(self.jobs.active), {"id", "job_type", "cargo", "cargo_size", "stage", "pickup", "dropoff"})


class Halfway(Base):
    """Something stops it in the middle: nothing wrong shows, the count stays right, and it finishes later."""

    def stopped_by(self, stop, go):
        self.start()
        self.run_for(1.0)
        self.say(f"press load {ID}")
        real = self.press
        self.assertGreater(sum(presses(MX5, (0, 0, 0), self.wanted()).values()), 2)

        def press(key):
            real(key)
            if len(self.pressed_keys) == 2:
                stop()
                self.show.update(self.frame(), self.clock.now)
        self.show._press = press
        self.run_for(6.0)
        self.assertEqual((len(self.pressed_keys), self.on, self.sightings), (2, False, []))
        self.assertEqual(self.show.car["at"], self.up)
        total = 2 + sum(presses(MX5, tuple(self.up), self.wanted()).values())
        go()
        self.run_for(6.0)
        self.assertEqual((len(self.pressed_keys), self.on, self.sightings), (total, True, [self.wanted()]))

    def test_the_car_rolls(self):
        self.stopped_by(lambda: setattr(self, "kmh", 8.0), lambda: setattr(self, "kmh", 0.0))

    def test_the_game_is_not_in_front(self):
        self.stopped_by(lambda: setattr(self, "front", False), lambda: setattr(self, "front", True))

    def test_pause(self):
        self.stopped_by(lambda: setattr(self, "status", 3), lambda: setattr(self, "status", 2))

    def test_the_load_moves_again(self):
        self.stopped_by(lambda: (self.cargo.move("trunk", 1), setattr(self, "front", False)), lambda: setattr(self, "front", True))

    def test_frames_stop_coming(self):
        self.start()
        self.run_for(1.0)
        self.say(f"press load {ID}")
        while not self.show._may_press:
            self.run_for(0.05)
            if self.pressed_keys:
                break
        pressed = len(self.pressed_keys)
        self.clock.now += 5.0
        self.show.pick()
        self.assertEqual(len(self.pressed_keys), pressed)

    def test_windows_refuses_the_key(self):
        self.start()
        self.show._press = mock.Mock(side_effect=OSError("no"))
        self.run_for(1.0)
        self.button("load")
        self.assertEqual((self.on, self.state(), self.show._press.call_count), (False, "press", 1))


class Counting(Base):
    def test_teleport_and_garage_keep_the_count(self):
        self.loaded()
        up = list(self.up)
        for lines in ("TeleportCarCommand", "Storing origin /hud.html|main/main", "Enter Garage : x", "Exit Garage : x"):
            self.write_log(f"{self.stamp()} [gameface] [info] {lines}\n")
            self.page()
            self.run_for()
        self.assertEqual((self.show.car["at"], self.on, len(self.sightings)), (up, True, 1))

    def test_another_car_and_back_starts_over(self):
        self.loaded()
        self.load_car("ks_honda_nsx_r", "40243a8fb56abf7921ecde83df073b93")
        self.run_for()
        self.assertEqual(self.state(), "idle")
        self.load_car()
        self.run_for(2.5)
        self.page()
        self.run_for(8.0)
        self.assertEqual((self.on, tuple(self.up)), (True, self.wanted()))  # the load is still on board
        self.assertTrue(all(seen == self.wanted() for seen in self.sightings))

    def test_restart_of_eifelrp(self):
        self.loaded()
        self.show.close()
        self.assertFalse(self.file["on"])
        self.on = False
        self.say(f"off {ID}")
        pressed = len(self.pressed_keys)
        self.open()
        self.run_for(6.0)
        self.assertEqual((self.on, tuple(self.up), len(self.pressed_keys)), (True, self.wanted(), pressed))

    def test_opened_after_the_car_was_loaded(self):
        for answer, state in (("fresh", "load"), ("lost", "lost")):
            with self.subTest(answer):
                self.db.set_meta_json("cargo_count", None)
                self.load_car()
                self.page()
                self.open()
                self.accept()
                self.pick_up()
                self.run_for()
                self.assertEqual(self.state(), "ask")
                self.button("load")
                self.assertEqual((self.on, self.state()), (False, "ask"))  # no guessing
                self.assertEqual(self.file["note"], "Your phone has a question.")
                self.show.load = None
                self.show.tell(answer)
                self.run_for()
                self.assertEqual(self.state(), state)

    def test_a_saved_count_of_another_load_or_game_is_not_used(self):
        self.loaded()
        self.load_car()  # while EifelRP is closed
        self.page()
        self.open()
        self.run_for()
        self.assertIsNone(self.show.car["at"])
        self.log = self.logs / "log-261216-190000.txt"  # the game starts again, with EifelRP open
        self.write_log(LOCAL)
        self.load_car()
        self.page()
        self.run_for()
        self.assertEqual((self.show.car["at"], list(self.show.count["cars"])), (self.up, [ID]))

    def test_an_old_press_in_the_log_does_nothing(self):
        self.load_car()
        self.page()
        self.say(f"press load {ID}")
        self.accept()
        self.pick_up()
        self.open()
        self.run_for()
        self.assertIsNone(self.show.load)

    def test_the_player_presses_the_key(self):
        self.loaded()
        self.player_presses(3)
        self.assertEqual(self.show.car["at"], self.up)
        self.run_for(6.0)
        self.assertEqual((self.on, tuple(self.up)), (True, self.wanted()))  # put right by itself
        self.front = False
        before = list(self.show.car["at"])
        self.show._player_pressed(3)  # typing somewhere else
        self.assertEqual(self.show.car["at"], before)

    def test_finding_the_object_again(self):
        self.loaded()
        self.up[0] = (self.up[0] + 1) % stops(MX5)[0]  # a press the game saw and we didn't
        self.show.tell("lost")
        self.run_for()
        self.assertEqual((self.state(), self.on), ("lost", True))
        seen = tuple(self.up)
        self.show.tell("next")
        self.run_for()
        self.assertNotEqual(tuple(self.up), seen)
        self.assertEqual((self.state(), self.on), ("lost", True))
        rows = self.show.objects()
        self.assertTrue(all(row["name"] and row["places"] for row in rows))
        at = next((row["at"] for row in rows if row["at"] == self.up), None)
        self.assertIsNotNone(at)
        self.show.tell("seen", at)
        self.run_for(6.0)
        self.assertEqual((self.on, tuple(self.up), self.state()), (True, self.wanted(), "shown"))

    def test_next_object_comes_by_all_of_them(self):
        self.loaded()
        self.show.tell("lost")
        seen = set()
        most = stops(MX5)
        for _ in range(most[0] * most[1] * most[2]):
            self.show.tell("next")
            self.run_for(2.0)
            seen.add(tuple(self.up))
        self.assertEqual(len(seen), most[0] * most[1] * most[2])

    def test_wrong_words(self):
        self.loaded()
        for what, at in (("fresh", None), ("next", None), ("seen", [99, 0, 0]), ("seen", None), ("", None)):
            with self.assertRaises(ValueError):
                self.show.tell(what, at)


class Limits(Base):
    def test_switch_off_tells_the_player_what_to_press(self):
        self.career.set_config({"cargo_key": False})
        self.start()
        self.button("load")
        self.assertEqual((self.on, self.pressed_keys), (False, []))
        view = self.jobs.get_snapshot()["active"]["object"]
        need = presses(MX5, (0, 0, 0), self.wanted())
        self.assertEqual((view["state"], {k["number"]: k["times"] for k in view["keys"]}), ("press", need))
        self.assertTrue(self.file["note"].startswith("Press "))
        for number, times in need.items():
            for _ in range(times):
                self.player_presses(number)
        self.run_for()
        self.assertEqual((self.on, self.sightings), (True, [self.wanted()]))  # it counts along

    def test_the_switch_is_on_by_default(self):
        self.assertTrue(self.career.config["cargo_key"])

    def refuses(self, state, weight=True):
        self.start()
        self.run_for()
        self.say(f"press load {ID}")
        self.run_for()
        self.assertEqual((self.state(), self.on, self.pressed_keys), (state, False, []))
        self.assertFalse(self.file and (self.file["button"] or self.file["on"]))
        self.assertIsNone(self.show.weight_kg())  # the job and its weight go on as before

    def test_never_on_a_server(self):
        self.write_log(ONLINE)
        self.refuses("idle")

    def test_package_from_another_version(self):
        (self.dir / PACKAGE).write_bytes(all_loads("00000000"))
        self.refuses("old")

    def test_part_not_fitted(self):
        self.fitted["g"]["data"] = b"nothing"
        self.refuses("fit")

    def test_the_games_own_car_has_no_cargo(self):
        with mock.patch.dict(self.__dict__, load_car=lambda: Base.load_car(self, STOCK)):
            self.refuses("other_car")

    def test_objects_on_the_games_own_car_work_too(self):
        (self.dir / PACKAGE).write_bytes(all_loads(folder=STOCK))
        self.fitted["g"]["folder"] = STOCK
        with mock.patch.dict(self.__dict__, load_car=lambda: Base.load_car(self, STOCK)):
            self.loaded()

    def test_app_not_in_the_game(self):
        (self.dir / "switch").unlink()
        self.refuses("no_app")

    def test_keys_not_set(self):
        (self.dir / "keys").write_bytes(command(0xDB, 1) + command(0x4B, 2, modifiers=b"\x11") + command(0x4C, 4))
        self.refuses("bind")
        view = self.jobs.get_snapshot()["active"]["object"]
        self.assertEqual((view["missing"], view["bad"][0][0], view["free"]), ([3], 2, 4))
        (self.dir / "keys").write_bytes(b"".join(command(key, n) for n, key in KEYS.items()))
        self.show._keys_stamp = None
        self.run_for()
        self.assertEqual(self.state(), "load")

    def test_never_in_a_demo(self):
        ingame_nav.game_writes = False
        self.start()
        self.run_for()
        self.assertEqual((self.file, self.show.watch.keys, self.pressed_keys), (None, {}, []))

    def test_switched_off_while_showing(self):
        self.loaded()
        self.career.set_config({"visible_cargo": False})
        self.run_for()
        self.assertFalse(self.on)
        self.assertEqual(self.real.kg, round(self.cargo.job_kg(self.jobs.active)))


class Key(unittest.TestCase):
    def test_finds_the_keys(self):
        found = cargo_key.bound_keys(number(100, 3) + command(0x4D, action=120) + command(0x4F, 2) + command(0x4B) + command(0x4D, 3))
        self.assertEqual({n: (key, bool(why)) for n, (key, why) in found.items()}, {1: (0x4B, False), 2: (0x4F, False), 3: (0x4D, True)})
        self.assertIn("Ctrl", cargo_key.bound_keys(command(0x4B, modifiers=b"\x11"))[1][1])
        self.assertTrue(cargo_key.bound_keys(command(0x1B))[1][1])  # Escape

    def test_always_lets_go(self):
        sent = []

        def interrupted(_):
            raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            cargo_key.press(0x4B, lambda key, down: sent.append(down), interrupted)
        self.assertEqual(sent, [True, False])

    def test_one_call_per_press(self):
        pressed = []
        watch = cargo_key.KeyWatch(pressed.append)
        watch.look(lambda key: True)
        self.assertEqual(pressed, [])
        watch.keys = {1: 0x4B}
        for down in (True, True, False, True):
            watch.look(lambda key: down)
        self.assertEqual(pressed, [1, 1])


@unittest.skipUnless(NODE, "needs Node")
class App(unittest.TestCase):
    def play(self, **plan):
        run = subprocess.run([NODE, str(ROOT / "tests" / "kscargo_mock.js"), str(APP)], input=json.dumps(plan),
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertTrue(all(name == "UpdateElectronics" and keys == "electronics_values" for name, keys, *_ in out["requests"]))
        self.assertLess(out["phases"], 40)
        out["asked"] = [on for _, _, on, _ in out["requests"]]
        return out

    def test_the_button_only_reports_and_the_file_decides(self):
        out = self.play(file={"button": "load"}, taps=[6000], during=[{"after": 7000, "file": {"note": "Loading..."}}, {"after": 9000, "file": {"on": True}}])
        self.assertEqual([text for text in out["shown"] if text], ["LOAD CARGO (EIFELRP)", "Loading..."])
        self.assertEqual(out["logs"][:2], ["KSCARGO ready a1 off", "KSCARGO press load a1"])
        self.assertEqual((out["asked"], out["logs"][-1]), ([True], "KSCARGO on a1"))
        self.assertLess(out["requests"][0][3] - 9000, 1100)
        self.assertEqual(out["electronics"], {"tc_level": 2, "brake_bias": 0.6, "is_ignition_on": True, "is_drs_open": True})

    def test_every_line_for_eifelrp_fills_a_block_of_the_log(self):
        out = self.play(file={"button": "load"}, taps=[6000], ms=7000)
        self.assertEqual(len(out["logs"]), 2)
        self.assertGreater(out["filler"] / 2, 4096)

    def test_unload(self):
        out = self.play(on=True, file={"on": True, "button": "unload"}, taps=[6000], during=[{"after": 6500, "file": {}}])
        self.assertIn("UNLOAD CARGO (EIFELRP)", out["shown"])
        self.assertEqual((out["asked"], out["logs"][-1]), ([False], "KSCARGO off a1"))

    def test_only_while_standing_still(self):
        out = self.play(file={"button": "load", "on": True}, signs={"kmh": 20}, taps=[6000])
        self.assertEqual((out["asked"], out["shown"]), ([], [""]))
        out = self.play(file={"on": True}, signs={"kmh": 20}, during=[{"after": 8000, "signs": {"kmh": 0}}])
        self.assertEqual(out["asked"], [True])

    def test_stays_through_a_new_page(self):
        self.assertEqual(self.play(on=True, file={"on": True})["asked"], [])

    def test_out_when_eifelrp_is_closed(self):
        self.assertEqual(self.play(on=True, file={"on": True}, during=[{"after": 5000, "closed": True}], ms=24000)["asked"], [])
        self.assertEqual(self.play(on=True, file={"on": True}, during=[{"after": 5000, "closed": True}], ms=30000)["asked"], [False])
        self.assertEqual(self.play(on=True, ms=15000)["asked"], [])
        self.assertEqual(self.play(on=True, ms=30000)["asked"], [False])

    def test_a_message_for_another_car(self):
        self.assertEqual(self.play(on=True, file={"on": False, "car": ""}, ms=30000)["asked"], [])
        self.assertEqual(self.play(file={"on": True, "button": "load", "car": "b2"}, taps=[6000])["logs"], ["KSCARGO ready a1 off"])

    def test_gives_up_after_three_tries(self):
        self.assertEqual(self.play(file={"on": True}, ignore=9)["asked"], [True] * 3)

    def test_never_on_a_server_or_a_car_with_drs(self):
        plan = {"file": {"on": True, "button": "load"}, "taps": [5000]}
        for signs in ({"flag": 128}, {"admin": False}, {"flag": None}, {"spectator": True}, {"player": False}, {"activity": 12856067067219845},
                      {"drs": True}, {"noElectronics": True}):
            out = self.play(signs=signs, **plan)
            self.assertEqual((out["requests"], out["shown"], out["reads"]), ([], [""], 0), signs)
            self.assertTrue(out["logs"][0].startswith("KSCARGO not ready: "), signs)
        for classes in (["hud", "freeroam", "multiplayer"], ["hud", "freeroam", "disconnected"], ["hud"]):
            self.assertEqual(self.play(classes=classes, **plan)["requests"], [], classes)
        self.assertEqual(self.play(signs={"partial": True}, **plan)["requests"], [])

    def test_asks_for_nothing_else(self):
        code = re.sub(r"/\*.*?\*/", "", APP.read_text(encoding="utf-8"), flags=re.S)
        self.assertEqual(re.findall(r'request\("(\w+)"', code), ["UpdateElectronics"])
        for word in ("ksUI", "engine.", "localStorage"):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
