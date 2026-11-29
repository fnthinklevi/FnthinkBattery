"""Autostart registry handling with an in-memory Run key only."""
from pathlib import Path
import sys
import unittest
from unittest import mock

from test_hide_rename import hb


class _RunKey:
    def __init__(self, access):
        self.access = access

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeRunRegistry:
    HKEY_CURRENT_USER = object()
    KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ = 1, 2, 1

    def __init__(self):
        self.values = {}
        self.mutations = []
        self.deny_open = False
        self.deny_write = False
        self.deny_delete = False

    def OpenKey(self, root, path, reserved=0, access=KEY_QUERY_VALUE):
        if root is not self.HKEY_CURRENT_USER or path != hb.RUN_KEY or reserved != 0:
            raise AssertionError("only the fake HKCU Run key is permitted")
        if self.deny_open:
            raise PermissionError("fake registry access denied")
        return _RunKey(access)

    def QueryValueEx(self, key, name):
        if not key.access & self.KEY_QUERY_VALUE:
            raise AssertionError("query without read access")
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        if not key.access & self.KEY_SET_VALUE or kind != self.REG_SZ or reserved != 0:
            raise AssertionError("invalid Run value write")
        if self.deny_write:
            raise PermissionError("fake Run value write denied")
        self.values[name] = value
        self.mutations.append(("set", name, value))

    def DeleteValue(self, key, name):
        if not key.access & self.KEY_SET_VALUE:
            raise AssertionError("delete without write access")
        if self.deny_delete:
            raise PermissionError("fake Run value deletion denied")
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]
        self.mutations.append(("delete", name))


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRunRegistry()
        patches = (
            mock.patch.dict(sys.modules, {"winreg": self.registry}),
            mock.patch.object(hb.sys, "platform", "win32"),
            mock.patch.object(hb.sys, "frozen", True, create=True),
            mock.patch.object(hb.sys, "executable", r"C:\Tools\FnthinkBattery\FnthinkBattery.exe"),
            mock.patch.object(hb, "running_from_temp", return_value=False),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.registry.values["UnrelatedApp"] = '"C:\\Other\\app.exe" --quiet'
        self.unrelated = self.registry.values["UnrelatedApp"]

    def tearDown(self):
        self.assertEqual(self.registry.values["UnrelatedApp"], self.unrelated)

    def test_enable_disable_and_repeated_disable_only_touch_own_value(self):
        self.assertFalse(hb.autostart_enabled())
        self.assertTrue(hb.set_autostart(True))
        self.assertEqual(self.registry.values[hb.APP_NAME], '"C:\\Tools\\FnthinkBattery\\FnthinkBattery.exe"')
        self.assertTrue(hb.autostart_enabled())
        self.assertTrue(hb.set_autostart(False))
        self.assertTrue(hb.set_autostart(False))
        self.assertFalse(hb.autostart_enabled())

    def test_disable_permission_denial_propagates_and_retains_run_entry(self):
        current = self.registry.values[hb.APP_NAME] = '"chosen.exe" --saved-option'
        self.registry.deny_delete = True
        with self.assertRaises(PermissionError):
            hb.set_autostart(False)
        self.assertEqual(self.registry.values[hb.APP_NAME], current)
        self.assertFalse(self.registry.mutations)

    def test_temp_copy_rejects_enable_and_refresh_without_mutation(self):
        self.registry.values[hb.APP_NAME] = '"old.exe"'
        before = dict(self.registry.values)
        with mock.patch.object(hb, "running_from_temp", return_value=True):
            with self.assertLogs("fnthink_battery", level="WARNING"):
                self.assertFalse(hb.set_autostart(True))
            self.assertFalse(hb.refresh_autostart())
            self.assertEqual(self.registry.values, before)
            self.assertTrue(hb.set_autostart(False))
        self.assertNotIn(hb.APP_NAME, self.registry.values)

    def test_non_windows_never_opens_even_fake_registry(self):
        with mock.patch.object(hb.sys, "platform", "linux"), \
                mock.patch.object(self.registry, "OpenKey", side_effect=AssertionError("registry touched")):
            self.assertFalse(hb.autostart_enabled())
            self.assertTrue(hb.set_autostart(True))
            self.assertFalse(hb.refresh_autostart())

    def test_refresh_repoints_only_enabled_frozen_copy_and_is_idempotent(self):
        self.assertFalse(hb.refresh_autostart())
        self.assertFalse(self.registry.mutations)
        self.registry.values[hb.APP_NAME] = '"C:\\Old\\FnthinkBattery.exe"'
        self.assertTrue(hb.refresh_autostart())
        self.assertEqual(self.registry.values[hb.APP_NAME], hb._launch_command())
        self.assertFalse(hb.refresh_autostart())
        self.registry.values[hb.APP_NAME] = "  " + hb._launch_command().upper() + "  "
        self.assertFalse(hb.refresh_autostart())
        self.assertEqual(len(self.registry.mutations), 1)
        with mock.patch.object(hb.sys, "frozen", False):
            self.assertFalse(hb.refresh_autostart())

    def test_refresh_write_failure_and_false_result_keep_existing_entry(self):
        old = self.registry.values[hb.APP_NAME] = '"old.exe"'
        self.registry.deny_write = True
        with self.assertLogs("fnthink_battery", level="WARNING"):
            self.assertFalse(hb.refresh_autostart())
        self.assertEqual(self.registry.values[hb.APP_NAME], old)
        with mock.patch.object(hb, "set_autostart", return_value=False):
            self.assertFalse(hb.refresh_autostart())
        self.assertEqual(self.registry.values[hb.APP_NAME], old)

    def test_source_launch_uses_quoted_pythonw_when_available_and_python_otherwise(self):
        with mock.patch.object(hb.sys, "frozen", False), \
                mock.patch.object(hb.sys, "executable", r"C:\Python Install\python.exe"):
            pythonw = str(Path(hb.sys.executable).with_name("pythonw.exe"))
            with mock.patch.object(hb.os.path, "exists", side_effect=lambda path: str(path) == pythonw):
                self.assertEqual(hb._launch_command(), f'"{pythonw}" "{Path(hb.__file__).resolve()}"')
            with mock.patch.object(hb.os.path, "exists", return_value=False):
                self.assertEqual(hb._launch_command(), f'"{hb.sys.executable}" "{Path(hb.__file__).resolve()}"')


if __name__ == "__main__":
    unittest.main()
