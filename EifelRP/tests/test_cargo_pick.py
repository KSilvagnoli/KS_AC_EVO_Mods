"""One part with several cargo objects: the package on made-up data, and the helper that presses the key."""

from pathlib import Path
import re
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import cargo_key  # noqa: E402
import make_cargo as cargo  # noqa: E402
import make_cargo_pick as pick  # noqa: E402
from backend.visible_cargo import is_cargo_part  # noqa: E402
from make_cargo import blob, fields, number, only  # noqa: E402


def fake_kunos(animations: bytes = blob(119, "lights")) -> dict[str, bytes]:
    actor = number(1, 5) + blob(103, blob(13, blob(8, "a.compatiblepart") + blob(9, "design")) + blob(27, animations) + number(40, 1)) + blob(104, "end")
    color = blob(2, blob(4, cargo.xyz((1.0, 1.0, 1.0))))
    return {pick.CAR.actor: actor, pick.CAR.material: blob(4, blob(1, "Base_Basecolor") + color) + blob(4, blob(1, "Red_Basecolor") + color)}


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kunos = fake_kunos()
        cls.files = pick.our_files(cls.kunos)
        cls.mesh = cargo.paths(pick.CAR, pick.PART)["mesh"]

    def check(self, files, picks=pick.PICKS):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / cargo.PACKAGE
            archive.write_bytes(cargo.package(files, 4))
            return pick.check(archive, files, self.kunos[pick.CAR.actor], picks)

    def test_every_position_shows_its_own_object(self):
        self.assertIn("one part with 5 objects", self.check(self.files)[0])

    def test_as_many_as_one_key_takes(self):
        keys = list(cargo.VARIANTS)
        self.check(pick.our_files(self.kunos, keys[: pick.MAX_PICKS]), keys[: pick.MAX_PICKS])
        with self.assertRaises(ValueError):
            pick.our_files(self.kunos, keys[: pick.MAX_PICKS + 1])

    def test_mistakes_are_noticed(self):
        swapped = (pick.PICKS[1], pick.PICKS[0], *pick.PICKS[2:])
        with self.assertRaisesRegex(AssertionError, "position 1"):
            self.check(self.files, swapped)
        always = {**self.files, pick.SHOW_FILE: pick.animation("x", {pick.SHOW: [0.0] * pick.FRAMES})}
        with self.assertRaisesRegex(AssertionError, "while hidden"):
            self.check(always)
        half = {**self.files, pick.SHOW_FILE: pick.animation("x", {pick.SHOW: [-0.5] * pick.FRAMES})}
        with self.assertRaisesRegex(AssertionError, "hangs"):
            self.check(half)

    def test_the_two_animations_share_only_the_root(self):
        moved = [{only(v, 1).decode() for f, _, v, *_ in fields(only(self.files[path], 2)) if f == 3} for path in (pick.SHOW_FILE, pick.PICK_FILE)]
        self.assertEqual(moved[0] & moved[1], {pick.ROOT})
        self.assertEqual(moved[0] | moved[1], set(pick.bone_names(len(pick.PICKS))))

    def test_the_key_picks_and_never_shows(self):
        """The game numbers the car's optional animations by name. The switch must not be the first."""
        names = [only(v, 1).decode() for f, _, v, *_ in fields(only(only(self.files[pick.CAR.actor], 103), 27)) if f == 118]
        self.assertEqual(sorted(names)[cargo_key.NUMBER - 1], pick.PICK_NAME)

    def test_the_games_rounding_hits_every_position(self):
        """The game divides and multiplies by the last position in 32 bits and cuts the rest off."""
        def single(value):
            return struct.unpack("<f", struct.pack("<f", value))[0]
        for count in range(2, pick.MAX_PICKS + 1):
            for at in range(count):
                self.assertEqual(int(single(single(at / (count - 1)) * (count - 1))), at)

    def test_refuses_a_car_with_animations_of_its_own(self):
        with self.assertRaises(ValueError):
            pick.our_files(fake_kunos(blob(118, "sunroof")))

    def test_same_names_everywhere(self):
        app = (ROOT / "ingame" / "kscargotest" / "kscargotest.js").read_text(encoding="utf-8")
        names = re.findall(r'"([^"]+)"', re.search(r"const OBJECTS = \[(.*?)\]", app)[1])
        self.assertEqual(names, list(pick.PICK_NAMES))
        self.assertEqual(len(names), len(pick.PICKS))
        self.assertTrue(is_cargo_part(cargo.paths(pick.CAR, pick.PART)["compatible"]))


def command(key, action=cargo_key.ACTION, payload=1, modifiers=b""):
    return blob(2, blob(1, number(1, action) + number(2, 1) + number(3, payload)) + number(2, key) + (blob(3, modifiers) if modifiers else b""))


class Key(unittest.TestCase):
    def test_finds_the_key(self):
        other = command(0x4D, action=120) + command(0x4F, payload=2)
        self.assertEqual(cargo_key.bound_key(number(100, 3) + other + command(0x4B)), (0x4B, ""))
        self.assertIn("no key", cargo_key.bound_key(other)[1])
        self.assertIn("Ctrl", cargo_key.bound_key(command(0x4B, modifiers=b"\x11"))[1])
        self.assertIn("choose", cargo_key.bound_key(command(0x1B))[1])  # Escape

    def test_only_new_orders_in_single_player(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "log-261216-200000.txt"
            log.write_bytes(b"Established connection to server :0\nKSCARGO key 4 times, from A to B\n")
            orders = cargo_key.Orders(Path(folder))
            self.assertEqual((orders.next(), orders.single), (0, True))
            with open(log, "ab") as out:
                out.write(b"KSCARGO key 2 times, from A to B\nKSCARGO key 3 times, from B to C\n")
            self.assertEqual([orders.next(), orders.next()], [3, 0])

    def test_when_it_refuses(self):
        good = {"physics_valid": True, "car": {"speed_kmh": 0.0}}
        self.assertEqual(cargo_key.refusal(True, good, True), "")
        for single, frame, front in ((False, good, True), (None, good, True), (True, {**good, "physics_valid": False}, True),
                                     (True, {}, True), (True, {**good, "car": {"speed_kmh": 5.0}}, True), (True, good, False)):
            self.assertTrue(cargo_key.refusal(single, frame, front))

    def test_presses_and_always_lets_go(self):
        sent, reasons = [], iter(["", "", "moving"])
        self.assertEqual(cargo_key.press(3, sent.append, lambda: next(reasons), lambda _: None), "stopped after 2 of 3: moving")
        self.assertEqual(sent, [True, False] * 2)

        def interrupted(_):
            raise KeyboardInterrupt
        sent.clear()
        with self.assertRaises(KeyboardInterrupt):
            cargo_key.press(1, sent.append, lambda: "", interrupted)
        self.assertEqual(sent, [True, False])


if __name__ == "__main__":
    unittest.main()
