"""Persisted interface scale for the settings window.

The scale is deliberately independent of the window width.  A settings window
can be resized without making its labels grow, and the default follows the
Windows DPI scale exactly once instead of multiplying an already-scaled screen
size by the monitor scale again.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

FILE_NAME = "settings-ui.json"
MAX_FILE = 4096
SYSTEM = "system"
MODES = (SYSTEM, "90", "110", "125", "150")
DESIGN_WIDTH = 1280
DESIGN_HEIGHT = 800
_DENSITY = {SYSTEM: 1.0, "90": 0.9, "110": 1.1, "125": 1.25, "150": 1.5}


def normalize(mode) -> str:
    """Return a supported mode, falling back to the system scale."""
    if isinstance(mode, str):
        value = mode.strip().lower()
        if value in MODES:
            return value
        if value in ("100", "100%", "auto", "default"):
            return SYSTEM
    return SYSTEM


def density(mode, dpi: float = 1.0, native_width: int = 0, native_height: int = 0) -> float:
    """The user multiplier applied on top of the Windows DPI scale.

    ``system`` converts the monitor's native pixels to logical DIPs once, then
    only reduces the design slightly when the desktop is smaller than the
    1280 x 800 layout.  It never enlarges the layout on a large screen; Windows
    has already done that through ``dpi``.  Passing an already scaled
    ``winfo_screenwidth`` here would therefore be a bug, not a second opinion.
    """
    value = normalize(mode)
    if value == SYSTEM:
        if dpi > 0 and native_width > 0 and native_height > 0:
            logical_width = native_width / dpi
            logical_height = native_height / dpi
            ratio = min(logical_width / DESIGN_WIDTH, logical_height / DESIGN_HEIGHT)
            return max(0.85, min(1.0, ratio))
        return 1.0
    return _DENSITY[value]


def percent(mode, dpi: float = 1.0, native_width: int = 0, native_height: int = 0) -> int:
    """The selected percentage relative to the Windows scale."""
    return round(density(mode, dpi, native_width, native_height) * 100)


def scale(mode, dpi: float, native_width: int = 0, native_height: int = 0) -> float:
    """Physical pixels per design pixel, with the Windows scale applied once.

    The lower bound only guards against nonsense.  It must stay below 1.0 so
    the 90 % step really shrinks on a 100 % Windows desktop as well.
    """
    return max(0.5, float(dpi)) * density(mode, dpi, native_width, native_height)


def load(path: Path) -> str:
    """Read a preference; a missing or corrupt file means the system scale."""
    try:
        if path.stat().st_size > MAX_FILE:
            return SYSTEM
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return SYSTEM
        return normalize(payload.get("uiScale"))
    except (OSError, ValueError, TypeError, UnicodeDecodeError):
        return SYSTEM


def save(path: Path, mode: str) -> None:
    """Write the single UI preference atomically."""
    value = normalize(mode)
    text = json.dumps({"uiScale": value}, ensure_ascii=False, separators=(",", ":"))
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(
        prefix=".settings-ui-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            os.unlink(temporary)
        except OSError:
            pass
