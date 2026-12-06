# Modifications Copyright (c) 2026 fnthinklevi
# SPDX-License-Identifier: Apache-2.0

"""A small strip left of the notification area: "headset 30%  mouse 93%".

Windows has no public API for a DeskBand any more, so the strip is a borderless,
topmost, non-activating popup window owned by the taskbar. It is a per-pixel-alpha
layered window (UpdateLayeredWindow), not a colour-keyed one: a colour key leaves
magenta fringes around every antialiased glyph and cannot round a corner over a
translucent taskbar.

The window lives on the flyout's tkinter thread because that thread already runs
the only Windows message loop in the process. Drawing is Pillow; no Tk widget is
created, so the strip costs no Tcl/Tk widgets of its own.

The taskbar itself is never modified. Geometry, DPI and the notification-area
anchor are read with user32; every drawing coordinate is physical pixels because
the process is already DPI aware (flyout.enable_dpi_awareness()).
"""
from __future__ import annotations

from dataclasses import dataclass
import logging
import os
import sys
import threading
import time
from typing import List, Optional, Sequence, Tuple

log = logging.getLogger("fnthink_battery")

HEIGHT_DIP = 30
ICON_DIP = 18
TEXT_DIP = 12
TEXT_GAP_DIP = 3               # between a pictogram and its number
SEGMENT_GAP_DIP = 8            # between two devices
PAD_DIP = 4
TRAY_GAP_DIP = 8
MIN_WIDTH = 8
DEFER_SECONDS = 0.6             # a second look before the strip gives its place away
MAX_GAP = 600                   # longest empty run the strip trusts; longer runs are
                                # clamped to this from the notification-area edge
HOVER_RADIUS_DIP = 6

# Layout styles. FULL is the pictogram plus the percentage; ICONS keeps the
# pictogram only, for bars with more than two devices; COMPACT keeps pictogram and
# percentage but trims the padding, for a bar that leaves almost nothing. All are
# capped by the width two FULL segments need, so the strip never gets wider.
FULL = 0
ICONS = 3
COMPACT = 4
MAX_FULL_DEVICES = 2


def metrics(scale: float, mode: int = FULL) -> dict:
    """Pixel sizes for one layout style at the taskbar's DPI scale."""
    if mode == ICONS:
        return dict(icon=max(16, round(ICON_DIP * scale)), text=0, gap=0,
                    seg=max(6, round(8 * scale)), pad=max(2, round(PAD_DIP * scale)))
    if mode == COMPACT:
        return dict(icon=max(16, round(ICON_DIP * scale)), text=max(9, round(TEXT_DIP * scale)),
                    gap=max(2, round(2 * scale)), seg=max(4, round(6 * scale)),
                    pad=max(1, round(1 * scale)))
    return dict(icon=max(16, round(ICON_DIP * scale)), text=max(9, round(TEXT_DIP * scale)),
                gap=max(3, round(TEXT_GAP_DIP * scale)), seg=max(8, round(SEGMENT_GAP_DIP * scale)),
                pad=max(2, round(PAD_DIP * scale)))


# ------------------------------------------------------------------ pure layout
@dataclass(frozen=True)
class StripItem:
    """One device as the strip needs it. Rendering details stay in the app."""

    key: str
    name: str
    level: Optional[int]
    online: bool
    charging: bool
    low: bool
    kind: str = "bluetooth"
    brand: str = "default"
    brand_color: bool = False
    custom: object = None


@dataclass(frozen=True)
class Segment:
    key: str
    x0: int
    x1: int
    icon_x: int
    text_x: int
    width: int


def level_text(level: Optional[int], compact: bool = False) -> str:
    """The number the strip shows. None and out-of-range values are "-".

    The compact style drops the percent sign: a bar with a few pixels to spare
    still gets the pictogram and a readable number.
    """
    if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= 100:
        return "-"
    return str(level) if compact else f"{level}%"


def palette(light: bool) -> dict:
    """Taskbar colours, close to the Windows shell palette."""
    if light:
        return dict(text="#202020", muted="#6B6B6B", low="#C42B1C",
                    charging="#0F7B4F", accent="#0067C0",
                    text_rgb=(32, 32, 32), muted_rgb=(107, 107, 107),
                    low_rgb=(196, 43, 28), charging_rgb=(15, 123, 79))
    return dict(text="#FFFFFF", muted="#A0A0A0", low="#FF99A4",
                charging="#6CD4A0", accent="#60CDFF",
                text_rgb=(255, 255, 255), muted_rgb=(160, 160, 160),
                low_rgb=(255, 153, 164), charging_rgb=(108, 212, 160))


def item_color(item: StripItem, light: bool) -> str:
    """Muted when absent, green while charging, red at the low threshold."""
    p = palette(light)
    if not item.online:
        return p["muted"]
    if item.charging:
        return p["charging"]
    if item.low:
        return p["low"]
    if item.level is None:
        return p["muted"]
    return p["text"]


def item_rgb(item: StripItem, light: bool) -> Tuple[int, int, int]:
    p = palette(light)
    if not item.online:
        return p["muted_rgb"]
    if item.charging:
        return p["charging_rgb"]
    if item.low:
        return p["low_rgb"]
    if item.level is None:
        return p["muted_rgb"]
    return p["text_rgb"]


def layout(items: Sequence[StripItem], text_widths: Sequence[int], scale: float,
           *, icon_dip: float = ICON_DIP, gap_dip: float = TEXT_GAP_DIP,
           seg_dip: float = SEGMENT_GAP_DIP, pad_dip: float = PAD_DIP) -> List[Segment]:
    """Lay out icon + percentage pairs, left to right.

    `text_widths` are measured in physical pixels by the caller's font. The
    returned x1 includes the hover underline but not the gap to the next item.
    """
    return layout_px(items, text_widths,
                     icon=max(0, round(icon_dip * scale)),
                     gap=max(0, round(gap_dip * scale)),
                     seg=max(8, round(seg_dip * scale)),
                     pad=max(2, round(pad_dip * scale)))


def layout_px(items: Sequence[StripItem], text_widths: Sequence[int], *,
              icon: int, gap: int, seg: int, pad: int) -> List[Segment]:
    """`layout` for callers that already converted the metrics to pixels."""
    if len(items) != len(text_widths):
        raise ValueError("each item needs one text width")
    x = pad
    result = []
    for item, text_width in zip(items, text_widths):
        width = icon + gap + max(0, int(text_width))
        result.append(Segment(item.key, x, x + width, x, x + icon + gap, width))
        x += width + seg
    return result


def strip_width(segments: Sequence[Segment], scale: float,
                *, pad_dip: float = PAD_DIP) -> int:
    if not segments:
        return 0
    return segments[-1].x1 + max(2, round(pad_dip * scale))


