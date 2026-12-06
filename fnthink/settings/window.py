"""The settings window shell: chrome, rail and page host.

Every interactive element is a real tkinter widget, not an item painted on one
shared canvas, so a later MSAA bridge has an HWND to attach to.

The window is frameless and owns its own move, resize and maximise behaviour;
``overrideredirect`` windows get no native caption to fight with.
"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import font as tkfont

from . import dialogs, effects, theme, ui_scale
from .widgets import SearchField, _blend, _draw_glyph, _glyph_photo, _rounded
from .pages.about import AboutPage
from .pages.advanced import AdvancedPage
from .pages.base import PageContext
from .pages.general import GeneralPage
from .pages.icons import IconsPage
from .pages.devices import DevicesPage
from .pages.notifications import NotificationsPage
from .window_state import WindowState

PAGE_ORDER = ("general", "devices", "icons", "notifications", "advanced", "about")
PAGE_CLASSES = {
    "general": GeneralPage,
    "devices": DevicesPage,
    "icons": IconsPage,
    "notifications": NotificationsPage,
    "advanced": AdvancedPage,
    "about": AboutPage,
}
RESIZE_BORDER = 6
RAPID_PAGE_SECONDS = 0.20
NAV_GLYPHS = {
    "general": "\u2699",
    "devices": "\u25c9",
    "icons": "\u25a6",
    "notifications": "\u25d4",
    "advanced": "\u2692",
    "about": "\u24d8",
}
NAV_TINTS = {
    "general": "#3b82f6",
    "devices": "#8b5cf6",
    "icons": "#f59e0b",
    "notifications": "#22c55e",
    "advanced": "#06b6d4",
    "about": "#ec4899",
}


class NavItem(tk.Canvas):
    """A navigation row with a coloured app tile and a quiet selection pill."""

    HEIGHT = 38

    def __init__(self, master, glyph: str, text: str, palette: theme.Palette, fonts,
                 scale: float = 1.0, command=None, tint: str = "#3b82f6"):
        self.palette = palette
        self.scale = scale
        self._normal_font = fonts["nav"]
        self._selected_font = fonts["nav_selected"]
        self._glyph = glyph
        self._text = text
        self._tint = tint
        self._command = command
        self._selected = False
        self._hover = False
        self._bg = palette.surface
        self._job = None
        self._label = text
        super().__init__(master, height=theme.px(self.HEIGHT, scale), bg=palette.surface,
                         highlightthickness=0, bd=0, takefocus=True, cursor="hand2")
        self.bind("<Configure>", lambda _event: self._paint(), add="+")
        self.bind("<Button-1>", lambda _event: self._invoke(), add="+")
        self.bind("<space>", lambda _event: self._invoke(), add="+")
        self.bind("<Return>", lambda _event: self._invoke(), add="+")
        self.bind("<Enter>", lambda _event: self._hover_in(), add="+")
        self.bind("<Leave>", lambda _event: self._hover_out(), add="+")
        self.bind("<FocusIn>", lambda _event: self._paint(), add="+")
        self.bind("<FocusOut>", lambda _event: self._paint(), add="+")
        self.bind("<Destroy>", lambda _event: self._cancel_animation(), add="+")

    def set_text(self, text: str) -> None:
        self._text = text
        self._label = text
        self._paint()

    def configure(self, **kwargs):
        text = kwargs.pop("text", None)
        if text is not None:
            self.set_text(str(text))
        if kwargs:
            return super().configure(**kwargs)
        return None

    def set_selected(self, selected: bool) -> None:
        self._selected = bool(selected)
        self._cancel_animation()
        self._bg = self._target_background()
        self._paint()

    def _invoke(self) -> str:
        if self._command is not None:
            self._command()
        return "break"

    def _target_background(self) -> str:
        if self._selected:
            return self.palette.selected
        if self._hover:
            return self.palette.surface_hover
        return self.palette.surface

    def _hover_in(self) -> None:
        self._hover = True
        self._animate_to(self._target_background())

    def _hover_out(self) -> None:
        self._hover = False
        self._animate_to(self._target_background())

    def _cancel_animation(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _animate_to(self, target: str) -> None:
        self._cancel_animation()
        if not theme.animations_enabled() or self._selected:
            self._bg = target
            self._paint()
            return
        start = self._bg
        steps = 5

        def step(number: int) -> None:
            self._job = None
            if not self.winfo_exists():
                return
            self._bg = _blend(start, target, number / steps)
            self._paint()
            if number < steps:
                self._job = self.after(14, step, number + 1)

        self._job = self.after(0, step, 1)

    def _paint(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        width = max(px(80), self.winfo_width())
        height = max(px(24), self.winfo_height())
        left, right = px(8), width - px(8)
        top, bottom = px(3), height - px(3)
        _rounded(self, left, top, right, bottom, px(8), fill=self._bg, outline="")
        focused = self.focus_get() is self
        if focused:
            _rounded(self, left, top, right, bottom, px(8), fill="",
                     outline=p.accent, width=px(1))

        tile = px(26)
        tile_x, tile_y = px(12), (height - tile) / 2
        _rounded(self, tile_x, tile_y, tile_x + tile, tile_y + tile, px(7),
                 fill=p.surface_pressed if self._selected else self._tint, outline="")
        _draw_glyph(self, tile_x + tile / 2, tile_y + tile / 2, self._glyph,
                    theme.px(theme.FONT_TEXT * 1.5, self.scale),
                    p.text if self._selected else "#ffffff", self._normal_font)
        self.create_text(px(46), height / 2, text=self._text, anchor="w",
                         font=self._selected_font if self._selected else self._normal_font,
                         fill=p.text if self._selected or self._hover else p.muted)


class SettingsWindow:
    def __init__(self, root: tk.Tk, state: WindowState, palette: theme.Palette,
                 labels: dict, client, on_close, on_page,
                 ui_scale_mode: str = ui_scale.SYSTEM, on_ui_scale=None):
        self.root = root
        self.state = state
        self.palette = palette
        self.labels = labels
        self.client = client
        self.model = client.state or {}
        self.on_close = on_close
        self.on_page = on_page
        self.on_ui_scale = on_ui_scale
        self.ui_scale_mode = ui_scale.normalize(ui_scale_mode)
        self.hwnd = 0
        self.dpi = 1.0
        self.scale = 1.0
        self.native_size = (0, 0)
        self.maximized = False
        self._restore_geometry = ""
        self._restore_rect = None
        self._drag = None
        self._resize = None
        self._current_page = state.page if state.page in PAGE_ORDER else "general"
        self._language = self.model.get("language")
        self.selected_device_key = self.model.get("selectedDeviceKey")
        self._scale_auto_size = False
        self.pages: dict[str, object] = {}
        self._rail_buttons: dict[str, NavItem] = {}
        self._transition_job = None
        self._transition_pair = None
        self._last_page_at = 0.0
        self._rail_px = theme.px(theme.RAIL_WIDTH, 1.0)

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=palette.base)
        root.title(self.text("settings.title", "Settings"))
        root.protocol("WM_DELETE_WINDOW", self.close)

        root.update_idletasks()
        self.hwnd = int(root.winfo_id())
        self.dpi = max(1.0, theme.dpi_for_window(self.hwnd) / 96.0)
        native = theme.monitor_metrics(self.hwnd)
        self.native_size = (native[0], native[1]) if native[0] and native[1] else (
            root.winfo_screenwidth(), root.winfo_screenheight())
        # Use the Windows scale exactly once.  The old density came from the
        # physical window width, so an already scaled window grew its text and
        # icons a second time.  The UI now stays stable when the window is
        # resized and the user can pick a larger or smaller step explicitly.
        self.scale = ui_scale.scale(self.ui_scale_mode, self.dpi, *self.native_size)
        effects.apply_window_effects(self.hwnd, palette)
        self.font_family = self._pick_font()
        self.fonts = self._make_fonts()
        self._build()
        self._place_initial()
        self.root.after_idle(self._fit_rail)
        self._bind_chrome()
        self.apply_model()
        root.deiconify()
        self._fade_cancel = effects.fade_in(root)
        root.bind("<Destroy>", self._root_destroyed, add="+")
        root.lift()
        root.focus_force()

    def _root_destroyed(self, event) -> None:
        if event.widget is self.root and getattr(self, "_fade_cancel", None) is not None:
            self._fade_cancel()
        if event.widget is self.root:
            self._cancel_transition(settle=False)

    # ---------------- interface scale

    def request_ui_scale(self, mode: str) -> None:
        """Defer a rebuild until the drop-down callback has returned."""
        value = ui_scale.normalize(mode)
        self.root.after_idle(lambda: self.set_ui_scale(value))

    def set_ui_scale(self, mode: str) -> None:
        """Apply a user scale and rebuild the shell with the same page."""
        if not self.root.winfo_exists():
            return
        value = ui_scale.normalize(mode)
        next_scale = ui_scale.scale(value, self.dpi, *self.native_size)
        self.ui_scale_mode = value
        if abs(next_scale - self.scale) >= 0.001:
            width, height = self.root.winfo_width(), self.root.winfo_height()
            self.scale = next_scale
            self._rebuild_shell()
            # Grow only when the new scale makes the existing frame too small
            # for the fixed rail and row controls.  A comfortable window stays
            # where it is instead of jumping to a larger size on every step.
            self._resize_for_scale(next_scale, width, height)
        if self.on_ui_scale is not None:
            self.on_ui_scale(value)

    def _resize_for_scale(self, new_scale: float, old_width: int, old_height: int) -> None:
        if self.maximized or old_width <= 1 or old_height <= 1:
            return
        metrics = theme.monitor_metrics(self.hwnd)
        if metrics[2] < metrics[4] and metrics[3] < metrics[5]:
            work_left, work_top, work_right, work_bottom = metrics[2:6]
        else:
            work_left, work_top = 0, 0
            work_right, work_bottom = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        margin = theme.px(8, self.dpi)
        max_width = max(1, work_right - work_left - margin * 2)
        max_height = max(1, work_bottom - work_top - margin * 2)
        min_width = theme.px(760, new_scale)
        min_height = theme.px(533, new_scale)
        auto_sized = self._scale_auto_size
        if auto_sized:
            width, height = min_width, min_height
        else:
            width, height = max(old_width, min_width), max(old_height, min_height)
        width = max(1, min(max_width, width))
        height = max(1, min(max_height, height))
        if width == old_width and height == old_height:
            return
        grew = width > old_width or height > old_height
        self._scale_auto_size = auto_sized or grew
        left = self.root.winfo_x() - (width - old_width) // 2
        top = self.root.winfo_y() - (height - old_height) // 2
        left = max(work_left, min(left, work_right - width))
        top = max(work_top, min(top, work_bottom - height))
        self.root.geometry("%dx%d+%d+%d" % (width, height, left, top))

    def desktop_scale_summary(self) -> dict:
        """The native desktop facts shown in the interface-size hint."""
        return {
            "width": self.native_size[0] or self.root.winfo_screenwidth(),
            "height": self.native_size[1] or self.root.winfo_screenheight(),
            "percent": round(self.dpi * 100),
            "systemPercent": ui_scale.percent(ui_scale.SYSTEM, self.dpi, *self.native_size),
        }

    def _rebuild_shell(self) -> None:
        if not self.root.winfo_exists():
            return
        for page in list(self.pages.values()):
            try:
                page.on_hide()
            except Exception:
                pass
        self._cancel_transition()
        for child in list(self.root.winfo_children()):
            child.destroy()
        self.pages = {}
        self._rail_buttons = {}
        self._transition_job = None
        self.fonts = self._make_fonts()
        self._build()
        # These two widgets are recreated by _build; keep the frameless window
        # draggable after an interface-size change.
        self.head.bind("<Button-1>", self._drag_start)
        self.head.bind("<B1-Motion>", self._drag_move)
        self.page_title_label.bind("<Button-1>", self._drag_start)
        self.page_title_label.bind("<B1-Motion>", self._drag_move)
        self.head.bind("<Double-Button-1>", lambda _event: self.toggle_maximize())
        self.apply_model()
        self.root.after_idle(self._fit_rail)

    # ---------------- construction

    def _pick_font(self) -> str:
        families = set(tkfont.families(self.root))
        for name in ("Segoe UI Variable Text", "Segoe UI", "Tahoma"):
            if name in families:
                return name
        return "TkDefaultFont"

    def _pick_display_font(self) -> str:
        families = set(tkfont.families(self.root))
        for name in ("Segoe UI Variable Display", "Segoe UI Variable Text", "Segoe UI", "Tahoma"):
            if name in families:
                return name
        return self.font_family

    def _make_fonts(self) -> dict:
        px = lambda value: -theme.px(value, self.scale)
        display_family = self._pick_display_font()
        return {
            "display": tkfont.Font(self.root, family=display_family, size=px(theme.FONT_DISPLAY), weight="bold"),
            "title": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_TITLE), weight="bold"),
            "head": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_HEAD), weight="bold"),
            "row": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_HEAD)),
            "nav_selected": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_TEXT), weight="bold"),
            "nav": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_TEXT)),
            "text": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_TEXT)),
            "label": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_LABEL), weight="bold"),
            "small": tkfont.Font(self.root, family=self.font_family, size=px(theme.FONT_SMALL)),
            "eyebrow": tkfont.Font(self.root, family=self.font_family, size=px(10), weight="bold"),
        }

    def _build(self) -> None:
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        self.root.configure(bg=p.base)
        self._rail_px = px(theme.RAIL_WIDTH)

        # The top strip is a real rail/content pair, not a separate title bar:
        # search lives in the rail, while the page title is centred over content.
        self.chrome = tk.Frame(self.root, bg=p.base, height=px(theme.TITLE_H))
        self.chrome.pack(side="top", fill="x")
        self.chrome.pack_propagate(False)
        self.side_head = tk.Frame(self.chrome, bg=p.surface, width=self._rail_px)
        self.side_head.pack(side="left", fill="y")
        self.side_head.pack_propagate(False)
        self.search = SearchField(self.side_head, p, self.fonts, self.scale,
                                  placeholder=self.text("settings.iconify_search_button", "Search"),
                                  on_change=self._filter_nav)
        self.search.pack(fill="x", padx=px(14), pady=(px(8), px(4)))

        self.head = tk.Frame(self.chrome, bg=p.base)
        self.head.pack(side="left", fill="both", expand=True)
        self.page_title_label = tk.Label(self.head, text="", bg=p.base, fg=p.text,
                                         font=self.fonts["title"], anchor="center")
        self.page_title_label.place(relx=0.5, rely=0.5, anchor="center")
        controls = tk.Frame(self.head, bg=p.base)
        controls.pack(side="right", padx=(0, px(8)), pady=px(10))
        for glyph, command, name in (("\u2715", self.close, "close"),):
            button = tk.Button(controls, text=glyph, command=command, name=name,
                               bg=p.base, fg=p.muted, activebackground=p.surface_hover,
                               activeforeground=p.text, bd=0, relief="flat",
                               font=self.fonts["text"], width=3, cursor="hand2",
                               takefocus=True, highlightthickness=0)
            button.pack(side="right", padx=(0, px(2)))
            icon_size = px(theme.FONT_TEXT)
            try:
                normal_icon = _glyph_photo(button, glyph, icon_size, p.muted)
                hover_icon = _glyph_photo(button, glyph, icon_size, "#ffffff")
            except Exception:
                normal_icon = hover_icon = False
            if normal_icon and hover_icon:
                button._glyph_icons = (normal_icon[0], hover_icon[0])
                button.configure(image=normal_icon[0], text="", width=0, height=0,
                                 compound="center")
                button.bind("<Enter>", lambda _event, b=button: b.configure(
                    bg=p.danger, image=b._glyph_icons[1]), add="+")
                button.bind("<Leave>", lambda _event, b=button: b.configure(
                    bg=p.base, image=b._glyph_icons[0]), add="+")
            button.bind("<Enter>", lambda _event, b=button: b.configure(bg=p.danger, fg="#ffffff"),
                        add="+")
            button.bind("<Leave>", lambda _event, b=button: b.configure(bg=p.base, fg=p.muted),
                        add="+")

        # Kept as the hidden app-title label: the page title above is the visible
        # heading, while this is updated by translation code and tests.
        self.title_label = tk.Label(self.root, text=self.text("settings.title", "Settings"),
                                    bg=p.base, fg=p.text, font=self.fonts["head"])

        body = tk.Frame(self.root, bg=p.base)
        body.pack(side="top", fill="both", expand=True)

        self.rail = tk.Frame(body, bg=p.surface, width=self._rail_px)
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        self.divider = tk.Frame(self.root, bg=p.line, width=px(1))
        self.divider.place(x=self._rail_px, y=0, relheight=1)

        self.brand = tk.Frame(self.rail, bg=p.surface)
        self.brand.pack(fill="x", padx=px(20), pady=(px(16), px(24)))
        mark = tk.Canvas(self.brand, width=px(30), height=px(30), bg=p.surface,
                         highlightthickness=0, bd=0)
        mark.pack(side="left")
        self._draw_mark(mark, p, px)
        brand_text = tk.Frame(self.brand, bg=p.surface)
        brand_text.pack(side="left", padx=(px(12), 0))
        tk.Label(brand_text, text="FnthinkBattery", bg=p.surface, fg=p.text,
                 font=self.fonts["head"], anchor="w").pack(anchor="w")
        tk.Label(brand_text, text="BATTERY MONITOR", bg=p.surface, fg=p.muted,
                 font=self.fonts["eyebrow"], anchor="w").pack(anchor="w", pady=(px(2), 0))

        self.version_label = tk.Label(self.rail, text="", bg=p.surface, fg=p.muted,
                                      font=self.fonts["small"], anchor="center")
        self.version_label.pack(side="bottom", fill="x", padx=px(16), pady=px(16))

        nav = tk.Frame(self.rail, bg=p.surface)
        nav.pack(fill="x", padx=px(10), pady=(px(32), 0))
        self.nav = nav
        for page in PAGE_ORDER:
            item = NavItem(nav, NAV_GLYPHS.get(page, "\u2022"),
                           self.text("settings." + page, page.title()),
                           p, self.fonts, self.scale,
                           command=lambda name=page: self.show_page(name),
                           tint=NAV_TINTS.get(page, p.accent))
            item.pack(fill="x", pady=px(2))
            self._rail_buttons[page] = item

        self.content = tk.Frame(body, bg=p.base)
        self.content.pack(side="left", fill="both", expand=True)
        # A solid page-coloured layer below the incoming page.  Without it the
        # outgoing page peeks through the leading edge of the slide, which reads
        # as a strip of the old tab that stays behind after a quick click.
        self._page_cover = tk.Frame(self.content, bg=p.base)

        self.show_page(self._current_page, notify=False)
        self.root.focus_set()

    def _fit_rail(self, _event=None) -> None:
        """Keep the rail near a quarter of the window instead of fixed pixels."""
        if not self.root.winfo_exists():
            return
        try:
            if (not self.side_head.winfo_exists() or not self.rail.winfo_exists()
                    or not self.divider.winfo_exists()):
                return
        except tk.TclError:
            return
        width = self.root.winfo_width()
        if width <= 1:
            return
        px = lambda value: theme.px(value, self.scale)
        rail = int(max(px(190), min(px(330), width * 0.266)))
        if rail == self._rail_px:
            return
        self._rail_px = rail
        try:
            self.side_head.configure(width=rail)
            self.rail.configure(width=rail)
            self.divider.place_configure(x=rail)
        except tk.TclError:
            return

    def _draw_mark(self, canvas: tk.Canvas, p: theme.Palette, px) -> None:
        """A round avatar tile with a white battery mark."""
        _rounded(canvas, 0, 0, px(30), px(30), px(15), fill=p.accent, outline="")
        canvas.create_rectangle(px(7), px(10), px(21), px(20), outline="#ffffff",
                                width=px(2), fill=p.accent)
        canvas.create_rectangle(px(21), px(13), px(24), px(17), outline="#ffffff",
                                fill="#ffffff")
        canvas.create_rectangle(px(9), px(13), px(15), px(15), outline="", fill="#ffffff")

    def _nav_text(self, page: str, label: str) -> str:
        return "%s   %s" % (NAV_GLYPHS.get(page, "\u2022"), label)

    def _filter_nav(self, query: str) -> None:
        needle = query.strip().casefold()
        for page in PAGE_ORDER:
            item = self._rail_buttons.get(page)
            if item is None:
                continue
            label = self.text("settings." + page, page.title()).casefold()
            if not needle or needle in label:
                item.pack(fill="x", pady=theme.px(2, self.scale))
            else:
                item.pack_forget()

    def _paint_nav(self, selected: str) -> None:
        for name, item in self._rail_buttons.items():
            item.set_selected(name == selected)

    def _place_initial(self) -> None:
        width = theme.px(self.state.width, self.dpi)
        height = theme.px(self.state.height, self.dpi)
        metrics = theme.monitor_metrics(self.hwnd)
        if metrics[2] < metrics[4] and metrics[3] < metrics[5]:
            work_left, work_top, work_right, work_bottom = metrics[2:6]
        else:
            work_left, work_top = 0, 0
            work_right, work_bottom = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        # The native work area is already in physical pixels.  Clamp the first
        # placement to it so a default saved at 100 % cannot open off-screen on
        # a smaller or more heavily scaled display.
        margin = theme.px(8, self.dpi)
        available_w = max(1, work_right - work_left - margin * 2)
        available_h = max(1, work_bottom - work_top - margin * 2)
        width = min(width, available_w)
        height = min(height, available_h)
        width = max(width, min(theme.px(760, self.scale), available_w))
        height = max(height, min(theme.px(533, self.scale), available_h))
        if self.state.x is not None and self.state.y is not None:
            left, top = self.state.x, self.state.y
            left = max(work_left, min(left, work_right - width))
            top = max(work_top, min(top, work_bottom - height))
        else:
            left = work_left + max(0, (work_right - work_left - width) // 2)
            top = work_top + max(0, (work_bottom - work_top - height) // 3)
        self.root.geometry("%dx%d+%d+%d" % (width, height, left, top))
        if self.state.maximized:
            self.toggle_maximize()

    # ---------------- chrome behaviour

    def _bind_chrome(self) -> None:
        self.root.bind("<Configure>", self._fit_rail, add="+")
        self.head.bind("<Button-1>", self._drag_start)
        self.head.bind("<B1-Motion>", self._drag_move)
        self.page_title_label.bind("<Button-1>", self._drag_start)
        self.page_title_label.bind("<B1-Motion>", self._drag_move)
        self.head.bind("<Double-Button-1>", lambda _event: self.toggle_maximize())

        self.root.bind("<Motion>", self._pointer)
        self.root.bind("<Button-1>", self._resize_start, add="+")
        self.root.bind("<B1-Motion>", self._resize_move, add="+")
        self.root.bind("<ButtonRelease-1>", self._resize_end, add="+")
        self.root.bind("<Control-Tab>", lambda _event: self._cycle_page(1))
        self.root.bind("<Control-Shift-Tab>", lambda _event: self._cycle_page(-1))
        self.root.bind("<Alt-F4>", lambda _event: self.close())

    def _cycle_page(self, step: int) -> str:
        index = PAGE_ORDER.index(self._current_page) if self._current_page in PAGE_ORDER else 0
        target = PAGE_ORDER[(index + step) % len(PAGE_ORDER)]
        self.show_page(target)
        button = self._rail_buttons.get(target)
        if button is not None:
            button.focus_set()
        return "break"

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
        edge = theme.px(RESIZE_BORDER, self.dpi)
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
        minimum_w = theme.px(760, self.scale)
        minimum_h = theme.px(533, self.scale)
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
        if self._resize is not None:
            self._scale_auto_size = False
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
        if page not in PAGE_CLASSES:
            page = "general"
        if page not in self.pages:
            self.pages[page] = PAGE_CLASSES[page](PageContext(self, self.content))
        # Settle an interrupted slide onto its target first. Without this, a
        # quick second click leaves the old page lifted and the target offset,
        # which is exactly how a page can remain visible under another tab.
        self._cancel_transition()
        previous = self.pages.get(self._current_page)
        target = self.pages[page]
        if previous is not None and self._current_page != page:
            previous.on_hide()
        # Apply the new state before the page becomes visible; a late apply can
        # otherwise resize or repack a row during the first animation frame.
        if self.model:
            target.apply(self.model)
        # Keep the outgoing page visible while the incoming page is laid out.
        # The old implementation packed the target only after the slide, so the
        # geometry-manager switch could flash an empty content area at the end.
        for created in self.pages.values():
            if created is not previous and created is not target:
                created.frame.pack_forget()
                created.frame.place_forget()
        target.frame.place(x=0, y=0, relwidth=1, relheight=1)
        if previous is not None and previous is not target:
            target.frame.lower()
            previous.frame.place(x=0, y=0, relwidth=1, relheight=1)
            previous.frame.lift()
        if self.root.winfo_viewable():
            self.root.update_idletasks()
        now = time.monotonic()
        animate = (previous is not None and previous is not target and notify
                   and theme.animations_enabled() and self.root.winfo_viewable()
                   and now - self._last_page_at >= RAPID_PAGE_SECONDS)
        self._last_page_at = now
        if animate:
            self._slide_page(previous, target)
        elif previous is not None and previous is not target:
            self._finish_transition(previous, target)
        else:
            target.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self._paint_nav(page)
        self.page_title_label.configure(text=self.text("settings." + page, page.title()))
        self._current_page = page
        if notify:
            self.on_page(page)

    def _cancel_transition(self, *, settle: bool = True) -> None:
        if self._transition_job is not None:
            try:
                self.root.after_cancel(self._transition_job)
            except tk.TclError:
                pass
            self._transition_job = None
        pair, self._transition_pair = self._transition_pair, None
        if settle and pair is not None:
            self._finish_transition(*pair)

    def _slide_page(self, previous, target) -> None:
        """A short horizontal settle when moving between pages.

        Both pages are opaque frames, so a small offset makes the new page
        arrive from the right without a costly alpha composite or a flash.
        """
        offset = theme.px(18, self.scale)
        target.frame.place(x=offset, y=0, relwidth=1, relheight=1)
        previous.frame.place(x=0, y=0, relwidth=1, relheight=1)
        self._page_cover.place(x=0, y=0, relwidth=1, relheight=1)
        self._page_cover.lift()
        target.frame.lift()
        steps = 9
        pair = (previous, target)
        self._transition_pair = pair

        def step(number: int) -> None:
            if self._transition_pair is not pair:
                return
            self._transition_job = None
            if not target.frame.winfo_exists() or not previous.frame.winfo_exists():
                self._transition_pair = None
                return
            eased = 1 - (1 - number / steps) ** 3
            try:
                target.frame.place_configure(x=int(offset * (1 - eased)))
                previous.frame.place_configure(x=int(-offset * 0.22 * eased))
            except tk.TclError:
                self._transition_pair = None
                return
            if number < steps:
                self._transition_job = self.root.after(15, step, number + 1)
            else:
                self._finish_transition(previous, target)

        self._transition_job = self.root.after(0, step, 1)

    def _finish_transition(self, previous, target) -> None:
        self._transition_job = None
        self._transition_pair = None
        try:
            self._page_cover.place_forget()
        except tk.TclError:
            pass
        try:
            previous.frame.place_forget()
        except tk.TclError:
            pass
        try:
            target.frame.place(x=0, y=0, relwidth=1, relheight=1)
        except tk.TclError:
            pass

    def apply_model(self, state: dict | None = None) -> None:
        """Re-render from a backend state message without rebuilding the window."""
        if state is not None:
            self.model = state
        if not self.model:
            return
        language = self.model.get("language")
        if self._language and language and language != self._language:
            self._rebuild_pages()
        self._language = language or self._language
        labels = self.model.get("labels")
        if isinstance(labels, dict):
            self.labels = labels
        selected = self.model.get("selectedDeviceKey")
        if isinstance(selected, str) and selected:
            self.selected_device_key = selected
        self._refresh_texts()
        for page in self.pages.values():
            page.apply(self.model)
        if self._current_page not in self.pages:
            self.show_page(self._current_page, notify=False)

    def _rebuild_pages(self) -> None:
        for page in list(self.pages.values()):
            page.frame.destroy()
        self.pages.clear()
        self.show_page(self._current_page, notify=False)

    def _refresh_texts(self) -> None:
        self.title_label.configure(text=self.text("settings.title", "Settings"))
        self.page_title_label.configure(
            text=self.text("settings." + self._current_page, self._current_page.title()))
        self.search.set_placeholder(self.text("settings.iconify_search_button", "Search"))
        for page, item in self._rail_buttons.items():
            item.set_text(self.text("settings." + page, page.title()))
        for page, view in self.pages.items():
            header = getattr(view, "header", None)
            if header is not None:
                header.set_title(self.text("settings." + page, page.title()))
        version = self.model.get("version")
        if isinstance(version, str) and version:
            self.version_label.configure(
                text=self.text("settings.version", "Version {version}").format(version=version))
        self._paint_nav(self._current_page)

    def show_error(self, message: str) -> None:
        page = self.pages.get(self._current_page)
        if page is not None:
            page.show_error(message)

    def show_licenses(self, attributions) -> None:
        text = self.text("settings.fonts", "Interface fonts") + "\nLucide · ISC / MIT\n\n" + dialogs.license_text(
            attributions, self.text("settings.iconify_no_licenses", "No downloaded icon licenses yet."))
        dialogs.show_text(self.root, self.text("settings.iconify_licenses", "Authors and licenses"), text,
                          self.palette, self.fonts, self.scale, self.text("settings.close", "Close"))

    def show_notices(self, text: str) -> None:
        dialogs.show_text(self.root, self.text("settings.iconify_licenses", "Authors and licenses"), text,
                          self.palette, self.fonts, self.scale, self.text("settings.close", "Close"))

    def handle_catalog(self, message: dict) -> None:
        if message.get("action") == "licenses" and not message.get("errorCode"):
            self.show_licenses(message.get("attributions"))
            return
        for name in ("devices", "icons"):
            page = self.pages.get(name)
            catalog = getattr(page, "icon_catalog", None) or getattr(page, "catalog", None)
            if catalog is not None:
                catalog.handle(message)
                return

    def handle_preview(self, message: dict) -> None:
        for name in ("devices", "icons"):
            page = self.pages.get(name)
            handler = getattr(page, "handle_preview", None)
            if handler is not None:
                handler(message)

    def text(self, key: str, fallback: str | None = None) -> str:
        value = self.labels.get(key) if isinstance(self.labels, dict) else None
        if isinstance(value, str) and value:
            return value
        return fallback if fallback is not None else key

    # ---------------- lifecycle

    def snapshot(self) -> WindowState:
        geometry = self.state
        if self.maximized and self._restore_rect is not None:
            left, top, physical_w, physical_h = self._restore_rect
            width = round(physical_w / self.dpi)
            height = round(physical_h / self.dpi)
            x, y = left, top
        elif self.maximized:
            width, height = geometry.width, geometry.height
            x, y = geometry.x, geometry.y
        else:
            width = round(self.root.winfo_width() / self.dpi)
            height = round(self.root.winfo_height() / self.dpi)
            x, y = self.root.winfo_x(), self.root.winfo_y()
        selected = self.selected_device_key if isinstance(self.selected_device_key, str) else None
        return WindowState(
            width=max(320, min(16384, width)), height=max(240, min(16384, height)),
            rail_expanded=True,
            x=x, y=y,
            dpi=round(self.dpi * 96), monitor=geometry.monitor,
            maximized=self.maximized, page=self._current_page,
            selected_device_key=selected,
            scroll_offset=geometry.scroll_offset,
            expanded_cards=geometry.expanded_cards,
        )

    def close(self) -> None:
        if getattr(self, "_closing", False):
            return
        self._closing = True
        snapshot = self.snapshot()
        # The close click must feel instantaneous.  Withdraw before saving and
        # tearing down the Tk widget tree: on a large, fully built settings
        # window destroy() alone can keep the frame on screen for over a
        # second, even though the command is already handled.
        try:
            self.root.withdraw()
            self.root.update_idletasks()
        except tk.TclError:
            pass
        try:
            self.on_close(snapshot)
        finally:
            try:
                self.root.destroy()
            except tk.TclError:
                pass
