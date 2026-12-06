"""Taskbar strip geometry and colour rules, without a display or hardware."""
import unittest
from unittest import mock

from fnthink import taskbar_strip
from fnthink.taskbar_strip import StripItem


def item(key="mouse", level=91, *, online=True, charging=False, low=False):
    return StripItem(key=key, name=key.title(), level=level, online=online,
                     charging=charging, low=low)


class StripLayoutTests(unittest.TestCase):
    def test_level_text_rejects_missing_and_out_of_range_values(self):
        self.assertEqual(taskbar_strip.level_text(91), "91%")
        self.assertEqual(taskbar_strip.level_text(0), "0%")
        self.assertEqual(taskbar_strip.level_text(100), "100%")
        for value in (None, -1, 101, True, "91"):
            with self.subTest(value=value):
                self.assertEqual(taskbar_strip.level_text(value), "-")

    def test_layout_adds_one_icon_and_one_text_span_per_device(self):
        items = [item("headset", 30), item("mouse", 93)]
        segments = taskbar_strip.layout(items, [18, 22], 1.0)
        self.assertEqual([s.key for s in segments], ["headset", "mouse"])
        self.assertEqual(segments[0].icon_x, 4)
        self.assertEqual(segments[0].text_x,
                         4 + round(taskbar_strip.ICON_DIP) + taskbar_strip.metrics(1.0, taskbar_strip.FULL)["gap"])
        self.assertGreater(segments[1].x0, segments[0].x1)
        self.assertEqual(taskbar_strip.strip_width(segments, 1.0), segments[-1].x1 + 4)

    def test_layout_scales_with_the_taskbar_dpi(self):
        one = taskbar_strip.layout([item()], [18], 1.0)
        two = taskbar_strip.layout([item()], [18], 1.5)
        self.assertGreater(two[0].width, one[0].width)
        self.assertGreater(taskbar_strip.strip_width(two, 1.5), taskbar_strip.strip_width(one, 1.0))

    def test_place_puts_the_strip_left_of_the_notification_area(self):
        taskbar = (0, 1032, 1920, 1080)
        tray = (1680, 1032, 1920, 1080)
        point = taskbar_strip.place(taskbar, tray, 120, 30, 1.0)
        self.assertIsNotNone(point)
        self.assertEqual(point[0] + 120, tray[0] - 8)
        self.assertEqual(point[1], 1032 + 9)

    def test_place_refuses_a_vertical_or_full_taskbar(self):
        vertical = (0, 0, 48, 1080)
        self.assertIsNone(taskbar_strip.place(vertical, (0, 900, 48, 1080), 120, 30, 1.0))
        full = (0, 1032, 1920, 1080)
        self.assertIsNone(taskbar_strip.place(full, (0, 1032, 1920, 1080), 500, 30, 1.0))

    def test_place_refuses_when_the_notification_area_is_too_close(self):
        taskbar = (0, 1032, 1920, 1080)
        self.assertIsNone(taskbar_strip.place(taskbar, (130, 1032, 420, 1080), 130, 30, 1.0))

    def test_colours_mark_offline_charging_low_and_normal(self):
        self.assertEqual(taskbar_strip.item_color(item(level=5, low=True), False),
                         taskbar_strip.palette(False)["low"])
        self.assertEqual(taskbar_strip.item_color(item(charging=True), False),
                         taskbar_strip.palette(False)["charging"])
        self.assertEqual(taskbar_strip.item_color(item(online=False), False),
                         taskbar_strip.palette(False)["muted"])
        self.assertEqual(taskbar_strip.item_color(item(level=None), False),
                         taskbar_strip.palette(False)["muted"])
        self.assertEqual(taskbar_strip.item_color(item(), False), taskbar_strip.palette(False)["text"])
        self.assertEqual(taskbar_strip.item_color(item(), True), taskbar_strip.palette(True)["text"])


