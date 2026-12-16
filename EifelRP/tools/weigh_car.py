"""
Weigh the car from the load on its four wheels. Only reads the game's shared memory.

    python tools/weigh_car.py

Stop on flat road first. Prints one weight, good to a few kilos.
"""

from pathlib import Path
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.telemetry import _Win32MapChannel

SECONDS = 5
STILL_KMH = 0.5
GRAVITY = 9.81


def weigh(samples):
    """(kg, front share in %) from (km/h, four wheel loads in newtons), or None if the car moved."""
    still = [loads for kmh, loads in samples if abs(kmh) < STILL_KMH and sum(loads) > 0]
    if not still or len(still) < len(samples) * 0.9:
        return None
    total = sum(sum(loads) for loads in still) / len(still)
    front = sum(loads[0] + loads[1] for loads in still) / len(still)
    return total / GRAVITY, 100 * front / total


def main():
    physics = _Win32MapChannel("Local\\acevo_pmf_physics", 800)
    samples, fuel = [], 0.0
    end = time.monotonic() + SECONDS
    while time.monotonic() < end:
        raw, live = physics.read_bytes(time.monotonic())
        if live and len(raw) >= 88:
            fuel = struct.unpack_from("<f", raw, 12)[0]
            samples.append((struct.unpack_from("<f", raw, 28)[0], struct.unpack_from("<4f", raw, 72)))
        time.sleep(0.02)
    physics.close()
    if not samples:
        return "No car to weigh. Drive in the game first, with the menu closed."
    result = weigh(samples)
    if not result:
        return "The car moved. Stop on flat road and try again."
    return f"{result[0]:.0f} kg, {result[1]:.1f}% on the front wheels, {fuel:.1f} L of gas"


if __name__ == "__main__":
    print(main())
