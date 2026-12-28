import time
import unittest
from unittest import mock

import numpy as np

from air_whiteboard.camera import capture
from air_whiteboard.camera.capture import Camera, CameraError, open_camera
from air_whiteboard.config.settings import CameraSettings

FAST = CameraSettings(first_frame_timeout_s=0.3, lost_after_s=0.2)


class FakeWebcam:
    def __init__(self, opened=True, pictures=10_000, delay=0.005):
        self.opened, self.pictures, self.delay = opened, pictures, delay
        self.count = 0
        self.released = False

    def isOpened(self):
        return self.opened

    def set(self, *_):
        return True

    def read(self):
        time.sleep(self.delay)
        if self.count >= self.pictures:
            return False, None
        self.count += 1
        return True, np.full((4, 4, 3), self.count % 256, np.uint8)

    def release(self):
        self.released = True


class CameraTests(unittest.TestCase):
    def test_slow_reader_gets_the_newest_picture(self):
        webcam = FakeWebcam()
        camera = Camera(webcam, "test", FAST)
        try:
            camera.next_frame(1)
            time.sleep(0.15)
            frame = camera.next_frame(1)
            self.assertGreater(int(frame.image[0, 0, 0]), 10)
            self.assertLess(time.perf_counter() - frame.timestamp, 0.05)
        finally:
            camera.close()
        self.assertTrue(webcam.released)

    def test_same_picture_is_never_given_twice(self):
        camera = Camera(FakeWebcam(delay=0.03), "test", FAST)
        try:
            first, second = camera.next_frame(1), camera.next_frame(1)
            self.assertGreater(second.timestamp, first.timestamp)
        finally:
            camera.close()

    def test_webcam_repeating_one_old_picture_counts_as_lost(self):
        class StuckWebcam(FakeWebcam):
            def read(self):
                self.count = min(self.count, 5)
                return super().read()

        webcam = StuckWebcam()
        camera = Camera(webcam, "test", FAST)
        with self.assertRaisesRegex(CameraError, "stopped"):
            for _ in range(20):
                camera.next_frame(1)
        camera.close()
        self.assertTrue(webcam.released)

    def test_unplugged_webcam_is_reported_and_released(self):
        webcam = FakeWebcam(pictures=3)
        camera = Camera(webcam, "test", FAST)
        with self.assertRaises(CameraError):
            for _ in range(10):
                camera.next_frame(1)
        camera.close()
        self.assertTrue(webcam.released)

    def open_with(self, webcams, settings=FAST):
        backends = [("Fake", 0)]
        with mock.patch.object(capture, "available_backends", return_value=backends), \
                mock.patch.object(capture.cv2, "VideoCapture", side_effect=lambda i, _: webcams[i]):
            return open_camera(settings)

    def test_falls_back_to_another_webcam(self):
        webcams = {0: FakeWebcam(opened=False), 1: FakeWebcam(pictures=0), 2: FakeWebcam()}
        camera = self.open_with(webcams)
        camera.close()
        self.assertEqual(camera.name, "Camera 2 (Fake)")
        self.assertTrue(webcams[1].released)

    def test_webcam_with_only_one_picture_is_not_accepted(self):
        webcams = {0: FakeWebcam(pictures=1), 1: FakeWebcam()}
        camera = self.open_with(webcams)
        camera.close()
        self.assertEqual(camera.name, "Camera 1 (Fake)")

    def test_search_stops_when_the_webcam_is_no_longer_wanted(self):
        opened = []
        backends = [("Fake", 0)]
        with mock.patch.object(capture, "available_backends", return_value=backends), \
                mock.patch.object(capture.cv2, "VideoCapture",
                                  side_effect=lambda i, _: opened.append(i) or FakeWebcam(opened=False)):
            with self.assertRaises(CameraError):
                open_camera(FAST, still_wanted=lambda: len(opened) < 2)
        self.assertEqual(opened, [0, 1])

    def test_no_webcam_at_all(self):
        with self.assertRaises(CameraError):
            self.open_with({i: FakeWebcam(opened=False) for i in range(4)})


if __name__ == "__main__":
    unittest.main()
