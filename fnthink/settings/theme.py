"""Design tokens shared by every settings page.

One palette, one set of metrics, one place that knows the system accent and the
light/dark preference. Pages never pick a colour themselves; they ask the theme
so a later high-contrast pass has a single seam.

Values follow the app's existing tkinter windows (``whatsnew``, ``flyout``) so
the settings window does not look like a different product.
"""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import sys

DEFAULT_ACCENT = (0x00, 0x78, 0xD4)


@dataclass(frozen=True)
class Palette:
    """Opaque colours; windows drawn by tkinter cannot blend with the desktop."""
    base: str
    surface: str
    card: str
    surface_hover: str
    surface_pressed: str
    text: str
    muted: str
    line: str
    accent: str
    accent_hover: str
    on_accent: str
    link: str
    selected: str
    danger: str
    light: bool = False


DARK = Palette(
    base="#161616",
    surface="#1d1d1d",
    card="#242424",
    surface_hover="#2a2a2a",
    surface_pressed="#333333",
    text="#f4f4f4",
    muted="#a0a0a0",
    line="#333333",
    accent="#3b82f6",
    accent_hover="#5b9dff",
    on_accent="#ffffff",
    link="#6aa9ff",
    selected="#2e2e2e",
    danger="#ef4444",
)

LIGHT = Palette(
    base="#f7f7f7",
    surface="#eeeeee",
    card="#ffffff",
    surface_hover="#e7e7e7",
    surface_pressed="#dddddd",
    text="#171717",
    muted="#6b6b6b",
    line="#e3e3e3",
    accent="#1677ff",
    accent_hover="#3b8dff",
    on_accent="#ffffff",
    link="#1677ff",
    selected="#e4e4e4",
    danger="#d92d20",
    light=True,
)

# Metrics at 100 %; the window multiplies them by the monitor scale.
PAD = 28
RAIL_WIDTH = 200
RAIL_COLLAPSED = 56
TITLE_H = 48
CONTENT_MAX = 800
CARD_RADIUS = 8
ROW_H = 48
FONT_DISPLAY = 26
FONT_TITLE = 16
FONT_HEAD = 13
FONT_TEXT = 12
FONT_LABEL = 10
FONT_SMALL = 10


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


def is_light_theme() -> bool:
    """The Windows app theme, defaulting to light when the key is unreadable."""
    if sys.platform != "win32":
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, "AppsUseLightTheme")[0])
    except OSError:
        return True


def windows_accent() -> tuple[int, int, int]:
    """The user's accent colour (DWM stores it as 0xAABBGGRR)."""
    if sys.platform != "win32":
        return DEFAULT_ACCENT
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM") as key:
            value = int(winreg.QueryValueEx(key, "AccentColor")[0]) & 0xFFFFFFFF
        return (value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF)
    except (OSError, ValueError, TypeError):
        return DEFAULT_ACCENT


class _HighContrast(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint),
                ("lpszDefaultScheme", ctypes.c_wchar_p)]


def high_contrast() -> bool:
    """Whether Windows high-contrast mode is on right now."""
    if sys.platform != "win32":
        return False
    try:
        info = _HighContrast()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.SystemParametersInfoW(0x0042, info.cbSize,
                                                        ctypes.byref(info), 0):
            return False
        return bool(info.dwFlags & 0x00000001)
    except (AttributeError, OSError):
        return False


def _system_colour(index: int) -> str:
    value = int(ctypes.windll.user32.GetSysColor(index)) & 0xFFFFFF
    return "#%02x%02x%02x" % (value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF)


def high_contrast_palette() -> Palette | None:
    """A palette taken verbatim from the active Windows high-contrast scheme."""
    if not high_contrast():
        return None
    base = _system_colour(5)
    text = _system_colour(8)
    highlight = _system_colour(13)
    highlight_text = _system_colour(14)
    face = _system_colour(15)
    shadow = _system_colour(16)
    gray = _system_colour(17)
    return Palette(
        base=base, surface=base, card=face, surface_hover=face, surface_pressed=shadow,
        text=text, muted=gray, line=shadow, accent=highlight, accent_hover=highlight,
        on_accent=highlight_text, link=highlight, selected=face, danger=highlight_text,
        light=_luminance_hex(base) > 0.5,
    )