def place(taskbar: Tuple[int, int, int, int], tray: Tuple[int, int, int, int],
          width: int, height: int, scale: float,
          span: Optional[Tuple[int, int]] = None) -> Optional[Tuple[int, int]]:
    """Place the strip immediately left of the notification area.

    With `span` (the measured empty run) the strip is right-aligned inside it, so
    it can never sit on a task button or on a notification glyph, whatever the
    shell reports for window rectangles. Without a measurement it is pinned left
    of the notification area. Only horizontal taskbars (top or bottom) are
    supported; no room returns None and the caller leaves the tray icons on.
    """
    left, top, right, bottom = taskbar
    if right - left <= bottom - top:
        return None
    tray_left = tray[0]
    gap = max(4, round(TRAY_GAP_DIP * scale))
    hair = max(1, round(2 * scale))
    available = tray_left - left - gap
    if available < max(MIN_WIDTH, round(24 * scale)):
        return None
    bound = tray_left - gap
    if span is not None:
        bound = min(bound, span[1] - hair)
        if span[0] + hair > bound - width:
            return None
    x = bound - width
    if x < left + gap:
        return None
    if span is not None and x < span[0] + hair:
        return None
    if x + width > tray_left - hair:
        return None
    y = top + max(0, (bottom - top - height) // 2)
    return x, y


def fit_budget(tray_left: int, span: Tuple[int, int], scale: float) -> int:
    """The width a strip may plan for inside the measured run `span`.

    place() keeps a gap to the notification area and a hair margin inside the
    run, so planning against the raw run width can pick a layout that then does
    not fit - a strip that falls back to tray icons over five pixels.
    """
    gap = max(4, round(TRAY_GAP_DIP * scale))
    hair = max(1, round(2 * scale))
    right = min(span[1] - hair, tray_left - gap)
    return max(0, right - (span[0] + hair))


def dropped_live(items: Sequence[StripItem], shown: Sequence[StripItem]) -> bool:
    """True when a reachable device was left out because the bar had no room.

    Every device offline is not "no room": the placeholder is a bare pictogram
    and still fits, so the strip keeps its place instead of falling back to the
    notification-area icons until a device answers again.
    """
    return not shown and any(item.online for item in items)


def horizontal_taskbar(taskbar: Tuple[int, int, int, int]) -> bool:
    left, top, right, bottom = taskbar
    return right - left > bottom - top


# ------------------------------------------------------------------ Win32 geometry
def quiet_state(state: int) -> bool:
    """True for the shell states in which it hides its own notification UI.

    2 QUNS_BUSY (a full-screen application or presentation settings), 3
    QUNS_RUNNING_D3D_FULL_SCREEN, 4 QUNS_PRESENTATION_MODE.
    """
    return state in (2, 3, 4)


def rect_covers(rect, area) -> bool:
    """True when one physical-pixel rectangle covers the other completely."""
    return (rect[0] <= area[0] and rect[1] <= area[1]
            and rect[2] >= area[2] and rect[3] >= area[3])


def foreground_covers_taskbar(taskbar) -> bool:
    """True only for a real full-screen window, not a maximized app.

    Windows reports QUNS_BUSY for some maximized windows too (Xshell 8 is one),
    even though the notification area is still visible.  In that state the
    shell's answer alone would keep the strip hidden until the app loses focus.
    """
    if sys.platform != "win32" or taskbar is None:
        return False
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return False
        r = wintypes.RECT()
        if not u.GetWindowRect(hwnd, ctypes.byref(r)):
            return False
        return rect_covers((r.left, r.top, r.right, r.bottom), taskbar)
    except Exception:
        log.debug("taskbar strip: foreground geometry failed", exc_info=True)
        return False


def bars_hidden(taskbar=None) -> bool:
    """True when a full-screen application really owns the screen.

    The strip is a topmost window, so unlike the notification area it would keep
    floating over a game. Ask the shell the question it asks itself before it
    shows a toast.  QUNS_BUSY is not enough on its own: it also covers maximized
    windows that leave the taskbar visible, so for that state the foreground
    window must actually cover the taskbar rectangle.
    """
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        state = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            if state.value in (3, 4):       # D3D full screen, presentation mode
                return True
            if state.value == 2:            # busy: full screen or a maximized app
                return foreground_covers_taskbar(taskbar)
    except Exception:
        log.debug("taskbar strip: notification state failed", exc_info=True)
    return False


def taskbar_geometry() -> Optional[dict]:
    """Return the main taskbar and its notification area in physical pixels.

    None means there is no usable horizontal taskbar right now: Explorer is not
    running, the bar is vertical, or it is auto-hidden off screen.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        u.FindWindowExW.restype = ctypes.c_void_p
        u.FindWindowExW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p]
        u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.RECT)]
        u.IsWindowVisible.argtypes = [ctypes.c_void_p]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.MonitorFromWindow.restype = ctypes.c_void_p
        u.MonitorFromWindow.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        get_dpi = getattr(u, "GetDpiForWindow", None)
        if get_dpi is not None:
            get_dpi.argtypes = [ctypes.c_void_p]
            get_dpi.restype = wintypes.UINT

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        hwnd = u.FindWindowW("Shell_TrayWnd", None)
        if not hwnd or not u.IsWindowVisible(hwnd):
            return None
        r = wintypes.RECT()
        if not u.GetWindowRect(hwnd, ctypes.byref(r)):
            return None
        taskbar = (r.left, r.top, r.right, r.bottom)
        if not horizontal_taskbar(taskbar):
            return None

        tray_hwnd = u.FindWindowExW(hwnd, None, "TrayNotifyWnd", None)
        tray = None
        if tray_hwnd:
            tr = wintypes.RECT()
            if u.GetWindowRect(tray_hwnd, ctypes.byref(tr)):
                tray = (tr.left, tr.top, tr.right, tr.bottom)
        scale = 1.0
        if get_dpi is not None:
            try:
                scale = max(1.0, float(get_dpi(hwnd)) / 96.0)
            except Exception:
                scale = 1.0

        hmon = u.MonitorFromWindow(hwnd, 2)          # DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if hmon and u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            monitor = (mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom)
        else:
            monitor = (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1))

        if tray is None:
            # A third-party shell may omit TrayNotifyWnd. Leave room for the clock
            # and the overflow chevron rather than covering them.
            tray = (taskbar[2] - round(190 * scale), taskbar[1], taskbar[2], taskbar[3])

        # Auto-hide: when the bar has slid away its rectangle is almost entirely
        # outside the monitor. Keep the strip hidden until the user reveals it.
        if taskbar[1] >= monitor[3] - max(2, round(3 * scale)):
            return None
        if taskbar[3] <= monitor[1] + max(2, round(3 * scale)):
            return None

        return dict(taskbar=taskbar, tray=tray, scale=scale, monitor=monitor)
    except Exception:
        log.debug("taskbar strip: geometry unavailable", exc_info=True)
        return None


# ------------------------------------------------------------------ bitmap rendering
_FONT_NAMES = ("SegUIVar.ttf", "segoeui.ttf", "seguisb.ttf")
_font_file: Optional[str] = None
_font_cache: dict = {}


def _font_path() -> Optional[str]:
    global _font_file
    if _font_file is not None:
        return _font_file or None
    folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    _font_file = ""
    for name in _FONT_NAMES:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            _font_file = path
            break
    return _font_file or None


def strip_font(size: int):
    """The percentage font at an explicit physical pixel size."""
    from PIL import ImageFont
    size = max(9, int(size))
    font = _font_cache.get(size)
    if font is not None:
        return font
    path = _font_path()
    try:
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()
    _font_cache[size] = font
    return font


def build_segments(items: Sequence[StripItem], scale: float, mode: int = FULL,
                   text_keys: Optional[Sequence[str]] = None) -> Tuple[list, int]:
    """Segments and total width. `text_keys` limits which items print a number."""
    m = metrics(scale, mode)
    if not items:
        return [], max(round(20 * scale), m["icon"] + round(8 * scale))
    wanted = None if text_keys is None else set(text_keys)
    font = strip_font(m["text"]) if m["text"] else None
    segments = []
    x = m["pad"]
    for item in items:
        with_text = font is not None and (wanted is None or item.key in wanted)
        label = level_text(item.level, compact=mode == COMPACT)
        text_width = int(round(font.getlength(label))) if with_text else 0
        width = m["icon"] + ((m["gap"] + text_width) if with_text else 0)
        segments.append(Segment(item.key, x, x + width, x, x + m["icon"] + m["gap"], width))
        x += width + m["seg"]
    return segments, segments[-1].x1 + m["pad"]


def strip_items_width(items: Sequence[StripItem], scale: float, mode: int = FULL,
                      text_keys: Optional[Sequence[str]] = None) -> int:
    """The strip's pixel width for one layout style, without rendering it."""
    return build_segments(items, scale, mode, text_keys)[1]


def plan_strip(items: Sequence[StripItem], scale: float,
               limit: Optional[int] = None) -> Tuple[int, List[StripItem], List[str]]:
    """Pick the layout style, the devices that fit and which ones print a number.

    Up to two devices show pictogram and percentage. More than two keep the same
    maximum width (the width two full segments need) and switch to pictograms
    only, so the strip never grows past that. When the bar leaves less room, the
    device that needs attention keeps its percentage and the other one drops to
    its pictogram; a single device with its percentage is the smallest strip.
    """
    live = [item for item in items if item.online]
    if not live:
        return FULL, [], []
    text_all = [item.key for item in live]
    if len(live) > MAX_FULL_DEVICES:
        mode = ICONS
        budget = strip_items_width(live[:MAX_FULL_DEVICES], scale, FULL, text_all[:MAX_FULL_DEVICES])
        keep = list(live)
        while keep and strip_items_width(keep, scale, mode) > budget:
            keep.pop()
        if limit is not None:
            while keep and strip_items_width(keep, scale, mode) > limit:
                keep.pop()
        return mode, keep, []

    mode = FULL
    budget = strip_items_width(live[:MAX_FULL_DEVICES], scale, FULL, text_all)
    if _fits(live, scale, mode, text_all, budget, limit):
        return mode, list(live), text_all

    neediest = min(live, key=_urgency)
    mixed = [neediest.key]
    if len(live) > 1 and _fits(live, scale, mode, mixed, budget, limit):
        return mode, list(live), mixed
    if _fits([neediest], scale, mode, mixed, budget, limit):
        return mode, [neediest], mixed
    # A bar with only a few pixels to spare: tighter padding and no percent sign.
    if _fits(live, scale, COMPACT, text_all, budget, limit):
        return COMPACT, list(live), text_all
    if len(live) > 1 and _fits(live, scale, COMPACT, mixed, budget, limit):
        return COMPACT, list(live), mixed
    if _fits([neediest], scale, COMPACT, mixed, budget, limit):
        return COMPACT, [neediest], mixed
    return mode, [], []


def _fits(items: Sequence[StripItem], scale: float, mode: int, text_keys: Sequence[str],
          budget: int, limit: Optional[int]) -> bool:
    width = strip_items_width(items, scale, mode, text_keys)
    if width > budget:
        return False
    return limit is None or width <= limit


def _urgency(item: StripItem) -> tuple:
    """Sort key: charging last, then the lowest percentage first."""
    if item.charging:
        return (2, 0)
    if item.level is None:
        return (1, 0)
    return (0, item.level)

def render(items: Sequence[StripItem], *, light: bool, scale: float, height: int,
           hover: str = "", placeholder=None, filled: bool = True,
           mode: int = FULL, text_keys: Optional[Sequence[str]] = None
           ) -> Tuple[object, List[Segment], int]:
    """Draw the whole strip into one RGBA image.

    Returns (image, segments, width). Pure Pillow: no window, no Tk, so previews
    render exactly the pixels the taskbar will show.
    """
    from PIL import Image, ImageDraw

    height = max(16, int(height))
    m = metrics(scale, mode)
    font = strip_font(m["text"]) if m["text"] else None
    icon_px = m["icon"]

    if not items:
        plain = metrics(scale, FULL)
        width = max(round(20 * scale), plain["icon"] + round(8 * scale))
        image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        if placeholder is not None:
            art = placeholder.convert("RGBA")
            if art.size != (plain["icon"], plain["icon"]):
                art = art.resize((plain["icon"], plain["icon"]), Image.Resampling.LANCZOS)
            image.alpha_composite(art, ((width - plain["icon"]) // 2,
                                        (height - plain["icon"]) // 2))
        return image, [Segment("", 0, width, 0, 0, width)], width

    wanted = None if text_keys is None else set(text_keys)
    segments, width = build_segments(items, scale, mode, text_keys)
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    draw = ImageDraw.Draw(image)
    radius = max(4, round(HOVER_RADIUS_DIP * scale))
    for item, seg in zip(items, segments):
        if hover and item.key == hover:
            # A shell-like hover chip: white on a dark bar, black on a light one.
            tint = (0, 0, 0, 20) if light else (255, 255, 255, 28)
            draw.rounded_rectangle((seg.x0 - round(3 * scale), round(1 * scale),
                                    seg.x1 + round(3 * scale), height - round(1 * scale)),
                                   radius=radius, fill=tint)
        if icon_px > 0:
            art = _glyph(item, icon_px, item_rgb(item, light), filled)
            if art is not None:
                image.alpha_composite(art, (seg.icon_x, (height - icon_px) // 2))
        if font is not None and (wanted is None or item.key in wanted):
            draw.text((seg.text_x, height / 2), level_text(item.level, compact=mode == COMPACT),
                      font=font, fill=item_rgb(item, light) + (255,), anchor="lm")
    return image, segments, width


def _glyph(item: StripItem, size: int, rgb: Tuple[int, int, int], filled: bool):
    """The device pictogram for one item, already coloured for its state."""
    try:
        if item.custom is not None:
            return item.custom.render(size, rgb, 255, foreground_opacity=230 / 255)
        from . import icon_artwork
        return icon_artwork.glyph(item.kind or "bluetooth", size, rgb, 255,
                                  item.brand, bool(item.brand_color), filled=bool(filled))
    except Exception:
        log.debug("taskbar strip: icon %r failed", item.kind, exc_info=True)
        return None


def _premultiplied(image) -> bytes:
    """BGRA, premultiplied: what UpdateLayeredWindow with AC_SRC_ALPHA wants."""
    raw = image.convert("RGBA").tobytes()
    out = bytearray(len(raw))
    for i in range(0, len(raw), 4):
        r, g, b, a = raw[i], raw[i + 1], raw[i + 2], raw[i + 3]
        if a == 255:
            out[i], out[i + 1], out[i + 2], out[i + 3] = b, g, r, 255
        elif a:
            out[i] = (b * a + 127) // 255
            out[i + 1] = (g * a + 127) // 255
            out[i + 2] = (r * a + 127) // 255
            out[i + 3] = a
    return bytes(out)


# ------------------------------------------------------------------ layered window
class _Win32:
    """The few user32/gdi32 calls the strip needs, loaded once."""

    EX_STYLE = 0x08000088 | 0x00080000      # NOACTIVATE | TOOLWINDOW | TOPMOST | LAYERED
    WS_POPUP = 0x80000000
    WM_DESTROY = 0x0002
    WM_SETCURSOR = 0x0020
    WM_MOUSEMOVE = 0x0200
    WM_LBUTTONUP = 0x0202
    WM_RBUTTONUP = 0x0205
    WM_MOUSELEAVE = 0x02A3
    WM_NCHITTEST = 0x0084
    WM_ERASEBKGND = 0x0014
    TME_LEAVE = 0x0002
    IDC_ARROW = 32512
    IDC_HAND = 32649

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes
        self.wintypes = wintypes
        hwnd, integer, uint = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32
        result = ctypes.c_ssize_t

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", ctypes.c_int32), ("cy", ctypes.c_int32)]

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                        ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                        ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                        ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                        ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                        ("biClrImportant", ctypes.c_uint32)]

        class BITMAPINFO(ctypes.Structure):
            _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 1)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                        ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]

        class TRACKMOUSEEVENT(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32),
                        ("hwndTrack", hwnd), ("dwHoverTime", ctypes.c_uint32)]

        self.WNDPROC = ctypes.WINFUNCTYPE(result, hwnd, uint, ctypes.c_size_t, ctypes.c_ssize_t)

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("style", wintypes.UINT),
                        ("lpfnWndProc", self.WNDPROC), ("cbClsExtra", ctypes.c_int),
                        ("cbWndExtra", ctypes.c_int), ("hInstance", hwnd),
                        ("hIcon", hwnd), ("hCursor", hwnd), ("hbrBackground", hwnd),
                        ("lpszMenuName", ctypes.c_wchar_p), ("lpszClassName", ctypes.c_wchar_p),
                        ("hIconSm", hwnd)]

        self.POINT, self.SIZE, self.BITMAPINFO = POINT, SIZE, BITMAPINFO
        self.BITMAPINFOHEADER, self.BLENDFUNCTION = BITMAPINFOHEADER, BLENDFUNCTION
        self.TRACKMOUSEEVENT, self.WNDCLASSEXW = TRACKMOUSEEVENT, WNDCLASSEXW

        user = ctypes.WinDLL("user32", use_last_error=True)
        gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.user, self.gdi = user, gdi

        user.CreateWindowExW.argtypes = [uint, ctypes.c_wchar_p, ctypes.c_wchar_p, uint,
                                         integer, integer, integer, integer,
                                         hwnd, hwnd, hwnd, ctypes.c_void_p]
        user.CreateWindowExW.restype = hwnd
        user.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
        user.RegisterClassExW.restype = wintypes.WORD
        user.DefWindowProcW.argtypes = [hwnd, uint, ctypes.c_size_t, ctypes.c_ssize_t]
        user.DefWindowProcW.restype = result
        user.DestroyWindow.argtypes = [hwnd]
        user.DestroyWindow.restype = wintypes.BOOL
        user.ShowWindow.argtypes = [hwnd, integer]
        user.ShowWindow.restype = wintypes.BOOL
        user.SetWindowPos.argtypes = [hwnd, hwnd, integer, integer, integer, integer, uint]
        user.SetWindowPos.restype = wintypes.BOOL
        user.UpdateLayeredWindow.argtypes = [hwnd, hwnd, ctypes.POINTER(POINT),
                                             ctypes.POINTER(SIZE), hwnd, ctypes.POINTER(POINT),
                                             uint, ctypes.POINTER(BLENDFUNCTION), uint]
        user.UpdateLayeredWindow.restype = wintypes.BOOL
        user.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
        user.GetCursorPos.restype = wintypes.BOOL
        user.SetCursor.argtypes = [hwnd]
        user.SetCursor.restype = hwnd
        user.LoadCursorW.argtypes = [hwnd, ctypes.c_void_p]
        user.LoadCursorW.restype = hwnd
        user.TrackMouseEvent.argtypes = [ctypes.POINTER(TRACKMOUSEEVENT)]
        user.TrackMouseEvent.restype = wintypes.BOOL
        user.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
        user.FindWindowW.restype = hwnd
        self.get_long = getattr(user, "GetWindowLongPtrW", None) or user.GetWindowLongW
        self.get_long.argtypes = [hwnd, integer]
        self.get_long.restype = result
        self.set_long = getattr(user, "SetWindowLongPtrW", None) or user.SetWindowLongW
        self.set_long.argtypes = [hwnd, integer, result]
        self.set_long.restype = result
        gdi.CreateCompatibleDC.argtypes = [hwnd]
        gdi.CreateCompatibleDC.restype = hwnd
        gdi.CreateDIBSection.argtypes = [hwnd, ctypes.POINTER(BITMAPINFO), uint,
                                         ctypes.POINTER(hwnd), hwnd, uint]
        gdi.CreateDIBSection.restype = hwnd
        gdi.SelectObject.argtypes = [hwnd, hwnd]
        gdi.SelectObject.restype = hwnd
        gdi.DeleteObject.argtypes = [hwnd]
        gdi.DeleteObject.restype = wintypes.BOOL
        gdi.DeleteDC.argtypes = [hwnd]
        gdi.DeleteDC.restype = wintypes.BOOL
        kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        kernel.GetModuleHandleW.restype = hwnd
        self.instance = kernel.GetModuleHandleW(None)
        self._grab_ready = False

    # ---- window
    def create(self, class_name: str, procedure) -> Tuple[int, object]:
        ctypes = self.ctypes
        wc = self.WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(wc)
        wc.lpfnWndProc = procedure
        wc.hInstance = self.instance
        wc.hCursor = self.user.LoadCursorW(None, self.IDC_ARROW)
        wc.lpszClassName = class_name
        if not self.user.RegisterClassExW(ctypes.byref(wc)):
            error = ctypes.get_last_error()
            if error != 1410:            # ERROR_CLASS_ALREADY_EXISTS
                raise OSError(error, "RegisterClassExW failed")
        hwnd = self.user.CreateWindowExW(self.EX_STYLE, class_name, None, self.WS_POPUP,
                                         0, 0, 0, 0, None, None, self.instance, None)
        if not hwnd:
            raise ctypes.WinError()
        return hwnd, wc

    def own(self, hwnd: int) -> None:
        host = self.user.FindWindowW("Shell_TrayWnd", None)
        if host:
            self.set_long(hwnd, -8, host)             # GWLP_HWNDPARENT

    def destroy(self, hwnd: int) -> None:
        self.user.DestroyWindow(hwnd)

    def show(self, hwnd: int, visible: bool) -> None:
        self.user.ShowWindow(hwnd, 4 if visible else 0)   # SW_SHOWNOACTIVATE / SW_HIDE

    def cursor(self) -> Tuple[int, int]:
        point = self.POINT()
        self.user.GetCursorPos(self.ctypes.byref(point))
        return int(point.x), int(point.y)

    def hand_cursor(self) -> None:
        self.user.SetCursor(self.user.LoadCursorW(None, self.IDC_HAND))

    def track_leave(self, hwnd: int) -> None:
        track = self.TRACKMOUSEEVENT(self.ctypes.sizeof(self.TRACKMOUSEEVENT),
                                     self.TME_LEAVE, hwnd, 0)
        self.user.TrackMouseEvent(self.ctypes.byref(track))

    def present(self, hwnd: int, image, point: Tuple[int, int]) -> None:
        ctypes = self.ctypes
        width, height = image.size
        pixels = _premultiplied(image)
        dc = bitmap = old = None
        try:
            dc = self.gdi.CreateCompatibleDC(None)
            if not dc:
                raise ctypes.WinError()
            info = self.BITMAPINFO()
            info.bmiHeader = self.BITMAPINFOHEADER(ctypes.sizeof(self.BITMAPINFOHEADER),
                                                   width, -height, 1, 32, 0,
                                                   len(pixels), 0, 0, 0, 0)
            bits = ctypes.c_void_p()
            bitmap = self.gdi.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
            if not bitmap or not bits.value:
                raise ctypes.WinError()
            old = self.gdi.SelectObject(dc, bitmap)
            if not old or old == ctypes.c_void_p(-1).value:
                old = None
                raise ctypes.WinError()
            ctypes.memmove(bits, pixels, len(pixels))
            position = self.POINT(point[0], point[1])
            size = self.SIZE(width, height)
            source = self.POINT(0, 0)
            blend = self.BLENDFUNCTION(0, 0, 255, 1)   # AC_SRC_OVER / AC_SRC_ALPHA
            if not self.user.UpdateLayeredWindow(hwnd, None, ctypes.byref(position),
                                                 ctypes.byref(size), dc, ctypes.byref(source),
                                                 0, ctypes.byref(blend), 2):   # ULW_ALPHA
                raise ctypes.WinError()
            self.show(hwnd, True)
            # Owned popups can be sunk under the bar by a taskbar redraw; ask the
            # window manager for the top of the non-activating band every update.
            self.user.SetWindowPos(hwnd, ctypes.c_void_p(-1), point[0], point[1], width, height,
                                   0x0010 | 0x0040 | 0x0200)   # NOACTIVATE|SHOW|NOOWNERZORDER
        finally:
            try:
                if dc:
                    try:
                        if old:
                            self.gdi.SelectObject(dc, old)
                    finally:
                        self.gdi.DeleteDC(dc)
            finally:
                if bitmap:
                    self.gdi.DeleteObject(bitmap)

    def default(self, hwnd, message, wparam, lparam):
        return self.user.DefWindowProcW(hwnd, message, wparam, lparam)

    # ---- screen
    def grab(self, x: int, y: int, width: int, height: int):
        """Copy a screen rectangle into a Pillow image (physical pixels)."""
        from PIL import Image
        ctypes = self.ctypes
        if not self._grab_ready:
            self.user.GetDC.argtypes = [ctypes.c_void_p]
            self.user.GetDC.restype = ctypes.c_void_p
            self.user.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            self.user.ReleaseDC.restype = ctypes.c_int
            self.gdi.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
            self.gdi.CreateCompatibleBitmap.restype = ctypes.c_void_p
            self.gdi.BitBlt.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
            self.gdi.BitBlt.restype = self.wintypes.BOOL
            self.gdi.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                                           ctypes.c_uint32, ctypes.c_void_p,
                                           ctypes.POINTER(self.BITMAPINFO), ctypes.c_uint32]
            self.gdi.GetDIBits.restype = ctypes.c_int
            self._grab_ready = True
        screen = dc = bitmap = old = None
        try:
            screen = self.user.GetDC(None)
            if not screen:
                raise self.ctypes.WinError()
            dc = self.gdi.CreateCompatibleDC(screen)
            bitmap = self.gdi.CreateCompatibleBitmap(screen, width, height)
            if not dc or not bitmap:
                raise self.ctypes.WinError()
            old = self.gdi.SelectObject(dc, bitmap)
            self.gdi.BitBlt(dc, 0, 0, width, height, screen, x, y, 0x00CC0020)   # SRCCOPY
            info = self.BITMAPINFO()
            info.bmiHeader = self.BITMAPINFOHEADER(self.ctypes.sizeof(self.BITMAPINFOHEADER),
                                                   width, -height, 1, 32, 0,
                                                   width * height * 4, 0, 0, 0, 0)
            buffer = self.ctypes.create_string_buffer(width * height * 4)
            if not self.gdi.GetDIBits(dc, bitmap, 0, height, buffer,
                                      self.ctypes.byref(info), 0):
                raise self.ctypes.WinError()
            return Image.frombuffer("RGBA", (width, height), buffer,
                                    "raw", "BGRA", 0, 1).convert("RGB")
        finally:
            if dc and old:
                self.gdi.SelectObject(dc, old)
            if bitmap:
                self.gdi.DeleteObject(bitmap)
            if dc:
                self.gdi.DeleteDC(dc)
            if screen:
                self.user.ReleaseDC(None, screen)


