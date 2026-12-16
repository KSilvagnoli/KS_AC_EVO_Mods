"""The table of loads and sizes that contracts and objects share."""

import unittest

from backend.cargo import CARGO_SPECS
from backend.cargo_items import LOADS, SIZES, USUAL, sizes, variant
from backend.visible_cargo import OBJECTS


class CargoItems(unittest.TestCase):
    def test_loads_from_before_keep_their_numbers(self):
        self.assertEqual(set(LOADS) - set(CARGO_SPECS), {"Mechanic's Tools"})
        self.assertLessEqual(set(USUAL), set(LOADS))
        for title, spec in CARGO_SPECS.items():
            with self.subTest(title):
                self.assertEqual(variant(title).spec, spec)
                self.assertEqual(variant(title).key, OBJECTS[title][0])

    def test_bigger_sizes_are_bigger_and_heavier(self):
        for title, row in LOADS.items():
            totals = [(one.pieces * one.liters, one.pieces * one.kg) for one in row if one]
            with self.subTest(title):
                for (liters, kg), (more_liters, more_kg) in zip(totals, totals[1:]):
                    self.assertTrue(more_liters > liters and more_kg > kg)
                for one in filter(None, row):
                    self.assertTrue(0.05 < one.kg / one.liters < 1.6, f"{one.key}: {one.kg / one.liters:.2f} kg per liter")

    def test_keys_and_names_are_unique(self):
        every = [one for row in LOADS.values() for one in row if one]
        self.assertEqual(len({one.key for one in every}), len(every))
        self.assertEqual(len({one.name.lower() for one in every}), len(every))
        for one in every:
            self.assertRegex(one.key, r"^[a-z_]+$")
            self.assertLessEqual(len(one.name), 28)

    def test_asking_for_a_size(self):
        self.assertEqual(sizes("10W-60 Motorsport Oil Case"), list(SIZES))
        self.assertEqual(variant("10W-60 Motorsport Oil Case", "large").pieces, 2)
        self.assertEqual(sizes("Crated Gearbox"), ["large"])
        self.assertEqual(variant("Crated Gearbox", "small").key, "gearbox")  # only comes in one size
        self.assertEqual(variant("Set of Four Slicks", "huge"), variant("Set of Four Slicks"))
        self.assertIsNone(variant("Something Else"))


if __name__ == "__main__":
    unittest.main()
