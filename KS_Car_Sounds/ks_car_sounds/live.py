"""
What the game says about the car right now, read from the pages it publishes for dashboards.

Opening a menu fills the physics page with zeros for a moment. That isn't an engine that stopped or a
gearbox in reverse, so such a reading counts as no reading (`decode` gives None).
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct

PHYSICS = ("Local\\acevo_pmf_physics", 800)
REVERSE = 0  # gear; 1 is neutral, 2 first gear and so on
DAMAGE_SOFT, DAMAGE_FULL = 5.0, 400.0  # the game's damage points; the same curve EifelRP uses


@dataclass
class Live:
    gas: float
    brake: float  # pedal, 0 to 1
    clutch: float  # pedal, 1 is on the floor
    fuel: float  # share of a full tank, 0 when not known
    gear: int
    revs: int
    max_revs: int
    kmh: float
    g: tuple[float, float, float]  # sideways, upwards, forwards
    damage: float  # 0 to 1
    brake_c: float  # front brakes
    ignition: bool
    starter: bool
    engine: bool
    lights: int  # stage of the light switch
    wipers: int
    flash: bool
    hazard: bool
    # Not from the game:
    settled: bool = False  # False in the first moment in a car or after a pause: changes then aren't events
    heat: float = 0.0  # of the engine, see engine_ticking.py
    combustion: bool = False
    paddles: bool = False  # this version of a car that also comes with a lever has paddles


def damage_level(points: float) -> float:
    """A light touch is just audible, a heavy hit (40) is in the middle, a wreck (400) is 1."""
    return min(1.0, math.log1p(max(0.0, points) / DAMAGE_SOFT) / math.log1p(DAMAGE_FULL / DAMAGE_SOFT))


def decode(graphics: bytes, physics: bytes) -> Live | None:
    gas, brake, fuel = struct.unpack_from("<3f", physics, 4)
    gear, revs = struct.unpack_from("<2i", physics, 16)
    brakes = struct.unpack_from("<4f", physics, 348)
    ignition, starter, engine = struct.unpack_from("<3i", physics, 772)
    if not (fuel or revs or ignition or any(brakes)):
        return None
    share = struct.unpack_from("<f", graphics, 200)[0]
    live = Live(
        gas=gas, brake=brake, clutch=struct.unpack_from("<f", graphics, 88)[0],
        fuel=share / 100 if share > 1.5 else share, gear=gear, revs=revs, max_revs=struct.unpack_from("<i", physics, 588)[0],
        kmh=abs(struct.unpack_from("<f", physics, 28)[0]), g=struct.unpack_from("<3f", physics, 44),
        damage=damage_level(struct.unpack_from("<5f", physics, 224)[4]), brake_c=max(brakes[:2]),
        ignition=ignition != 0, starter=starter != 0, engine=engine != 0,
        lights=graphics[1488], wipers=graphics[1491], flash=graphics[1495] == 1, hazard=graphics[1496] == 1,
    )
    numbers = (live.gas, live.brake, live.clutch, live.fuel, live.kmh, live.damage, live.brake_c, *live.g)
    return live if all(map(math.isfinite, numbers)) else None
