"""
How much room does each car have? Measured in the car's own meshes, so it needs the game
on this PC, numpy, and Pillow for the pictures. Reads the game's archive and changes nothing there.

    python tools/measure_room.py "<game>/content.kspkg" <output folder> [car folder ...]
    python tools/measure_room.py "<game>/content.kspkg" <output folder> --write

Prints measured against published liters and draws what was measured in each car. The pictures
show Kunos's cars, so keep them on this PC. `--write` puts our numbers, and nothing from the
game, in `backend/car_room.py`.

How: the car is cut into cubes of 2.5 cm. A place is everything a 10 cm box can reach without
touching the car, below the side windows: that is close to how car makers count trunk liters.
`packed` is what is left of it when it is filled with shoe boxes of 25 x 20 x 15 cm. `size`
is the largest single box that goes in straight, and `at` is where that box stands. `long` is
the longest stick of 15 x 15 cm that goes in at any angle.

Many trunks have nothing under the lid: no floor and no walls. Those can't be measured. Only
the width of the body is known there, and `long` is taken from it the way it turned out in the
trunks that are modeled.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations
import math
from pathlib import Path
import pprint
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cargo_fit as meshes  # noqa: E402

from backend.car_files import Archive, Message  # noqa: E402
from backend.car_model import Skeleton  # noqa: E402
from backend.car_pictures import map_catalog  # noqa: E402

OUT_FILE = Path(__file__).resolve().parents[1] / "backend" / "car_room.py"
CUBE = 0.025  # meters
BOX = 4  # cubes along the small box that has to reach a place: 10 cm
STICK = 6  # cubes across the stick that `long` is measured with: 15 cm
CARTON = (10, 8, 6)  # cubes; 7.5 liters
THIN = 0.15  # meters; a place with less room one way is not a place for cargo
FOOTWELL = 0.75  # meters from the steering wheel to the front of the passenger's footwell, at most
NO_WINDOW = 0.08  # meters above the steering wheel's middle, where a car has no side windows


@dataclass(frozen=True)
class Place:
    """A place behind the front seats or under a lid. Meters; y is up, z is along the car with the front at plus."""

    start: tuple[float, float] | None  # y, z of a point in the open part of it; None: behind the front seats
    z: tuple[float, float] = (-9.0, 9.0)  # where it ends when no wall does it
    top: float | None = None  # its height limit when it is open under the glass; else the side windows
    floor: float = 0.0


BEHIND = Place(None)  # the space right behind the front seats, found by itself

# Game folder -> what is modeled besides the front seats. Found by looking at cuts through all 77
# cars. A trunk that is missing here has nothing under its lid. Race cars only get the passenger's
# side: what is behind it is cage, tank and electronics.
CARS: dict[str, dict[str, Place]] = {
    **{f"ks_{name}": {"back": BEHIND} for name in (
        "alfa_romeo_75_turbo_evo", "alfa_romeo_giulia_gta_sprint", "alfa_romeo_junior", "audi_rs_3_sportback",
        "audi_rs_6_avant", "audi_sport_quattro", "bmw_m2_coupe", "bmw_m3_e30_evo_iii", "bmw_m3_e46_csl",
        "bmw_m8_competition", "chevrolet_camaro_zl1", "ferrari_purosangue", "ford_escort_rs_cosworth", "hyundai_i30_n_hb",
        "lancia_delta_hf_integrale_evo_ii", "mercedes_190e_evo_ii", "mercedes_amg_a45_s",
        "mini_jcs_1990", "porsche_964_turbo_3_6", "renault_5_gt_turbo", "toyota_ae86_sprinter_trueno", "toyota_gr86",
        "toyota_supra_mkiv", "volkswagen_golf_gti_mk1", "volkswagen_golf_gti_mk8", "volkswagen_golf_r_mk8")},
    **{f"ks_{name}": {"shelf": BEHIND} for name in (
        "alfa_romeo_giulia_gtam", "alpine_a110_s", "audi_r8_v10_performance", "bmw_m4_csl", "ferrari_288_gto",
        "ferrari_296_gtb", "ferrari_daytona_sp3", "honda_nsx_r", "lamborghini_countach", "lamborghini_huracan_sto",
        "lamborghini_temerario", "lotus_emira", "lotus_exige_v6_cup", "peugeot_205_t16", "porsche_992_gt3_rs")},
    "ks_abarth_695_biposto": {"trunk": Place((0.75, -1.10), z=(-9.0, -0.60))},
    "ks_mercedes_amg_g_63": {"back": Place(None, z=(-1.25, 9.0)), "trunk": Place((1.05, -2.00), z=(-9.0, -1.40), top=1.60)},
    "ks_datsun_240z_fairlady": {"trunk": Place((0.75, -1.50), z=(-9.0, -0.85))},
    "ks_mazda_mx5_nd_cup": {"trunk": Place((0.60, -1.40), z=(-9.0, -1.10))},
}
for _folder, _more in {  # trunks that are modeled inside
    "ks_alfa_romeo_giulia_gta_sprint": {"trunk": Place((0.68, -1.60))},
    "ks_audi_sport_quattro": {"trunk": Place((0.70, -1.80), z=(-9.0, -1.45), floor=0.45)},
    "ks_bmw_m3_e30_evo_iii": {"trunk": Place((0.70, -1.75), top=1.2)},
    "ks_caterham_485_csr": {"trunk": Place((0.50, -1.40))},
    "ks_caterham_academy": {"trunk": Place((0.60, -1.40))},
    "ks_lotus_emira": {"trunk": Place((0.55, -1.70), z=(-9.0, -1.45), top=1.0)},
    "ks_lotus_exige_v6_cup": {"trunk": Place((0.65, -1.65), z=(-9.0, -1.40), top=1.0)},
    "ks_toyota_gr86": {"trunk": Place((0.65, -1.70), top=1.2)},
    "ks_mercedes_amg_gt_63": {"back": Place(None, z=(-1.10, 9.0)), "trunk": Place((0.70, -1.90), z=(-9.0, -1.10), top=0.99)},
    "ks_mazda_rx7_fd": {"trunk": Place((0.85, -1.50), z=(-9.0, -1.10), top=1.0)},
    "ks_porsche_718_cayman_gt4_rs": {
        "shelf": Place((0.75, -1.65), z=(-1.95, -1.35), top=0.92), "front": Place((0.50, 1.65), z=(1.25, 9.0), top=1.0)},
    "ks_alpine_a110_s": {"front": Place((0.62, 1.50), z=(1.15, 9.0), top=1.0)},
    "ks_ferrari_296_gtb": {"front": Place((0.60, 1.80), z=(1.45, 9.0), top=1.0)},
    "ks_ferrari_daytona_sp3": {"front": Place((0.45, 1.80), z=(1.62, 9.0), top=1.0, floor=0.33)},
    "ks_lamborghini_temerario": {"front": Place((0.40, 2.00), z=(1.60, 9.0), top=1.0)},
    "ks_porsche_964_turbo_3_6": {"front": Place((0.40, 1.30), z=(0.95, 9.0), top=1.0)},
}.items():
    CARS[_folder] = CARS.get(_folder, {}) | _more
NO_SEAT = {"ks_alpine_a290_b"}  # the driver sits in the middle and the passengers behind them


def read_car(archive: Archive, folder: str):
    """([(material, triangles)], place of the steering wheel)."""
    base = Message(archive.read(f"content\\cars\\{folder}\\{folder}.actor")).sub(103).sub(12)
    body, cabin = (archive.read(m.text(1)) for m in (base, base.sub(10)))
    wheel = Skeleton(Message(Message(cabin).raw(5))).place["STEER_BASE"][12:15]
    return [*meshes.read_mesh(body), *meshes.read_mesh(cabin)], wheel


class Grid:
    """The car in cubes. Axes: toward the passenger's door, up, and to the front."""

    def __init__(self, parts, side: float) -> None:
        triangles = np.concatenate([t for _, t in parts]) * (side, 1.0, 1.0)
        corners = triangles.reshape(-1, 3)
        self.low = np.array((-1.1, 0.0, corners[:, 2].min() - 0.1))
        high = np.array((1.1, min(corners[:, 1].max(), 1.9) + 0.1, corners[:, 2].max() + 0.1))
        self.full = np.zeros(np.ceil((high - self.low) / CUBE).astype(int), bool)
        points = meshes.surface(triangles, self.low, high, CUBE / 2)
        self.full[tuple(((points - self.low) / CUBE).astype(int).T)] = True
        self.x, self.y, self.z = (self.low[i] + (np.arange(n) + 0.5) * CUBE for i, n in enumerate(self.full.shape))

    def at(self, *point: float) -> tuple[int, ...]:
        return tuple(((np.array(point) - self.low) / CUBE).astype(int))


