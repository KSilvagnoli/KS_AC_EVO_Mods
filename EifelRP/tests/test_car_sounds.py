"""The note for KS Car Sounds: cargo, passenger and the state of the car. Always in a temporary folder."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]

from backend import car_sounds, server
from backend.car_sounds import FOLDER, SOUNDS, VOICES, CarSounds, damage_level, sound_levels
from backend.cargo import ZONES as PLACES
from backend.cargo_items import LOADS
from backend.career import FAULTS, CareerEngine
from backend.contracts import RIDE_STYLES, RING_TAXI_STYLES
from backend.database import EifelDatabase
from backend.garage import GarageEngine
from test_special_jobs import GR86, MX5, Rig

TESTS = Path(__file__).resolve().parent
MOD_FILES = ("board_note.py", "cargo.py", "soundset.py", "mixer.py", "sets/cargo.zip")


class NoteRig(Rig):
    def build(self):
        super().build()
        self.folder = self.dir / "ks_car_sounds"
        self.folder.mkdir(exist_ok=True)
        self.zones, self.extra = None, {}
        self.sounds = CarSounds(self.cargo, self.economy, self.folder)

    def frame(self, kmh):
        out = {**super().frame(kmh), **self.extra}
        if self.zones:
            out["car"]["car_damage"] = [*self.zones, sum(self.zones)]
        return out

    def tick(self, kmh=0.0, dt=0.2):
        out = super().tick(kmh, dt)
        self.sounds.update(self.frame(kmh), self.now)
        return out

    @property
    def file(self):
        return self.folder / "on_board.json"

    def note(self):
        return json.loads(self.file.read_text(encoding="utf-8"))

    def items(self):
        return [(i["item"], i["zone"], i["pieces"]) for i in self.note()["items"]]

    def writes(self, sec, kmh=0.0):
        with mock.patch.object(car_sounds.os, "replace", side_effect=os.replace) as done:
            self.wait(sec, kmh)
        return done.call_count

    def load(self, cargo, size=None, kind="courier", style="", name=""):
        """A job with this load, accepted and not picked up yet. A NurbTaxi guest is in the car at once."""
        near, far = ({"name": n, "x": x, "z": 0.0, "radius_m": 30.0, "category": "garage"} for n, x in (("A", 1000.0), ("B", 5000.0)))
        self.jobs.offers = [{
            "id": "j1", "job_type": kind, "cargo": cargo, **({"cargo_size": size} if size else {}), "pickup": near, "dropoff": far,
            "base_eur": 100.0, "clean_bonus_eur": 0.0, "time_bonus_eur": 0.0, "max_eur": 100.0, "distance_m": 4000, "distance_km": 4.0,
            "ride_style": style, "passenger_name": name, "target_sec": None}]
        if kind != "courier":
            self.jobs.ride_offers, self.jobs.taxi_offers = (self.jobs.offers, []) if kind == "passenger" else ([], self.jobs.offers)
            self.jobs.offers = []
        self.tick()
        self.jobs.accept_offer("j1")
        self.tick()

    def pick_up(self):
        self.go(self.jobs.active["pickup"])
        self.wait(2)


class Cargo(NoteRig):
    def test_pickup_and_delivery(self):
        self.load("Carbon Brake Pad Set")
        self.assertEqual(self.items(), [])
        self.pick_up()
        self.assertEqual(self.items(), [("brake_pads", "seat", 1)])
        self.assertEqual(self.note()["v"], 1)
        self.assertIsNone(self.note()["passenger"])
        self.finish()
        self.assertEqual(self.items(), [])

    def test_cancel(self):
        self.load("Carbon Brake Pad Set")
        self.pick_up()
        self.jobs.cancel_active()
        self.wait(1)
        self.assertEqual(self.items(), [])

    def test_moved_and_split(self):
        self.load("Artisan Bakery Delivery")
        self.pick_up()
        self.assertEqual(self.items(), [("bakery", "trunk", 2)])
        self.cargo.move("seat", 1)
        self.wait(1)
        self.assertEqual(self.items(), [("bakery", "seat", 1), ("bakery", "trunk", 1)])
        self.cargo.move("seat")
        self.wait(1)
        self.assertEqual(self.items(), [("bakery", "seat", 2)])

    def test_load_from_an_older_save(self):
        self.load("Something Nobody Knows")
        self.pick_up()
        self.assertEqual(self.items(), [("box", "seat", 1)])

    def test_repeats_every_five_seconds_also_when_empty_and_paused(self):
        self.tick()
        first = self.file.stat().st_mtime_ns
        self.assertEqual(self.writes(20), 4)
        self.extra = {"status_code": 3, "live": False}
        self.assertEqual(self.writes(20), 4)
        self.assertGreater(self.file.stat().st_mtime_ns, first)
        self.extra = {"status_code": 0}  # main menu
        self.assertEqual(self.writes(20), 0)
        self.extra = {"game": {"mode": "Race", "track": "Monza"}}
        self.assertEqual(self.writes(20), 0)

    def test_without_the_mod_nothing_happens(self):
        self.folder.rmdir()
        self.load("Carbon Brake Pad Set")
        self.pick_up()
        self.assertFalse(self.sounds.available)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.finish()["kind"], "contract_completed")

    def test_a_file_that_cant_be_written_is_tried_again(self):
        self.load("Carbon Brake Pad Set")
        with mock.patch.object(car_sounds.os, "replace", side_effect=PermissionError):
            self.pick_up()
        self.assertEqual(self.items(), [])
        self.assertEqual(self.jobs.active["stage"], "to_dropoff")
        self.wait(1)
        self.assertEqual(self.items(), [("brake_pads", "seat", 1)])

    def test_switch_off_leaves_one_empty_note(self):
        self.load("Carbon Brake Pad Set")
        self.pick_up()
        self.career.set_config({"car_sounds": False})
        self.assertEqual(self.writes(20), 1)
        note = self.note()
        self.assertEqual((note["items"], note["passenger"], note["car"]), ([], None, None))
        self.career.set_config({"car_sounds": True})
        self.wait(1)
        self.assertEqual(self.items(), [("brake_pads", "seat", 1)])

    def test_switched_off_from_the_start_writes_nothing(self):
        self.career.set_config({"car_sounds": False})
        self.wait(10)
        self.assertEqual(list(self.folder.iterdir()), [])


class Passenger(NoteRig):
    def stage(self):
        return (self.note()["passenger"] or {}).get("stage")

    def test_ride_from_pickup_to_dropoff(self):
        self.load("Hannah M. · Comfort", kind="passenger", style="chill", name="Hannah M.")
        self.assertIsNone(self.note()["passenger"])
        self.pick_up()
        self.assertEqual(self.note()["passenger"], {
            "name": "Hannah M.", "voice": "woman_1", "stage": "getting_in", "seat": "front_right", "style": "chill",
            "mood": 1.0, "react_g": 0.88, "enjoys_it": False})
        self.assertEqual(self.items(), [("rider_bag", "trunk", 1)])
        self.wait(7)
        self.assertEqual(self.stage(), "on_board")
        self.jobs.active["satisfaction"] = 40.0
        self.wait(1)
        self.assertEqual(self.note()["passenger"]["mood"], 0.4)
        self.finish()
        self.assertEqual((self.stage(), self.items()), ("getting_out", []))
        self.wait(8)
        self.assertIsNone(self.note()["passenger"])

    def test_nobody_uses_the_door_of_a_moving_car(self):
        self.load("Hannah M. · Comfort", kind="passenger", style="chill", name="Hannah M.")
        self.pick_up()
        self.wait(1, 60.0)
        self.assertEqual(self.stage(), "on_board")
        self.wait(1)
        self.assertEqual(self.stage(), "on_board")
        self.tick(60.0)
        self.jobs.cancel_active()
        self.wait(1, 60.0)
        self.assertIsNone(self.note()["passenger"])

    def test_the_doors_wait_until_the_car_has_stopped(self):
        self.load("Hannah M. · Comfort", kind="passenger", style="chill", name="Hannah M.")
        self.pick_up()
        self.wait(20, 8.0)
        self.assertEqual(self.stage(), "getting_in")
        self.wait(5, 0.0)
        self.assertEqual(self.stage(), "getting_in")
        self.wait(2, 0.0)
        self.assertEqual(self.stage(), "on_board")
        self.wait(5, 8.0)  # once in, rolling slowly doesn't open the door again
        self.assertEqual(self.stage(), "on_board")

    def test_nurbtaxi_has_no_bag_and_enjoys_it(self):
        self.load("Viktor L. · VIP Pro Lap", kind="taxi", style="pro", name="Viktor L.")
        self.wait(1)
        rider = self.note()["passenger"]
        self.assertEqual((rider["voice"], rider["style"], rider["react_g"], rider["enjoys_it"], rider["stage"]),
                         ("man_2", "pro", 0.68, True, "getting_in"))
        self.assertEqual(self.items(), [])

    def test_still_in_the_car_after_a_restart(self):
        self.load("Maya T. · Thrill", kind="passenger", style="thrill", name="Maya T.")
        self.pick_up()
        self.build()
        self.wait(1)
        rider = self.note()["passenger"]
        self.assertEqual((rider["stage"], rider["react_g"], rider["enjoys_it"]), ("on_board", 0.52, True))

    def test_every_rider_has_a_voice(self):
        names = [r[0] for style in (*RIDE_STYLES.values(), *RING_TAXI_STYLES.values()) for r in style["riders"]]
        self.assertEqual(sorted(names), sorted(VOICES))
        self.assertEqual(set(VOICES.values()), {"woman_1", "woman_2", "man_1", "man_2"})


class Condition(NoteRig):
    def car(self):
        return self.note()["car"]

    def test_numbers_go_up_with_damage_and_stay_in_range(self):
        steps = [damage_level(p) for p in (0, 1, 5, 20, 40, 100, 400, 5000)]
        self.assertEqual(steps, sorted(steps))
        self.assertEqual((steps[0], round(steps[4], 2), steps[6], steps[7]), (0.0, 0.5, 1.0, 1.0))
        everything = sound_levels({cause: 1.0 for table in SOUNDS.values() for cause in table})
        self.assertTrue(all(0.5 < level <= 1.0 for level in everything.values()))
        self.assertEqual(set(sound_levels({}).values()), {0.0})
        self.assertEqual(max(SOUNDS["rattle"], key=SOUNDS["rattle"].get), "damage")
        self.assertEqual(set(FAULTS) - {cause for table in SOUNDS.values() for cause in table}, set())

    def test_a_hit_in_the_front(self):
        self.wait(4)
        self.assertEqual(set(self.car()["sounds"].values()), {0.0})
        self.zones = [40.0, 0.0, 0.0, 0.0]
        self.wait(1, 50.0)
        car = self.car()
        self.assertEqual((car["model"], car["own"], car["damage"]), (MX5, True, 0.5))
        self.assertEqual(car["zones"], {"front": 0.5, "rear": 0.0, "left": 0.0, "right": 0.0})
        self.assertEqual(car["sounds"], {"rattle": 0.45, "brakes": 0.0, "gearbox": 0.0, "engine": 0.2, "suspension": 0.25})

    def test_the_cargo_car_has_its_own_name_in_the_note(self):
        """The mod compares the name with the game's and ignores the car when it differs. It is still the player's MX-5."""
        plain = self.frame(0.0)["driver"]
        self.extra = {"driver": {**plain, "car_name": f"{MX5} (EifelRP Cargo)"}}
        self.wait(6)
        car = self.car()
        self.assertEqual((car["model"], car["own"]), (f"{MX5} (EifelRP Cargo)", True))

    def test_changing_to_the_cargo_car_is_no_repair(self):
        plain = self.frame(0.0)["driver"]
        self.drive(0.2)
        self.zones = [40.0, 0.0, 0.0, 0.0]
        self.drive(0.2)
        self.assertEqual(self.economy.counted_damage, 40.0)
        balance = self.balance()
        self.zones, self.extra = None, {"driver": {**plain, "car_name": f"{MX5} (EifelRP Cargo)"}}
        self.drive(0.2)
        self.assertEqual((self.balance(), self.economy.counted_damage), (balance, 0.0))

    def test_pause_and_menu_zeros_dont_flicker(self):
        self.wait(4)
        for hit in (2.0, 40.0):
            self.zones = [hit, 0.0, 0.0, 0.0]
            self.wait(1, 50.0)
            before = self.car()
            for more in ({"status_code": 3}, {"physics_valid": False}, {}):
                self.zones, self.extra = [0.0] * 4, more
                self.wait(6)
                self.assertEqual(self.car(), before)
            self.zones, self.extra = [hit, 0.0, 0.0, 0.0], {}
            self.wait(1)
            self.assertEqual(self.car(), before)

    def test_quiet_only_when_the_repair_is_paid(self):
        self.wait(4)
        self.zones = [0.0, 40.0, 0.0, 0.0]
        self.wait(1, 50.0)
        self.zones = [0.0] * 4  # Esc, Car Reset
        self.wait(10)
        self.assertEqual(self.car()["zones"]["rear"], 0.5)
        while not any(n.startswith("Repair Paid") for n in self.news):
            self.assertEqual(self.car()["damage"], 0.5)
            self.x += 1.0
            self.tick(20.0)
        self.wait(0.6)
        self.assertEqual((self.car()["damage"], self.car()["sounds"]["rattle"]), (0.0, 0.0))

    def test_wear_and_service(self):
        self.wait(1)
        self.db.record_transaction(kind="income", amount=9000, title="x")
        ours = self.career.cars[str(self.garage.owned[0]["id"])]
        ours["wear"] = {"oil": 20.0, "tyres": 50.0, "brakes": 0.0}
        self.wait(1)
        self.assertEqual(self.car()["wear"], {"oil": 0.8, "tires": 0.5, "brakes": 1.0})
        self.assertEqual(self.car()["sounds"]["brakes"], 0.6)
        self.career.service(self.garage.owned[0]["id"], ["brakes"])
        self.wait(0.6)
        self.assertEqual((self.car()["wear"]["brakes"], self.car()["sounds"]["brakes"]), (0.0, 0.0))

    def test_a_hidden_fault_is_a_hint_and_the_phone_keeps_it_secret(self):
        self.wait(1)
        ours = self.career.cars[str(self.garage.owned[0]["id"])]
        ours.update(fault={"key": "gearbox", "cost": 500.0, "known": False, "km_left": 9.0}, base_km=125_000.0)
        self.wait(1)
        car = self.car()
        self.assertEqual((car["faults"], car["age"]), ({"gearbox": 0.5}, 0.5))
        hint = car["sounds"]["gearbox"]
        self.assertIsNone(self.career.get_snapshot()["cars"][0]["fault"])
        ours["fault"]["known"] = True
        self.wait(1)
        self.assertEqual(self.car()["faults"], {"gearbox": 1.0})
        self.assertGreater(self.car()["sounds"]["gearbox"], hint)

    def test_not_the_players_car(self):
        self.career.cars["1"] = {"wear": {"oil": 5.0, "tyres": 5.0, "brakes": 5.0}, "base_km": 200_000.0, "used": True, "fault": None, "warned": []}
        self.deliver(car=MX5)  # a customer's car, the same model the player owns
        self.wait(1)
        self.damage = 100.0
        self.wait(1, 30.0)
        car = self.car()
        self.assertEqual((car["own"], car["wear"], car["faults"], car["age"]), (False, None, {}, None))
        self.assertGreater(car["sounds"]["rattle"], 0.5)
        self.assertEqual((car["sounds"]["brakes"], self.note()["items"]), (0.0, []))

    def test_another_car_starts_clean(self):
        self.wait(4)
        self.damage = 100.0
        self.wait(1, 50.0)
        self.model, self.damage = GR86, 0.0
        self.wait(0.6)
        self.assertEqual((self.car()["model"], self.car()["damage"], self.car()["own"]), (GR86, 0.0, False))

    def test_wear_switched_off_is_unknown(self):
        self.career.set_config({"servicing": False})
        self.wait(1)
        self.assertIsNone(self.car()["wear"])


class Safety(unittest.TestCase):
    def test_demo_mode_stays_away_from_the_mod(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "data").mkdir()
        self.addCleanup(setattr, server.ingame_nav, "game_writes", server.ingame_nav.game_writes)
        with mock.patch.object(server, "REPO_ROOT", Path(tmp.name)):
            app = server.EifelCompanionApp(demo_mode=True, enable_beep=False)
        self.addCleanup(app.db.close)
        self.assertEqual(app.car_sounds.folder, Path(tmp.name) / "data" / "ks_car_sounds")
        self.assertIs(app._career_snapshot()["car_sounds"], False)

    def test_no_test_runs_the_app_for_real(self):
        """Only the app outside demo mode knows the mod's real folder, and tests never start that."""
        for file in TESTS.glob("*.py"):
            for call in re.findall(r"\bEifelCompanionApp\(([^)]*)\)", file.read_text(encoding="utf-8")):
                self.assertIn("demo_mode=True", call, file.name)

    def test_the_switch_is_on_in_an_older_save(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        db = EifelDatabase(Path(tmp.name) / "c.db", Path(tmp.name) / "pois.json")
        self.addCleanup(db.close)
        db.set_meta_json("career_config", {"license": False})
        self.assertIs(CareerEngine(db, GarageEngine(db)).config["car_sounds"], True)


READ_NOTE = """
import json, sys, time
sys.path.insert(0, ".")
import board_note, cargo
class Mixer:
    def play(self, *a, **k): return type("V", (), {"playing": False, "stop": lambda *a: None})()
things = cargo.Cargo(Mixer())
things.volume = 0.6
note = board_note.BoardNote(lambda line: None)
for line in sys.stdin:
    note.look(line.strip())
    things.look(time.monotonic(), note.items)
    print("heard", json.dumps([note.passenger and note.passenger["voice"], note.sounds]))
    print("ready", flush=True)
"""


@unittest.skipUnless(all((FOLDER / f).is_file() for f in MOD_FILES), "KS Car Sounds is not installed on this PC")
class RealMod(NoteRig):
    """The mod's own reader, copied out of its folder, against our note."""

    def test_the_mod_understands_the_note(self):
        for name in MOD_FILES:
            (self.folder / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(FOLDER / name, self.folder / name)
        mod = subprocess.Popen([sys.executable, "-c", READ_NOTE], cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.addCleanup(mod.stdout.close)
        self.addCleanup(mod.wait)
        self.addCleanup(mod.stdin.close)

        heard = []

        def says(car=MX5):
            """What the mod logs about cargo while this car is driven. The passenger's voice and the car's numbers go in `heard`."""
            mod.stdin.write(f"{car}\n")
            mod.stdin.flush()
            lines = list(iter(lambda: mod.stdout.readline().strip(), "ready"))
            heard[:] = json.loads(next(line for line in lines if line.startswith("heard")).removeprefix("heard"))
            return [line for line in lines if not line.startswith("heard")]

        self.load("Artisan Bakery Delivery")
        self.assertEqual(says(), [])
        self.pick_up()
        self.assertEqual(says(), ["cargo in: bakery (food_boxes), trunk"])
        self.cargo.move("seat", 1)
        self.wait(1)
        self.assertEqual(sorted(says()), ["cargo in: bakery (food_boxes), seat", "cargo in: bakery (food_boxes), trunk", "cargo out: bakery"])
        self.assertEqual(says(), [])
        self.finish()
        self.wait(1)
        self.assertEqual(says(), ["cargo out: bakery"] * 2)
        self.load("Hannah M. · Comfort", kind="passenger", style="chill", name="Hannah M.")
        self.pick_up()
        self.assertEqual(says(), ["cargo in: rider_bag (soft_bag), trunk"])
        self.assertEqual(heard[0], "woman_1")
        self.zones = [40.0, 0.0, 0.0, 0.0]
        self.wait(1, 50.0)
        says()
        self.assertEqual(heard[1], self.note()["car"]["sounds"])
        self.assertGreater(heard[1]["rattle"], 0.4)
        # The mod only listens when the name is the one the game gives, so the cargo car needs its own
        self.extra = {"driver": {"car_model": MX5, "car_name": f"{MX5} (EifelRP Cargo)"}}
        self.wait(6, 50.0)
        says(f"{MX5} (EifelRP Cargo)")
        self.assertGreater(heard[1]["rattle"], 0.4)
        says(MX5)
        self.assertEqual(set(heard[1].values()), {0.0})

    def test_the_mod_has_a_sound_for_every_load_and_place(self):
        with zipfile.ZipFile(FOLDER / "sets/cargo.zip") as pack:
            known = json.loads(pack.read("cargo.json"))["items"]
        self.assertEqual(({v.key for row in LOADS.values() for v in row if v} | {"rider_bag", "box"}) - set(known), set())
        self.assertEqual(set(PLACES), {"seat", "back", "shelf", "driver", "trunk", "front"})


if __name__ == "__main__":
    unittest.main()
