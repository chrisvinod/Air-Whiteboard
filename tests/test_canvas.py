import math
import os
import random
import statistics
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from air_whiteboard.config.settings import CanvasSettings
from air_whiteboard.drawing.document import COLOURS, Document
from air_whiteboard.gui.canvas import CanvasView

SCREEN = 16 / 9
WHITE = QColor("white")
RED = COLOURS["red"]


class DocumentTests(unittest.TestCase):
    def setUp(self):
        self.document = Document(CanvasSettings())

    def test_starting_again_never_connects_two_strokes(self):
        self.document.start_stroke((0, 0))
        self.document.start_stroke((500, 500))
        self.document.end_stroke()
        self.assertEqual([s.points for s in self.document.strokes], [[(0, 0)], [(500, 500)]])

    def test_holding_still_does_not_collect_points(self):
        self.document.start_stroke((100, 100))
        for _ in range(10_000):
            self.document.add_point((100.5, 100.5))
        self.assertEqual(len(self.document.active.points), 1)

    def draw(self, points):
        self.document.start_stroke(points[0])
        for point in points[1:]:
            self.document.add_point(point)

    def test_visible_ink_never_moves_while_drawing(self):
        rng = random.Random(3)
        hand = [(100 + 5 * i, 500 + rng.gauss(0, 3)) for i in range(60)]
        self.draw(hand)
        self.assertEqual(self.document.active.points, hand)

    def test_finished_line_is_smoother_and_keeps_its_ends_and_size(self):
        rng = random.Random(2)
        hand = [(200 + 4 * i, 500 + rng.gauss(0, 3)) for i in range(120)]
        self.draw(hand)
        self.document.end_stroke()
        ink = self.document.strokes[0].points
        self.assertEqual((ink[0], ink[-1], len(ink)), (hand[0], hand[-1], len(hand)))
        self.assertLess(statistics.pstdev(y for _, y in ink), 0.8 * statistics.pstdev(y for _, y in hand))

        self.draw([(500 + 30 * math.cos(i / 6), 500 + 30 * math.sin(i / 6)) for i in range(120)])
        self.document.end_stroke()
        size = statistics.mean(math.dist(p, (500, 500)) for p in self.document.strokes[1].points)
        self.assertGreater(size, 0.95 * 30)

    def test_finishing_a_fast_stroke_keeps_its_corner(self):
        self.draw([(0, 0), (100, 100), (200, 200), (300, 100), (400, 0)])
        self.document.end_stroke()
        self.assertLess(math.dist(self.document.strokes[0].points[2], (200, 200)), 3.1)

    def test_provisional_points_are_shown_but_never_kept(self):
        self.draw([(0, 0), (10, 0)])
        self.document.provisional = [(20, 0), (30, 0)]
        self.assertEqual(self.document.visible_active_stroke().points[-1], (30, 0))
        self.document.end_stroke()
        self.assertEqual(self.document.strokes[0].points, [(0, 0), (10, 0)])
        self.assertIsNone(self.document.visible_active_stroke())

    def test_points_without_a_stroke_are_ignored(self):
        self.document.add_point((5, 5))
        self.document.end_stroke()
        self.assertEqual(self.document.strokes, [])

    def test_new_strokes_are_red(self):
        self.document.start_stroke((0, 0))
        self.assertEqual(self.document.active.colour, RED)


class CanvasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.document = Document(CanvasSettings())
        self.view = CanvasView(self.document, SCREEN, eraser_radius=45)
        self.view.resize(1600, 900)

    def colour_at(self, x, y):
        area = self.view.canvas_rect()
        scale = area.height() / 1000
        picture = self.view.grab().toImage()
        return picture.pixelColor(round(area.x() + x * scale), round(area.y() + y * scale))

    def add_line(self, *points):
        self.document.start_stroke(points[0])
        for point in points[1:]:
            self.document.add_point(point)
        self.document.end_stroke()

    def test_canvas_keeps_its_shape_and_is_centred(self):
        for size in ((1600, 900), (800, 900), (1900, 500), (500, 400)):
            with self.subTest(size=size):
                self.view.resize(*size)
                area = self.view.canvas_rect()
                self.assertAlmostEqual(area.width() / area.height(), SCREEN)
                self.assertLessEqual(area.width(), size[0] + 1e-6)
                self.assertLessEqual(area.height(), size[1] + 1e-6)
                self.assertAlmostEqual(area.center().x(), size[0] / 2)
                self.assertAlmostEqual(area.center().y(), size[1] / 2)

    def test_strokes_stay_in_place_when_the_window_changes(self):
        self.add_line((200, 500), (900, 500), (1600, 500))
        for size in ((1600, 900), (900, 900), (1900, 600)):
            with self.subTest(size=size):
                self.view.resize(*size)
                self.assertEqual(self.colour_at(900, 500), QColor(RED))
                self.assertEqual(self.colour_at(900, 300), WHITE)
                self.assertEqual(self.colour_at(150, 500), WHITE)

    def test_active_and_finished_strokes_look_the_same(self):
        self.document = Document(CanvasSettings(ink_smoothing=0))
        self.view = CanvasView(self.document, SCREEN, eraser_radius=45)
        self.view.resize(1600, 900)
        self.document.start_stroke((200, 200))
        self.document.add_point((600, 700))
        self.document.add_point((900, 200))
        active = self.view.grab().toImage()
        self.document.end_stroke()
        finished = self.view.grab().toImage()
        different = sum(
            active.pixelColor(x, y).lightness() - finished.pixelColor(x, y).lightness() not in range(-60, 61)
            for x in range(150, 850, 3) for y in range(150, 700, 3)
        )
        self.assertEqual(different, 0)

    def test_ends_are_rounded(self):
        self.document.start_stroke((500, 500))
        self.document.active.width = 100
        self.document.add_point((900, 500))
        self.document.end_stroke()
        self.assertEqual(self.colour_at(460, 500), QColor(RED))
        self.assertEqual(self.colour_at(460, 460), WHITE)

    def test_pointer_is_pale_and_gets_darker_when_drawing(self):
        def lightness():
            return self.colour_at(500, 500).lightness()

        self.view.set_pointer((500, 500), drawing=False)
        pale = lightness()
        self.view.set_pointer((500, 500), drawing=True)
        strong = lightness()
        self.view.set_pointer(None)
        self.assertEqual(self.colour_at(500, 500), WHITE)
        self.assertLess(strong + 60, pale)
        self.assertLess(pale, WHITE.lightness())

    def test_eraser_is_pale_until_it_erases(self):
        def lightness():
            return self.colour_at(500 + 45, 500).lightness()

        self.view.set_eraser((500, 500), erasing=False)
        pale = lightness()
        self.view.set_eraser((500, 500), erasing=True)
        self.assertLess(lightness() + 30, pale)
        self.assertLess(pale, WHITE.lightness())
        self.view.set_eraser(None)
        self.assertEqual(lightness(), WHITE.lightness())

    def test_single_point_is_a_dot(self):
        self.add_line((500, 500))
        self.assertEqual(self.colour_at(500, 500), QColor(RED))


if __name__ == "__main__":
    unittest.main()
