"""The swap test app: one press changes to the other saved car of the same model, only in single
player, standing still, outside any activity, and it asks the game for nothing else."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "ingame" / "ksswapprobe" / "ksswapprobe.js"
NODE = shutil.which("node")

NSX = "ks_honda_nsx_r"
GARAGE = [{"guid": "b-1", "name": NSX}, {"guid": "c-1", "name": "ks_mazda_mx5_na"}, {"guid": "a-1", "name": NSX}]
ASKED = ["CarSelectionClient CurrentCar", "CarSelectionClient Models CarSelectionOwnerShipState_OWNED"]


@unittest.skipUnless(NODE, "needs Node")
class SwapProbeTests(unittest.TestCase):
    def play(self, **plan):
        plan = {"cars": GARAGE, "current": "a-1", "pressAt": [5000], **plan}
        run = subprocess.run([NODE, str(ROOT / "tests" / "ksswapprobe_mock.js"), str(APP)], input=json.dumps(plan),
                             capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_one_press_changes_to_the_other_one(self):
        out = self.play()
        self.assertEqual(out["requests"], [*ASKED, "CarSelectionClient SetCurrentCar b-1"])
        self.assertEqual((out["current"], out["left"]), ("b-1", None))
        log = "\n".join(out["logs"])
        for text in ("2 saved cars of ks_honda_nsx_r, now in number 1", "KSSWAP before: car a-1, map 0.500000 0.250000", "fuel 12.50 L",
                     "engine on, water 88 C", "damage 3.00 ? ? ? ? ? ? ? 1.25, tires 27.50/71 ? ? ?", "tires 27.50/20", "engine off",
                     "new car after 2", "after 0 ms: car b-1", "fuel 30.00 L", "after 10000 ms", "KSSWAP end"):
            self.assertIn(text, log)
        self.assertEqual(out["told"][-1], "Swap test done. You can drive.")

    def test_second_press_goes_back(self):
        out = self.play(pressAt=[5000, 30000], ms=60000)
        self.assertEqual(out["current"], "a-1")
        self.assertEqual([r for r in out["requests"] if "Set" in r], ["CarSelectionClient SetCurrentCar b-1", "CarSelectionClient SetCurrentCar a-1"])

    def test_page_reload_halfway_keeps_watching(self):
        out = self.play(reload=6000)
        self.assertIn("KSSWAP end", out["logs"])
        self.assertEqual(sum("Set" in r for r in out["requests"]), 1)

    def test_never_on_a_server_or_while_busy(self):
        for signs in ({"flag": 128}, {"admin": False}, {"flag": None}, {"noModels": True}, {"spectator": True}, {"player": False},
                      {"activity": 12856067067219845}, {"noRoam": True}, {"kmh": 4}):
            # `blind` presses even where the button is hidden
            out = self.play(signs=signs, blind=True)
            self.assertEqual((out["requests"], out["shown"]), ([], [[100, False]]), signs)
        for classes in (["hud", "freeroam", "multiplayer"], ["hud", "freeroam", "disconnected"], ["hud"]):
            self.assertEqual(self.play(classes=classes, blind=True)["requests"], [], classes)

    def test_a_sign_that_changes_after_the_press(self):
        out = self.play(during=[{"after": 5025, "signs": {"flag": 128}}])
        self.assertEqual(out["requests"], ASKED)

    def test_needs_two_of_the_same_saved_car(self):
        dealer = {"guid": "d-1", "name": NSX, "state": "CarSelectionOwnerShipState_DEALERSHIP"}
        out = self.play(cars=[GARAGE[2], GARAGE[1], dealer])
        self.assertEqual(out["requests"], ASKED)
        self.assertEqual(out["told"][-1], "You need two saved cars of this model.")

    def test_silence_and_no_change(self):
        out = self.play(silent=["CurrentCar"])
        self.assertEqual(out["requests"], ASKED[:1])
        self.assertIn("KSSWAP CurrentCar -> NO ANSWER in 4000 ms", out["logs"])
        out = self.play(stuck=True)
        self.assertEqual((out["told"][-1], out["left"]), ("The car did not change.", None))

    def test_asks_for_nothing_else(self):
        code = re.sub(r"/\*.*?\*/", "", APP.read_text(encoding="utf-8"), flags=re.S)
        self.assertEqual(set(re.findall(r'ask\("(\w+)"', code)), {"CurrentCar", "Models", "SetCurrentCar"})
        self.assertEqual(code.count("ksUI."), 1)
        for word in ("ECONOMY", "VEHICLES", "CUSTOMIZATION", "engine."):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
