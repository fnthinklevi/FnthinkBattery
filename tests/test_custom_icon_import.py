import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from fnthink.custom_icon_import import IconImportError, import_icon
from fnthink.iconify_catalog import IconifyCatalog

SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
       '<path d="M4 4h16v16H4z"/></svg>')


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path

    def test_svg_is_saved_as_a_restorable_selection(self):
        path = self.write('square.svg', SVG.encode())
        asset = import_icon(self.root, path)
        self.assertTrue(asset.icon_id.startswith('custom:'))
        self.assertEqual(asset.metadata['asset_revision'], 'iconify-selection-v2')
        self.assertEqual(asset.metadata['source_url'], 'local file: square.svg')
        folder = self.root / 'iconify' / 'assets' / asset.id
        self.assertTrue((folder / 'glyph.png').is_file())
        metadata = json.loads((folder / 'metadata.json').read_text(encoding='utf-8'))
        self.assertEqual(metadata['asset_id'], asset.id)
        loaded = IconifyCatalog(self.root).load(asset.id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.icon_id, asset.icon_id)

    def test_png_is_centred_and_restorable(self):
        path = self.root / 'square.png'
        image = Image.new('RGBA', (8, 4), (255, 0, 0, 0))
        for x in range(2, 6):
            for y in range(1, 3):
                image.putpixel((x, y), (255, 0, 0, 255))
        image.save(path)
        asset = import_icon(self.root, path)
        self.assertEqual(asset.glyph.color_mode, 'color')
        loaded = IconifyCatalog(self.root).load(asset.id)
        self.assertIsNotNone(loaded)

    def test_fully_transparent_image_is_refused(self):
        path = self.root / 'empty.png'
        Image.new('RGBA', (4, 4), (0, 0, 0, 0)).save(path)
        with self.assertRaises(IconImportError):
            import_icon(self.root, path)

    def test_unsupported_file_is_refused(self):
        path = self.write('icon.bmp', b'BM')
        with self.assertRaises(IconImportError):
            import_icon(self.root, path)

    def test_unsafe_svg_is_refused(self):
        path = self.write('bad.svg', b'<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
        with self.assertRaises(IconImportError):
            import_icon(self.root, path)

    def test_empty_path_is_refused(self):
        with self.assertRaises(IconImportError):
            import_icon(self.root, '')


if __name__ == '__main__':
    unittest.main()
