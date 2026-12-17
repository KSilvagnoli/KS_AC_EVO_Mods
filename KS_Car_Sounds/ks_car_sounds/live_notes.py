"""
Notes for building the next sounds: what the game's live data says while you drive, in live_data.txt.

The data for lights, wipers, pop-ups, clutch, coolant, brakes and suspension is known from public
notes only. A normal drive with this running shows whether it's right. It only reads, stops at 1 MB,
and can be deleted: the sounds work without it.
"""
from __future__ import annotations

from pathlib import Path
import struct
import time

OUT = Path(__file__).resolve().parent / "live_data.txt"
LIMIT = 1_000_000
SWITCHES, SWITCHES_END = 1488, 1536  # light stages, wipers, signals, pop-ups
ANALOG = {  # physics page: first byte, how many floats
    "acc_g": (44, 3), "suspension_m": (184, 4), "damage": (224, 5), "brake_c": (348, 4), "clutch": (364, 1),
    "water_c": (712, 1), "vibration": (784, 4), "pedals": (4, 2), "speed_kmh": (28, 1),
}
DASH = {"clutch_dash": (88, 1), "oil_c": (120, 1), "exhaust_c": (128, 1)}  # the same from the graphics page
FLAGS = (16, 772, 776, 780)  # gear, ignition, starter, engine
EVERY = 5  # seconds per summary of the analog values


class Notes:
    def __init__(self, game_data) -> None:
        self.physics = game_data("Local\\acevo_pmf_physics", 800)
        self.car, self.switches, self.flags = None, None, None
        self.low, self.high, self.next = {}, {}, 0.0
        self.full = OUT.exists() and OUT.stat().st_size > LIMIT

    def write(self, text: str) -> None:
        try:
            with open(OUT, "a", encoding="utf-8") as out:
                out.write(time.strftime("%H:%M:%S ") + text + "\n")
            self.full = OUT.stat().st_size > LIMIT
        except OSError:
            self.full = True

    def step(self, now: float, car: str, graphics: bytes) -> None:
        if self.full:
            return
        if car != self.car:
            self.car = car
            self.write(f"CAR {car}")
        switches = graphics[SWITCHES:SWITCHES_END]
        if switches != self.switches:
            before, self.switches = self.switches or b"", switches
            changed = [f"{SWITCHES + i}: {before[i]}>{v}" for i, v in enumerate(switches) if before and before[i] != v]
            if not before or any(int(c.split(":")[0]) not in (1493, 1494) for c in changed):
                self.write("SWITCH " + (", ".join(changed) or switches.hex(" ")))
        raw = self.physics.read()
        if raw is None:
            return
        flags = struct.unpack_from("<i", raw, FLAGS[0]) + struct.unpack_from("<3i", raw, FLAGS[1])
        if flags != self.flags:
            self.flags = flags
            self.write("GEAR %d IGNITION %d STARTER %d ENGINE %d" % flags)
        for name, (at, count) in (ANALOG | DASH).items():
            values = struct.unpack_from(f"<{count}f", graphics if name in DASH else raw, at)
            self.low[name] = [min(a, b) for a, b in zip(self.low.get(name, values), values)]
            self.high[name] = [max(a, b) for a, b in zip(self.high.get(name, values), values)]
        if now >= self.next:
            self.next = now + EVERY
            text = "; ".join(
                name + " " + " ".join(f"{a:.3g}..{b:.3g}" if a != b else f"{a:.3g}" for a, b in zip(self.low[name], self.high[name]))
                for name in ANALOG | DASH
            )
            self.low, self.high = {}, {}
            self.write("VALUES " + text)
