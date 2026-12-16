"""Cargo that appears without changing the car: the package on made-up data, and the test app's one
request, only in single player, standing still, on a car without DRS."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_cargo_box as cargo  # noqa: E402
import make_cargo_switch as switch  # noqa: E402
from make_cargo_box import blob, fields, number, only  # noqa: E402

APP = ROOT / "ingame" / "kscargotest" / "kscargotest.js"
NODE = shutil.which("node")
ON, OFF = ["UpdateElectronics", "electronics_values", True], ["UpdateElectronics", "electronics_values", False]


def fake_actor(animations: bytes = blob(119, "lights")) -> bytes:
    customization = blob(8, "a.compatiblepart") + blob(9, "design")
    return number(1, 5) + blob(103, blob(13, customization) + blob(27, animations) + number(40, 1)) + blob(104, "end")


def fake_files() -> dict[str, bytes]:
    return {
        cargo.ACTOR: cargo.add_part(switch.add_animation(fake_actor()), cargo.COMPATIBLE),
        cargo.CARPART: cargo.carpart(),
        cargo.COMPATIBLE: cargo.compatible_part(),
        cargo.MATERIAL: b"material",
        cargo.MESH: switch.with_bone(cargo.mesh(cargo.box_shape(cargo.SIZE))),
        switch.ANIMATION: switch.animation(),
    }


class CargoSwitchPackage(unittest.TestCase):
    def write(self, folder, files):
        archive = Path(folder) / cargo.PACKAGE
        archive.write_bytes(cargo.package(files, 4))
        return archive

    def test_package_reads_back(self):
        files = fake_files()
        with tempfile.TemporaryDirectory() as folder:
            lines = switch.check(self.write(folder, files), files, fake_actor())
        self.assertIn("goes from -3 m to 0 m", lines[-1])

    def test_a_mesh_without_the_bone_is_noticed(self):
        files = fake_files()
        files[cargo.MESH] = cargo.mesh(cargo.box_shape(cargo.SIZE))
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(AssertionError):
            switch.check(self.write(folder, files), files, fake_actor())

    def test_the_bone_changes_nothing_else_in_the_mesh(self):
        plain = cargo.mesh(cargo.box_shape(cargo.SIZE))
        lod = only(switch.with_bone(plain), 5)
        rest = b"".join(lod[start:end] for field, _, _, start, end in fields(lod) if field not in (9, 10, 12))
        self.assertEqual(rest, only(plain, 5))

    def test_the_rest_of_the_actor_stays(self):
        new = switch.add_animation(fake_actor())
        self.assertEqual(new.replace(blob(118, switch.optional_animation()), b"", 1)[-5:], fake_actor()[-5:])
        self.assertEqual(only(only(new, 103), 13), only(only(fake_actor(), 103), 13))
        self.assertTrue(only(only(new, 103), 27).startswith(blob(119, "lights")))

    def test_refuses_a_car_that_already_has_some(self):
        with self.assertRaises(ValueError):
            switch.add_animation(fake_actor(blob(118, "sunroof")))

    def test_sees_real_drs(self):
        self.assertTrue(switch.has_drs(blob(12, "aero") + blob(14, "")))
        self.assertFalse(switch.has_drs(blob(12, "aero") + blob(16, "limits")))


@unittest.skipUnless(NODE, "needs Node")
class CargoSwitchApp(unittest.TestCase):
    def play(self, **plan):
        run = subprocess.run([NODE, str(ROOT / "tests" / "kscargotest_mock.js"), str(APP)], input=json.dumps(plan),
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_on_and_off(self):
        out = self.play(taps=[[5000, "SHOW"], [12000, "HIDE"]], during=[{"after": 7000, "signs": {"kmh": 83}}, {"after": 11000, "signs": {"kmh": 0}}])
        self.assertEqual(out["requests"], [ON, OFF])
        self.assertEqual(out["electronics"], {"tc_level": 2, "brake_bias": 0.6, "is_ignition_on": True, "is_drs_open": False})
        self.assertEqual([x for x in out["shown"] if x], ["SHOW", "HIDE", "HIDE", "SHOW"])  # hidden while driving
        log = "\n".join(out["logs"])
        for text in ("KSCARGO before: car a-1, switch off, damage 0.400", "KSCARGO on after 100 ms: car a-1, switch on, damage 0.400",
                     "KSCARGO off after 100 ms", "it was on up to 83 km/h, the game put it back 0 times"):
            self.assertIn(text, log)

    def test_puts_it_back_when_the_game_resets_it(self):
        out = self.play(taps=[[5000, "SHOW"]], during=[{"after": 8000, "on": False}])
        self.assertEqual(out["requests"], [ON, ON])
        self.assertTrue(out["electronics"]["is_drs_open"])
        self.assertIn("KSCARGO the game put it back at 0 km/h", out["logs"])

    def test_puts_it_back_at_the_next_stop_only(self):
        drive = {"after": 7000, "signs": {"kmh": 50}}
        out = self.play(taps=[[5000, "SHOW"]], during=[drive, {"after": 8000, "on": False}])
        self.assertEqual(out["requests"], [ON])
        out = self.play(taps=[[5000, "SHOW"]], during=[drive, {"after": 8000, "on": False}, {"after": 15000, "signs": {"kmh": 0}}])
        self.assertEqual(out["requests"], [ON, ON])
        self.assertEqual(sum("the game put it back at" in line for line in out["logs"]), 1)

    def test_no_second_try_while_moving(self):
        out = self.play(taps=[[5000, "SHOW"]], ignore=9, during=[{"after": 5500, "signs": {"kmh": 50}}])
        self.assertEqual(out["requests"], [ON])

    def test_gives_up_after_three_tries(self):
        out = self.play(taps=[[5000, "SHOW"]], ignore=9)
        self.assertEqual(out["requests"], [ON] * 3)
        self.assertTrue(any("did not take it" in line for line in out["logs"]))

    def test_counts_the_key(self):
        out = self.play(taps=[[5000, "Slick"], [6000, "SHOW"], [8000, "HIDE"], [9000, "Oil"]])
        self.assertEqual(out["requests"], [ON, OFF])  # picking asks the game for nothing
        keys = [line for line in out["logs"] if line.startswith("KSCARGO key")]
        self.assertEqual(keys, ["KSCARGO key 2 times, from Cardboard Box to Slick Tire", "KSCARGO key 4 times, from Slick Tire to Oil Case"])
        self.assertIn("Now press the Optional Animation 1 key 2 times, then SHOW.", out["texts"])
        self.assertTrue(any(text.startswith("This should be: Slick Tire") for text in out["texts"]))

    def test_the_player_puts_the_count_right(self):
        out = self.play(taps=[[5000, "Slick"], [6000, "SHOW"], [8000, "Oil"], [9000, "HIDE"], [10000, "Slick"]])
        self.assertIn("KSCARGO wrong: counted Slick Tire, seen Oil Case", out["logs"])
        self.assertIn("KSCARGO key 1 times, from Oil Case to Slick Tire", out["logs"])

    def test_nothing_while_the_part_still_moves(self):
        out = self.play(taps=[[5000, "SHOW"], [7000, "HIDE"], [7200, "Oil"]])
        self.assertIn("KSCARGO tap refused: still busy", out["logs"])
        self.assertFalse(any("KSCARGO key" in line for line in out["logs"]))

    def test_never_on_a_server_or_a_car_with_drs(self):
        taps = [[5000, "SHOW"], [6000, "Oil"]]
        for signs in ({"flag": 128}, {"admin": False}, {"flag": None}, {"spectator": True}, {"player": False}, {"activity": 12856067067219845},
                      {"drs": True}, {"noElectronics": True}, {"partial": True}, {"kmh": 4}):
            out = self.play(signs=signs, taps=taps[:1] if "partial" in signs else taps, blind=True)
            self.assertEqual(out["requests"], [], signs)
            self.assertEqual(out["shown"][:1], [""], signs)
            self.assertFalse(any("KSCARGO key" in line for line in out["logs"]), signs)
        for classes in (["hud", "freeroam", "multiplayer"], ["hud", "freeroam", "disconnected"], ["hud"]):
            out = self.play(classes=classes, taps=taps, blind=True)
            self.assertEqual(out["requests"], [], classes)
            self.assertFalse(any("KSCARGO key" in line for line in out["logs"]), classes)

    def test_another_car_is_left_alone(self):
        out = self.play(taps=[[4000, "Oil"], [5000, "SHOW"]], during=[{"after": 8000, "signs": {"car": "b-2"}, "on": False}])
        self.assertEqual(out["requests"], [ON])
        self.assertIn("KSCARGO stopped watching: another car", out["logs"])
        self.assertEqual(out["logs"].count("KSCARGO counting from Cardboard Box"), 2)

    def test_asks_for_nothing_else(self):
        code = re.sub(r"/\*.*?\*/", "", APP.read_text(encoding="utf-8"), flags=re.S)
        self.assertEqual(re.findall(r'request\("(\w+)"', code), ["UpdateElectronics"])
        for word in ("ksUI", "engine."):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
