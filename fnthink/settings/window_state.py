"""The settings window's own geometry file.

This is not application configuration: it holds where the window was, which
page it showed and which cards were open. The native window wrote
``settings-window.json`` in the data directory and the Python window must read
and write the same file, or upgrading users lose their layout.

Width and height are DIPs; x and y are physical virtual-screen coordinates.
Keeping the units distinct is what preserves the apparent size across monitors
with different scaling.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import json
import math
import os
from pathlib import Path
import tempfile

FILE_NAME = "settings-window.json"
MAX_FILE = 16384
PAGES = ("general", "devices", "icons", "notifications", "advanced", "about")


class InvalidWindowState(ValueError):
    """The file does not match the schema; the caller falls back to defaults."""


@dataclass(frozen=True)
class WindowState:
    width: int = 1280
    height: int = 900
    rail_expanded: bool = True
    x: int | None = None
    y: int | None = None
    dpi: int = 96
    monitor: str = ""
    maximized: bool = False
    page: str = "general"
    selected_device_key: str | None = None
    scroll_offset: float = 0.0
    expanded_cards: str = ""

    def with_page(self, page: str) -> "WindowState":
        return replace(self, page=page if page in PAGES else "general")


def _coordinate(value) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not -1_000_000 <= value <= 1_000_000:
        raise InvalidWindowState("invalid window coordinate")
    return value


def _device_key(value) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not 0 < len(value) <= 1024:
        raise InvalidWindowState("invalid device key")
    if any(ord(character) < 32 for character in value):
        raise InvalidWindowState("control character in device key")
    return value


def parse(text: str) -> WindowState:
    """Read any of the three schema generations the native window shipped."""
    if len(text.encode("utf-8")) > MAX_FILE:
        raise InvalidWindowState("window state file too large")
    try:
        root = json.loads(text)
    except ValueError as error:
        raise InvalidWindowState("invalid window state JSON") from error
    if not isinstance(root, dict):
        raise InvalidWindowState("window state is not an object")
    width = root.get("width")
    height = root.get("height")
    rail = root.get("railExpanded")
    if type(width) is not int or not 320 <= width <= 16384:
        raise InvalidWindowState("invalid window width")
    if type(height) is not int or not 240 <= height <= 16384:
        raise InvalidWindowState("invalid window height")
    if type(rail) is not bool:
        raise InvalidWindowState("invalid rail state")
    if len(root) == 3:
        return WindowState(width=width, height=height, rail_expanded=rail)
    x = _coordinate(root.get("x"))
    y = _coordinate(root.get("y"))
    if (x is None) != (y is None):
        raise InvalidWindowState("window position must be complete")
    dpi = root.get("dpi")
    monitor = root.get("monitor")
    maximized = root.get("maximized")
    if type(dpi) is not int or not 48 <= dpi <= 768:
        raise InvalidWindowState("invalid window DPI")
    if not isinstance(monitor, str) or len(monitor) > 128:
        raise InvalidWindowState("invalid monitor name")
    if any(ord(character) < 32 for character in monitor):
        raise InvalidWindowState("control character in monitor name")
    if type(maximized) is not bool:
        raise InvalidWindowState("invalid maximized flag")
    state = WindowState(width=width, height=height, rail_expanded=rail, x=x, y=y,
                        dpi=dpi, monitor=monitor, maximized=maximized)
    if len(root) == 8:
        return state
    if len(root) != 12:
        raise InvalidWindowState("unexpected window state fields")
    page = root.get("page")
    scroll = root.get("scrollOffset")
    cards = root.get("expandedCards")
    if page not in PAGES:
        raise InvalidWindowState("invalid settings page")
    if type(scroll) not in (int, float) or not math.isfinite(scroll) or not 0 <= scroll <= 10_000_000:
        raise InvalidWindowState("invalid scroll offset")
    if not isinstance(cards, str) or len(cards) > 256 or set(cards) - {"0", "1"}:
        raise InvalidWindowState("invalid expanded cards")
    return replace(state, page=page, selected_device_key=_device_key(root.get("selectedDeviceKey")),
                   scroll_offset=float(scroll), expanded_cards=cards)


def to_json(state: WindowState) -> str:
    """Serialize in the key set the native reader accepts (12 fields)."""
    payload = {
        "width": int(state.width),
        "height": int(state.height),
        "railExpanded": bool(state.rail_expanded),
        "x": None if state.x is None else int(state.x),
        "y": None if state.y is None else int(state.y),
        "dpi": int(state.dpi),
        "monitor": str(state.monitor),
        "maximized": bool(state.maximized),
        "page": state.page,
        "selectedDeviceKey": state.selected_device_key,
        "scrollOffset": float(state.scroll_offset),
        "expandedCards": state.expanded_cards,
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def load(path: Path) -> WindowState:
    """Defaults on a missing, unreadable or invalid file, never an exception."""
    try:
        if path.stat().st_size > MAX_FILE:
            return WindowState()
        return parse(path.read_text(encoding="utf-8"))
    except (OSError, InvalidWindowState, UnicodeDecodeError):
        return WindowState()


def save(path: Path, state: WindowState) -> None:
    """Write through a temporary file so a crash cannot truncate the layout."""
    text = to_json(state)
    parse(text)  # refuse to persist anything the reader would reject
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix=".settings-window-", suffix=".tmp", dir=path.parent)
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
