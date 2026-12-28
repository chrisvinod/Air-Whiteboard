import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from air_whiteboard.config import loader
from air_whiteboard.config.loader import interpret, load_settings
from air_whiteboard.config.settings import Settings
from tools.make_config_template import TEMPLATE, template_text


def gestures(**values):
    return interpret({"overrides": {"gestures": values}})


class FileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new folder" / "settings.json"

    def write(self, text, encoding="utf-8"):
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(text, encoding=encoding)

    def test_first_start_creates_a_usable_file(self):
        first = load_settings(self.path, create=True)
        self.assertEqual((first.settings, first.problems), (Settings(), ()))
        self.assertEqual(load_settings(self.path), first)
        self.assertIn("gestures", json.loads(self.path.read_text())["overrides"])
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["settings.json"])

    def test_reading_alone_creates_nothing(self):
        load_settings(self.path)
        self.assertFalse(self.path.parent.exists())

    def test_changes_are_remembered(self):
        self.write('{"overrides": {"canvas": {"eraser_radius": 60}}}')
        for _ in range(2):
            loaded = load_settings(self.path, create=True)
            self.assertEqual(loaded.problems, ())
            self.assertEqual(loaded.settings.canvas.eraser_radius, 60)

    def test_file_saved_by_notepad_is_accepted(self):
        self.write('{"overrides": {"canvas": {"eraser_radius": 60}}}', encoding="utf-8-sig")
        self.assertEqual(load_settings(self.path).settings.canvas.eraser_radius, 60)

    def test_file_from_the_version_with_profiles_still_works(self):
        for profile in ("balanced", "easy", "strict"):
            self.write(f'{{"profile": "{profile}", "overrides": {{"canvas": {{"eraser_radius": 60}}}}}}')
            loaded = load_settings(self.path)
            self.assertEqual((loaded.settings.canvas.eraser_radius, loaded.problems), (60, ()))
            self.assertEqual(loaded.settings.gestures, Settings().gestures)

    def test_damaged_file_is_reported_and_left_alone(self):
        for text in ("", "{", "[1, 2]", "null", '{"overrides": }'):
            with self.subTest(text=text):
                self.write(text)
                loaded = load_settings(self.path, create=True)
                self.assertEqual(loaded.settings, Settings())
                self.assertEqual(len(loaded.problems), 1)
                self.assertEqual(self.path.read_text(), text)

    def test_folder_that_cannot_be_written_is_no_problem(self):
        self.path.parent.write_text("a file where the folder should be")
        self.assertEqual(load_settings(self.path, create=True).settings, Settings())


class OverrideTests(unittest.TestCase):
    def test_valid_values_replace_the_usual_ones(self):
        loaded = interpret({"overrides": {
            "gestures": {"undo_hold_s": 0.45}, "camera": {"index": 1}, "canvas": {"aspect": 1.6}}})
        self.assertEqual(loaded.problems, ())
        expected = Settings()
        self.assertEqual(loaded.settings.gestures,
                         dataclasses.replace(expected.gestures, undo_hold_s=0.45))
        self.assertEqual((loaded.settings.camera.index, loaded.settings.canvas.aspect), (1, 1.6))
        self.assertEqual(loaded.settings.tracking, expected.tracking)

    def test_wrong_values_are_ignored_one_by_one(self):
        for value in ("0.5", None, True, [1], float("nan"), float("inf"), -1, 0, 1000):
            with self.subTest(value=value):
                loaded = gestures(undo_hold_s=value, colour_hold_s=0.3)
                self.assertEqual(loaded.settings.gestures.undo_hold_s, 0.5)
                self.assertEqual(loaded.settings.gestures.colour_hold_s, 0.3)
                self.assertEqual(len(loaded.problems), 1)
                self.assertIn("gestures.undo_hold_s", loaded.problems[0])

    def test_unknown_names_are_reported(self):
        for content in ({"override": {}},
                        {"overrides": {"gesture": {}}}, {"overrides": {"gestures": {"undo": 1}}},
                        {"overrides": []}, {"overrides": {"gestures": 5}},
                        {"overrides": {"tracking": {"right_hand_label": "right"}}},
                        {"overrides": {"camera": {"index": 0.5}}}):
            with self.subTest(content=content):
                loaded = interpret(content)
                self.assertEqual((loaded.settings, len(loaded.problems)), (Settings(), 1))

    def test_contradictory_values_fall_back_together(self):
        loaded = gestures(fingers_joined=0.30)
        self.assertEqual(loaded.settings.gestures, Settings().gestures)
        self.assertEqual(len(loaded.problems), 1)

    def test_clear_all_always_takes_longest(self):
        for name in ("undo_hold_s", "colour_hold_s", "eraser_hold_s", "both_palms_hold_s"):
            for value in (0.3, 1.0, 1.8):
                limits = gestures(**{name: value}).settings.gestures
                others = (limits.drawing_hold_s, limits.colour_hold_s,
                          limits.eraser_hold_s, limits.undo_hold_s)
                with self.subTest(name=name, value=value):
                    self.assertGreaterEqual(limits.both_palms_hold_s, max(others) + 0.099)

    def test_usual_values_are_valid_themselves(self):
        loaded = interpret({"overrides": dataclasses.asdict(Settings())})
        self.assertEqual((loaded.problems, loaded.settings), ((), Settings()))

    def test_template_is_up_to_date_and_valid(self):
        self.assertEqual(TEMPLATE.read_text(encoding="utf-8"), template_text())
        self.assertEqual(interpret(json.loads(template_text())).problems, ())

    def test_nothing_about_drawings_can_be_stored(self):
        self.assertEqual(set(loader.SECTIONS),
                         {"camera", "tracking", "mapping", "smoothing", "gestures", "canvas"})


if __name__ == "__main__":
    unittest.main()
