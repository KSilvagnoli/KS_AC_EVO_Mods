"""The cargo objects and the package they go in, on made-up car files: no game files needed."""

import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import cargo_objects as objects  # noqa: E402
import cargo_shapes as shapes  # noqa: E402
import make_cargo as cargo  # noqa: E402
from backend.cargo import LONGEST, plan_cargo  # noqa: E402
from backend.visible_cargo import is_cargo_part, objects_in  # noqa: E402
from make_cargo import blob, number  # noqa: E402

MX5 = cargo.CARS["mazda_mx5_na"]
SEAT = MX5.places["seat"]


def fake_kunos() -> dict[str, bytes]:
    customization = blob(7, "rim") + blob(8, "a.compatiblepart") + blob(8, "b.compatiblepart") + blob(9, "design")
    actor = number(1, 5) + blob(103, blob(2, "x" * 300) + blob(13, customization) + number(40, 1)) + blob(104, "end")
    color = blob(2, blob(4, cargo.xyz((1.0, 1.0, 1.0))))
    material = blob(4, blob(1, "Base_Basecolor") + color) + blob(4, blob(1, "Red_Basecolor") + color)
    return {MX5.actor: actor, MX5.material: material}


def bone_names(mesh: bytes) -> list[str]:
    return [cargo.only(v, 1).decode() for f, _, v, *_ in cargo.fields(cargo.only(mesh, 5)) if f == 12]


