"""
Makes the cargo package EifelRP works with: one part with every load in every place it can be put.

    python tools/make_cargo_all.py "<game>/content.kspkg" "<Saved Games>/ACE/mods" <output folder>

The game's "Optional Animation" keys pick the object, in the order of backend/cargo_layout.py, and the
DRS switch shows it. Each corner follows one bone per key and one for the switch. It stands where it was
drawn only when all of them are at rest, and is six metres down when one isn't. Where the pieces stand
in the car is in cargo_places.py. How it was found: research/cargo_without_swap.md.

The part carries LAYOUT_ID. EifelRP refuses a package with another one, so make it again after every
change of the loads, the places or the keys.

--pictures also copies Kunos's pictures of the car for the game's menu, --rain the maps for drops on the windshield, 50 MB.
Neither was seen working in the game yet.

It only reads the game and your mods folder. The output is made from your own game's files: keep it on
this PC, don't commit or share it.
"""

import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cargo_places as places  # noqa: E402
import make_cargo as cargo  # noqa: E402
import make_cargo_pick as one_key  # noqa: E402
import own_car  # noqa: E402
from backend import cargo_layout  # noqa: E402
from make_cargo import blob, fields, only, replace  # noqa: E402
from make_cargo_pick import FRAMES, ROOT, SHOW  # noqa: E402
from make_cargo_switch import has_drs  # noqa: E402

PART = cargo.Item(cargo_layout.PART, "All Loads", "cargo", "seat")
AWAY = -24.0  # metres a bone goes down. A quarter of it reaches the object


def bone(key: int, stop: int) -> str:
    return f"EIFELRP_CARGO_{key + 1}_{stop + 1}"


def animation_path(car: cargo.Car, name: str) -> str:
    return f"{car.root}animations\\eifelrp_cargo\\eifelrp_cargo_{name}.animation"