# ---- cubes ----------------------------------------------------------------------------

def fits(free, size) -> np.ndarray:
    """True where a box of `size` cubes fits with its lowest corner there."""
    total = np.pad(free.astype(np.int32).cumsum(0).cumsum(1).cumsum(2), ((1, 0),) * 3)
    a, b, c = size
    if any(s > n for s, n in zip(size, free.shape)):
        return np.zeros((1, 1, 1), bool)
    inside = (total[a:, b:, c:] - total[:-a, b:, c:] - total[a:, :-b, c:] - total[a:, b:, :-c]
              + total[:-a, :-b, c:] + total[:-a, b:, :-c] + total[a:, :-b, :-c] - total[:-a, :-b, :-c])
    return inside == a * b * c


def grow(spots, size) -> np.ndarray:
    """The cubes that boxes standing at `spots` cover."""
    out = np.pad(spots, [(0, s - 1) for s in size])
    for axis, length in enumerate(size):
        done = out.copy()
        for step in range(1, length):
            moved = np.roll(out, step, axis)
            done |= moved
        out = done
    return out


def reach(free, start) -> np.ndarray:
    """Everything the small box gets to from near `start`, or nothing."""
    size = (BOX,) * 3
    spots = fits(free, size)
    near = np.argwhere(spots)
    if not len(near):
        return np.zeros(free.shape, bool)
    far = np.abs(near + BOX / 2 - np.array(start)).max(1)
    if far.min() > 8:  # 20 cm
        return np.zeros(free.shape, bool)
    found = np.zeros(spots.shape, bool)
    found[tuple(near[far.argmin()])] = True
    count = 1
    while True:
        wider = np.pad(found, 1)
        wider = (wider[2:, 1:-1, 1:-1] | wider[:-2, 1:-1, 1:-1] | wider[1:-1, 2:, 1:-1] | wider[1:-1, :-2, 1:-1]
                 | wider[1:-1, 1:-1, 2:] | wider[1:-1, 1:-1, :-2] | found)
        found = wider & spots
        if (now := int(found.sum())) == count:
            return grow(found, size)
        count = now


