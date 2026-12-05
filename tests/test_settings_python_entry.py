import os
from pathlib import Path
import sys
import unittest
from unittest import mock

from fnthink import settings_host


class ControllerStub:
    context = {"data_dir": "C:/data"}

    def snapshot(self):
        return {"data_dir": "C:/data"}


def make_host():
    return settings_host.SettingsHost(ControllerStub())


class GateTests(unittest.TestCase):
    def test_disabled_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(settings_host.settings_python_enabled())

    def test_truthy_values(self):
        for value in ("1", "true", "TRUE", "yes", "on", " on "):
            with mock.patch.dict(os.environ, {"FNTHINKBATTERY_SETTINGS_PY": value}):
                self.assertTrue(settings_host.settings_python_enabled(), value)

    def test_falsy_values(self):
        for value in ("", "0", "false", "no", "off", "2"):
            with mock.patch.dict(os.environ, {"FNTHINKBATTERY_SETTINGS_PY": value}):
                self.assertFalse(settings_host.settings_python_enabled(), value)


class CommandTests(unittest.TestCase):
    def test_source_command_runs_the_entry_script(self):
        command = settings_host.python_settings_command()
        self.assertEqual(command[-1], "--settings")
        self.assertTrue(command[1].endswith("fnthink_battery.pyw"))
        self.assertTrue(Path(command[1]).is_file())
        self.assertTrue(Path(command[0]).is_file())

    def test_prefers_pythonw_when_present(self):
        with mock.patch.object(settings_host.sys, "executable", sys.executable):
            command = settings_host.python_settings_command()
        windowed = Path(sys.executable).with_name("pythonw.exe")
        self.assertEqual(command[0], str(windowed if windowed.is_file() else Path(sys.executable)))

    def test_frozen_command_reuses_the_executable(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "_MEIPASS", r"C:\bundle", create=True):
            self.assertEqual(settings_host.python_settings_command(), [sys.executable, "--settings"])

    def test_launch_args_default_to_the_native_companion(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(settings_host, "executable_path", return_value=Path(r"C:\x\settings.exe")):
            args = make_host()._launch_args()
        self.assertEqual(args, [r"C:\x\settings.exe", "--data-dir", "C:\\data"])

    def test_launch_args_switch_to_python(self):
        with mock.patch.dict(os.environ, {"FNTHINKBATTERY_SETTINGS_PY": "1"}), \
                mock.patch.object(settings_host, "python_settings_command", return_value=["py", "app.pyw", "--settings"]):
            args = make_host()._launch_args()
        self.assertEqual(args, ["py", "app.pyw", "--settings", "--data-dir", "C:\\data"])

    def test_launch_args_work_without_context(self):
        class Bare:
            context = None

            def snapshot(self):
                return {"data_dir": "D:/data"}

        host = settings_host.SettingsHost(Bare())
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(settings_host, "executable_path", return_value=Path("settings.exe")):
            self.assertEqual(host._launch_args(), ["settings.exe", "--data-dir", "D:\\data"])


class EntryDispatchTests(unittest.TestCase):
    def test_settings_dispatch_precedes_heavy_imports(self):
        source = (Path(__file__).resolve().parent.parent / "fnthink_battery.pyw").read_text(encoding="utf-8")
        dispatch = source.index('if "--settings" in sys.argv[1:]:')
        self.assertLess(dispatch, source.index("from fnthink import device_diagnostics"))
        self.assertLess(dispatch, source.index("from fnthink.provider_policy import"))
        block = source[dispatch:dispatch + 400]
        self.assertIn("from fnthink.settings import main", block)

    def test_parse_args_accepts_data_dir(self):
        from fnthink.settings.app import parse_args

        arguments = parse_args(["--data-dir", r"C:\data", "--page", "icons", "--unknown"])
        self.assertEqual(arguments.data_dir, r"C:\data")
        self.assertEqual(arguments.page, "icons")


if __name__ == "__main__":
    unittest.main()
