import os
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from air_whiteboard import worker as worker_module
from air_whiteboard.camera import capture
from air_whiteboard.camera.capture import CameraError, Frame
from air_whiteboard.config.settings import CameraSettings, Settings, TrackingSettings
from air_whiteboard.tracking.selection import HandStatus
from air_whiteboard.tracking.tracker import HandTracker, TrackerError
from air_whiteboard.worker import TrackingWorker
from tests.fake_hands import make_hand
from tests.test_camera import FakeWebcam

SETTINGS = Settings(camera=CameraSettings(retry_every_s=0.05))


class FakeCamera:
    def __init__(self, frames):
        self.name = "Fake camera"
        self.frames = frames
        self.closed = False

    def next_frame(self, _timeout):
        if self.frames == 0:
            raise CameraError("Unplugged")
        self.frames -= 1
        time.sleep(0.005)
        return Frame(np.zeros((480, 640, 3), np.uint8), time.perf_counter())

    def close(self):
        self.closed = True


class FakeTracker:
    following = look_for_both = False

    def __init__(self, *_):
        self.closed = False

    def find_hands(self, _image, _timestamp):
        return [make_hand()]

    def close(self):
        self.closed = True


class WorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def wait_until(self, condition, seconds=5.0):
        deadline = time.monotonic() + seconds
        while not condition():
            self.assertLess(time.monotonic(), deadline, "Timed out")
            self.app.processEvents()
            time.sleep(0.005)

    def run_worker(self, cameras, tracker=FakeTracker, settings=SETTINGS):
        patches = [
            mock.patch.object(worker_module, "open_camera", side_effect=cameras),
            mock.patch.object(worker_module, "HandTracker", side_effect=tracker),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.messages, self.errors, self.updates = [], [], []
        worker = TrackingWorker(settings, 16 / 9)
        worker.status_changed.connect(self.messages.append)
        worker.failed.connect(self.errors.append)
        worker.update_ready.connect(lambda: self.updates.extend(u for u in [worker.take_all()[0]] if u))
        self.addCleanup(worker.stop)
        worker.start()
        return worker

    def test_results_arrive_and_camera_is_released(self):
        camera = FakeCamera(frames=10_000)
        worker = self.run_worker([camera])
        self.wait_until(lambda: self.updates and self.updates[-1].result.stable)
        self.assertIs(self.updates[-1].result.status, HandStatus.OK)
        worker.stop()
        self.assertTrue(camera.closed)
        self.assertTrue(worker.isFinished())

    def test_reconnects_after_the_webcam_is_unplugged(self):
        first, second = FakeCamera(frames=5), FakeCamera(frames=10_000)
        self.run_worker([first, CameraError("Not back yet"), second])
        self.wait_until(lambda: sum(m.startswith("Ready") for m in self.messages) == 2)
        self.assertTrue(first.closed)
        self.assertTrue(any("unavailable" in m for m in self.messages))
        self.assertEqual(self.errors, [])

    def test_dead_webcam_is_replaced_by_a_working_one(self):
        class FreezingWebcam(FakeWebcam):
            def read(self):
                self.count = min(self.count, 20)
                return super().read()

        webcams = [FreezingWebcam(), FakeWebcam()]
        opened = []

        def video_capture(_index, _backend):
            opened.append(webcams[min(len(opened), 1)])
            return opened[-1]

        settings = CameraSettings(retry_every_s=0.05, lost_after_s=0.4)
        with mock.patch.object(capture, "available_backends", return_value=[("Fake", 0)]), \
                mock.patch.object(capture.cv2, "VideoCapture", side_effect=video_capture):
            self.run_worker(lambda *_: capture.open_camera(settings), settings=Settings(camera=settings))
            self.wait_until(lambda: sum(m.startswith("Ready") for m in self.messages) == 2)
        self.assertTrue(webcams[0].released)
        self.assertIn("Webcam unavailable - retrying", self.messages)
        self.assertEqual(self.errors, [])

    def fast_retries(self):
        patch = mock.patch.object(worker_module.TrackingWorker, "_wait", lambda *_: time.sleep(0.01))
        patch.start()
        self.addCleanup(patch.stop)

    def test_mediapipe_failure_is_reported_after_trying_again(self):
        self.fast_retries()
        self.run_worker([], tracker=TrackerError("Broken"))
        self.wait_until(lambda: self.errors)
        self.assertEqual(self.errors, ["Hand tracking does not work: Broken"])
        self.assertEqual(self.messages.count("Hand tracking failed - trying again"), 2)

    def test_mediapipe_that_works_the_second_time_is_used(self):
        self.fast_retries()
        camera = FakeCamera(frames=10_000)
        self.run_worker([camera], tracker=[TrackerError("Broken"), FakeTracker()])
        self.wait_until(lambda: self.updates)
        self.assertEqual(self.errors, [])

    def test_mediapipe_failure_while_running_starts_it_again(self):
        self.fast_retries()

        class BreaksOnce(FakeTracker):
            def find_hands(self, *_):
                raise RuntimeError("Graph has errors")

        first, second = FakeCamera(frames=10_000), FakeCamera(frames=10_000)
        broken = BreaksOnce()
        self.run_worker([first, second], tracker=[broken, FakeTracker()])
        self.wait_until(lambda: self.updates)
        self.assertTrue(first.closed and broken.closed)
        self.assertEqual(self.errors, [])

    def test_coming_back_after_a_failure_tries_again(self):
        self.fast_retries()
        trackers = [TrackerError("Broken")] * 3 + [FakeTracker()]
        worker = self.run_worker([FakeCamera(frames=10_000)], tracker=trackers)
        self.wait_until(lambda: self.errors)
        worker.pause()
        worker.resume()
        self.wait_until(lambda: self.updates)

    def test_pause_releases_the_webcam_and_resume_opens_it_again(self):
        cameras = [FakeCamera(frames=10_000) for _ in range(3)]
        worker = self.run_worker(cameras)
        for i, camera in enumerate(cameras):
            self.updates.clear()
            self.wait_until(lambda: self.updates and self.updates[-1].result.stable)
            self.assertFalse(camera.closed)
            worker.pause()
            self.wait_until(lambda: camera.closed)
            self.updates.clear()
            for _ in range(20):
                self.app.processEvents()
                time.sleep(0.002)
            self.assertEqual((self.updates, worker.take_all()), ([], (None, [])))
            if i < 2:
                worker.resume()
                worker.resume()

    def test_very_short_pause_still_starts_a_new_session(self):
        cameras = [FakeCamera(frames=10_000), FakeCamera(frames=10_000)]
        worker = self.run_worker(cameras)
        self.wait_until(lambda: self.updates)
        worker.pause()
        worker.resume()
        self.wait_until(lambda: cameras[0].closed)
        self.updates.clear()
        self.wait_until(lambda: self.updates)
        self.assertFalse(cameras[1].closed)

    def test_pause_while_no_webcam_is_available(self):
        worker = self.run_worker([CameraError("None")] * 1000 + [FakeCamera(1)])
        self.wait_until(lambda: any("unavailable" in m for m in self.messages))
        worker.pause()
        worker.stop()
        self.assertTrue(worker.isFinished())

    def test_missing_model_file_gives_a_clear_error(self):
        with self.assertRaisesRegex(TrackerError, "could not be read"):
            HandTracker(Path("does-not-exist.task"), TrackingSettings())


if __name__ == "__main__":
    unittest.main()
