"""
The cargo objects: simple shapes of our own, one for each load on the courier board.

`shape(key)` gives an object in its own space: metres, y up, the origin at the center of its
floor, its back towards -z. It knows nothing of cars or of how it gets shown; where it stands
is data in make_cargo.py (`Place`, `pose`). An object is a list of solids, each a convex body
with one colour. `lean` tips an object back by so many degrees where it has a backrest.
The functions below may draw anywhere, `shape` moves the result to the origin.

To change an object, edit its function and run tools/make_cargo.py again.
"""

import math
from pathlib import Path
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.cargo import CARGO_SPECS  # noqa: E402
from backend.visible_cargo import OBJECTS  # noqa: E402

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
    solids: list
    shown: int = 1  # pieces you can see; the rest of the load is in the closed trunk
    lean: float = 0.0
    small: bool = False  # drawn smaller than its liters: the real thing is too big for a seat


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


# ---- things made of them --------------------------------------------------------------

def carton(w, h, d, x=0.0, y=0.0, z=0.0, color="cardboard", tape="tape"):
    """A closed box with a strip of tape over the top and down both ends."""
    return (box(color, w, h, d, x, y, z) + box(tape, 0.05, 0.002, d + 0.004, x, y + h, z - 0.002)
            + box(tape, 0.05, 0.06, 0.002, x, y + h - 0.06, z + d) + box(tape, 0.05, 0.06, 0.002, x, y + h - 0.06, z - 0.002))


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


# ---- the objects ----------------------------------------------------------------------

def brake_pads():
    out = tray("red", 0.30, 0.07, 0.20)
    for x in (-0.072, 0.072):
        for z in (0.018, 0.104):
            out += box("steel", 0.125, 0.030, 0.074, x, 0.045, z) + box("rubber", 0.115, 0.024, 0.062, x, 0.075, z + 0.006)
    return Shape(out)


def wiring():
    out = tray("grey", 0.34, 0.06, 0.30)
    for i, (color, r) in enumerate((("black", 0.135), ("orange", 0.125), ("black", 0.130), ("blue", 0.118))):
        out += ring(color, r, 0.026, 0.0, 0.010 + i * 0.024, 0.15, sides=14)
    for x, color in ((-0.03, "white"), (0.03, "yellow")):
        out += box(color, 0.035, 0.022, 0.055, x, 0.010, 0.12) + box("black", 0.012, 0.012, 0.05, x, 0.014, 0.17)
    return Shape(out)


