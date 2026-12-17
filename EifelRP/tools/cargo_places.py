"""
Where the pieces of a load stand in each place of a car, also when only some of them are there.

A place is described by rooms: boxes of free space in the place's own frame (x across, y up from
its floor, z to the front). A load stands as it was drawn when that fits. Otherwise its pieces
go in rows and layers: lowest first, then the fewest rows. Only washer fluid may lie down, and flat
things that need a backrest lie down in a trunk. Four long loads have a spot of their own.

Measured with tools/cargo_fit.py, which also checks every result against the car's own meshes.
"""

from __future__ import annotations

from typing import NamedTuple

import cargo_objects as objects
import cargo_shapes as shapes

GAP = 0.004  # between pieces


class Room(NamedTuple):
    """Free space: x from -half to half, then low and high of y and z."""
    half: float
    y: tuple
    z: tuple


class Space(NamedTuple):
    bone: str
    at: tuple  # its origin, as seen from the bone
    tilt: float  # degrees the front is tipped up
    rooms: tuple
    front: float | None  # loads stand against this z; None: against z = 0, the backrest


# MX-5 NA. The seat is open above: the model of the car has no roof. Its rooms only keep clear of the windshield
# frame, the doors and the driver. The trunk is measured with its lid closed, which belongs to the body.
SPACES = {"mazda_mx5_na": {
    "seat": Space("COCKPIT_HR", (-0.354, 0.285, -0.385), 14.0, (
        Room(0.20, (0, 1.02), (0, 0.50)), Room(0.20, (0, 0.88), (0, 0.53)), Room(0.20, (0, 0.66), (0, 0.62)), Room(0.245, (0, 1.0), (0, 0.15)),
    ), None),
    "trunk": Space("COCKPIT_HR", (0.0, 0.38, 0.0), 0.0, (
        Room(0.25, (0, 0.440), (-1.79, -1.305)), Room(0.31, (0, 0.434), (-1.79, -1.305)), Room(0.36, (0, 0.429), (-1.79, -1.305)),
        Room(0.40, (0, 0.430), (-1.76, -1.305)), Room(0.44, (0, 0.428), (-1.74, -1.305)), Room(0.48, (0, 0.425), (-1.72, -1.305)),
        Room(0.505, (0, 0.427), (-1.70, -1.305)),
    ), -1.305),
}}


def inside(box, rooms) -> bool:
    """Is the whole box free space? Rooms may lie side by side."""
    (x0, x1), ys, zs = box
    half = max(abs(x0), abs(x1))
    rooms = [room for room in rooms if room.half >= half - 1e-6]

    def cuts(span, edges):
        return [span[0], *sorted(e for e in edges if span[0] + 1e-6 < e < span[1] - 1e-6), span[1]]
    ycut, zcut = cuts(ys, [e for r in rooms for e in r.y]), cuts(zs, [e for r in rooms for e in r.z])
    return all(any(r.y[0] - 1e-6 <= y0 and y1 <= r.y[1] + 1e-6 and r.z[0] - 1e-6 <= z0 and z1 <= r.z[1] + 1e-6 for r in rooms)
               for y0, y1 in zip(ycut, ycut[1:]) for z0, z1 in zip(zcut, zcut[1:]))


def settle(pieces, space: Space):
    """The group in the middle, on the floor, against the backrest or the front wall."""
    (x0, x1), (y0, _), (z0, z1) = shapes.bounds([s for p in pieces for s in p])
    dz = -z0 if space.front is None else space.front - z1
    return [shapes.move(piece, -(x0 + x1) / 2, -y0, dz) for piece in pieces]


def fits(pieces, space: Space) -> bool:
    return all(inside(shapes.bounds(piece), space.rooms) for piece in pieces)


def stands(pieces) -> bool:
    """Does every piece stand on the floor or on most of another piece?"""
    boxes = [shapes.bounds(piece) for piece in pieces]
    floor = min(b[1][0] for b in boxes)

    def shared(a, b):
        return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    for box in boxes:
        (x, y, z), area = box, (box[0][1] - box[0][0]) * (box[2][1] - box[2][0])
        held = sum(shared(x, u) * shared(z, w) for u, v, w in boxes if abs(v[1] - y[0]) < 0.02)
        if y[0] > floor + 0.005 and held < 0.6 * area:
            return False
    return True


def spin(pieces, degrees):
    return [shapes.turn(piece, "y", degrees) for piece in pieces] if degrees else pieces


