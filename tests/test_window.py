import os
import time
import unittest
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from air_whiteboard import worker as worker_module
from air_whiteboard.camera.capture import CameraError, Frame, FrameTimeout
from air_whiteboard.config.settings import CameraSettings, Settings
from air_whiteboard.drawing.document import COLOURS
from air_whiteboard.gui.window import WhiteboardWindow
from air_whiteboard.worker import TrackingWorker
from tests.fake_hands import DRAW, SPLIT, make_hand

SETTINGS = Settings(camera=CameraSettings(retry_every_s=0.05))
SCREEN = 16 / 9


def line(x_from, x_to, seconds=0.6):
    count = round(seconds * 30)
    apart = [make_hand(up=DRAW, spread=20, wrist=(x_from, 0.75))] * 10
    hold = [make_hand(up=DRAW, wrist=(x_from, 0.75))] * 8
    return apart + hold + [
        make_hand(up=DRAW, wrist=(x_from + (x_to - x_from) * i / (count - 1), 0.75))
        for i in range(count)
    ]


class ScriptedCamera:
    name = "Scripted camera"

    def __init__(self, script):
        self.script = iter(script)
        self.clock = 0.0
        self.finished = False

    def next_frame(self, _timeout):
        time.sleep(0.002)
        self.clock += 1 / 30
        try:
            entry = next(self.script)
        except StopIteration:
            self.finished = True
            entry = None
        if isinstance(entry, type):
            raise entry("test")
        image = np.zeros((480, 640, 3), np.uint8)
        frame = Frame(image, self.clock)
        hands = entry if isinstance(entry, list) else [entry] if entry else []
        FakeTracker.hands[id(image)] = hands
        FakeTracker.images.append(image)
        return frame

    def close(self):
        pass


