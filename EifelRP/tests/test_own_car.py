"""The car of our own: a small copy that points at the stock car and never takes one of its paths."""

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT)]
import make_cargo as cargo  # noqa: E402
import own_car  # noqa: E402
from backend.car_catalog import match_catalog_car  # noqa: E402
from backend.cargo_layout import FOLDERS, MENU_NAMES  # noqa: E402
from make_cargo import blob, number  # noqa: E402

OLD, NEW = "ks_test", "eifelrp_test"
CAR = f"content\\cars\\{OLD}\\"
MECH, LOOK, MESH = CAR + "presets\\mech_1.mechanicalcarpreset", CAR + "presets\\look_1.visualcarpreset", CAR + "meshes\\body.mesh"


def game() -> dict[str, bytes]:
    custom = blob(8, CAR + "wing.compatiblepart") + blob(10, MECH) + blob(11, LOOK)
    row = blob(1, OLD) + blob(4, "Test") + number(5, 1990) + number(9, 1) + blob(10, "Maker") + number(13, 1) + number(42, 2)
    files = {
        f"{CAR}{OLD}.actor": blob(103, blob(2, MESH) + blob(13, custom)), CAR + "data\\CarData.car": blob(1, MESH),
        MECH: blob(8, LOOK), LOOK: blob(1, MESH), MESH: b"m", CAR + "wing.compatiblepart": b"w",
        f"{CAR}presets\\{OLD}_mech_1.carfinalstate": blob(2, blob(1, f"{CAR}{OLD}.actor") + blob(3, MECH)),
        own_car.CAR_TABLE: blob(2, blob(3, blob(1, blob(1, "ks_other"))) + blob(3, blob(1, row))),
    }
    return files | {f"uiresources\\localization\\{x}.cars.loc": f"ks_other_RIM=No\n{OLD}_RIM=Wheels\n".encode() for x in own_car.LANGUAGES}


class OwnCar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archive = Path(tmp.name) / "content.kspkg"
        self.archive.write_bytes(cargo.package(game(), 1))
        self.files, self.came_from = own_car.make(self.archive, OLD, NEW, "Test (Ours)")

    def check(self, known=None):
        return own_car.check(self.files, self.came_from, OLD, NEW, set(cargo.table_hashes(self.archive)) if known is None else known)

    def test_replaces_nothing_and_every_path_exists(self):
        self.assertIn("stock files replaced: 0", self.check()[0])
        self.assertIn("all exist", own_car.check_paths(self.files, self.came_from, self.archive))

    def test_points_at_its_own_presets_and_the_stock_meshes(self):
        actor = self.files[f"content\\cars\\{NEW}\\{NEW}.actor"]
        self.assertEqual(set(own_car.paths_in(actor)), {MESH, CAR + "wing.compatiblepart", MECH.replace(OLD, NEW), LOOK.replace(OLD, NEW)})

    def test_the_game_gets_the_name_and_the_brand(self):
        card = self.files[f"content\\cars\\{NEW}\\{NEW}.moddedcarcontent"]
        self.assertEqual({f: v for f, _, v, *_ in cargo.fields(card)}, {4: b"Test (Ours)", 10: b"Maker", 5: 1990, 42: 2})
        self.assertEqual(self.files[f"content\\cars\\{NEW}\\uiresources\\localization\\en.cars.loc"], f"{NEW}_RIM=Wheels\r\n".encode())

    def test_refuses_a_stock_path_another_folder_and_a_changed_copy(self):
        mine = f"content\\cars\\{NEW}\\data\\CarData.car"
        with self.assertRaisesRegex(ValueError, "would replace"):
            self.check({cargo.path_hash(mine)})
        self.files[mine] += number(9, 1)
        with self.assertRaisesRegex(AssertionError, "renamed copy"):
            self.check()
        self.files["content\\cars\\ks_new\\x.car"] = b""
        with self.assertRaisesRegex(ValueError, "outside our own folder"):
            self.check()

    def test_pixels_are_stored_like_the_game_does(self):
        """A masked .texturemips crashed the game as soon as it opened its car list (2026-12-16)."""
        pictures = {f"{CAR}generated\\{kind}\\a.{end}": end.encode() * 99
                    for kind in ("thumbnails", "windshield") for end in ("texture", "texturemips")}
        self.archive.write_bytes(cargo.package(pictures, 1))
        flags = {path: flag for path, flag, size, _ in cargo.entries(self.archive) if size}
        self.assertEqual({path.rsplit(".")[-1]: flag for path, flag in flags.items()}, {"texture": 0x100, "texturemips": 0})
        self.assertIn(b"texturemips" * 99, self.archive.read_bytes())
        self.assertEqual(own_car.generated(self.archive, OLD, OLD, False, False), {})
        menu = {path: data for path, data in pictures.items() if "thumbnails" in path}
        self.assertEqual(own_car.generated(self.archive, OLD, OLD, True, False), menu)
        self.assertEqual(own_car.generated(self.archive, OLD, OLD, True, True), pictures)

    def test_refuses_a_path_that_leads_nowhere(self):
        self.files["x"] = blob(1, CAR + "meshes\\gone.mesh")
        with self.assertRaisesRegex(ValueError, "doesn't exist"):
            own_car.check_paths(self.files, self.came_from, self.archive)


class Names(unittest.TestCase):
    def test_the_folder_and_the_menu_name_are_still_the_same_model(self):
        for car, folder in FOLDERS.items():
            for name in (folder, MENU_NAMES[car]):
                self.assertEqual(match_catalog_car(name)["id"], car)
            self.assertLessEqual(len(MENU_NAMES[car]), 32)  # the game's shared memory cuts it off there


if __name__ == "__main__":
    unittest.main()