def animations_enabled() -> bool:
    """Respect Windows' animation preference instead of moving everything anyway."""
    if high_contrast():
        return False
    if sys.platform != "win32":
        return True
    try:
        enabled = ctypes.c_int(1)
        # SPI_GETCLIENTAREAANIMATION
        ok = ctypes.windll.user32.SystemParametersInfoW(
            0x1042, 0, ctypes.byref(enabled), 0)
        return bool(enabled.value) if ok else True
    except (AttributeError, OSError):
        return True


def _luminance_hex(colour: str) -> float:
    try:
        rgb = tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5))
    except (ValueError, IndexError):
        return 0.0
    return _luminance(rgb)


def palette(light: bool, accent: tuple[int, int, int] | None = None) -> Palette:
    """The base palette.

    Settings keeps its own blue brand accent instead of following the Windows
    accent: the blue is part of the neutral shell, and a green or red system
    accent would make the same rows read as warnings or success states.
    """
    forced = high_contrast_palette()
    if forced is not None:
        return forced
    chosen = LIGHT if light else DARK
    if accent is None:
        return chosen
    if light:
        button_rgb = _shade(accent, 0.2)
        link = button_rgb
    else:
        button_rgb = _shade(accent, -0.15)
        link = _tint(accent, 0.55)
    return Palette(
        **{**chosen.__dict__,
           "accent": _hex(button_rgb), "accent_hover": _hex(_tint(button_rgb, 0.12)),
           "link": _hex(link),
           "on_accent": "#000000" if _luminance(button_rgb) > 0.5 else "#ffffff"}
    )


def _tint(rgb, amount: float):
    return tuple(round(channel + (255 - channel) * amount) for channel in rgb)


def _shade(rgb, amount: float):
    if amount >= 0:
        return _tint(rgb, amount)
    return tuple(round(channel * (1 + amount)) for channel in rgb)


def _luminance(rgb) -> float:
    def linear(value):
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (linear(channel) for channel in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def enable_dpi_awareness() -> None:
    """Per-monitor v2 before Tk creates a window; otherwise every metric lies."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()


def dpi_awareness() -> int:
    """The process awareness value; 2 is per-monitor, 0 is virtualized. -1 unknown."""
    if sys.platform != "win32":
        return -1
    try:
        context = ctypes.windll.user32.GetThreadDpiAwarenessContext()
        return int(ctypes.windll.user32.GetAwarenessFromDpiAwarenessContext(context))
    except (AttributeError, OSError):
        return -1


def dpi_for_window(hwnd: int) -> int:
    """The effective DPI of the monitor the window is on."""
    if sys.platform != "win32" or not hwnd:
        return 96
    try:
        value = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd))
        return int(value) if value else 96
    except (AttributeError, OSError):
        return 96


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", _RECT),
                ("rcWork", _RECT), ("dwFlags", ctypes.c_ulong)]


def monitor_metrics(hwnd: int = 0) -> tuple[int, int, int, int, int, int]:
    """Native monitor pixels and work area for the nearest monitor.

    ``GetMonitorInfo`` reports physical pixels because the settings process is
    per-monitor DPI aware.  Using the native rectangle here is the difference
    between "the desktop is 2560 x 1600 at 150 %" and multiplying an already
    scaled 1707 x 1067 logical rectangle by 1.5 a second time.
    """
    if sys.platform != "win32":
        return (0, 0, 0, 0, 0, 0)
    user32 = ctypes.windll.user32
    try:
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        user32.MonitorFromPoint.restype = ctypes.c_void_p
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MONITORINFO)]
        user32.GetMonitorInfoW.restype = ctypes.c_bool
        if hwnd:
            monitor = user32.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)
        else:
            monitor = user32.MonitorFromPoint(_POINT(0, 0), 1)
        if monitor:
            info = _MONITORINFO()
            info.cbSize = ctypes.sizeof(info)
            if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                native_w = int(info.rcMonitor.right - info.rcMonitor.left)
                native_h = int(info.rcMonitor.bottom - info.rcMonitor.top)
                return (native_w, native_h,
                        int(info.rcWork.left), int(info.rcWork.top),
                        int(info.rcWork.right), int(info.rcWork.bottom))
    except (AttributeError, OSError, TypeError):
        pass
    try:
        width, height = int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
        return (width, height, 0, 0, width, height)
    except (AttributeError, OSError):
        return (0, 0, 0, 0, 0, 0)


def px(value: float, scale: float = 1.0) -> int:
    """A metric at 100 % -> device pixels, never smaller than one."""
    return max(1, round(value * scale))
