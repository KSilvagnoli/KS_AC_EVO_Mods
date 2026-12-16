"""
PROOF OF CONCEPT: the MX-5's cardboard box, hidden until the game's "DRS open" switch is on.
Nobody has tried its output in the game yet. See research/cargo_without_swap.md.

    python tools/make_cargo_switch.py "<game>/content.kspkg" "<Saved Games>/ACE/mods" <output folder>
    python tools/make_cargo_switch.py ... <output folder> --obj box.obj

The same package as make_cargo_box.py (same name, same part, so it takes the place of that one),
with three things added:
    the box's mesh      gets a bone of its own, like Dallara's manual shifter
    an .animation       holds that bone 3 m under the road, or at its place on the seat
    the car's .actor    plays it with "DRS open", like the wing flap of Ferrari's SF-25

The same rules hold: it only reads the game and your mods, writes to the output folder, and the
output holds a changed Kunos file. Don't commit or share it, and make it again after a game update
or after adding or removing another .kspkg.
"""

import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_cargo_box as cargo  # noqa: E402
from make_cargo_box import ACTOR, CAR, CARPART, COMPATIBLE, MATERIAL, MESH, blob, fields, floats, number, only, replace, varint  # noqa: E402

ANIMATION = CAR + "animations\\eifelrp_cargo\\eifelrp_cargo.animation"
NAME = "Cargo (EifelRP)"
ROOT, BONE = "EIFELRP_CARGO_ROOT", "EIFELRP_CARGO"
FRAMES = 22  # as in Kunos's files
HIDDEN = -3.0  # metres, straight down


def real(field: int, value: float) -> bytes:
    return varint(field << 3 | 5) + struct.pack("<f", value)


def matrix(height: float = 0.0) -> bytes:
    """No turning, no scaling, moved up by `height`. Row major, the move is in the last row."""
    up = real(14, height) if height else b""
    return real(1, 1.0) + real(6, 1.0) + real(11, 1.0) + up + real(16, 1.0)


def with_bone(mesh: bytes) -> bytes:
    """The mesh with every corner fixed to BONE. At rest the bone sits at the car's origin, so nothing moves."""
    lod = only(mesh, 5)
    count = len(only(lod, 5)) // 12
    weights, bones = floats(9, (1.0, 0.0, 0.0, 0.0) * count), floats(10, (1.0, 0.0, 0.0, 0.0) * count)
    skeleton = blob(12, blob(1, ROOT) + blob(3, matrix())) + blob(12, blob(1, BONE) + blob(2, ROOT) + blob(3, matrix()))
    out = b""
    for field, _, _, start, end in fields(lod):
        out += lod[start:end]
        out += weights + bones if field == 8 else skeleton if field == 11 else b""
    return replace(mesh, 5, out)


def animation() -> bytes:
    """First half hidden, second half in place. The jump is between two frames, so it looks instant."""
    def track(name, heights):
        return blob(3, blob(1, name) + b"".join(blob(2, matrix(height)) for height in heights))

    half = FRAMES // 2
    take = (blob(1, "Take 001") + real(2, 30.0)
            + track(ROOT, [0.0] * FRAMES) + track(BONE, [HIDDEN] * half + [0.0] * (FRAMES - half)))
    return blob(1, blob(1, "eifelrp_cargo.fbx") + real(2, 30.0)) + blob(2, take)


def optional_animation() -> bytes:
    """Field for field what the SF-25 has for its DRS flap, with our own name and file."""
    movement = (blob(1, blob(1, ANIMATION)) + real(2, 2.0)
                + number(13, 4)  # SequentialLut, between the two positions below
                + floats(14, (0.0, 1.0)))
    wing = blob(7, b"") + number(10, 1) + real(11, 1.0)  # static_wing, has_drs
    return blob(1, NAME) + blob(2, movement) + blob(31, wing)


def add_animation(actor: bytes) -> bytes:
    """ActorData.car (103) > car_animations (27) > optional_animations (118)."""
    car = only(actor, 103)
    animations = only(car, 27)
    if any(field == 118 for field, *_ in fields(animations)):
        raise ValueError("this car already has optional animations; look at them first")
    return replace(actor, 103, replace(car, 27, animations + blob(118, optional_animation())))


