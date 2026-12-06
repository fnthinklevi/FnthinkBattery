# Modifications Copyright (c) 2026 fnthinklevi
# SPDX-License-Identifier: Apache-2.0

"""The card popup opened by the taskbar strip.

The strip is deliberately small: one glyph and one percentage per device. A
click opens this window, which is the fuller view: one card per device, the
same actions as the tray menu ("Settings", "Refresh now", close) and a footer
that says how often the readings are refreshed. It is a separate Toplevel on
the flyout thread, not a pystray menu, because a Win32 menu cannot draw the
rounded cards, the large percentages or the battery pictures.
"""
from __future__ import annotations

from dataclasses import dataclass
import logging
import math
import sys
import threading
import time
from typing import Callable, List, Optional, Tuple

from . import flyout, taskbar_strip

log = logging.getLogger("fnthink_battery")

COLOR_KEY = "#FF00FE"
PER_PAGE = 4
COLUMNS = 2                 # cards keep this grid even when only one is shown
REFRESH_WAIT = 12.0          # how long "refreshing" may last before it says so
SETTINGS_HOLD = 1.2          # the card stays this long after Settings was asked for


def card_width(width: float, pad: float, gap: float) -> float:
    """The width of one card, always the two-column width.

    A single device must not stretch across the whole popup as soon as the other
    devices disconnect: the card keeps the size it has next to another one."""
    return (width - pad * 2 - gap * (COLUMNS - 1)) / COLUMNS

_LIGHT = dict(outer="#F2F8FA", card="#FFFFFF", text="#1A1C1E",
              muted="#6B7178", faint="#8A9198", border="#E1E8EC",
              divider="#E9EEF1", good="#0B7A45", low="#C42B1C",
              charging="#0F7B4F", hover="#F3F7F9")
_DARK = dict(outer="#202225", card="#2B2E31", text="#F2F3F5",
             muted="#A9AFB5", faint="#858C93", border="#3A3E42",
             divider="#383C40", good="#6CD4A0", low="#FF99A4",
             charging="#6CD4A0", hover="#33373B")


@dataclass(frozen=True)
class DashboardCard:
    """What one card needs. The app fills it in; this module only draws."""

    key: str
    name: str
    brand: str
    level: Optional[int]
    online: bool
    charging: bool
    low: bool
    kind: str = "bluetooth"
    link: str = ""
    status: str = ""
    time: str = ""
    brand_color: bool = False
    brand_key: str = "default"
    custom: object = None


