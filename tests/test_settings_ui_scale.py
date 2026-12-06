import json
import tempfile
import unittest
from pathlib import Path

from fnthink.settings import ui_scale


class ModeTests(unittest.TestCase):
    def test_defaults_to_the_windows_scale(self):
        self.assertEqual(ui_scale.normalize(None), ui_scale.SYSTEM)
        self.assertEqual(ui_scale.normalize("100"), ui_scale.SYSTEM)
        self.assertEqual(ui_scale.normalize("auto"), ui_scale.SYSTEM)
        self.assertEqual(ui_scale.normalize("nonsense"), ui_scale.SYSTEM)

    def test_supported_steps(self):
        for mode in ("90", "110", "125", "150"):
            self.assertEqual(ui_scale.normalize(mode), mode)
            self.assertEqual(ui_scale.percent(mode), int(mode))

    def test_windows_scale_is_applied_exactly_once(self):
        self.assertAlmostEqual(ui_scale.scale(ui_scale.SYSTEM, 1.5, 2560, 1600), 1.5)
        self.assertAlmostEqual(ui_scale.scale("125", 1.5), 1.875)
        self.assertEqual(ui_scale.percent(ui_scale.SYSTEM), 100)

    def test_ninety_percent_shrinks_at_one_hundred_percent_windows_scale(self):
        self.assertAlmostEqual(ui_scale.scale("90", 1.0), 0.9)
        self.assertAlmostEqual(ui_scale.scale("90", 1.5), 1.35)

    def test_system_uses_native_pixels_and_never_enlarges(self):
        # 2560 x 1600 at 150 % has 1707 x 1067 logical DIPs, enough for the
        # 1280 x 800 design.  Passing the already scaled 1707 x 1067 rectangle
        # to the same formula would wrongly shrink it to the 85 % floor.
        self.assertEqual(ui_scale.density(ui_scale.SYSTEM, 1.5, 2560, 1600), 1.0)
        self.assertEqual(ui_scale.density(ui_scale.SYSTEM, 1.0, 1920, 1080), 1.0)
        self.assertAlmostEqual(ui_scale.density(ui_scale.SYSTEM, 1.0, 1366, 768), 0.96)
        self.assertEqual(ui_scale.percent(ui_scale.SYSTEM, 1.0, 1366, 768), 96)

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ui_scale.FILE_NAME
            ui_scale.save(path, "125")
            self.assertEqual(ui_scale.load(path), "125")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"uiScale": "125"})

    def test_bad_file_falls_back_without_raising(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ui_scale.FILE_NAME
            path.write_text("{", encoding="utf-8")
            self.assertEqual(ui_scale.load(path), ui_scale.SYSTEM)
            path.write_text('{"uiScale": 125}', encoding="utf-8")
            self.assertEqual(ui_scale.load(path), ui_scale.SYSTEM)

    def test_oversized_file_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ui_scale.FILE_NAME
            path.write_text(" " * (ui_scale.MAX_FILE + 1), encoding="utf-8")
            self.assertEqual(ui_scale.load(path), ui_scale.SYSTEM)


if __name__ == "__main__":
    unittest.main()
