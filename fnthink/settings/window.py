"""The settings window shell: chrome, rail and page host.

Stage 0 keeps the visual work deliberately thin. Every interactive element is a
real tkinter widget (Button, Label, Frame, Canvas), not an item painted on one
shared canvas, so a later MSAA bridge has an HWND to attach to.

The window is frameless and owns its own move, resize and maximise behaviour;
``overrideredirect`` windows get no native caption to fight with.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from . import theme
from .window_state import WindowState

PAGE_ORDER = ("general", "devices", "icons", "notifications", "advanced", "about")
RESIZE_BORDER = 6


class SettingsWindow:
    def __init__(self, root: tk.Tk, state: WindowState, palette: theme.Palette,
                 labels: dict, on_close, on_page):
        self.root = root
        self.state = state
        self.palette = palette
        self.labels = labels
        self.on_close = on_close
        self.on_page = on_page
        self.hwnd = 0
        self.scale = 1.0
        self.maximized = False
        self._restore_geometry = ""
        self._restore_rect = None
        self._drag = None
        self._resize = None
        self._current_page = state.page
        self._page_frames: dict[str, tk.Frame] = {}
        self._rail_buttons: dict[str, tk.Button] = {}

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=palette.base)
        root.title("Settings")
        root.protocol("WM_DELETE_WINDOW", self.close)

        root.update_idletasks()
        self.hwnd = int(root.winfo_id())
        self.scale = max(1.0, theme.dpi_for_window(self.hwnd) / 96.0)
        self.font_family = self._pick_font()
        self._fonts = self._make_fonts()
        self._build()
        self._place_initial()
        self._bind_chrome()
        root.deiconify()
        root.lift()
        root.focus_force()

    # ---------------- construction

    def _pick_font(self) -> str:
        families = set(tkfont.families(self.root))
        for name in ("Segoe UI Variable Text", "Segoe UI", "Tahoma"):
            if name in families:
                return name
        return "TkDefaultFont"

    def _make_fonts(self) -> dict:
        px = lambda value: -theme.px(value, self.scale)
        return {
            "title": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_TITLE), weight="bold"),
            "head": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_HEAD), weight="bold"),
            "text": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_TEXT)),
            "label": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_LABEL)),
        }

    def _build(self) -> None:
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        self.root.configure(bg=p.base)

        self.titlebar = tk.Frame(self.root, bg=p.base, height=px(theme.TITLE_H))
        self.titlebar.pack(side="top", fill="x")
        self.titlebar.pack_propagate(False)

        self.title_label = tk.Label(self.titlebar, text=self._t("settings.title", "Settings"),
                                    bg=p.base, fg=p.text, font=self._fonts["head"], anchor="w")
        self.title_label.pack(side="left", padx=(px(theme.PAD), 0))

        for glyph, command, name in (("\u2715", self.close, "close"),
                                     ("\u25a1", self.toggle_maximize, "maximize"),
                                     ("\u2013", self.iconify, "minimize")):
            button = tk.Button(self.titlebar, text=glyph, command=command, name=name,
                               bg=p.base, fg=p.text, activebackground=p.surface_hover,
                               activeforeground=p.text, bd=0, relief="flat",
                               font=self._fonts["label"], width=3, cursor="hand2")
            button.pack(side="right", padx=(0, px(4)), pady=px(8))

        body = tk.Frame(self.root, bg=p.base)
        body.pack(side="top", fill="both", expand=True)

        self.rail = tk.Frame(body, bg=p.base, width=px(theme.RAIL_WIDTH))
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)

        self.content = tk.Frame(body, bg=p.base)
        self.content.pack(side="left", fill="both", expand=True, padx=(0, px(theme.PAD)))

        for page in PAGE_ORDER:
            frame = tk.Frame(self.content, bg=p.base)
            heading = tk.Label(frame, text=self._t("settings." + _PAGE_TITLE_KEY[page], page.title()),
                               bg=p.base, fg=p.text, font=self._fonts["title"], anchor="w")
            heading.pack(fill="x", pady=(px(12), px(4)))
            hint = tk.Label(frame, text="Page content arrives in Stage 2.", bg=p.base,
                            fg=p.muted, font=self._fonts["text"], anchor="w")
            hint.pack(fill="x")
            self._page_frames[page] = frame

            button = tk.Button(self.rail, text=self._t("settings." + _PAGE_TITLE_KEY[page], page.title()),
                               command=lambda name=page: self.show_page(name),
                               bg=p.base, fg=p.text, activebackground=p.surface_hover,
                               activeforeground=p.text, bd=0, relief="flat", anchor="w",
                               padx=px(theme.PAD), pady=px(10), font=self._fonts["text"],
                               cursor="hand2")
            button.pack(fill="x", padx=px(8), pady=px(2))
            self._rail_buttons[page] = button

        self.show_page(self._current_page, notify=False)

    def _place_initial(self) -> None:
        width = theme.px(self.state.width, self.scale)
        height = theme.px(self.state.height, self.scale)
        if self.state.x is not None and self.state.y is not None:
            left, top = self.state.x, self.state.y
        else:
            left = max(0, (self.root.winfo_screenwidth() - width) // 2)
            top = max(0, (self.root.winfo_screenheight() - height) // 3)
        self.root.geometry("%dx%d+%d+%d" % (width, height, left, top))
        if self.state.maximized:
            self.toggle_maximize()

    # ---------------- chrome behaviour

    def _bind_chrome(self) -> None:
        self.titlebar.bind("<Button-1>", self._drag_start)
        self.titlebar.bind("<B1-Motion>", self._drag_move)
        self.title_label.bind("<Button-1>", self._drag_start)
        self.title_label.bind("<B1-Motion>", self._drag_move)
        self.titlebar.bind("<Double-Button-1>", lambda _event: self.toggle_maximize())

        self.root.bind("<Motion>", self._pointer)
        self.root.bind("<Button-1>", self._resize_start, add="+")
        self.root.bind("<B1-Motion>", self._resize_move, add="+")
        self.root.bind("<ButtonRelease-1>", self._resize_end, add="+")

    def _drag_start(self, event) -> None:
        if self.maximized:
            return
        self._drag = (event.x_root, event.y_root,
                      self.root.winfo_x(), self.root.winfo_y())

    def _drag_move(self, event) -> None:
        if self._drag is None:
            return
        x0, y0, left, top = self._drag
        self.root.geometry("+%d+%d" % (left + event.x_root - x0, top + event.y_root - y0))

    def _pointer(self, event) -> None:
        if self.maximized or self._resize is not None:
            return
        zone = self._zone(event.x, event.y)
        cursor = {("w",): "sb_h_double_arrow", ("e",): "sb_h_double_arrow",
                  ("n",): "sb_v_double_arrow", ("s",): "sb_v_double_arrow",
                  ("n", "w"): "size_nw_se", ("s", "e"): "size_nw_se",
                  ("n", "e"): "size_ne_sw", ("s", "w"): "size_ne_sw"}.get(zone, "")
        self.root.configure(cursor=cursor)

    def _zone(self, x: int, y: int) -> tuple:
        width, height = self.root.winfo_width(), self.root.winfo_height()
        edge = theme.px(RESIZE_BORDER, self.scale)
        zone = []
        if y < edge:
            zone.append("n")
        elif y > height - edge:
            zone.append("s")
        if x < edge:
            zone.append("w")
        elif x > width - edge:
            zone.append("e")
        return tuple(zone)

    def _resize_start(self, event) -> None:
        zone = self._zone(event.x, event.y)
        if not zone or self.maximized:
            return
        self._resize = (zone, event.x_root, event.y_root,
                        self.root.winfo_x(), self.root.winfo_y(),
                        self.root.winfo_width(), self.root.winfo_height())

    def _resize_move(self, event) -> None:
        if self._resize is None:
            return
        zone, x0, y0, left, top, width, height = self._resize
        dx, dy = event.x_root - x0, event.y_root - y0
        minimum_w = theme.px(720, self.scale)
        minimum_h = theme.px(520, self.scale)
        if "w" in zone:
            width, left = max(minimum_w, width - dx), left + dx
            if width == minimum_w:
                left = self.root.winfo_x()
        if "e" in zone:
            width = max(minimum_w, width + dx)
        if "n" in zone:
            height, top = max(minimum_h, height - dy), top + dy
            if height == minimum_h:
                top = self.root.winfo_y()
        if "s" in zone:
            height = max(minimum_h, height + dy)
        self.root.geometry("%dx%d+%d+%d" % (width, height, left, top))

    def _resize_end(self, _event) -> None:
        self._resize = None
        self._drag = None

    def toggle_maximize(self) -> None:
        if self.maximized:
            self.root.geometry(self._restore_geometry)
            self.maximized = False
        else:
            self._restore_geometry = self.root.geometry()
            self._restore_rect = (self.root.winfo_x(), self.root.winfo_y(),
                                  self.root.winfo_width(), self.root.winfo_height())
            width = self.root.winfo_screenwidth()
            height = self.root.winfo_screenheight()
            self.root.geometry("%dx%d+0+0" % (width, height))
            self.maximized = True

    def iconify(self) -> None:
        # An overrideredirect window cannot iconify; withdraw and restore on the
        # next activation instead of lying to the user with a dead button.
        self.root.withdraw()

    # ---------------- pages

    def show_page(self, page: str, notify: bool = True) -> None:
        if page not in self._page_frames:
            page = "general"
        for name, frame in self._page_frames.items():
            frame.pack_forget()
        self._page_frames[page].pack(fill="both", expand=True)
        for name, button in self._rail_buttons.items():
            button.configure(bg=self.palette.selected if name == page else self.palette.base)
        self._current_page = page
        if notify:
            self.on_page(page)

    def set_labels(self, labels: dict) -> None:
        """The backend's translated strings arrive with the state message."""
        self.labels = labels
        self.title_label.configure(text=self._t("settings.title", "Settings"))
        for page, button in self._rail_buttons.items():
            button.configure(text=self._t("settings." + _PAGE_TITLE_KEY[page], page.title()))

    def _t(self, key: str, fallback: str) -> str:
        value = self.labels.get(key) if isinstance(self.labels, dict) else None
        return value if isinstance(value, str) and value else fallback

    # ---------------- lifecycle

    def snapshot(self) -> WindowState:
        geometry = self.state
        if self.maximized and self._restore_rect is not None:
            left, top, physical_w, physical_h = self._restore_rect
            width = round(physical_w / self.scale)
            height = round(physical_h / self.scale)
            x, y = left, top
        elif self.maximized:
            width, height = geometry.width, geometry.height
            x, y = geometry.x, geometry.y
        else:
            width = round(self.root.winfo_width() / self.scale)
            height = round(self.root.winfo_height() / self.scale)
            x, y = self.root.winfo_x(), self.root.winfo_y()
        return WindowState(
            width=max(320, min(16384, width)), height=max(240, min(16384, height)),
            rail_expanded=True,
            x=x, y=y,
            dpi=round(self.scale * 96), monitor=geometry.monitor,
            maximized=self.maximized, page=self._current_page,
            selected_device_key=geometry.selected_device_key,
            scroll_offset=geometry.scroll_offset,
            expanded_cards=geometry.expanded_cards,
        )

    def close(self) -> None:
        self.on_close(self.snapshot())
        self.root.destroy()


_PAGE_TITLE_KEY = {
    "general": "general",
    "devices": "devices",
    "icons": "icons",
    "notifications": "notifications",
    "advanced": "advanced",
    "about": "about",
}
