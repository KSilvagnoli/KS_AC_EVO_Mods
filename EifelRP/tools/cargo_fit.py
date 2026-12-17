"""
Does every load fit in every place of backend/cargo_layout.py? Checked against the car's own meshes, the trunk
with its lid closed, with pictures to look at. Needs numpy and Pillow. Reads the game's archive and changes nothing.

    python tools/cargo_fit.py "<game>/content.kspkg" <output folder>

Prints how deep the car pokes into each object: `seat` is soft padding the object presses
in, `rest` is everything else and has to stay near zero. The pictures of objects in the car
show Kunos's car, so keep them on this PC. `cargo_sizes.png` shows only our own shapes.
"""

import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cargo_objects as objects  # noqa: E402
import cargo_places as places  # noqa: E402
import cargo_shapes as shapes  # noqa: E402
import make_cargo as maker  # noqa: E402
from backend import cargo_layout  # noqa: E402
from backend.cargo import BIG_CARGO, CARGO_SPECS, UNMARKED_TITLES  # noqa: E402
from backend.contracts import CARGO_BY_DEST_CATEGORY  # noqa: E402
from backend.cargo_items import LOADS, SIZES  # noqa: E402

SEAT_SINK = 0.055  # metres an object may press into the padding
HARD_LIMIT = 0.004
PLACES = {"garage": "to garages", "delivery": "to food and event places", "fuel": "to gas stations",
          "landmark": "to landmarks", "custom": "to your own places"}


def used_for(title: str) -> str:
    if title not in CARGO_SPECS:
        return "new, not on the courier board yet"
    if title in UNMARKED_TITLES:
        return "night work"
    for jobs, size in ((CARGO_BY_DEST_CATEGORY, "jobs "), (BIG_CARGO, "big jobs ")):
        for category, titles in jobs.items():
            if title in titles:
                return size + PLACES[category]
    raise KeyError(title)


# ---- the car --------------------------------------------------------------------------

def read_mesh(data: bytes):
    """[(material, triangles)] of the finest level of detail. Triangles: n x 3 corners x 3."""
    lod = next(v for f, w, v, *_ in maker.fields(data) if f == 5 and w == 2)
    points, indices, batches = None, None, []
    for field, _, value, *_ in maker.fields(lod):
        if field == 4:
            part = {f: v for f, _, v, *_ in maker.fields(value)}
            batches.append((part[4].decode().rsplit("\\", 1)[-1].upper(), part.get(2, 0), part[3]))
        elif field == 5:
            points = np.frombuffer(value, "<f4").reshape(-1, 3).astype(float)
        elif field == 11:
            raw = np.frombuffer(value, np.uint8)
            ends = np.flatnonzero(raw < 128)
            starts = np.concatenate(([0], ends[:-1] + 1))
            shift = np.arange(len(raw)) - np.repeat(starts, ends - starts + 1)
            indices = np.add.reduceat((raw & 127).astype(np.int64) << (7 * shift), starts)
    return [(name, points[indices[start : start + count]].reshape(-1, 3, 3)) for name, start, count in batches]


def surface(triangles, low, high, step=0.006):
    """Points spread over the triangles that touch the box low..high, none further apart than `step`."""
    near = (triangles.max(1) > low).all(1) & (triangles.min(1) < high).all(1)
    triangles = triangles[near]
    edge = np.linalg.norm(triangles - np.roll(triangles, 1, axis=1), axis=2).max(1)
    out = [np.zeros((0, 3))]
    for parts in np.unique(np.ceil(edge / step).astype(int)):
        group = triangles[np.ceil(edge / step).astype(int) == parts]
        n = max(1, min(int(parts), 200))
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
        keep = i + j <= n
        u, v = (i[keep] / n)[:, None, None], (j[keep] / n)[:, None, None]
        a, b, c = group[:, 0], group[:, 1], group[:, 2]
        out.append((a + u * (b - a) + v * (c - a)).reshape(-1, 3))
    points = np.concatenate(out)
    return points[((points > low) & (points < high)).all(1)]


