"""A change to another saved copy of the same model: EifelRP keeps counting on the same owned car."""

import copy
import struct
import tempfile
import unittest

from test_money import World
from backend.career import FAULTS
from tools import swap_record


class SameCarTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.w = World(tmp.name)
        self.addCleanup(self.w.db.close)
        self.car_id = self.w.garage.owned[0]["id"]

    def swap(self):
        """The game has no car for a moment, then one of the same model on the same spot."""
        model, self.w.model = self.w.model, ""
        for _ in range(2):
            self.w.tick(step=0.0, kmh=0.0, status=0)
        self.w.model = model
        for _ in range(3):
            self.w.tick(step=0.0, kmh=0.0)

    def books(self):
        w = self.w
        return copy.deepcopy({
            "car": w.garage.latest_current["owned_car_id"], "owned": [c["id"] for c in w.garage.owned], "wear": w.career.cars,
            "license": w.career.license, "money": w.money.state,
            "streak": w.db.get_clean_streak(), "balance": w.balance,
        })

    def test_a_swap_changes_nothing_in_the_books(self):
        w = self.w
        w.drive(3)
        w.db.set_clean_streak(3)
        w.career.cars[str(self.car_id)]["fault"] = {"key": next(iter(FAULTS)), "cost": 300.0, "known": True, "km_left": 0.0}
        w.money.state["rate"] = 130
        w.money.state["loan"] = {"car_id": self.car_id, "km": 1.0, "name": "x", "late": 0, "take": False}
        before = self.books()
        self.assertEqual(before["car"], self.car_id)
        for _ in range(6):  # out and back, three times
            self.swap()
        self.assertEqual(self.books(), before)

    def test_driving_goes_on_counting_for_the_same_car(self):
        w = self.w
        w.drive(2)
        km, tyres = w.garage.owned[0]["km_driven"], w.career.cars[str(self.car_id)]["wear"]["tyres"]
        self.swap()
        w.drive(3)
        w.garage.refresh_owned()
        self.assertEqual([c["id"] for c in w.garage.owned], [self.car_id])
        self.assertAlmostEqual(w.garage.owned[0]["km_driven"] - km, 3.0, delta=0.5)
        self.assertLess(w.career.cars[str(self.car_id)]["wear"]["tyres"], tyres)


class RecorderTests(unittest.TestCase):
    def page(self, kmh=0.0, load=3000.0, fuel=12.0, wear=0.9):
        raw = bytearray(swap_record.SIZE)
        struct.pack_into("<f", raw, 12, fuel)
        struct.pack_into("<f", raw, 28, kmh)
        struct.pack_into("<4f", raw, 72, *[load] * 4)
        struct.pack_into("<4f", raw, 120, *[wear] * 4)
        return bytes(raw)

    def test_reads_only_a_car_that_stands_still(self):
        now = swap_record.read(self.page())
        self.assertEqual((now["fuel"][0], len(now["damage"])), (12.0, 5))
        for raw in (self.page(kmh=9.0), self.page(load=0.0), b""):
            self.assertIsNone(swap_record.read(raw))

    def test_a_line_only_when_something_changed(self):
        now = swap_record.read(self.page())
        self.assertFalse(swap_record.changed(now, swap_record.read(self.page(fuel=12.01))))
        for other in (self.page(fuel=30.0), self.page(wear=1.0)):
            self.assertTrue(swap_record.changed(now, swap_record.read(other)))
        recorder = swap_record.Recorder()
        pause = [self.page(fuel=f) for f in (12, 9, 6, 3)]  # fading out on pause
        pages = [*[self.page()] * 5, *pause, b"", *[self.page()] * 5, *[self.page(fuel=30.0)] * 5]
        lines = [i for i, raw in enumerate(pages) if recorder.look(swap_record.read(raw))]
        self.assertEqual(lines, [3, 18])
        self.assertIn("tire wear 0.900 0.900", swap_record.line(now))


if __name__ == "__main__":
    unittest.main()
