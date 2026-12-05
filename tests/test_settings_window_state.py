import json
import tempfile
import unittest
from pathlib import Path

from fnthink.settings import window_state
from fnthink.settings.window_state import InvalidWindowState, WindowState


class ParseTests(unittest.TestCase):
    def test_defaults_round_trip(self):
        state = WindowState()
        self.assertEqual(window_state.parse(window_state.to_json(state)), state)

    def test_legacy_three_fields(self):
        state = window_state.parse('{"width": 900, "height": 700, "railExpanded": false}')
        self.assertEqual((state.width, state.height, state.rail_expanded), (900, 700, False))
        self.assertEqual(state.page, "general")
        self.assertIsNone(state.x)

    def test_legacy_eight_fields(self):
        text = json.dumps({"width": 900, "height": 700, "railExpanded": True, "x": 10, "y": 20,
                           "dpi": 120, "monitor": "DISPLAY1", "maximized": False})
        state = window_state.parse(text)
        self.assertEqual((state.x, state.y, state.dpi, state.monitor), (10, 20, 120, "DISPLAY1"))

    def test_full_state_without_selection(self):
        state = WindowState(x=-100, y=50, selected_device_key=None, scroll_offset=12.5,
                            expanded_cards="0101", page="icons")
        self.assertEqual(window_state.parse(window_state.to_json(state)), state)

    def test_accepts_integral_scroll_offset(self):
        text = window_state.to_json(WindowState())
        self.assertIn('"scrollOffset":0.0', text)
        self.assertEqual(window_state.parse(text).scroll_offset, 0.0)

    def test_rejects_bad_width(self):
        for width in (319, 16385, "900", None, 900.5):
            with self.assertRaises(InvalidWindowState):
                window_state.parse(json.dumps({"width": width, "height": 700, "railExpanded": True}))

    def test_rejects_partial_position(self):
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps({"width": 900, "height": 700, "railExpanded": True,
                                           "x": 10, "y": None, "dpi": 96, "monitor": "",
                                           "maximized": False}))

    def test_rejects_out_of_range_position(self):
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps({"width": 900, "height": 700, "railExpanded": True,
                                           "x": -2_000_000, "y": 0, "dpi": 96, "monitor": "",
                                           "maximized": False}))

    def test_rejects_unknown_page(self):
        payload = json.loads(window_state.to_json(WindowState()))
        payload["page"] = "plugins"
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps(payload))

    def test_rejects_control_characters(self):
        payload = json.loads(window_state.to_json(WindowState()))
        payload["selectedDeviceKey"] = "kbd\n1"
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps(payload))
        payload = json.loads(window_state.to_json(WindowState()))
        payload["monitor"] = "DISPLAY\x01"
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps(payload))

    def test_rejects_expanded_cards_beyond_binary(self):
        payload = json.loads(window_state.to_json(WindowState()))
        payload["expandedCards"] = "0102"
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps(payload))

    def test_rejects_oversized_file(self):
        with self.assertRaises(InvalidWindowState):
            window_state.parse(" " * (window_state.MAX_FILE + 1))

    def test_rejects_unknown_field_count(self):
        payload = json.loads(window_state.to_json(WindowState()))
        payload.pop("page")
        with self.assertRaises(InvalidWindowState):
            window_state.parse(json.dumps(payload))


class PersistenceTests(unittest.TestCase):
    def test_load_missing_returns_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(window_state.load(Path(folder) / "missing.json"), WindowState())

    def test_load_invalid_returns_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-window.json"
            path.write_text('{"width": 1}', encoding="utf-8")
            self.assertEqual(window_state.load(path), WindowState())

    def test_load_oversized_returns_defaults(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-window.json"
            path.write_text(" " * (window_state.MAX_FILE + 1), encoding="utf-8")
            self.assertEqual(window_state.load(path), WindowState())

    def test_save_then_load(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-window.json"
            state = WindowState(width=1024, height=768, page="advanced", expanded_cards="101")
            window_state.save(path, state)
            self.assertEqual(window_state.load(path), state)

    def test_save_leaves_no_temporary_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-window.json"
            window_state.save(path, WindowState())
            self.assertEqual([item.name for item in Path(folder).iterdir()], ["settings-window.json"])

    def test_save_rejects_unreadable_state(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings-window.json"
            with self.assertRaises(InvalidWindowState):
                window_state.save(path, WindowState(width=100))
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
