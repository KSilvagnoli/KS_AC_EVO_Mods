"""Which key presses bring which cargo object. Run: python -m unittest discover tests"""

from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import cargo_layout as layout
from backend.cargo import car_space, cargo_spec, chosen_plan, plan_cargo
from backend.cargo_items import LOADS, SIZES

CAR = "mazda_mx5_na"


def loads():
    for title, row in LOADS.items():
        for size, one in zip(SIZES, row):
            if one:
                yield one.key, cargo_spec({"cargo": title, "cargo_size": size})


class Layout(unittest.TestCase):
    def test_every_place_the_player_can_choose_has_a_position(self):
        for car in layout.STOPS:
            space, seen = car_space(car), set()
            for key, spec in loads():
                plan = {p["zone"]: p["pieces"] for p in plan_cargo(space, spec) or []}
                ways = [plan] if plan else []
                ways += [{"seat": n, "trunk": spec[0] - n} for n in range(1, spec[0])] + [{"seat": spec[0]}, {"trunk": spec[0]}]
                for way in ways:
                    at = layout.position(car, key, way)
                    with self.subTest(car=car, load=key, way=way):
                        self.assertEqual(at is not None, chosen_plan(space, spec, way) is not None)
                    if at:
                        seen.add(at)
                        self.assertEqual(layout.layout(car)[at], (key, tuple((z, way[z]) for z in layout.SHOWN if z in way)))
            self.assertEqual(seen, set(layout.layout(car)))

    def test_the_stops_are_what_the_game_can_do(self):
        for car, stops in layout.STOPS.items():
            self.assertLessEqual(len(stops), 3)
            self.assertTrue(all(2 <= n <= 22 for n in stops))
            self.assertTrue(all(0 <= at < n for spot in layout.layout(car) for at, n in zip(spot, stops, strict=True)))

    def test_presses(self):
        self.assertEqual(layout.stops(CAR), (7, 6, 6))
        self.assertEqual(layout.presses(CAR, (6, 2, 0), (1, 2, 5)), {1: 2, 3: 5})
        self.assertEqual(layout.presses(CAR, (1, 2, 3), (1, 2, 3)), {})

    def test_moving_a_load_uses_only_the_last_key(self):
        first_keys = {}
        for at, (key, _) in layout.layout(CAR).items():
            self.assertEqual(first_keys.setdefault(key, at[:-1]), at[:-1], key)

    def test_what_has_no_object(self):
        self.assertIsNone(layout.position(CAR, "passes", {"driver": 1}))
        self.assertIsNone(layout.position(CAR, "gearbox", {"trunk": 1}))
        self.assertIsNone(layout.position("audi_rs6_avant", "oil", {"trunk": 1}))
        self.assertEqual(layout.stops("audi_rs6_avant"), ())

    def test_the_id_is_the_same_every_time(self):
        code = "from backend.cargo_layout import LAYOUT_ID; print(LAYOUT_ID)"
        again = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60).stdout.strip()
        self.assertRegex(layout.LAYOUT_ID, "^[0-9a-f]{8}$")
        self.assertEqual(again, layout.LAYOUT_ID)


if __name__ == "__main__":
    unittest.main()
