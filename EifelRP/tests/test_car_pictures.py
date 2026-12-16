"""Car pictures and the 3D car, on a made-up game archive. Nothing here comes from Kunos's files."""

import asyncio
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import car_files as cf
from backend import car_model as cm
from backend import car_pictures as cp
from backend.car_catalog import CAR_CATALOG
from backend.ws_server import BinaryReply, HttpRequest

CAR = "ks_test_roadster"
BASE = f"content\\cars\\{CAR}\\"


# --- Writing protobuf, textures and an archive ---
def number(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    return bytes([*out, value])


def message(*fields):
    """(field number, int | float | str | bytes) pairs; bytes are packed data or another message."""
    out = b""
    for tag, value in fields:
        if isinstance(value, float):
            out += number(tag << 3 | 5) + struct.pack("<f", value)
        elif isinstance(value, int):
            out += number(tag << 3) + number(value)
        else:
            data = value.encode() if isinstance(value, str) else value
            out += number(tag << 3 | 2) + number(len(data)) + data
    return out


def floats(*values):
    return struct.pack(f"<{len(values)}f", *values)


def vector(x, y, z):
    return message((1, float(x)), (2, float(y)), (3, float(z)))


def bone(name, parent, x=0.0, y=0.0, z=0.0):
    matrix = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]
    return message((1, name), (2, parent), (3, message(*((i + 1, float(v)) for i, v in enumerate(matrix)))))


def mesh(batches, bones=(), shift=0.0):
    """One triangle per batch; `batches` are (name, material, bone index)."""
    positions, weights, owners = [], [], []
    rows = []
    for i, (name, material, owner) in enumerate(batches):
        positions += [shift + i, 0, 0, shift + i + 1, 0, 0, shift + i, 1, 0]
        weights += [1, 0, 0, 0] * 3
        owners += [owner, 0, 0, 0] * 3
        rows.append(message((1, name), (2, i * 3), (3, 3), (4, material)))
    count = len(batches) * 3
    lod = [(4, row) for row in rows]
    lod += [(5, floats(*positions)), (6, floats(*[0, 0, 1] * count)), (7, floats(*[0.5, 0.5] * count))]
    lod += [(11, b"".join(number(i) for i in range(count)))]
    if bones:
        lod += [(9, floats(*weights)), (10, floats(*owners))] + [(12, b) for b in bones]
    return message((5, message(*lod)))


def colour_material(*rgb):
    return message((1, "UberVehicleMaterial"), (4, message((1, "Base_Basecolor"), (2, message((4, vector(*rgb)))))))


def solid_bc7(r, g, b):
    """A BC7 block in mode 5: one colour, 7 bits a channel, no transparency."""
    bits, at = 1 << 5, 8
    for value in (r, r, g, g, b, b):
        bits |= (value >> 1) << at
        at += 7
    bits |= 0xFFFF << at  # both alpha ends
    return bits.to_bytes(16, "little")


def write_archive(path, files):
    blob, table = b"", b""
    for name, data in files.items():
        flags = 0 if name.endswith("mips") else cf.MASKED
        raw = name.encode()
        row = bytearray(cf.ENTRY)
        row[: len(raw)] = raw
        struct.pack_into("<HH", row, 0xE4, flags, len(raw))
        row[0xE8:0xF0] = b"\1" * 8
        struct.pack_into("<qq", row, 0xF0, len(data), len(blob))
        blob += cf.unmask(data) if flags else data
        table += row
    table += bytes(cf.TABLE_SIZE - len(table))
    path.write_bytes(blob + cf.unmask(table))


def thumbnail():
    """1024 x 1024 in 16 tiles, each tile one colour."""
    info = message((1, 1024), (2, 1024), (3, 1), (4, 34),
                   (12, message((1, 256), (2, 256), (3, 1), (4, b"\0"))), (13, 1))
    return info, b"".join(solid_bc7(tile * 16, 254, 0) * 4096 for tile in range(16))


