import unittest

from fnthink.settings import theme


class ThemeTests(unittest.TestCase):
    def test_dark_and_light_are_distinct(self):
        dark, light = theme.palette(False), theme.palette(True)
        self.assertFalse(dark.light)
        self.assertTrue(light.light)
        self.assertNotEqual(dark.base, light.base)

    def test_high_contrast_palette_reads_system_colours(self):
        values = {5: "#000000", 8: "#ffffff", 13: "#00ff00", 14: "#000000",
                  15: "#101010", 16: "#808080", 17: "#c0c0c0"}

        def colour(index):
            return values[index]

        original_high, original_colour = theme.high_contrast, theme._system_colour
        theme.high_contrast = lambda: True
        theme._system_colour = colour
        try:
            palette = theme.palette(True)
        finally:
            theme.high_contrast, theme._system_colour = original_high, original_colour
        self.assertEqual(palette.base, "#000000")
        self.assertEqual(palette.text, "#ffffff")
        self.assertEqual(palette.accent, "#00ff00")
        self.assertEqual(palette.on_accent, "#000000")
        self.assertEqual(palette.muted, "#c0c0c0")
        self.assertFalse(palette.light)

    def test_high_contrast_off_uses_normal_palette(self):
        original = theme.high_contrast
        theme.high_contrast = lambda: False
        try:
            palette = theme.palette(True)
        finally:
            theme.high_contrast = original
        self.assertEqual(palette.base, theme.LIGHT.base)


if __name__ == "__main__":
    unittest.main()
