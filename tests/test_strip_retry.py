"""The strip asks for its place again after a "no room" fallback.

Run from the repository root:

    python -m unittest discover -s tests
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_hide_rename import HideRenameTestCase, hb, make_app


class StripRetryTests(HideRenameTestCase):
    def test_a_failed_strip_waits_then_asks_again(self):
        app = make_app({"display_mode": "taskbar"})
        app.strip = None
        app._strip_failed = True
        app._strip_retry_at = 0.0
        started = []
        with mock.patch.object(hb.App, "start_strip", lambda self: started.append(1)), \
                mock.patch.object(hb.time, "monotonic", lambda: 1000.0):
            app.retry_strip()
        self.assertEqual(started, [1])
        self.assertTrue(app._strip_retry_at > 1000.0)

    def test_the_next_attempt_is_not_made_at_once(self):
        app = make_app({"display_mode": "taskbar"})
        app.strip = None
        app._strip_failed = True
        app._strip_retry_at = 2000.0
        started = []
        with mock.patch.object(hb.App, "start_strip", lambda self: started.append(1)), \
                mock.patch.object(hb.time, "monotonic", lambda: 1999.0):
            app.retry_strip()
        self.assertEqual(started, [])

    def test_a_running_strip_is_left_alone(self):
        app = make_app({"display_mode": "taskbar"})
        app.strip = object()
        app._strip_failed = False
        started = []
        with mock.patch.object(hb.App, "start_strip", lambda self: started.append(1)):
            app.retry_strip()
        self.assertEqual(started, [])

    def test_the_tray_choice_never_starts_the_strip(self):
        app = make_app({"display_mode": "tray"})
        app.strip = None
        app._strip_failed = True
        app._strip_retry_at = 0.0
        started = []
        with mock.patch.object(hb.App, "start_strip", lambda self: started.append(1)):
            app.retry_strip()
        self.assertEqual(started, [])

    def test_failing_over_schedules_the_next_attempt(self):
        app = make_app({"display_mode": "taskbar"})
        app.strip = None
        app._strip_failed = False
        with mock.patch.object(hb.time, "monotonic", lambda: 500.0), \
                mock.patch.object(hb.App, "refresh_tray_presentation", lambda self: None):
            app.fail_strip("no room left of the notification area")
        self.assertTrue(app._strip_failed)
        self.assertEqual(app._strip_retry_at, 500.0 + hb.STRIP_RETRY_SECONDS)


if __name__ == "__main__":
    unittest.main()