def trim(cubes) -> np.ndarray:
    where = np.argwhere(cubes)
    return cubes[tuple(slice(a, b + 1) for a, b in zip(where.min(0), where.max(0)))]


def largest_box(cubes) -> tuple[int, int, int]:
    """Width, height and length in cubes of the largest box that fits straight."""
    cubes = trim(cubes)
    best, found = 0, (0, 0, 0)
    for w in range(cubes.shape[0], 2, -1):
        for h in range(cubes.shape[1], 2, -1):
            low = best // (w * h) + 1
            while low <= cubes.shape[2] and fits(cubes, (w, h, low)).any():
                best, found = w * h * low, (w, h, low)
                low += 1
    return found


def packed(cubes) -> int:
    """How many shoe boxes go in, each put as low and as far back as it goes."""
    left, count = trim(cubes).copy(), 0
    turned = list(permutations(CARTON))
    while True:
        best = None
        for size in turned:
            spots = np.argwhere(fits(left, size))
            if len(spots):
                spot = min(map(tuple, spots), key=lambda s: (s[1], s[2], s[0]))
                if best is None or (spot[1] + size[1], spot[2]) < best[0]:
                    best = (spot[1] + size[1], spot[2]), spot, size
        if best is None:
            return count
        _, spot, size = best
        left[tuple(slice(a, a + n) for a, n in zip(spot, size))] = False
        count += 1


