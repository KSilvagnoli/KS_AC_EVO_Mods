"""The package with every load in every place: where the pieces stand, and that EifelRP takes it. Run: python -m unittest discover tests"""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT), str(ROOT / "tests")]
import cargo_places as places  # noqa: E402
import cargo_shapes as shapes  # noqa: E402
import make_cargo as cargo  # noqa: E402
import make_cargo_all as everything  # noqa: E402
from backend.cargo_layout import FOLDERS, LAYOUT_ID, layout  # noqa: E402
from backend.cargo_show import layouts_in  # noqa: E402
from test_cargo_pick import fake_kunos  # noqa: E402
from test_cargo_show import Base  # noqa: E402

CAR = "mazda_mx5_na"
ROUND = {"octane_four", "octane", "banner_pair"}  # they roll up against each other, so their boxes overlap


def small_layout():
    """One load on the seat, one in the trunk, one in both."""
    wanted, out = {("seat",), ("trunk",), ("seat", "trunk")}, {}
    for at, (key, spread) in sorted(layout(CAR).items()):
        zones = tuple(zone for zone, _ in spread)
        if zones in wanted:
            wanted.discard(zones)
            out[at] = (key, spread)
    return out


def small_package(layout_id=LAYOUT_ID):
    with mock.patch.object(everything.cargo_layout, "LAYOUT_ID", layout_id):
        return everything.our_files(CAR, fake_kunos(), small_layout())


class Places(unittest.TestCase):
    def test_every_piece_has_a_spot_in_every_place(self):
        for key, spread in layout(CAR).values():
            first = 0
            for zone, count in spread:
                with self.subTest(f"{key}, {count} in the {zone}"):
                    pieces = places.arrange(CAR, key, zone, first, count)
                    self.assertEqual(len(pieces or ()), count)
                    boxes = [shapes.bounds(piece) for piece in pieces]
                    if zone == "trunk":  # nothing sticks through the lid or the front wall. The chair lies on the step over the tank
                        floor, (front, lid) = 0.38, (-1.0, 0.713) if key == "chair" else (-1.305, 0.823)
                        for (x0, x1), (y0, y1), (z0, z1) in boxes:
                            self.assertTrue(max(-x0, x1) <= 0.505 and z0 >= -1.791 and z1 <= front + 1e-6 and y0 >= floor - 1e-6 and y1 <= lid, (x0, x1, y0, y1, z0, z1))
                        if key not in ROUND:
                            for i, a in enumerate(boxes):
                                for b in boxes[:i]:
                                    self.assertFalse(all(min(p[1], q[1]) - max(p[0], q[0]) > 1e-6 for p, q in zip(a, b)), "two pieces in one spot")
                first += count


class Package(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.target = Path(tmp.name) / "x.kspkg"

    def test_each_position_shows_its_load_and_the_others_nothing(self):
        files = small_package()
        self.target.write_bytes(cargo.package(files, 1))
        report = everything.check(self.target, files, CAR, fake_kunos()[cargo.CARS[CAR].actor], small_layout())
        self.assertIn("3 positions on 3 keys", report[0])
        self.assertEqual(layouts_in(self.target), {FOLDERS[CAR]: LAYOUT_ID})

    def test_the_check_sees_a_load_in_the_wrong_spot(self):
        files, wrong = small_package(), small_layout()
        first, second, *_ = wrong
        wrong[first], wrong[second] = wrong[second], wrong[first]
        self.target.write_bytes(cargo.package(files, 1))
        with self.assertRaisesRegex(AssertionError, "isn't"):
            everything.check(self.target, files, CAR, fake_kunos()[cargo.CARS[CAR].actor], wrong)


class InEifelRP(Base):
    """What LOAD CARGO says to a package from the generator."""

    def problem(self, layout_id):
        (self.dir / everything.cargo.PACKAGE).write_bytes(cargo.package(small_package(layout_id), 1))
        self.show._layouts.clear()
        self.show.visible._look()
        self.show._look()
        return self.show._find_problem({"connected": False})

    def test_it_takes_this_layout_and_refuses_another(self):
        self.assertEqual(self.problem(LAYOUT_ID), "idle")  # past every check of the package and the part
        self.assertEqual(self.problem("00000000"), "old")


if __name__ == "__main__":
    unittest.main()
