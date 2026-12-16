"""The cargo box generator, on made-up data: no game files needed."""

from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import make_cargo_box as cargo  # noqa: E402
from make_cargo_box import blob, number  # noqa: E402


def fake_actor() -> bytes:
    customization = blob(7, "rim") + blob(8, "a.compatiblepart") + blob(8, "b.compatiblepart") + blob(9, "design")
    return number(1, 5) + blob(103, blob(2, "x" * 300) + blob(13, customization) + number(40, 1)) + blob(104, "end")


def fake_files() -> dict[str, bytes]:
    return {
        cargo.ACTOR: cargo.add_part(fake_actor(), cargo.COMPATIBLE),
        cargo.CARPART: cargo.carpart(),
        cargo.COMPATIBLE: cargo.compatible_part(),
        cargo.MATERIAL: b"material",
        cargo.MESH: cargo.mesh(cargo.box_shape(cargo.SIZE)),
    }


class CargoBox(unittest.TestCase):
    def test_package_reads_back(self):
        files = fake_files()
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / cargo.PACKAGE
            archive.write_bytes(cargo.package(files, 8))
            self.assertIn("36 vertices, 12 triangles", cargo.check(archive, files, fake_actor())[0])

    def test_a_damaged_actor_is_noticed(self):
        files = fake_files()
        files[cargo.ACTOR] = files[cargo.ACTOR].replace(b"end", b"END")
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / cargo.PACKAGE
            archive.write_bytes(cargo.package(files, 1))
            with self.assertRaises(AssertionError):
                cargo.check(archive, files, fake_actor())

    def test_sort_replay_sorts_and_loses_nothing(self):
        rng = random.Random(1)
        items = [(rng.randrange(500), i) for i in range(5000)]
        result = list(items)
        cargo.msvc_sort(result)
        self.assertEqual([item[0] for item in result], sorted(item[0] for item in items))
        self.assertEqual(sorted(result), sorted(items))

    def test_never_writes_next_to_the_game_or_saved_games(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, mods = root / "game" / "content.kspkg", root / "mods"
            self.assertTrue(cargo.forbidden(root / "game" / "out", archive, mods))
            self.assertTrue(cargo.forbidden(mods, archive, mods))
            self.assertTrue(cargo.forbidden(root / "Saved Games" / "out", archive, mods))
            self.assertTrue(cargo.forbidden(Path(cargo.__file__).parent, archive, mods))
            self.assertFalse(cargo.forbidden(root / "out", archive, mods))


if __name__ == "__main__":
    unittest.main()