def longest(cubes) -> float:
    """The longest stick that fits, turned in steps of 10 degrees and tilted in steps of 15."""
    cubes = trim(cubes)
    points = np.argwhere(cubes) + 0.5
    middle = np.array(cubes.shape) / 2
    half = int(np.linalg.norm(cubes.shape) / 2) + 2
    axis = np.arange(-half, half) + 0.5
    best = 0
    for turn in range(0, 180, 10):
        for tilt in range(-45, 46, 15):
            a, b = math.radians(turn), math.radians(tilt)
            along = np.array((math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b)))
            side = np.array((math.cos(a), 0.0, -math.sin(a)))
            up = np.cross(along, side)
            flat, lift = (points - middle) @ side, (points - middle) @ up
            u, v = axis[(axis > flat.min()) & (axis < flat.max())], axis[(axis > lift.min()) & (axis < lift.max())]
            grid = middle + u[:, None, None, None] * side + v[None, :, None, None] * up + axis[None, None, :, None] * along
            cell = np.floor(grid).astype(int)
            ok = ((cell >= 0) & (cell < cubes.shape)).all(-1)
            cell[~ok] = 0
            turned = cubes[tuple(np.moveaxis(cell, -1, 0))] & ok
            while min(turned.shape[:2]) >= STICK and best + 1 <= turned.shape[2] and fits(turned, (STICK, STICK, best + 1)).any():
                best += 1
    return round(best * CUBE, 2)


# ---- places ---------------------------------------------------------------------------

def window_line(parts, wheel) -> float:
    """The lowest edge of the side windows beside the front seats."""
    found = [np.zeros((0, 3))]
    for name, t in parts:
        middle = t.mean(1)
        if "WIND" in name and "SHIELD" not in name:
            found.append(t[(np.abs(middle[:, 2] - wheel[2] + 0.45) < 0.25) & (np.abs(middle[:, 0]) > 0.45)].reshape(-1, 3))
    points = np.concatenate(found)
    return float(np.percentile(points[:, 1], 3)) if len(points) > 50 else wheel[1] + NO_WINDOW


def backrest(grid: Grid, across: float, wheel, line: float):
    """z of the front and the back of a front seat's backrest for every height, None without a seat."""
    column = grid.full[grid.at(across, 0, 0)[0]]
    front = np.full(len(grid.y), np.nan)
    rear = front.copy()
    start = grid.at(0, 0, wheel[2] - 0.40)[2]
    for j, y in enumerate(grid.y):
        if not wheel[1] - 0.25 < y < line:
            continue
        k = start
        while k > 0 and not column[j, k]:
            k -= 1
        if k == 0 or grid.z[start] - grid.z[k] > 0.65:
            continue
        front[j] = grid.z[k]
        while k > 3 and column[j, k - 3 : k + 1].any():  # seats are hollow: the back is where 7 cm are free
            k -= 1
        rear[j] = grid.z[k]
    known = np.flatnonzero(~np.isnan(front))
    if len(known) < 4:
        return None
    every = np.arange(len(front))
    return np.interp(every, known, front[known]), np.interp(every, known, rear[known])


