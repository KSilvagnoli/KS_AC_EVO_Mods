"""
PROOF OF CONCEPT: make a cardboard box for the passenger seat of the MX-5 NA.
Nobody has tried its output in the game yet. See research/cargo_visible.md.

    python tools/make_cargo_box.py "<game>/content.kspkg" "<Saved Games>/ACE/mods" <output folder>
    python tools/make_cargo_box.py ... <output folder> --obj box.obj

It only reads the game's archive and the tables of the packages in your mods folder. It
writes to the output folder and refuses one inside the game, Saved Games or this project.
The package fits the game version and the mods it was made with: after a game update, or
after adding or removing another .kspkg, make it again.
Output:
    EifelRP_Cargo_TEST.kspkg   the package to try
    files/                     the same files, loose, to look at (do not install these)

Both hold a changed copy of one Kunos file (the car's .actor) and a recoloured Kunos
material, read from your own game. Keep them on this PC: don't commit or share them.

--obj: a model in centimetres (Maya's default), Y up, standing on the origin, front to +Z.
"""

import argparse
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ace_files import ENTRY, TABLE_SIZE, entries, unmask  # noqa: E402

CAR = "content\\cars\\ks_mazda_mx5_na\\"
ACTOR = CAR + "ks_mazda_mx5_na.actor"
BASE_MATERIAL = CAR + "materials\\parts\\recaro_seat\\seat_recaro_rubber.material"
MESH = CAR + "meshes\\parts\\eifelrp_cargo\\eifelrp_cargo_box.mesh"
MATERIAL = CAR + "materials\\parts\\eifelrp_cargo\\eifelrp_cardboard.material"
CARPART = CAR + "presets\\parts\\eifelrp_cargo_box.carpart"
COMPATIBLE = CAR + "presets\\parts\\eifelrp_cargo_box.compatiblepart"
PACKAGE = "EifelRP_Cargo_TEST.kspkg"

SIZE = (0.40, 0.30, 0.30)  # width, height, depth in metres
# Passenger seat of this left-hand-drive car, measured from the seat meshes: the middle of
# the box's bottom, and how far the front is tipped up to follow the cushion.
SEAT = (-0.36, 0.33, -0.17)
TILT = 14.0
CARDBOARD = (0.36, 0.21, 0.10)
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

def carpart() -> bytes:
    name = "Cardboard box (EifelRP)"
    return (blob(2, name)
            + number(3, 303)  # CarPartType_Interior_Storage
            + number(4, 1)
            + blob(5, MESH)
            + blob(14, name)
            + blob(53, b"")  # no_specialization: changes nothing in the physics
            + blob(105, "EifelRP"))


def compatible_part() -> bytes:
    stance = blob(1, b"") + blob(2, b"")
    return (blob(1, CARPART)
            + number(2, 1)  # additive: nothing is taken off the car
            + blob(3, "COCKPIT_HR")
            + blob(5, blob(1, b"") + blob(2, b"") + blob(3, xyz((1.0, 1.0, 1.0))))
            + blob(6, stance + b"".join(blob(wheel, stance) for wheel in (3, 4, 5, 6)) + blob(7, b"")))


def cardboard(base: bytes) -> bytes:
    """The user's own copy of a plain Kunos interior material, recoloured."""
    plain = {"Base_HasAmbientOcclusionMap": 0.0, "Base_Roughness": 0.85, "Red_Roughness": 0.85,
             "Base_Metalness": 0.0, "Red_Metalness": 0.0, "Base_ClearCoat": 0.0, "Red_ClearCoat": 0.0}
    out = []
    coloured = 0
    for field, _, value, start, end in fields(base):
        raw = base[start:end]
        if field == 4:
            key = only(value, 1).decode()
            if key in ("Base_Basecolor", "Red_Basecolor"):
                raw = blob(4, blob(1, key) + blob(2, blob(4, xyz(CARDBOARD))))
                coloured += 1
            elif key in plain:
                raw = blob(4, blob(1, key) + blob(2, varint(1 << 3 | 5) + struct.pack("<f", plain[key])))
        out.append(raw)
    if coloured != 2:
        raise ValueError("the Kunos material no longer looks as expected; look at it again")
    return b"".join(out)


def box_shape(size):
    """Triangles of a box standing on the origin: three (position, uv) corners each."""
    w, h, d = size[0] / 2, size[1], size[2] / 2
    sides = [  # corners seen from outside: bottom left, bottom right, top right, top left
        ((-w, 0, d), (w, 0, d), (w, h, d), (-w, h, d)),
        ((w, 0, -d), (-w, 0, -d), (-w, h, -d), (w, h, -d)),
        ((w, 0, d), (w, 0, -d), (w, h, -d), (w, h, d)),
        ((-w, 0, -d), (-w, 0, d), (-w, h, d), (-w, h, -d)),
        ((-w, h, d), (w, h, d), (w, h, -d), (-w, h, -d)),
        ((-w, 0, -d), (w, 0, -d), (w, 0, d), (-w, 0, d)),
    ]
    uv = ((0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))  # v runs down, as in Kunos's meshes
    return [[(side[i], uv[i]) for i in corners] for side in sides for corners in ((0, 1, 2), (0, 2, 3))]


