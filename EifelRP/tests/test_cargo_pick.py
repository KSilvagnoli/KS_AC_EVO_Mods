"""One part with several cargo objects: the test package on made-up data."""

from pathlib import Path
import struct
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_cargo as cargo  # noqa: E402
import make_cargo_pick as pick  # noqa: E402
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
        self.assertEqual(sorted(names)[0], pick.PICK_NAME)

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


if __name__ == "__main__":
    unittest.main()