class StripPlanTests(unittest.TestCase):
    """One device is the floor, two full segments the ceiling, icons beyond it."""

    def test_two_devices_keep_their_percentages(self):
        devices = [item("mouse", 93), item("headset", 30)]
        mode, shown, text_keys = taskbar_strip.plan_strip(devices, 1.0)
        self.assertEqual(mode, taskbar_strip.FULL)
        self.assertEqual([i.key for i in shown], ["mouse", "headset"])
        self.assertEqual(text_keys, ["mouse", "headset"])

    def test_more_devices_switch_to_icons_at_the_two_device_width(self):
        devices = [item("mouse", 93), item("headset", 30), item("keyboard", 61),
                   item("pad", 80)]
        mode, shown, text_keys = taskbar_strip.plan_strip(devices, 1.0)
        self.assertEqual(mode, taskbar_strip.ICONS)
        self.assertEqual(text_keys, [])
        ceiling = taskbar_strip.strip_items_width(devices[:2], 1.0, taskbar_strip.FULL)
        self.assertLessEqual(taskbar_strip.strip_items_width(shown, 1.0, mode), ceiling)
        self.assertGreaterEqual(len(shown), 3)

    def test_offline_devices_never_take_space(self):
        devices = [item("mouse", 93, online=False), item("headset", 30)]
        mode, shown, _ = taskbar_strip.plan_strip(devices, 1.0)
        self.assertEqual([i.key for i in shown], ["headset"])

    def test_a_tight_bar_keeps_the_neediest_percentage_and_the_other_icon(self):
        devices = [item("mouse", 93), item("headset", 30)]
        full = taskbar_strip.strip_items_width(devices, 1.0, taskbar_strip.FULL)
        mixed = taskbar_strip.strip_items_width(devices, 1.0, taskbar_strip.FULL,
                                                ["headset"])
        self.assertLess(mixed, full)
        mode, shown, text_keys = taskbar_strip.plan_strip(devices, 1.0, limit=mixed)
        self.assertEqual(mode, taskbar_strip.FULL)
        self.assertEqual([i.key for i in shown], ["mouse", "headset"])
        self.assertEqual(text_keys, ["headset"])

    def test_very_tight_bar_keeps_one_device_with_its_percentage(self):
        devices = [item("mouse", 93), item("headset", 30)]
        one = taskbar_strip.strip_items_width(devices[:1], 1.0, taskbar_strip.FULL)
        mode, shown, text_keys = taskbar_strip.plan_strip(devices, 1.0, limit=one)
        self.assertEqual(mode, taskbar_strip.FULL)
        self.assertEqual([i.key for i in shown], ["headset"])
        self.assertEqual(text_keys, ["headset"])

    def test_no_room_hides_the_strip(self):
        devices = [item("mouse", 93)]
        mode, shown, _ = taskbar_strip.plan_strip(devices, 1.0, limit=4)
        self.assertEqual(shown, [])

    def test_icons_only_still_carries_the_device_pictures(self):
        devices = [item("mouse", 93), item("headset", 30), item("keyboard", 61)]
        mode, shown, text_keys = taskbar_strip.plan_strip(devices, 1.5)
        image, segments, width = taskbar_strip.render(shown, light=False, scale=1.5,
                                                      height=45, mode=mode,
                                                      text_keys=text_keys)
        self.assertEqual(len(segments), len(shown))
        self.assertEqual(width, image.width)
        self.assertGreater(width, 0)

    def test_a_bar_with_a_few_pixels_left_falls_to_the_compact_number(self):
        devices = [item("mouse", 93), item("headset", 30)]
        one = taskbar_strip.strip_items_width(devices[:1], 1.0, taskbar_strip.FULL)
        compact = taskbar_strip.strip_items_width([devices[1]], 1.0, taskbar_strip.COMPACT,
                                                  ["headset"])
        self.assertLess(compact, one)
        mode, shown, text_keys = taskbar_strip.plan_strip(devices, 1.0, limit=compact)
        self.assertEqual(mode, taskbar_strip.COMPACT)
        self.assertEqual([i.key for i in shown], ["headset"])
        self.assertEqual(text_keys, ["headset"])

    def test_the_compact_number_drops_the_percent_sign(self):
        self.assertEqual(taskbar_strip.level_text(54, compact=True), "54")
        self.assertEqual(taskbar_strip.level_text(None, compact=True), "-")
        image, segments, width = taskbar_strip.render([item("mouse", 54)], light=True,
                                                      scale=1.5, height=45,
                                                      mode=taskbar_strip.COMPACT)
        self.assertEqual(width, image.width)


