"""
The cargo objects: simple shapes of our own, one for each row of backend/cargo_items.py.

A size is a different thing, not a scaled one. Every piece has its real size: the outside
measures of the pieces together match the pieces and liters in the table, so what you see in
the car is what the contract says. A function returns the pieces the way they stand together;
`lean` tips a piece back by so many degrees where it has a backrest to rest on.

Flat things (an envelope, passes, a folder) stand upright against the backrest, where the
driver can see them. They are not made bigger than they are.

To change an object, edit its function and run tools/make_cargo.py again.

    python tools/cargo_objects.py      lists every object with its size
"""

from pathlib import Path
import sys

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
from cargo_shapes import (  # noqa: E402
    Shape, bottle, bounds, box, can, canister, carton, case, change, edges, flight_case, grip, lathe, many, move, one,
    plate, put, ring, seen, slats, strap, tray, turn, upright,
)
from backend.cargo_items import LOADS  # noqa: E402

SIZE_MATCH = (0.8, 1.25)  # outside size of the pieces against the liters in the table


# ---- to garages -----------------------------------------------------------------------

def brake_pad(x, y, z):
    return box("steel", 0.125, 0.030, 0.074, x, y, z) + box("rubber", 0.115, 0.024, 0.062, x, y + 0.030, z + 0.006)


def brake_pads_axle():
    out = tray("red", 0.16, 0.05, 0.19)
    for z in (0.016, 0.100):
        out += brake_pad(0, 0.040, z)
    return one(out)


def brake_pads():
    out = tray("red", 0.30, 0.07, 0.20)
    for x in (-0.072, 0.072):
        for z in (0.018, 0.104):
            out += box("steel", 0.125, 0.030, 0.074, x, 0.045, z) + box("rubber", 0.115, 0.024, 0.062, x, 0.075, z + 0.006)
    return one(out)


def brake_pads_crate():
    out = slats(0.36, 0.15, 0.27, 2)
    for i, x in enumerate((-0.108, 0.0, 0.108)):
        for j, z in enumerate((0.020, 0.138)):
            out += box(("red", "black")[(i + j) % 2], 0.100, 0.165, 0.110, x, 0.026, z)
            out += box("white", 0.060, 0.002, 0.050, x, 0.191, z + 0.030) + box("steel", 0.102, 0.012, 0.112, x, 0.165, z - 0.001)
    return one(out)


def wiring_loom():
    out = box("cardboard", 0.20, 0.004, 0.20)
    for i, (color, r) in enumerate((("black", 0.088), ("orange", 0.080), ("black", 0.085))):
        out += ring(color, r, 0.022, 0.0, 0.004 + i * 0.020, 0.10, sides=14)
    for spin, color in ((20, "white"), (-25, "yellow")):
        plug = box("black", 0.014, 0.012, 0.045, 0, 0.004, 0) + box(color, 0.030, 0.020, 0.036, 0, 0.004, 0.045)
        out += put(plug, 0.0, 0.0, 0.085, spin)
    return one(out)


def wiring():
    out = tray("grey", 0.34, 0.06, 0.30)
    for i, (color, r) in enumerate((("black", 0.135), ("orange", 0.125), ("black", 0.130), ("blue", 0.118))):
        out += ring(color, r, 0.026, 0.0, 0.010 + i * 0.024, 0.15, sides=14)
    for x, color in ((-0.03, "white"), (0.03, "yellow")):
        out += box(color, 0.035, 0.022, 0.055, x, 0.010, 0.12) + box("black", 0.012, 0.012, 0.05, x, 0.014, 0.17)
    return one(out)


def wiring_reels():
    out, y, z = [], 0.150, 0.150
    for x, color in ((-0.090, "orange"), (0.090, "black")):
        out += can("wood", 0.150, 0.014, x - 0.080, y, z, "x", 18) + can("wood", 0.150, 0.014, x + 0.066, y, z, "x", 18)
        out += can(color, 0.118, 0.132, x - 0.066, y, z, "x", 18) + can("steel", 0.022, 0.004, x + 0.080, y, z, "x", 10)
        out += can("steel", 0.022, 0.004, x - 0.084, y, z, "x", 10) + box("white", 0.040, 0.016, 0.020, x, y + 0.090, z + 0.062)
    return one(out)