def rows(pieces, space: Space):
    """The pieces, all about the same size, in `across` by `deep` columns. The best way that fits, or None."""
    pieces = [shapes.move(p, *(-(a + b) / 2 if i != 1 else -a for i, (a, b) in enumerate(shapes.bounds(p)))) for p in pieces]
    w, h, d = (max(b - a for a, b in (shapes.bounds(p)[i] for p in pieces)) + GAP for i in range(3))
    best = None
    for across in range(1, len(pieces) + 1):
        for deep in range(1, -(-len(pieces) // across) + 1):
            layers = -(-len(pieces) // (across * deep))
            out = []
            for i, piece in enumerate(pieces):
                layer, spot = divmod(i, across * deep)
                in_layer = min(across * deep, len(pieces) - layer * across * deep)
                row, column = divmod(spot, across)
                in_row = min(across, in_layer - row * across)
                below = layer * (h - GAP + 0.0005)
                # an upper layer keeps to the columns under it, so it always stands on something
                shift = (across - in_row) * w / 2 if layer == 0 or (across - in_row) % 2 == 0 else 0.0
                out.append(shapes.move(piece, (column - (across - 1) / 2) * w + shift, below, (-row if space.front is not None else row) * d))
            out = settle(out, space)
            if fits(out, space) and stands(out):
                score = (layers, across * deep * w * d, deep)
                if best is None or score < best[0]:
                    best = score, out
    return best and best[1]


def long_load(key: str, pieces, zone: str, space: Space):
    """Loads that only go in one way."""
    if key in ("banner_pair", "splitter") and zone == "seat":  # on end against the backrest
        out = settle([shapes.turn(piece, "z", 90) for piece in pieces], space)
        if key == "banner_pair":
            return out
        # clear of the belt buckle, its edge on the bolsters
        return [shapes.move(piece, -0.006, 0.05, 0.06) for piece in settle(spin(out, 90), space)]
    if key == "chair" and zone == "seat":  # wider than the cushion: it rides on the bolsters
        return [shapes.move(piece, -0.046, 0.05, 0.09) for piece in settle(pieces, space)]
    if zone != "trunk":
        return None
    if key == "banner_pair":
        rolls = [settle([piece], space)[0] for piece in pieces]
        return [rolls[0], *(shapes.move(roll, 0, 0.183, -0.157) for roll in rolls[1:])]
    if key == "splitter":  # its straight edge against the front wall
        return settle(spin(pieces, 180), space)
    if key == "octane_four" and len(pieces) == 4:  # three across and one between them, behind
        drums = [settle([piece], space)[0] for piece in pieces]
        return [shapes.move(d, x, 0, z) for d, (x, z) in zip(drums, ((-0.258, 0), (0, 0), (0.258, 0), (0.129, -0.2245)))]
    if key == "chair":  # flat on its back, its front end up on the step over the tank
        flat = shapes.turn([s for p in pieces for s in p], "x", 90)
        flat = shapes.turn(shapes.turn(flat, "y", 90), "x", -10)
        (x0, x1), (y0, _), (_, z1) = shapes.bounds(flat)
        return [shapes.move(flat, -(x0 + x1) / 2, 0.006 - y0, -1.212 - z1)]
    return None


def arrange(car: str, key: str, zone: str, first: int, count: int):
    """`count` pieces of the load, from number `first`, as solids seen from the place's bone. None: no way found."""
    space, thing = SPACES[car][zone], objects.shape(key)
    pieces = [shapes.seen(piece) for piece in thing.pieces]
    pieces = pieces[first : first + count]
    if zone == "trunk" and thing.lean:  # what leans on a backrest lies down here
        turned = [shapes.turn(piece, "x", -90) for piece in pieces] if key != "chair" else pieces
        out = long_load(key, turned, zone, space) or rows(turned, space) or rows(spin(turned, 90), space)
        return out and place(out, space)
    out = long_load(key, pieces, zone, space)
    ways = [pieces, spin(pieces, 90)]
    if key.startswith("washer_fluid"):
        ways.append([shapes.turn(piece, "x", -90) for piece in pieces])
    for way in ways if out is None else ():
        group = settle(way, space)
        if fits(group, space) and stands(group):
            out = group
            break
    if out is None:
        found = [(shapes.bounds([s for p in way for s in p])[1][1], i, way) for i, way in enumerate(rows(w, space) for w in ways) if way]
        out = min(found, key=lambda f: f[:2])[2] if found else None
    return out and place(out, space, (7.0 if key == "chair" else thing.lean) if zone == "seat" else 0.0)


def place(pieces, space: Space, lean: float = 0.0):
    """From the place's own frame to the bone's."""
    return [shapes.move(shapes.turn(piece, "x", -space.tilt - lean), *space.at) for piece in pieces]
