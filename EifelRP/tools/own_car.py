"""
A car of our own for the cargo, so no file of Kunos's is replaced.

At start the game looks through every package for folders in content\\cars that its own car list
doesn't have. A folder that holds a .moddedcarcontent file becomes an extra car: the folder's name is
the car's id, <folder>.actor its body and data\\CarData.car its physics. Every path in those two files
is a full one, so ours point at Kunos's meshes, textures, physics and sounds and only these small
files are copied: the actor, the physics file, the presets and the names of the colors.

make_cargo.py and make_cargo_pick.py add the objects to the actor made here. The output is made from
Kunos files: don't commit or share it. See "A car of its own" in research/cargo_visible.md.
"""

from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ace_files import entries, unmask  # noqa: E402

CAR_TABLE = "system\\cars.table"
LANGUAGES = ("en", "de", "es", "fr", "it", "cn")
TEXT = "EifelRP's copy of this car, which can show your cargo. Take the normal one to a server."
# .moddedcarcontent has the fields of a line in the car table under the same numbers: brand, year, for
# tracks only, tags, road or race, age, engine and class. Left out: "AI can drive it" (9).
KEPT = (10, 5, 8, 17, 41, 42, 43, 30)


def rename(data: bytes, names: dict[bytes, bytes], fields, blob) -> bytes:
    """The message with every text that is in `names` swapped, however deep. The rest keeps its bytes."""
    out = b""
    for number, wire, value, start, end in fields(data):
        raw = data[start:end]
        if wire == 2 and value in names:
            raw = blob(number, names[value])
        elif wire == 2 and any(name in value for name in names):
            raw = blob(number, rename(value, names, fields, blob))
        out += raw
    return out


def new_names(folder: str, own: str, presets: list[str]) -> dict[bytes, bytes]:
    """Kunos path -> ours, for the files that are copied."""
    old, new = f"content\\cars\\{folder}\\", f"content\\cars\\{own}\\"
    names = {f"{old}{folder}.actor": f"{new}{own}.actor", f"{old}data\\CarData.car": f"{new}data\\CarData.car"}
    for path in presets:
        names[path] = new + path[len(old):].replace(folder, own)
    return {a.encode(): b.encode() for a, b in names.items()}


def make(archive: Path, folder: str, own: str, title: str) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """(the files of our car, the Kunos files they came from by our path). Nothing is written."""
    from make_cargo import blob, fields, only  # it imports this file

    start = f"content\\cars\\{folder}\\"
    listing = {path.lower(): (flags, size, offset) for path, flags, size, offset in entries(archive)}

    def read(path: str) -> bytes:
        flags, size, offset = listing[path.lower()]
        with open(archive, "rb") as f:
            f.seek(offset)
            data = f.read(size)
        return unmask(data) if flags & 0x100 else data

    actor = read(f"{start}{folder}.actor")
    custom = only(only(actor, 103), 13)
    presets = [v.decode() for f, w, v, *_ in fields(custom) if f in (10, 11) and w == 2]  # mechanical and visual
    if not presets or any(not path.startswith(start) for path in presets):
        raise ValueError("this car has no presets of its own")
    ready = [path for path in listing if path.startswith(f"{start}presets\\".lower()) and path.endswith(".carfinalstate")]
    names = new_names(folder, own, presets)

    came_from = {f"content\\cars\\{own}\\{own}.actor": actor, f"content\\cars\\{own}\\data\\CarData.car": read(start + "data\\CarData.car")}
    came_from |= {names[path.encode()].decode(): read(path) for path in presets}
    came_from |= {f"content\\cars\\{own}\\{path[len(start):].replace(folder, own)}": read(path) for path in ready}
    files = {path: rename(data, names, fields, blob) for path, data in came_from.items()}

    row = next(v for v in (only(line, 1) for f, w, line, *_ in fields(only(read(CAR_TABLE), 2)) if f == 3)
               if next(x for n, _, x, *_ in fields(v) if n == 1) == folder.encode())
    kept = b"".join(row[a:b] for number in KEPT for f, _, _, a, b in fields(row) if f == number)
    files[f"content\\cars\\{own}\\{own}.moddedcarcontent"] = blob(4, title) + kept
    for language in LANGUAGES:  # "ks_mazda_mx5_na_RIM=Wheel Colour": the menu asks with the car's id in front
        lines = read(f"uiresources\\localization\\{language}.cars.loc").decode("utf-8-sig").splitlines()
        mine = [own + line[len(folder):] for line in lines if line.startswith(folder + "_")]
        files[f"content\\cars\\{own}\\uiresources\\localization\\{language}.cars.loc"] = "".join(f"{x}\r\n" for x in mine).encode()
    files[f"uiresources\\localization\\cars\\{own}\\en.loc"] = TEXT.encode()
    return files, came_from