# ------------------------------------------------------------------ taskbar pixels
CONTENT_THRESHOLD = 40           # per-channel difference that counts as drawn content
MEASURE_TTL = 300.0              # seconds before the taskbar is photographed again


def _dwm_flush() -> None:
    """Wait for the compositor to apply a hide before the screen is photographed."""
    try:
        import ctypes
        ctypes.WinDLL("dwmapi").DwmFlush()
    except Exception:
        pass


def _mask_self(band, origin, point, size):
    """Paint over the strip's own rectangle with the column just left of it.

    The strip is hidden before the photograph, but a layered window can still be
    one composition frame late, and its own glyphs would then be read as task
    buttons and squeeze the strip out of existence. The last known rectangle is
    therefore smeared over with its neighbour: wallpaper or bar background, never
    a hard edge.
    """
    try:
        x0 = int(point[0]) - int(origin[0])
        width, height = int(size[0]), int(size[1])
        if width <= 0 or height <= 0 or x0 <= 2 or x0 >= band.width:
            return band
        left = x0 - 1
        column = band.crop((left, 0, left + 1, band.height))
        # Two pixels of slack on the right: antialiased corners and the drop
        # shadow can spill just past the reported rectangle.
        reach = min(width + 2, band.width - x0)
        patch = column.resize((reach, band.height))
        band = band.copy()
        band.paste(patch, (x0, 0))
        return band
    except Exception:
        return band


