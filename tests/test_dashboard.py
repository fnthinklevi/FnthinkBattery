"""The card popup's data rules, without Tk or hardware."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fnthink import dashboard
from fnthink.dashboard import DashboardCard, DeviceDashboard
from test_hide_rename import hb


class Measure:
    def measure(self, text):
        return len(text) * 7


class DashboardCardTests(unittest.TestCase):
    def test_card_is_plain_data_and_keeps_unknown_level(self):
        card = DashboardCard("mouse", "Viper", "Razer", None, True, False, False)
        self.assertIsNone(card.level)
        self.assertEqual(card.brand_key, "default")
        self.assertEqual(card.kind, "bluetooth")

    def test_brand_is_split_from_the_product_name(self):
        self.assertEqual(hb.split_device_brand("Razer Viper V4 Pro"), ("Razer", "Viper V4 Pro"))
        self.assertEqual(hb.split_device_brand("Sony INZONE H5"), ("Sony", "INZONE H5"))
        self.assertEqual(hb.split_device_brand("Logitech G PRO X"), ("Logitech G", "PRO X"))
        self.assertEqual(hb.split_device_brand("INZONE H5"), ("", "INZONE H5"))

    def test_long_name_is_ellipsized_to_the_card_width(self):
        self.assertEqual(DeviceDashboard._ellipsis("INZONE H5", Measure(), 80), "INZONE H5")
        shortened = DeviceDashboard._ellipsis("A very long product name", Measure(), 70)
        self.assertTrue(shortened.endswith("…"))
        self.assertLessEqual(Measure().measure(shortened), 70)

    def test_a_lone_card_keeps_the_width_it_has_beside_another(self):
        """One device must not stretch across the popup when the other disconnects."""
        width, pad, gap = 849, 27, 18          # 566, 18 and 12 DIP at 150 %
        self.assertAlmostEqual(dashboard.card_width(width, pad, gap),
                               (width - pad * 2 - gap) / 2)
        self.assertLess(dashboard.card_width(width, pad, gap), width - pad * 2)


class FeedbackTests(unittest.TestCase):
    """Settings and Refresh must answer the click, not only change the numbers."""

    TEXTS = {
        "dashboard.refreshing": "Refreshing...",
        "dashboard.refreshed": "Refreshed at {time}",
        "dashboard.opening_settings": "Opening Settings...",
        "dashboard.action_failed": "No answer yet, try again",
    }

    class Root:
        def __init__(self):
            self.pending = []

        def after(self, ms, fn=None):
            self.pending.append(fn)
            return len(self.pending)

        def after_cancel(self, ident):
            pass

    class App:
        def __init__(self):
            self.refreshes = 0
            self.settings = 0
            self.last_poll_at = 0.0
            self.fail_settings = False

        def tr(self, key, **values):
            return FeedbackTests.TEXTS[key].format(**values)

        def request_refresh(self):
            self.refreshes += 1

        def open_settings(self, page=None):
            self.settings += 1
            if self.fail_settings:
                raise RuntimeError("no companion")

    def make(self):
        card = DeviceDashboard.__new__(DeviceDashboard)
        card.app = self.App()
        card._root = self.Root()
        card.canvas = object()
        card._destroyed = False
        card._note = ""
        card._note_id = None
        card._refresh_id = None
        card._settings_state = ""
        card._settings_hold = 0.0
        card._sig = ()
        card._draw = lambda: None
        card._read_cards = lambda: []
        card.win = object()
        card.host = type("Host", (), {"_w": None})()
        card.closed = False
        card.close = lambda: setattr(card, "closed", True)
        return card

    class InlineThread:
        def __init__(self, target=None, **kwargs):
            self.target = target

        def start(self):
            self.target()

    def test_refresh_says_so_and_then_confirms_the_poll(self):
        card = self.make()
        card._invoke("refresh")
        self.assertEqual(card.app.refreshes, 1)
        self.assertEqual(card._note, "Refreshing...")
        # The poll finishes with the same numbers: still a finished refresh.
        card.app.last_poll_at = 1.0
        card._watch_refresh(card._sig, 0.0, time.monotonic() + 5)
        self.assertTrue(card._note.startswith("Refreshed at "), card._note)

    def test_refresh_gives_up_with_an_answer_instead_of_silence(self):
        card = self.make()
        card._invoke("refresh")
        card._watch_refresh(card._sig, 0.0, time.monotonic() - 1)
        self.assertEqual(card._note, "No answer yet, try again")

    def test_settings_stays_open_long_enough_to_read_the_note(self):
        card = self.make()
        with mock.patch.object(dashboard.threading, "Thread", self.InlineThread):
            card._invoke("settings")
        self.assertEqual(card.app.settings, 1)
        self.assertFalse(card.closed)          # the note is still on screen
        self.assertEqual(card._settings_state, "opened")
        self.assertEqual(card._note, "Opening Settings...")

    def test_a_settings_failure_is_reported_and_keeps_the_card(self):
        card = self.make()
        card.app.fail_settings = True
        with mock.patch.object(dashboard.threading, "Thread", self.InlineThread):
            card._invoke("settings")
        self.assertEqual(card._settings_state, "failed")
        self.assertFalse(card.closed)
        self.assertEqual(card._note, "Opening Settings...")
        card._settings_state, card._poll_id = "failed", None
        card._poll()                            # what the 100 ms poll does next
        self.assertEqual(card._note, "No answer yet, try again")


if __name__ == "__main__":
    unittest.main()