def check(files: dict[str, bytes], came_from: dict[str, bytes], folder: str, own: str, known: set[int]) -> list[str]:
    """No path may be one the game has, and with the names put back the copies must be Kunos's, byte for byte."""
    from make_cargo import blob, fields, path_hash

    taken = [path for path in files if path_hash(path) in known]
    if taken:
        raise ValueError(f"this would replace a file of the game: {taken[0]}")
    strays = [path for path in files if not path.lower().startswith((f"content\\cars\\{own}\\", f"uiresources\\localization\\cars\\{own}\\"))]
    if strays:
        raise ValueError(f"outside our own folder: {strays[0]}")
    presets = [path.replace(own, folder) for path in files if path.endswith(("calcarpreset", "visualcarpreset"))]
    back = {new: old for old, new in new_names(folder, own, presets).items()}
    for path, data in came_from.items():
        assert rename(files[path], back, fields, blob) == data, f"{path} is more than a renamed copy"
    return [f"stock files replaced: 0 (none of our {len(files)} paths is in content.kspkg)",
            f"{own}: {len(came_from)} small files copied from {folder}, {sum(map(len, came_from.values())):,} bytes, only their names changed"]


def generated(archive: Path, folder: str, own: str, pictures: bool, rain: bool) -> dict[str, bytes]:
    """With `pictures` those for the menu, with `rain` the maps for drops on the windshield (50 MB). The game looks for
    them by the car's folder and a texture can't point at another one, so they have to be copied."""
    start = f"content\\cars\\{folder}\\generated\\"
    kinds = tuple(start + kind for kind, wanted in (("thumbnails\\", pictures), ("windshield\\", rain)) if wanted)
    out = {}
    with open(archive, "rb") as f:
        for path, flags, size, offset in entries(archive):
            if path.startswith(kinds) and not flags & 1:
                f.seek(offset)
                data = f.read(size)
                out[path.replace(folder, own)] = unmask(data) if flags & 0x100 else data
    return out


def paths_in(data: bytes):
    """Every text in the message that is a path of the game."""
    from make_cargo import fields

    for _, wire, value, *_ in fields(data):
        if wire != 2 or b"content" not in value.lower():
            continue
        if value.lower().startswith((b"content\\", b"content/")) and all(32 <= c < 127 for c in value):
            yield value.decode()
        else:
            yield from paths_in(value)


def check_paths(files: dict[str, bytes], came_from: dict[str, bytes], archive: Path) -> str:
    """Every path our files name must be in the package or the game. Kunos's own dead ones may stay."""
    there = {path.lower() for path, *_ in entries(archive)} | {path.lower() for path in files}
    dead = {path.lower() for data in came_from.values() for path in paths_in(data)} - there
    used = [(path, name) for path, data in files.items() if not path.endswith(".loc") for name in paths_in(data)]
    lost = [pair for pair in used if pair[1].lower().replace("/", "\\") not in there | dead]
    if lost:
        raise ValueError(f"{lost[0][0]} names a file that doesn't exist: {lost[0][1]}")
    return f"{len(used)} paths in our files followed: all exist"
