import math
import random
import statistics
import unittest

from air_whiteboard.config.settings import SmoothingSettings
from air_whiteboard.tracking.smoothing import OneEuroFilter

FRAME_S = 1 / 30


class SmoothingTests(unittest.TestCase):
    def setUp(self):
        self.filter = OneEuroFilter(SmoothingSettings())

    def test_first_point_is_used_unchanged(self):
        self.assertEqual(self.filter.smooth((10, 20), 5.0), (10, 20))

    def test_trembling_is_reduced_by_more_than_half(self):
        rng = random.Random(1)
        raw = [(500 + rng.gauss(0, 3), 500 + rng.gauss(0, 3)) for _ in range(300)]
        smooth = [self.filter.smooth(p, i * FRAME_S) for i, p in enumerate(raw)]

        def shaking(points):
            return statistics.mean(math.dist(a, b) for a, b in zip(points[30:], points[31:]))

        self.assertLess(shaking(smooth), shaking(raw) / 2)

    def test_delay_is_short_when_moving_fast(self):
        speed = 1000
        for i in range(60):
            x = self.filter.smooth((i * FRAME_S * speed, 0), i * FRAME_S)[0]
        delay_s = (59 * FRAME_S * speed - x) / speed
        self.assertLess(delay_s, 0.030)

    def test_diagonal_movement_stays_on_its_line(self):
        for i in range(40):
            x, y = self.filter.smooth((i * 12.0, i * 6.0), i * FRAME_S)
            self.assertAlmostEqual(x, 2 * y)

    def test_reset_forgets_the_old_position(self):
        self.filter.smooth((0, 0), 1.0)
        self.filter.reset()
        self.assertEqual(self.filter.smooth((900, 900), 1.03), (900, 900))

    def test_repeated_timestamp_is_harmless(self):
        first = self.filter.smooth((1, 1), 1.0)
        self.assertEqual(self.filter.smooth((50, 50), 1.0), first)


if __name__ == "__main__":
    unittest.main()
