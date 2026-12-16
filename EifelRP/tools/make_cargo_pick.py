"""
A TEST: one fitted part that holds five cargo objects. The game's "DRS open" switch shows or hides
the part, the game's "Optional Animation 1" key picks which object it is. The switch works in the
game since 16 December 2026 (make_cargo_switch.py); the key has not been tried.
See research/cargo_without_swap.md.

    python tools/make_cargo_pick.py "<game>/content.kspkg" "<Saved Games>/ACE/mods" <output folder>

How it works: every corner of an object follows two bones, half and half. One bone (SHOW) is the
same for all and waits for the switch, the other belongs to the object and waits for the key. Each
pulls the object under the road, so it only stands on the seat when both let go. The two animations
share no bone that moves, so it doesn't matter which of them the game plays last.

The same rules as make_cargo.py: it only reads the game and your mods, writes to the output folder,
and the output holds a changed Kunos file. Don't commit or share it, and make it again after a game
update or after adding or removing another .kspkg.

The package Kevin tests was made at commit fc49cf7, when every object was drawn to fit the seat. The
objects have their real size now: made again, "slick" is four tires and the drum kit is larger than the
seat. Choose other PICKS before making a new one.
"""

import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cargo_objects  # noqa: E402
import cargo_shapes as shapes  # noqa: E402
import make_cargo as cargo  # noqa: E402
from make_cargo import blob, fields, floats, number, only, replace, varint  # noqa: E402
from make_cargo_switch import has_drs, matrix, real  # noqa: E402

CAR = cargo.CARS["mazda_mx5_na"]
PART = cargo.Item("all", "All Loads", "cargo", "seat")
PICKS = ("box", "oil", "slick", "drum_kit", "espresso")  # in the order of the key
PICK_NAMES = ("Cardboard Box", "Oil Case", "Slick Tire", "Drum Kit", "Espresso Crate")  # kscargotest.js has the same
ROOT, SHOW = "EIFELRP_CARGO_ROOT", "EIFELRP_CARGO_SHOW"
SHOW_FILE = CAR.root + "animations\\eifelrp_cargo\\eifelrp_cargo_show.animation"
PICK_FILE = CAR.root + "animations\\eifelrp_cargo\\eifelrp_cargo_pick.animation"
# The key's five numbers are the car's optional animations in alphabetical order: 1 picks, 2 must stay unused
PICK_NAME, SHOW_NAME = "EifelRP Cargo 1 Pick", "EifelRP Cargo 2 Show"
FRAMES = 22  # as in Kunos's files
AWAY = -6.0  # metres a bone goes down. Half of it reaches the object
MAX_PICKS = FRAMES // 3  # three frames for each object, so being one frame off does no harm


def pick_bone(index: int) -> str:
    return f"EIFELRP_CARGO_PICK_{index + 1}"


def bone_names(count: int) -> list[str]:
    return [ROOT, SHOW, *map(pick_bone, range(count))]


def positions(count: int) -> list[float]:
    """Where on the animation, from 0 to 1, each object stands: the middle of its own frames."""
    width = FRAMES // count
    return [(index * width + (width - 1) / 2) / (FRAMES - 1) for index in range(count)]


# ---- the mesh -------------------------------------------------------------------------

def varints(data: bytes) -> list[int]:
    out, at = [], 0
    while at < len(data):
        value, at = cargo.read_varint(data, at)
        out.append(value)
    return out


def one_mesh(meshes: list[bytes]) -> bytes:
    """The objects' meshes as one, still one batch per color, each object on SHOW and its own bone."""
    arrays = {field: b"" for field in (5, 6, 7, 8, 13, 14, 15, 16)}
    by_material: dict[bytes, list] = {}  # material path: [name, indices]
    weights, follows, corners = [], [], 0
    for index, data in enumerate(meshes):
        lod = only(data, 5)
        indices = varints(only(lod, 11))
        for batch in (v for f, _, v, *_ in fields(lod) if f == 4):
            part = {f: v for f, _, v, *_ in fields(batch)}
            mine = indices[part.get(2, 0) : part.get(2, 0) + part[3]]
            by_material.setdefault(part[4], [part[1], []])[1].extend(corners + i for i in mine)
        count = len(only(lod, 5)) // 12
        for field in arrays:
            arrays[field] += only(lod, field)
        weights += (0.5, 0.5, 0.0, 0.0) * count
        follows += (1.0, 2.0 + index, 0.0, 0.0) * count  # bone numbers, as floats
        corners += count

    batches, indices = b"", []
    for path, (name, mine) in sorted(by_material.items()):
        batches += blob(4, blob(1, name) + (number(2, len(indices)) if indices else b"") + number(3, len(mine)) + blob(4, path))
        indices += mine
    names = bone_names(len(meshes))
    skeleton = b"".join(blob(12, blob(1, name) + (blob(2, ROOT) if name != ROOT else b"") + blob(3, matrix())) for name in names)
    points = struct.unpack(f"<{corners * 3}f", arrays[5])
    low, high = [[pick(points[i::3]) for i in range(3)] for pick in (min, max)]
    lod = (number(1, 1) + batches + b"".join(blob(field, arrays[field]) for field in (5, 6, 7, 8))
           + floats(9, weights) + floats(10, follows) + blob(11, b"".join(map(varint, indices))) + skeleton
           + b"".join(blob(field, arrays[field]) for field in (13, 14, 15, 16))
           + blob(17, cargo.xyz(low)) + blob(18, cargo.xyz(high)))
    return (number(2, 1) + number(3, 1) + blob(5, lod) + blob(6, cargo.xyz(low)) + blob(7, cargo.xyz(high))
            + blob(16, varint(4)))