def wheel_nuts():
    out = tray("black", 0.23, 0.035, 0.15)
    for i, color in enumerate(("red", "blue", "red", "blue")):
        x, z = (-0.055, 0.055)[i % 2], (0.042, 0.108)[i // 2]
        out += can(color, 0.032, 0.030, x, 0.010, z, sides=6) + can("steel", 0.020, 0.022, x, 0.040, z, sides=10)
    return Shape(out)


def dampers():
    out = tray("black", 0.20, 0.05, 0.40)
    for x in (-0.048, 0.048):
        out += can("gold", 0.026, 0.17, x, 0.040, 0.02, "z", 10) + can("steel", 0.010, 0.16, x, 0.040, 0.19, "z", 8)
        out += can("black", 0.024, 0.03, x, 0.040, 0.345, "z", 10)
        for i in range(6):
            out += ring("yellow", 0.040, 0.012, x, 0.042, 0.135 + i * 0.030, "z", 10)
    return Shape(out)


def brake_fluid():
    out = slats(0.34, 0.15, 0.26, 2)
    for i in range(4):
        for j in range(3):
            out += bottle("white", "red", 0.032, 0.19, -0.114 + i * 0.076, 0.012, 0.052 + j * 0.076)
    return Shape(out)


def brackets():
    out = carton(0.32, 0.10, 0.52)
    for x in (-0.085, 0.085):
        out += box("steel", 0.06, 0.008, 0.40, x, 0.102, 0.06) + box("steel", 0.008, 0.045, 0.40, x - 0.026, 0.110, 0.06)
        for z in (0.12, 0.26, 0.40):
            out += can("black", 0.011, 0.004, x + 0.008, 0.110, z, sides=8)
    for z in (0.16, 0.34):
        out += box("orange", 0.324, 0.004, 0.02, 0, 0.156, z)
        for sx in (-1, 1):
            out += box("orange", 0.004, 0.156, 0.02, sx * 0.162, 0.0, z)
    return Shape(out)


def bolt_case():
    return Shape(case("blue", 0.25, 0.072, 0.18))


def espresso():
    out = tray("green", 0.36, 0.14, 0.28, wall=0.012)
    for x in (-0.11, 0.0):
        out += can("steel", 0.052, 0.21, x, 0.012, 0.075, sides=12) + can("black", 0.040, 0.05, x, 0.222, 0.075, sides=12)
    for i, x in enumerate((-0.125, -0.035, 0.055)):
        for k in range(3):
            out += can("white", 0.026, 0.085, x, 0.012 + k * 0.034, 0.205, sides=10, top=0.036)
        out += can("leather", 0.0365, 0.010, x, 0.163, 0.205, sides=10)
    out += box("leather", 0.075, 0.19, 0.22, 0.125, 0.012, 0.03) + box("gold", 0.077, 0.05, 0.10, 0.125, 0.09, 0.09)
    return Shape(out)


def passes():
    out = box("white", 0.24, 0.016, 0.17)
    for x, color, angle in ((-0.065, "red", 8), (0.0, "blue", -6), (0.065, "yellow", 14)):
        badge = box(color, 0.052, 0.004, 0.080, 0, 0, -0.04) + box("white", 0.040, 0.001, 0.045, 0, 0.004, -0.015)
        strap = box(color, 0.010, 0.003, 0.050, 0.010, 0, 0.040) + box(color, 0.010, 0.003, 0.050, -0.010, 0, 0.040)
        out += move(turn(badge + strap, "y", angle), x, 0.016, 0.062)
    return Shape(out)


def catering():
    out = []
    for i in range(2):
        y = i * 0.205
        out += box("white", 0.36, 0.155, 0.40, 0, y, 0) + box("light_blue", 0.372, 0.035, 0.412, 0, y + 0.155, -0.006)
        out += box("black", 0.12, 0.022, 0.012, 0, y + 0.09, 0.40) + box("light_blue", 0.10, 0.030, 0.002, 0, y + 0.03, 0.40)
    return Shape(out, shown=2)


def garment_bag():
    out = (box("navy", 0.36, 0.60, 0.07) + box("navy", 0.26, 0.05, 0.06, 0, 0.60, 0.005)
           + box("steel", 0.008, 0.52, 0.004, 0, 0.04, 0.07) + box("white", 0.09, 0.06, 0.003, 0.10, 0.42, 0.07))
    out += ring("steel", 0.024, 0.007, 0, 0.665, 0.032, "z", 10)
    return Shape(out, lean=10, small=True)


def bakery():
    out = []
    for i in range(2):
        y = i * 0.135
        out += tray("grey", 0.36, 0.06, 0.48, y=y, wall=0.010)
        for sx in (-1, 1):
            for z in (0.010, 0.445):
                out += box("grey", 0.025, 0.075, 0.025, sx * 0.1575, y + 0.06, z)
        for j in range(3):
            for k in range(4):
                out += lathe("bread", [(0, 0), (0.046, 0), (0.050, 0.022), (0.030, 0.045), (0, 0.050)],
                             -0.105 + j * 0.105, y + 0.012, 0.075 + k * 0.108, sides=8)
    return Shape(out, shown=2)


def merch():
    w, h, d = 0.34, 0.20, 0.28
    out = box("white", w, h, d) + box("red", 0.04, 0.003, d + 0.006, 0, h, -0.003) + box("red", w + 0.006, 0.003, 0.04, 0, h + 0.001, d / 2 - 0.02)
    for z in (-0.003, d):
        out += box("red", 0.04, h, 0.003, 0, 0, z)
    for sx in (-1, 1):
        out += box("red", 0.003, h, 0.04, sx * (w / 2 + 0.0015), 0, d / 2 - 0.02)
        out += move(turn(box("red", 0.09, 0.012, 0.045, sx * 0.05, 0, -0.0225), "z", sx * 20), 0, h + 0.004, d / 2)
    return Shape(out + box("red", 0.03, 0.022, 0.04, 0, h + 0.003, d / 2 - 0.02))


def oil():
    out = tray("cardboard", 0.34, 0.12, 0.24)
    for i in range(3):
        for j in range(2):
            x, z = -0.108 + i * 0.108, 0.016 + j * 0.106
            out += box("gold", 0.094, 0.175, 0.098, x, 0.009, z) + box("black", 0.096, 0.07, 0.100, x, 0.085, z - 0.001)
            out += can("black", 0.018, 0.028, x + 0.022, 0.184, z + 0.05, sides=8) + box("gold", 0.03, 0.02, 0.05, x - 0.02, 0.184, z + 0.024)
    return Shape(out)


def octane():
    out = []
    for z, color in ((0.135, "blue"), (0.395, "red")):
        out += can(color, 0.125, 0.52, 0, 0, z, sides=16) + ring("black", 0.121, 0.012, 0, 0.516, z, sides=16)
        for y in (0.16, 0.34):
            out += ring(color, 0.134, 0.022, 0, y, z, sides=16)
        out += can("white", 0.022, 0.014, 0.06, 0.52, z, sides=8) + box("yellow", 0.10, 0.09, 0.004, 0, 0.20, z + 0.123)
    return Shape(out, shown=2)


def gauge():
    out = box("yellow", 0.22, 0.045, 0.15) + box("black", 0.16, 0.006, 0.11, 0, 0.045, 0.02)
    out += can("steel", 0.036, 0.018, -0.032, 0.051, 0.075, sides=14) + can("white", 0.030, 0.002, -0.032, 0.069, 0.075, sides=14)
    out += box("red", 0.003, 0.002, 0.026, -0.032, 0.071, 0.075)
    return Shape(out + box("black", 0.085, 0.012, 0.014, 0.034, 0.051, 0.068) + can("steel", 0.010, 0.014, 0.075, 0.051, 0.075, sides=8))


def fuses():
    out = box("grey", 0.24, 0.065, 0.19) + box("black", 0.20, 0.004, 0.15, 0, 0.065, 0.02)
    for i, color in enumerate(("red", "yellow", "blue", "green", "orange", "white")):
        out += box(color, 0.018, 0.020, 0.030, -0.075 + i * 0.030, 0.069, 0.115)
    for x in (-0.06, 0.0, 0.06):
        out += box("white", 0.042, 0.028, 0.042, x, 0.069, 0.045)
    return Shape(out)


def cleaner():
    out = tray("cardboard", 0.33, 0.11, 0.25)
    for i in range(4):
        for j in range(3):
            x, z = -0.114 + i * 0.076, 0.050 + j * 0.076
            out += can("blue", 0.033, 0.200, x, 0.009, z, sides=10) + can("steel", 0.033, 0.015, x, 0.209, z, sides=10, top=0.020)
            out += can("red", 0.018, 0.035, x, 0.224, z, sides=8)
    return Shape(out)


def batteries():
    out = []
    for x in (-0.085, 0.085):
        out += box("black", 0.155, 0.13, 0.19, x) + box("grey", 0.160, 0.022, 0.195, x, 0.13, -0.0025)
        out += can("red", 0.013, 0.020, x - 0.045, 0.152, 0.15, sides=8) + can("blue", 0.013, 0.020, x + 0.045, 0.152, 0.15, sides=8)
        out += box("yellow", 0.10, 0.07, 0.003, x, 0.035, 0.19) + box("grey", 0.11, 0.012, 0.02, x, 0.152, 0.06)
    return Shape(out)


def transponders():
    return Shape(case("orange", 0.36, 0.13, 0.33, "black") + box("white", 0.12, 0.002, 0.07, 0, 0.13, 0.11))


def lens():
    out = case("black", 0.36, 0.15, 0.34)
    for sx in (-1, 1):
        for z in (0.0, 0.28):
            out += box("steel", 0.035, 0.154, 0.035, sx * 0.164, -0.001, z - 0.002)
    out += can("white", 0.045, 0.16, -0.05, 0.195, 0.05, "z", 12) + can("black", 0.052, 0.035, -0.05, 0.195, 0.21, "z", 12)
    return Shape(out + can("black", 0.036, 0.02, -0.05, 0.195, 0.03, "z", 12))


def wristbands():
    out = tray("white", 0.22, 0.045, 0.16)
    for i, color in enumerate(("yellow", "orange", "light_blue", "red", "green", "yellow")):
        x, z = (-0.068, 0.0, 0.068)[i % 3], (0.046, 0.114)[i // 3]
        for k in range(3):
            out += ring(color, 0.032, 0.012, x, 0.009 + k * 0.013, z, sides=10)
    return Shape(out)


def folder():
    out = box("red", 0.26, 0.004, 0.30) + box("white", 0.235, 0.020, 0.285, 0.005, 0.004, 0.008)
    out += box("red", 0.26, 0.004, 0.30, 0, 0.024, 0) + box("red", 0.006, 0.028, 0.30, -0.130, 0, 0)
    return Shape(out + box("white", 0.13, 0.001, 0.06, 0.01, 0.028, 0.19) + box("black", 0.02, 0.003, 0.302, 0.095, 0.027, -0.001))


def satchel():
    out = box("leather", 0.36, 0.26, 0.11) + box("dark_wood", 0.366, 0.17, 0.008, 0, 0.09, 0.11) + box("dark_wood", 0.366, 0.008, 0.118, 0, 0.26, 0)
    for x in (-0.10, 0.10):
        out += box("leather", 0.028, 0.11, 0.004, x, 0.06, 0.118) + box("gold", 0.034, 0.022, 0.006, x, 0.08, 0.120)
    for x in (-0.07, 0.07):
        out += box("dark_wood", 0.018, 0.045, 0.014, x, 0.268, 0.05)
    return Shape(out + box("dark_wood", 0.158, 0.014, 0.014, 0, 0.313, 0.05), lean=10)


def cardboard_box():
    return Shape(carton(0.34, 0.24, 0.28))


def logbook():
    out = box("navy", 0.15, 0.018, 0.21, -0.04) + box("paper", 0.142, 0.012, 0.204, -0.0345, 0.003, 0.004) + box("gold", 0.08, 0.001, 0.03, -0.04, 0.018, 0.13)
    out += ring("steel", 0.020, 0.004, 0.075, 0.002, 0.10, sides=12)
    key = can("black", 0.016, 0.008, 0, 0, 0, sides=8) + box("steel", 0.008, 0.003, 0.050, 0, 0.003, 0.014)
    return Shape(out + move(turn(key, "y", 20), 0.082, 0.003, 0.125) + move(turn(key, "y", -35), 0.066, 0.006, 0.125))


def dispatch():
    out = box("yellow", 0.26, 0.10, 0.19) + box("red", 0.264, 0.022, 0.194, 0, 0.045, -0.002) + box("white", 0.12, 0.001, 0.08, 0.05, 0.10, 0.09)
    return Shape(out + box("black", 0.09, 0.001, 0.004, 0.05, 0.101, 0.15) + box("black", 0.07, 0.001, 0.004, 0.04, 0.101, 0.13)
                 + box("red", 0.05, 0.001, 0.05, -0.08, 0.10, 0.12))


def slick():
    r, w, rim = 0.31, 0.26, 0.215
    out = lathe("rubber", [(rim, 0.0), (r - 0.03, 0.0), (r, 0.03), (r, w - 0.03), (r - 0.03, w), (rim, w)], -w / 2, r, r, "x", 24)
    out += lathe("yellow", [(0.245, 0), (0.262, 0), (0.262, 0.002), (0.245, 0.002)], w / 2, r, r, "x", 24)
    return Shape(out + lathe("yellow", [(0.245, 0), (0.262, 0), (0.262, 0.002), (0.245, 0.002)], -w / 2 - 0.002, r, r, "x", 24), small=True)


def gearbox():
    out = slats(0.36, 0.20, 0.46, 2) + can("steel", 0.135, 0.07, 0, 0.16, 0.05, "z", 16)
    out += can("grey", 0.125, 0.17, 0, 0.16, 0.12, "z", 12, top=0.085) + can("steel", 0.080, 0.11, 0, 0.16, 0.29, "z", 12)
    out += can("grey", 0.030, 0.035, 0, 0.16, 0.40, "z", 10) + box("grey", 0.08, 0.05, 0.10, 0, 0.24, 0.16)
    return Shape(out + can("black", 0.009, 0.07, 0, 0.29, 0.21, sides=8), small=True)


def dinner():
    out = []
    for i in range(2):
        y = i * 0.215
        out += box("red", 0.36, 0.20, 0.40, 0, y, 0) + box("black", 0.364, 0.012, 0.404, 0, y + 0.20, -0.002)
        out += box("black", 0.03, 0.10, 0.004, -0.07, y + 0.08, 0.40) + box("black", 0.03, 0.10, 0.004, 0.07, y + 0.08, 0.40)
        out += box("black", 0.17, 0.02, 0.016, 0, y + 0.08, 0.40) + box("white", 0.10, 0.05, 0.002, 0, y + 0.125, 0.40)
    pot = can("steel", 0.125, 0.10, 0, 0.43, 0.20, sides=16) + can("steel", 0.13, 0.012, 0, 0.53, 0.20, sides=16) + can("black", 0.018, 0.025, 0, 0.542, 0.20, sides=8)
    return Shape(out + pot, shown=2, small=True)


def lounge():
    out = []
    for i, color in enumerate(("green", "orange")):
        z = i * 0.095
        out += box(color, 0.32, 0.30, 0.018, 0, 0.36, z + 0.030) + box(color, 0.32, 0.20, 0.018, 0, 0.09, z + 0.050)
        for sx in (-1, 1):
            out += box("steel", 0.018, 0.70, 0.018, sx * 0.170, 0.0, z + 0.010) + box("steel", 0.018, 0.52, 0.018, sx * 0.170, 0.0, z + 0.055)
            out += box("wood", 0.022, 0.020, 0.075, sx * 0.170, 0.52, z + 0.005)
        out += box("steel", 0.322, 0.016, 0.016, 0, 0.02, z + 0.011) + box("steel", 0.322, 0.016, 0.016, 0, 0.684, z + 0.011)
    return Shape(out, shown=2, lean=10, small=True)


def compressor():
    out = lathe("red", [(0, 0), (0.09, 0.0), (0.12, 0.03), (0.12, 0.43), (0.09, 0.46), (0, 0.46)], 0, 0.155, 0.02, "z", 16)
    out += box("black", 0.20, 0.035, 0.03, 0, 0.0, 0.08) + box("black", 0.20, 0.035, 0.03, 0, 0.0, 0.38)
    out += box("steel", 0.18, 0.012, 0.30, 0, 0.27, 0.10)
    out += can("grey", 0.060, 0.16, 0, 0.342, 0.10, "z", 12) + box("black", 0.09, 0.10, 0.08, 0, 0.282, 0.29)
    for i in range(4):
        out += box("steel", 0.11, 0.006, 0.10, 0, 0.30 + i * 0.022, 0.28)
    for sx in (-1, 1):
        out += can("black", 0.070, 0.035, sx * 0.1475 - 0.0175, 0.070, 0.11, "x", 14)
    return Shape(out + can("white", 0.024, 0.012, 0.06, 0.32, 0.385, "z", 10) + box("steel", 0.02, 0.05, 0.02, 0.06, 0.27, 0.37), small=True)


def washer_fluid():
    out = []
    for x in (-0.124, 0.0, 0.124):
        out += canister("light_blue", "white", 0.118, 0.46, 0.40, x) + box("white", 0.10, 0.16, 0.002, x, 0.12, 0.40)
    return Shape(out, shown=3)


def banners():
    out = []
    spots = ((-0.09, 0.05, "white"), (0.0, 0.05, "red"), (0.09, 0.05, "white"), (-0.045, 0.128, "blue"), (0.045, 0.128, "yellow"))
    for x, z, color in spots:
        out += can(color, 0.043, 0.74, x, 0.01, z, sides=12) + can("cardboard", 0.022, 0.76, x, 0.0, z, sides=10)
    for y in (0.18, 0.56):
        out += box("black", 0.20, 0.02, 0.004, 0, y, 0.003) + box("black", 0.12, 0.02, 0.004, 0, y, 0.171)
    return Shape(out, shown=5, lean=10, small=True)


def generator():
    out = box("yellow", 0.28, 0.16, 0.38, 0, 0.045, 0.03) + box("black", 0.26, 0.05, 0.34, 0, 0.205, 0.05)
    for sx in (-1, 1):
        x = sx * 0.16
        out += box("black", 0.022, 0.36, 0.022, x, 0, 0.0) + box("black", 0.022, 0.36, 0.022, x, 0, 0.418)
        out += box("black", 0.022, 0.022, 0.396, x, 0.0, 0.022) + box("black", 0.022, 0.022, 0.44, x, 0.36, 0.0)
        out += box("black", 0.02, 0.022, 0.384, sx * 0.145, 0.06, 0.028)
    for z in (0.0, 0.418):
        out += box("black", 0.298, 0.022, 0.022, 0, 0.36, z) + box("black", 0.298, 0.022, 0.022, 0, 0.0, z)
    out += box("grey", 0.22, 0.10, 0.006, 0, 0.075, 0.41) + can("red", 0.016, 0.005, -0.07, 0.15, 0.416, "z", 8)
    for x in (-0.02, 0.05):
        out += can("blue", 0.022, 0.006, x, 0.12, 0.416, "z", 10)
    return Shape(out + can("steel", 0.030, 0.015, 0.06, 0.255, 0.20, sides=10), small=True)


def drum_kit():
    r = 0.185
    out = can("red", r, 0.22, 0, r + 0.004, 0.01, "z", 20) + can("white", r - 0.012, 0.002, 0, r + 0.004, 0.23, "z", 20)
    out += ring("steel", r + 0.004, 0.014, 0, r + 0.004, 0.004, "z", 20) + ring("steel", r + 0.004, 0.014, 0, r + 0.004, 0.222, "z", 20)
    y = 2 * r + 0.012
    out += can("red", 0.12, 0.11, 0, y, 0.125, sides=16) + can("white", 0.118, 0.002, 0, y + 0.11, 0.125, sides=16)
    out += ring("steel", 0.126, 0.012, 0, y + 0.10, 0.125, sides=16) + ring("steel", 0.126, 0.012, 0, y, 0.125, sides=16)
    cymbal = lathe("gold", [(0, 0), (0.14, 0), (0.14, 0.003), (0.07, 0.016), (0, 0.022)], sides=16)
    out += move(turn(cymbal, "x", 8), 0, y + 0.135, 0.125)
    return Shape(out, shown=3, small=True)


def manuals():
    out = tray("cardboard", 0.34, 0.17, 0.30)
    z = 0.016
    for i, (color, d) in enumerate((("blue", 0.040), ("red", 0.030), ("white", 0.024), ("green", 0.045), ("navy", 0.035), ("yellow", 0.026), ("red", 0.040), ("grey", 0.022))):
        h = 0.205 + 0.012 * (i % 3)
        out += box(color, 0.30, h, d, 0, 0.009, z) + box("paper", 0.28, 0.002, d - 0.008, 0, 0.009 + h, z + 0.004)
        z += d + 0.001
    return Shape(out)


def envelope():
    out = box("cardboard", 0.23, 0.010, 0.32)
    for sx in (-1, 1):
        out += move(turn(box("tape", 0.135, 0.001, 0.004, 0, 0, -0.002), "y", sx * 35), sx * 0.056, 0.010, 0.275)
    return Shape(out + can("red", 0.016, 0.004, 0, 0.010, 0.236, sides=10))


def package():
    w, h, d = 0.32, 0.14, 0.26
    out = box("black", w, h, d)
    for x in (-0.09, 0.09):
        out += box("paper", 0.008, 0.004, d + 0.008, x, h, -0.004)
        for z in (-0.004, d):
            out += box("paper", 0.008, h, 0.004, x, 0, z)
    out += box("paper", w + 0.008, 0.004, 0.008, 0, h + 0.002, 0.126)
    for sx in (-1, 1):
        out += box("paper", 0.004, h, 0.008, sx * (w / 2 + 0.002), 0, 0.126)
    return Shape(out)


def crate():
    out = slats(0.36, 0.36, 0.42, 4, lid=True)
    for sx in (-1, 1):
        out += box("black", 0.008, 0.30, 0.04, sx * 0.183, 0.03, 0.19)
    return Shape(out + box("dark_wood", 0.03, 0.014, 0.40, -0.12, 0.372, 0.01) + box("dark_wood", 0.03, 0.014, 0.40, 0.12, 0.372, 0.01))


_MAKERS = {"box": cardboard_box}


def shape(key: str) -> Shape:
    """The object, with its origin at the center of its floor."""
    return centered(_MAKERS.get(key, globals().get(key))())


def centered(one: Shape) -> Shape:
    (x0, x1), (y0, _), (z0, z1) = bounds(one.solids)
    return one._replace(solids=move(one.solids, -(x0 + x1) / 2, -y0, -(z0 + z1) / 2))


def bounds(solids):
    points = [p for s in solids for f in s.faces for p in f]
    return [(min(p[i] for p in points), max(p[i] for p in points)) for i in range(3)]


def liters(one: Shape) -> float:
    """Outside size of one shown piece."""
    size = 1000.0
    for low, high in bounds(one.solids):
        size *= high - low
    return size / one.shown


if __name__ == "__main__":
    for title, (name, _) in OBJECTS.items():
        one = shape(name)
        w, h, d = (b - a for a, b in bounds(one.solids))
        tris = sum(len(f) - 2 for s in one.solids for f in s.faces)
        print(f"{name:13s} {w:.2f} x {h:.2f} x {d:.2f} m  {liters(one):5.1f} L of {CARGO_SPECS[title][1]:g}, "
              f"{one.shown} of {CARGO_SPECS[title][0]} shown, {tris} triangles, {len({s.color for s in one.solids})} colors{', small' if one.small else ''}")
