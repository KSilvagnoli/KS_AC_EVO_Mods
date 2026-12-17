"""
Makes the cargo objects: one package with a part for every load on the courier board, to fit
in the game's own car menu. What they look like is in tools/cargo_objects.py. An
object has a kind, a place on the car and a mesh (Item), so other things than cargo can join. Background and
what is proven: research/cargo_visible.md.

    python tools/make_cargo.py "<game>/content.kspkg" "<Saved Games>/ACE/mods" <output folder>
    python tools/make_cargo.py ... <output folder> --obj drum_kit drums.obj

It only reads the game's archive and the tables of the packages in your mods folder. It
writes to the output folder and refuses one inside the game, Saved Games or this project.
The package fits the game version and the mods it was made with: after a game update, or
after adding or removing another .kspkg, make it again.
Output:
    EifelRP_Cargo_TEST.kspkg   the package. It replaces the first test box, which had this name.
    files/                     the same files, loose, to look at (do not install these)

The objects sit on a car of our own (tools/own_car.py), so no file of the game is replaced. The
package holds copies of that car's small files and recoloured copies of a Kunos material, read from your own game. Keep them on this PC: don't commit or share them.

--obj: your own model for an object, in centimetres (Maya's default), Y up, front to +Z. It is
centered by itself and gets the first color of the object it replaces.

--bones: every mesh brings a bone an animation can move, which is how cargo shows without a car
swap (research/cargo_without_swap.md; it worked in the game). "each" (the default) is one bone
per object, "shared" one for all, "none" leaves them out. Nothing moves the bones yet, so the
objects stay where they are.

--together: one part with all objects in one mesh, instead of a part for each. Not tried in the game.
"""

import argparse
import math
from pathlib import Path
import struct
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ace_files import ENTRY, TABLE_SIZE, entries, unmask  # noqa: E402
import cargo_objects as objects  # noqa: E402
import cargo_shapes as shapes  # noqa: E402
import own_car  # noqa: E402
from backend.cargo import car_space, cargo_spec, plan_cargo  # noqa: E402
from backend import cargo_layout  # noqa: E402
from backend.cargo_items import LOADS, SIZES  # noqa: E402
from backend.visible_cargo import CARS as CAR_IDS, PACKAGE  # noqa: E402


class Item(NamedTuple):
    """One object in the package: what it is, where it goes and which mesh it has."""
    key: str  # its function in cargo_objects.py, and its file name
    name: str  # in the game's menu, after the kind
    kind: str  # "cargo"; the menu shows "Cargo: <name>" and the files are called eifelrp_cargo_<key>
    place: str  # a name in Car.places; a car without that place doesn't get the object


class Place(NamedTuple):
    """A spot objects stand on, as seen from the bone they hang on."""
    bone: str  # COCKPIT_HR sits at the car's origin, so there `at` is in car space
    at: tuple  # metres
    tilt: float  # how far the front is tipped up, degrees
    wide: float = math.inf  # a wider object stands a quarter turn, its front to the car's left


class Pose(NamedTuple):
    """Where one object ends up: turn it by `tilt` around its origin, then move it to `at`."""
    bone: str
    at: tuple
    tilt: float


class Car(NamedTuple):
    """Where the objects go in one car. Measure with tools/cargo_fit.py."""
    folder: str  # our own car's, in content\\cars
    source: str  # the Kunos car it is a copy of
    title: str  # in the game's menus
    places: dict  # name: Place. "seat": where the cushion meets the backrest, middle of the passenger seat
    material: str  # a plain interior material of this car, recoloured for ours
    meshes: tuple  # what an object may bump into, the first two are drawn in the pictures
    soft: tuple  # materials of the seat padding
    soft_width: float  # how wide the padding is
    space: dict  # its places in the app, to plan the loads the same way
    only: frozenset = frozenset()  # make just these objects; empty: all
    together: bool = False  # all objects on the same bone of the car in one part

    @property
    def root(self):
        return f"content\\cars\\{self.folder}\\"

    @property
    def actor(self):
        return f"{self.root}{self.folder}.actor"


