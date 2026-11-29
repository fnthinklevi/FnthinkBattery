"""Display-mode settings reach the config and the live apply hook."""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hide_rename import HideRenameTestCase, hb, make_app
from fnthink import settings_host
from fnthink.settings_model import SettingsController


class DisplayModeSettingsTests(HideRenameTestCase):
    def make_model(self, cfg=None):
        app = make_app(cfg)
        app.apply_display_settings = Mock()
        model = SettingsController(app)
        return app, model

    def test_global_keys_expose_both_display_choices(self):
        self.assertIn("display_mode", settings_host.GLOBAL_KEYS)
        self.assertIn("group_icons", settings_host.GLOBAL_KEYS)

    def test_display_mode_is_validated_and_persisted(self):
        app, model = self.make_model({"display_mode": "tray"})
        model.set_global("display_mode", "taskbar")
        self.assertEqual(app.cfg["display_mode"], "taskbar")
        self.assertEqual(self.saved[-1]["display_mode"], "taskbar")
        app.apply_display_settings.assert_called_once_with()
        with self.assertRaises(ValueError):
            model.set_global("display_mode", "deskband")
        self.assertEqual(app.cfg["display_mode"], "taskbar")

    def test_group_icons_switches_live(self):
        app, model = self.make_model({"display_mode": "tray", "group_icons": False})
        model.set_global("group_icons", True)
        self.assertTrue(app.cfg["group_icons"])
        self.assertEqual(self.saved[-1]["group_icons"], True)
        app.apply_display_settings.assert_called_once_with()

    def test_config_loader_rejects_a_bad_display_mode(self):
        self.assertTrue(hb._valid_setting("display_mode", "tray"))
        self.assertTrue(hb._valid_setting("display_mode", "taskbar"))
        self.assertFalse(hb._valid_setting("display_mode", "band"))


if __name__ == "__main__":
    unittest.main()
