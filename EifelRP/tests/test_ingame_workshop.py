"""The paint shop app, run by Node in a stand-in for the game's page, and its link with EifelRP."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import ingame_workshop
from backend.database import EifelDatabase
from backend.ingame_workshop import GameLog
from backend.workshop import Workshop

NODE = shutil.which("node")
CAR = "ks_mazda_mx5_na"
HERE = f"content\\cars\\{CAR}\\presets\\parts\\"
RIMS = f"content\\cars\\{CAR}\\skins\\"
REPLACES = {"attachment_bone": "ENGINE", "attachment_type": "AttachmentType_Replacement"}


def part(stem, **more):
    return {"path": f"{HERE}{stem}.compatiblepart", "name": stem, **more}


def path(stem):
    return f"{HERE}{stem}.compatiblepart"


@unittest.skipUnless(NODE, "needs Node")
class PaintShopAppTests(unittest.TestCase):
    def fit(self, parts, build, **more):
        scenario = {"parts": parts, "build": {"name": "Touge", "car": CAR, "parts": [], "rim": "", "design": "", **build}, **more}
        run = subprocess.run(
            [NODE, str(ROOT / "tests" / "ksworkshop_mock.js"), str(ROOT / "ingame" / "ksworkshop" / "ksworkshop.js")],
            input=json.dumps(scenario), capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertFalse([line for line in out["logs"] if "SAFE WINDOW" in line])
        return out

    def test_whole_build(self):
        rims = [
            {"path": RIMS + "a.compatiblerim", "designs": ["a1"], "is_installed": True},
            {"path": RIMS + "b.compatiblerim", "designs": ["b1", "b2"]},
        ]
        out = self.fit(
            [part("lip", is_installed=True), part("wing"), part("stock", oem=True, is_installed=True, is_forced=True)],
            {"parts": [path("wing")], "rim": RIMS + "b.compatiblerim", "design": "b2"}, rims=rims,
        )
        self.assertEqual(out["fitted"], [path("wing"), path("stock")])
        self.assertEqual((out["rim"], out["design"]), (RIMS + "b.compatiblerim", "b2"))
        self.assertEqual(out["requests"], ["toggle lip", "rim", "design", "toggle wing"])
        self.assertEqual((out["refreshed"], out["dirty"]), (1, 1))
        self.assertIn("Touge fitted. Press Apply", out["panel"])

    def test_only_the_wheel_colour_differs(self):
        rims = [{"path": RIMS + "a.compatiblerim", "designs": ["a1", "a2"], "is_installed": True}]
        out = self.fit([part("lip")], {"rim": RIMS + "a.compatiblerim", "design": "a2"}, rims=rims)
        self.assertEqual((out["requests"], out["design"]), (["design"], "a2"))

    def test_requests_dropped_during_a_slow_redraw_are_sent_again(self):
        out = self.fit([part("lip"), part("wing"), part("skirt")], {"parts": [path("lip"), path("wing"), path("skirt")]}, redraw_ms=2600)
        self.assertEqual(out["fitted"], [path("lip"), path("wing"), path("skirt")])
        self.assertGreater(out["dropped"], 0)
        self.assertIn("fitted. Press Apply", out["panel"])

    def test_a_silent_game_ends_the_run(self):
        out = self.fit([part("lip"), part("wing")], {"parts": [path("lip"), path("wing")]}, silent=True)
        self.assertIn("The game stopped answering", out["panel"])
        self.assertEqual(set(out["requests"]), {"toggle lip"})

    def test_ordered_engine_replaces_the_old_one(self):
        engines = [part("engine16", oem=True, is_installed=True, **REPLACES), part("engine18", **REPLACES)]
        for no_lists in (False, True):
            out = self.fit(engines, {"parts": [path("engine18")], "add": True}, no_lists=no_lists)
            self.assertEqual((out["requests"], out["shown"]), (["toggle engine18"], [path("engine18")]))
            # A whole build never leaves the car without an engine on the way.
            out = self.fit(engines, {"parts": [path("engine18")]}, no_lists=no_lists)
            self.assertEqual((out["requests"], out["shown"]), (["toggle engine18"], [path("engine18")]))

    def test_cargo_objects_are_left_alone(self):
        out = self.fit([part("eifelrp_cargo_drum_kit", is_installed=True), part("wing")], {"parts": [path("wing")]})
        self.assertEqual(out["requests"], ["toggle wing"])  # a build doesn't take the load out of the car
        self.assertIn("fitted. Press Apply", out["panel"])
        self.assertFalse([line for line in out["logs"] if "eifelrp_cargo" in line])

    def test_kit_counts_as_one_part(self):
        lights = [part(f"light_{x}", kits=["Aux lights"]) for x in "abc"]
        # Saved cars name the members in any order; the paint shop lists only the first.
        wanted = [path("light_c"), path("light_a"), path("light_b")]
        out = self.fit(lights, {"parts": wanted})
        self.assertEqual(out["requests"], ["toggle Aux lights"])
        self.assertEqual(len(out["fitted"]), 3)
        self.assertNotIn("Not offered", out["panel"])
        out = self.fit([dict(p, is_installed=True) for p in lights], {"parts": wanted[:1]})
        self.assertEqual(out["requests"], [])
        self.assertIn("already fitted", out["panel"])

    def test_refused_and_unknown_parts_are_named(self):
        out = self.fit([part("lip"), part("wing")], {"parts": [path("lip"), path("wing"), path("gone")]}, refused=[path("lip")])
        self.assertEqual(out["fitted"], [path("wing")])
        self.assertIn("Not fitted: lip.", out["panel"])
        self.assertIn("Not offered for this car: 1.", out["panel"])
        self.assertTrue(any("gone.compatiblepart" in line for line in out["logs"]))

    def test_parts_list_reaches_eifelrp(self):
        parts = [part(f"a_part_with_quite_a_long_name_{i:02}") for i in range(40)]
        out = self.fit(parts, {"parts": [parts[0]["path"]]})
        lines = [line for line in out["logs"] if line.startswith("KSWPARTS")]
        self.assertGreater(len(lines), 1)
        self.assertLess(max(map(len, lines)), 950)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "log-1.txt").write_text("".join(f"[gameface] [info] {line} \n" for line in lines), encoding="utf-8")
            lists, _ = GameLog(Path(tmp)).read()
        self.assertEqual([row[0] for row in lists[CAR]], [p["path"] for p in parts])


@unittest.skipUnless(NODE, "needs Node")
class CarListTests(unittest.TestCase):
    NSX = "ks_honda_nsx_r"

    def titles(self, on_page, cars):
        owned = "CarSelectionOwnerShipState_OWNED"
        scenario = {
            "list": [{"name": self.NSX, "display_name": "Honda NSX-R", "car_guid": i, "ownership_state": state or owned} for i, state in on_page],
            "cars": [{"car": self.NSX, "id": i, "name": name} for i, name in cars],
        }
        run = subprocess.run(
            [NODE, str(ROOT / "tests" / "ksworkshop_mock.js"), str(ROOT / "ingame" / "ksworkshop" / "ksworkshop.js")],
            input=json.dumps(scenario), capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertFalse([line for line in out["logs"] if "SAFE WINDOW" in line])
        self.assertLessEqual(len(out["logs"]), 1)  # once, not every half second
        return out["titles"], "".join(out["logs"])

    def test_each_copy_shows_its_own_name(self):
        titles, log = self.titles([("a1", ""), ("b1", ""), ("c1", "CarSelectionOwnerShipState_ALL")], [("b1", "Touge"), ("a1", "")])
        self.assertEqual(titles, ["Honda NSX-R", "Honda NSX-R - Touge", "Honda NSX-R"])
        self.assertIn("car names: ks_honda_nsx_r = Touge", log)

    def test_an_old_id_is_matched_only_when_one_copy_is_left(self):
        # Seen on 2026-12-16: the page called the second NSX-R 4a7571b7, its file still said 47818d62.
        titles, log = self.titles([("40243a8f", ""), ("4a7571b7", "")], [("40243a8f", "Daily"), ("47818d62", "Touge")])
        self.assertEqual(titles, ["Honda NSX-R - Daily", "Honda NSX-R - Touge"])
        self.assertIn("Touge (the only copy left)", log)
        titles, log = self.titles([("new1", ""), ("new2", "")], [("old1", "Daily"), ("old2", "Touge")])
        self.assertEqual(titles, ["Honda NSX-R"] * 2)  # rather no name than the wrong one
        self.assertIn("which copy is unknown", log)

    def test_switched_off_takes_no_name(self):
        self.assertEqual(self.titles([("a1", "")], []), (["Honda NSX-R"], ""))


@unittest.skipUnless(NODE, "needs Node")
class GarageProbeTests(unittest.TestCase):
    def probe(self, **scenario):
        run = subprocess.run(
            [NODE, str(ROOT / "tests" / "ksgarageprobe_mock.js"), str(ROOT / "ingame" / "ksgarageprobe" / "ksgarageprobe.js")],
            input=json.dumps(scenario), capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertLessEqual(set(out["asked"]), {"CarCustomizationLoadFinalCar", "CarCustomizationTogglePart"})  # never a save
        return out

    def test_nothing_happens_until_pressed(self):
        out = self.probe(page="ingame.html", answers=True)
        self.assertTrue(out["button"])
        self.assertEqual(out["asked"], [])
        self.assertEqual(self.probe(page="hud.html", answers=True)["asked"], [])

    def test_silence_is_logged(self):
        out = self.probe(page="ingame.html", press=True, answers=False)
        self.assertEqual(sum("NO ANSWER" in line for line in out["logs"]), 2)
        self.assertEqual(out["logs"][-1], "KSGPROBE garage: end")

    def test_the_part_goes_back_on(self):
        out = self.probe(page="ingame.html", press=True, answers=True)
        self.assertTrue(out["fitted"])
        self.assertIn("KSGPROBE garage: the part is back", out["logs"])
        # The press also asks for one try while driving, and only one.
        out = self.probe(page="hud.html", answers=True, remembered={"askWhileDriving": {"at": 9e15, "car": CAR}})
        self.assertIn("KSGPROBE driving: the part is back", out["logs"])
        self.assertIsNone(out["remembered"]["askWhileDriving"])


class SendingTests(unittest.TestCase):
    def test_builds_arrive_when_the_app_is_installed_later(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        app = folder / "app"
        old, ingame_workshop.send_builds.__defaults__ = ingame_workshop.send_builds.__defaults__, (app,)
        self.addCleanup(setattr, ingame_workshop.send_builds, "__defaults__", old)
        db = EifelDatabase(folder / "c.db", folder / "pois.json")
        self.addCleanup(db.close)
        (folder / "Logs").mkdir()
        shop = Workshop(db, folder / "none", GameLog(folder / "Logs"))
        shop.builds = [{"id": "1", "name": "Touge", "guid": "g", "folder": CAR, "parts": []}]
        shop._send()
        app.mkdir()
        shop.poll(100.0)
        self.assertEqual(json.loads((app / "builds.json").read_text())["builds"][0]["name"], "Touge")

        car = {"guid": "g", "folder": CAR, "page_id": "p", "catalog_id": None, "parts": []}
        shop.cars = {"g": car, "h": {**car, "guid": "h", "page_id": "q", "parts": [{"key": "lip"}]}}
        shop.names = {"g": "Blue one", "h": "Daily"}
        shop._send()  # the build only counts on the car that wears it; the other shows its own name
        self.assertEqual([(c["id"], c["name"]) for c in json.loads((app / "builds.json").read_text())["cars"]], [("p", "Touge"), ("q", "Daily")])
        shop.names_in_game = lambda: False
        shop._send()
        self.assertEqual(json.loads((app / "builds.json").read_text())["cars"], [])


if __name__ == "__main__":
    unittest.main()
