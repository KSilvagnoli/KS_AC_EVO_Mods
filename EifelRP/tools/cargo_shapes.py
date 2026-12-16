"""
Building blocks for the cargo objects in cargo_objects.py: boxes, drums, crates, cases.

Metres, y up, +z to the front, +x to the car's left. An object is made of pieces, a piece of
solids: each a convex body with one color. An object knows nothing of cars or of how it gets
shown; where it stands is data in make_cargo.py.
"""

import math
from typing import NamedTuple

# name: linear red, green, blue, roughness, metalness
COLORS = {
    "cardboard": (0.36, 0.21, 0.10, 0.85, 0),
    "tape": (0.55, 0.40, 0.20, 0.45, 0),
    "paper": (0.72, 0.69, 0.60, 0.90, 0),
    "white": (0.75, 0.76, 0.77, 0.50, 0),
    "wood": (0.42, 0.25, 0.11, 0.80, 0),
    "dark_wood": (0.17, 0.09, 0.04, 0.80, 0),
    "rubber": (0.012, 0.012, 0.013, 0.90, 0),
    "black": (0.018, 0.018, 0.020, 0.55, 0),
    "grey": (0.12, 0.12, 0.13, 0.60, 0),
    "steel": (0.50, 0.51, 0.53, 0.35, 1),
    "gold": (0.72, 0.43, 0.09, 0.35, 1),
    "red": (0.50, 0.018, 0.018, 0.50, 0),
    "orange": (0.80, 0.17, 0.015, 0.50, 0),
    "yellow": (0.80, 0.50, 0.015, 0.50, 0),
    "green": (0.02, 0.17, 0.05, 0.60, 0),
    "blue": (0.015, 0.08, 0.42, 0.50, 0),
    "light_blue": (0.13, 0.40, 0.68, 0.40, 0),
    "navy": (0.015, 0.022, 0.060, 0.95, 0),
    "leather": (0.15, 0.055, 0.020, 0.65, 0),
    "bread": (0.46, 0.21, 0.055, 0.90, 0),
}


class Solid(NamedTuple):
    color: str
    faces: list  # drawn: corners counter-clockwise seen from outside
    inner: list  # not drawn, they only close the body for the fit check


class Shape(NamedTuple):
    pieces: list  # each a list of solids, standing the way they go together
    lean: float = 0.0  # degrees, tipped back where there is a backrest

    @property
    def solids(self):
        return [solid for piece in self.pieces for solid in piece]


def one(solids, lean=0.0):
    return Shape([solids], lean)


def many(pieces, lean=0.0):
    return Shape(list(pieces), lean)


# ---- building blocks ------------------------------------------------------------------

def box(color, w, h, d, x=0.0, y=0.0, z=0.0):
    """w wide, h high, d deep. (x, y, z) is the middle of its lower back edge."""
    a, b, c, e = x - w / 2, x + w / 2, y + h, z + d
    return [Solid(color, [
        [(a, y, e), (b, y, e), (b, c, e), (a, c, e)],
        [(b, y, z), (a, y, z), (a, c, z), (b, c, z)],
        [(b, y, e), (b, y, z), (b, c, z), (b, c, e)],
        [(a, y, z), (a, y, e), (a, c, e), (a, c, z)],
        [(a, c, e), (b, c, e), (b, c, z), (a, c, z)],
        [(a, y, z), (b, y, z), (b, y, e), (a, y, e)],
    ], [])]


AXES = {"y": lambda r, s, t: (r, t, s), "x": lambda r, s, t: (t, s, r), "z": lambda r, s, t: (s, r, t)}


