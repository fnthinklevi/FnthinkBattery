"""Windows composition touches that tkinter does not expose.

The window is frameless, so the only native chrome left is the DWM frame:
rounded corners, dark-mode caption hints and, where the OS supports it, the
Mica backdrop behind the opaque Tk surfaces. Everything is best-effort; a
missing dwmapi entry point must never keep Settings from opening.
"""
from __future__ import annotations

import ctypes
import sys

from . import theme

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_MAINWINDOW = 2
DWMSBT_TRANSIENTWINDOW = 3
DWMWA_COLOR_NONE = 0xFFFFFFFE


def _set(hwnd: int, attribute: int, value: int) -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        data = ctypes.c_int(value)
        result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), ctypes.c_uint(attribute), ctypes.byref(data), ctypes.sizeof(data))
        return result == 0
    except (AttributeError, OSError):
        return False


def apply_window_effects(hwnd: int, palette: theme.Palette) -> None:
    """Dark caption, rounded frame and a backdrop request on Windows 11."""
    if sys.platform != "win32":
        return
    _set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 0 if palette.light else 1)
    _set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
    _set(hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
    if not theme.high_contrast():
        # Mica for the main window, acrylic for flyouts. Tk surfaces are opaque,
        # so this only shows at the frame edge; it is still the right hint for
        # DWM and costs one attribute write.
        backdrop = DWMSBT_MAINWINDOW if not palette.light else DWMSBT_TRANSIENTWINDOW
        _set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, backdrop)


def fade_in(root, steps: int = 8):
    """A short alpha ramp that keeps first paint from flashing white.

    Returns a cancel callable so a window that closes mid-ramp does not leave a
    Tcl ``after`` command pointing at a destroyed widget.
    """
    if sys.platform != "win32" or theme.high_contrast():
        return lambda: None
    try:
        root.attributes("-alpha", 0.0)
    except Exception:
        return lambda: None
    job = {"id": None, "cancelled": False}

    def step(index: int) -> None:
        if job["cancelled"]:
            return
        try:
            root.attributes("-alpha", min(1.0, index / steps))
            if index < steps:
                job["id"] = root.after(12, step, index + 1)
            else:
                root.attributes("-alpha", 1.0)
        except Exception:
            pass

    def cancel() -> None:
        job["cancelled"] = True
        if job["id"] is not None:
            try:
                root.after_cancel(job["id"])
            except Exception:
                pass
            job["id"] = None

    job["id"] = root.after(0, step, 1)
    return cancel