def has_drs(car_data: bytes) -> bool:
    """CarData.drs (14). With it the game and the driver use the switch themselves."""
    return any(field == 14 for field, *_ in fields(car_data))


def check(archive: Path, files: dict[str, bytes], actor: bytes) -> list[str]:
    """Read the finished package from disk: what make_cargo_box checks, plus the switch."""
    lines = cargo.check(archive, files, add_animation(actor))
    raw = archive.read_bytes()
    got = {path: cargo.unmask(raw[offset : offset + size]) for path, flags, size, offset in cargo.entries(archive) if flags == 0x100}

    entry = only(only(only(got[ACTOR.lower()], 103), 27), 118)
    path = only(only(only(entry, 2), 1), 1).decode()
    tracks = [v for f, _, v, *_ in fields(only(got[path.lower()], 2)) if f == 3]
    moved = {only(track, 1).decode(): [next((struct.unpack("<f", v)[0] for f, _, v, *_ in fields(frame) if f == 14), 0.0)
                                       for number_, _, frame, *_ in fields(track) if number_ == 2] for track in tracks}

    lod = only(got[MESH.lower()], 5)
    bones = [only(v, 1).decode() for f, _, v, *_ in fields(lod) if f == 12]
    assert list(moved) == bones == [ROOT, BONE], "the animation and the mesh name different bones"
    assert not any(moved[ROOT]) and moved[BONE][0] == HIDDEN and moved[BONE][-1] == 0.0
    corners = len(only(lod, 5)) // 12
    for field in (9, 10):
        assert len(only(lod, field)) == corners * 16, f"mesh field {field} has the wrong length"
    index = {struct.unpack_from("<f", only(lod, 10), at)[0] for at in range(0, corners * 16, 16)}
    assert index == {float(bones.index(BONE))}, "corners follow the wrong bone"
    return [*lines, f"switch: {BONE} goes from {moved[BONE][0]:g} m to {moved[BONE][-1]:g} m with DRS open"]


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
    if cargo.forbidden(args.out, args.archive, args.mods):
        print("Choose an output folder outside the game, Saved Games and this project.")
        return 1

    car_files = {path for path, *_ in cargo.entries(args.archive) if path.lower().startswith(CAR) and path.lower().endswith(".car")}
    kunos = cargo.read_from_game(args.archive, {ACTOR, cargo.BASE_MATERIAL, *car_files})
    if not car_files or any(has_drs(kunos[path]) for path in car_files):
        raise ValueError("this car has DRS, or its data was not found: the switch is not free")
    if COMPATIBLE in cargo.part_list(kunos[ACTOR]):
        raise ValueError("this actor already has the box")
    shape = cargo.obj_shape(args.obj, args.scale) if args.obj else cargo.box_shape(cargo.SIZE)
    files = {
        ACTOR: cargo.add_part(add_animation(kunos[ACTOR]), COMPATIBLE),
        CARPART: cargo.carpart(),
        COMPATIBLE: cargo.compatible_part(),
        MATERIAL: cargo.cardboard(kunos[cargo.BASE_MATERIAL]),
        MESH: with_bone(cargo.mesh(shape)),
        ANIMATION: animation(),
    }
    base = cargo.table_hashes(args.archive)
    if {cargo.path_hash(path) for path in files if path != ACTOR} & set(base):
        raise ValueError("one of our new paths is already used by the game")
    records, kept = cargo.choose_records(base, files, args.mods)

    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / cargo.PACKAGE
    target.write_bytes(cargo.package(files, records))
    for path, data in files.items():
        loose = args.out / "files" / path.replace("\\", "/")
        loose.parent.mkdir(parents=True, exist_ok=True)
        loose.write_bytes(data)

    for line in check(target, files, kunos[ACTOR]):
        print(line)
    print(f"package: {target} ({target.stat().st_size:,} bytes), actor carried {records} times")
    print(f"replayed lookup: the game should use our actor; {len(kept)} file(s) replaced by your other mods stay theirs")
    print("NOT tested in the game. Read research/cargo_without_swap.md before trying it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
