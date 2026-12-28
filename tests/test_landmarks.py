import math
import unittest

from air_whiteboard.config.settings import MappingSettings
from air_whiteboard.tracking import landmarks as lm
from tests.fake_hands import PICTURE_ASPECT, make_hand

SCREEN = 16 / 9


def canvas(x, y):
    return lm.to_canvas(x, y, PICTURE_ASPECT, SCREEN, MappingSettings())


class PalmTests(unittest.TestCase):
    def test_right_palm_faces_camera(self):
        self.assertAlmostEqual(lm.palm_tilt_deg(make_hand().world), 0, places=3)

    def test_back_of_right_hand_is_turned_away(self):
        self.assertAlmostEqual(lm.palm_tilt_deg(make_hand(back=True).world), 180, places=3)

    def test_tilt_is_measured_in_both_directions(self):
        for angle in (-70, -30, 30, 70):
            with self.subTest(angle=angle):
                tilt = lm.palm_tilt_deg(make_hand(tilt=angle).world)
                self.assertAlmostEqual(tilt, abs(angle), places=3)

    def test_leaning_does_not_count_as_turning_away(self):
        self.assertAlmostEqual(lm.palm_tilt_deg(make_hand(roll=45).world), 0, places=3)

    def test_roll(self):
        for angle in (-80, 0, 35, 90):
            with self.subTest(angle=angle):
                roll = lm.roll_deg(make_hand(roll=angle).points, PICTURE_ASPECT)
                self.assertAlmostEqual(roll, abs(angle), places=3)


class ClosenessTests(unittest.TestCase):
    def closeness(self, **details):
        hand = make_hand(**details)
        return lm.closeness(hand.points, hand.world, PICTURE_ASPECT)

    def test_depends_on_distance_only(self):
        near = self.closeness(size=0.2)
        self.assertAlmostEqual(self.closeness(size=0.1) / near, 0.5)
        for details in ({"tilt": 40}, {"roll": 30}, {"wrist": (0.2, 0.5)}, {"up": ""}):
            with self.subTest(**details):
                self.assertAlmostEqual(self.closeness(size=0.2, **details), near)


class CursorTests(unittest.TestCase):
    def test_hand_moving_to_the_users_right_moves_cursor_right(self):
        self.assertGreater(canvas(0.40, 0.4)[0], canvas(0.60, 0.4)[0])

    def test_hand_moving_up_moves_cursor_up(self):
        self.assertLess(canvas(0.5, 0.30)[1], canvas(0.5, 0.50)[1])

    def test_middle_of_the_region_is_the_middle_of_the_canvas(self):
        x, y = canvas(0.50, 0.42)
        self.assertAlmostEqual(x, 0.5)
        self.assertAlmostEqual(y, 0.5)

    def test_all_edges_can_be_reached_and_never_passed(self):
        self.assertEqual(canvas(1.0, 0.0), (0.0, 0.0))
        self.assertEqual(canvas(0.0, 1.0), (1.0, 1.0))

    def test_a_circle_in_the_air_stays_a_circle(self):
        for screen in (16 / 9, 16 / 10, 21 / 9, 4 / 3, 9 / 16):
            with self.subTest(screen=screen):
                def place(x, y):
                    return lm.to_canvas(x, y, PICTURE_ASPECT, screen, MappingSettings())
                centre = place(0.5, 0.42)
                side = place(0.5 - 0.03 / PICTURE_ASPECT, 0.42)
                below = place(0.5, 0.42 + 0.03)
                self.assertAlmostEqual((side[0] - centre[0]) * screen, below[1] - centre[1])

    def test_drawing_point_is_between_the_two_fingertips(self):
        points = make_hand().points
        x, y = lm.drawing_point(points)
        to_index = math.dist((x, y), points[lm.INDEX_TIP, :2])
        to_middle = math.dist((x, y), points[lm.MIDDLE_TIP, :2])
        self.assertAlmostEqual(to_index, to_middle)


if __name__ == "__main__":
    unittest.main()