class DeviceDashboard:
    """One rounded card window, owned by the flyout's tkinter thread."""

    def __init__(self, host, app, point: Optional[Tuple[int, int]] = None):
        self.host = host
        self.app = app
        self.point = point
        self.win = None
        self.canvas = None
        self.hwnd = 0
        self._tk = None
        self._root = None
        self._px = lambda v: v
        self._scale = 1.0
        self._light = False
        self._colors = _DARK
        self._cards: List[DashboardCard] = []
        self._sig = None
        self._page = 0
        self._pages = 1
        self._size = (0, 0)
        self._position = (0, 0)
        self._work = (0, 0, 0, 0)
        self._images: dict = {}
        self._destroyed = False
        self._poll_id = None
        self._tick_id = None
        self._was_down = False
        self._note = ""
        self._note_id = None
        self._refresh_id = None
        self._alpha_job = None
        self._settings_state = ""      # "" -> "opening" -> "opened" | "failed"
        self._settings_hold = 0.0
        self._fonts = {}
        self._title_font = None

    # ---------------- lifecycle (tkinter thread)
    def open(self) -> None:
        tk = self.host._tk
        if tk is None:
            raise RuntimeError("the UI thread has no tkinter")
        self._tk = tk
        self._root = self.host._root
        from tkinter import font as tk_font

        point = self.point
        if point is None:
            point = (self._root.winfo_pointerx(), self._root.winfo_pointery())
        if self.host._w is not None:
            self._work, self._scale = self.host._w.monitor(point[0], point[1])
        else:
            self._work = (0, 0, self._root.winfo_screenwidth(), self._root.winfo_screenheight())
            self._scale = 1.0
        self._light = flyout.apps_use_light_theme()
        self._colors = _LIGHT if self._light else _DARK
        self._px = self.host.style(self._scale, self._light).px
        family = self.host.style(self._scale, self._light).font.actual("family")
        self._title_font = tk_font.Font(self._root, family=family, size=-self._px(20), weight="bold")
        self._fonts = {
            "title": self._title_font,
            "name": tk_font.Font(self._root, family=family, size=-self._px(13), weight="bold"),
            "brand": tk_font.Font(self._root, family=family, size=-self._px(9)),
            "percent": tk_font.Font(self._root, family=family, size=-self._px(38), weight="bold"),
            "body": tk_font.Font(self._root, family=family, size=-self._px(10)),
            "button": tk_font.Font(self._root, family=family, size=-self._px(11)),
            "footer": tk_font.Font(self._root, family=family, size=-self._px(9)),
        }
        self._cards = self._read_cards()
        self._sig = self._signature(self._cards)
        self._page = 0
        self._pages = max(1, math.ceil(len(self._cards) / PER_PAGE))
        self._size = self._measure()

        self.win = tk.Toplevel(self._root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.configure(bg=COLOR_KEY, bd=0, highlightthickness=0)
        try:
            self.win.attributes("-topmost", True)
        except Exception:
            pass
        try:
            self.win.attributes("-toolwindow", True)
        except Exception:
            pass
        try:
            self.win.attributes("-transparentcolor", COLOR_KEY)
        except Exception:
            pass
        self.canvas = tk.Canvas(self.win, width=self._size[0], height=self._size[1],
                                bg=COLOR_KEY, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.win.bind("<Escape>", lambda _e: self.close())
        self._draw()
        self._place_window()
        self.win.deiconify()
        self._animate_in()
        try:
            self.win.update_idletasks()
            self.hwnd = int(self.win.wm_frame(), 16)
        except Exception:
            self.hwnd = 0
        if self.hwnd and self.host._w is not None:
            try:
                self.host._w.to_top(self.hwnd)
            except Exception:
                pass
            try:
                self.host._w.activate(self.hwnd)
            except Exception:
                pass
        try:
            self.win.focus_force()
        except Exception:
            pass
        self._was_down = bool(self.host._w.buttons_down()) if self.host._w is not None else False
        self._poll_id = self._root.after(100, self._poll)
        self._tick_id = self._root.after(1500, self._tick)

    def close(self) -> None:
        if self._destroyed:
            return
        self._destroyed = True
        for attr in ("_poll_id", "_tick_id", "_note_id", "_refresh_id", "_alpha_job"):
            ident = getattr(self, attr)
            if ident is not None:
                try:
                    self._root.after_cancel(ident)
                except Exception:
                    pass
                setattr(self, attr, None)
        if getattr(self.host, "dashboard", None) is self:
            self.host.dashboard = None
        self._images.clear()
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
        self.win = None
        self.canvas = None

    # ---------------- data and sizing
    def _read_cards(self) -> List[DashboardCard]:
        try:
            return list(self.app.dashboard_cards())
        except Exception:
            log.warning("dashboard: could not read devices", exc_info=True)
            return []

    @staticmethod
    def _signature(cards) -> tuple:
        return tuple((c.key, c.name, c.brand, c.level, c.online, c.charging, c.low,
                      c.link, c.status, c.time, c.brand_key, bool(c.custom)) for c in cards)

    def _measure(self) -> Tuple[int, int]:
        width = min(self._px(566), max(self._px(300), self._work[2] - self._work[0] - self._px(24)))
        pad = self._px(18)
        gap = self._px(12)
        cards = min(PER_PAGE, max(1, len(self._cards)))
        rows = max(1, math.ceil(cards / COLUMNS))
        card_h = self._px(184)
        header = self._px(76)
        footer = self._px(40)
        height = header + rows * card_h + max(0, rows - 1) * gap + footer + self._px(16)
        return int(width), int(height)

    def _place_window(self) -> None:
        width, height = self._size
        work = self._work
        x = self.point[0] - width + self._px(80)
        y = self.point[1] - height - self._px(10)
        x = max(work[0] + self._px(6), min(x, work[2] - width - self._px(6)))
        # `work` is the monitor's work area, so this keeps the popup above the
        # taskbar even though the click point sits inside the taskbar rectangle.
        y = min(y, work[3] - height - self._px(6))
        if y < work[1] + self._px(6):
            y = min(self.point[1] + self._px(12), work[3] - height - self._px(6))
        y = max(work[1] + self._px(6), y)
        self._position = (int(x), int(y))
        self.win.geometry(f"{width}x{height}+{int(x)}+{int(y)}")
        self.canvas.configure(width=width, height=height)

    def _animate_in(self) -> None:
        """A short rise and alpha ramp; the dashboard should feel attached to the tray."""
        from .settings import theme
        if self.win is None or not theme.animations_enabled():
            return
        width, height = self._size
        x, y = self._position
        start_y = y + self._px(8)
        try:
            self.win.attributes("-alpha", 0.0)
            self.win.geometry(f"{width}x{height}+{x}+{start_y}")
        except Exception:
            return
        steps = 7

        def step(number: int) -> None:
            self._alpha_job = None
            if self._destroyed or self.win is None:
                return
            progress = number / steps
            eased = 1 - (1 - progress) ** 2
            try:
                self.win.attributes("-alpha", eased)
                self.win.geometry(
                    f"{width}x{height}+{x}+{int(start_y + (y - start_y) * eased)}")
            except Exception:
                return
            if number < steps:
                self._alpha_job = self._root.after(14, step, number + 1)

        self._alpha_job = self._root.after(0, step, 1)

    # ---------------- drawing
    def _draw(self) -> None:
        if self.canvas is None:
            return
        cv, c, px = self.canvas, self._colors, self._px
        cv.delete("all")
        width, height = self._size
        flyout.rounded_rect(cv, 0, 0, width, height, px(18), c["border"])
        flyout.rounded_rect(cv, px(1), px(1), width - px(1), height - px(1),
                            max(1, px(17)), c["outer"])
        pad = px(18)
        self._draw_header(width)
        if not self._cards:
            self._draw_empty(width, height)
        else:
            self._draw_cards(width)
        self._draw_footer(width, height)

    def _draw_header(self, width: int) -> None:
        cv, c, px = self.canvas, self._colors, self._px
        cv.create_text(px(18), px(18), text=self.app.tr("dashboard.title"),
                       anchor="nw", font=self._title_font, fill=c["text"])
        right = width - px(18)
        # close, refresh, settings - right to left, like the reference popup
        right = self._button(right, "✕", "close", width=px(32), close=True) - px(8)
        right = self._button(right, self.app.tr("menu.refresh"), "refresh") - px(8)
        right = self._button(right, self.app.tr("settings.title"), "settings")

    def _button(self, right: int, text: str, action: str, *, width: Optional[int] = None,
                close: bool = False) -> int:
        cv, c, px = self.canvas, self._colors, self._px
        font = self._fonts["button"]
        bw = width if width is not None else max(px(56), font.measure(text) + px(26))
        bh = px(32)
        x0, y0, x1, y1 = right - bw, px(16), right, px(16) + bh
        radius = px(16 if close else 9)
        before = cv.find_all()
        flyout.rounded_rect(cv, x0, y0, x1, y1, radius, c["card"])
        pill = [item for item in cv.find_all() if item not in before]
        # a hairline, so a white button still reads on the pale surface
        cv.create_rectangle(x0 + radius, y0, x1 - radius, y0, fill=c["border"], outline="")
        cv.create_rectangle(x0 + radius, y1 - px(1), x1 - radius, y1, fill=c["border"], outline="")
        cv.create_rectangle(x0, y0 + radius, x0 + px(1), y1 - radius, fill=c["border"], outline="")
        cv.create_rectangle(x1 - px(1), y0 + radius, x1, y1 - radius, fill=c["border"], outline="")
        tag = f"button:{action}"
        for shape in pill:
            cv.addtag_withtag(tag, shape)
        item = cv.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=text, font=font,
                              fill=c["muted"] if close else c["text"], tags=(tag,))

        def paint(fill):
            # The pressed state: the pill darkens under the cursor until release.
            for shape in pill:
                try:
                    cv.itemconfigure(shape, fill=fill)
                except Exception:
                    pass

        cv.tag_bind(tag, "<ButtonPress-1>", lambda _e, a=action: (paint(c["hover"]), self._invoke(a)))
        cv.tag_bind(tag, "<ButtonRelease-1>", lambda _e: paint(c["card"]))
        cv.tag_bind(tag, "<Enter>", lambda _e: (paint(c["hover"]),
                                               cv.configure(cursor="hand2"),
                                               cv.itemconfigure(item, fill=c["text"])))
        cv.tag_bind(tag, "<Leave>", lambda _e: (paint(c["card"]),
                                                cv.configure(cursor=""),
                                                cv.itemconfigure(item, fill=c["muted"] if close else c["text"])))
        return x0

    def _draw_cards(self, width: int) -> None:
        cv, c, px = self.canvas, self._colors, self._px
        pad = px(18)
        gap = px(12)
        start = self._page * PER_PAGE
        shown = self._cards[start:start + PER_PAGE]
        card_w = card_width(width, pad, gap)
        card_h = px(184)
        top = px(76)
        for index, card in enumerate(shown):
            col, row = index % COLUMNS, index // COLUMNS
            x0 = pad + col * (card_w + gap)
            y0 = top + row * (card_h + gap)
            self._draw_card(card, x0, y0, card_w, card_h)

    def _draw_card(self, card: DashboardCard, x0: float, y0: float, w: float, h: float) -> None:
        cv, c, px = self.canvas, self._colors, self._px
        radius = px(12)
        flyout.rounded_rect(cv, x0, y0, x0 + w, y0 + h, radius, c["card"])
        # a very light border around the card
        cv.create_rectangle(x0 + radius, y0, x0 + w - radius, y0, fill=c["border"], outline="")
        cv.create_rectangle(x0 + radius, y0 + h - px(1), x0 + w - radius, y0 + h, fill=c["border"], outline="")
        cv.create_rectangle(x0, y0 + radius, x0 + px(1), y0 + h - radius, fill=c["border"], outline="")
        cv.create_rectangle(x0 + w - px(1), y0 + radius, x0 + w, y0 + h - radius, fill=c["border"], outline="")

        tag = f"device:{card.key}"
        # The whole card opens the device page; the buttons and the footer stay
        # outside this tag so their clicks keep their own meaning. This hit
        # rectangle is created after the content, so it catches the click without
        # painting anything.
        cv.create_rectangle(x0 + radius, y0 + radius, x0 + w - radius, y0 + h - radius,
                            fill="", outline="", tags=(tag,))

        icon_size = px(28)
        icon = self._icon(card, icon_size)
        if icon is not None:
            cv.create_image(x0 + px(16) + icon_size / 2, y0 + px(18) + icon_size / 2,
                            image=icon, anchor="center")
        text_left = x0 + px(16) + icon_size + px(10)
        text_right = x0 + w - px(14)
        if card.brand:
            cv.create_text(text_left, y0 + px(16), text=card.brand, anchor="nw",
                           font=self._fonts["brand"], fill=c["muted"])
        cv.create_text(text_left, y0 + px(31), text=self._ellipsis(card.name, self._fonts["name"],
                                                                   text_right - text_left),
                       anchor="nw", font=self._fonts["name"], fill=c["text"])

        pct = "-" if card.level is None else f"{card.level}%"
        color = self._level_colour(card)
        cv.create_text(x0 + px(18), y0 + px(63), text=pct, anchor="nw",
                       font=self._fonts["percent"], fill=color)
        battery = self._battery(card.level, color, px(24), px(52))
        if battery is not None:
            cv.create_image(x0 + w - px(24), y0 + px(70), image=battery, anchor="ne")

        cv.create_text(x0 + px(18), y0 + px(126), text=card.status, anchor="nw",
                       font=self._fonts["body"], fill=c["muted"])
        cv.create_line(x0 + px(16), y0 + px(146), x0 + w - px(16), y0 + px(146),
                       fill=c["divider"])
        cv.create_text(x0 + px(16), y0 + px(154), text=card.link, anchor="nw",
                       font=self._fonts["footer"], fill=c["faint"])
        cv.create_text(x0 + w - px(16), y0 + px(154), text=card.time, anchor="ne",
                       font=self._fonts["footer"], fill=c["faint"])
        # Created last, so it is the topmost item and the whole card responds.
        cv.create_rectangle(x0 + radius, y0 + radius, x0 + w - radius, y0 + h - radius,
                            fill="", outline="", tags=(tag,))
        cv.tag_bind(tag, "<Button-1>", lambda _e, k=card.key: self._invoke("device:" + k))

    def _draw_empty(self, width: int, height: int) -> None:
        cv, c, px = self.canvas, self._colors, self._px
        top = px(76)
        bottom = height - px(48)
        mid = (top + bottom) / 2
        cv.create_text(width / 2, mid - px(14), text=self.app.tr("group.empty"),
                       font=self._fonts["body"], fill=c["muted"], width=width - px(80),
                       justify="center")

    def _draw_footer(self, width: int, height: int) -> None:
        cv, c, px = self.canvas, self._colors, self._px
        baseline = height - px(24)
        if self._note:
            # A click just happened: this line is its answer, until it expires.
            cv.create_text(px(18), baseline, text=self._note, anchor="w",
                           font=self._fonts["footer"], fill=c["text"])
        else:
            interval = self._interval_label()
            cv.create_text(px(18), baseline, text=self.app.tr("dashboard.auto_refresh", interval=interval),
                           anchor="w", font=self._fonts["footer"], fill=c["faint"])
        cv.create_text(width - px(18), baseline,
                       text=self.app.tr("dashboard.last_refresh", time=self._last_time()),
                       anchor="e", font=self._fonts["footer"], fill=c["faint"])
        text = self.app.tr("dashboard.devices", count=len(self._cards),
                           page=self._page + 1, pages=self._pages)
        cv.create_text(width / 2, baseline, text=text, anchor="center",
                       font=self._fonts["footer"], fill=c["muted"])
        if self._pages > 1:
            half = self._fonts["footer"].measure(text) / 2 + px(16)
            self._page_text_button(width / 2 - half, baseline, "‹", -1, enabled=self._page > 0)
            self._page_text_button(width / 2 + half, baseline, "›", 1,
                                   enabled=self._page + 1 < self._pages)

    def _page_text_button(self, x: float, y: float, text: str, direction: int, *, enabled: bool) -> None:
        if not enabled:
            return None
        cv, c, px = self.canvas, self._colors, self._px
        tag = f"page:{direction}"
        cv.create_text(x, y, text=text, font=self._fonts["button"],
                       fill=c["muted"], tags=(tag,))
        cv.tag_bind(tag, "<Button-1>", lambda _e: self._turn(direction))
        return tag

    # ---------------- resources
    def _interval_label(self) -> str:
        intervals = (15, 30, 60, 120, 300)
        try:
            seconds = int(self.app.cfg.get("interval", 300))
            index = intervals.index(seconds)
        except Exception:
            return self.app.tr("interval.4")
        return self.app.tr(f"interval.{index}")

    def _last_time(self) -> str:
        try:
            stamp = float(getattr(self.app, "last_poll_at", 0) or 0)
        except Exception:
            stamp = 0
        return time.strftime("%H:%M", time.localtime(stamp or time.time()))

    def _level_colour(self, card: DashboardCard) -> str:
        c = self._colors
        if not card.online:
            return c["muted"]
        if card.charging:
            return c["charging"]
        if card.low:
            return c["low"]
        if card.level is None:
            return c["muted"]
        return c["good"]

    def _icon(self, card: DashboardCard, size: int) -> object:
        p = taskbar_strip.palette(self._light)
        if not card.online:
            rgb = p["muted_rgb"]
        elif card.charging:
            rgb = p["charging_rgb"]
        elif card.low:
            rgb = p["low_rgb"]
        else:
            rgb = p["text_rgb"]
        key = ("icon", card.key, card.kind, card.brand_key, card.brand_color, bool(card.custom),
               size, rgb)
        if key in self._images:
            return self._images[key]
        try:
            if card.custom is not None:
                art = card.custom.render(size, rgb, 255, foreground_opacity=230 / 255)
            else:
                from . import icon_artwork
                art = icon_artwork.glyph(card.kind or "bluetooth", size, rgb, 255,
                                         card.brand_key, bool(card.brand_color),
                                         filled=bool(self.app.cfg.get("filled_icons", False)))
            from PIL import ImageTk
            image = ImageTk.PhotoImage(art)
        except Exception:
            log.debug("dashboard: icon %r failed", card.kind, exc_info=True)
            return None
        self._images[key] = image
        return image

    def _battery(self, level: Optional[int], colour: str, width: int, height: int) -> object:
        key = ("battery", level, colour, width, height)
        if key in self._images:
            return self._images[key]
        try:
            from PIL import Image, ImageDraw, ImageTk
            ss = 3
            body = Image.new("RGBA", (width * ss, height * ss), (0, 0, 0, 0))
            d = ImageDraw.Draw(body)
            outline = self._rgba(colour, 210)
            cap_w, cap_h = int(width * ss * .30), int(height * ss * .10)
            d.rounded_rectangle([(width * ss - cap_w) / 2, 0,
                                 (width * ss + cap_w) / 2, cap_h],
                                radius=2 * ss, fill=outline)
            d.rounded_rectangle([1 * ss, cap_h + 1 * ss,
                                 (width - 1) * ss, (height - 1) * ss],
                                radius=4 * ss, outline=outline, width=max(1, ss))
            if isinstance(level, int) and 0 <= level <= 100:
                inner_top = cap_h + 3 * ss
                inner_bottom = (height - 3) * ss
                inner_h = max(0, inner_bottom - inner_top)
                fill_h = int(inner_h * level / 100)
                if fill_h > 0:
                    # blend from the reading's colour to a deeper blue at the bottom,
                    # close to the reference card's battery
                    top = self._rgb(colour)
                    bottom = (55, 123, 196)
                    gradient = Image.new("RGBA", (max(1, int((width - 6) * ss)), fill_h))
                    for y in range(fill_h):
                        t = y / max(1, fill_h - 1)
                        rgb = tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
                        ImageDraw.Draw(gradient).line([(0, y), (gradient.width, y)],
                                                      fill=rgb + (230,))
                    mask = Image.new("L", gradient.size, 0)
                    ImageDraw.Draw(mask).rounded_rectangle(
                        [0, 0, gradient.width - 1, gradient.height - 1],
                        radius=3 * ss, fill=255)
                    body.paste(gradient, (3 * ss, inner_bottom - fill_h), mask)
            image = ImageTk.PhotoImage(body.resize((width, height), Image.Resampling.LANCZOS))
        except Exception:
            log.debug("dashboard: battery picture failed", exc_info=True)
            return None
        self._images[key] = image
        return image

    @staticmethod
    def _rgb(colour: str) -> Tuple[int, int, int]:
        colour = colour.lstrip("#")
        if len(colour) != 6:
            return 60, 140, 90
        return int(colour[0:2], 16), int(colour[2:4], 16), int(colour[4:6], 16)

    @classmethod
    def _rgba(cls, colour: str, alpha: int) -> Tuple[int, int, int, int]:
        return cls._rgb(colour) + (alpha,)

    @staticmethod
    def _ellipsis(text: str, font, max_width: float) -> str:
        text = str(text or "")
        if max_width <= 0 or font.measure(text) <= max_width:
            return text
        while text and font.measure(text + "…") > max_width:
            text = text[:-1]
        return text + "…" if text else "…"

    # ---------------- actions and polling
    def _invoke(self, action: str) -> None:
        if action == "close":
            self.close()
            return
        if action == "refresh":
            self._flash(self.app.tr("dashboard.refreshing"), 8.0)
            try:
                self.app.request_refresh()
            except Exception:
                log.debug("dashboard: refresh failed", exc_info=True)
            self._watch_refresh(self._sig, getattr(self.app, "last_poll_at", 0.0),
                                time.monotonic() + REFRESH_WAIT)
            return
        if action == "settings":
            if self._settings_state:
                return
            # Settings takes a second or two to appear (cold start of the native
            # companion). Say so, and keep the card up long enough to be read.
            self._flash(self.app.tr("dashboard.opening_settings"), SETTINGS_HOLD)
            self._settings_state = "opening"
            self._settings_hold = time.monotonic() + SETTINGS_HOLD

            def run():
                try:
                    self.app.open_settings(page="general")
                except Exception:
                    log.warning("dashboard: could not open settings", exc_info=True)
                    self._settings_state = "failed"
                    return
                self._settings_state = "opened"

            threading.Thread(target=run, name="dashboard-settings", daemon=True).start()
            return
        if action.startswith("device:"):
            key = action.split(":", 1)[1]
            self.close()
            threading.Thread(target=lambda: self.app.open_settings(key, page="devices"),
                             name="dashboard-device", daemon=True).start()

    # ---------------- click feedback
    def _flash(self, text: str, seconds: float) -> None:
        """Put a line in the footer for a moment: every click answers visibly."""
        if self._destroyed or self.canvas is None:
            return
        self._note = str(text or "")
        if self._note_id is not None:
            try:
                self._root.after_cancel(self._note_id)
            except Exception:
                pass
            self._note_id = None
        try:
            self._note_id = self._root.after(max(400, int(seconds * 1000)), self._clear_note)
        except Exception:
            self._note_id = None
        self._draw()

    def _clear_note(self) -> None:
        self._note_id = None
        self._note = ""
        if not self._destroyed and self.canvas is not None:
            self._draw()

    def _watch_refresh(self, before, before_poll, deadline: float) -> None:
        """Replace "refreshing" with its result: a new reading, or a plain failure.

        A poll that finished counts even when every number stayed the same, so a
        healthy device is never reported as one that did not answer."""
        self._refresh_id = None
        if self._destroyed or self.canvas is None:
            return
        polled = getattr(self.app, "last_poll_at", 0.0) != before_poll
        if polled or self._signature(self._read_cards()) != before:
            self._flash(self.app.tr("dashboard.refreshed", time=time.strftime("%H:%M:%S")), 2.5)
            return
        if time.monotonic() >= deadline:
            self._flash(self.app.tr("dashboard.action_failed"), 3.0)
            return
        try:
            self._refresh_id = self._root.after(
                600, lambda: self._watch_refresh(before, before_poll, deadline))
        except Exception:
            self._refresh_id = None

    def _turn(self, direction: int) -> None:
        page = self._page + direction
        if 0 <= page < self._pages:
            self._page = page
            self._draw()

    def _poll(self) -> None:
        self._poll_id = None
        if self._destroyed or self.win is None:
            return
        w = self.host._w
        if w is not None:
            try:
                down = bool(w.buttons_down())
                if down and not self._was_down:
                    x, y = w.cursor()
                    if not (self._position[0] <= x <= self._position[0] + self._size[0]
                            and self._position[1] <= y <= self._position[1] + self._size[1]):
                        self.close()
                        return
                self._was_down = down
            except Exception:
                pass
        state = self._settings_state
        if state == "failed":
            self._settings_state = ""
            self._flash(self.app.tr("dashboard.action_failed"), 3.0)
        elif state == "opened" and time.monotonic() >= self._settings_hold:
            self.close()
            return
        try:
            self._poll_id = self._root.after(100, self._poll)
        except Exception:
            pass

    def _tick(self) -> None:
        self._tick_id = None
        if self._destroyed or self.win is None:
            return
        cards = self._read_cards()
        sig = self._signature(cards)
        if sig != self._sig:
            self._cards = cards
            self._sig = sig
            self._pages = max(1, math.ceil(len(cards) / PER_PAGE))
            self._page = min(self._page, self._pages - 1)
            new_size = self._measure()
            if new_size != self._size:
                self._size = new_size
                self._place_window()
            self._draw()
        try:
            self._tick_id = self._root.after(1500, self._tick)
        except Exception:
            pass