def depth(points, solids) -> float:
    """How far the deepest of the points lies inside the convex solids, in metres."""
    deepest = 0.0
    for solid in solids:
        faces = solid.faces + solid.inner
        corners = np.array([p for f in faces for p in f])
        near = points[((points > corners.min(0)) & (points < corners.max(0))).all(1)]
        if not len(near):
            continue
        inside = np.full(len(near), np.inf)
        for face in faces:
            n = np.array(shapes.normal(face))
            if n.any():
                inside = np.minimum(inside, (np.array(face[0]) - near) @ n)
        deepest = max(deepest, float(inside.max()))
    return deepest


# ---- pictures -------------------------------------------------------------------------

class Picture:
    """A flat-shaded drawing without perspective. `right`, `up`, `toward`: the view's axes."""

    def __init__(self, width, height, right, up, centre, scale, back=(244, 244, 242)):
        self.right, self.up = np.array(right, float), np.array(up, float)
        self.toward = np.cross(self.right, self.up)
        self.centre, self.scale = np.array(centre, float), scale
        self.pixels = np.full((height, width, 3), back, float)
        self.deep = np.full((height, width), -np.inf)

    def draw(self, triangles, color, fade=0.0):
        h, w = self.deep.shape
        p = np.asarray(triangles, float).reshape(-1, 3, 3) - self.centre
        x, y, z = p @ self.right * self.scale + w / 2, h / 2 - p @ self.up * self.scale, p @ self.toward
        n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        light = np.abs(n @ self.toward) * 0.45 + np.abs(n @ self.up) * 0.40 + 0.22
        tone = np.clip(np.array(color)[None] * light[:, None], 0, 1) ** (1 / 2.2) * 255
        tone = tone * (1 - fade) + 235 * fade
        for X, Y, Z, c in zip(x, y, z, tone):
            x0, x1 = max(0, int(X.min())), min(w - 1, int(X.max()) + 1)
            y0, y1 = max(0, int(Y.min())), min(h - 1, int(Y.max()) + 1)
            area = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
            if x0 > x1 or y0 > y1 or abs(area) < 1e-9:
                continue
            gy, gx = np.mgrid[y0 : y1 + 1, x0 : x1 + 1]
            b = ((gx - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (gy - Y[0])) / area
            d = ((X[1] - X[0]) * (gy - Y[0]) - (gx - X[0]) * (Y[1] - Y[0])) / area
            far = Z[0] + b * (Z[1] - Z[0]) + d * (Z[2] - Z[0])
            hit = (b >= -1e-3) & (d >= -1e-3) & (b + d <= 1.001) & (far > self.deep[y0 : y1 + 1, x0 : x1 + 1])
            self.deep[y0 : y1 + 1, x0 : x1 + 1][hit] = far[hit]
            self.pixels[y0 : y1 + 1, x0 : x1 + 1][hit] = c

    def solids(self, solids):
        for color in {s.color for s in solids}:
            fans = [(f[0], f[i], f[i + 1]) for s in solids if s.color == color for f in s.faces for i in range(1, len(f) - 1)]
            self.draw(fans, shapes.COLORS[color][:3])

    def copy_with(self, solids):
        copy = Picture.__new__(Picture)
        copy.__dict__ = {**self.__dict__, "pixels": self.pixels.copy(), "deep": self.deep.copy()}
        copy.solids(solids)
        return copy.image()

    def image(self):
        return Image.fromarray(self.pixels.astype(np.uint8))


def font(size):
    try:
        return ImageFont.truetype("segoeui.ttf", size)
    except OSError:
        return ImageFont.load_default()


def sheet(tiles, columns, title):
    """`tiles`: (picture, line of text, more lines...)."""
    w, h = (max(tile[0].size[i] for tile in tiles) for i in (0, 1))
    rows, text = -(-len(tiles) // columns), 18 * len(tiles[0][1:]) + 8
    out = Image.new("RGB", (columns * w, rows * (h + text) + 44), (255, 255, 255))
    pen = ImageDraw.Draw(out)
    pen.text((12, 8), title, fill=(20, 20, 20), font=font(20))
    for i, (tile, *lines) in enumerate(tiles):
        x, y = i % columns * w, 44 + i // columns * (h + text)
        out.paste(tile, (x, y))
        pen.rectangle((x, y, x + w - 1, y + h + text - 1), outline=(225, 225, 225))
        for j, line in enumerate(lines):
            pen.text((x + 8, y + h + 1 + 18 * j), line, fill=(110, 110, 110) if j else (20, 20, 20), font=font(13 if j else 15))
    return out


def three_quarter(solids, size=240, scale=None):
    right = np.array((0.80, 0.0, -0.60))  # from the front, to one side and above
    toward = np.array((0.60 * 0.82, 0.57, 0.80 * 0.82))
    up = np.cross(toward, right)
    box = np.array(shapes.bounds(solids))
    reach = np.linalg.norm(box[:, 1] - box[:, 0])
    picture = Picture(size, size, right, up / np.linalg.norm(up), box.mean(1), scale or size * 0.92 / max(reach, 0.30))
    picture.solids(solids)
    return picture.image()


def size_sheet(tile=200, columns=3):
    """Every load with its small, medium and large next to each other, drawn to the same scale."""
    text, head, gap = 58, 30, 14
    wide, high = 3 * tile + gap, tile + text + head
    rows = -(-len(LOADS) // columns)
    out = Image.new("RGB", (columns * wide + gap, rows * high + 50), (255, 255, 255))
    pen = ImageDraw.Draw(out)
    pen.text((gap, 10), "EifelRP cargo: small, medium and large. The three of one load have the same scale. Sizes: width x height x depth of one piece.", fill=(20, 20, 20), font=font(19))
    for i, (title, row) in enumerate(LOADS.items()):
        x0, y0 = gap + i % columns * wide, 50 + i // columns * high
        pen.rectangle((x0, y0, x0 + 3 * tile - 1, y0 + head - 3), fill=(38, 48, 60))
        pen.text((x0 + 8, y0 + 3), title, fill=(255, 255, 255), font=font(15))
        pen.text((x0 + 3 * tile - 8, y0 + 5), used_for(title), fill=(170, 185, 200), font=font(13), anchor="ra")
        for size, item in zip(SIZES, row):
            if not item:
                pen.text((x0 + SIZES.index(size) * tile + tile // 2, y0 + head + tile // 2), "not in this size", fill=(170, 170, 170), font=font(13), anchor="mm")
        things = [(size, item, objects.shape(item.key)) for size, item in zip(SIZES, row) if item]
        reach = max(math.dist(*zip(*shapes.bounds(thing.solids))) for _, _, thing in things)
        for size, item, thing in things:
            x = x0 + SIZES.index(size) * tile
            out.paste(three_quarter(shapes.turn(shapes.seen(thing.solids), "x", -thing.lean), tile, tile * 0.92 / reach), (x, y0 + head - 2))
            w, h, d = (round((b - a) / 0.0254) for a, b in shapes.bounds(thing.pieces[0]))
            load = f"{item.pieces * item.kg * 2.2046:.0f} lb, {item.pieces * item.liters / 28.317:.1f} cu ft"
            lines = (size.title() + ": " + item.name, load + (f", {item.pieces} pieces" if item.pieces > 1 else ""), f"{w} x {max(h, 1)} x {max(d, 1)} in")
            for j, line in enumerate(lines):
                pen.text((x + 6, y0 + head + tile - 4 + j * 17), line, fill=(110, 110, 110) if j else (20, 20, 20), font=font(12 if j else 13))
    return out


def near_points(car, found, zone):
    """(points of the seat padding, points of everything else) around one place."""
    if zone == "seat":
        low, high = np.array((-0.90, 0.13, -0.95)), np.array((0.10, 1.45, 0.45))
    else:
        low, high = np.array((-0.75, 0.20, -2.00)), np.array((0.75, 1.20, -0.90))
    x, soft, hard = car.places["seat"].at[0], [], []
    for batches in found.values():
        for material, triangles in batches:
            points = surface(triangles, low, high)
            padding = any(word in material for word in car.soft) & (np.abs(points[:, 0] - x) < car.soft_width / 2) & (zone == "seat")
            soft.append(points[padding])
            hard.append(points[~padding])
    return np.concatenate(soft), np.concatenate(hard)


def view(car_id, drawn, name):
    """The car cut open around a place, from the passenger's side or from above."""
    place, side = name.split("_")
    centre, wide, scale = {"seat": ((-0.36, 0.72, -0.15), 280, 200), "trunk": ((0.0, 0.62, -1.50), 280, 210), "all": ((-0.1, 0.70, -0.85), 480, 190)}[place]
    if side == "side":
        picture = Picture(wide, 280, (0, 0, 1), (0, 1, 0), centre, scale)
        edge = {"seat": (-0.38, -0.08), "trunk": (-0.02, 0.60), "all": (-0.02, 0.60)}[place]
        shown = [t[(t[:, :, 0].min(1) > edge[0]) & (t[:, :, 0].max(1) < edge[1] + 0.3)] for _, t in drawn]
    else:
        picture = Picture(280 if place != "all" else 300, 280 if place != "all" else 480, (-1, 0, 0), (0, 0, 1), centre, scale)
        shown = [t[t[:, :, 1].max(1) < (0.74 if place != "seat" else 1.1)] for _, t in drawn]
    for triangles in shown:
        picture.draw(triangles[np.abs(triangles.mean(1) - centre).max(1) < 1.4], (0.30, 0.31, 0.33), 0.35)
    return picture


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    archive, out = Path(sys.argv[1]), Path(sys.argv[2])
    if maker.forbidden(out, archive, archive.parent):
        print("Choose an output folder outside the game, Saved Games and this project.")
        return 1
    out.mkdir(parents=True, exist_ok=True)
    size_sheet().save(out / "cargo_sizes.png")

    bad = 0
    for car_id, car in maker.CARS.items():
        found = {path: read_mesh(data) for path, data in maker.read_from_game(archive, set(car.meshes)).items()}
        points = {zone: near_points(car, found, zone) for zone in places.SPACES[car_id]}
        names = {item.key: item.name for item in maker.VARIANTS.values()}
        tiles = {"seat": [], "trunk": [], "split": []}
        done, drawn = {}, [(m, tri) for path in car.meshes[:2] for m, tri in found[path] if "WIND" not in m and "GLASS" not in m]
        views = {name: view(car_id, drawn, name) for name in ("seat_side", "seat_top", "trunk_side", "trunk_top", "all_side", "all_top")}
        for at, (key, spread) in sorted(cargo_layout.layout(car_id).items(), key=lambda row: row[1]):
            first, solids = 0, []
            for zone, count in spread:
                way = (key, zone, first, count)
                first += count
                if way not in done:
                    pieces = places.arrange(car_id, *way)
                    done[way] = [s for piece in pieces for s in piece]
                    box = np.array(shapes.bounds(done[way]))
                    pressed, hit = (depth(p[((p > box[:, 0]) & (p < box[:, 1])).all(1)], done[way]) for p in points[zone])
                    ok = pressed <= SEAT_SINK and hit <= HARD_LIMIT
                    bad += not ok
                    print(f"{car_id}  {key:18s} {zone:5s} {count} of {len(objects.shape(key).pieces)}  padding {pressed * 100:4.1f} cm  rest {hit * 100:4.1f} cm  "
                          + " ".join(f"{a:.2f}..{b:.2f}" for a, b in box) + ("" if ok else "   <-- DOES NOT FIT"))
                solids += done[way]
            kind, name = (spread[0][0],) * 2 if len(spread) == 1 else ("split", "all")
            line = " + ".join(f"{count} {zone}" for zone, count in spread)
            for side in ("side", "top"):
                tiles[kind].append((views[f"{name}_{side}"].copy_with(solids), names[key], line))
        print(f"{car_id}: {len(done)} placements checked, {bad} do not fit")
        for kind, columns in (("seat", 8), ("trunk", 8), ("split", 4)):
            if tiles[kind]:
                sheet(tiles[kind], columns, f"{car_id}, {kind}: each load from the side (front of the car to the right) and from above (front up)").save(out / f"{car_id}_{kind}.png")
    print("pictures in", out)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
