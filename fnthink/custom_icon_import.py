"""Import a user-supplied SVG, PNG or ICO as a tray icon.

The artwork is normalised to the same 1024 px master format the Iconify catalog
stores, so previews, the tray renderer and startup restore all use the existing
code paths. Nothing is fetched from the network.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from . import svg_glyph
from .iconify_catalog import SELECTED_REVISION, IconifyAsset, _hash, _selection_id

MAX_SOURCE_BYTES = 10 * 1024 * 1024
MASTER = 1024
MAX_INK = int(svg_glyph.MAX_INK_SPAN * MASTER)
MAX_RADIUS = svg_glyph.RADIUS * MASTER - 2
SUFFIXES = ('.svg', '.png', '.ico')


class IconImportError(ValueError):
    """The selected file cannot be used as a tray icon."""


def _read(path: Path) -> bytes:
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise IconImportError('The selected file cannot be read.') from exc
    if not path.is_file() or size <= 0 or size > MAX_SOURCE_BYTES:
        raise IconImportError('Choose a file between 1 byte and 10 MB.')
    try:
        return path.read_bytes()
    except OSError as exc:
        raise IconImportError('The selected file cannot be read.') from exc


def _normalise_png(data: bytes, *, ico: bool = False) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as source:
            if ico and getattr(source, 'ico', None) is not None:
                sizes = source.ico.sizes()
                if sizes:
                    source.size = max(sizes, key=lambda item: item[0] * item[1])
            if not ico and getattr(source, 'n_frames', 1) != 1:
                raise IconImportError('Animated images are not supported. Choose a still icon.')
            if source.width < 1 or source.height < 1 or source.width > 8192 or source.height > 8192:
                raise IconImportError('The image dimensions are not supported.')
            image = ImageOps.exif_transpose(source).convert('RGBA')
    except IconImportError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise IconImportError('The image cannot be read as a PNG or ICO file.') from exc
    alpha = image.getchannel('A')
    bounds = alpha.getbbox()
    if bounds is None:
        raise IconImportError('The image is fully transparent.')
    image = image.crop(bounds)
    # The tray contract keeps all ink inside a centred circle, not merely a
    # square. Fit the artwork's bounding circle before rasterising.
    radius = ((image.width / 2) ** 2 + (image.height / 2) ** 2) ** 0.5
    scale = min(MAX_INK / image.width, MAX_INK / image.height, MAX_RADIUS / radius)
    width = max(1, round(image.width * scale))
    height = max(1, round(image.height * scale))
    image = image.resize((width, height), Image.Resampling.LANCZOS)
    master = Image.new('RGBA', (MASTER, MASTER), (0, 0, 0, 0))
    master.alpha_composite(image, ((MASTER - width) // 2, (MASTER - height) // 2))
    output = io.BytesIO()
    master.save(output, format='PNG')
    return output.getvalue()


def _prepare(path: Path):
    raw = _read(path)
    suffix = path.suffix.lower()
    if suffix == '.svg':
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError as exc:
            raise IconImportError('The SVG file is not valid UTF-8 text.') from exc
        try:
            glyph = svg_glyph.prepare_glyph(text)
        except (svg_glyph.SvgGlyphError, ValueError, OSError) as exc:
            raise IconImportError('The SVG uses unsupported or unsafe content.') from exc
        png = glyph.png_bytes
    elif suffix in ('.png', '.ico'):
        png = _normalise_png(raw, ico=suffix == '.ico')
        try:
            glyph = svg_glyph.CustomGlyph.from_png(png)
        except (svg_glyph.SvgGlyphError, ValueError, OSError) as exc:
            raise IconImportError('The image cannot be used as a tray icon.') from exc
    else:
        raise IconImportError('Choose an SVG, PNG or ICO file.')
    return raw, png, glyph


def _write(folder: Path, name: str, data: bytes) -> None:
    temporary = folder / (name + '.tmp')
    try:
        temporary.write_bytes(data)
        os.replace(temporary, folder / name)
    except OSError as exc:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise IconImportError('The icon could not be saved.') from exc


def import_icon(data_dir, path) -> IconifyAsset:
    """Validate *path* and save a restorable selection under *data_dir*."""
    if not isinstance(path, (str, os.PathLike)) or not str(path).strip():
        raise IconImportError('Choose an icon file.')
    source = Path(path)
    raw, png, glyph = _prepare(source)
    source_hash = hashlib.sha256(raw).hexdigest()
    icon_id = 'custom:' + source_hash[:16]
    metadata = {
        'icon_id': icon_id,
        'collection': 'Custom import',
        'collection_id': 'custom',
        'author': {'name': 'User-supplied'},
        'license': {'name': 'User-supplied', 'url': ''},
        'license_text': 'User-supplied icon. You are responsible for its license.',
        'notices': [],
        'provenance': {},
        'current_policy': {},
        'source_url': 'local file: ' + source.name[:120],
        'source_hash': source_hash,
        'renderer_revision': svg_glyph.RENDERER_VERSION,
        'acquired_utc': datetime.now(UTC).isoformat(),
        'color_mode': glyph.color_mode,
        'modifications': 'Scaled to the tray master, centred and rasterized.',
        'png_sha256': hashlib.sha256(png).hexdigest(),
        'asset_revision': SELECTED_REVISION,
        'selection_key': _hash([SELECTED_REVISION, icon_id, svg_glyph.RENDERER_VERSION, source_hash]),
    }
    asset_id = metadata['asset_id'] = _selection_id(metadata)
    folder = Path(data_dir) / 'iconify' / 'assets' / asset_id
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise IconImportError('The icon could not be saved.') from exc
    _write(folder, 'glyph.png', png)
    _write(folder, 'metadata.json',
           json.dumps(metadata, ensure_ascii=False, sort_keys=True).encode('utf-8'))
    return IconifyAsset(asset_id, icon_id, glyph, metadata)
