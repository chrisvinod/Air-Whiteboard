import math
import os
import random
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PySide6.QtGui import QTransform

from air_whiteboard.config.settings import CanvasSettings
from air_whiteboard.drawing.collision import eraser_touches, ink_line, path_distance
from air_whiteboard.drawing.document import Document
from air_whiteboard.drawing.renderer import stroke_path
from air_whiteboard.drawing.stroke import Stroke

RADIUS = CanvasSettings().eraser_radius
WIDTH = CanvasSettings().brush_width


def touches(points, start, end=None, radius=RADIUS):
    stroke = Stroke("red", WIDTH, points)
    return eraser_touches(start, end or start, radius, stroke, ink_line(points))


class CollisionTests(unittest.TestCase):
    LINE = [(100, 500), (300, 500), (500, 500)]

    def test_touching_counts_the_width_of_the_ink(self):
        reach = RADIUS + WIDTH / 2
        self.assertTrue(touches(self.LINE, (300, 500 + reach - 0.5)))
        self.assertFalse(touches(self.LINE, (300, 500 + reach + 0.5)))

    def test_ends_of_the_line(self):
        reach = RADIUS + WIDTH / 2
        self.assertTrue(touches(self.LINE, (500 + reach - 0.5, 500)))
        self.assertFalse(touches(self.LINE, (500 + reach + 0.5, 500)))
        self.assertFalse(touches(self.LINE, (500 + reach * 0.8, 500 + reach * 0.8)))

    def test_fast_movement_cannot_jump_over_a_stroke(self):
        self.assertFalse(touches(self.LINE, (300, 200)))
        self.assertFalse(touches(self.LINE, (300, 800)))
        self.assertTrue(touches(self.LINE, (300, 200), (300, 800)))

    def test_dots_and_two_point_lines(self):
        self.assertTrue(touches([(50, 50)], (50, 90)))
        self.assertFalse(touches([(50, 50)], (50, 150)))
        self.assertTrue(touches([(50, 50)], (0, 0), (200, 200)))
        self.assertTrue(touches([(0, 0), (100, 100)], (50, 60)))

    def test_inside_a_loop_without_touching_the_ink(self):
        loop = [(500 + 200 * math.cos(i / 5), 500 + 200 * math.sin(i / 5)) for i in range(33)]
        self.assertFalse(touches(loop, (500, 500)))

    def test_agrees_with_the_painted_ink(self):
        rng = random.Random(7)
        for _ in range(300):
            points = [(rng.uniform(0, 400), rng.uniform(0, 400))]
            for _ in range(rng.randint(1, 8)):
                x, y = points[-1]
                points.append((x + rng.uniform(-60, 60), y + rng.uniform(-60, 60)))
            polygon = stroke_path(points).toSubpathPolygons(QTransform.fromScale(50, 50))[0]
            painted = np.array([(p.x() / 50, p.y() / 50) for p in polygon])
            spot = (rng.uniform(-50, 450), rng.uniform(-50, 450))
            self.assertAlmostEqual(
                path_distance(spot, spot, ink_line(points)),
                path_distance(spot, spot, painted), delta=1.5,
            )


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.document = Document(CanvasSettings())

    def line(self, y):
        self.document.start_stroke((100, y))
        self.document.add_point((300, y))
        self.document.add_point((500, y))
        self.document.end_stroke()
        return self.document.strokes[-1]

    def test_the_whole_stroke_is_deleted_and_others_stay(self):
        first, second = self.line(200), self.line(600)
        self.document.erase_to((100, 200))
        self.assertEqual(self.document.strokes, [second])
        self.assertIsNot(first, second)

    def test_one_activation_is_one_undo_step(self):
        strokes = [self.line(y) for y in (100, 300, 500, 700)]
        for y in (100, 300, 500):
            self.document.erase_to((300, y))
        self.document.end_erase()
        self.assertEqual(self.document.strokes, strokes[3:])
        self.document.undo()
        self.assertEqual(self.document.strokes, strokes)

    def test_erasing_again_is_a_separate_undo_step(self):
        a, b = self.line(100), self.line(700)
        for y in (100, 700):
            self.document.erase_to((300, y))
            self.document.end_erase()
        self.assertEqual(self.document.strokes, [])
        self.document.undo()
        self.assertEqual(self.document.strokes, [b])
        self.document.undo()
        self.assertEqual(self.document.strokes, [a, b])

    def test_two_activations_are_not_connected_by_a_sweep(self):
        middle = self.line(500)
        self.document.erase_to((300, 100))
        self.document.end_erase()
        self.document.erase_to((300, 900))
        self.assertEqual(self.document.strokes, [middle])

    def test_order_is_restored_for_any_erasing_order(self):
        rng = random.Random(3)
        for _ in range(50):
            self.setUp()
            strokes = [self.line(100 + 100 * i) for i in range(9)]
            for y in rng.sample(range(9), 5):
                self.document._eraser_at = None
                self.document.erase_to((300, 100 + 100 * y))
            self.document.end_erase()
            self.assertEqual(len(self.document.strokes), 4)
            self.document.undo()
            self.assertEqual(self.document.strokes, strokes)

    def test_erasing_nothing_is_not_an_operation(self):
        self.line(100)
        operations = len(self.document.history)
        self.document.erase_to((300, 900))
        self.document.end_erase()
        self.assertEqual(len(self.document.history), operations)

    def test_undo_goes_back_in_time_and_stops_at_the_start(self):
        a = self.line(100)
        self.document.erase_to((300, 100))
        self.document.end_erase()
        b = self.line(500)
        expected = [[], [a], []]
        self.assertEqual(self.document.strokes, [b])
        for strokes in expected:
            self.assertTrue(self.document.undo())
            self.assertEqual(self.document.strokes, strokes)
        self.assertFalse(self.document.undo())

    def test_clear_all_is_one_step_and_restores_everything(self):
        strokes = [self.line(y) for y in (100, 300, 500)]
        self.assertTrue(self.document.clear_all())
        self.assertEqual(self.document.strokes, [])
        self.document.undo()
        self.assertEqual(self.document.strokes, strokes)

    def test_clearing_an_empty_canvas_is_not_an_operation(self):
        self.assertFalse(self.document.clear_all())
        self.assertEqual(len(self.document.history), 0)

    def test_random_operations_can_be_undone_one_by_one(self):
        rng = random.Random(11)
        for _ in range(30):
            self.setUp()
            before = []
            for _ in range(40):
                snapshot, operations = list(self.document.strokes), len(self.document.history)
                action = rng.choice(("draw", "draw", "draw", "erase", "erase", "clear"))
                if action == "draw":
                    self.line(rng.uniform(0, 1000))
                elif action == "erase":
                    for _ in range(3):
                        self.document.erase_to((300, rng.uniform(0, 1000)))
                    self.document.end_erase()
                elif rng.random() < 0.4:
                    self.document.clear_all()
                if len(self.document.history) > operations:
                    before.append(snapshot)
            while before:
                self.assertTrue(self.document.undo())
                self.assertEqual(self.document.strokes, before.pop())
            self.assertFalse(self.document.undo())

    def test_history_and_memory_stay_bounded(self):
        document = Document(CanvasSettings(max_undo_operations=10))
        for _ in range(50):
            document.start_stroke((0, 0))
            document.add_point((100, 100))
            document.end_stroke()
            document.erase_to((50, 50))
            document.end_erase()
        self.assertEqual(len(document.history), 10)
        self.assertLessEqual(len(document._lines), 10)

    def test_colour_change_ends_the_stroke_and_colours_only_new_ink(self):
        self.document.start_stroke((0, 0))
        self.document.select_colour("green")
        self.assertIsNone(self.document.active)
        self.line(500)
        colours = [s.colour for s in self.document.strokes]
        self.assertEqual(len(set(colours)), 2)


if __name__ == "__main__":
    unittest.main()