def car_files():
    info, pixels = thumbnail()
    thumbs = f"{BASE}generated\\thumbnails\\{CAR}-"
    part, skin, trim = f"{BASE}presets\\parts\\", f"{BASE}materials\\ext_skin.material", f"{BASE}materials\\trim.material"
    wheels = [bone(f"WHEEL_{c}", "CAR_BODY", x, 0.3, z) for c, x, z in (("LF", 1, 1.2), ("RF", -1, 1.2), ("LR", 1, -1.2), ("RR", -1, -1.2))]
    bones = [bone("CAR_BODY", ""), bone("BUMPER", "CAR_BODY", 0, 0.5, 2), bone("BUMPER_BOLT", "BUMPER"), *wheels]
    red = message((1, "Red_Enable"), (2, message((1, 1.0))))
    layers = [red] + [message((1, n), (2, message((1, 1.0)))) for n in ("Splatmap_UseConstant", "RedOverrideReplace_BaseColor")]
    layers += [message((1, "Splatmap_Constant"), (2, message((4, vector(1, 0, 0))))), message((1, "Red_Basecolor"), (2, message((4, vector(0.5, 0, 0)))))]
    base = message((1, f"{BASE}body.mesh"), (6, message((1, f"{BASE}rim_l.mesh"))))
    custom = message(
        (7, f"{BASE}skins\\rim_1.compatiblerim"), (8, f"{part}bumper.compatiblepart"), (8, f"{part}lip.compatiblepart"),
        (8, f"{part}engine.compatiblepart"), (10, f"{BASE}presets\\mech.mechanicalpreset"), (11, f"{BASE}presets\\blue.visualcarpreset"),
    )
    return {
        f"{thumbs}mech-aaa.texture": message((1, 512), (2, 512), (4, 3)),  # a plain leftover that must lose
        f"{thumbs}mech-aaa.texturemips": bytes(16),
        f"{thumbs}mech-blue.texture": info,
        f"{thumbs}mech-blue.texturemips": pixels,
        f"{BASE}{CAR}.actor": message((103, message((12, base), (13, custom)))),
        f"{BASE}body.mesh": mesh([("EXT_SKIN", skin, 0), ("EXT_TRIM", trim, 2), ("INT_WINDOWS", trim, 0)], bones),
        f"{BASE}rim_l.mesh": mesh([("EXT_RIM", trim, 0)]),
        f"{BASE}rim_r.mesh": mesh([("EXT_RIM", trim, 0)]),
        f"{BASE}bumper.mesh": mesh([("EXT_TRIM", trim, 0)]),
        skin: message((1, "UberVehicleMaterial"), *((4, row) for row in layers)),
        trim: colour_material(0.2, 0.2, 0.2),
        f"{BASE}presets\\blue.visualcarpreset": message(
            (8, message((1, skin.upper()), (2, message((1, vector(0, 0, 1)), (2, 0.5), (3, 0.25))))),
            (10, message((1, f"{part}lip.compatiblepart")))),
        f"{BASE}skins\\rim_1.compatiblerim": message((1, f"{BASE}a.rimmesh"), (2, 0.02), (4, f"{BASE}a.rimmesh")),
        f"{BASE}a.rimmesh": message((5, f"{BASE}rim_l.mesh"), (6, f"{BASE}rim_r.mesh"), (11, "Alloy")),
        f"{part}bumper.compatiblepart": message((1, f"{part}bumper.carpart"), (3, "BUMPER")),
        f"{part}bumper.carpart": message((2, "Race bumper"), (3, 2), (5, f"{BASE}bumper.mesh")),
        f"{part}lip.compatiblepart": message((1, f"{part}lip.carpart"), (2, 1), (3, "BUMPER"), (5, message((1, vector(0, -0.1, 0)), (3, vector(1, 1, 1))))),
        f"{part}lip.carpart": message((2, "Lip"), (3, 3), (5, f"{BASE}bumper.mesh")),
        f"{part}engine.compatiblepart": message((1, f"{part}engine.carpart")),
        f"{part}engine.carpart": message((2, "Bigger engine"), (3, 505)),
        "content\\sound\\ignored.bank": b"x" * 40,
    }


def read_png(data):
    """Width, height and RGB rows of a PNG that uses the "up" filter."""
    at, body, size = 8, b"", (0, 0)
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at : at + 8])
        chunk = data[at + 8 : at + 8 + length]
        assert zlib.crc32(kind + chunk) == struct.unpack(">I", data[at + 8 + length : at + 12 + length])[0]
        if kind == b"IHDR":
            size = struct.unpack(">II", chunk[:8])
        body += chunk if kind == b"IDAT" else b""
        at += length + 12
    raw, stride, rows = zlib.decompress(body), size[0] * 3, []
    above = bytes(stride)
    for y in range(size[1]):
        line = raw[y * (stride + 1) : (y + 1) * (stride + 1)]
        assert line[0] == 2
        above = bytes((a + b) & 255 for a, b in zip(line[1:], above))
        rows.append(above)
    return *size, rows


def read_mesh(data):
    assert data[:4] == b"ERM1"
    size = struct.unpack_from("<I", data, 4)[0]
    return json.loads(data[8 : 8 + size]), data[8 + size :]