def animations(car: cargo.Car, stops) -> list[tuple[str, str, bytes, bytes]]:
    """(name in the menu, path, file, entry in the actor). The game numbers the keys by the names, in alphabetical
    order. The switch comes last: its number must stay without a key."""
    out = []
    for key, count in enumerate(stops):
        width = FRAMES // count
        if width < 3:
            raise ValueError(f"{count} stops leave less than three frames for each")
        title, path = f"EifelRP Cargo {key + 1} Pick", animation_path(car, f"pick_{key + 1}")
        tracks = {bone(key, stop): [0.0 if frame // width == stop else AWAY for frame in range(FRAMES)] for stop in range(count)}
        out.append((title, path, one_key.animation(f"eifelrp_cargo_pick_{key + 1}", tracks),
                    one_key.optional_animation(title, path, one_key.positions(count), blob(30, b""))))
    title, path, half = f"EifelRP Cargo {len(stops) + 1} Show", animation_path(car, "show"), FRAMES // 2
    drs = blob(31, blob(7, b"") + cargo.number(10, 1) + one_key.real(11, 1.0))  # static_wing, has_drs
    out.append((title, path, one_key.animation("eifelrp_cargo_show", {SHOW: [AWAY] * half + [0.0] * (FRAMES - half)}),
                one_key.optional_animation(title, path, [0.0, 1.0], drs)))
    return out


def loads(car_id: str, layout) -> dict[tuple[int, ...], list]:
    """Position -> the solids that stand in the car there."""
    out, made = {}, {}
    for at, (key, spread) in layout.items():
        first, solids = 0, []
        for zone, count in spread:
            way = (key, zone, first, count)
            if way not in made:
                made[way] = places.arrange(car_id, *way)
                if made[way] is None:
                    raise ValueError(f"{car_id}: no way to put {count} of {key} in the {zone}")
            solids += [solid for piece in made[way] for solid in piece]
            first += count
        out[at] = solids
    return out


def our_files(car_id: str, kunos: dict[str, bytes], layout=None) -> dict[str, bytes]:
    """`layout`: some of the positions, for a small package in the tests."""
    car, stops = cargo.CARS[car_id], cargo_layout.stops(car_id)
    shown = loads(car_id, cargo_layout.layout(car_id) if layout is None else layout)
    groups = [((SHOW, *(bone(key, stop) for key, stop in enumerate(at))), solids) for at, solids in shown.items()]
    at, moves = cargo.paths(car, PART), animations(car, stops)
    actor = only(kunos[car.actor], 103)
    old = only(actor, 27)
    if any(field == 118 for field, *_ in fields(old)):
        raise ValueError("this car has optional animations of its own, they would share the keys' numbers")
    actor = replace(kunos[car.actor], 103, replace(actor, 27, old + b"".join(entry for *_, entry in moves)))
    name = f"{cargo.lookup(cargo.description(PART))}={cargo.menu_name(PART)}\r\n".encode()
    colors = sorted({solid.color for solids in shown.values() for solid in solids if solid.faces})
    return {
        car.actor: cargo.add_part(actor, at["compatible"]),
        at["carpart"]: replace(cargo.carpart(PART, at["mesh"]), 105, f"EifelRP {cargo_layout.LAYOUT_ID}"),
        at["compatible"]: cargo.compatible_part(at["carpart"], car.places["seat"].bone),
        at["mesh"]: cargo.mesh(groups, car),
        **{path: data for _, path, data, _ in moves},
        **{cargo.material_path(car, color): cargo.material(kunos[car.material], color) for color in colors},
        **{path: name for path in cargo.names_paths(car)},
    }


def check(archive: Path, files: dict[str, bytes], car_id: str, old: bytes, layout=None) -> list[str]:
    """Reads the finished package from disk and plays every position of every key, also one frame off."""
    car, stops = cargo.CARS[car_id], cargo_layout.stops(car_id)
    layout = cargo_layout.layout(car_id) if layout is None else layout
    raw, got = archive.read_bytes(), {}
    for path, flags, size, offset in cargo.entries(archive):
        if flags != 1:
            assert flags == cargo.storage(path), f"{path} is stored in a way that crashes the game"
            data = raw[offset : offset + size]
            got[path] = cargo.unmask(data) if flags else data
    for path, data in files.items():
        assert got[path.lower()] == data, f"{path} did not survive"

    at, moves = cargo.paths(car, PART), animations(car, stops)
    new = got[car.actor.lower()]
    inner, mine = only(new, 103), b"".join(entry for *_, entry in moves)
    inner = replace(replace(inner, 27, only(inner, 27).replace(mine, b"")), 13, only(inner, 13).replace(blob(8, at["compatible"]), b""))
    assert replace(new, 103, inner) == old, "something else in the actor changed"
    assert [name for name, *_ in moves] == sorted(name for name, *_ in moves), "the keys would get other numbers"

    mesh = got[at["mesh"].lower()]
    corners, triangles = cargo.check_mesh(mesh, got)
    lod = only(mesh, 5)
    names = [only(v, 1).decode() for f, _, v, *_ in fields(lod) if f == 12]
    bodies: dict[tuple, list] = {}  # what a corner follows -> its corners
    for point, weight, follow in zip(*(struct.iter_unpack(f"<{n}f", only(lod, field)) for field, n in ((5, 3), (9, 4), (10, 4)))):
        assert sum(weight) == 1.0
        bodies.setdefault(tuple((names[int(b)], w) for w, b in zip(weight, follow) if w), []).append(point)
    size = {key: [(min(axis), max(axis)) for axis in zip(*points)] for key, points in bodies.items()}

    def standing(heights):
        down = {key: sum(heights[name] * w for name, w in key) for key in size}
        for key, height in down.items():
            assert abs(height) < 1e-6 or size[key][1][1] + height < -1.0, "a corner hangs in sight"
        return [size[key] for key, height in down.items() if abs(height) < 1e-6]

    frame = 1 / (FRAMES - 1)
    played = [[[one_key.bone_heights(got[path.lower()], min(max(stop + off, 0.0), 1.0)) for off in (0.0, -frame, frame)]
               for stop in one_key.positions(count)] for (_, path, *_), count in zip(moves, stops)]
    shown, hidden = (one_key.bone_heights(got[moves[-1][1].lower()], value) for value in (1.0, 0.0))
    want = loads(car_id, layout)
    for spot in {(0,) * len(stops), *want, *cargo_layout.layout(car_id)}:
        for off in range(3):
            heights = {name: value for key, stop in enumerate(spot) for name, value in played[key][stop][off].items()}
            assert not standing({**heights, **hidden}), f"{spot} shows while hidden"
            seen = standing({**heights, **shown})
            assert len(seen) == (spot in want), f"{spot} shows {len(seen)} loads"
            if seen:
                box = [(min(p[i] for s in want[spot] for f in s.faces for p in f), max(p[i] for s in want[spot] for f in s.faces for p in f)) for i in range(3)]
                assert all(abs(a - b) < 1e-5 for x, y in zip(seen[0], box) for a, b in zip(x, y)), f"{spot} isn't {layout[spot]}"
    return [f"one part, layout {cargo_layout.LAYOUT_ID}: {len(want)} positions on {len(stops)} keys with {stops} stops",
            f"{corners:,} vertices, {triangles:,} triangles, {len(names)} bones, mesh {len(mesh):,} bytes",
            "played back: hidden at the start, the right load at every position, also one frame off"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("archive", type=Path, help="content.kspkg in the game folder (only read)")
    parser.add_argument("mods", type=Path, help="your mods folder in Saved Games (only read)")
    parser.add_argument("out", type=Path, help="where to write, outside the game, Saved Games and this project")
    parser.add_argument("--pictures", action="store_true", help="copy the menu pictures of the car too, not tried in the game yet")
    parser.add_argument("--rain", action="store_true", help="copy the maps for drops on the windshield too, 50 MB")
    args = parser.parse_args()
    if not args.mods.is_dir():
        print(f"No such mods folder: {args.mods}")
        return 1
    if cargo.forbidden(args.out, args.archive, args.mods):
        print("Choose an output folder outside the game, Saved Games and this project.")
        return 1

    known, files, old, report = set(cargo.table_hashes(args.archive)), {}, {}, []
    for car_id, car in cargo.CARS.items():
        kunos, base, came_from, lines = cargo.own_base(args.archive, car)
        cars = [path for path in base if path.endswith(".car")]
        if not cars or any(has_drs(base[path]) for path in cars):
            raise ValueError(f"{car_id} has DRS, or its data was not found: the switch is not free")
        mine = cargo.joined(base, our_files(car_id, kunos))
        report += [*lines, own_car.check_paths(mine, came_from, args.archive)]
        mine |= own_car.generated(args.archive, car.source, car.folder, args.pictures, args.rain)
        files, old[car_id] = files | mine, kunos[car.actor]
    if {cargo.path_hash(path) for path in files} & known:
        raise ValueError("one of our paths is already used by the game")
    records, kept = cargo.choose_records(cargo.table_hashes(args.archive), files, args.mods)

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / cargo.PACKAGE
    target.write_bytes(cargo.package(files, records, known))
    for car_id in cargo.CARS:
        report += check(target, files, car_id, old[car_id])
    print(*report, sep="\n")
    print(f"package: {target} ({target.stat().st_size:,} bytes)")
    print(f"replayed lookup: every file the game had before is still found where it was, {len(kept)} of them in your other mods")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