class Shapes(unittest.TestCase):
    def test_every_size_is_a_model_of_its_own_with_the_numbers_of_the_table(self):
        looks = {}
        for key, item in cargo.VARIANTS.items():
            thing = objects.shape(key)
            with self.subTest(key):
                self.assertEqual(len(thing.pieces), item.pieces)
                low, high = objects.SIZE_MATCH
                self.assertTrue(low <= objects.size_match(thing, item) <= high, f"{objects.size_match(thing, item):.2f} of its liters")
                looks.setdefault(tuple(sorted((s.color, len(s.faces)) for s in thing.solids)), []).append(key)
        self.assertEqual([keys for keys in looks.values() if len(keys) > 1], [])

    def test_the_app_plans_with_the_lengths_of_the_models(self):
        sides = {key: round(max(high - low for piece in objects.shape(key).pieces for low, high in shapes.bounds(piece)), 2) for key in cargo.VARIANTS}
        self.assertEqual(LONGEST, {key: side for key, side in sides.items() if side >= 0.5})

    def test_nothing_flickers(self):
        """Two colors on the same plane fight for the same pixels. Undersides are never seen."""
        for key in cargo.VARIANTS:
            for piece in objects.shape(key).pieces:
                faces = []
                for solid in piece:
                    for face in solid.faces:
                        n = shapes.normal(face)
                        if any(n) and n[1] > -0.99:
                            box = [(min(p[i] for p in face), max(p[i] for p in face)) for i in range(3)]
                            faces.append((solid.color, n, sum(a * b for a, b in zip(n, face[0])), box))
                for i, (color, n, at, box) in enumerate(faces):
                    for color2, n2, at2, box2 in faces[i + 1:]:
                        if color == color2 or abs(at - at2) > 3e-4 or sum(a * b for a, b in zip(n, n2)) < 0.9999:
                            continue
                        flat = [j for j in range(3) if abs(n[j]) < 0.5]
                        shared = all(min(box[j][1], box2[j][1]) - max(box[j][0], box2[j][0]) > 2e-3 for j in flat)
                        self.assertFalse(shared, f"{key}: {color} and {color2}")

    def test_bodies_are_closed_and_face_outward(self):
        """The volume under the faces is positive only when every corner order is right."""
        for key in cargo.VARIANTS:
            for solid in objects.shape(key).solids:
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
        for key in cargo.VARIANTS:
            one = objects.shape(key)
            (x0, x1), (y0, _), (z0, z1) = shapes.bounds(one.solids)
            where = cargo.pose(one, SEAT)
            with self.subTest(key):
                for middle in (x0 + x1, y0, z0 + z1):
                    self.assertAlmostEqual(middle, 0.0)
                self.assertEqual((where.bone, where.tilt), (SEAT.bone, SEAT.tilt + one.lean))
                edge = shapes.move(shapes.turn([shapes.Solid("red", [[(0.0, 0.0, z0)] * 3], [])], "x", -where.tilt), *where.at)
                for got, want in zip(edge[0].faces[0][0], SEAT.at):
                    self.assertAlmostEqual(got, want)  # its lower back edge touches the backrest

    def test_a_wide_object_stands_sideways(self):
        chest = objects.shape("tool_chest")
        wide, _, deep = (high - low for low, high in shapes.bounds(chest.solids))
        (x0, x1), _, (z0, z1) = shapes.bounds(cargo.turned(chest, SEAT).solids)
        self.assertAlmostEqual(x1 - x0, deep)
        self.assertAlmostEqual(z1 - z0, wide)
        front = shapes.turn([shapes.Solid("red", [[(0.0, 0.0, 1.0)] * 3], [])], "y", 90)[0].faces[0][0]
        self.assertAlmostEqual(front[0], 1.0)  # +x is the car's left, where this car's driver sits

    def test_every_object_has_its_own_bone(self):
        plain = cargo.our_files(MX5, fake_kunos(), {}, "none")
        self.assertFalse(any(b"EIFELRP_CARGO" in data for data in plain.values()))
        self.assertEqual(cargo.our_files(MX5, fake_kunos(), {}), cargo.our_files(MX5, fake_kunos(), {}, "each"))
        for bones in ("shared", "each"):
            files = cargo.our_files(MX5, fake_kunos(), {}, bones)
            self.assertEqual(set(files), set(plain))
            names = set()
            for item in cargo.items(MX5):
                path = cargo.paths(MX5, item)["mesh"]
                lod, before = cargo.only(files[path], 5), cargo.only(plain[path], 5)
                cargo.check_mesh(files[path], {name.lower() for name in files})
                self.assertEqual([cargo.only(lod, 5), cargo.only(lod, 11)], [cargo.only(before, 5), cargo.only(before, 11)])
                names.add(bone_names(files[path])[1])
            self.assertEqual(len(names), 1 if bones == "shared" else len(cargo.items(MX5)))
            self.assertNotIn("SEATBELT_OFF", names)  # the game hides what hangs on it while the belt is on

    def test_hidden_faces_are_left_out(self):
        solids = shapes.box("red", 0.2, 0.2, 0.2) + shapes.box("blue", 0.1, 0.1, 0.1, 0, 0.2, 0.05) + shapes.box("white", 0.1, 0.1, 0.1, 0, 0.05, 0.05)
        red, blue, white = shapes.seen(solids)
        self.assertEqual([len(one.faces) for one in (red, blue, white)], [5, 5, 0])  # floor; against the red box; inside it
        for key in cargo.VARIANTS:
            solids = objects.shape(key).solids
            left = shapes.seen(solids)
            with self.subTest(key):
                self.assertEqual(shapes.bounds(left), shapes.bounds(solids))
                self.assertEqual([len(s.faces + s.inner) for s in left], [len(s.faces + s.inner) for s in solids])
                self.assertFalse([s for s in left for f in s.faces if shapes.normal(f)[1] < -0.99 and f[0][1] < 1e-4])

    def test_everything_stays_in_the_passenger_seat(self):
        """The seat's free room, measured in the MX-5's meshes. tools/cargo_fit.py checks the real thing."""
        for key, _, _, place in cargo.items(MX5):
            self.assertEqual(place, "seat")
            (x0, x1), (y0, y1), (z0, z1) = shapes.bounds(cargo.placed(objects.shape(key), SEAT))
            with self.subTest(key):
                self.assertTrue(-0.56 < x0 < x1 < -0.16, "door or gear lever")
                self.assertTrue(0.27 < y0 < y1 < 1.06, "seat base or roof")
                self.assertTrue(-0.70 < z0 < z1 < 0.21, "rear wall or dashboard")