def lathe(color, profile, x=0.0, y=0.0, z=0.0, axis="y", sides=14):
    """Turns a convex outline of (radius, height along the axis) points around `axis`.
    The outline runs counter-clockwise with the radius to the right and the axis up."""
    swap = AXES[axis]
    # half a step off, so that a drum lies on a flat side
    corner = [(math.cos(a), math.sin(a)) for a in (math.tau * (i + 0.5) / sides for i in range(sides + 1))]
    out = []
    for (c0, s0), (c1, s1) in zip(corner, corner[1:]):
        def at(point, c, s):
            px, py, pz = swap(point[0] * c, point[0] * s, point[1])
            return (px + x, py + y, pz + z)
        near = [at(p, c0, s0) for p in profile]
        far = [at(p, c1, s1) for p in profile]
        faces = []
        for i in range(len(profile)):
            j = (i + 1) % len(profile)
            ring = [near[i], near[j], far[j], far[i]]
            ring = [p for k, p in enumerate(ring) if math.dist(p, ring[k - 1]) > 1e-9]
            if len(ring) > 2 and max(profile[i][0], profile[j][0]) > 1e-9:
                faces.append(ring)
        out.append(Solid(color, faces, [near[::-1], far]))
    return [outward(solid) for solid in out]


def outward(solid):
    """The same body with every face turned to the outside."""
    points = [p for face in solid.faces + solid.inner for p in face]
    middle = [sum(p[i] for p in points) / len(points) for i in range(3)]

    def turned(face):
        n = normal(face)
        away = sum(n[i] * (face[0][i] - middle[i]) for i in range(3))
        return face if away >= 0 else face[::-1]
    return Solid(solid.color, [turned(f) for f in solid.faces], [turned(f) for f in solid.inner])


def normal(face):
    """Unit normal of a flat polygon (Newell), (0, 0, 0) when it has no area."""
    n = [0.0, 0.0, 0.0]
    for p, q in zip(face, face[1:] + face[:1]):
        n[0] += (p[1] - q[1]) * (p[2] + q[2])
        n[1] += (p[2] - q[2]) * (p[0] + q[0])
        n[2] += (p[0] - q[0]) * (p[1] + q[1])
    size = math.sqrt(sum(v * v for v in n))
    return tuple(v / size for v in n) if size > 1e-12 else (0.0, 0.0, 0.0)


def bodies(solids):
    """The convex bodies these solids make, each as planes (normal, distance). A drum is many wedges but one body."""
    runs, last = [], None
    for solid in solids:
        sides = [frozenset(tuple(round(v, 6) for v in p) for p in face) for face in solid.inner]
        if last and sides and last[-1] in sides:
            runs[-1].append(solid)
        else:
            runs.append([solid])
        last = sides

    def planes(faces, points):
        out = [(n, sum(a * b for a, b in zip(n, face[0]))) for face in faces for n in [normal(face)] if any(n)]
        return out if all(sum(a * b for a, b in zip(n, p)) < d + 1e-5 for n, d in out for p in points) else None

    for run in runs:
        whole = planes([f for s in run for f in s.faces], [p for s in run for f in s.faces for p in f])
        parts = [whole] if whole else [planes(s.faces + s.inner, [p for f in s.faces for p in f]) for s in run]
        yield from (part for part in parts if part and len(part) > 3)


def seen(solids):
    """The same solids without the faces nobody can see: the underside of the whole object, and
    faces that lie completely against or inside another body. Those only close the body."""
    floor, covers, out = bounds(solids)[1][0], list(bodies(solids)), []
    for solid in solids:
        faces, inner = [], list(solid.inner)
        for face in solid.faces:
            n = normal(face)
            just_outside = [tuple(v + 0.0005 * a for v, a in zip(p, n)) for p in face]
            hidden = (n[1] < -0.99 and all(p[1] < floor + 1e-4 for p in face)) or any(
                all(sum(a * b for a, b in zip(m, p)) <= d + 1e-5 for p in just_outside for m, d in planes) for planes in covers)
            (inner if hidden else faces).append(face)
        out.append(Solid(solid.color, faces, inner))
    return out


def can(color, r, length, x=0.0, y=0.0, z=0.0, axis="y", sides=14, top=None):
    """A cylinder or cone. (x, y, z) is the middle of its first end."""
    return lathe(color, [(0, 0), (r, 0), (r if top is None else top, length), (0, length)], x, y, z, axis, sides)