def measure(parts, wheel, folder: str):
    side = -1.0 if wheel[0] > 0 else 1.0  # the passenger sits across from the wheel
    grid = Grid(parts, side)
    line = window_line(parts, wheel)
    seat_x = max(0.24, abs(wheel[0]))
    free = ~grid.full
    up, along = grid.y[None, :, None], grid.z[None, None, :]
    rest = backrest(grid, seat_x, wheel, line)
    has_seat = rest is not None
    if rest is None:
        flat = np.full(len(grid.y), wheel[2] - 0.80)
        rest = flat, flat
    front, rear = (r[None, :, None] for r in rest)
    inside = np.concatenate([t for name, t in parts if name.startswith("INT")]).reshape(-1, 3)
    width, rear_wall = np.abs(inside[:, 0]).max(), inside[:, 2].min()
    cabin = free & (np.abs(grid.x[:, None, None]) < width) & (up < line + 0.5) & (along > rear_wall)
    cabin = reach(cabin, grid.at(seat_x, line - 0.05, wheel[2] - 0.35))  # over the seats, in an open car too
    found = {}
    if folder not in NO_SEAT and abs(wheel[0]) > 0.1:
        here = free & (up < line) & (along > front) & (grid.x[:, None, None] > 0.06)
        here &= (np.abs(grid.x[:, None, None]) < width) & (along < wheel[2] + FOOTWELL)
        found["seat"] = reach(here, grid.at(seat_x, line - 0.12, wheel[2] - 0.30))
    for zone, place in CARS.get(folder, {}).items():
        here = free & (up < (place.top or line)) & (up > place.floor) & (along > place.z[0]) & (along < place.z[1])
        if place.start:
            found[zone] = reach(here, grid.at(0.0, *place.start))
        else:
            found[zone] = grow(fits(here & cabin & (along < rear), (BOX,) * 3), (BOX,) * 3)
    out = {}
    for zone, cubes in found.items():
        size = largest_box(cubes) if cubes.any() else (0, 0, 0)
        if min(size) * CUBE < THIN and zone not in ("trunk", "front") or not all(size):
            print(f"    {zone}: no room for a box")
            continue
        spots = np.argwhere(fits(cubes, size))
        spot = spots[spots[:, 1].argmin()]
        corner = grid.low + spot * CUBE
        metres = tuple(round(n * CUBE, 3) for n in size)
        out[zone] = {
            "liters": round(float(cubes.sum()) * CUBE**3 * 1000), "packed": round(max(packed(cubes) * math.prod(CARTON), math.prod(size)) * CUBE**3 * 1000),
            "size": metres, "long": max(longest(cubes), *metres),
            # the middle of its floor, in the car's own space: x to the car's left, y up, z to the front
            "at": tuple(round(float(v), 2) for v in ((corner[0] + metres[0] / 2) * side, corner[1], corner[2] + metres[2] / 2)),
        }
    body = np.abs(np.concatenate([t for name, t in parts if name.startswith("EXT_SKIN")]).reshape(-1, 3))
    return {"seat": has_seat, "right": wheel[0] < -0.1, "line": line, "width": round(float(body[:, 0].max() * 2), 2), "places": out}, grid, found


def picture(folder, grid, found, result, path):
    """From the side, cut along the passenger's seat and along the middle, and from above."""
    from PIL import Image, ImageDraw

    colors = {"seat": (250, 190, 90), "back": (120, 200, 120), "shelf": (120, 200, 120), "trunk": (130, 170, 250), "front": (200, 150, 240)}
    x = grid.at(0.36, 0, 0)[0]
    layers = [(lambda c: c[x], "passenger side"), (lambda c: c[grid.at(0.0, 0, 0)[0] + 1], "middle"),
              (lambda c: c.any(1) if c is not grid.full else c[:, grid.at(0, result["line"] - 0.12, 0)[1]], "from above")]
    rows = []
    for pick, label in layers:
        full = pick(grid.full)
        image = np.full((*full.shape, 3), 255, np.uint8)
        for zone, cubes in found.items():
            image[pick(cubes)] = colors[zone]
        image[full] = (40, 40, 40)
        picture = Image.fromarray(image[::-1]).resize((image.shape[1] * 4, image.shape[0] * 4), 0)
        ImageDraw.Draw(picture).text((4, 2), f"{folder}: {label}", fill=(200, 0, 0))
        rows.append(picture)
    out = Image.new("RGB", (rows[0].width, sum(r.height + 4 for r in rows)), "white")
    y = 0
    for row in rows:
        out.paste(row, (0, y))
        y += row.height + 4
    out.save(path)