def _column_step(band, x: int, rows, threshold: int) -> int:
    """The strongest horizontal step at column x (a glyph edge is 200+ levels).

    The value is returned, not decided: a soft wallpaper gradient behind a
    translucent bar still moves a few levels per column, so callers must compare
    against `threshold` themselves instead of testing for non-zero.
    """
    pixels = band.load()
    peak = 0
    for y in rows:
        a = pixels[x, y]
        b = pixels[x - 1, y]
        delta = abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
        if delta > peak:
            peak = delta
            if peak > threshold:
                break
    return peak


def free_span(band, origin_x: int, threshold: int = 60,
              near: int = 320) -> Optional[Tuple[int, int]]:
    """The widest empty run close to the notification area, in screen x.

    Windows 11 paints the notification area on the composition bridge, so its
    window rectangle sits far right of the chevron, input indicator and icons that
    are actually drawn. Landing on one of them is not acceptable, so the gap is
    measured from the picture: buttons sit a dozen pixels apart, while the gap
    between the last button and the notification glyphs is the widest one near
    the tray. Gaps farther than `near` pixels from the tray edge are ignored, so
    the strip is never parked in the middle of the bar. A run longer than MAX_GAP
    is clamped to its tray-side end rather than refused.
    """
    try:
        width, height = band.size
        rows = range(8, max(9, height - 8))
        steps = [x for x in range(1, width)
                 if _column_step(band, x, rows, threshold) > threshold]
        if not steps:
            return origin_x, origin_x + width - 1     # a completely empty bar
        clusters = []
        for x in steps:
            if clusters and x - clusters[-1][1] <= 4:
                clusters[-1][1] = x
            else:
                clusters.append([x, x])
        gaps = [(0, clusters[0][0] - 1)]
        gaps += [(clusters[i][1] + 1, clusters[i + 1][0] - 1)
                 for i in range(len(clusters) - 1)]
        gaps.append((clusters[-1][1] + 1, width - 1))
        gaps = [g for g in gaps if g[1] >= g[0]]
        near_tray = [g for g in gaps if width - g[1] <= near]
        if not near_tray:
            return None
        # The run against the tray edge is empty by construction: it starts after
        # the rightmost real edge and ends where the notification area begins. A
        # run between two blocks of content is only accepted when it is short
        # enough to be a real gap: the inside of one wide flat block also has no
        # edges, and drawing there would sit on top of a button.
        trailing = [g for g in near_tray if g[1] == width - 1]
        if trailing and trailing[0][1] - trailing[0][0] + 1 >= MIN_WIDTH:
            left, right = trailing[0]
            if right - left > MAX_GAP:
                left = right - MAX_GAP      # keep the tray-side end; it is empty
            return origin_x + left, origin_x + right
        usable = [g for g in near_tray
                  if MIN_WIDTH <= g[1] - g[0] <= MAX_GAP]
        if not usable:
            return None
        left, right = max(usable, key=lambda g: g[1] - g[0])
        return origin_x + left, origin_x + right
    except Exception:
        log.debug("taskbar strip: could not measure the free gap", exc_info=True)
        return None