class Tools(unittest.TestCase):
    def test_they_start_from_any_folder(self):
        tools = Path(cargo.__file__).resolve().parent
        with tempfile.TemporaryDirectory() as folder:
            for command in (["make_cargo.py", "--help"], ["cargo_objects.py"]):
                done = subprocess.run([sys.executable, str(tools / command[0]), *command[1:]], cwd=folder, capture_output=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))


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
        count = len(cargo.items(MX5))
        self.assertIn(f"{count} objects in {count} part(s)", report[0])
        self.assertIn(f"2 parts in the actor before, {count + 2} now", report[1])

    def test_a_damaged_actor_is_noticed(self):
        files = {**self.files, MX5.actor: self.files[MX5.actor].replace(b"end", b"END")}
        with self.assertRaises(AssertionError):
            cargo.check(self.write(files, 1), files, self.kunos)

    def test_a_missing_material_is_noticed(self):
        files = {path: data for path, data in self.files.items() if not path.endswith("eifelrp_tape.material")}
        with self.assertRaisesRegex(AssertionError, "material"):
            cargo.check(self.write(files, 1), files, self.kunos)

    def test_the_first_test_box_keeps_its_path(self):
        box = cargo.Item("box", "Cardboard Box", "cargo", "trunk")
        self.assertEqual(cargo.paths(MX5, box)["compatible"], MX5.root + "presets\\parts\\eifelrp_cargo_box.compatiblepart")
        self.assertEqual(cargo.PACKAGE, "EifelRP_Cargo_TEST.kspkg")

    def test_the_shop_knows_our_parts(self):
        for path in self.files:
            if path.endswith(".compatiblepart"):
                self.assertTrue(is_cargo_part(path))
        self.assertFalse(is_cargo_part(MX5.root + "presets\\parts\\recaro_seat.compatiblepart"))

    def test_names(self):
        self.assertEqual(cargo.lookup("Cargo Center-Lock Nuts"), "cargo_center_lock_nuts")
        text = self.files[MX5.root + "uiresources\\localization\\en.cars.loc"].decode()
        self.assertIn("cargo_toolbox=Cargo: Toolbox\r\n", text)

    def test_the_phone_reads_the_same_names_from_the_package(self):
        held = objects_in(self.write(self.files, 4))
        self.assertEqual(held, {MX5.folder: {item.key: cargo.menu_name(item) for item in cargo.items(MX5)}})

    def test_the_package_follows_the_load_plan(self):
        made = {item.key: item.place for item in cargo.items(MX5)}
        self.assertEqual((made["toolbox"], made["oil"]), ("seat", "seat"))
        self.assertNotIn("slick", made)  # doesn't fit this car
        for key, place in made.items():
            self.assertEqual([step["zone"] for step in plan_cargo(MX5.space, cargo.SPECS[key])], [place])

    def test_a_short_list(self):
        few = MX5._replace(only=frozenset({"oil", "toolbox"}))
        files = cargo.our_files(few, self.kunos, {})
        self.assertEqual(sum(path.endswith(".compatiblepart") for path in files), 2)
        cargo.check(self.write(files, 2), files, self.kunos, {"x": few})

    def test_all_objects_in_one_part(self):
        car = MX5._replace(together=True)
        files = cargo.our_files(car, self.kunos, {})
        self.assertEqual(sum(path.endswith(".compatiblepart") for path in files), 1)
        mesh, = (data for path, data in files.items() if path.endswith(".mesh"))
        self.assertEqual(set(bone_names(mesh)), {cargo.BONE_ROOT} | {cargo.bone_name(item, "each") for item in cargo.items(MX5)})
        apart = sum(cargo.check_mesh(self.files[cargo.paths(MX5, item)["mesh"]], {p.lower() for p in self.files})[1] for item in cargo.items(MX5))
        self.assertEqual(cargo.check_mesh(mesh, {p.lower() for p in files})[1], apart)
        cargo.check(self.write(files, 2), files, self.kunos, {"x": car})

    def test_other_kinds_and_places(self):
        """An accessory on the mirror needs only its own line and a place in the car."""
        extra = cargo.Item("wheel_nuts", "Lucky Nuts", "accessory", "mirror")
        self.addCleanup(cargo.EXTRAS.remove, extra)
        cargo.EXTRAS.append(extra)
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
        files = cargo.our_files(MX5, self.kunos, {"oil": solids})
        count, triangles = cargo.check_mesh(files[cargo.paths(MX5, next(i for i in cargo.items(MX5) if i.key == "oil"))["mesh"]], {p.lower() for p in files})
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
        one = cargo.placed(objects.shape("toolbox"), SEAT)
        read = cargo_fit.read_mesh(cargo.mesh([("", one)], MX5))
        low, high = np.array([shapes.bounds(one)[i] for i in range(3)]).T
        points = np.concatenate([t.reshape(-1, 3) for _, t in read])
        self.assertTrue(np.allclose(points.min(0), low, atol=1e-5) and np.allclose(points.max(0), high, atol=1e-5))


if __name__ == "__main__":
    unittest.main()
