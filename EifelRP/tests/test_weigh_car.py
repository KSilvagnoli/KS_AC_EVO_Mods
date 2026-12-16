"""The scale in tools/weigh_car.py. Run: python -m unittest discover tests"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from weigh_car import weigh


class WeighCarTests(unittest.TestCase):
    def test_adds_the_four_wheels(self):
        kg, front = weigh([(0.0, (2943.0, 2943.0, 1962.0, 1962.0))] * 10)
        self.assertAlmostEqual(kg, 1000.0)
        self.assertAlmostEqual(front, 60.0)

    def test_refuses_a_moving_car(self):
        self.assertIsNone(weigh([(30.0, (2500.0,) * 4)] * 10))
        self.assertIsNone(weigh([]))


if __name__ == "__main__":
    unittest.main()
