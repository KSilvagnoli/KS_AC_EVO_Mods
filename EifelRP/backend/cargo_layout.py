"""
The order of the cargo objects in the game, shared by the package and by EifelRP.

One fitted part holds every load in every place the player can put it. Two things decide what is
seen: the game's switch shows or hides the part, and its "Optional Animation" keys pick the object.
Each press moves one key one stop further, and after the last stop back to the first. Loading the
car puts every key at its first stop. How that works in the game: research/cargo_without_swap.md.

A position is one number per key, from 0: (3, 1, 0) is key 1 at its 4th stop and key 2 at its 2nd.
A load keeps its stops on the first keys and only changes the last one when it is moved, so moving
a load takes few presses.

tools/make_cargo.py writes LAYOUT_ID into the part. A package with another LAYOUT_ID would show the
wrong objects and has to be made again.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import product
import json
import zlib

from backend.cargo import car_space, cargo_spec, pieces_in, plan_cargo
from backend.cargo_items import LOADS, SIZES

PART = "all"  # the one part: eifelrp_cargo_all.compatiblepart

# Car -> stops of its keys, for "Optional Animation" 1, 2 and 3. The switch has the number after them,
# which must stay without a key. At most three keys (a corner follows four bones, one is the switch's)
# and 22 stops each (above that the game's rounding can hit the stop next to it).
STOPS: dict[str, tuple[int, ...]] = {"mazda_mx5_na": (7, 6, 6)}
# The cargo sits on a car of its own, so the game's MX-5 stays as Kunos made it. Saved cars hold the folder's
# name: never change it. It has the model's name in it, so EifelRP and KS Car Sounds know which car it is.
FOLDERS = {"mazda_mx5_na": "eifelrp_mazda_mx5_na"}  # in content\\cars, also the car's id in the game
MENU_NAMES = {"mazda_mx5_na": "Mazda MX-5 NA (EifelRP Cargo)"}
SHOWN = ("seat", "back", "shelf", "trunk", "front")  # what rides with the driver fits in a pocket and has no object

Places = tuple[tuple[str, int], ...]  # ((zone, pieces), ...), in the order of SHOWN


def _ways(car: str, title: str, size: str) -> list[Places]:
    """Every way the player can spread this load over the car, our own plan first."""
    space, spec = car_space(car), cargo_spec({"cargo": title, "cargo_size": size})
    zones = [z for z in SHOWN if z in space]
    found = [
        tuple((z, n) for z, n in zip(zones, spread) if n)
        for spread in product(*(range(pieces_in(space, z, spec) + 1) for z in zones)) if sum(spread) == spec[0]
    ]
    plan = {p["zone"]: p["pieces"] for p in plan_cargo(space, spec) or []}
    return sorted(found, key=lambda way: (dict(way) != plan, way))


@lru_cache(maxsize=None)
def layout(car: str) -> dict[tuple[int, ...], tuple[str, Places]]:
    """Position -> (object, its places). Positions that are left over show nothing."""
    stops = STOPS.get(car, ())
    if not stops:
        return {}
    loads = [(one.key, ways) for title, row in LOADS.items() for size, one in zip(SIZES, row) if one and (ways := _ways(car, title, size))]
    # Loads that share their stops on the first keys. The ones with the most places look for company first.
    columns: list[list[tuple[str, list[Places]]]] = []
    for load in sorted(loads, key=lambda load: -len(load[1])):
        column = next((c for c in columns if sum(len(w) for _, w in c) + len(load[1]) <= stops[-1]), None)
        if column is None:
            columns.append([load])
        else:
            column.append(load)
    # The order of the table in cargo_items.py: everyday loads first, so they sit close to the start
    order = [key for key, _ in loads]
    columns.sort(key=lambda column: min(order.index(key) for key, _ in column))
    spots = sorted(product(*map(range, stops[:-1])), key=lambda spot: (sum(spot), spot))
    if len(columns) > len(spots):
        raise ValueError(f"{car}: {len(columns)} groups of loads don't fit on keys with {stops} stops")
    out = {}
    for spot, column in zip(spots, columns):
        ways = [(key, w[0]) for key, w in column] + [(key, way) for key, w in column for way in w[1:]]  # our own plans first
        out |= {(*spot, last): way for last, way in enumerate(ways)}
    return out


@lru_cache(maxsize=None)
def _positions(car: str) -> dict[tuple[str, Places], tuple[int, ...]]:
    return {way: at for at, way in layout(car).items()}


def stops(car: str) -> tuple[int, ...]:
    """Stops per key. Empty when there is no part for this car."""
    return STOPS.get(car, ())


def position(car: str, key: str, places: dict[str, int]) -> tuple[int, ...] | None:
    """Where this load is when it stands in these places (pieces per zone). None: it has no object there."""
    return _positions(car).get((key, tuple((z, places[z]) for z in SHOWN if places.get(z)))) if set(places) <= set(SHOWN) else None


def presses(car: str, now: tuple[int, ...], wanted: tuple[int, ...]) -> dict[int, int]:
    """{key: presses} from one position to another, without zeros. Key n is "Optional Animation n"."""
    ways = ((b - a) % n for a, b, n in zip(now, wanted, stops(car), strict=True))
    return {key: count for key, count in enumerate(ways, 1) if count}


# Changes whenever a position gets another meaning
LAYOUT_ID = f"{zlib.crc32(json.dumps([[car, STOPS[car], sorted(layout(car).items())] for car in sorted(STOPS)]).encode()):08x}"