class FreeSpanTests(unittest.TestCase):
    """The gap the strip may use is measured from the picture, not window rects."""

    def band(self, blocks):
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (400, 72), (150, 175, 110))
        draw = ImageDraw.Draw(image)
        for x0, x1 in blocks:
            draw.rectangle((x0, 10, x1, 60), fill=(30, 30, 30))
        return image

    def test_the_gap_between_the_last_button_and_the_tray_is_found(self):
        band = self.band([(40, 120), (365, 395)])
        span = taskbar_strip.free_span(band, 0)
        self.assertIsNotNone(span)
        self.assertGreater(span[0], 120)
        self.assertLess(span[1], 365)
        self.assertGreaterEqual(span[1] - span[0], 150)

    def test_an_empty_bar_offers_the_whole_band(self):
        self.assertEqual(taskbar_strip.free_span(self.band([]), 0), (0, 399))

    def test_a_bar_with_nothing_before_the_tray_uses_the_whole_run(self):
        band = self.band([(40, 120)])
        span = taskbar_strip.free_span(band, 0)
        self.assertIsNotNone(span)
        self.assertEqual(span, (122, 399))

    def test_a_wallpaper_gradient_is_not_mistaken_for_a_glyph(self):
        # A translucent bar over a photo moves a few levels per column. Those
        # gentle slopes are far below a glyph edge and must not count as content,
        # or the whole bar reads as one solid block and the strip never appears.
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (400, 72))
        draw = ImageDraw.Draw(image)
        for x in range(image.width):
            draw.line((x, 0, x, 71), fill=(120 + x // 12, 150 + x // 20, 90 + x // 30))
        draw.rectangle((40, 10, 120, 60), fill=(20, 20, 20))
        self.assertEqual(taskbar_strip.free_span(image, 0), (122, 399))

    def test_a_very_long_run_is_clamped_to_its_tray_side(self):
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (1600, 72), (150, 175, 110))
        draw = ImageDraw.Draw(image)
        draw.rectangle((40, 10, 120, 60), fill=(30, 30, 30))
        self.assertEqual(taskbar_strip.free_span(image, 0), (999, 1599))

    def test_a_gap_far_from_the_tray_is_refused(self):

        from PIL import Image, ImageDraw
        image = Image.new("RGB", (1200, 72), (150, 175, 110))
        draw = ImageDraw.Draw(image)
        for x0, x1 in ((40, 120), (400, 1195)):
            draw.rectangle((x0, 10, x1, 60), fill=(30, 30, 30))
        self.assertIsNone(taskbar_strip.free_span(image, 0))

    def test_place_stays_inside_the_measured_gap(self):
        taskbar = (0, 1032, 1920, 1080)
        tray = (1680, 1032, 1920, 1080)
        span = (1500, 1600)
        point = taskbar_strip.place(taskbar, tray, 90, 30, 1.0, span)
        self.assertIsNotNone(point)
        self.assertGreaterEqual(point[0], span[0])
        self.assertLessEqual(point[0] + 90, span[1])

    def test_place_refuses_when_the_gap_is_too_narrow(self):
        taskbar = (0, 1032, 1920, 1080)
        tray = (1680, 1032, 1920, 1080)
        self.assertIsNone(taskbar_strip.place(taskbar, tray, 90, 30, 1.0, (1560, 1600)))
        self.assertIsNone(taskbar_strip.place(taskbar, tray, 150, 30, 1.0, (1400, 1520)))

    def test_fit_budget_keeps_room_for_the_gap_and_the_margin(self):
        """The run is 186 px, but a strip may only be 172 px of it."""
        taskbar = (0, 1528, 2560, 1600)
        tray = (1982, 1528, 2560, 1600)
        span = (1795, 1981)
        budget = taskbar_strip.fit_budget(tray[0], span, 1.5)
        self.assertEqual(budget, 172)
        self.assertLess(budget, span[1] - span[0])
        # A strip as wide as the run itself is not placeable, a budgeted one is.
        self.assertIsNone(taskbar_strip.place(taskbar, tray, 180, 45, 1.5, span))
        self.assertIsNotNone(taskbar_strip.place(taskbar, tray, budget, 45, 1.5, span))

    def test_every_device_offline_is_not_a_reason_to_give_up_the_strip(self):
        """A greyed device made the strip fall back instead of showing the mark."""
        offline = [item("mouse", None, online=False), item("keyboard", None, online=False)]
        mode, shown, keys = taskbar_strip.plan_strip(offline, 1.5, 234)
        self.assertEqual(shown, [])
        self.assertFalse(taskbar_strip.dropped_live(offline, shown))

        one = [item("mouse", 54), item("keyboard", None, online=False)]
        mode, shown, keys = taskbar_strip.plan_strip(one, 1.5, 234)
        self.assertTrue(shown)
        self.assertFalse(taskbar_strip.dropped_live(one, shown))
        self.assertTrue(taskbar_strip.dropped_live(one, []))

    def test_two_devices_keep_both_numbers_in_the_gap_that_dropped_one(self):
        """The bar left 172 px; tighter gaps fit both percentages instead of one."""
        items = [item("mouse", 54), item("keyboard", 100)]
        mode, shown, keys = taskbar_strip.plan_strip(items, 1.5, 172)
        width = taskbar_strip.strip_items_width(shown, 1.5, mode, keys)
        self.assertEqual([s.key for s in shown], ["mouse", "keyboard"])
        self.assertEqual(sorted(keys), ["keyboard", "mouse"])
        self.assertLessEqual(width, 172)

    def test_the_number_sits_close_to_its_pictogram(self):
        """A five DIP gap read as a hole between the glyph and the number."""
        segments = taskbar_strip.layout([item("mouse", 54)], [18], 1.5)
        segment = segments[0]
        self.assertEqual(segment.text_x - segment.icon_x,
                         taskbar_strip.metrics(1.5, taskbar_strip.FULL)["icon"]
                         + taskbar_strip.metrics(1.5, taskbar_strip.FULL)["gap"])

    def test_a_full_screen_app_is_a_reason_to_stay_out_of_sight(self):
        """A game owns the screen; the notification area is gone, so is the strip."""
        for state in (2, 3, 4):        # busy, D3D full screen, presentation
            self.assertTrue(taskbar_strip.quiet_state(state), state)
        for state in (1, 5, 6, 7):     # not present, normal, quiet time, app
            self.assertFalse(taskbar_strip.quiet_state(state), state)

    def test_a_maximized_window_does_not_count_as_a_full_screen_app(self):
        """QUNS_BUSY also reports maximized windows; only a taskbar cover hides."""
        taskbar = (0, 1032, 1920, 1080)
        self.assertTrue(taskbar_strip.rect_covers((-8, -8, 1928, 1088), taskbar))
        # Xshell 8 maximized, ending at the top of the taskbar: not full screen.
        self.assertFalse(taskbar_strip.rect_covers((-11, -11, 2571, 1539),
                                                   (0, 1528, 2560, 1600)))
        self.assertFalse(taskbar_strip.rect_covers((0, 0, 1920, 1031), taskbar))


class DeferTests(unittest.TestCase):
    """A tray icon that has just appeared must not cost the strip its place."""

    class Timer:
        started = []

        def __init__(self, seconds, fn):
            self.seconds, self.fn, self.daemon = seconds, fn, False
            DeferTests.Timer.started.append(self)

        def start(self):
            pass

    def strip(self):
        strip = taskbar_strip.TaskbarStrip.__new__(taskbar_strip.TaskbarStrip)
        strip._deferred = False
        strip._defer_done = False
        strip._destroyed = False
        strip.host = type("Host", (), {"call": lambda self, fn: True})()
        return strip

    def test_one_second_look_then_the_real_answer(self):
        DeferTests.Timer.started = []
        strip = self.strip()
        with mock.patch.object(taskbar_strip.threading, "Timer", self.Timer):
            self.assertTrue(strip._defer_once())
        self.assertEqual(len(DeferTests.Timer.started), 1)
        self.assertEqual(DeferTests.Timer.started[0].seconds, taskbar_strip.DEFER_SECONDS)
        self.assertTrue(DeferTests.Timer.started[0].daemon)
        # A redraw arriving before that look must not be taken as the answer.
        self.assertTrue(strip._defer_once())
        strip._defer_done = True
        self.assertFalse(strip._defer_once())      # the second failure is believed


if __name__ == "__main__":
    unittest.main()