def content_right(band, origin_x: int, threshold: int = 60) -> Optional[int]:
    """Screen x of the rightmost drawn pixel of the taskbar, or None if empty.

    Windows 11 draws the task buttons on a composition surface, so their window
    rectangles no longer describe them (MSTaskListWClass reports 0 buttons), and
    resizing ReBarWindow32 or TrayNotifyWnd does not move them by a pixel.
    Photographing the bar and looking for hard *horizontal* steps is the only
    exact way to find where the free space before the notification area starts:
    even a photographic, blurred wallpaper changes gently from column to column,
    while an icon edge is a step of 200+ levels.
    """
    try:
        width, height = band.size
        rows = range(8, max(9, height - 8))
        run = 0
        for x in range(width - 1, 0, -1):
            if _column_step(band, x, rows, threshold) > threshold:
                run += 1
                if run >= 2:
                    return origin_x + x
            else:
                run = 0
        return None
    except Exception:
        log.debug("taskbar strip: could not read the taskbar", exc_info=True)
        return None


def region_luma(band, origin_x: int, origin_y: int, x: int, y: int,
                width: int, height: int) -> Optional[float]:
    """Average brightness of a screen rectangle inside a captured band."""
    try:
        left = max(0, x - origin_x)
        top = max(0, y - origin_y)
        box = (left, top, min(band.width, left + width), min(band.height, top + height))
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        sample = band.crop(box).resize((8, 4))
        data = sample.load()
        total = 0.0
        for yy in range(sample.height):
            for xx in range(sample.width):
                r, g, b = data[xx, yy]
                total += 0.299 * r + 0.587 * g + 0.114 * b
        return total / (sample.width * sample.height)
    except Exception:
        return None