# ---- the animations -------------------------------------------------------------------

def animation(name: str, heights: dict[str, list[float]]) -> bytes:
    tracks = {ROOT: [0.0] * FRAMES, **heights}
    take = blob(1, "Take 001") + real(2, 30.0) + b"".join(
        blob(3, blob(1, bone) + b"".join(blob(2, matrix(height)) for height in track)) for bone, track in tracks.items())
    return blob(1, blob(1, name + ".fbx") + real(2, 30.0)) + blob(2, take)


def show_animation() -> bytes:
    half = FRAMES // 2
    return animation("eifelrp_cargo_show", {SHOW: [AWAY] * half + [0.0] * (FRAMES - half)})


def pick_animation(count: int) -> bytes:
    width = FRAMES // count
    return animation("eifelrp_cargo_pick", {
        pick_bone(index): [0.0 if frame // width == index else AWAY for frame in range(FRAMES)] for index in range(count)})


def optional_animation(name: str, path: str, stops: list[float], kind: bytes) -> bytes:
    movement = blob(1, blob(1, path)) + real(2, 2.0) + number(13, 4) + floats(14, stops)  # 4: SequentialLut
    return blob(118, blob(1, name) + blob(2, movement) + kind)


def our_animations(count: int) -> bytes:
    drs = blob(31, blob(7, b"") + number(10, 1) + real(11, 1.0))  # static_wing, has_drs: as on the SF-25
    plain = blob(30, b"")  # no_specialization: as on every sunroof, so the key moves it
    return (optional_animation(PICK_NAME, PICK_FILE, positions(count), plain)
            + optional_animation(SHOW_NAME, SHOW_FILE, [0.0, 1.0], drs))


def add_animations(actor: bytes, count: int) -> bytes:
    """ActorData.car (103) > car_animations (27) > optional_animations (118)."""
    car = only(actor, 103)
    animations = only(car, 27)
    if any(field == 118 for field, *_ in fields(animations)):
        raise ValueError("this car has optional animations of its own, they would share the key's numbers")
    return replace(actor, 103, replace(car, 27, animations + our_animations(count)))


# ---- the package ----------------------------------------------------------------------

def our_files(kunos: dict[str, bytes], picks=PICKS) -> dict[str, bytes]:
    if not 2 <= len(picks) <= MAX_PICKS:
        raise ValueError(f"2 to {MAX_PICKS} objects on one key")
    at, place = cargo.paths(CAR, PART), CAR.places[PART.place]
    objects = [cargo.placed(cargo_objects.shape(key), place) for key in picks]
    colors = sorted({solid.color for solids in objects for solid in solids})
    names = f"{cargo.lookup(cargo.description(PART))}={cargo.menu_name(PART)}\r\n".encode()
    return {
        CAR.actor: cargo.add_part(add_animations(kunos[CAR.actor], len(picks)), at["compatible"]),
        at["carpart"]: cargo.carpart(PART, at["mesh"]),
        at["compatible"]: cargo.compatible_part(at["carpart"], place.bone),
        at["mesh"]: one_mesh([cargo.mesh([("", solids)], CAR) for solids in objects]),
        SHOW_FILE: show_animation(),
        PICK_FILE: pick_animation(len(picks)),
        **{cargo.material_path(CAR, color): cargo.material(kunos[CAR.material], color) for color in colors},
        **{path: names for path in cargo.names_paths(CAR)},
    }


def bone_heights(data: bytes, position: float) -> dict[str, float]:
    """How far each bone of an animation is moved at `position`, between two frames if need be."""
    out = {}
    for track in (v for f, _, v, *_ in fields(only(data, 2)) if f == 3):
        heights = [next((struct.unpack("<f", v)[0] for f, _, v, *_ in fields(frame) if f == 14), 0.0)
                   for f, _, frame, *_ in fields(track) if f == 2]
        at = position * (len(heights) - 1)
        low = min(int(at), len(heights) - 2)
        out[only(track, 1).decode()] = heights[low] + (heights[low + 1] - heights[low]) * (at - low)
    return out


def standing(mesh: bytes, heights: dict[str, float]) -> list[tuple[float, float, float]]:
    """The corners that are where they were drawn. Any other corner has to be well under the road."""
    lod = only(mesh, 5)
    names = [only(v, 1).decode() for f, _, v, *_ in fields(lod) if f == 12]
    points, weights, follows = (list(struct.iter_unpack(f"<{n}f", only(lod, field))) for field, n in ((5, 3), (9, 4), (10, 4)))
    assert len(points) == len(weights) == len(follows), "a corner has no bones"
    out = []
    for point, weight, follow in zip(points, weights, follows):
        assert sum(weight) == 1.0
        down = sum(w * heights[names[int(bone)]] for w, bone in zip(weight, follow))
        there = abs(down) < 1e-6
        assert there or point[1] + down < -1.0, f"a corner hangs at {point[1] + down:.2f} m"
        if there:
            out.append(point)
    return out


def check(archive: Path, files: dict[str, bytes], old: bytes, picks=PICKS) -> list[str]:
    """Reads the finished package from disk and plays every position of it."""
    raw, got = archive.read_bytes(), {}
    for path, flags, size, offset in cargo.entries(archive):
        if flags == 0x100:
            got[path] = cargo.unmask(raw[offset : offset + size])
    hashes = cargo.table_hashes(archive)
    assert hashes == sorted(hashes), "table is not sorted"
    for path, data in files.items():
        assert got[path.lower()] == data, f"{path} did not survive"

    at = cargo.paths(CAR, PART)
    new = got[CAR.actor.lower()]
    mine = our_animations(len(picks))
    assert new.count(mine) == 1 and new.count(blob(8, at["compatible"])) == 1
    car = only(new, 103)
    car = replace(replace(car, 27, only(car, 27).replace(mine, b"")), 13, only(car, 13).replace(blob(8, at["compatible"]), b""))
    assert replace(new, 103, car) == old, "something else in the actor changed"

    mesh = got[at["mesh"].lower()]
    lod = only(mesh, 5)
    indices, count, expected = varints(only(lod, 11)), len(only(lod, 5)) // 12, 0
    for batch in (v for f, _, v, *_ in fields(lod) if f == 4):
        numbers = {f: v for f, w, v, *_ in fields(batch) if w == 0}
        assert numbers.get(2, 0) == expected and numbers[3] % 3 == 0
        expected += numbers[3]
        assert only(batch, 4).decode().lower() in got, "a material is missing from the package"
    assert expected == len(indices) and max(indices) < count

    place = CAR.places[PART.place]
    tall = 1 / (FRAMES - 1)
    for index, stop in enumerate(positions(len(picks))):
        want = shapes.bounds(cargo.placed(cargo_objects.shape(picks[index]), place))
        for off in (-tall, 0.0, tall):  # one frame early and late too
            picked = bone_heights(got[PICK_FILE.lower()], min(max(stop + off, 0.0), 1.0))
            assert not standing(mesh, {**picked, **bone_heights(got[SHOW_FILE.lower()], 0.0)}), "it shows while hidden"
            seen = standing(mesh, {**picked, **bone_heights(got[SHOW_FILE.lower()], 1.0)})
            have = [(min(axis), max(axis)) for axis in zip(*seen)]
            assert all(abs(a - b) < 1e-5 for x, y in zip(have, want) for a, b in zip(x, y)), f"position {index + 1} isn't {picks[index]}"
    return [f"one part with {len(picks)} objects: {count:,} vertices, {len(indices) // 3:,} triangles, "
            f"{len(bone_names(len(picks)))} bones, mesh {len(mesh):,} bytes",
            "played back: hidden at the start, one object at each position of the key: " + ", ".join(picks)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="content.kspkg in the game folder (only read)")
    parser.add_argument("mods", type=Path, help="your mods folder in Saved Games (only read)")
    parser.add_argument("out", type=Path, help="where to write, outside the game, Saved Games and this project")
    args = parser.parse_args()
    if not args.mods.is_dir():
        print(f"No such mods folder: {args.mods}")
        return 1
    if cargo.forbidden(args.out, args.archive, args.mods):
        print("Choose an output folder outside the game, Saved Games and this project.")
        return 1

    car_files = {path for path, *_ in cargo.entries(args.archive) if path.lower().startswith(CAR.root) and path.lower().endswith(".car")}
    kunos = cargo.read_from_game(args.archive, {CAR.actor, CAR.material, *car_files})
    if not car_files or any(has_drs(kunos[path]) for path in car_files):
        raise ValueError("this car has DRS, or its data was not found: the switch is not free")
    files = our_files(kunos)
    base = cargo.table_hashes(args.archive)
    known = set(base)
    if {cargo.path_hash(path) for path in files if path != CAR.actor} & known:
        raise ValueError("one of our new paths is already used by the game")
    records, kept = cargo.choose_records(base, files, args.mods)

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / cargo.PACKAGE
    target.write_bytes(cargo.package(files, records, known))
    for line in check(target, files, kunos[CAR.actor]):
        print(line)
    print(f"package: {target} ({target.stat().st_size:,} bytes), actor carried {records} times")
    print(f"replayed lookup: the game should use our actor; {len(kept)} file(s) replaced by your other mods stay theirs")
    print("Picking by key is NOT tested in the game. Read research/cargo_without_swap.md before trying it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