class Pixels(unittest.TestCase):
    def test_bc7_single_colour_and_unused_block(self):
        self.assertEqual(set(cf.bc7_block(solid_bc7(254, 16, 128))), {(255, 16, 129, 255)})
        self.assertEqual(cf.bc7_block(bytes(16)), [(0, 0, 0, 0)] * 16)

    def test_bc7_two_halves(self):
        # Mode 1, shape 13: the upper half is subset 0 (black), the lower half subset 1 (white).
        bits, at = 0b10, 2
        bits |= 13 << at
        at += 6
        for _channel in range(3):
            for value in (0, 0, 63, 63):
                bits |= value << at
                at += 6
        bits |= 0b10 << at
        block = cf.bc7_block(bits.to_bytes(16, "little"))
        self.assertEqual(block[:8], [(0, 0, 0, 255)] * 8)
        self.assertEqual(block[8:], [(255, 255, 255, 255)] * 8)

    def test_bc1_gradient_and_hole(self):
        block = struct.pack("<HHI", 0xF800, 0x001F, 0b11_10_01_00)
        self.assertEqual(cf.bc1_block(block)[:4], [(255, 0, 0, 255), (0, 0, 255, 255), (170, 0, 85, 255), (85, 0, 170, 255)])
        self.assertEqual(cf.bc1_block(struct.pack("<HHI", 0, 0xFFFF, 3))[0], (0, 0, 0, 0))

    def test_tiles_crop_and_png(self):
        info, pixels = thumbnail()
        image = cf.Texture(info).decode(lambda at, n: pixels[at : at + n], crop=(252, 256, 8, 8))
        self.assertEqual([image.data[x * 4] for x in range(8)], [64] * 4 + [80] * 4)  # tiles 4 and 5
        width, height, rows = read_png(cf.png(image))
        self.assertEqual((width, height, rows[7][:3]), (8, 8, bytes((64, 255, 0))))

    def test_bad_textures_are_refused(self):
        with self.assertRaises(ValueError):
            cf.Texture(message((1, 64), (2, 64), (4, 99)))
        with self.assertRaises(ValueError):
            cf.Texture(message((1, 64), (2, 64), (4, 34))).decode(lambda at, n: b"")


class Mapping(unittest.TestCase):
    def test_names_and_exceptions(self):
        folders = ["ks_mazda_mx5_na", "ks_alfa_romeo_junior", "ks_lamborghini_huracan_st_evo2", "ks_honda_nsx_r"]
        found = cp.map_catalog(folders)
        self.assertEqual(found["mazda_mx5_na"], "ks_mazda_mx5_na")
        self.assertEqual(found["alfa_junior_veloce"], "ks_alfa_romeo_junior")
        self.assertEqual(found["lambo_huracan_gt3_evo2"], "ks_lamborghini_huracan_st_evo2")
        self.assertEqual(len(found), 3)

    def test_exceptions_are_catalogue_cars(self):
        self.assertLessEqual(set(cp.FOLDERS), {entry["id"] for entry in CAR_CATALOG})

    def test_cars_outside_the_catalogue(self):
        folders = {"ks_honda_nsx_r", "ks_mazda_rx7_fd"}
        self.assertEqual(cp.folder_for("custom:honda_nsx_r", {}, folders), "ks_honda_nsx_r")
        self.assertEqual(cp.folder_for("ks_mazda_rx7_fd", {}, folders), "ks_mazda_rx7_fd")
        for car in ("custom:", "custom:tesla", "..", "mazda_mx5_na"):
            self.assertIsNone(cp.folder_for(car, {}, folders))


class GameFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.dir = Path(cls.tmp.name)
        write_archive(cls.dir / cf.ARCHIVE, car_files())
        cls.archive = cf.Archive(cls.dir / cf.ARCHIVE, cls.dir / "index.json")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_archive_and_saved_list(self):
        self.assertNotIn("content\\sound\\ignored.bank", self.archive)
        path = f"{BASE}presets\\parts\\engine.carpart"
        again = cf.Archive(self.dir / cf.ARCHIVE, self.dir / "index.json")
        self.assertEqual(again.read(path.upper()), message((2, "Bigger engine"), (3, 505)))
        self.assertEqual(again.read(path, 8, 4), message((2, "Bigger engine"), (3, 505))[8:12])

    def test_thumbnail_of_the_car_as_sold(self):
        self.assertTrue(cp.find_thumbnail(self.archive, CAR).endswith("mech-blue.texture"))
        self.assertIsNone(cp.find_thumbnail(self.archive, "ks_nothing"))

    def test_scene(self):
        scene = cm.build_scene(self.archive, CAR)
        parts = {p["label"]: p for p in scene["parts"]}
        self.assertEqual(parts["Race bumper"]["hides"], ["BUMPER"])
        self.assertEqual(parts["Race bumper"]["items"][0]["at"][12:15], [0, 0.5, 2])
        self.assertEqual(parts["Lip"]["hides"], [])
        self.assertAlmostEqual(parts["Lip"]["items"][0]["at"][13], 0.4)
        self.assertEqual(parts["Bigger engine"]["items"], [])
        self.assertEqual(scene["fitted"], [parts["Lip"]["key"]])
        self.assertEqual(scene["paints"][f"{BASE}materials\\ext_skin.material"], {"rgb": [0, 0, 1], "metal": 0.5, "rough": 0.25})
        wheels = scene["rims"][0]["items"]
        self.assertEqual([round(w["at"][12], 2) for w in wheels], [1.02, -1.02, 1.0, -1.0])
        self.assertNotEqual(wheels[0]["mesh"], wheels[1]["mesh"])

    def test_mesh_split_by_what_parts_replace(self):
        scene = cm.build_scene(self.archive, CAR)
        body = scene["meshes"][scene["items"][0]["mesh"]]
        head, data = read_mesh(cm.build_mesh(self.archive, body, scene["replaced"]))
        self.assertEqual([g["under"] for g in head["groups"]], [[], ["BUMPER"]])  # and no inner windows
        self.assertEqual(head["indices"], 6)
        self.assertEqual(len(data), head["vertices"] * 16 + head["indices"] * 2)
        x, y, _z = struct.unpack_from("<3h", data, 16)
        self.assertAlmostEqual(x * head["scale"] + head["centre"][0], 1.0, places=3)
        self.assertAlmostEqual(y * head["scale"] + head["centre"][1], 0.0, places=3)
        self.assertEqual(data[12:16], bytes((188, 0, 0, 255)))  # the red paint layer, all of it changeable
        self.assertEqual(head["groups"][0]["base"], [0.5, 0, 0])

    def test_turned_part(self):
        at = cm.transform(cf.Message(message((1, vector(1, 2, 3)), (2, vector(90, 0, 0)), (3, vector(1, 1, 1)))))
        self.assertEqual([round(v, 6) for v in at], [1, 0, 0, 0, 0, 0, 1, 0, 0, -1, 0, 0, 1, 2, 3, 1])

    def test_saved_look(self):
        skin = message((1, f"{BASE}materials\\EXT_SKIN.material"), (2, message((1, vector(0, 1, 0)), (3, 0.6))))
        visual = message((3, message((1, "EXT SKIN"), (2, skin))))
        car = message((1, f"{BASE}x"), (10, visual), (20, message((1, f"{BASE}skins\\RIM_1.compatiblerim"))),
                      (30, message((1, f"{BASE}presets\\parts\\Lip.compatiblepart"))))
        look = cm.saved_look(self.archive, message((2, car)))
        self.assertEqual(look["paints"], {f"{BASE}materials\\ext_skin.material": {"rgb": [0, 1, 0], "metal": 0.0, "rough": 0.6}})
        self.assertEqual(look["rim"], f"{BASE}skins\\rim_1.compatiblerim")
        self.assertEqual(look["parts"], [f"{BASE}presets\\parts\\lip.compatiblepart"])

    def test_endpoints(self):
        async def run():
            pictures = cp.CarPictures(self.dir / "cache", self.dir / cf.ARCHIVE)
            pictures._saved_cars = dict
            get = HttpRequest("GET", "/", {}, {}, b"")
            for _ in range(200):
                _, listed = await pictures._api_list(get, {})
                if not listed["working"]:
                    break
                await asyncio.sleep(0.1)
            self.assertEqual((listed["found"], listed["folders"]), (True, [CAR]))
            status, reply = await pictures._api_picture(get, {"car": CAR})
            self.assertEqual((status, type(reply)), (200, BinaryReply))
            self.assertEqual(read_png(reply.data)[:2], cp.CROP[2:])
            self.assertEqual((await pictures._api_picture(get, {"car": "mazda_mx5_na"}))[0], 404)
            status, scene = await pictures._api_model(get, {"car": CAR})
            self.assertEqual((status, len(scene["parts"]), scene["saved"]), (200, 3, None))
            status, reply = await pictures._api_mesh(get, {"car": CAR, "number": "0"})
            self.assertEqual((status, reply.data[:4]), (200, b"ERM1"))
            for car, n in (("..", "0"), (CAR, "99"), (CAR, "x"), ("ks_nothing", "0")):
                self.assertEqual((await pictures._api_mesh(get, {"car": car, "number": n}))[0], 404)
            await asyncio.gather(*pictures._jobs.values())

        asyncio.run(run())

    def test_without_the_game(self):
        async def run():
            pictures = cp.CarPictures(self.dir / "none", self.dir / "missing.kspkg")
            self.assertEqual((await pictures._api_list(None, {}))[1], {"found": False, "working": False, "cars": {}})
            self.assertEqual((await pictures._api_picture(None, {"car": "mazda_mx5_na"}))[0], 404)
            self.assertEqual((await pictures._api_model(None, {"car": "mazda_mx5_na"}))[0], 404)
            self.assertFalse((self.dir / "none").exists())

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
