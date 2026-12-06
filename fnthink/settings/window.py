"""The settings window shell: chrome, rail and page host.

Every interactive element is a real tkinter widget, not an item painted on one
shared canvas, so a later MSAA bridge has an HWND to attach to.

The window is frameless and owns its own move, resize and maximise behaviour;
``overrideredirect`` windows get no native caption to fight with.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from . import dialogs, effects, theme
from .widgets import _blend, _rounded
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
NAV_GLYPHS = {
    "general": "\u2699",
    "devices": "\u25c9",
    "icons": "\u25a6",
    "notifications": "\u25d4",
    "advanced": "\u2692",
    "about": "\u24d8",
}


class NavItem(tk.Canvas):
    """A navigation row with a rounded selection pill and a quiet hover ease."""

    HEIGHT = 40

    def __init__(self, master, glyph: str, text: str, palette: theme.Palette, fonts,
                 scale: float = 1.0, command=None):
        self.palette = palette
        self.scale = scale
        self._normal_font = fonts["nav"]
        self._selected_font = fonts["nav_selected"]
        self._glyph = glyph
        self._text = text
        self._command = command
        self._selected = False
        self._hover = False
        self._bg = palette.surface
        self._job = None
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
        self._paint()

    def configure(self, **kwargs):
        text = kwargs.pop("text", None)
        if text is not None:
            self.set_text(str(text))
        # The rail owns the surface colour; callers may still set bg on other
        # canvas implementations, so only forward options that Tk understands.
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
        self._animate_to(self.palette.surface_pressed if self._selected
                         else self.palette.surface_hover)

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
        if not theme.animations_enabled():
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
        left, right = px(7), width - px(7)
        top, bottom = px(2), height - px(2)
        _rounded(self, left, top, right, bottom, px(8), fill=self._bg, outline="")
        if self._selected:
            _rounded(self, px(9), px(12), px(12), height - px(12), px(2),
                     fill=p.accent, outline="")
        focused = self.focus_get() is self
        if focused:
            _rounded(self, left, top, right, bottom, px(8), fill="",
                     outline=p.accent, width=px(1))
        self.create_text(px(22), height / 2, text=self._glyph, anchor="w",
                         font=self._selected_font if self._selected else self._normal_font,
                         fill=p.accent if self._selected else p.muted if not self._hover else p.text)
        self.create_text(px(42), height / 2, text=self._text, anchor="w",
                         font=self._selected_font if self._selected else self._normal_font,
                         fill=p.text if self._selected or self._hover else p.muted)


class SettingsWindow:
    def __init__(self, root: tk.Tk, state: WindowState, palette: theme.Palette,
                 labels: dict, client, on_close, on_page):
        self.root = root
        self.state = state
        self.palette = palette
        self.labels = labels
        self.client = client
        self.model = client.state or {}
        self.on_close = on_close
        self.on_page = on_page
        self.hwnd = 0
        self.scale = 1.0
        self.maximized = False
        self._restore_geometry = ""
        self._restore_rect = None
        self._drag = None
        self._resize = None
        self._current_page = state.page if state.page in PAGE_ORDER else "general"
        self._language = self.model.get("language")
        self.selected_device_key = self.model.get("selectedDeviceKey")
        self.pages: dict[str, object] = {}
        self._rail_buttons: dict[str, NavItem] = {}
        self._transition_job = None

        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=palette.base)
        root.title(self.text("settings.title", "Settings"))
        root.protocol("WM_DELETE_WINDOW", self.close)

        root.update_idletasks()
        self.hwnd = int(root.winfo_id())
        self.scale = max(1.0, theme.dpi_for_window(self.hwnd) / 96.0)
        effects.apply_window_effects(self.hwnd, palette)
        self.font_family = self._pick_font()
        self.fonts = self._make_fonts()
        self._build()
        self._place_initial()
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
            self._cancel_transition()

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

        self.titlebar = tk.Frame(self.root, bg=p.base, height=px(theme.TITLE_H))
        self.titlebar.pack(side="top", fill="x")
        self.titlebar.pack_propagate(False)

        self.app_mark = tk.Label(self.titlebar, text="\u26a1", bg=p.base, fg=p.accent,
                                 font=self.fonts["head"], anchor="w")
        self.app_mark.pack(side="left", padx=(px(theme.PAD), px(8)))
        self.title_label = tk.Label(self.titlebar, text=self.text("settings.title", "Settings"),
                                    bg=p.base, fg=p.text, font=self.fonts["head"], anchor="w")
        self.title_label.pack(side="left")

        for glyph, command, name in (("\u2715", self.close, "close"),
                                     ("\u25a1", self.toggle_maximize, "maximize"),
                                     ("\u2013", self.iconify, "minimize")):
            button = tk.Button(self.titlebar, text=glyph, command=command, name=name,
                               bg=p.base, fg=p.muted, activebackground=p.surface_hover,
                               activeforeground=p.text, bd=0, relief="flat",
                               font=self.fonts["label"], width=3, cursor="hand2",
                               takefocus=True, highlightthickness=0)
            button.pack(side="right", padx=(0, px(2)), pady=px(6))
            if name == "close":
                button.bind("<Enter>", lambda _event, b=button: b.configure(bg=p.danger, fg="#ffffff"))
                button.bind("<Leave>", lambda _event, b=button: b.configure(bg=p.base, fg=p.muted))
            else:
                button.bind("<Enter>", lambda _event, b=button: b.configure(bg=p.surface_hover, fg=p.text))
                button.bind("<Leave>", lambda _event, b=button: b.configure(bg=p.base, fg=p.muted))

        body = tk.Frame(self.root, bg=p.base)
        body.pack(side="top", fill="both", expand=True)
        tk.Frame(self.root, bg=p.line, height=px(1)).place(x=0, y=px(theme.TITLE_H),
                                                           relwidth=1)

        self.rail = tk.Frame(body, bg=p.surface, width=px(theme.RAIL_WIDTH))
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        self.divider = tk.Frame(body, bg=p.line, width=px(1))
        self.divider.pack(side="left", fill="y")

        self.brand = tk.Frame(self.rail, bg=p.surface)
        self.brand.pack(fill="x", padx=px(16), pady=(px(16), px(18)))
        mark = tk.Canvas(self.brand, width=px(40), height=px(40), bg=p.surface,
                         highlightthickness=0, bd=0)
        mark.pack(side="left")
        self._draw_mark(mark, p, px)
        brand_text = tk.Frame(self.brand, bg=p.surface)
        brand_text.pack(side="left", padx=(px(10), 0))
        tk.Label(brand_text, text="FnthinkBattery", bg=p.surface, fg=p.text,
                 font=self.fonts["head"], anchor="w").pack(anchor="w")
        tk.Label(brand_text, text="BATTERY MONITOR", bg=p.surface, fg=p.muted,
                 font=self.fonts["eyebrow"], anchor="w").pack(anchor="w", pady=(px(1), 0))

        self.version_label = tk.Label(self.rail, text="", bg=p.surface, fg=p.muted,
                                      font=self.fonts["small"], anchor="w")
        self.version_label.pack(side="bottom", fill="x", padx=px(22), pady=px(16))

        nav = tk.Frame(self.rail, bg=p.surface)
        nav.pack(fill="x", padx=px(8))
        for page in PAGE_ORDER:
            item = NavItem(nav, NAV_GLYPHS.get(page, "\u2022"),
                           self.text("settings." + page, page.title()),
                           p, self.fonts, self.scale,
                           command=lambda name=page: self.show_page(name))
            item.pack(fill="x", pady=px(1))
            self._rail_buttons[page] = item

        self.content = tk.Frame(body, bg=p.base)
        self.content.pack(side="left", fill="both", expand=True)

        self.show_page(self._current_page, notify=False)

    def _draw_mark(self, canvas: tk.Canvas, p: theme.Palette, px) -> None:
        """A small battery mark: a rounded body and a terminal, drawn in accent."""
        canvas.create_rectangle(px(7), px(11), px(30), px(29), outline=p.accent,
                                width=px(2), fill=p.surface)
        canvas.create_rectangle(px(30), px(16), px(34), px(24), outline=p.accent,
                                fill=p.accent)
        canvas.create_rectangle(px(11), px(15), px(17), px(20), outline="", fill=p.accent)

    def _nav_text(self, page: str, label: str) -> str:
        return "%s   %s" % (NAV_GLYPHS.get(page, "\u2022"), label)

    def _paint_nav(self, selected: str) -> None:
        for name, item in self._rail_buttons.items():
            item.set_selected(name == selected)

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
        self.app_mark.bind("<Button-1>", self._drag_start)
        self.app_mark.bind("<B1-Motion>", self._drag_move)
        self.title_label.bind("<Button-1>", self._drag_start)
        self.title_label.bind("<B1-Motion>", self._drag_move)
        self.titlebar.bind("<Double-Button-1>", lambda _event: self.toggle_maximize())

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
        if page not in PAGE_CLASSES:
            page = "general"
        if page not in self.pages:
            self.pages[page] = PAGE_CLASSES[page](PageContext(self, self.content))
        previous = self.pages.get(self._current_page)
        target = self.pages[page]
        if previous is not None and self._current_page != page:
            previous.on_hide()
        self._cancel_transition()
        for created in self.pages.values():
            created.frame.pack_forget()
            created.frame.place_forget()
        if (previous is not None and previous is not target and notify
                and theme.animations_enabled() and self.root.winfo_viewable()):
            self._slide_page(previous, target)
        else:
            target.frame.pack(fill="both", expand=True)
        self._paint_nav(page)
        self._current_page = page
        if self.model:
            target.apply(self.model)
        if notify:
            self.on_page(page)

    def _cancel_transition(self) -> None:
        if self._transition_job is not None:
            try:
                self.root.after_cancel(self._transition_job)
            except tk.TclError:
                pass
            self._transition_job = None

    def _slide_page(self, previous, target) -> None:
        """A short horizontal settle when moving between pages.

        Both pages are opaque frames, so a small offset makes the new page
        arrive from the right without a costly alpha composite or a flash.
        """
        offset = theme.px(18, self.scale)
        target.frame.place(x=offset, y=0, relwidth=1, relheight=1)
        previous.frame.place(x=0, y=0, relwidth=1, relheight=1)
        target.frame.lift()
        steps = 9

        def step(number: int) -> None:
            self._transition_job = None
            if not target.frame.winfo_exists() or not previous.frame.winfo_exists():
                return
            eased = 1 - (1 - number / steps) ** 3
            try:
                target.frame.place_configure(x=int(offset * (1 - eased)))
                previous.frame.place_configure(x=int(-offset * 0.22 * eased))
            except tk.TclError:
                return
            if number < steps:
                self._transition_job = self.root.after(15, step, number + 1)
            else:
                self._finish_transition(previous, target)

        self._transition_job = self.root.after(0, step, 1)

    def _finish_transition(self, previous, target) -> None:
        self._transition_job = None
        try:
            previous.frame.place_forget()
        except tk.TclError:
            pass
        try:
            target.frame.place_forget()
            if not target.frame.winfo_manager():
                target.frame.pack(fill="both", expand=True)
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
        for page, item in self._rail_buttons.items():
            item.set_text(self.text("settings." + page, page.title()))
        for page, view in self.pages.items():
            header = getattr(view, "header", None)
            if header is not None:
                header.set_title(self.text("settings." + page, page.title()))
        version = self.model.get("version")
        if isinstance(version, str) and version:
            self.version_label.configure(text="v" + version)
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
        selected = self.selected_device_key if isinstance(self.selected_device_key, str) else None
        return WindowState(
            width=max(320, min(16384, width)), height=max(240, min(16384, height)),
            rail_expanded=True,
            x=x, y=y,
            dpi=round(self.scale * 96), monitor=geometry.monitor,
            maximized=self.maximized, page=self._current_page,
            selected_device_key=selected,
            scroll_offset=geometry.scroll_offset,
            expanded_cards=geometry.expanded_cards,
        )

    def close(self) -> None:
        self.on_close(self.snapshot())
        self.root.destroy()