MX5 = "content\\cars\\ks_mazda_mx5_na\\"
CARS = {
    "mazda_mx5_na": Car(
        folder=cargo_layout.FOLDERS["mazda_mx5_na"],
        source="ks_mazda_mx5_na",
        title=cargo_layout.MENU_NAMES["mazda_mx5_na"],
        places={"seat": Place("COCKPIT_HR", (-0.36, 0.285, -0.385), 14.0, 0.39)},
        material=MX5 + "materials\\parts\\recaro_seat\\seat_recaro_rubber.material",
        meshes=(MX5 + "meshes\\mazda_mx5_na_interior.mesh", MX5 + "meshes\\mazda_mx5_na_exterior.mesh",
                MX5 + "meshes\\parts\\recaro_seat\\mazda_mx5_na_int_seats_recaro.mesh",
                MX5 + "meshes\\parts\\rollcage\\mazda_mx5_na_ext_rollcage.mesh"),
        soft=("INT_OCC_LEATHER", "INT_STITCHING", "INT_BELT", "SEAT_RECARO"),
        soft_width=0.48,
        space=car_space("mazda_mx5_na"),
    ),
}
assert set(CARS) == set(CAR_IDS)
VARIANTS = {item.key: item for row in LOADS.values() for item in row if item}
SPECS = {item.key: cargo_spec({"cargo": title, "cargo_size": size})  # what the app plans with
         for title, row in LOADS.items() for size, item in zip(SIZES, row) if item}
EXTRAS: list[Item] = []  # things that are no load, with a place of their own
LANGUAGES = ("en", "de", "es", "fr", "it", "cn")
BONE_ROOT, BONE = "EIFELRP_CARGO_ROOT", "EIFELRP_CARGO"
RECORDS = (32, 64, 96, 16, 128, 48, *range(1, 100))


# ---- protobuf, just enough ------------------------------------------------------------

def varint(value: int) -> bytes:
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def read_varint(data: bytes, at: int):
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, at
        shift += 7


def number(field: int, value: int) -> bytes:
    return varint(field << 3) + varint(value)


def blob(field: int, data) -> bytes:
    data = data.encode() if isinstance(data, str) else data
    return varint(field << 3 | 2) + varint(len(data)) + data


def floats(field: int, values) -> bytes:
    return blob(field, struct.pack(f"<{len(values)}f", *values))


def xyz(values) -> bytes:
    return b"".join(varint(i << 3 | 5) + struct.pack("<f", v) for i, v in enumerate(values, 1))


def fields(data: bytes):
    """(field number, wire type, value, start, end) for each field of one message."""
    at = 0
    while at < len(data):
        start = at
        key, at = read_varint(data, at)
        wire = key & 7
        if wire == 0:
            value, at = read_varint(data, at)
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            value, at = data[at : at + size], at + size
        elif wire == 2:
            size, at = read_varint(data, at)
            value, at = data[at : at + size], at + size
        else:
            raise ValueError(f"unexpected wire type {wire}")
        if at > len(data):
            raise ValueError("message is cut short")
        yield key >> 3, wire, value, start, at


def only(data: bytes, field: int) -> bytes:
    found = [value for number_, wire, value, *_ in fields(data) if number_ == field and wire == 2]
    if len(found) != 1:
        raise ValueError(f"expected one field {field}, found {len(found)}")
    return found[0]


def replace(data: bytes, field: int, new: bytes) -> bytes:
    """The message with its one `field` swapped, every other byte untouched."""
    only(data, field)
    start, end = next((s, e) for f, _, _, s, e in fields(data) if f == field)
    return data[:start] + blob(field, new) + data[end:]


# ---- the car's own parts list ---------------------------------------------------------

def part_list(actor: bytes) -> list[str]:
    """ActorData.car (103) > customization (13) > compatible_parts (8)."""
    customization = only(only(actor, 103), 13)
    return [v.decode() for f, w, v, *_ in fields(customization) if f == 8 and w == 2]


def add_part(actor: bytes, path: str) -> bytes:
    car = only(actor, 103)
    customization = only(car, 13)
    end = max(e for f, _, _, _, e in fields(customization) if f == 8)
    customization = customization[:end] + blob(8, path) + customization[end:]
    return replace(actor, 103, replace(car, 13, customization))


# ---- our own files --------------------------------------------------------------------

def items(car: Car) -> list[Item]:
    """What this car gets: each load in the place the app plans for it, if we know that place.
    A load that doesn't fit the car, or is spread over two places, gets no object yet."""
    out = []
    for one in VARIANTS.values():
        plan = plan_cargo(car.space, SPECS[one.key]) or []
        if len(plan) == 1:
            out.append(Item(one.key, one.name, "cargo", plan[0]["zone"]))
    return [item for item in out + EXTRAS if item.place in car.places and (not car.only or item.key in car.only)]