def ring(color, r, thick, x=0.0, y=0.0, z=0.0, axis="y", sides=12):
    """A thin ring, `r` to its outside, lying at (x, y, z)."""
    t = thick / 2
    return lathe(color, [(r - 2 * t, t), (r - t, 0), (r, t), (r - t, 2 * t)], x, y, z, axis, sides)


def move(solids, x=0.0, y=0.0, z=0.0):
    return change(solids, lambda p: (p[0] + x, p[1] + y, p[2] + z))


def turn(solids, axis, degrees):
    """Around an axis through the origin. x: + tips the top forward. y: + swings the front to the left."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    spin = {"x": lambda p: (p[0], c * p[1] - s * p[2], s * p[1] + c * p[2]),
            "y": lambda p: (c * p[0] + s * p[2], p[1], -s * p[0] + c * p[2]),
            "z": lambda p: (c * p[0] - s * p[1], s * p[0] + c * p[1], p[2])}[axis]
    return change(solids, spin)


def change(solids, how):
    return [Solid(s.color, [[how(p) for p in f] for f in s.faces], [[how(p) for p in f] for f in s.inner]) for s in solids]


def put(solids, x=0.0, y=0.0, z=0.0, spin=0.0):
    return move(turn(solids, "y", spin) if spin else solids, x, y, z)


def upright(solids):
    """A flat thing stood on its near edge: its top side to the front, its far edge down."""
    return turn(solids, "x", 90)


def bounds(solids):
    points = [p for s in solids for f in s.faces for p in f]
    return [(min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)]


# ---- things made of them --------------------------------------------------------------

def carton(w, h, d, x=0.0, y=0.0, z=0.0, color="cardboard", tape="tape"):
    """A closed box with a strip of tape over the top and down both ends."""
    return (box(color, w, h, d, x, y, z) + box(tape, 0.05, 0.002, d + 0.004, x, y + h, z - 0.002)
            + box(tape, 0.05, 0.06, 0.002, x, y + h - 0.061, z + d) + box(tape, 0.05, 0.06, 0.002, x, y + h - 0.061, z - 0.002))


def tray(color, w, h, d, x=0.0, y=0.0, z=0.0, wall=0.008):
    """An open box."""
    return (box(color, w, wall, d, x, y, z) + box(color, w, h - wall, wall, x, y + wall, z)
            + box(color, w, h - wall, wall, x, y + wall, z + d - wall)
            + box(color, wall, h - wall, d - 2 * wall, x - w / 2 + wall / 2, y + wall, z + wall)
            + box(color, wall, h - wall, d - 2 * wall, x + w / 2 - wall / 2, y + wall, z + wall))


def slats(w, h, d, rows, x=0.0, y=0.0, z=0.0, color="wood", post="dark_wood", lid=False):
    """A wooden crate: corner posts and planks with gaps."""
    t = 0.012
    out = box(color, w - 2 * t, t, d - 2 * t, x, y, z + t)
    for sx in (-1, 1):
        for pz in (z + t, z + d - t - 0.025):
            out += box(post, 0.025, h - t, 0.025, x + sx * (w / 2 - t - 0.0125), y + t, pz)
    step = h / rows
    for i in range(rows):
        py, ph = y + i * step, step * 0.80
        out += box(color, w, ph, t, x, py, z) + box(color, w, ph, t, x, py, z + d - t)
        for sx in (-1, 1):
            out += box(color, t, ph, d - 2 * t, x + sx * (w - t) / 2, py, z + t)
    if lid:
        for i in range(4):
            out += box(color, w, t, d / 4 * 0.88, x, y + h, z + d / 4 * (i + 0.06))
    return out


def bottle(color, cap, r, h, x, y, z):
    return (lathe(color, [(0, 0), (r, 0), (r, h * 0.72), (r * 0.45, h * 0.88), (0, h * 0.88)], x, y, z, sides=8)
            + can(cap, r * 0.5, h * 0.12, x, y + h * 0.88, z, sides=8))


def canister(color, cap, w, h, d, x=0.0, y=0.0, z=0.0):
    """A plastic can with a grip on top and a screw cap at the front."""
    body = h * 0.84
    return (box(color, w, body, d, x, y, z) + box(color, w * 0.22, h * 0.10, d * 0.10, x, y + body, z + d * 0.10)
            + box(color, w * 0.22, h * 0.10, d * 0.10, x, y + body, z + d * 0.52)
            + box(color, w * 0.22, h * 0.06, d * 0.52, x, y + h * 0.94, z + d * 0.10)
            + can(cap, min(w, d) * 0.20, h * 0.10, x, y + body, z + d * 0.80, sides=8))


def case(color, w, h, d, trim="steel", x=0.0, y=0.0, z=0.0):
    """A hard case lying flat: two shells, a seam, two latches and a handle at the front."""
    half = (h - 0.006) / 2
    front = z + d - 0.03
    out = (box(color, w, half, d - 0.03, x, y, z) + box(trim, w + 0.004, 0.006, d - 0.026, x, y + half, z - 0.002)
           + box(color, w, half, d - 0.03, x, y + half + 0.006, z))
    for sx in (-1, 1):
        out += box(trim, w * 0.09, h * 0.36, 0.006, x + sx * w * 0.33, y + h * 0.32, front)
        out += box("black", w * 0.05, h * 0.14, 0.026, x + sx * w * 0.16, y + h * 0.43, front)
    return out + box("black", w * 0.37, h * 0.14, 0.012, x, y + h * 0.43, front + 0.018)


def plate(color, outline, h, y=0.0):
    """A convex outline of (x, z) corners, `h` thick."""
    low, high = [(x, y, z) for x, z in outline], [(x, y + h, z) for x, z in outline]
    sides = [[low[i - 1], low[i], high[i], high[i - 1]] for i in range(len(outline))]
    return [outward(Solid(color, [low, high, *sides], []))]


def edges(color, w, h, d, t=0.020):
    """The twelve edges of a box, as bars."""
    out = []
    for x in (-(w - t) / 2, (w - t) / 2):
        for z in (0.0, d - t):
            out += box(color, t, h, t, x, 0.0, z)
        for y in (0.0, h - t):
            out += box(color, t, t, d - 2 * t, x, y, t)
    for z in (0.0, d - t):
        for y in (0.0, h - t):
            out += box(color, w - 2 * t, t, t, 0.0, y, z)
    return out


def grip(color, w, x, y, z, rise=0.040, t=0.014):
    """A carrying handle: two posts and a bar. (x, y, z) is the middle of its lower back edge."""
    out = box(color, w, t, t, x, y + rise - t, z)
    for sx in (-1, 1):
        out += box(color, t, rise - t, t, x + sx * (w - t) / 2, y, z)
    return out


def strap(color, wide, w, h, d, at=0.0, along="z", t=0.003):
    """A strap over a box that stands on the floor with its back at z = 0: its top, then both ends."""
    if along == "z":
        return box(color, wide, t, d + 2 * t, at, h, -t) + box(color, wide, h, t, at, 0.0, d) + box(color, wide, h, t, at, 0.0, -t)
    z = at - wide / 2
    return (box(color, w + 2 * t, t, wide, 0.0, h, z) + box(color, t, h, wide, (w + t) / 2, 0.0, z)
            + box(color, t, h, wide, -(w + t) / 2, 0.0, z))


def flight_case(color, w, h, d, latches=True):
    """A hard case with metal edges."""
    out = edges("steel", w, h, d) + box(color, w - 0.010, h - 0.010, d - 0.010, 0.0, 0.005, 0.005)
    if latches:
        for sx in (-1, 1):
            out += box("steel", 0.050, 0.055, 0.005, sx * w * 0.30, h * 0.5, d - 0.005)
        out += box("black", w * 0.24, 0.030, 0.014, 0.0, h * 0.5, d - 0.005)
    return out