def obj_shape(path: Path, scale: float):
    points, uvs, triangles = [], [], []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        word, *rest = line.split() or [""]
        if word == "v":
            points.append(tuple(float(x) * scale for x in rest[:3]))
        elif word == "vt":
            uvs.append((float(rest[0]), 1.0 - float(rest[1])))
        elif word == "f":
            corners = []
            for item in rest:
                p, t = (item.split("/") + [""])[:2]
                p = int(p)
                point = points[p - 1 if p > 0 else p]
                t = int(t) if t else 0
                corners.append((point, uvs[t - 1 if t > 0 else t] if t else (0.0, 0.0)))
            triangles += [[corners[0], corners[i], corners[i + 1]] for i in range(1, len(corners) - 1)]
    if not triangles:
        raise ValueError(f"{path} holds no faces")
    return triangles


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    length = math.sqrt(sum(x * x for x in a))
    return tuple(x / length for x in a) if length > 1e-12 else None


def place(point):
    """Tip the front up by TILT and move the box onto the seat (car space, metres)."""
    c, s = math.cos(math.radians(TILT)), math.sin(math.radians(TILT))
    x, y, z = point
    return (x + SEAT[0], c * y + s * z + SEAT[1], -s * y + c * z + SEAT[2])


def mesh(triangles) -> bytes:
    """One level of detail, one material, flat shaded. Same fields as a Kunos part mesh."""
    position, normal, tangent, texture = [], [], [], []
    for triangle in triangles:
        p = [place(corner[0]) for corner in triangle]
        uv = [corner[1] for corner in triangle]
        e1, e2 = sub(p[1], p[0]), sub(p[2], p[0])
        n = unit(cross(e1, e2))
        if n is None:
            continue
        du1, dv1, du2, dv2 = uv[1][0] - uv[0][0], uv[1][1] - uv[0][1], uv[2][0] - uv[0][0], uv[2][1] - uv[0][1]
        turn = du1 * dv2 - du2 * dv1
        t = None
        if abs(turn) > 1e-12:
            t = unit(tuple((a * dv2 - b * dv1) / turn for a, b in zip(e1, e2)))
        t = t or unit(e1)
        # Kunos: cross(normal, tangent) * w points the way v grows; w is -1 unless mirrored
        w = 1.0 if turn > 0 else -1.0
        for i in range(3):
            position += p[i]
            normal += n
            tangent += (*t, w)
            texture += uv[i]
    count = len(position) // 3
    low = [min(position[i::3]) for i in range(3)]
    high = [max(position[i::3]) for i in range(3)]
    empty = [0.0] * (count * 2)
    lod = (number(1, 1)  # casts shadows
           + blob(4, blob(1, "EIFELRP_CARDBOARD") + number(3, count) + blob(4, MATERIAL))
           + floats(5, position) + floats(6, normal) + floats(7, texture) + floats(8, tangent)
           + blob(11, b"".join(varint(i) for i in range(count)))
           + floats(13, [0.0] * (count * 4)) + floats(14, empty) + floats(15, empty) + floats(16, empty)
           + blob(17, xyz(low)) + blob(18, xyz(high)))
    return (number(2, 1) + number(3, 1) + blob(5, lod) + blob(6, xyz(low)) + blob(7, xyz(high))
            + blob(16, varint(4)))


# ---- the package ----------------------------------------------------------------------

def path_hash(path: str) -> int:
    value = 0xCBF29CE484222325
    for byte in path.lower().encode("utf-16-le"):
        value = (value ^ byte) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return value


def table_rows(files: dict[str, bytes], records: int):
    """(hash, path, flags, data path) sorted by hash. `records` entries stand for the actor."""
    rows = [(path_hash(path), path.lower(), 0x100, path) for path in files]
    for i in range(1, records):
        rows.append((path_hash(ACTOR), f"eifelrp_cargo\\dup\\{i}", 0x100, ACTOR))
    folders = {"eifelrp_cargo", "eifelrp_cargo\\dup"} if records > 1 else set()
    # only folders that are new: the car's own ones are already in content.kspkg
    folders |= {path.rsplit("\\", 1)[0].lower() for path in files if "\\eifelrp_cargo\\" in path}
    rows += [(path_hash(folder), folder, 1, None) for folder in folders]
    return sorted(rows)