class TaskbarStrip:
    """One per-pixel-alpha popup on the FlyoutHost's message-loop thread."""

    def __init__(self, app, host):
        self.app = app
        self.host = host
        self._hwnd = 0
        self._api: Optional[_Win32] = None
        self._ready = threading.Event()
        self._failed = False
        self._destroyed = False
        self._visible = False
        self._items: List[StripItem] = []
        self._light = False
        self._scale = 1.0
        self._size = (0, 0)
        self._position = (0, 0)
        self._segments: List[Segment] = []
        self._hover = ""
        self._warned_overflow = False
        self._logged_geometry = False
        self._mode = -1
        self._band = None
        self._band_key = None
        self._band_at = 0.0
        self._span = None
        self._degraded = False
        self._deferred = False
        self._defer_done = False
        self._bars_hidden = False
        self._tracking = False
        self._tick_stop: Optional[threading.Event] = None
        self._wndproc = None
        self._window_class = None

    # ---------------- lifecycle
    @property
    def alive(self) -> bool:
        return bool(not self._failed and not self._destroyed and self._hwnd)

    def start(self) -> bool:
        if self._ready.is_set():
            return not self._failed
        if not self.host.call(self._create):
            self._failed = True
            self._ready.set()
            return False
        if not self._ready.wait(5):
            self._failed = True
            self._ready.set()
            return False
        return not self._failed

    def set_items(self, items: Sequence[StripItem], *, light: bool) -> None:
        self._items = list(items)
        self._light = bool(light)
        if self._destroyed:
            return
        if not self._ready.is_set():
            if not self.start():
                return
        self._request_draw()

    def refresh(self) -> None:
        if self._destroyed or not self._ready.is_set():
            return
        self._request_draw()

    def stop(self) -> None:
        self._destroyed = True
        self._items = []
        self._hover = ""
        if not self._hwnd:
            return
        try:
            self.host.call(self._destroy)
        except Exception:
            pass

    def _request_draw(self) -> None:
        if self._destroyed:
            return
        if not self.host.call(self._draw):
            self._failed = True

    # ---------------- window thread
    def _create(self) -> None:
        """Window creation; runs on the flyout thread, which pumps messages."""
        try:
            if sys.platform != "win32":
                raise RuntimeError("the taskbar strip needs Windows")
            self._api = _Win32()
            self._window_class = f"FnthinkBatteryStrip{os.getpid()}"
            self._wndproc = self._api.WNDPROC(self._window_proc)
            hwnd, _wc = self._api.create(self._window_class, self._wndproc)
            self._hwnd = hwnd
            self._api.own(hwnd)
            self._tick_stop = threading.Event()
            threading.Thread(target=self._tick_loop, name="taskbar-strip-tick",
                             daemon=True).start()
        except Exception:
            self._failed = True
            log.warning("taskbar strip: could not create the window", exc_info=True)
            self._hwnd = 0
        finally:
            self._ready.set()
            if not self._failed:
                self._draw()

    def _destroy(self) -> None:
        stop, self._tick_stop = self._tick_stop, None
        if stop is not None:
            stop.set()
        self._segments = []
        self._visible = False
        hwnd, self._hwnd = self._hwnd, 0
        if hwnd and self._api is not None:
            try:
                self._api.destroy(hwnd)
            except Exception:
                pass

    def _tick_loop(self) -> None:
        stop = self._tick_stop
        while stop is not None and not stop.wait(1.5):
            if self._destroyed or not self._hwnd:
                return
            self._request_draw()

    # ---------------- messages
    def _window_proc(self, hwnd, message, wparam, lparam):
        api = self._api
        try:
            if message == api.WM_MOUSEMOVE:
                self._on_motion(int(lparam))
                return 0
            if message == api.WM_MOUSELEAVE:
                self._tracking = False
                if self._hover:
                    self._hover = ""
                    self._draw()
                return 0
            if message == api.WM_LBUTTONUP:
                x, y = api.cursor()
                self._open_dashboard(x, y)
                return 0
            if message == api.WM_RBUTTONUP:
                key = self._hit(_low_word(int(lparam)))
                x, y = api.cursor()
                self._open_menu(key, x, y)
                return 0
            if message == api.WM_SETCURSOR:
                api.hand_cursor()
                return 1
            if message == api.WM_NCHITTEST:
                return 1                                      # HTCLIENT
            if message == api.WM_ERASEBKGND:
                return 1
            if message == api.WM_DESTROY:
                return 0
        except Exception:
            log.debug("taskbar strip: window message failed", exc_info=True)
        return api.default(hwnd, message, wparam, lparam)

    def _on_motion(self, lparam: int) -> None:
        if not self._tracking:
            self._tracking = True
            self._api.track_leave(self._hwnd)
        key = self._hit(_low_word(lparam))
        if key != self._hover:
            self._hover = key
            self._draw()

    # ---------------- drawing
    def _bar(self, taskbar, tray):
        """A fresh photograph of the taskbar, with this strip out of the way."""
        key = (taskbar, tray, self._position if self._visible else None)
        now = time.monotonic()
        stale = now - self._band_at > MEASURE_TTL
        if self._band is not None and key == self._band_key and not stale:
            return self._band
        if self._band is not None and self._hover:
            # Do not yank the strip from under the pointer just to re-measure.
            return self._band
        hidden = self._visible
        if hidden:
            self._api.show(self._hwnd, False)
            self._visible = False
            _dwm_flush()
            time.sleep(0.04)
        try:
            width = max(1, tray[0] - taskbar[0])
            height = max(1, taskbar[3] - taskbar[1])
            self._band = _mask_self(self._api.grab(taskbar[0], taskbar[1], width, height),
                                    taskbar, self._position, self._size)
        except Exception:
            log.debug("taskbar strip: could not photograph the taskbar", exc_info=True)
            self._band = None
        self._band_key = key
        self._band_at = now
        return self._band

    def _draw(self) -> None:
        if self._destroyed or not self._hwnd:
            return
        g = taskbar_geometry()
        if g is None:
            self._degrade("taskbar unavailable")
            return
        self._scale = float(g["scale"])
        scale = self._scale
        taskbar = g["taskbar"]
        tray = g["tray"]
        if bars_hidden(taskbar):
            # A game or a presentation owns the screen: the notification area is
            # gone with the bar, so the strip goes too (the tick brings it back).
            if not self._bars_hidden:
                self._bars_hidden = True
                log.debug("taskbar strip: hidden, a full-screen app is in front")
            self._hide()
            return
        if self._bars_hidden:
            self._bars_hidden = False
            self._deferred = False
        height = min(round(HEIGHT_DIP * scale), max(1, taskbar[3] - taskbar[1]))
        if height < round(18 * scale):
            self._degrade("taskbar too thin")
            return

        band = self._bar(taskbar, tray)
        span = free_span(band, taskbar[0]) if band is not None else None
        if span is not None and (self._is_self_capture(span[1])
                                 or self._looks_like_self(span)):
            # Our own glyphs leaked into the photograph: fall back to the last
            # clean reading instead of concluding that no room is left.
            span = self._span
        limit = None
        if band is not None and span is None:
            # Content sits against the notification area: there is no free pixel.
            if self._defer_once():
                return
            self._no_room("measure", span, limit,
                          f", content right {content_right(band, taskbar[0])}")
            return
        if span is not None:
            limit = fit_budget(tray[0], span, scale)
            if limit < MIN_WIDTH:
                if self._defer_once():
                    return
                self._no_room("narrow", span, limit)
                return
            self._span = span

        mode, shown, text_keys = plan_strip(self._items, scale, limit)
        if dropped_live(self._items, shown):
            if self._defer_once():
                return
            self._no_room("plan", span, limit)
            return
        live = shown

        width = strip_items_width(live, scale, mode, text_keys)
        point = place(taskbar, tray, width, height, scale, span)
        if point is None:
            if self._defer_once():
                return
            if not self._warned_overflow:
                self._warned_overflow = True
                log.info("taskbar strip: not enough room left of the notification area")
            self._no_room("place", span, limit)
            return
        self._warned_overflow = False
        self._deferred = False

        light = self._light
        luma = None
        if band is not None:
            luma = region_luma(band, taskbar[0], taskbar[1], point[0], point[1], width, height)
            if luma is not None:
                # The bar is translucent, so its own colours decide the text
                # colour, not the Windows theme.
                light = luma >= 140

        plain = metrics(scale, FULL)
        placeholder = self._placeholder_art(plain["icon"], light) if not live else None
        image, segments, width = render(live, light=light, scale=scale,
                                        height=height, hover=self._hover,
                                        placeholder=placeholder, mode=mode,
                                        text_keys=text_keys,
                                        filled=bool(self.app.cfg.get("filled_icons", True)))
        point = place(taskbar, tray, width, height, scale)
        if point is None:
            self._degrade("no room left of the notification area")
            return
        self._segments = segments
        self._size = (width, height)
        self._position = point
        if mode != self._mode or not self._logged_geometry:
            self._logged_geometry = True
            self._mode = mode
            log.info("taskbar strip: scale %.2f, taskbar %s, tray %s, free gap %s, "
                     "layout %d, size %sx%s at %s, luma %s",
                     scale, taskbar, tray, span, mode, width, height, point,
                     "-" if luma is None else round(luma))
        try:
            self._api.present(self._hwnd, image, point)
            self._visible = True
        except Exception:
            log.warning("taskbar strip: could not present the strip", exc_info=True)
            self._fail_window()

    def _no_room(self, where: str, span, limit, note: str = "") -> None:
        """One INFO line per distinct failure, so the reason is readable."""
        detail = (where, span, limit, len(self._items), self._visible)
        if detail != getattr(self, "_last_no_room", None):
            self._last_no_room = detail
            log.info("taskbar strip: no room (%s): span %s, limit %s, items %d, visible %s%s",
                     where, span, limit, len(self._items), self._visible, note)
        self._degrade("no room left of the notification area")

    def _is_self_capture(self, edge: int) -> bool:
        """True if a measured edge sits where this strip itself was drawn."""
        x, _ = self._position
        width, _ = self._size
        if width <= 0:
            return False
        return x - 3 <= edge <= x + width + 3

    def _looks_like_self(self, span) -> bool:
        """True if the measured run is what our own rectangle left behind.

        A layered window can lag the photograph by one frame, and then the only
        "free" run is the sliver to the right of the strip. Trust the last clean
        reading instead of shrinking the strip out of existence.
        """
        x, _ = self._position
        width, _ = self._size
        if width <= 0 or x <= 0:
            return False
        margin = 3
        near_rect = x - margin, x + width + margin
        return near_rect[0] <= span[0] <= near_rect[1] or near_rect[0] <= span[1] <= near_rect[1]

    def _placeholder_art(self, size: int, light: Optional[bool] = None):
        """No device is online yet: a dim Bluetooth mark, not the full tray icon.

        The tray icon has its own dark rounded background and would read as a
        stray black badge sitting on the taskbar.
        """
        from . import icon_artwork
        if light is None:
            light = self._light
        rgb = (40, 40, 40) if light else (238, 238, 238)
        try:
            art = icon_artwork.glyph("bluetooth", size, rgb, 255, filled=False)
            if art is None:
                return None
            faded = art.getchannel("A").point(lambda v: int(v * 0.5))
            art = art.copy()
            art.putalpha(faded)
            return art
        except Exception:
            log.debug("taskbar strip: placeholder image failed", exc_info=True)
            return None

    def _defer_once(self) -> bool:
        """Take a second look before the strip gives its place away.

        A device icon that has just been registered appears in the notification
        area for a moment and pushes the empty run left; the shell needs a frame
        or two to remove it again. Without this look a strip that had room a
        moment later fell back to the tray icons for nothing.
        """
        if self._destroyed:
            return False
        if self._deferred:
            # Already waiting for the second look: an extra draw in the
            # meantime must not turn a transient squeeze into a fallback.
            return not self._defer_done
        self._deferred = True
        self._defer_done = False
        timer = threading.Timer(DEFER_SECONDS, self._defer_draw)
        timer.daemon = True
        timer.start()
        return True

    def _defer_draw(self) -> None:
        if self._destroyed:
            return
        self._defer_done = True
        try:
            self.host.call(self._draw)
        except Exception:
            log.debug("taskbar strip: deferred draw failed", exc_info=True)

    def _hide(self) -> None:
        if self._visible and self._hwnd and self._api is not None:
            try:
                self._api.show(self._hwnd, False)
            except Exception:
                pass
        self._visible = False

    def _fail_window(self) -> None:
        if self._failed:
            return
        self._failed = True
        fail = getattr(self.app, "fail_strip", None)
        if fail is not None:
            threading.Thread(target=fail, args=("window lost",),
                             name="taskbar-strip-degrade", daemon=True).start()

    def _degrade(self, reason: str) -> None:
        """No usable strip: hand the entrance back to the tray icons.

        A hidden strip would otherwise leave the user with no visible
        FnthinkBattery entry at all (no room, a vertical/auto-hidden taskbar or a
        shell without TrayNotifyWnd). `fail_strip` runs in a worker thread because
        it stops this object and must not join the UI thread from inside a draw.
        """
        self._hide()
        if self._degraded:
            return
        self._degraded = True
        fail = getattr(self.app, "fail_strip", None)
        if fail is not None:
            threading.Thread(target=fail, args=(reason,),
                             name="taskbar-strip-degrade", daemon=True).start()

    # ---------------- input
    def _hit(self, x: int) -> str:
        for seg in self._segments:
            if seg.x0 <= x <= seg.x1:
                return seg.key
        return ""

    def _open_dashboard(self, x: int, y: int) -> None:
        threading.Thread(target=self._show_dashboard, args=(x, y),
                         name="taskbar-strip-dashboard", daemon=True).start()

    def _show_dashboard(self, x: int, y: int) -> None:
        app = self.app
        try:
            opener = getattr(app, "show_device_dashboard", None)
            if opener is not None and opener((x, y)):
                return
            # No card popup (or it failed): the aggregate menu is the fallback.
            self._open_menu("", x, y)
        except Exception:
            log.warning("taskbar strip: dashboard failed", exc_info=True)

    def _open_menu(self, key: str, x: int, y: int) -> None:
        threading.Thread(target=self._show_menu, args=(key, x, y),
                         name="taskbar-strip-menu", daemon=True).start()

    def _show_menu(self, key: str, x: int, y: int) -> None:
        app = self.app
        try:
            with app.lock:
                owner = app.icons.get(key) if key else None
                if owner is not None:
                    menu = app.build_tray_menu(owner)
                    anchor = owner.icon
                else:
                    menu = app.build_group_menu()
                    anchor = (getattr(app, "group", None).icon
                              if getattr(app, "group", None) is not None else None)
                    if anchor is None:
                        anchor = next((ic.icon for ic in app.icons.values()), None) or app.placeholder
            if anchor is None:
                return
            if not app.ui_host.show(menu, anchor, (x, y)):
                log.info("taskbar strip: flyout unavailable, menu not shown")
        except Exception:
            log.warning("taskbar strip: menu failed", exc_info=True)


def _low_word(lparam: int) -> int:
    value = int(lparam) & 0xFFFF
    return value - 0x10000 if value & 0x8000 else value