class FakeTracker:
    following = look_for_both = False
    hands: dict = {}
    images: list = []

    def __init__(self, *_):
        pass

    def find_hands(self, image, _timestamp):
        return self.hands[id(image)]

    def close(self):
        pass


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def play(self, *scripts):
        cameras = [ScriptedCamera(script) for script in scripts]
        for name, value in (("open_camera", cameras), ("HandTracker", FakeTracker)):
            patch = mock.patch.object(worker_module, name, side_effect=value)
            patch.start()
            self.addCleanup(patch.stop)
        worker = TrackingWorker(SETTINGS, SCREEN)
        window = WhiteboardWindow(worker, SETTINGS, SCREEN)
        window.resize(1600, 900)
        window.show()
        self.addCleanup(window.close)
        worker.start()
        deadline = time.monotonic() + 10
        while not cameras[-1].finished:
            self.assertLess(time.monotonic(), deadline, "Timed out")
            self.app.processEvents()
            time.sleep(0.002)
        for _ in range(20):
            self.app.processEvents()
            time.sleep(0.002)
        return window

    def test_two_lines_with_a_gap(self):
        spread = [make_hand(up=DRAW, spread=SPLIT, wrist=(0.5, 0.75))] * 8
        window = self.play(line(0.65, 0.55) + spread + line(0.45, 0.35))
        strokes = window.document.strokes
        self.assertEqual(len(strokes), 2)
        self.assertIsNone(window.document.active)
        self.assertLess(strokes[0].points[0][0], strokes[0].points[-1][0])
        self.assertLess(strokes[0].points[-1][0] + 100, strokes[1].points[0][0])

    def test_lost_hand_leaves_no_connecting_line(self):
        window = self.play(line(0.65, 0.55) + [None] + line(0.45, 0.35))
        strokes = window.document.strokes
        self.assertEqual(len(strokes), 2)
        self.assertLess(strokes[0].points[-1][0] + 100, strokes[1].points[0][0])

    def test_camera_pause_and_disconnect_end_the_stroke(self):
        window = self.play(
            line(0.65, 0.6) + [FrameTimeout] + line(0.55, 0.5) + [CameraError],
            line(0.45, 0.4),
        )
        self.assertEqual(len(window.document.strokes), 3)
        self.assertIsNone(window.document.active)

    def test_stroke_does_not_stay_open_after_a_camera_pause(self):
        window = self.play(line(0.65, 0.6) + [FrameTimeout])
        self.assertEqual(len(window.document.strokes), 1)
        self.assertIsNone(window.document.active)

    def test_draw_in_green_then_erase_and_undo(self):
        def hold(up, x=0.65, pictures=15, **details):
            return [make_hand(up=up, wrist=(x, 0.75), **details)] * pictures

        sweep = [make_hand(wrist=(0.65 - 0.01 * i, 0.67)) for i in range(20)]
        window = self.play(
            hold("thumb index") + line(0.65, 0.55) + hold("thumb") + line(0.45, 0.35)
            + hold("thumb index middle ring pinky") + sweep + hold("")
        )
        document = window.document
        self.assertEqual(document.colour_name, "red")
        self.assertEqual(len(document.history), 3)
        remaining = len(document.strokes)
        self.assertLess(remaining, 2)
        window.grab()
        document.undo()
        self.assertEqual([s.colour for s in document.strokes], [COLOURS["green"], COLOURS["red"]])
        picture = window.canvas.grab().toImage()
        x, y = document.strokes[0].points[len(document.strokes[0].points) // 2]
        self.assertEqual(picture.pixelColor(round(x * 0.9), round(y * 0.9)), QColor(COLOURS["green"]))

    def test_undo_and_clear_all_reach_the_canvas(self):
        def hold(up, pictures):
            return [make_hand(up=up, wrist=(0.5, 0.75))] * pictures

        opened = "index middle ring pinky"
        both = [[make_hand(wrist=(0.3, 0.75)), make_hand(side="Left", wrist=(0.7, 0.75))]] * 30
        window = self.play(line(0.65, 0.55) + line(0.45, 0.35) + both)
        self.assertEqual(window.document.strokes, [])
        self.assertEqual(len(window.document.history), 3)
        picture = window.canvas.grab().toImage()
        colours = {picture.pixelColor(x, y).name() for x in range(5, 1600, 7) for y in range(5, 900, 7)}
        self.assertEqual(colours, {"#ffffff"})

        window = self.play(
            line(0.65, 0.55) + line(0.45, 0.35) + hold(opened, 12) + hold("", 25)
        )
        self.assertEqual(len(window.document.strokes), 1)

    def test_losing_the_focus_ends_the_stroke_and_nothing_connects(self):
        cameras = [ScriptedCamera(line(0.65, 0.55) * 20), ScriptedCamera(line(0.45, 0.35))]
        for name, value in (("open_camera", cameras), ("HandTracker", FakeTracker)):
            patch = mock.patch.object(worker_module, name, side_effect=value)
            patch.start()
            self.addCleanup(patch.stop)
        worker = TrackingWorker(SETTINGS, SCREEN)
        window = WhiteboardWindow(worker, SETTINGS, SCREEN)
        self.addCleanup(window.close)
        worker.start()

        def wait_for(condition):
            deadline = time.monotonic() + 10
            while not condition():
                self.assertLess(time.monotonic(), deadline, "Timed out")
                self.app.processEvents()
                time.sleep(0.001)

        wait_for(lambda: window.document.active and len(window.document.active.points) > 3)
        window.set_in_use(False)
        self.assertIsNone(window.document.active)
        self.assertEqual(window.panel.status, "Webcam paused - click here to continue")
        before = [list(s.points) for s in window.document.strokes]
        self.assertGreater(len(before[-1]), 3)
        for _ in range(50):
            self.app.processEvents()
            time.sleep(0.002)
        self.assertEqual([s.points for s in window.document.strokes], before)
        self.assertEqual(window.panel.status, "Webcam paused - click here to continue")
        window.set_in_use(True)
        wait_for(lambda: cameras[1].finished and window.document.active is None)
        self.assertEqual([s.points for s in window.document.strokes[:len(before)]], before)
        self.assertEqual(len(window.document.strokes), len(before) + 1)

    def test_status_text(self):
        window = self.play([None] * 5)
        self.assertEqual(window.panel.status, "Hand Not Detected")


if __name__ == "__main__":
    unittest.main()