def parts(car: Car) -> list[tuple[Item, list[Item]]]:
    """The parts of this car, each with the objects in its mesh."""
    if not car.together:
        return [(item, [item]) for item in items(car)]
    groups: dict[str, list[Item]] = {}
    for item in items(car):
        groups.setdefault(car.places[item.place].bone, []).append(item)
    return [(Item(f"all_{bone.lower()}", "All Objects", "cargo", held[0].place), held) for bone, held in groups.items()]


def paths(car: Car, item: Item) -> dict[str, str]:
    name = f"eifelrp_{item.kind}_{item.key}"
    part = f"{car.root}presets\\parts\\{name}"
    return {"carpart": part + ".carpart", "compatible": part + ".compatiblepart",
            "mesh": f"{car.root}meshes\\parts\\eifelrp\\{name}.mesh"}


def material_path(car: Car, color: str) -> str:
    return f"{car.root}materials\\parts\\eifelrp\\eifelrp_{color}.material"


def names_paths(car: Car) -> list[str]:
    """The game reads <language>.cars.loc from each car's own folder too; Kunos ships none there."""
    return [f"{car.root}uiresources\\localization\\{language}.cars.loc" for language in LANGUAGES]


def description(item: Item) -> str:
    """What the game looks the name up with. Also readable if it finds no name."""
    return f"{item.kind.title()} {item.name}"


def menu_name(item: Item) -> str:
    return f"{item.kind.title()}: {item.name}"


def lookup(text: str) -> str:
    """The game's own rule for turning a description into a key (components.js, getLocId)."""
    out = ""
    for letter in text.lower():
        if letter.isalnum() and letter.isascii():
            out += letter
        elif not out.endswith("_"):
            out += "_"
    return out


def names_file(car: Car) -> bytes:
    return "".join(f"{lookup(description(item))}={menu_name(item)}\r\n" for item, _ in parts(car)).encode("utf-8")


def carpart(item: Item, mesh_path: str) -> bytes:
    return (blob(2, description(item))
            + number(3, 303)  # CarPartType_Interior_Storage
            + number(4, 1)
            + blob(5, mesh_path)
            + blob(14, description(item))
            + blob(53, b"")  # no_specialization: changes nothing in the physics
            + blob(105, "EifelRP"))


def compatible_part(carpart_path: str, bone: str) -> bytes:
    stance = blob(1, b"") + blob(2, b"")
    return (blob(1, carpart_path)
            + number(2, 1)  # additive: nothing is taken off the car
            + blob(3, bone)
            + blob(5, blob(1, b"") + blob(2, b"") + blob(3, xyz((1.0, 1.0, 1.0))))
            + blob(6, stance + b"".join(blob(wheel, stance) for wheel in (3, 4, 5, 6)) + blob(7, b"")))


def material(base: bytes, color: str) -> bytes:
    """The user's own copy of a plain Kunos interior material, recoloured."""
    *rgb, rough, metal = shapes.COLORS[color]
    plain = {"Base_HasAmbientOcclusionMap": 0.0, "Base_Roughness": rough, "Red_Roughness": rough,
             "Base_Metalness": metal, "Red_Metalness": metal, "Base_ClearCoat": 0.0, "Red_ClearCoat": 0.0}
    out = []
    coloured = 0
    for field, _, value, start, end in fields(base):
        raw = base[start:end]
        if field == 4:
            key = only(value, 1).decode()
            if key in ("Base_Basecolor", "Red_Basecolor"):
                raw = blob(4, blob(1, key) + blob(2, blob(4, xyz(rgb))))
                coloured += 1
            elif key in plain:
                raw = blob(4, blob(1, key) + blob(2, varint(1 << 3 | 5) + struct.pack("<f", plain[key])))
        out.append(raw)
    if coloured != 2:
        raise ValueError("the Kunos material no longer looks as expected; look at it again")
    return b"".join(out)


