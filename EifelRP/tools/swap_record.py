"""
Writes down the car's fuel, damage and tire wear during the swap test. Only reads the game's shared memory.

    python tools/swap_record.py [file]

Start it before the test, stop it with Ctrl+C. It prints a line, with the time, whenever the car
stands still and a number has changed, so the lines before and after a swap can be laid side by side
with the `KSSWAP` lines in the game's log. Tire numbers that stay 0 mean the game doesn't share them.
"""

from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.telemetry import _Win32MapChannel

LOOK_SEC = 0.25
STEADY = 4  # looks in a row with the same numbers: on pause the game lets them all fade to 0
STILL_KMH = 0.5
# name, place in the physics page (as in tools/phase0_inspector.py), how many, smallest change worth a line
FIELDS = (
    ("fuel", 12, 1, 0.05),
    ("damage", 224, 5, 0.01),
    ("suspension damage", 680, 4, 0.01),
    ("tire wear", 120, 4, 0.001),
    ("tire dirt", 136, 4, 0.05),
    ("tire temperature", 152, 4, 5.0),
    ("brake pads", 740, 4, 0.001),
    ("brake discs", 756, 4, 0.001),
)
SIZE = 800


def read(raw):
    """{name: numbers}, or None while driving, in a menu or without a car."""
    if len(raw) < SIZE or abs(struct.unpack_from("<f", raw, 28)[0]) >= STILL_KMH:
        return None
    if sum(struct.unpack_from("<4f", raw, 72)) <= 0:  # nothing on the wheels: menu or loading
        return None
    return {name: struct.unpack_from(f"<{count}f", raw, at) for name, at, count, _ in FIELDS}


def changed(old, new):
    return old is None or any(abs(a - b) >= least for name, _, _, least in FIELDS for a, b in zip(old[name], new[name]))


class Recorder:
    def __init__(self):
        self.seen = self.written = None
        self.count = 0

    def look(self, now):
        """True when these numbers are steady and differ from the last line."""
        self.count = self.count + 1 if now and not changed(self.seen, now) else 1
        if self.count == 1:
            self.seen = now
        if not now or self.count < STEADY or not changed(self.written, now):
            return False
        self.written = now
        return True


def line(now):
    return "; ".join(f"{name} " + " ".join(f"{v:.3f}" for v in now[name]) for name, *_ in FIELDS)


def main():
    out = open(sys.argv[1], "a", encoding="utf-8") if len(sys.argv) > 1 else None
    physics = _Win32MapChannel("Local\\acevo_pmf_physics", SIZE)
    recorder = Recorder()
    print("Recording. Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            raw, live = physics.read_bytes(time.monotonic())
            now = read(raw) if live else None
            if recorder.look(now):
                text = f"{time.strftime('%H:%M:%S')} {line(now)}"
                print(text, flush=True)
                if out:
                    print(text, file=out, flush=True)
            time.sleep(LOOK_SEC)
    except KeyboardInterrupt:
        pass
    finally:
        physics.close()
        if out:
            out.close()


if __name__ == "__main__":
    main()
