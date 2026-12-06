import io
import time
import tkinter as tk
import unittest
from unittest.mock import patch

from PIL import Image

from fnthink import i18n
from fnthink.settings import theme
from fnthink.settings.window import SettingsWindow
from fnthink.settings.window_state import WindowState

LABELS = {key: value for key, value in i18n.LANGUAGES["en"].catalog.items() if isinstance(value, str)}


def make_state(**overrides):
    state = {
        "type": "state", "protocol": 1, "revision": 1, "version": "1.0.1", "language": "en",
        "dataDir": "C:/data", "statusPath": "C:/data/battery.json", "selectedDeviceKey": "k1",
        "labels": LABELS,
        "settings": {"interval": 300, "low": 20, "display_mode": "tray", "group_icons": True,
                     "percent_in_icon": False, "badges": True, "filled_icons": False,
                     "animation": True, "time_left": True, "ring_style": "thin",
                     "icon_theme": "auto", "update_check": True, "full_alert": True,
                     "low_sound": True, "quiet_fullscreen": False, "bluetooth": True,
                     "keep_disconnected": False, "status_file": True},
        "autostart": True,
        "devices": [
            {"key": "k1", "name": "Mouse", "kind": "mouse", "description": "82%", "pictogram": "mouse",
             "controller": False, "brand": "default", "brandColor": False, "lowOverride": None,
             "hidden": False},
            {"key": "k2", "name": "Pad", "kind": "controller", "description": "45%", "pictogram": "gamepad",
             "controller": True, "brand": "xbox", "brandColor": True, "lowOverride": 15, "hidden": True},
        ],
        "providers": [{"name": "xbox", "label": "Xbox", "enabled": False}],
        "options": {
            "languages": [{"value": "en", "label": "English"}, {"value": "zh_CN", "label": "中文"}],
            "intervals": [{"value": 15, "label": "15 s"}, {"value": 30, "label": "30 s"},
                          {"value": 60, "label": "1 min"}, {"value": 120, "label": "2 min"},
                          {"value": 300, "label": "5 min"}],
            "thresholds": [{"value": 0, "label": "Off"}, {"value": 10, "label": "10%"}],
            "pictograms": [{"value": "", "label": "Auto"}, {"value": "mouse", "label": "Mouse"}],
            "brands": [{"value": "default", "label": "Default"}, {"value": "xbox", "label": "Xbox"}],
            "iconThemes": [{"value": "auto", "label": "Auto"}],
            "displayModes": [{"value": "taskbar", "label": "Taskbar"}, {"value": "tray", "label": "Tray"}],
        },
        "update": {"version": "", "progress": None, "installOk": False, "status": "", "message": ""},
    }
    state.update(overrides)
    return state


class FakeClient:
    def __init__(self, state):
        self.state = state
        self.commands = []
        self.catalogs = []
        self.last_catalog = 0

    def command(self, name, args=None):
        self.commands.append((name, args or {}))
        return len(self.commands)

    def catalog(self, action, **kwargs):
        self.catalogs.append((action, kwargs))
        self.last_catalog += 1
        return self.last_catalog

    def preview(self, device_key, transition=False):
        self.last_preview = getattr(self, "last_preview", 0) + 1
        return self.last_preview

    def visibility(self, visible, request_id=None):
        pass

    def closing(self):
        pass

    def close(self):
        pass


def make_png(size=48):
    output = io.BytesIO()
    Image.new("RGBA", (size, size), (200, 120, 40, 255)).save(output, format="PNG")
    import base64
    return base64.b64encode(output.getvalue()).decode("ascii")


class PageTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk(className="FnthinkBatterySettingsTests")
        except tk.TclError as error:
            raise unittest.SkipTest("Tk is unavailable: %s" % error)
        self.root.withdraw()
        self.state = make_state()
        self.client = FakeClient(self.state)
        self.window = SettingsWindow(self.root, WindowState(page="general"), theme.palette(True),
                                     LABELS, self.client, lambda snapshot: None, lambda page: None)

    def tearDown(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def page(self, name):
        self.window.show_page(name)
        self.root.update()
        return self.window.pages[name]

    def test_all_pages_build(self):
        for name in ("general", "devices", "icons", "notifications", "advanced", "about"):
            page = self.page(name)
            self.assertTrue(page.frame.winfo_ismapped(), name)

    def test_every_page_has_a_heading(self):
        for name in ("general", "devices", "icons", "notifications", "advanced", "about"):
            page = self.page(name)
            self.assertEqual(page.header.title_label.cget("text"), self.window.text("settings." + name))

    def test_choice_exposes_its_dropdown_affordance(self):
        page = self.page("general")
        self.assertIn("\u25be", page.language.cget("text"))

    def test_general_controls_send_global_settings(self):
        page = self.page("general")
        page.language._picked(1)
        page.autostart._clicked()
        page.interval._picked(1)
        page.update_check._clicked()
        self.assertIn(("setGlobal", {"key": "language", "value": "zh_CN"}), self.client.commands)
        self.assertIn(("setGlobal", {"key": "autostart", "value": False}), self.client.commands)
        self.assertIn(("setGlobal", {"key": "interval", "value": 30}), self.client.commands)
        self.assertIn(("setGlobal", {"key": "update_check", "value": False}), self.client.commands)

    def test_general_update_card_follows_state(self):
        page = self.page("general")
        self.assertFalse(page.update_card.winfo_manager())
        self.state["update"] = {"version": "1.2.0", "progress": None, "installOk": False,
                                "status": "", "message": "Ready"}
        self.window.apply_model(self.state)
        self.assertTrue(page.update_card.winfo_manager())
        self.assertIn("1.2.0", page.download.cget("text"))

    def test_notifications_threshold(self):
        page = self.page("notifications")
        page.low._picked(1)
        self.assertIn(("setGlobal", {"key": "low", "value": 10}), self.client.commands)

    def test_devices_selection_and_edits(self):
        page = self.page("devices")
        page.selector._picked(1)
        page._set_device("name", "Desk")
        page.show_device._clicked()
        page.pictogram._picked(1)
        page.low._picked(2)
        self.assertIn(("selectDevice", {"deviceKey": "k2"}), self.client.commands)
        self.assertIn(("setDevice", {"deviceKey": "k1", "field": "name", "value": "Desk"}), self.client.commands)
        self.assertIn(("setDevice", {"deviceKey": "k1", "field": "hidden", "value": True}), self.client.commands)
        self.assertIn(("setDevice", {"deviceKey": "k1", "field": "pictogram", "value": "mouse"}), self.client.commands)

    @patch("fnthink.settings.pages.devices.filedialog.askopenfilename", return_value="C:/icons/star.svg")
    def test_devices_imports_a_local_icon(self, chooser):
        page = self.page("devices")
        page._choose_icon()
        self.assertIn(("importIcon", {"deviceKey": "k1", "path": "C:/icons/star.svg"}), self.client.commands)

    def test_device_page_rebuilds_on_selection_change(self):
        page = self.page("devices")
        self.state["selectedDeviceKey"] = "k2"
        self.window.apply_model(self.state)
        self.assertIn("Pad", page.device.get("name", ""))
        self.assertTrue(page.brand_card.winfo_manager())

    def test_icons_content_mode(self):
        page = self.page("icons")
        page.content._picked(1)
        self.assertIn(("setIconContent", {"mode": "percent"}), self.client.commands)
        self.state["settings"]["percent_in_icon"] = True
        self.window.apply_model(self.state)
        self.assertTrue(page.badges_card.winfo_manager())

    def test_icons_hides_group_card_in_taskbar_mode(self):
        self.state["settings"]["display_mode"] = "taskbar"
        self.window.apply_model(self.state)
        page = self.page("icons")
        self.assertFalse(page.group_card.winfo_manager())

    def test_icon_catalog_search_details_apply(self):
        page = self.page("devices")
        catalog = page.icon_catalog
        catalog.expander.toggle()
        self.assertEqual(self.client.catalogs[-1][0], "search")
        request = self.client.last_catalog
        preview = make_png(48)
        self.window.handle_catalog({
            "type": "catalog", "id": request, "action": "search", "deviceKey": "k1", "query": "",
            "start": 0, "items": [{"id": "lucide:mouse", "name": "Mouse", "collection": "Lucide",
                                  "preview": preview},
                                 {"id": "tabler:bolt", "name": "Bolt", "collection": "Tabler",
                                  "preview": preview}],
            "total": 120, "pageCount": 3, "hasMore": True,
        })
        self.assertEqual(len(catalog._tile_widgets), 2)
        self.assertEqual(len(catalog.pager.winfo_children()), 5)
        catalog.select("lucide:mouse")
        details = self.client.last_catalog
        self.assertEqual(self.client.catalogs[-1][0], "details")
        self.window.handle_catalog({
            "type": "catalog", "id": details, "action": "details", "deviceKey": "k1",
            "detail": {"id": "lucide:mouse", "name": "Mouse", "collection": "Lucide",
                       "author": "Lucide", "license": "ISC",
                       "preview80": make_png(80), "previewActual": make_png(16), "actualSize": 16},
        })
        self.assertEqual(str(catalog.apply_button.cget("state")), "normal")
        catalog.apply_button.invoke()
        self.assertEqual(self.client.catalogs[-1][0], "apply")
        applied = self.client.last_catalog
        self.window.handle_catalog({
            "type": "catalog", "id": applied, "action": "apply", "deviceKey": "k1", "applied": True,
        })
        self.assertEqual(catalog.status.cget("text"), self.window.text("settings.iconify_saved"))

    def test_icon_catalog_ignores_a_stale_page(self):
        page = self.page("devices")
        catalog = page.icon_catalog
        catalog.expander.toggle()
        request = self.client.last_catalog
        catalog.search(50)
        self.window.handle_catalog({
            "type": "catalog", "id": request, "action": "search", "deviceKey": "k1", "query": "",
            "start": 0, "items": [{"id": "a", "name": "A", "collection": "C", "preview": ""}],
            "total": 2, "pageCount": 1, "hasMore": False,
        })
        self.assertEqual(catalog._tile_widgets, [])

    def test_device_preview_renders_80px(self):
        page = self.page("devices")
        request = self.client.last_preview
        self.window.handle_preview({"type": "preview", "id": request, "deviceKey": "k1",
                                    "size": 80, "png": make_png(80)})
        self.assertIsNotNone(page.preview._photo)
        self.assertEqual(page.preview._photo.width(), 80)
        self.assertEqual(page.preview.image.cget("image"), str(page.preview._photo))

    def test_advanced_provider_toggle(self):
        page = self.page("advanced")
        page.expander.toggle()
        page.provider_rows["xbox"]._clicked()
        self.assertIn(("setProvider", {"name": "xbox", "enabled": True}), self.client.commands)

    def test_advanced_providers_stay_collapsed_until_opened(self):
        page = self.page("advanced")
        self.assertFalse(page.expander.open)
        self.assertFalse(page.expander.body.winfo_manager())
        self.assertEqual(page.provider_rows, {})
        page.expander.toggle()
        self.assertTrue(page.expander.open)
        self.assertIn("xbox", page.provider_rows)

    def test_about_actions(self):
        page = self.page("about")
        buttons = [child for child in page.frame.winfo_children()]
        self.assertTrue(buttons)
        page.ctx.command("openData")
        self.assertIn(("openData", {}), self.client.commands)

    def test_language_change_rebuilds_pages(self):
        self.page("general")
        translated = dict(LABELS)
        translated["settings.title"] = "Einstellungen"
        self.window.apply_model(make_state(language="de", labels=translated))
        self.assertEqual(self.window.title_label.cget("text"), "Einstellungen")
        self.assertIn("general", self.window.pages)
        self.assertEqual(self.window.pages["general"].frame.cget("bg"), theme.palette(True).base)

    def test_error_bar_is_shown(self):
        page = self.page("general")
        self.window.show_error("nope")
        self.assertTrue(page.info.winfo_manager())
        self.assertIn("nope", page.info.label.cget("text"))

    def test_rapid_navigation_leaves_only_the_last_page_on_top(self):
        # Reproduce a burst of real clicks.  Pages stay laid out under the top
        # one, so every click must leave exactly the requested page raised.
        for index in range(24):
            self.window.show_page(("devices", "icons", "general", "advanced")[index % 4])
            self.root.update()
        for _ in range(30):
            self.root.update()
            time.sleep(0.01)
        self.assertEqual(self.window._current_page, "advanced")
        self.assertEqual(self.window.page_title_label.cget("text"),
                         self.window.text("settings.advanced"))
        mapped = [name for name, page in self.window.pages.items()
                  if page.frame.winfo_ismapped()]
        self.assertEqual(sorted(mapped), ["advanced", "devices", "general", "icons"])
        self.assertEqual(self.window.pages["advanced"].frame.winfo_x(), 0)
        children = [str(child) for child in self.window.content.tk.call(
            "winfo", "children", str(self.window.content))]
        self.assertEqual(children[-1], str(self.window.pages["advanced"].frame))

    def test_returning_to_a_built_page_does_not_reapply_unchanged_state(self):
        self.page("devices")
        page = self.window.pages["devices"]
        with patch.object(page, "apply", wraps=page.apply) as apply:
            self.window.show_page("icons")
            self.root.update()
            self.window.show_page("devices")
            self.root.update()
        apply.assert_not_called()

    def test_close_hides_the_window_before_saving(self):
        seen = []

        def on_close(snapshot):
            seen.append((self.root.state(), self.root.winfo_viewable(), snapshot.page))

        self.window.on_close = on_close
        self.window.close()
        self.assertEqual(seen, [("withdrawn", 0, "general")])


if __name__ == "__main__":
    unittest.main()