def wheel_nuts():
    out = tray("black", 0.23, 0.035, 0.15)
    for i, color in enumerate(("red", "blue", "red", "blue")):
        x, z = (-0.055, 0.055)[i % 2], (0.042, 0.108)[i // 2]
        out += can(color, 0.032, 0.030, x, 0.010, z, sides=6) + can("steel", 0.020, 0.022, x, 0.040, z, sides=10)
    return one(out)


def wheel_nuts_case():
    out = tray("blue", 0.32, 0.075, 0.26, wall=0.012) + box("black", 0.294, 0.040, 0.234, 0, 0.013, 0.013)
    for i, (color, r) in enumerate((("red", 0.030), ("blue", 0.026), ("red", 0.022), ("blue", 0.018))):
        x = -0.108 + i * 0.072
        out += can(color, 0.030, 0.026, x, 0.053, 0.060, sides=6) + can("steel", 0.019, 0.020, x, 0.079, 0.060, sides=10)
        out += can("steel", r, 0.045, x, 0.053, 0.135, sides=12) + can("black", r * 0.6, 0.002, x, 0.098, 0.135, sides=6)
    out += box("steel", 0.220, 0.016, 0.016, -0.02, 0.053, 0.205) + can("black", 0.016, 0.030, 0.115, 0.053, 0.213, sides=10)
    return one(out + box("steel", 0.04, 0.03, 0.006, -0.09, 0.03, 0.26) + box("steel", 0.04, 0.03, 0.006, 0.09, 0.03, 0.26))


def wheel_gun():
    out = tray("black", 0.36, 0.11, 0.28, wall=0.012)
    gun = can("red", 0.048, 0.15, 0, 0.075, 0, "z", 14) + can("steel", 0.040, 0.030, 0, 0.075, 0.15, "z", 14, top=0.028)
    gun += can("steel", 0.024, 0.030, 0, 0.075, 0.18, "z", 8) + box("black", 0.038, 0.060, 0.050, 0, 0.120, 0.030)
    out += put(gun + box("red", 0.012, 0.020, 0.020, 0, 0.120, 0.085), -0.085, 0.012, 0.035)
    for i in range(4):
        out += ring("orange", 0.078 - 0.003 * (i % 2), 0.020, 0.080, 0.013 + i * 0.019, 0.15, sides=14)
    out += can("steel", 0.028, 0.055, 0.080, 0.013, 0.15, sides=6)
    for sx in (-1, 1):
        out += box("steel", 0.006, 0.030, 0.09, sx * 0.183, 0.06, 0.095)
    return one(out)


def damper(x, y, z):
    out = (can("gold", 0.026, 0.17, x, y, z, "z", 10) + can("steel", 0.010, 0.155, x, y, z + 0.17, "z", 8)
           + can("black", 0.024, 0.03, x, y, z + 0.325, "z", 10))
    for i in range(6):
        out += ring("yellow", 0.040, 0.012, x, y + 0.002, z + 0.115 + i * 0.030, "z", 10)
    return out


def damper_single():
    return one(tray("black", 0.10, 0.045, 0.38) + damper(0, 0.040, 0.012))


def dampers():
    out = tray("black", 0.20, 0.05, 0.40)
    for x in (-0.048, 0.048):
        out += can("gold", 0.026, 0.17, x, 0.040, 0.02, "z", 10) + can("steel", 0.010, 0.16, x, 0.040, 0.19, "z", 8)
        out += can("black", 0.024, 0.03, x, 0.040, 0.345, "z", 10)
        for i in range(6):
            out += ring("yellow", 0.040, 0.012, x, 0.042, 0.135 + i * 0.030, "z", 10)
    return one(out)


def coilovers():
    out, y, z = slats(0.38, 0.155, 0.48, 2), 0.085, 0.030
    for x in (-0.126, -0.042, 0.042, 0.126):
        out += can("gold", 0.028, 0.21, x, y, z, "z", 10) + can("steel", 0.011, 0.18, x, y, z + 0.21, "z", 8)
        out += can("black", 0.026, 0.03, x, y, z + 0.39, "z", 10)
        out += can("blue", 0.038, 0.012, x, y, z + 0.16, "z", 12) + can("blue", 0.038, 0.012, x, y, z + 0.377, "z", 12)
        for k in range(7):
            out += ring("red", 0.040, 0.013, x, y + 0.001, z + 0.176 + k * 0.028, "z", 10)
    out += box("dark_wood", 0.354, 0.026, 0.030, 0, 0.126, 0.10) + box("dark_wood", 0.354, 0.026, 0.030, 0, 0.126, 0.425)
    return one(out)


def brake_fluid_pair():
    out = tray("cardboard", 0.172, 0.060, 0.090, wall=0.004)
    for x in (-0.041, 0.041):
        out += bottle("white", "red", 0.039, 0.19, x, 0.005, 0.045) + box("yellow", 0.030, 0.050, 0.004, x, 0.075, 0.079)
    return one(out)


def brake_fluid_crate():
    out = slats(0.34, 0.15, 0.26, 2)
    for i in range(4):
        for j in range(3):
            out += bottle("white", "red", 0.032, 0.19, -0.114 + i * 0.076, 0.012, 0.052 + j * 0.076)
    return out


def brake_fluid():
    return one(brake_fluid_crate())


def brake_fluid_stack():
    return many(put(brake_fluid_crate(), 0, i * 0.203, 0) for i in range(2))


def bracket_bag():
    out = lathe("leather", [(0, 0), (0.072, 0), (0.088, 0.025), (0.084, 0.078), (0.050, 0.105), (0, 0.105)], 0, 0, 0.088, sides=10)
    out += ring("wood", 0.056, 0.012, 0, 0.096, 0.088, sides=10) + box("white", 0.05, 0.030, 0.004, 0, 0.040, 0.168)
    for x, z, spin in ((-0.02, 0.070, 15), (0.020, 0.085, -20)):
        out += put(box("steel", 0.032, 0.055, 0.005) + box("steel", 0.032, 0.005, 0.022, 0, 0.050, 0.005), x, 0.095, z, spin)
    return one(out)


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
    return one(out)


def splitter():
    """Half a front splitter with its brackets strapped on top."""
    blade = [(-0.49, 0.0), (0.49, 0.0), (0.49, 0.28), (0.36, 0.41), (0.12, 0.466), (-0.12, 0.466), (-0.36, 0.41), (-0.49, 0.28)]
    out = plate("cardboard", blade, 0.012) + plate("black", [(x * 0.98, z * 0.98 + 0.004) for x, z in blade], 0.030, 0.012)
    out += carton(0.40, 0.085, 0.26, -0.18, 0.042, 0.08)
    for x in (0.14, 0.24, 0.34):
        out += box("steel", 0.05, 0.008, 0.28, x, 0.042, 0.06) + box("steel", 0.008, 0.060, 0.28, x - 0.021, 0.050, 0.06)
    for x in (-0.30, -0.06):
        out += box("orange", 0.025, 0.003, 0.28, x, 0.127, 0.07)
        for z in (0.067, 0.347):
            out += box("orange", 0.025, 0.088, 0.003, x, 0.042, z)
    return one(out)


def bolt_case():
    return one(case("blue", 0.25, 0.072, 0.18))


def bolt_tower():
    out = []
    for i, color in enumerate(("blue", "red", "grey")):
        out += move(case(color, 0.25, 0.072, 0.18), 0, i * 0.074, 0)
    for x in (-0.100, 0.100):
        out += box("orange", 0.016, 0.003, 0.153, x, 0.220, -0.004) + box("orange", 0.016, 0.220, 0.003, x, 0, -0.005)
    return one(out)


def bolt_cabinet():
    w, h, d = 0.36, 0.28, 0.26
    out = box("blue", w, h, d - 0.02) + box("black", w - 0.02, h - 0.02, 0.004, 0, 0.010, d - 0.02)
    for i in range(15):
        x, y = (i % 3 - 1) * 0.111, 0.016 + i // 3 * 0.050
        out += box("grey", 0.105, 0.045, 0.012, x, y, d - 0.016) + box("steel", 0.045, 0.008, 0.006, x, y + 0.012, d - 0.004)
        out += box("white", 0.050, 0.010, 0.001, x, y + 0.028, d - 0.004)
    return one(out + grip("steel", 0.18, 0, h, 0.115))


# ---- to food and event places ---------------------------------------------------------

def cup(x, y, z):
    return (can("white", 0.030, 0.105, x, y, z, sides=10, top=0.040) + can("black", 0.041, 0.010, x, y + 0.105, z, sides=10)
            + can("leather", 0.0385, 0.030, x, y + 0.045, z, sides=10))


def espresso_tray():
    out = tray("cardboard", 0.31, 0.055, 0.19)
    for x in (-0.100, -0.010):
        for z in (0.050, 0.140):
            out += cup(x, 0.009, z)
    return one(out + box("leather", 0.085, 0.130, 0.130, 0.098, 0.009, 0.030) + box("gold", 0.087, 0.030, 0.070, 0.098, 0.060, 0.060))


def espresso():
    out = tray("green", 0.36, 0.14, 0.28, wall=0.012)
    for x in (-0.11, 0.0):
        out += can("steel", 0.052, 0.21, x, 0.012, 0.075, sides=12) + can("black", 0.040, 0.05, x, 0.222, 0.075, sides=12)
    for i, x in enumerate((-0.125, -0.035, 0.055)):
        for k in range(3):
            out += can("white", 0.026, 0.085, x, 0.012 + k * 0.034, 0.205, sides=10, top=0.036)
        out += can("leather", 0.0365, 0.010, x, 0.163, 0.205, sides=10)
    out += box("leather", 0.075, 0.19, 0.22, 0.125, 0.012, 0.03) + box("gold", 0.077, 0.05, 0.10, 0.125, 0.09, 0.09)
    return one(out)


def espresso_machine():
    w, d = 0.46, 0.36
    out = box("steel", w, 0.05, d) + box("black", w - 0.04, 0.004, 0.16, 0, 0.05, 0.18) + box("steel", w, 0.27, 0.16, 0, 0.05, 0)
    out += box("steel", w, 0.09, 0.15, 0, 0.23, 0.16) + box("red", w - 0.10, 0.050, 0.004, 0, 0.25, 0.31)
    for x in (-0.11, 0.11):
        out += can("black", 0.034, 0.030, x, 0.200, 0.240, sides=12) + box("black", 0.022, 0.018, 0.110, x, 0.206, 0.250)
        out += can("white", 0.026, 0.055, x, 0.054, 0.240, sides=10, top=0.034)
    for x in (-0.205, 0.205):
        out += can("steel", 0.007, 0.140, x, 0.090, 0.290, sides=8) + can("black", 0.016, 0.014, x, 0.268, 0.311, "z", 8)
        out += box("steel", 0.006, 0.045, 0.30, x * 1.10, 0.320, 0.005)
    for i in range(5):
        for z in (0.06, 0.15):
            out += can("white", 0.026, 0.045, -0.15 + i * 0.075, 0.321, z, sides=10, top=0.034)
    return one(out)


def badge(color):
    out = box(color, 0.052, 0.004, 0.080, 0, 0, -0.04) + box("white", 0.040, 0.001, 0.045, 0, 0.004, -0.010)
    return out + box(color, 0.010, 0.003, 0.050, 0.010, 0, -0.09) + box(color, 0.010, 0.003, 0.050, -0.010, 0, -0.09)


def passes():
    """Pinned to a board, so they can be read from the driver's seat."""
    out = box("white", 0.24, 0.014, 0.19)
    for x, color, angle in ((-0.072, "red", 6), (0.0, "blue", -4), (0.072, "yellow", 7)):
        out += put(badge(color), x, 0.014, 0.120, angle)
    return one(upright(out), lean=8)


def passes_tray():
    out = tray("navy", 0.32, 0.045, 0.22)
    for i, color in enumerate(("red", "blue", "yellow", "green", "red", "blue")):
        x, z = (i % 3 - 1) * 0.100, (0.030, 0.125)[i // 3]
        for k in range(3):
            out += box(color, 0.070, 0.048, 0.006, x, 0.009, z + k * 0.018) + box("white", 0.050, 0.030, 0.001, x, 0.018, z + 0.006 + k * 0.018)
        out += ring(color, 0.016, 0.008, x, 0.009, z + 0.066, sides=10)
    return one(out)


def passes_box():
    out = tray("white", 0.36, 0.07, 0.19)
    for x, color in ((-0.112, "red"), (0.0, "navy"), (0.112, "gold")):
        out += box(color, 0.102, 0.175, 0.150, x, 0.009, 0.020) + box("white", 0.060, 0.060, 0.002, x, 0.095, 0.170)
        out += box("paper", 0.085, 0.018, 0.130, x, 0.184, 0.030) + grip(color, 0.060, x, 0.184, 0.163, rise=0.045, t=0.006)
    return one(out)


def catering_box():
    out = box("white", 0.36, 0.165, 0.42) + box("light_blue", 0.372, 0.035, 0.432, 0, 0.165, -0.006)
    return out + box("black", 0.12, 0.022, 0.012, 0, 0.095, 0.42) + box("light_blue", 0.10, 0.030, 0.002, 0, 0.03, 0.42)


def catering_one():
    return one(catering_box())


def catering_two():
    return many(put(catering_box(), 0, i * 0.204, 0) for i in range(2))


def catering():
    return many(put(catering_box(), x, i * 0.204, 0) for x in (-0.192, 0.192) for i in range(2))


def suit_box():
    out = tray("white", 0.36, 0.075, 0.33) + box("red", 0.32, 0.060, 0.29, 0, 0.009, 0.020)
    out += box("red", 0.14, 0.018, 0.10, 0, 0.069, 0.025) + box("black", 0.05, 0.004, 0.07, 0, 0.087, 0.040)
    for x in (-0.115, 0.115):
        out += box("white", 0.030, 0.003, 0.28, x, 0.069, 0.025)
    out += box("gold", 0.07, 0.003, 0.04, 0.06, 0.069, 0.20) + box("steel", 0.006, 0.004, 0.16, 0, 0.069, 0.14)
    return one(out + box("black", 0.07, 0.020, 0.10, -0.055, 0.069, 0.175))


def garment_bag():
    """Folded over once, so it is as thick as two suits."""
    out = box("navy", 0.36, 0.60, 0.065) + box("navy", 0.358, 0.56, 0.065, 0, 0.0, 0.070) + box("navy", 0.26, 0.04, 0.120, 0, 0.60, 0.005)
    out += box("steel", 0.008, 0.48, 0.004, 0, 0.04, 0.135) + box("white", 0.09, 0.06, 0.003, 0.10, 0.30, 0.135)
    for y in (0.12, 0.42):
        out += box("black", 0.364, 0.022, 0.006, 0, y, 0.1355)
    return one(out + ring("steel", 0.024, 0.007, 0, 0.655, 0.060, "z", 10), lean=10)


def suit_trunk():
    out = flight_case("navy", 0.60, 0.36, 0.35)
    return one(out + box("white", 0.16, 0.002, 0.08, 0, 0.355, 0.15) + box("red", 0.10, 0.001, 0.02, 0, 0.357, 0.18))


def bread_roll(x, y, z):
    return lathe("bread", [(0, 0), (0.046, 0), (0.050, 0.022), (0.030, 0.045), (0, 0.050)], x, y, z, sides=8)


def bakery_bag():
    out = box("cardboard", 0.24, 0.23, 0.13) + box("green", 0.10, 0.07, 0.002, 0, 0.09, 0.13)
    for x, z, top in ((-0.075, 0.045, 0.105), (-0.005, 0.085, 0.075), (0.070, 0.050, 0.095)):
        out += lathe("bread", [(0, 0), (0.028, 0), (0.028, top - 0.02), (0.014, top), (0, top)], x, 0.23, z, sides=8)
        for k in range(3):
            out += box("wood", 0.024, 0.004, 0.010, x, 0.240 + k * 0.018, z + 0.018)
    return one(out)


def bakery_tray():
    out = tray("grey", 0.38, 0.06, 0.50, wall=0.010)
    for sx in (-1, 1):
        for z in (0.010, 0.465):
            out += box("grey", 0.025, 0.085, 0.025, sx * 0.1675, 0.06, z)
    for j in range(3):
        for k in range(4):
            out += bread_roll(-0.112 + j * 0.112, 0.012, 0.075 + k * 0.115)
    return out


def bakery():
    return many(put(bakery_tray(), 0, i * 0.146, 0) for i in range(2))


def bakery_stack():
    return many(put(bakery_tray(), 0, i * 0.146, 0) for i in range(4))


def merch_cap():
    out = tray("white", 0.23, 0.05, 0.24) + strap("red", 0.02, 0.23, 0.05, 0.24, 0.12, "x")[1:] + box("paper", 0.20, 0.030, 0.21, 0, 0.009, 0.015)
    out += lathe("navy", [(0, 0), (0.082, 0), (0.078, 0.040), (0.050, 0.068), (0, 0.076)], 0, 0.040, 0.095, sides=14)
    out += plate("navy", [(-0.070, 0.135), (0.070, 0.135), (0.062, 0.190), (0.030, 0.215), (-0.030, 0.215), (-0.062, 0.190)], 0.006, 0.042)
    return one(out + box("white", 0.050, 0.022, 0.004, 0, 0.056, 0.170) + can("red", 0.008, 0.006, 0, 0.115, 0.095, sides=8))


def gift(color, ribbon, bow=False):
    w, h, d = 0.34, 0.195, 0.28
    out = box(color, w, h, d) + strap(ribbon, 0.04, w, h, d) + strap(ribbon, 0.04, w, h, d, d / 2, "x", 0.004)
    if bow:
        for sx in (-1, 1):
            out += move(turn(box(ribbon, 0.09, 0.012, 0.045, sx * 0.05, 0, -0.0225), "z", sx * 16), 0, h + 0.005, d / 2)
        out += box(ribbon, 0.03, 0.020, 0.04, 0, h + 0.004, d / 2 - 0.02)
    return out


def merch():
    return one(gift("white", "red", True))


def merch_stack():
    return many([gift("navy", "gold"), put(gift("white", "red"), 0, 0.200, 0), put(gift("red", "white", True), 0, 0.400, 0)])


# ---- to gas stations ------------------------------------------------------------------

def oil_can():
    out = box("gold", 0.19, 0.235, 0.115) + box("black", 0.192, 0.11, 0.117, 0, 0.055, -0.001) + box("red", 0.12, 0.035, 0.002, 0, 0.09, 0.116)
    out += box("gold", 0.15, 0.015, 0.090, -0.015, 0.235, 0.012) + can("black", 0.020, 0.034, 0.035, 0.250, 0.057, sides=10)
    return one(out + grip("gold", 0.075, -0.040, 0.250, 0.047, rise=0.034, t=0.016))


def oil_case():
    out = tray("cardboard", 0.34, 0.12, 0.24)
    for i in range(3):
        for j in range(2):
            x, z = -0.108 + i * 0.108, 0.016 + j * 0.106
            out += box("gold", 0.094, 0.175, 0.098, x, 0.009, z) + box("black", 0.096, 0.07, 0.100, x, 0.085, z - 0.001)
            out += can("black", 0.018, 0.028, x + 0.022, 0.184, z + 0.05, sides=8) + box("gold", 0.03, 0.02, 0.05, x - 0.02, 0.184, z + 0.024)
    return out


def oil():
    return one(oil_case())


def oil_stack():
    return many(put(oil_case(), 0, i * 0.213, 0) for i in range(2))


def octane_can():
    out = box("red", 0.21, 0.235, 0.135) + box("red", 0.16, 0.020, 0.115, -0.015, 0.235, 0.010)
    for z in (-0.003, 0.135):
        out += box("red", 0.16, 0.018, 0.003, 0, 0.110, z)
        for y in (0.030, 0.128):
            out += box("red", 0.018, 0.080, 0.003, 0, y, z)
    out += can("black", 0.020, 0.026, 0.044, 0.255, 0.0675, sides=10) + box("yellow", 0.070, 0.050, 0.005, 0.055, 0.165, 0.1345)
    for z in (0.020, 0.107):
        out += grip("red", 0.100, -0.040, 0.255, z, rise=0.030, t=0.012)
    return one(out)


def octane_drum(color):
    """Low enough to stand in a small trunk."""
    out = can(color, 0.124, 0.413, sides=16) + ring("black", 0.120, 0.012, 0, 0.409, 0, sides=16)
    for y in (0.13, 0.27):
        out += ring(color, 0.130, 0.020, 0, y, 0, sides=16)
    return out + can("white", 0.020, 0.012, 0.055, 0.413, 0, sides=8) + box("yellow", 0.09, 0.08, 0.010, 0, 0.165, 0.117)


def octane():
    return many([put(octane_drum("blue"), 0, 0, 0.130), put(octane_drum("red"), 0, 0, 0.390)])


def octane_four():
    spots = (("blue", -0.130, 0.130), ("red", 0.130, 0.130), ("red", -0.130, 0.390), ("green", 0.130, 0.390))
    return many(put(octane_drum(color), x, 0, z) for color, x, z in spots)


def gauge():
    out = box("yellow", 0.22, 0.045, 0.15) + box("black", 0.16, 0.006, 0.11, 0, 0.045, 0.02)
    out += can("steel", 0.036, 0.018, -0.032, 0.051, 0.075, sides=14) + can("white", 0.030, 0.002, -0.032, 0.069, 0.075, sides=14)
    out += box("red", 0.003, 0.002, 0.026, -0.032, 0.071, 0.075)
    return one(out + box("black", 0.085, 0.012, 0.014, 0.034, 0.051, 0.068) + can("steel", 0.010, 0.014, 0.075, 0.051, 0.075, sides=8))


def dial(x, y, z):
    return (can("steel", 0.036, 0.016, x, y, z, sides=14) + can("white", 0.030, 0.002, x, y + 0.016, z, sides=14)
            + box("red", 0.003, 0.002, 0.026, x, y + 0.018, z))


def gauge_case():
    out = tray("yellow", 0.34, 0.085, 0.30, wall=0.012) + box("black", 0.314, 0.050, 0.274, 0, 0.013, 0.013)
    for x in (-0.095, 0.0, 0.095):
        out += dial(x, 0.063, 0.070)
    for i in range(2):
        out += ring("red", 0.050 - i * 0.002, 0.014, -0.085, 0.063 + i * 0.013, 0.205, sides=14)
    out += box("grey", 0.07, 0.025, 0.12, 0.035, 0.063, 0.145) + box("green", 0.045, 0.002, 0.030, 0.035, 0.088, 0.210)
    out += can("steel", 0.006, 0.12, 0.115, 0.076, 0.120, "z", 8) + can("black", 0.013, 0.05, 0.115, 0.076, 0.215, "z", 10)
    return one(out + box("black", 0.12, 0.014, 0.016, 0, 0.040, 0.300))


def inflator():
    """A portable tank you fill tires from."""
    y = 0.140
    out = lathe("blue", [(0, 0), (0.07, 0), (0.115, 0.03), (0.115, 0.33), (0.07, 0.36), (0, 0.36)], -0.18, y, 0.125, "x", 16)
    for x in (-0.10, 0.10):
        out += box("black", 0.030, 0.035, 0.20, x, 0.0, 0.025)
    out += box("white", 0.11, 0.07, 0.010, -0.08, 0.105, 0.232) + can("steel", 0.012, 0.035, 0.11, 0.250, 0.125, sides=8)
    out += can("steel", 0.032, 0.016, 0.11, 0.297, 0.122, "z", 14) + can("white", 0.027, 0.002, 0.11, 0.297, 0.138, "z", 14)
    out += grip("black", 0.16, -0.04, 0.250, 0.115, rise=0.075, t=0.018)
    for i in range(3):
        out += ring("red", 0.058, 0.012, 0.08, y, 0.231 + i * 0.011, "z", 14)
    return one(out)


def fuses():
    out = box("grey", 0.24, 0.065, 0.19) + box("black", 0.20, 0.004, 0.15, 0, 0.065, 0.02)
    for i, color in enumerate(("red", "yellow", "blue", "green", "orange", "white")):
        out += box(color, 0.018, 0.020, 0.030, -0.075 + i * 0.030, 0.069, 0.115)
    for x in (-0.06, 0.0, 0.06):
        out += box("white", 0.042, 0.028, 0.042, x, 0.069, 0.045)
    return one(out)


def fuse_drawers():
    w, h, d = 0.32, 0.19, 0.19
    out = box("grey", w, h, d - 0.02) + box("black", w - 0.016, h - 0.010, 0.004, 0, 0.005, d - 0.02)
    for i, color in enumerate(("red", "yellow", "blue", "green", "orange", "white", "light_blue", "red", "yellow")):
        x, y = (i % 3 - 1) * 0.099, 0.008 + i // 3 * 0.060
        out += box(color, 0.093, 0.054, 0.014, x, y, d - 0.016) + box("black", 0.035, 0.010, 0.008, x, y + 0.014, d - 0.002)
    for i in range(6):
        out += box("white" if i % 2 else "black", 0.030, 0.022, 0.030, -0.10 + i * 0.040, h, 0.06)
    return one(out)


def relay_cabinet():
    w, h, d = 0.36, 0.48, 0.20
    out = box("grey", w, h, d - 0.014) + box("white", w - 0.03, h - 0.03, 0.010, 0, 0.015, d - 0.014)
    out += move(upright(plate("yellow", [(-0.050, 0.086), (0.0, 0.0), (0.050, 0.086)], 0.002)), 0, 0.358, d - 0.004)
    out += box("black", 0.008, 0.032, 0.002, 0, 0.296, d - 0.002) + box("black", 0.008, 0.008, 0.002, 0, 0.281, d - 0.002)
    out += box("steel", 0.018, 0.060, 0.012, 0.140, 0.20, d - 0.004)
    for x, color in ((-0.10, "green"), (-0.06, "orange"), (-0.02, "red")):
        out += can(color, 0.012, 0.010, x, 0.42, d - 0.004, "z", 10)
    for x in (-0.09, 0.0, 0.09):
        out += can("black", 0.018, 0.024, x, h, 0.09, sides=10)
    return one(out, lean=8)


def spray(x, y, z, r=0.033):
    return (can("blue", r, 0.200, x, y, z, sides=10) + can("steel", r, 0.015, x, y + 0.200, z, sides=10, top=r * 0.6)
            + can("red", r * 0.55, 0.035, x, y + 0.215, z, sides=8))


def cleaner_pack():
    out = []
    for x in (-0.031, 0.031):
        for z in (0.031, 0.093):
            out += spray(x, 0.0, z, 0.030)
    for y in (0.045, 0.135):
        out += box("white", 0.126, 0.040, 0.003, 0, y, 0.123) + box("white", 0.126, 0.040, 0.003, 0, y, -0.002)
        for sx in (-1, 1):
            out += box("white", 0.003, 0.040, 0.122, sx * 0.0615, y, 0.001)
    return one(out)


def cleaner_carton():
    out = tray("cardboard", 0.33, 0.11, 0.25)
    for i in range(4):
        for j in range(3):
            out += spray(-0.114 + i * 0.076, 0.009, 0.050 + j * 0.076)
    return out


def cleaner():
    return one(cleaner_carton())


def cleaner_stack():
    return many(put(cleaner_carton(), 0, i * 0.260, 0) for i in range(2))


# ---- to landmarks ---------------------------------------------------------------------

def battery(x, y=0.0, z=0.0, w=0.155, h=0.13, d=0.19):
    out = box("black", w, h, d, x, y, z) + box("grey", w + 0.005, 0.022, d + 0.005, x, y + h, z - 0.0025)
    for sx, color in ((-1, "red"), (1, "blue")):
        out += can(color, 0.013, 0.020, x + sx * w * 0.29, y + h + 0.022, z + d * 0.79, sides=8)
    return out + box("yellow", w * 0.65, h * 0.54, 0.003, x, y + h * 0.27, z + d)


def battery_one():
    return one(battery(0, w=0.14, h=0.12, d=0.13) + grip("grey", 0.10, 0, 0.142, 0.045, rise=0.030, t=0.012))


def batteries():
    out = []
    for x in (-0.085, 0.085):
        out += box("black", 0.155, 0.13, 0.19, x) + box("grey", 0.160, 0.022, 0.195, x, 0.13, -0.0025)
        out += can("red", 0.013, 0.020, x - 0.045, 0.152, 0.15, sides=8) + can("blue", 0.013, 0.020, x + 0.045, 0.152, 0.15, sides=8)
        out += box("yellow", 0.10, 0.07, 0.003, x, 0.035, 0.19) + box("grey", 0.11, 0.012, 0.02, x, 0.152, 0.06)
    return one(out)


def battery_shelf():
    out = box("orange", 0.35, 0.012, 0.20)
    for x in (-0.080, 0.080):
        out += battery(x, 0.012, 0.006, h=0.095, d=0.165)
    for sx in (-1, 1):
        for z in (0.0, 0.185):
            out += box("orange", 0.010, 0.150, 0.015, sx * 0.170, 0.012, z)
    for i, color in enumerate(("green", "green", "red")):
        out += box(color, 0.012, 0.006, 0.003, -0.02 + i * 0.02, 0.003, 0.20)
    return out


def battery_rack():
    return many(put(battery_shelf(), 0, i * 0.163, 0) for i in range(3))


def transponder_pouch():
    soft = [(-0.13, 0.015), (-0.115, 0), (0.115, 0), (0.13, 0.015), (0.13, 0.185), (0.115, 0.20), (-0.115, 0.20), (-0.13, 0.185)]
    out = plate("orange", soft, 0.055) + box("black", 0.24, 0.004, 0.008, 0, 0.055, 0.030) + box("black", 0.014, 0.004, 0.030, 0.10, 0.055, 0.039)
    for x in (-0.07, 0.0, 0.07):
        out += box("black", 0.048, 0.016, 0.075, x, 0.055, 0.080) + box("red", 0.030, 0.002, 0.020, x, 0.071, 0.120)
        out += can("green", 0.004, 0.002, x, 0.071, 0.095, sides=6)
    return one(out + box("black", 0.09, 0.012, 0.012, 0, 0.022, 0.20))


def transponders():
    return one(case("orange", 0.36, 0.13, 0.33, "black") + box("white", 0.12, 0.002, 0.07, 0, 0.13, 0.11))


def timing_rack():
    w, h, d = 0.50, 0.28, 0.34
    out = flight_case("black", w, h, d, latches=False)
    for y, high in ((0.030, 0.067), (0.104, 0.067), (0.178, 0.067)):
        out += box("grey", w - 0.07, high, 0.006, 0, y, d - 0.005)
        for sx in (-1, 1):
            out += box("steel", 0.010, high - 0.02, 0.012, sx * 0.20, y + 0.01, d + 0.001)
    front = d + 0.001
    out += box("green", 0.14, 0.035, 0.002, -0.09, 0.046, front) + box("light_blue", 0.14, 0.040, 0.002, 0.08, 0.191, front)
    for i in range(8):
        out += box(("green", "red")[i in (2, 5)], 0.012, 0.012, 0.002, -0.15 + i * 0.030, 0.131, front)
        out += can("black", 0.009, 0.006, 0.03 + i * 0.018, 0.063, front, "z", 8)
    return one(out + box("black", 0.16, 0.010, 0.010, -0.09, 0.190, front) + box("black", 0.16, 0.010, 0.010, -0.09, 0.218, front))


def lens_tube():
    y = 0.078
    out = can("white", 0.052, 0.060, 0, y, 0.030, "z", 14) + can("white", 0.060, 0.114, 0, y, 0.090, "z", 14, top=0.068)
    out += can("black", 0.074, 0.085, 0, y, 0.210, "z", 16) + can("red", 0.0745, 0.006, 0, y, 0.204, "z", 16)
    out += can("black", 0.046, 0.030, 0, y, 0.0, "z", 14) + can("light_blue", 0.060, 0.002, 0, y, 0.295, "z", 14)
    out += can("black", 0.066, 0.030, 0, y, 0.100, "z", 14)
    return one(out + box("black", 0.030, 0.012, 0.10, 0, 0.0, 0.065) + box("black", 0.022, 0.010, 0.030, 0, 0.012, 0.100))


def lens():
    out = case("black", 0.36, 0.15, 0.34)
    for sx in (-1, 1):
        for z in (0.0, 0.28):
            out += box("steel", 0.035, 0.154, 0.035, sx * 0.164, -0.001, z - 0.002)
    out += can("white", 0.045, 0.16, -0.05, 0.195, 0.05, "z", 12) + can("black", 0.052, 0.035, -0.05, 0.195, 0.21, "z", 12)
    return one(out + can("black", 0.036, 0.02, -0.05, 0.195, 0.03, "z", 12))


def lens_trunk():
    w, h, d = 0.58, 0.27, 0.35
    out = flight_case("black", w, h, d)
    for z, y in ((0.10, h + 0.022), (0.145, h + 0.022), (0.1225, h + 0.060)):
        out += can("steel", 0.020, 0.30, -0.26, y, z, "x", 10) + can("black", 0.017, 0.20, 0.04, y, z, "x", 10) + can("rubber", 0.015, 0.03, 0.235, y, z, "x", 8)
    for x in (-0.08, 0.12):
        out += box("orange", 0.020, 0.003, 0.095, x, h + 0.081, 0.075)
        for z in (0.072, 0.170):
            out += box("orange", 0.020, 0.084, 0.003, x, h, z)
    return one(out + box("white", 0.14, 0.002, 0.07, -0.10, h - 0.005, 0.24))


def wristbands():
    out = tray("white", 0.22, 0.045, 0.16)
    for i, color in enumerate(("yellow", "orange", "light_blue", "red", "green", "yellow")):
        x, z = (-0.068, 0.0, 0.068)[i % 3], (0.046, 0.114)[i // 3]
        for k in range(3):
            out += ring(color, 0.032, 0.012, x, 0.009 + k * 0.013, z, sides=10)
    return one(out)


def wristband_rolls():
    out = tray("white", 0.34, 0.06, 0.24)
    for i, color in enumerate(("yellow", "orange", "light_blue", "red", "green", "yellow")):
        x, z = (i % 3 - 1) * 0.106, (0.064, 0.176)[i // 3]
        out += can(color, 0.050, 0.085, x, 0.009, z, sides=14) + can("cardboard", 0.020, 0.003, x, 0.094, z, sides=10)
    return one(out)


def wristband_carton():
    out = tray("cardboard", 0.36, 0.20, 0.29)
    for i in range(12):
        x, z = (i % 4 - 1.5) * 0.084, 0.055 + i // 4 * 0.090
        color = ("yellow", "orange", "light_blue", "red", "green", "blue", "yellow")[i % 7]
        out += can(color, 0.040, 0.205, x, 0.009, z, sides=10) + can("white", 0.015, 0.003, x, 0.214, z, sides=8)
    return one(out + box("red", 0.10, 0.10, 0.002, 0, 0.05, 0.29))


def folder():
    """Closed, standing up with its label to the front."""
    out = box("red", 0.26, 0.004, 0.30) + box("white", 0.235, 0.020, 0.285, 0.005, 0.004, 0.008)
    out += box("red", 0.26, 0.004, 0.30, 0, 0.024, 0) + box("red", 0.006, 0.020, 0.30, -0.127, 0.004, 0)
    out += box("white", 0.13, 0.001, 0.06, -0.01, 0.028, 0.08) + box("black", 0.02, 0.003, 0.302, 0.095, 0.027, -0.001)
    return one(upright(out), lean=8)


def binder(color):
    out = box(color, 0.26, 0.003, 0.28) + box(color, 0.26, 0.003, 0.28, 0, 0.033, 0) + box(color, 0.26, 0.030, 0.004, 0, 0.003, 0.276)
    out += box("paper", 0.248, 0.026, 0.268, 0, 0.004, 0.004) + box("white", 0.10, 0.020, 0.002, 0, 0.008, 0.28)
    return out + can("steel", 0.008, 0.002, 0.10, 0.018, 0.28, "z", 10)


def binders():
    """Lying on each other with their backs to the front, tied up."""
    out = []
    for i, color in enumerate(("blue", "red", "green")):
        out += put(binder(color), (0.004, -0.004, 0.002)[i], i * 0.037, 0)
    out += box("wood", 0.010, 0.003, 0.288, -0.085, 0.110, -0.004)
    return one(out + box("wood", 0.010, 0.110, 0.003, -0.085, 0, 0.281) + box("wood", 0.010, 0.110, 0.003, -0.085, 0, -0.004))


def document_box():
    out = box("white", 0.34, 0.20, 0.26) + box("white", 0.352, 0.050, 0.272, 0, 0.200, -0.006)
    out += box("black", 0.090, 0.028, 0.002, 0, 0.145, 0.26) + box("red", 0.14, 0.060, 0.002, 0, 0.05, 0.26) + box("paper", 0.10, 0.030, 0.001, 0, 0.065, 0.262)
    for sx in (-1, 1):
        out += box("black", 0.002, 0.028, 0.080, sx * 0.171, 0.145, 0.09)
    return one(out + box("red", 0.02, 0.002, 0.272, -0.10, 0.250, -0.006))


# ---- to your own places ---------------------------------------------------------------

def pouch():
    out = box("leather", 0.30, 0.21, 0.045) + box("dark_wood", 0.304, 0.105, 0.005, 0, 0.108, 0.045) + box("dark_wood", 0.304, 0.005, 0.052, 0, 0.210, -0.001)
    out += box("gold", 0.030, 0.026, 0.005, 0, 0.100, 0.050) + box("white", 0.10, 0.035, 0.002, 0.06, 0.035, 0.045)
    return one(out + ring("gold", 0.040, 0.008, -0.11, 0.165, 0.052, "z", 10), lean=10)


def satchel():
    out = box("leather", 0.36, 0.26, 0.11) + box("dark_wood", 0.366, 0.17, 0.008, 0, 0.09, 0.11) + box("dark_wood", 0.366, 0.008, 0.118, 0, 0.26, 0)
    for x in (-0.10, 0.10):
        out += box("leather", 0.028, 0.11, 0.004, x, 0.06, 0.118) + box("gold", 0.034, 0.022, 0.006, x, 0.08, 0.120)
    for x in (-0.07, 0.07):
        out += box("dark_wood", 0.018, 0.045, 0.014, x, 0.268, 0.05)
    return one(out + box("dark_wood", 0.158, 0.014, 0.014, 0, 0.313, 0.05), lean=10)


def duffel():
    r = 0.130
    out = lathe("black", [(0, 0), (r * 0.9, 0), (r, 0.02), (r, 0.52), (r * 0.9, 0.54), (0, 0.54)], -0.27, r, r, "x", 12)
    for x in (-0.12, 0.12):
        out += can("orange", r + 0.003, 0.030, x - 0.015, r, r, "x", 12)
    out += box("steel", 0.40, 0.006, 0.010, 0, 2 * r - 0.006, r - 0.005)
    for z in (r - 0.045, r + 0.031):
        out += grip("orange", 0.24, 0, 2 * r - 0.016, z, rise=0.055, t=0.014)
    return one(out + box("white", 0.14, 0.06, 0.010, 0, r - 0.03, 2 * r - 0.010))


def parcel(color="cardboard", tape="tape", stamp="red"):
    return carton(0.34, 0.235, 0.275, color=color, tape=tape) + box("white", 0.10, 0.07, 0.002, 0.09, 0.07, 0.275) + box(stamp, 0.05, 0.03, 0.002, -0.09, 0.15, 0.275)


def parcel_flat():
    out = carton(0.34, 0.058, 0.30) + box("white", 0.11, 0.001, 0.08, 0.09, 0.058, 0.17) + box("red", 0.06, 0.001, 0.04, -0.10, 0.058, 0.22)
    return one(out + box("black", 0.08, 0.001, 0.004, 0.09, 0.059, 0.225) + box("black", 0.06, 0.001, 0.004, 0.08, 0.059, 0.205))


def cardboard_box():
    return one(carton(0.34, 0.24, 0.28))


def parcel_stack():
    return many([parcel(), put(parcel("white", "red", "blue"), 0, 0.238, 0.004, 2), put(parcel("cardboard", "yellow", "orange"), 0, 0.476, 0, -2)])


def key(x, y, z, spin, head="black"):
    return put(can(head, 0.016, 0.008, 0, 0, 0, sides=8) + box("steel", 0.008, 0.003, 0.050, 0, 0.003, 0.014), x, y, z, spin)


def logbook():
    """Upright, with the keys hanging on its front."""
    out = box("navy", 0.17, 0.018, 0.23) + box("paper", 0.162, 0.012, 0.224, 0.0055, 0.003, 0.004) + box("gold", 0.09, 0.001, 0.03, 0, 0.018, 0.040)
    out += box("gold", 0.05, 0.001, 0.05, -0.035, 0.018, 0.100) + ring("steel", 0.020, 0.004, 0.045, 0.019, 0.130, sides=12)
    return one(upright(out + key(0.053, 0.019, 0.152, 12) + key(0.032, 0.023, 0.152, -14, "red")), lean=8)


def key_case():
    out = tray("black", 0.28, 0.070, 0.22, wall=0.010) + box("red", 0.258, 0.042, 0.198, 0, 0.011, 0.011)
    for i, color in enumerate(("white", "yellow", "light_blue", "green")):
        x = -0.093 + i * 0.062
        out += key(x, 0.053, 0.050, 0, ("black", "orange")[i % 2]) + box(color, 0.026, 0.006, 0.040, x, 0.053, 0.140) + ring("steel", 0.011, 0.003, x, 0.053, 0.126, sides=8)
    return one(out + box("steel", 0.10, 0.012, 0.012, 0, 0.034, 0.22))


def key_cabinet():
    w, h, d = 0.32, 0.38, 0.13
    back = d - 0.030
    out = box("grey", w, h, back) + box("white", w - 0.028, h - 0.028, 0.002, 0, 0.014, back)
    for y in (0.0, h - 0.014):
        out += box("grey", w, 0.014, 0.030, 0, y, back)
    for sx in (-1, 1):
        out += box("grey", 0.014, h - 0.028, 0.030, sx * (w - 0.014) / 2, 0.014, back)
    for i in range(18):
        x, y = -0.115 + i % 6 * 0.046, 0.072 + i // 6 * 0.110
        out += box(("red", "yellow", "blue", "green", "orange", "black")[(i % 6 + 2 * (i // 6)) % 6], 0.024, 0.030, 0.006, x, y, back + 0.006)
        out += box("steel", 0.006, 0.040, 0.003, x, y - 0.040, back + 0.007)
        if i % 6 == 0:
            out += box("steel", w - 0.05, 0.008, 0.010, 0, y + 0.031, back + 0.002)
    return one(out, lean=8)


def dispatch():
    out = box("yellow", 0.26, 0.10, 0.19) + box("red", 0.264, 0.022, 0.194, 0, 0.045, -0.002) + box("white", 0.12, 0.001, 0.08, 0.05, 0.10, 0.09)
    return one(out + box("black", 0.09, 0.001, 0.004, 0.05, 0.101, 0.15) + box("black", 0.07, 0.001, 0.004, 0.04, 0.101, 0.13)
                 + box("red", 0.05, 0.001, 0.05, -0.08, 0.10, 0.12))


def dispatch_case():
    w, h = 0.36, 0.28
    out = box("yellow", w, h, 0.062) + box("black", w + 0.004, h + 0.004, 0.006, 0, 0.0, 0.062) + box("yellow", w, h, 0.062, 0, 0, 0.068)
    out += box("red", w + 0.002, 0.040, 0.004, 0, 0.110, 0.1275) + box("white", 0.11, 0.07, 0.003, 0.08, 0.175, 0.130) + box("red", 0.05, 0.05, 0.003, -0.10, 0.185, 0.130)
    for x in (-0.11, 0.11):
        out += box("steel", 0.035, 0.010, 0.050, x, h - 0.002, 0.040)
    return one(out + grip("black", 0.11, 0, h + 0.004, 0.056, rise=0.034, t=0.016), lean=8)


def dispatch_crate():
    w, h, d = 0.46, 0.30, 0.31
    out = box("yellow", w, 0.25, d) + box("red", w + 0.012, 0.045, d + 0.012, 0, 0.25, -0.006)
    for sx in (-1, 1):
        out += box("black", 0.005, 0.030, 0.11, sx * (w / 2 + 0.0025), 0.18, 0.105)
        out += box("red", 0.020, 0.224, 0.003, sx * 0.17, 0, d) + box("steel", 0.028, 0.045, 0.006, sx * 0.17, 0.225, d + 0.006)
    out += box("white", 0.15, 0.10, 0.003, 0, 0.09, d) + box("black", 0.11, 0.006, 0.001, 0, 0.16, d + 0.003) + box("black", 0.08, 0.006, 0.001, -0.015, 0.14, d + 0.003)
    return one(out + box("white", 0.10, 0.001, 0.10, 0, h - 0.005, 0.11) + box("red", 0.02, 0.001, 0.07, 0, h - 0.004, 0.125))


# ---- big jobs -------------------------------------------------------------------------

def tire(lying=False):
    """A racing slick, 66 cm high and 30 cm wide."""
    r, w, rim = 0.33, 0.30, 0.228
    line = [(0.262, 0), (0.280, 0), (0.280, 0.002), (0.262, 0.002)]
    out = lathe("rubber", [(rim, 0.0), (r - 0.03, 0.0), (r, 0.03), (r, w - 0.03), (r - 0.03, w), (rim, w)], sides=24)
    out += lathe("yellow", line, y=w, sides=24) + lathe("yellow", line, y=-0.002, sides=24)
    return move(out, 0, 0.002, r) if lying else move(turn(out, "z", -90), -w / 2, r, r)


def slick_one():
    return one(tire())


def slick_two():
    return many(put(tire(lying=True), 0, i * 0.305, 0) for i in range(2))


def slick():
    return many(put(tire(lying=True), x, i * 0.305, 0) for x in (-0.34, 0.34) for i in range(2))


def gearbox():
    w, d, y = 0.56, 0.66, 0.255
    out = slats(w, 0.28, d, 3) + can("steel", 0.215, 0.09, 0, y, 0.06, "z", 18) + can("grey", 0.200, 0.24, 0, y, 0.15, "z", 14, top=0.135)
    out += can("steel", 0.125, 0.16, 0, y, 0.39, "z", 14) + can("grey", 0.045, 0.060, 0, y, 0.55, "z", 10)
    out += box("grey", 0.12, 0.070, 0.15, 0, y + 0.140, 0.20) + can("black", 0.012, 0.055, 0, y + 0.210, 0.27, sides=8)
    for x in (-0.13, 0.13):
        out += box("dark_wood", 0.05, 0.050, d - 0.10, x, 0.025, 0.05)
    return one(out)


def dinner_box():
    out = box("red", 0.326, 0.263, 0.370) + box("black", 0.330, 0.020, 0.374, 0, 0.263, -0.002)
    out += box("black", 0.03, 0.12, 0.004, -0.07, 0.10, 0.370) + box("black", 0.03, 0.12, 0.004, 0.07, 0.10, 0.370)
    return out + box("black", 0.109, 0.02, 0.016, 0, 0.12, 0.370) + box("white", 0.10, 0.05, 0.002, 0, 0.165, 0.370)


def soup_pot():
    """Its handles point to the front and the back."""
    out = can("steel", 0.163, 0.268, 0, 0, 0.190, sides=18) + can("steel", 0.168, 0.014, 0, 0.268, 0.190, sides=18) + can("black", 0.022, 0.024, 0, 0.282, 0.190, sides=8)
    for z in (0.0, 0.362):
        out += box("black", 0.090, 0.020, 0.020, 0, 0.20, z)
    return out + box("white", 0.010, 0.06, 0.07, 0.157, 0.10, 0.155)


def dinner_one():
    return one(dinner_box())


def dinner_three():
    return many([dinner_box(), put(dinner_box(), 0, 0.285, 0), put(soup_pot(), 0, 0.570, 0)])


def dinner():
    boxes = [put(dinner_box(), x, y, 0) for x in (-0.18, 0.18) for y in (0.0, 0.285)]
    return many(boxes + [put(soup_pot(), x, 0.570, 0) for x in (-0.18, 0.18)])


def folded_chair(color):
    out = box(color, 0.44, 0.36, 0.018, 0, 0.50, 0.030) + box(color, 0.44, 0.28, 0.018, 0, 0.13, 0.052)
    for sx in (-1, 1):
        out += box("steel", 0.020, 0.92, 0.020, sx * 0.234, 0.0, 0.004) + box("steel", 0.020, 0.699, 0.020, sx * 0.234, 0.0, 0.056)
        out += box("wood", 0.026, 0.022, 0.085, sx * 0.234, 0.70, 0.0)
    for y in (0.02, 0.898):
        out += box("steel", 0.448, 0.018, 0.018, 0, y, 0.005)
    return out


def chair():
    return one(folded_chair("green"), lean=10)


def chairs_and_table(first, second):
    """Two folding chairs and a folding table, strapped together."""
    out = box("white", 0.58, 0.92, 0.035) + box("white", 0.58, 0.92, 0.035, 0, 0.0, 0.041) + box("steel", 0.584, 0.020, 0.006, 0, 0.45, 0.035)
    out += put(folded_chair(first), 0, 0, 0.080) + put(folded_chair(second), 0, 0, 0.167)
    for y in (0.24, 0.80):
        out += box("orange", 0.588, 0.025, 0.003, 0, y, -0.004) + box("orange", 0.500, 0.025, 0.003, 0, y, 0.253)
        for sx in (-1, 1):
            out += box("orange", 0.003, 0.025, 0.080, sx * 0.2925, y, -0.001)
    return out


def chairs_table():
    return one(chairs_and_table("green", "orange"))


def pavilion():
    """A folded pop-up roof in its bag, with the weights for its feet."""
    out = can("green", 0.150, 0.92, 0, 0, 0.150, sides=12)
    for y in (0.20, 0.66):
        out += can("black", 0.153, 0.03, 0, y, 0.150, sides=12)
    for x, z in ((-0.05, 0.10), (0.05, 0.10), (-0.05, 0.20), (0.05, 0.20)):
        out += can("steel", 0.018, 0.04, x, 0.92, z, sides=8)
    return out + box("black", 0.36, 0.36, 0.10, 0, 0.0, 0.305) + grip("steel", 0.12, 0, 0.36, 0.345, rise=0.03, t=0.014)


def lounge():
    return many([put(chairs_and_table("green", "orange"), -0.50, 0, 0), put(chairs_and_table("orange", "green"), 0.10, 0, 0), put(pavilion(), 0.60, 0, 0)])


def compressor_hand():
    out = box("orange", 0.30, 0.18, 0.23, 0, 0.018, 0) + box("black", 0.26, 0.030, 0.19, 0, 0.198, 0.02) + box("black", 0.14, 0.09, 0.004, -0.06, 0.055, 0.23)
    out += can("steel", 0.030, 0.014, 0.09, 0.115, 0.230, "z", 14) + can("white", 0.025, 0.002, 0.09, 0.115, 0.244, "z", 14) + can("red", 0.010, 0.010, 0.09, 0.055, 0.230, "z", 8)
    for i in range(5):
        out += box("grey", 0.12, 0.006, 0.004, -0.06, 0.065 + i * 0.016, 0.234)
    for x in (-0.11, 0.11):
        for z in (0.02, 0.17):
            out += box("black", 0.035, 0.018, 0.035, x, 0, z)
    return one(out + grip("black", 0.20, 0, 0.228, 0.10, rise=0.055, t=0.022))


def compressor_cart():
    out = lathe("red", [(0, 0), (0.10, 0.0), (0.135, 0.03), (0.135, 0.45), (0.10, 0.48), (0, 0.48)], 0, 0.170, 0.01, "z", 16)
    out += box("black", 0.22, 0.040, 0.03, 0, 0.0, 0.40) + box("steel", 0.20, 0.012, 0.34, 0, 0.300, 0.08)
    out += can("grey", 0.066, 0.18, 0, 0.378, 0.10, "z", 12) + box("black", 0.10, 0.09, 0.09, 0, 0.312, 0.30)
    for i in range(4):
        out += box("steel", 0.125, 0.006, 0.11, 0, 0.330 + i * 0.020, 0.29)
    for sx in (-1, 1):
        out += can("black", 0.080, 0.038, sx * 0.166 - 0.019, 0.080, 0.12, "x", 14) + can("steel", 0.025, 0.004, sx * 0.187 - 0.002, 0.080, 0.12, "x", 10)
    return one(out + can("white", 0.026, 0.012, 0.07, 0.36, 0.405, "z", 10) + box("steel", 0.02, 0.06, 0.02, 0.07, 0.295, 0.395))


def compressor():
    """The big upright one: a tall tank on two wheels, with the motor on top."""
    out = lathe("red", [(0, 0), (0.13, 0), (0.19, 0.06), (0.19, 0.52), (0.13, 0.58), (0, 0.58)], 0, 0.10, 0.21, sides=18)
    out += box("steel", 0.34, 0.014, 0.30, 0, 0.675, 0.06) + can("grey", 0.085, 0.20, -0.17, 0.776, 0.21, "x", 14) + box("black", 0.10, 0.15, 0.13, 0.11, 0.689, 0.145)
    for i in range(6):
        out += box("steel", 0.13, 0.007, 0.16, 0.11, 0.705 + i * 0.022, 0.13)
    for sx in (-1, 1):
        out += can("black", 0.095, 0.045, sx * 0.215 - 0.0225, 0.095, 0.11, "x", 16) + can("steel", 0.030, 0.004, sx * 0.240 - 0.002, 0.095, 0.11, "x", 10)
        out += box("black", 0.022, 0.48, 0.022, sx * 0.17, 0.44, 0.0) + box("black", 0.022, 0.022, 0.10, sx * 0.17, 0.60, 0.022)
    out += box("black", 0.362, 0.022, 0.022, 0, 0.920, 0.0) + box("black", 0.16, 0.12, 0.04, 0, 0.0, 0.30)
    out += can("steel", 0.034, 0.016, 0.0, 0.50, 0.397, "z", 14) + can("white", 0.029, 0.002, 0.0, 0.50, 0.413, "z", 14)
    return one(out + box("white", 0.10, 0.08, 0.010, 0, 0.32, 0.392))


def washer_can():
    return canister("light_blue", "white", 0.120, 0.48, 0.42) + box("white", 0.10, 0.16, 0.002, 0, 0.12, 0.42)


def washer_fluid_one():
    return one(washer_can())


def washer_fluid_three():
    return many(put(washer_can(), (i - 1) * 0.124, 0, 0) for i in range(3))


def washer_fluid():
    return many(put(washer_can(), (i % 4 - 1.5) * 0.124, 0, i // 4 * 0.426) for i in range(8))


def banner_flags():
    """Five rolled flags, standing."""
    out = []
    for x, z, color in ((-0.048, 0.035, "red"), (0.048, 0.035, "white"), (0.0, 0.078, "blue"), (-0.048, 0.121, "yellow"), (0.048, 0.121, "green")):
        out += can("wood", 0.009, 0.62, x, 0, z, sides=8) + can("gold", 0.012, 0.02, x, 0.62, z, sides=8, top=0.002)
        out += lathe(color, [(0, 0), (0.026, 0), (0.032, 0.05), (0.018, 0.36), (0, 0.36)], x, 0.23, z, sides=8)
    for y in (0.10, 0.29):
        out += box("black", 0.150, 0.016, 0.130 if y < 0.2 else 0.004, 0, y, 0.013 if y < 0.2 else 0.152)
    return one(out, lean=10)


def banner(color):
    """A rolled banner one metre wide, lying across."""
    r = 0.118
    out = can(color, r, 0.96, -0.48, r, 0, "x", 16) + can("cardboard", 0.035, 1.00, -0.50, r, 0, "x", 10)
    for x in (-0.30, 0.27):
        out += can("black", r + 0.002, 0.030, x, r, 0, "x", 16)
    return out


def banner_pair():
    return many([put(banner("white"), 0, 0, -0.121), put(banner("red"), 0, 0, 0.121)])


def banners():
    rows = [(-0.242, 0.0, "white"), (0.0, 0.0, "red"), (0.242, 0.0, "white"), (-0.121, 0.210, "blue"), (0.121, 0.210, "yellow")]
    return many(put(banner(color), 0, y, z) for z, y, color in rows)


def power_pack():
    w, h, d = 0.35, 0.21, 0.26
    out = box("black", w, h, d) + box("yellow", w + 0.004, 0.030, d + 0.004, 0, 0.0, -0.002) + box("yellow", w + 0.004, 0.030, d + 0.004, 0, h - 0.034, -0.002)
    out += box("light_blue", 0.10, 0.050, 0.003, -0.10, 0.110, d) + box("grey", 0.17, 0.12, 0.002, 0.075, 0.045, d)
    for x in (0.035, 0.115):
        out += can("white", 0.026, 0.004, x, 0.125, d + 0.002, "z", 12) + box("black", 0.030, 0.014, 0.004, x, 0.060, d + 0.002)
    for i in range(4):
        out += box("grey" if i == 3 else "green", 0.016, 0.010, 0.003, -0.13 + i * 0.020, 0.085, d)
    return one(out + grip("yellow", 0.22, 0, h, 0.12, rise=0.045, t=0.024))


def generator_case():
    """The quiet kind, closed all around, carried like a suitcase."""
    w = 0.31
    side = [(0.0, 0.03), (0.05, 0.0), (0.40, 0.0), (0.46, 0.05), (0.46, 0.22), (0.38, 0.34), (0.08, 0.34), (0.0, 0.25)]  # z, y
    out = change(plate("red", side, w), lambda p: (p[1] - w / 2, p[2], p[0]))
    out += box("black", w + 0.006, 0.020, 0.36, 0, 0.130, 0.05) + box("grey", 0.24, 0.13, 0.006, 0, 0.070, 0.46)
    for x in (-0.06, 0.02):
        out += can("blue", 0.026, 0.006, x, 0.140, 0.466, "z", 12)
    out += can("white", 0.020, 0.008, 0.08, 0.140, 0.466, "z", 10) + box("yellow", 0.06, 0.020, 0.002, -0.06, 0.082, 0.466)
    for i in range(4):
        out += box("black", 0.22, 0.012, 0.004, 0, 0.060 + i * 0.030, -0.003)
    return one(out + can("black", 0.026, 0.012, 0.08, 0.34, 0.14, sides=10) + grip("black", 0.22, 0, 0.34, 0.22, rise=0.075, t=0.026))


def generator():
    w, h, d, t = 0.50, 0.50, 0.64, 0.030
    out = edges("black", w, h, d, t) + box("yellow", 0.40, 0.20, 0.54, 0, 0.060, 0.05) + box("black", 0.38, 0.08, 0.50, 0, 0.260, 0.07)
    for sx in (-1, 1):
        out += box("black", 0.025, 0.030, d - 2 * t, sx * 0.2125, 0.10, t)
    out += box("grey", 0.32, 0.13, 0.008, 0, 0.095, 0.59) + can("red", 0.022, 0.006, -0.11, 0.185, 0.598, "z", 8)
    for x in (-0.04, 0.05):
        out += can("blue", 0.030, 0.008, x, 0.150, 0.598, "z", 12)
    return one(out + can("steel", 0.040, 0.020, 0.09, 0.340, 0.28, sides=12) + box("steel", 0.13, 0.07, 0.16, -0.10, 0.340, 0.15))


def drum(color, r, h, rim="steel"):
    out = can(color, r, h, sides=20) + can("white", r - 0.012, 0.002, 0, h, 0, sides=20)
    for y in (0.0, h - 0.010):
        out += ring(rim, r + 0.005, 0.014, 0, y, 0, sides=20)
    for x, z in ((r, 0), (-r, 0), (0, r), (0, -r)):
        out += box(rim, 0.014, h * 0.6, 0.014, x, h * 0.2, z - 0.007)
    return out


def snare():
    out = drum("red", 0.165, 0.14)
    for x, spin in ((-0.04, 10), (0.05, -14)):
        out += put(can("wood", 0.007, 0.30, 0, 0, -0.15, "z", 8), x, 0.150, 0, spin)
    return one(out)


def floor_tom(color="red"):
    return drum(color, 0.205, 0.40)


def drum_pair():
    return many([put(floor_tom(), -0.23, 0, 0), put(floor_tom("navy"), 0.23, 0, 0)])


def drum_kit():
    """Five pieces of their own sizes; together they have the liters in the table."""
    bass = move(turn(drum("red", 0.285, 0.42), "x", 90), 0, 0.295, 0)
    cymbal = lathe("gold", [(0, 0), (0.20, 0), (0.20, 0.004), (0.09, 0.022), (0, 0.030)], sides=18)
    stands = box("black", 0.90, 0.24, 0.31) + grip("black", 0.14, -0.10, 0.24, 0.14, rise=0.03, t=0.016) + put(cymbal, 0.22, 0.24, 0.155)
    for x in (-0.25, 0.25):
        stands += box("steel", 0.06, 0.04, 0.008, x, 0.13, 0.31)
    return many([bass, put(floor_tom(), 0.54, 0, 0.21), put(drum("red", 0.165, 0.28), -0.05, 0.590, 0.21),
                 put(drum("steel", 0.165, 0.14, "black"), 0.54, 0.405, 0.21), put(stands, 0.15, 0, 0.47)])


def manual_bundle():
    out, y = [], 0.0
    for color, h, w in (("blue", 0.030, 0.30), ("red", 0.024, 0.29), ("grey", 0.034, 0.30), ("green", 0.026, 0.28)):
        out += box(color, w, h, 0.215, 0, y, 0) + box("paper", w - 0.01, h - 0.008, 0.002, 0, y + 0.004, 0.215)
        y += h + 0.001
    for x in (-0.06, 0.06):
        out += box("wood", 0.008, 0.003, 0.224, x, y, -0.004) + box("wood", 0.008, y, 0.003, x, 0, 0.217) + box("wood", 0.008, y, 0.003, x, 0, -0.004)
    return one(out)


def manual_box():
    out, z = tray("cardboard", 0.30, 0.15, 0.38), 0.016
    books = (("blue", 0.046), ("red", 0.036), ("white", 0.030), ("green", 0.050), ("navy", 0.042), ("yellow", 0.032), ("red", 0.046), ("grey", 0.028), ("blue", 0.036))
    for i, (color, d) in enumerate(books):
        h = 0.176 + 0.011 * (i % 3)
        out += box(color, 0.26, h, d, 0, 0.009, z) + box("paper", 0.24, 0.002, d - 0.008, 0, 0.009 + h, z + 0.004)
        z += d + 0.001
    return out


def manual_boxes():
    return many(put(manual_box(), 0, i * 0.210, 0) for i in range(2))


def manuals():
    return many(put(manual_box(), x, i * 0.210, 0) for x in (-0.152, 0.152) for i in range(3))


def toolbox():
    """The kind that opens to both sides, with the long grip over the top."""
    w, d = 0.35, 0.21
    out = box("red", w, 0.085, d) + box("red", w, 0.045, d / 2 - 0.002, 0, 0.088, 0) + box("red", w, 0.045, d / 2 - 0.002, 0, 0.088, d / 2 + 0.002)
    out += box("steel", w + 0.004, 0.003, d + 0.004, 0, 0.085, -0.002) + box("white", 0.10, 0.03, 0.002, 0, 0.030, d)
    for sx in (-1, 1):
        for z in (0.03, 0.162):
            out += box("steel", 0.006, 0.100, 0.018, sx * 0.178, 0.030, z)
        out += box("steel", 0.010, 0.048, 0.012, sx * 0.14, 0.128, d / 2 - 0.006)
    return one(out + can("black", 0.012, 0.31, -0.155, 0.182, d / 2, "x", 10))


def tool_case():
    out = case("black", 0.36, 0.245, 0.42, "orange") + box("orange", 0.14, 0.002, 0.09, 0, 0.245, 0.14)
    for sx in (-1, 1):
        for z in (0.0, 0.363):
            out += box("orange", 0.030, 0.249, 0.030, sx * 0.168, -0.001, z - 0.001)
    return one(out)


def tool_chest():
    w, h, d = 0.50, 0.47, 0.32
    out = box("red", w, h - 0.050, d - 0.02, 0, 0.050, 0.02)
    for y, high in ((0.062, 0.125), (0.193, 0.080), (0.279, 0.080), (0.365, 0.045), (0.416, 0.045)):
        out += box("grey", w - 0.03, high, 0.012, 0, y, d) + box("steel", w - 0.12, 0.010, 0.010, 0, y + high - 0.018, d + 0.012)
    out += box("black", w + 0.008, 0.016, d, 0, h, 0.014) + box("black", 0.30, 0.020, 0.018, 0, 0.545, -0.002)
    for sx in (-1, 1):
        for z in (0.06, 0.27):
            out += can("black", 0.032, 0.024, sx * 0.20 - 0.012, 0.032, z, "x", 12) + box("steel", 0.030, 0.006, 0.040, sx * 0.20, 0.045, z - 0.020)
        out += box("steel", 0.018, 0.145, 0.014, sx * 0.14, 0.40, 0.0)
    top = h + 0.016
    out += can("steel", 0.013, 0.20, -0.16, top + 0.013, 0.16, "x", 8) + box("steel", 0.04, 0.024, 0.030, -0.18, top, 0.145)
    return one(out + can("yellow", 0.016, 0.08, 0.10, top + 0.016, 0.18, "x", 8) + can("steel", 0.005, 0.07, 0.18, top + 0.016, 0.18, "x", 6))


# ---- night work -----------------------------------------------------------------------

def envelope():
    """Upright, with its flap and seal to the front."""
    out = box("cardboard", 0.23, 0.010, 0.32) + can("red", 0.016, 0.004, 0, 0.0105, 0.084, sides=10)
    for sx in (-1, 1):
        out += put(box("tape", 0.135, 0.001, 0.004, 0, 0, -0.002), sx * 0.056, 0.010, 0.045, sx * 35)
    return one(upright(out), lean=8)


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
    return one(out)


def crate():
    out = slats(0.36, 0.36, 0.42, 4, lid=True)
    for sx in (-1, 1):
        out += box("black", 0.008, 0.30, 0.04, sx * 0.183, 0.03, 0.19)
    return one(out + box("dark_wood", 0.03, 0.014, 0.40, -0.12, 0.372, 0.01) + box("dark_wood", 0.03, 0.014, 0.40, 0.12, 0.372, 0.01))


# ---- looking one up -------------------------------------------------------------------

_MAKERS = {"box": cardboard_box}  # "box" is a building block already


def shape(key: str) -> Shape:
    """The object, with its origin at the center of its floor."""
    return centered(_MAKERS.get(key, globals().get(key))())


def centered(thing: Shape) -> Shape:
    (x0, x1), (y0, _), (z0, z1) = bounds(thing.solids)
    return thing._replace(pieces=[move(piece, -(x0 + x1) / 2, -y0, -(z0 + z1) / 2) for piece in thing.pieces])


def liters(solids) -> float:
    """Outside size of one piece."""
    size = 1000.0
    for low, high in bounds(solids):
        size *= high - low
    return size


def size_match(thing: Shape, item) -> float:
    """1.0: the pieces take up exactly the liters of their row in the table."""
    return sum(map(liters, thing.pieces)) / (item.pieces * item.liters)


if __name__ == "__main__":
    total = 0
    for row in LOADS.values():
        for item in filter(None, row):
            thing = shape(item.key)
            w, h, d = (b - a for a, b in bounds(thing.pieces[0]))
            tris = sum(len(f) - 2 for s in seen(thing.solids) for f in s.faces)
            total += tris
            good = len(thing.pieces) == item.pieces and SIZE_MATCH[0] <= size_match(thing, item) <= SIZE_MATCH[1]
            print(f"{item.key:19s} {w:.2f} x {h:.2f} x {d:.2f} m  {len(thing.pieces)} of {item.pieces} pieces, {size_match(thing, item):4.0%} of its liters, "
                  f"{tris} triangles, {len({s.color for s in thing.solids})} colors{'' if good else '   <-- SIZE'}")
    print(f"all: {total:,} triangles")
