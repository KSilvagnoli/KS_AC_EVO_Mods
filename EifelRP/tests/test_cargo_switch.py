"""Cargo that appears without changing the car: the test package on made-up data."""

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_cargo_box as cargo  # noqa: E402
import make_cargo_switch as switch  # noqa: E402
from make_cargo_box import blob, fields, number, only  # noqa: E402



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


if __name__ == "__main__":
    unittest.main()