# ---- our own numbers for the app ------------------------------------------------------

HEAD = '''"""
Room per car, measured in the game's own car models by tools/measure_room.py. Made by that
tool, so change it there. Only our own numbers, nothing from the game's files.

ROOM: car -> place -> (liters, largest box as width, height, length in meters, longest stick in
meters, where that box stands: the middle of its floor in the car's own space, x to the car's
left, y up, z to the front). Cars outside the catalog have the name of their game folder.
Liters on the seats are what fits in shoe boxes, below the side windows. In a trunk they are
counted in 10 cm steps, close to how car makers do it.
LID_LONG: the longest thing for a trunk that has nothing under its lid in the game, so this is
a guess from the width of the body.
"""

'''


def main() -> int:
    words = [a for a in sys.argv[1:] if a != "--write"]
    if len(words) < 2 or ("--write" in sys.argv and len(words) > 2):  # writing takes all cars
        print(__doc__)
        return 1
    from backend.cargo import _RAW_SPACE

    archive, out = Archive(Path(words[0])), Path(words[1])
    if out.resolve().is_relative_to(OUT_FILE.parents[1]) or out.resolve().is_relative_to(Path(words[0]).resolve().parent):
        print("Choose an output folder outside the game and this project.")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    folders = {n.split("\\")[2] for n in archive.files if n.split("\\")[2].startswith("ks_")}
    names = {folder: car for car, folder in map_catalog(folders).items()}
    results = {}
    for folder in words[2:] or sorted(folders):
        result, grid, found = measure(*read_car(archive, folder), folder)
        name = names.get(folder, folder.removeprefix("ks_"))
        results[name] = result
        picture(folder, grid, found, result, out / f"{folder}.png")
        print(f"{name}: " + ("" if result["seat"] else "no passenger or driver seat to go by; ") + ("wheel on the right" if result["right"] else ""))
        for zone, place in result["places"].items():
            known = _RAW_SPACE.get(name, ("", {}))[1].get(zone)
            said = f"   {'published' if known[1] else 'estimate'} {known[0]:g} L" if known else ""
            w, h, l = place["size"]
            print(f"    {zone:6s}{place['liters']:4d} L, {place['packed']:3d} L in boxes, {w:.2f} x {h:.2f} x {l:.2f} m, long {place['long']:.2f} m{said}")
    shares = [r["places"]["trunk"]["long"] / r["width"] for r in results.values() if "trunk" in r["places"]]
    share = float(np.median(shares)) if shares else 0.0
    print(f"longest thing in a modeled trunk: {share:.2f} of the car's width (from {min(shares, default=0):.2f} to {max(shares, default=0):.2f}, {len(shares)} trunks)")
    if "--write" in sys.argv:
        room = {name: {zone: (p["packed"] if zone in ("seat", "back", "shelf") else p["liters"], p["size"], p["long"], p["at"])
                       for zone, p in r["places"].items()} for name, r in sorted(results.items())}
        lids = {name: round(r["width"] * share, 2) for name, r in sorted(results.items()) if "trunk" not in r["places"]}
        parts = {"ROOM": room, "LID_LONG": lids, "WHEEL_RIGHT": tuple(sorted(n for n, r in results.items() if r["right"]))}
        text = "\n".join(f"{key} = {pprint.pformat(value, width=150, compact=True)}" for key, value in parts.items())
        OUT_FILE.write_text(HEAD + text + "\n", "utf-8", newline="\n")
        print("written:", OUT_FILE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
