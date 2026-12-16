"""The cargo objects and the package they go in, on made-up car files: no game files needed."""

import math
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import cargo_shapes as shapes  # noqa: E402
import make_cargo as cargo  # noqa: E402
from backend.cargo import CARGO_SPECS  # noqa: E402
from backend.visible_cargo import OBJECTS, is_cargo_part, menu_name  # noqa: E402
from make_cargo import blob, number  # noqa: E402

MX5 = cargo.CARS["mazda_mx5_na"]
SEAT = MX5.places["seat"]


def fake_kunos() -> dict[str, bytes]:
    customization = blob(7, "rim") + blob(8, "a.compatiblepart") + blob(8, "b.compatiblepart") + blob(9, "design")
    actor = number(1, 5) + blob(103, blob(2, "x" * 300) + blob(13, customization) + number(40, 1)) + blob(104, "end")
    color = blob(2, blob(4, cargo.xyz((1.0, 1.0, 1.0))))
    material = blob(4, blob(1, "Base_Basecolor") + color) + blob(4, blob(1, "Red_Basecolor") + color)
    return {MX5.actor: actor, MX5.material: material}


class Shapes(unittest.TestCase):
    def test_every_load_has_its_own_object(self):
        self.assertEqual(set(OBJECTS), set(CARGO_SPECS))
        self.assertEqual(len({key for key, _ in OBJECTS.values()}), len(OBJECTS))
        self.assertEqual(len({name for _, name in OBJECTS.values()}), len(OBJECTS))

    def test_sizes_follow_the_liters(self):
        for title, (key, _) in OBJECTS.items():
            pieces, liters, _ = CARGO_SPECS[title]
            one = shapes.shape(key)
            with self.subTest(key):
                self.assertLessEqual(one.shown, pieces)
                share = shapes.liters(one) / liters
                self.assertLess(share, 1.3)
                self.assertTrue(one.small or share > 0.7, f"{share:.2f} of its liters")

    def test_bodies_are_closed_and_face_outward(self):
        """The volume under the faces is positive only when every corner order is right."""
        for key, _ in OBJECTS.values():
            for solid in shapes.shape(key).solids:
                volume = 0.0
                for face in solid.faces + solid.inner:
                    for a, b, c in ((face[0], face[i], face[i + 1]) for i in range(1, len(face) - 1)):
                        volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2])
                                   + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
                low_high = shapes.bounds([solid])
                around = math.prod(high - low for low, high in low_high)
                self.assertTrue(0 < volume <= around * 1.001, f"{key}: {solid.color} {volume}")
                self.assertIn(solid.color, shapes.COLORS)

    def test_an_object_knows_nothing_of_its_place(self):
        """Its origin is the center of its floor; the pose alone puts it in the car."""
        for key, _ in OBJECTS.values():
            one = shapes.shape(key)
            (x0, x1), (y0, _), (z0, z1) = shapes.bounds(one.solids)
            where = cargo.pose(one, SEAT)
            with self.subTest(key):
                for middle in (x0 + x1, y0, z0 + z1):
                    self.assertAlmostEqual(middle, 0.0)
                self.assertEqual((where.bone, where.tilt), (SEAT.bone, SEAT.tilt + one.lean))
                edge = shapes.move(shapes.turn([shapes.Solid("red", [[(0.0, 0.0, z0)] * 3], [])], "x", -where.tilt), *where.at)
                for got, want in zip(edge[0].faces[0][0], SEAT.at):
                    self.assertAlmostEqual(got, want)  # its lower back edge touches the backrest

    def test_bones_are_an_option_and_move_nothing(self):
        plain = cargo.our_files(MX5, fake_kunos(), {})
        self.assertFalse(any(b"EIFELRP_CARGO" in data for data in plain.values()))
        for bones in ("shared", "each"):
            files = cargo.our_files(MX5, fake_kunos(), {}, bones)
            self.assertEqual(set(files), set(plain))
            names = set()
            for item in cargo.items(MX5):
                path = cargo.paths(MX5, item)["mesh"]
                lod, before = cargo.only(files[path], 5), cargo.only(plain[path], 5)
                cargo.check_mesh(files[path], {name.lower() for name in files})
                self.assertEqual([cargo.only(lod, 5), cargo.only(lod, 11)], [cargo.only(before, 5), cargo.only(before, 11)])
                names.add([cargo.only(v, 1).decode() for f, _, v, *_ in cargo.fields(lod) if f == 12][1])
            self.assertEqual(len(names), 1 if bones == "shared" else len(OBJECTS))
            self.assertNotIn("SEATBELT_OFF", names)  # the game hides what hangs on it while the belt is on

    def test_everything_stays_in_the_passenger_seat(self):
        """The seat's free room, measured in the MX-5's meshes. tools/cargo_fit.py checks the real thing."""
        for key, _ in OBJECTS.values():
            (x0, x1), (y0, y1), (z0, z1) = shapes.bounds(cargo.placed(shapes.shape(key), SEAT))
            with self.subTest(key):
                self.assertTrue(-0.56 < x0 < x1 < -0.16, "door or gear lever")
                self.assertTrue(0.27 < y0 < y1 < 1.06, "seat base or roof")
                self.assertTrue(-0.70 < z0 < z1 < 0.21, "rear wall or dashboard")


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kunos = fake_kunos()
        cls.files = cargo.our_files(MX5, cls.kunos, {})

    def write(self, files, records):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        archive = Path(folder.name) / cargo.PACKAGE
        archive.write_bytes(cargo.package(files, records))
        return archive

    def test_package_reads_back(self):
        report = cargo.check(self.write(self.files, 8), self.files, self.kunos)
        self.assertIn("40 objects", report[0])
        self.assertIn("2 parts in the actor before, 42 now", report[1])

    def test_a_damaged_actor_is_noticed(self):
        files = {**self.files, MX5.actor: self.files[MX5.actor].replace(b"end", b"END")}
        with self.assertRaises(AssertionError):
            cargo.check(self.write(files, 1), files, self.kunos)

    def test_a_missing_material_is_noticed(self):
        files = {path: data for path, data in self.files.items() if not path.endswith("eifelrp_tape.material")}
        with self.assertRaisesRegex(AssertionError, "material"):
            cargo.check(self.write(files, 1), files, self.kunos)

    def test_the_first_test_box_keeps_its_path(self):
        self.assertIn(MX5.root + "presets\\parts\\eifelrp_cargo_box.compatiblepart", self.files)
        self.assertEqual(cargo.PACKAGE, "EifelRP_Cargo_TEST.kspkg")

    def test_the_shop_knows_our_parts(self):
        for path in self.files:
            if path.endswith(".compatiblepart"):
                self.assertTrue(is_cargo_part(path))
        self.assertFalse(is_cargo_part(MX5.root + "presets\\parts\\recaro_seat.compatiblepart"))

    def test_names(self):
        self.assertEqual(cargo.lookup("Cargo Center-Lock Nuts"), "cargo_center_lock_nuts")
        text = self.files[MX5.root + "uiresources\\localization\\en.cars.loc"].decode()
        self.assertIn("cargo_drum_kit=Cargo: Drum Kit\r\n", text)

    def test_the_phone_and_the_game_use_the_same_names(self):
        self.assertEqual([cargo.menu_name(item) for item in cargo.ITEMS], [menu_name(name) for _, name in OBJECTS.values()])

    def test_other_kinds_and_places(self):
        """An accessory on the mirror needs only its own line and a place in the car."""
        extra = cargo.Item("wheel_nuts", "Lucky Nuts", "accessory", "mirror")
        self.addCleanup(cargo.ITEMS.remove, extra)
        cargo.ITEMS.append(extra)
        self.assertNotIn(extra, cargo.items(MX5))  # this car has no such place
        car = MX5._replace(places={**MX5.places, "mirror": cargo.Place("MIRROR_0", (0.0, -0.1, 0.0), 0.0)})
        files = cargo.our_files(car, self.kunos, {})
        part = files[car.root + "presets\\parts\\eifelrp_accessory_wheel_nuts.compatiblepart"]
        self.assertEqual(cargo.only(part, 3), b"MIRROR_0")
        self.assertIn(b"accessory_lucky_nuts=Accessory: Lucky Nuts", files[cargo.names_paths(car)[0]])
        cargo.check(self.write(files, 2), files, self.kunos, {"x": car})

    def test_only_new_folders_are_listed(self):
        known = {cargo.path_hash(MX5.root + "presets\\parts"), cargo.path_hash("content")}
        folders = {row[1] for row in cargo.table_rows(self.files, 1, known) if row[2] == 1}
        self.assertIn(MX5.root + "uiresources\\localization", folders)
        self.assertNotIn(MX5.root + "presets\\parts", folders)
        self.assertNotIn("content", folders)

    def test_own_model(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "box.obj"
            path.write_text("v 0 0 0\nv 10 0 0\nv 10 10 0\nv 0 10 0\nf 1/1 2/2 3/3 4/4\n")
            solids = cargo.obj_solids(path, 0.01, "red")
        self.assertEqual(shapes.bounds(solids), [(0.0, 0.1), (0.0, 0.1), (0.0, 0.0)])
        files = cargo.our_files(MX5, self.kunos, {"box": solids})
        count, triangles = cargo.check_mesh(files[cargo.paths(MX5, next(i for i in cargo.ITEMS if i.key == "box"))["mesh"]], {p.lower() for p in files})
        self.assertEqual((count, triangles), (4, 2))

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


class Fit(unittest.TestCase):
    def test_depth(self):
        try:
            import cargo_fit
            import numpy as np
        except ImportError:
            self.skipTest("needs numpy and Pillow")
        solids = shapes.box("red", 0.2, 0.2, 0.2)
        self.assertAlmostEqual(cargo_fit.depth(np.array([[0.0, 0.03, 0.1]]), solids), 0.03)
        self.assertEqual(cargo_fit.depth(np.array([[0.0, -0.01, 0.1], [0.3, 0.1, 0.1]]), solids), 0.0)
        one = cargo.placed(shapes.shape("drum_kit"), SEAT)
        read = cargo_fit.read_mesh(cargo.mesh(one, MX5))
        low, high = np.array([shapes.bounds(one)[i] for i in range(3)]).T
        points = np.concatenate([t.reshape(-1, 3) for _, t in read])
        self.assertTrue(np.allclose(points.min(0), low, atol=1e-5) and np.allclose(points.max(0), high, atol=1e-5))


if __name__ == "__main__":
    unittest.main()