def package(files: dict[str, bytes], records: int) -> bytes:
    body, places = bytearray(), {}
    for path, data in files.items():
        places[path] = (len(data), len(body))
        body += unmask(data)
    body += bytes(0x100000 - len(body) % 0x100000)
    table = bytearray()
    for value, name, flags, source in table_rows(files, records):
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
    """How many records to give the actor so it wins, and no other mod's file stops winning."""
    others, folders = [], set()
    for path in mods.glob("*.kspkg"):
        if path.name.upper() != PACKAGE.upper():
            others.append((path.name, table_hashes(path)))
            folders |= {path_hash(name) for name, flags, *_ in entries(path) if flags & 1}
    others.sort(key=lambda package_: package_[0].upper())  # Windows lists them by name
    before = {value: name for value, name in winners(base, others).items() if value not in folders}
    for records in RECORDS:
        ours = [row[0] for row in table_rows(files, records)]
        after = winners(base, sorted(others + [(PACKAGE, ours)], key=lambda p: p[0].upper()))
        if after[path_hash(ACTOR)] == PACKAGE and all(after[value] == name for value, name in before.items()):
            return records, [name for name in before.values() if name != "content.kspkg"]
    raise RuntimeError("no record count wins with the mods you have installed")


# ---- reading it all back --------------------------------------------------------------

def check(archive: Path, files: dict[str, bytes], actor: bytes) -> list[str]:
    """Read the finished package from disk and make sure it says what we meant."""
    raw = archive.read_bytes()
    got = {}
    for path, flags, size, offset in entries(archive):
        if flags == 0x100:
            got[path] = unmask(raw[offset : offset + size])
    hashes = table_hashes(archive)
    assert hashes == sorted(hashes), "table is not sorted"
    for path, data in files.items():
        assert got[path.lower()] == data, f"{path} did not survive"
    for path, data in got.items():
        assert "\\dup\\" not in path or data == files[ACTOR], f"{path} is not the actor"

    new = got[ACTOR.lower()]
    assert part_list(new) == part_list(actor) + [COMPATIBLE], "parts list is wrong"
    again = only(only(new, 103), 13).replace(blob(8, COMPATIBLE), b"", 1)
    assert replace(new, 103, replace(only(new, 103), 13, again)) == actor, "something else in the actor changed"

    part = got[COMPATIBLE.lower()]
    assert only(part, 1).decode() == CARPART and only(part, 3) == b"COCKPIT_HR"
    assert only(got[CARPART.lower()], 5).decode() == MESH

    lod = only(got[MESH.lower()], 5)
    batch = only(lod, 4)
    assert only(batch, 4).decode() == MATERIAL and MATERIAL.lower() in got
    points = struct.unpack(f"<{len(only(lod, 5)) // 4}f", only(lod, 5))
    count = len(points) // 3
    for field, width in ((6, 3), (7, 2), (8, 4), (13, 4), (14, 2), (15, 2), (16, 2)):
        assert len(only(lod, field)) == count * width * 4, f"mesh field {field} has the wrong length"
    indices, at = [], 0
    packed = only(lod, 11)
    while at < len(packed):
        value, at = read_varint(packed, at)
        indices.append(value)
    assert len(indices) % 3 == 0 and max(indices) < count
    assert next(v for f, _, v, *_ in fields(batch) if f == 3) == len(indices)
    low = [min(points[i::3]) for i in range(3)]
    high = [max(points[i::3]) for i in range(3)]
    return [f"mesh: {count} vertices, {len(indices) // 3} triangles, in the car from "
            + " / ".join(f"{a:.3f}..{b:.3f}" for a, b in zip(low, high)) + " m (x / y / z)",
            f"actor: {len(part_list(actor))} parts before, {len(part_list(new))} now, every other byte the same"]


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
    parser.add_argument("--obj", type=Path, help="use this model instead of a plain box")
    parser.add_argument("--scale", type=float, default=0.01, help="OBJ units to metres (default 0.01, for centimetres)")
    args = parser.parse_args()
    if not args.mods.is_dir():
        print(f"No such mods folder: {args.mods}")
        return 1
    if forbidden(args.out, args.archive, args.mods):
        print("Choose an output folder outside the game, Saved Games and this project.")
        return 1

    kunos = read_from_game(args.archive, {ACTOR, BASE_MATERIAL})
    if COMPATIBLE in part_list(kunos[ACTOR]):
        raise ValueError("this actor already has the box")
    shape = obj_shape(args.obj, args.scale) if args.obj else box_shape(SIZE)
    files = {
        ACTOR: add_part(kunos[ACTOR], COMPATIBLE),
        CARPART: carpart(),
        COMPATIBLE: compatible_part(),
        MATERIAL: cardboard(kunos[BASE_MATERIAL]),
        MESH: mesh(shape),
    }
    base = table_hashes(args.archive)
    clash = {path_hash(path) for path in files if path != ACTOR} & set(base)
    if clash:
        raise ValueError("one of our new paths is already used by the game")
    records, kept = choose_records(base, files, args.mods)

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / PACKAGE
    target.write_bytes(package(files, records))
    for path, data in files.items():
        loose = args.out / "files" / path.replace("\\", "/")
        loose.parent.mkdir(parents=True, exist_ok=True)
        loose.write_bytes(data)

    for line in check(target, files, kunos[ACTOR]):
        print(line)
    print(f"package: {target} ({target.stat().st_size:,} bytes), actor carried {records} times")
    print(f"replayed lookup: the game should use our actor; {len(kept)} file(s) replaced by your other mods stay theirs")
    print("NOT tested in the game. Read research/cargo_visible.md before trying it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