def obj_solids(path: Path, scale: float, color: str):
    points, faces = [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        word, *rest = line.split() or [""]
        if word == "v":
            points.append(tuple(float(x) * scale for x in rest[:3]))
        elif word == "f":
            corners = [int(item.split("/")[0]) for item in rest]
            faces.append([points[i - 1 if i > 0 else i] for i in corners])
    if not faces:
        raise ValueError(f"{path} holds no faces")
    return [shapes.Solid(color, faces, [])]


def pose(one: shapes.Shape, place: Place) -> Pose:
    """Puts the object's lower back edge on the spot, tipped back to rest against the backrest."""
    tilt = place.tilt + one.lean
    back = shapes.bounds(one.solids)[2][0]
    up, forward = math.sin(math.radians(tilt)) * -back, math.cos(math.radians(tilt)) * -back
    x, y, z = place.at
    return Pose(place.bone, (x, y + up, z + forward), tilt)


def posed(one: shapes.Shape, where: Pose):
    """The object's solids there, as seen from the bone."""
    return shapes.move(shapes.turn(one.solids, "x", -where.tilt), *where.at)


def placed(one: shapes.Shape, place: Place):
    one = turned(one, place)
    return posed(one, pose(one, place))


def turned(one: shapes.Shape, place: Place) -> shapes.Shape:
    (x0, x1), _, (z0, z1) = shapes.bounds(one.solids)
    if x1 - x0 <= place.wide or z1 - z0 >= x1 - x0:
        return one
    return one._replace(pieces=[shapes.turn(piece, "y", 90) for piece in one.pieces])


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def mesh(groups: list, car: Car) -> bytes:
    """One level of detail, flat shaded, one batch per color. Same fields as a Kunos part mesh.
    `groups`: (bone name, solids). Each group follows its own bone, which rests at the car's origin; "" is no bone.
    A tuple of up to four names: it follows them all, each for an equal share."""
    position, normal, tangent, texture, indices, batches, owner, weights = [], [], [], [], [], [], [], []
    groups = [((bone,) if isinstance(bone, str) else bone, solids) for bone, solids in groups]
    bones = [BONE_ROOT] + list(dict.fromkeys(bone for names, _ in groups for bone in names)) if groups[0][0][0] else []
    follow = {names: [*(float(bones.index(bone)) for bone in names), *[0.0] * (4 - len(names))] for names, _ in groups} if bones else {}
    share = {names: [*[1 / len(names)] * len(names), *[0.0] * (4 - len(names))] for names in follow}
    for color in sorted({solid.color for _, solids in groups for solid in solids if solid.faces}):
        first = len(indices)
        for bone, face in ((b, f) for b, solids in groups for solid in solids if solid.color == color for f in solid.faces):
            n = shapes.normal(face)
            edge = max((sub(q, p) for p, q in zip(face, face[1:] + face[:1])), key=lambda e: dot(e, e))
            size = math.sqrt(dot(edge, edge))
            if not any(n) or size < 1e-9:
                continue
            t = tuple(v / size for v in edge)
            up = (n[1] * t[2] - n[2] * t[1], n[2] * t[0] - n[0] * t[2], n[0] * t[1] - n[1] * t[0])
            start = len(position) // 3
            for corner in face:
                off = sub(corner, face[0])
                if bones:
                    owner += follow[bone]
                    weights += share[bone]
                position += corner
                normal += n
                # Kunos: cross(normal, tangent) * w points the way v grows, and v runs down
                tangent += (*t, -1.0)
                texture += (dot(off, t) / 0.3, -dot(off, up) / 0.3)
            for i in range(1, len(face) - 1):
                indices += (start, start + i, start + i + 1)
        batches.append(blob(4, blob(1, f"EIFELRP_{color.upper()}") + (number(2, first) if first else b"")
                            + number(3, len(indices) - first) + blob(4, material_path(car, color))))
    count = len(position) // 3
    low = [min(position[i::3]) for i in range(3)]
    high = [max(position[i::3]) for i in range(3)]
    empty = [0.0] * (count * 2)
    rest = b"".join(varint(field << 3 | 5) + struct.pack("<f", 1.0) for field in (1, 6, 11, 16))  # a 4x4 unit matrix
    lod = (number(1, 1)  # casts shadows
           + b"".join(batches)
           + floats(5, position) + floats(6, normal) + floats(7, texture) + floats(8, tangent)
           + (floats(9, weights) + floats(10, owner) if bones else b"")  # weight, then bone number
           + blob(11, b"".join(varint(i) for i in indices))
           + b"".join(blob(12, blob(1, name) + (blob(2, BONE_ROOT) if i else b"") + blob(3, rest)) for i, name in enumerate(bones))
           + floats(13, [0.0] * (count * 4)) + floats(14, empty) + floats(15, empty) + floats(16, empty)
           + blob(17, xyz(low)) + blob(18, xyz(high)))
    return (number(2, 1) + number(3, 1) + blob(5, lod) + blob(6, xyz(low)) + blob(7, xyz(high))
            + blob(16, varint(4)))


def bone_name(item: Item, bones: str) -> str:
    return {"none": "", "shared": BONE}.get(bones, f"{BONE}_{item.key.upper()}")


def our_files(car: Car, kunos: dict[str, bytes], own: dict[str, list], bones: str = "each") -> dict[str, bytes]:
    """Every file of the package for one car. `own`: the player's models, by object. `bones`: "each", "shared" or "none"."""
    actor, files, colors = kunos[car.actor], {}, set()
    for part, held in parts(car):
        at = paths(car, part)
        if at["compatible"] in part_list(actor):
            raise ValueError("this actor already has our objects")
        groups = []
        for item in held:
            one = objects.shape(item.key)
            if item.key in own:
                one = objects.centered(one._replace(pieces=[own[item.key]]))
            else:
                one = one._replace(pieces=[shapes.seen(one.solids)])
            groups.append((bone_name(item, bones), placed(one, car.places[item.place])))
        colors |= {solid.color for _, solids in groups for solid in solids if solid.faces}
        actor = add_part(actor, at["compatible"])
        files |= {at["carpart"]: carpart(part, at["mesh"]), at["mesh"]: mesh(groups, car),
                  at["compatible"]: compatible_part(at["carpart"], car.places[part.place].bone)}
    files |= {material_path(car, color): material(kunos[car.material], color) for color in sorted(colors)}
    files |= {path: names_file(car) for path in names_paths(car)}
    return {car.actor: actor, **files}


# ---- the package ----------------------------------------------------------------------

def path_hash(path: str) -> int:
    value = 0xCBF29CE484222325
    for byte in path.lower().encode("utf-16-le"):
        value = (value ^ byte) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return value


def is_actor(path: str) -> bool:
    return path.lower().endswith(".actor")


def storage(path: str) -> int:
    """0x100: masked, like nearly all of the game's files. 0: as it is. The game reads the pixels of a picture straight
    into the graphics card, and it crashes when they are masked."""
    return 0 if path.lower().endswith(".texturemips") else 0x100


def table_rows(files: dict[str, bytes], records: int, known: set[int] = frozenset()):
    """(hash, path, flags, data path) sorted by hash. `records` entries stand for each actor.
    `known`: hashes the game has already, so only folders that are new get an entry."""
    rows = [(path_hash(path), path.lower(), storage(path), path) for path in files]
    for car, actor in enumerate(path for path in files if is_actor(path)):
        for i in range(1, records):
            rows.append((path_hash(actor), f"eifelrp_cargo\\dup\\{car}\\{i}", 0x100, actor))
    folders = set()
    for _, path, *_ in list(rows):
        while "\\" in path:
            path = path.rsplit("\\", 1)[0]
            folders.add(path)
    rows += [(path_hash(folder), folder, 1, None) for folder in folders if path_hash(folder) not in known]
    return sorted(rows)


def package(files: dict[str, bytes], records: int, known: set[int] = frozenset()) -> bytes:
    body, places = bytearray(), {}
    for path, data in files.items():
        places[path] = (len(data), len(body))
        body += unmask(data) if storage(path) else data
    body += bytes(0x100000 - len(body) % 0x100000)
    table = bytearray()
    for value, name, flags, source in table_rows(files, records, known):
        raw = name.encode("ascii")
        table += struct.pack("<228sHHQqq", raw, flags, len(raw), value, *places.get(source, (0, 0)))
    return bytes(body) + unmask(bytes(table) + bytes(TABLE_SIZE - len(table)))


def table_hashes(archive: Path) -> list[int]:
    """The hash column of an archive's table, in file order."""
    hashes = []
    with open(archive, "rb") as f:
        f.seek(-TABLE_SIZE, 2)
        for _ in range(TABLE_SIZE // 0x10000):
            block = unmask(f.read(0x10000))
            for at in range(0, len(block), ENTRY):
                value = struct.unpack_from("<Q", block, at + 0xE8)[0]
                if not value:
                    return hashes
                hashes.append(value)
    return hashes


# ---- which copy of a file does the game pick? -----------------------------------------
# The game puts every package's table in one list, sorts it by hash with the C++ library's
# std::sort, and uses the first match (described by the ACEUIAppLoader project). That sort
# does not keep equal items in order, so a changed copy of a Kunos file may lose to the
# original. The same sort is replayed here, to pick a number of records that wins.

def msvc_sort(items: list) -> None:
    """Microsoft's std::sort on (hash, owner) pairs, comparing the hash only. In place."""

    def med3(a, b, c):
        if items[b][0] < items[a][0]:
            items[a], items[b] = items[b], items[a]
        if items[c][0] < items[b][0]:
            items[b], items[c] = items[c], items[b]
            if items[b][0] < items[a][0]:
                items[a], items[b] = items[b], items[a]

    def partition(first, last):
        middle, end = first + (last - first >> 1), last - 1
        if end - first > 40:
            step = end - first + 1 >> 3
            med3(first, first + step, first + 2 * step)
            med3(middle - step, middle, middle + step)
            med3(end - 2 * step, end - step, end)
            med3(first + step, middle, end - step)
        else:
            med3(first, middle, end)
        low, high = middle, middle + 1
        pivot = items[middle][0]
        while first < low and items[low - 1][0] == pivot:
            low -= 1
        while high < last and items[high][0] == pivot:
            high += 1
        right, left = high, low
        while True:
            while right < last:
                value = items[right][0]
                if value < pivot:
                    break
                if value == pivot:
                    if high != right:
                        items[high], items[right] = items[right], items[high]
                    high += 1
                right += 1
            while first < left:
                value = items[left - 1][0]
                if value > pivot:
                    break
                if value == pivot:
                    low -= 1
                    if low != left - 1:
                        items[low], items[left - 1] = items[left - 1], items[low]
                left -= 1
            if left == first and right == last:
                return low, high
            if left == first:
                if high != right:
                    items[low], items[high] = items[high], items[low]
                high += 1
                items[low], items[right] = items[right], items[low]
                low += 1
                right += 1
            elif right == last:
                left -= 1
                low -= 1
                if left != low:
                    items[left], items[low] = items[low], items[left]
                high -= 1
                items[low], items[high] = items[high], items[low]
            else:
                left -= 1
                items[right], items[left] = items[left], items[right]
                right += 1

    work = [(0, len(items), len(items))]
    while work:
        first, last, ideal = work.pop()
        while True:
            if last - first <= 32:
                items[first:last] = sorted(items[first:last], key=lambda item: item[0])  # insertion sort: stable
                break
            if ideal <= 0:
                raise RuntimeError("the sort would fall back to heap sort, which is not replayed here")
            low, high = partition(first, last)
            ideal = (ideal >> 1) + (ideal >> 2)
            if low - first < last - high:
                work.append((first, low, ideal))
                first = high
            else:
                work.append((high, last, ideal))
                last = low


def winners(base: list[int], packages: list[tuple[str, list[int]]]) -> dict[int, str]:
    """For each hash that more than one package holds: the package whose copy is used."""
    owners: dict[int, set] = {}
    listing = [(value, "content.kspkg") for value in base]
    for name, hashes in packages:
        listing += [(value, name) for value in hashes]
        msvc_sort(listing)
    first = {}
    for value, name in listing:
        owners.setdefault(value, set()).add(name)
        first.setdefault(value, name)
    return {value: first[value] for value, names in owners.items() if len(names) > 1}


def choose_records(base: list[int], files: dict[str, bytes], mods: Path):
    """How many records to give each actor so it wins, and no other mod's file stops winning."""
    others, folders = [], set()
    for path in mods.glob("*.kspkg"):
        if path.name.upper() != PACKAGE.upper():
            others.append((path.name, table_hashes(path)))
            folders |= {path_hash(name) for name, flags, *_ in entries(path) if flags & 1}
    others.sort(key=lambda package_: package_[0].upper())  # Windows lists them by name
    before = {value: name for value, name in winners(base, others).items() if value not in folders}
    known = set(base)
    actors = [path_hash(path) for path in files if is_actor(path) and path_hash(path) in known]
    for records in RECORDS if actors else range(1, 100):  # on a car of our own nothing has to win
        ours = [row[0] for row in table_rows(files, records, known)]
        after = winners(base, sorted(others + [(PACKAGE, ours)], key=lambda p: p[0].upper()))
        if all(after[actor] == PACKAGE for actor in actors) and all(after[value] == name for value, name in before.items()):
            return records, [name for name in before.values() if name != "content.kspkg"]
    raise RuntimeError("no record count wins with the mods you have installed")


# ---- reading it all back --------------------------------------------------------------

def check(archive: Path, files: dict[str, bytes], kunos: dict[str, bytes], cars=None) -> list[str]:
    """Read the finished package from disk and make sure it says what we meant."""
    raw = archive.read_bytes()
    got, report = {}, []
    for path, flags, size, offset in entries(archive):
        if flags == 0x100:
            got[path] = unmask(raw[offset : offset + size])
    hashes = table_hashes(archive)
    assert hashes == sorted(hashes), "table is not sorted"
    for path, data in files.items():
        assert got[path.lower()] == data, f"{path} did not survive"
    actors = [data for path, data in files.items() if is_actor(path)]
    for path, data in got.items():
        assert "\\dup\\" not in path or data == actors[int(path.split("\\")[2])], f"{path} is not the actor"

    for car in (cars or CARS).values():
        ours = [paths(car, item)["compatible"] for item, _ in parts(car)]
        old, new = kunos[car.actor], got[car.actor.lower()]
        assert part_list(new) == part_list(old) + ours, "parts list is wrong"
        customization = only(only(new, 103), 13)
        for path in ours:
            customization = customization.replace(blob(8, path), b"", 1)
        assert replace(new, 103, replace(only(new, 103), 13, customization)) == old, "something else in the actor changed"
        names = dict(line.split("=", 1) for line in got[names_paths(car)[0].lower()].decode("utf-8").splitlines())
        corners = triangles = 0
        for item, _ in parts(car):
            at = paths(car, item)
            fitted, part = got[at["compatible"].lower()], got[at["carpart"].lower()]
            assert only(fitted, 1).decode() == at["carpart"] and only(fitted, 3).decode() == car.places[item.place].bone
            assert only(part, 5).decode() == at["mesh"]
            assert names[lookup(only(part, 2).decode())] == menu_name(item), f"{item.key} has no name in the menu"
            c, t = check_mesh(got[at["mesh"].lower()], got)
            corners, triangles = corners + c, triangles + t
        report += [f"{car.folder}: {len(items(car))} objects in {len(ours)} part(s), {corners:,} vertices, {triangles:,} triangles",
                   f"{car.folder}: {len(part_list(old))} parts in the actor before, {len(part_list(new))} now, every other byte the same"]
    return report


def check_mesh(data: bytes, got: dict[str, bytes]) -> tuple[int, int]:
    lod = only(data, 5)
    position = only(lod, 5)
    points = struct.unpack(f"<{len(position) // 4}f", position)
    assert all(math.isfinite(v) for v in points)
    count = len(points) // 3
    for field, width in ((6, 3), (7, 2), (8, 4), (13, 4), (14, 2), (15, 2), (16, 2)):
        assert len(only(lod, field)) == count * width * 4, f"mesh field {field} has the wrong length"
    names = [only(v, 1).decode() for f, _, v, *_ in fields(lod) if f == 12]
    if names:
        assert names[0] == BONE_ROOT and all(name.startswith(BONE) for name in names[1:]), "the mesh has other bones than ours"
        rows = set(zip(struct.iter_unpack("<4f", only(lod, 9)), struct.iter_unpack("<4f", only(lod, 10)), strict=True))
        for weight, follow in rows:
            used = sum(1 for w in weight if w)
            assert weight == (1 / used,) * used + (0.0,) * (4 - used), "a corner isn't shared equally by its bones"
            assert len(set(follow[:used])) == used and not any(follow[used:]), "corners follow the wrong bone"
        assert {bone for weight, follow in rows for w, bone in zip(weight, follow) if w} == set(range(1, len(names))), "a bone moves nothing"
    indices, at = [], 0
    packed = only(lod, 11)
    while at < len(packed):
        value, at = read_varint(packed, at)
        indices.append(value)
    assert len(indices) % 3 == 0 and max(indices) < count
    expected = 0
    for batch in (v for f, _, v, *_ in fields(lod) if f == 4):
        numbers = {f: v for f, w, v, *_ in fields(batch) if w == 0}
        assert numbers.get(2, 0) == expected and numbers[3] % 3 == 0 and numbers[3] > 0
        expected += numbers[3]
        # a mesh that names a material the game can't find may crash it
        assert only(batch, 4).decode().lower() in got, "a material is missing from the package"
    assert expected == len(indices)
    return count, len(indices) // 3


def own_base(archive: Path, car: Car) -> tuple[dict[str, bytes], dict[str, bytes], dict[str, bytes], list[str]]:
    """(what our_files needs, our car's files without any cargo, what those came from, what was checked)"""
    files, came_from = own_car.make(archive, car.source, car.folder, car.title)
    report = own_car.check(files, came_from, car.source, car.folder, set(table_hashes(archive)))
    return {**read_from_game(archive, {car.material}), car.actor: files[car.actor]}, files, came_from, report


def joined(base: dict[str, bytes], ours: dict[str, bytes]) -> dict[str, bytes]:
    """Our car with the cargo. Both have lines for the menu."""
    return {**base, **{path: base.get(path, b"") + data if path.endswith(".loc") else data for path, data in ours.items()}}


def forbidden(out: Path, archive: Path, mods: Path) -> bool:
    out = out.resolve()
    parts = [part.lower() for part in out.parts]
    inside = any(out.is_relative_to(p.resolve()) for p in (archive.parent, mods))
    in_repo = out.is_relative_to(Path(__file__).resolve().parent.parent)
    return inside or in_repo or "saved games" in parts or "steamapps" in parts


def read_from_game(archive: Path, wanted: set[str]) -> dict[str, bytes]:
    found = {}
    names = {name.lower(): name for name in wanted}
    with open(archive, "rb") as f:
        for path, flags, size, offset in entries(archive):
            name = names.get(path.lower())
            if name:
                f.seek(offset)
                data = f.read(size)
                found[name] = unmask(data) if flags & 0x100 else data
    if set(found) != wanted:
        raise FileNotFoundError(f"not in the archive: {', '.join(wanted - set(found))}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="content.kspkg in the game folder (only read)")
    parser.add_argument("mods", type=Path, help="your mods folder in Saved Games (only read)")
    parser.add_argument("out", type=Path, help="where to write, outside the game, Saved Games and this project")
    parser.add_argument("--obj", nargs=2, action="append", default=[], metavar=("OBJECT", "FILE"), help="your own model for one object")
    parser.add_argument("--scale", type=float, default=0.01, help="OBJ units to metres (default 0.01, for centimetres)")
    parser.add_argument("--only", nargs="+", default=[], metavar="OBJECT", help="make just these, to keep the game's list short")
    parser.add_argument("--bones", choices=("each", "shared", "none"), default="each", help="the bones an animation can move")
    parser.add_argument("--together", action="store_true", help="one part with all objects, instead of one part each")
    args = parser.parse_args()
    if not args.mods.is_dir():
        print(f"No such mods folder: {args.mods}")
        return 1
    if forbidden(args.out, args.archive, args.mods):
        print("Choose an output folder outside the game, Saved Games and this project.")
        return 1

    own = {}
    for key, path in args.obj:
        if key not in VARIANTS:
            print(f"No such object: {key}")
            return 1
        own[key] = obj_solids(Path(path), args.scale, objects.shape(key).solids[0].color)

    if set(args.only) - set(VARIANTS):
        print(f"No such object: {', '.join(sorted(set(args.only) - set(VARIANTS)))}")
        return 1
    cars = {name: car._replace(only=frozenset(args.only), together=args.together) for name, car in CARS.items()}
    files, kunos = {}, {}
    for car in cars.values():
        needed, base_files, came_from, report = own_base(args.archive, car)
        kunos |= needed
        mine = joined(base_files, our_files(car, needed, own, args.bones))
        files |= mine
        print(*report, own_car.check_paths(mine, came_from, args.archive), sep="\n")
    base = table_hashes(args.archive)
    known = set(base)
    if {path_hash(path) for path in files} & known:
        raise ValueError("one of our new paths is already used by the game")
    records, kept = choose_records(base, files, args.mods)

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / PACKAGE
    target.write_bytes(package(files, records, known))
    for path, data in files.items():
        loose = args.out / "files" / path.replace("\\", "/")
        loose.parent.mkdir(parents=True, exist_ok=True)
        loose.write_bytes(data)

    for line in check(target, files, kunos, cars):
        print(line)
    print(f"package: {target} ({target.stat().st_size:,} bytes)")
    print(f"replayed lookup: every file the game had before is still found where it was, {len(kept)} of them in your other mods")
    print("Run tools/cargo_fit.py too: it checks that nothing pokes through the car.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
