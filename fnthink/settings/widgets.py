"""Small widget kit shared by the settings pages.

Every control is a real tkinter widget so each one has its own window handle;
the accessibility bridge planned for PR3 needs that. Styling is flat here -
rounded corners, shadows and transitions belong to the effects pass.
"""
from __future__ import annotations

import math
import tkinter as tk

from . import theme


def format_text(template: str, **values) -> str:
    """Fill ``{name}`` placeholders, leaving unknown braces untouched."""
    text = template
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def _luminance(colour: str) -> float:
    if not colour.startswith("#") or len(colour) != 7:
        return 0.0
    def linear(value: int) -> float:
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (linear(int(colour[index:index + 2], 16)) for index in (1, 3, 5))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _blend(first: str, second: str, amount: float) -> str:
    """Linear colour mix used by the small hover transitions."""
    if not (first.startswith("#") and second.startswith("#")
            and len(first) == 7 and len(second) == 7):
        return second
    amount = max(0.0, min(1.0, amount))
    channels = [
        round(int(first[index:index + 2], 16) * (1 - amount)
              + int(second[index:index + 2], 16) * amount)
        for index in (1, 3, 5)
    ]
    return "#%02x%02x%02x" % tuple(channels)


def _rounded_points(x0: float, y0: float, x1: float, y1: float, radius: float) -> list[float]:
    """A compact polygon for a rounded rectangle (Tk has no rounded frame)."""
    radius = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    if radius <= 0:
        return [x0, y0, x1, y0, x1, y1, x0, y1]
    points: list[float] = []
    for centre_x, centre_y, start in (
            (x0 + radius, y0 + radius, 180),
            (x1 - radius, y0 + radius, 270),
            (x1 - radius, y1 - radius, 0),
            (x0 + radius, y1 - radius, 90)):
        for step in range(7):
            angle = math.radians(start + step * 15)
            points.extend((centre_x + radius * math.cos(angle),
                           centre_y + radius * math.sin(angle)))
    return points


def _rounded(canvas: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
             radius: float, **options) -> int:
    return canvas.create_polygon(_rounded_points(x0, y0, x1, y1, radius), **options)


class Card(tk.Frame):
    """A rounded surface with an optional title, hint and right-hand control.

    Tk has no rounded frame. A square surface sits inside this frame and four
    tiny canvases paint the page colour back over its corners, so the card
    reads as rounded while every child stays a real widget with its own HWND.
    """

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 title: str = "", hint: str = "", control: tk.Widget | None = None,
                 radius: int | None = None):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.scale = scale
        self._radius = theme.px(radius if radius is not None else theme.CARD_RADIUS, scale)
        self.border = tk.Frame(self, bg=palette.line)
        self.border.pack(fill="both", expand=True)
        self.inner = tk.Frame(self.border, bg=palette.surface)
        self.inner.pack(fill="both", expand=True, padx=theme.px(1, scale),
                        pady=theme.px(1, scale))
        self.inner.columnconfigure(0, weight=1)
        self.inner.rowconfigure(0, weight=1)
        pad = theme.px(18, scale)

        text = tk.Frame(self.inner, bg=palette.surface)
        text.grid(row=0, column=0, sticky="nw", padx=(pad, theme.px(16, scale)), pady=pad)
        self.title_label = tk.Label(text, text=title, bg=palette.surface, fg=palette.text,
                                    font=fonts["head"], anchor="w", justify="left")
        self.title_label.pack(anchor="w")
        self.hint_label = tk.Label(text, text=hint, bg=palette.surface, fg=palette.muted,
                                   font=fonts["small"], anchor="w", justify="left",
                                   wraplength=theme.px(500, scale))
        if hint:
            self.hint_label.pack(anchor="w", pady=(theme.px(4, scale), 0))

        self.control_slot = tk.Frame(self.inner, bg=palette.surface)
        self.control_slot.grid(row=0, column=1, sticky="e", padx=(0, pad), pady=pad)
        if control is not None:
            control.pack()

        self._corners = {}
        for corner in ("nw", "ne", "sw", "se"):
            canvas = tk.Canvas(self, width=self._radius, height=self._radius,
                               bg=palette.base, highlightthickness=0, bd=0)
            canvas.place(x=0, y=0, width=self._radius, height=self._radius)
            self._corners[corner] = canvas
            self._paint_corner(canvas, corner)
            tk.Misc.lift(canvas)
        self.bind("<Configure>", self._place_corners, add="+")
        self.bind("<Configure>", self._wrap_hint, add="+")
        self._corner_job = self.after_idle(self._place_corners)
        self.bind("<Destroy>", self._cancel_corner_job, add="+")

    def _wrap_hint(self, _event=None) -> None:
        width = self.inner.winfo_width() - theme.px(36, self.scale)
        control = self.control_slot.winfo_width()
        available = max(theme.px(180, self.scale), width - control)
        self.hint_label.configure(wraplength=available)

    def _cancel_corner_job(self, _event=None) -> None:
        job = getattr(self, "_corner_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
            self._corner_job = None

    def _paint_corner(self, canvas: tk.Canvas, corner: str) -> None:
        radius = self._radius
        canvas.delete("all")
        boxes = {
            "nw": (0, 0, radius * 2, radius * 2),
            "ne": (-radius, 0, radius, radius * 2),
            "sw": (0, -radius, radius * 2, radius),
            "se": (-radius, -radius, radius, radius),
        }
        canvas.create_oval(*boxes[corner], fill=self.palette.surface,
                           outline=self.palette.line, width=1)

    def _place_corners(self, _event=None) -> None:
        if not self.winfo_exists():
            self._corner_job = None
            return
        self._corner_job = None
        width, height = self.winfo_width(), self.winfo_height()
        radius = self._radius
        positions = {
            "nw": (0, 0), "ne": (width - radius, 0),
            "sw": (0, height - radius), "se": (width - radius, height - radius),
        }
        for corner, (x, y) in positions.items():
            self._corners[corner].place(x=x, y=y, width=radius, height=radius)
            tk.Misc.lift(self._corners[corner])

    def set_title(self, text: str) -> None:
        self.title_label.configure(text=text)

    def set_hint(self, text: str) -> None:
        self.hint_label.configure(text=text)
        if text and not self.hint_label.winfo_manager():
            self.hint_label.pack(anchor="w", pady=(theme.px(4, self.scale), 0))
        elif not text and self.hint_label.winfo_manager():
            self.hint_label.pack_forget()


class PageHeader(tk.Frame):
    """The large page title and a quiet brand eyebrow above the content."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 title: str = "", eyebrow: str = "FNTHINKBATTERY"):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.scale = scale
        self.eyebrow_label = tk.Label(self, text=eyebrow, bg=palette.base, fg=palette.accent,
                                      font=fonts["eyebrow"], anchor="w")
        self.eyebrow_label.pack(anchor="w")
        self.title_label = tk.Label(self, text=title, bg=palette.base, fg=palette.text,
                                    font=fonts["display"], anchor="w", justify="left")
        self.title_label.pack(anchor="w", pady=(theme.px(4, scale), 0))
        self.accent = tk.Frame(self, bg=palette.accent, height=theme.px(2, scale))
        self.accent.pack(anchor="w", fill="x", pady=(theme.px(12, scale), 0))

    def set_title(self, text: str) -> None:
        self.title_label.configure(text=text)


class Section(tk.Label):
    def __init__(self, master, text: str, palette: theme.Palette, fonts, scale: float = 1.0):
        super().__init__(master, text=text.upper() if text.isascii() else text,
                         bg=palette.base, fg=palette.accent, font=fonts["label"], anchor="w")
        self.configure(pady=theme.px(2, scale))


class ActionButton(tk.Button):
    def __init__(self, master, text: str, command, palette: theme.Palette, fonts,
                 scale: float = 1.0, variant: str = "secondary"):
        self.variant = variant
        if variant == "primary":
            background, foreground = palette.accent, palette.on_accent
            hover, pressed = palette.accent_hover, palette.accent_hover
        elif variant == "ghost":
            background, foreground = palette.surface, palette.accent
            hover, pressed = palette.surface_hover, palette.surface_pressed
        else:
            background, foreground = palette.surface_hover, palette.text
            hover, pressed = palette.surface_pressed, palette.surface_pressed
        super().__init__(master, text=text, command=command, bg=background,
                         fg=foreground, activebackground=pressed,
                         activeforeground=foreground, disabledforeground=palette.muted,
                         relief="flat", bd=0, padx=theme.px(16, scale), pady=theme.px(8, scale),
                         font=fonts["text"], cursor="hand2", takefocus=True,
                         highlightthickness=theme.px(1, scale),
                         highlightbackground=background if variant == "primary" else palette.line,
                         highlightcolor=palette.accent)
        self.palette = palette
        self.scale = scale
        self._background = background
        self._hover = hover
        self.bind("<Enter>", lambda _event: self._hover_in(), add="+")
        self.bind("<Leave>", lambda _event: self._hover_out(), add="+")

    def _hover_in(self) -> None:
        if str(self.cget("state")) != "disabled":
            self.configure(bg=self._hover)

    def _hover_out(self) -> None:
        self.configure(bg=self._background)

    def set_text(self, text: str) -> None:
        self.configure(text=text)


class Toggle(tk.Canvas):
    """A switch drawn on its own canvas; Space and Return flip it when focused.

    The thumb eases between the two ends instead of teleporting. The command is
    still sent immediately, so a click never waits for the animation.
    """

    def __init__(self, master, value: bool = False, on_change=None,
                 palette: theme.Palette | None = None, scale: float = 1.0):
        self.palette = palette or theme.DARK
        self.scale = scale
        self.width = theme.px(44, scale)
        self.height = theme.px(24, scale)
        super().__init__(master, width=self.width, height=self.height,
                         bg=master.cget("bg"), highlightthickness=0, bd=0, takefocus=True)
        self._value = bool(value)
        self._position = 1.0 if self._value else 0.0
        self._on_change = on_change
        self._job = None
        self.bind("<Button-1>", self._clicked)
        self.bind("<space>", self._clicked)
        self.bind("<Return>", self._clicked)
        self.bind("<FocusIn>", lambda _event: self._draw())
        self.bind("<FocusOut>", lambda _event: self._draw())
        self.bind("<Destroy>", lambda _event: self._cancel_animation())
        self._draw()

    @property
    def value(self) -> bool:
        return self._value

    def set(self, value: bool) -> None:
        value = bool(value)
        if value != self._value:
            self._value = value
            self._animate_to(1.0 if value else 0.0)

    def _clicked(self, _event=None):
        self._value = not self._value
        self._animate_to(1.0 if self._value else 0.0)
        if self._on_change is not None:
            self._on_change(self._value)
        return "break"

    def _cancel_animation(self) -> None:
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None

    def _animate_to(self, target: float) -> None:
        self._cancel_animation()
        if not theme.animations_enabled() or not self.winfo_exists():
            self._position = target
            self._draw()
            return
        start = self._position
        steps = 7

        def step(number: int) -> None:
            self._job = None
            if not self.winfo_exists():
                return
            progress = number / steps
            eased = 1 - (1 - progress) ** 3
            self._position = start + (target - start) * eased
            self._draw()
            if number < steps:
                self._job = self.after(13, step, number + 1)

        self._job = self.after(0, step, 1)

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        p = self.palette
        radius = self.height / 2
        light = _luminance(p.base) > 0.5
        off = _blend(p.surface_pressed, p.muted, 0.45)
        track = _blend(off, p.accent, self._position)
        self.create_oval(0, 0, self.height, self.height, fill=track, outline=track)
        self.create_oval(self.width - self.height, 0, self.width, self.height,
                         fill=track, outline=track)
        self.create_rectangle(radius, 0, self.width - radius, self.height,
                              fill=track, outline=track)
        inset = theme.px(3, self.scale)
        thumb = self.height - inset * 2
        travel = self.width - self.height
        left = inset + travel * self._position
        color = "#ffffff" if self._value else ("#f5f7fb" if not light else "#ffffff")
        self.create_oval(left, inset, left + thumb, inset + thumb, fill=color, outline=color)
        if self.focus_get() is self:
            _rounded(self, 1, 1, self.width - 1, self.height - 1, self.height / 2,
                     fill="", outline=p.text, width=theme.px(1, self.scale))


class _ChoicePopup(tk.Toplevel):
    """A themed, keyboard-friendly listbox drawn above the settings window.

    The native Tk menu is deliberately not used: Windows paints it with the
    system light menu colours even when the rest of the window is dark. This
    popup is one canvas, so its border, hover and check marks follow the
    palette exactly.
    """

    ROW = 36
    MAX_ROWS = 9
    PAD = 6

    def __init__(self, owner: "Choice"):
        self.owner = owner
        self.palette = owner.palette
        self.scale = owner.scale
        self.values = list(owner._values)
        self.labels = list(owner._labels)
        self.index = owner._match(owner._value)
        self.hover = -1
        self.scroll = 0
        self._closing = False
        self._alpha_job = None
        self._px = lambda value: theme.px(value, self.scale)
        self.row_height = self._px(self.ROW)
        self.pad = self._px(self.PAD)
        self.visible = min(self.MAX_ROWS, max(1, len(self.labels)))
        self.width = max(self._px(178), owner.winfo_width())
        self.height = self.pad * 2 + self.visible * self.row_height
        self._key = "#010203"
        super().__init__(owner.winfo_toplevel())
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=self._key)
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self._transparent = False
        try:
            self.attributes("-transparentcolor", self._key)
            self._transparent = True
        except tk.TclError:
            self.configure(bg=self.palette.surface)
        self.canvas = tk.Canvas(self, width=self.width, height=self.height,
                                bg=self._key if self._transparent else self.palette.surface,
                                highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", lambda _event: self._set_hover(-1))
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.bind("<Escape>", lambda _event: self.close())
        self.bind("<Up>", lambda _event: self._move(-1))
        self.bind("<Down>", lambda _event: self._move(1))
        self.bind("<Home>", lambda _event: self._move_to(0))
        self.bind("<End>", lambda _event: self._move_to(len(self.labels) - 1))
        self.bind("<Return>", lambda _event: self._choose(self.index))
        self.bind("<Tab>", lambda _event: self.close())
        self.bind("<Button-1>", self._outside_click, add="+")
        self.bind("<Destroy>", lambda _event: self.owner._forget_popup(self))
        self._place()
        self._draw()
        self.deiconify()
        self.lift()
        try:
            self.grab_set()
        except tk.TclError:
            pass
        try:
            self.focus_force()
        except tk.TclError:
            pass
        self._animate_in()

    def _place(self) -> None:
        self.update_idletasks()
        x = self.owner.winfo_rootx()
        y = self.owner.winfo_rooty() + self.owner.winfo_height() + self._px(6)
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        if y + self.height > screen_h - self._px(8):
            y = self.owner.winfo_rooty() - self.height - self._px(6)
        x = max(self._px(6), min(x, screen_w - self.width - self._px(6)))
        y = max(self._px(6), min(y, screen_h - self.height - self._px(6)))
        self._final_xy = (int(x), int(y))
        self.geometry("%dx%d+%d+%d" % (self.width, self.height, int(x), int(y + self._px(6))))

    def _animate_in(self) -> None:
        if not theme.animations_enabled():
            self.geometry("+%d+%d" % self._final_xy)
            return
        try:
            self.attributes("-alpha", 0.0)
        except tk.TclError:
            return
        steps = 7

        def step(number: int) -> None:
            if self._closing or not self.winfo_exists():
                return
            progress = number / steps
            eased = 1 - (1 - progress) ** 2
            x, y = self._final_xy
            try:
                self.geometry("+%d+%d" % (x, int(y + self._px(6) * (1 - eased))))
                self.attributes("-alpha", eased)
            except tk.TclError:
                return
            if number < steps:
                self._alpha_job = self.after(12, step, number + 1)

        self._alpha_job = self.after(0, step, 1)

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        cv, p, px = self.canvas, self.palette, self._px
        cv.delete("all")
        if self._transparent:
            _rounded(cv, 1, 1, self.width - 1, self.height - 1, px(10),
                     fill=p.surface, outline=p.line, width=1)
        else:
            cv.create_rectangle(0, 0, self.width, self.height, fill=p.surface, outline=p.line)
        if not self.labels:
            return
        top = self.pad
        bottom = self.height - self.pad
        for visible in range(self.visible):
            index = self.scroll + visible
            if index >= len(self.labels):
                break
            y0 = top + visible * self.row_height
            y1 = min(bottom, y0 + self.row_height)
            if self.hover == index or self.index == index:
                fill = p.selected if self.index == index else p.surface_hover
                _rounded(cv, px(5), y0 + px(2), self.width - px(5), y1 - px(2),
                         px(7), fill=fill, outline="")
            if self.index == index:
                cv.create_rectangle(px(5), y0 + px(8), px(7), y1 - px(8),
                                    fill=p.accent, outline="")
                cv.create_text(self.width - px(16), (y0 + y1) / 2, text="\u2713",
                               anchor="e", font=self.owner._small_font, fill=p.accent)
            cv.create_text(px(17), (y0 + y1) / 2, text=self._ellipsis(self.labels[index]),
                           anchor="w", font=self.owner._font,
                           fill=p.text if self.index == index else p.muted if self.hover != index else p.text)
        if len(self.labels) > self.visible:
            track_top, track_bottom = top + px(4), bottom - px(4)
            cv.create_line(self.width - px(4), track_top, self.width - px(4), track_bottom,
                           fill=p.line, width=px(2))
            span = track_bottom - track_top
            thumb = max(px(22), span * self.visible / len(self.labels))
            start = track_top + (span - thumb) * self.scroll / max(1, len(self.labels) - self.visible)
            cv.create_line(self.width - px(4), start, self.width - px(4), start + thumb,
                           fill=p.muted, width=px(2))

    def _ellipsis(self, text: str) -> str:
        available = self.width - self._px(54)
        if self.owner._font.measure(text) <= available:
            return text
        while text and self.owner._font.measure(text + "\u2026") > available:
            text = text[:-1]
        return text + "\u2026"

    def _row_at(self, event) -> int:
        if event.y < self.pad or event.y >= self.height - self.pad:
            return -1
        visible = int((event.y - self.pad) // self.row_height)
        index = self.scroll + visible
        return index if 0 <= index < len(self.labels) else -1

    def _motion(self, event) -> None:
        index = self._row_at(event)
        self._set_hover(index)
        try:
            self.configure(cursor="hand2" if index >= 0 else "arrow")
        except tk.TclError:
            pass

    def _set_hover(self, index: int) -> None:
        if index != self.hover:
            self.hover = index
            self._draw()

    def _click(self, event) -> str:
        index = self._row_at(event)
        if index >= 0:
            self._choose(index)
        return "break"

    def _outside_click(self, event) -> None:
        if not (0 <= event.x < self.width and 0 <= event.y < self.height):
            self.close()

    def _wheel(self, event) -> str:
        maximum = max(0, len(self.labels) - self.visible)
        if maximum:
            self.scroll = max(0, min(maximum, self.scroll + (-1 if event.delta > 0 else 1)))
            self._draw()
        return "break"

    def _move(self, step: int) -> str:
        if self.labels:
            self._move_to(max(0, min(len(self.labels) - 1, self.index + step)))
        return "break"

    def _move_to(self, index: int) -> str:
        if not self.labels:
            return "break"
        self.index = max(0, min(len(self.labels) - 1, index))
        if self.index < self.scroll:
            self.scroll = self.index
        elif self.index >= self.scroll + self.visible:
            self.scroll = self.index - self.visible + 1
        self._draw()
        return "break"

    def _choose(self, index: int) -> None:
        if 0 <= index < len(self.values):
            self.owner._picked(index)
        self.close()

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        if self._alpha_job is not None:
            try:
                self.after_cancel(self._alpha_job)
            except tk.TclError:
                pass
            self._alpha_job = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass
        self.owner._forget_popup(self)


class Choice(tk.Canvas):
    """A themed drop-down with a custom popup instead of a native light menu."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 on_change=None, width: int = 18):
        self.palette = palette
        self.scale = scale
        self._font = fonts["text"]
        self._small_font = fonts["small"]
        self._on_change = on_change
        self._values: list = []
        self._labels: list[str] = []
        self._value = None
        self._label = ""
        self._popup: _ChoicePopup | None = None
        self._open = False
        self._hover = False
        self._applying = False
        self._request_width = max(theme.px(168, scale), theme.px(width * 9 + 28, scale))
        super().__init__(master, width=self._request_width, height=theme.px(38, scale),
                         bg=palette.surface, highlightthickness=0, bd=0,
                         takefocus=True, cursor="hand2")
        self.bind("<Button-1>", self._toggle_popup)
        self.bind("<space>", self._toggle_popup)
        self.bind("<Return>", self._toggle_popup)
        self.bind("<Down>", self._open_and_focus)
        self.bind("<Enter>", lambda _event: self._set_hover(True), add="+")
        self.bind("<Leave>", lambda _event: self._set_hover(False), add="+")
        self.bind("<FocusIn>", lambda _event: self._draw(), add="+")
        self.bind("<FocusOut>", lambda _event: self._draw(), add="+")
        self.bind("<Configure>", lambda _event: self._draw(), add="+")
        self.bind("<Destroy>", lambda _event: self._destroy_popup(), add="+")
        self._draw()

    @staticmethod
    def _display(label: str) -> str:
        return (label + "   \u25be") if label else label

    @property
    def value(self):
        return self._value

    def cget(self, key):
        if key == "text":
            return self._display(self._label)
        return super().cget(key)

    def configure(self, **kwargs):
        text = kwargs.pop("text", None)
        if text is not None:
            self._label = str(text)
            self._draw()
        if kwargs:
            return super().configure(**kwargs)
        return None

    def set_options(self, options, value=None) -> None:
        """options: iterable of (value, label). Keeps the current value if present."""
        pairs = list(options)
        values = [pair[0] for pair in pairs]
        labels = [pair[1] for pair in pairs]
        changed = values != self._values or labels != self._labels
        if changed:
            self._values, self._labels = values, labels
            self._close_popup()
        if value is None:
            value = self._value
        self.set_value(value)

    def _index_var(self):
        """Kept for callers that used the old menubutton implementation."""
        if not hasattr(self, "_index"):
            self._index = tk.IntVar(master=self, value=-1)
        return self._index

    def set_value(self, value) -> None:
        self._value = value
        index = self._match(value)
        self._applying = True
        try:
            self._index_var().set(index)
            self._label = self._labels[index] if index >= 0 else ""
            self._draw()
        finally:
            self._applying = False

    def _match(self, value) -> int:
        for index, candidate in enumerate(self._values):
            if type(candidate) is type(value) and candidate == value:
                return index
        for index, candidate in enumerate(self._values):
            if candidate == value:
                return index
        return -1

    def _picked(self, index: int) -> None:
        if not 0 <= index < len(self._values):
            return
        self._value = self._values[index]
        self._label = self._labels[index]
        self._index_var().set(index)
        self._draw()
        if not self._applying and self._on_change is not None:
            self._on_change(self._value)

    def _set_hover(self, active: bool) -> None:
        self._hover = active
        self._draw()

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        width = max(px(80), self.winfo_width() or self._request_width)
        height = max(px(24), self.winfo_height() or px(38))
        focused = self.focus_get() is self
        fill = p.surface_hover if self._hover or self._open else p.surface
        outline = p.accent if focused or self._open else p.line
        _rounded(self, px(1), px(1), width - px(1), height - px(1), px(9),
                 fill=fill, outline=outline, width=px(1))
        text = self._label
        available = width - px(34)
        if self._font.measure(text) > available:
            text = self._ellipsis(text, available)
        self.create_text(px(13), height / 2, text=text, anchor="w",
                         font=self._font, fill=p.text)
        self.create_text(width - px(13), height / 2 - px(1), text="\u25be",
                         anchor="e", font=self._font, fill=p.muted)

    def _ellipsis(self, text: str, available: int) -> str:
        while text and self._font.measure(text) > available:
            text = text[:-1]
        return text[:-1] + "\u2026" if len(text) > 1 else "\u2026"

    def _toggle_popup(self, _event=None) -> str:
        if self._popup is not None:
            self._close_popup()
        else:
            self._open_popup()
        return "break"

    def _open_and_focus(self, _event=None) -> str:
        if self._popup is None:
            self._open_popup()
        if self._popup is not None:
            self._popup.focus_force()
        return "break"

    def _open_popup(self) -> None:
        if not self._values or self._open or not self.winfo_exists():
            return
        try:
            self._popup = _ChoicePopup(self)
            self._open = True
        except tk.TclError:
            self._popup = None
            self._open = False
        self._draw()

    def _close_popup(self) -> None:
        popup, self._popup = self._popup, None
        if popup is not None:
            popup.close()
        self._open = False
        if self.winfo_exists():
            self._draw()

    def _forget_popup(self, popup) -> None:
        if self._popup is popup:
            self._popup = None
            self._open = False
            if self.winfo_exists():
                self._draw()
                self.focus_set()

    def _destroy_popup(self) -> None:
        self._close_popup()


class ScrollBar(tk.Canvas):
    """A thin rounded scrollbar painted on a canvas instead of the native light one."""

    def __init__(self, master, palette: theme.Palette, scale: float = 1.0, command=None):
        self.palette = palette
        self.scale = scale
        self._command = command
        self._first, self._last = 0.0, 1.0
        self._drag_offset = None
        self._hover = False
        super().__init__(master, width=theme.px(8, scale), bg=palette.base,
                         highlightthickness=0, bd=0, cursor="arrow")
        self.bind("<Configure>", lambda _event: self._draw())
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._move)
        self.bind("<ButtonRelease-1>", lambda _event: setattr(self, "_drag_offset", None))
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)

    def set(self, first, last) -> None:
        try:
            self._first, self._last = float(first), float(last)
        except (TypeError, ValueError):
            return
        self._draw()

    def _enter(self, _event=None) -> None:
        self._hover = True
        self.configure(cursor="hand2")
        self._draw()

    def _leave(self, _event=None) -> None:
        self._hover = False
        self.configure(cursor="arrow")
        self._draw()

    def _geometry(self):
        height = max(1, self.winfo_height())
        width = max(1, self.winfo_width())
        pad = theme.px(2, self.scale)
        span = max(0.0, self._last - self._first)
        top = pad + self._first * (height - pad * 2)
        bottom = pad + self._last * (height - pad * 2)
        minimum = theme.px(28, self.scale)
        if bottom - top < minimum:
            bottom = top + minimum
        if bottom > height - pad:
            bottom = height - pad
            top = max(pad, bottom - minimum)
        return width, height, pad, top, bottom, span

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        width, height, pad, top, bottom, span = self._geometry()
        if span >= 0.999:
            return
        radius = max(1, (width - pad * 2) / 2)
        left, right = pad, width - pad
        self.create_line(width / 2, pad, width / 2, height - pad,
                         fill=self.palette.line, width=max(1, theme.px(1, self.scale)))
        color = self.palette.accent if self._hover else self.palette.surface_pressed
        self.create_oval(left, top, left + radius * 2, top + radius * 2, fill=color, outline=color)
        self.create_oval(right - radius * 2, bottom - radius * 2, right, bottom, fill=color, outline=color)
        self.create_rectangle(left + radius, top, right - radius, bottom, fill=color, outline=color)

    def _press(self, event) -> None:
        width, height, pad, top, bottom, span = self._geometry()
        if top <= event.y <= bottom:
            self._drag_offset = event.y - top
        else:
            self._drag_offset = (bottom - top) / 2
            self._drag_to(event.y)

    def _move(self, event) -> None:
        if self._drag_offset is not None:
            self._drag_to(event.y)

    def _drag_to(self, y: int) -> None:
        if self._command is None:
            return
        width, height, pad, top, bottom, span = self._geometry()
        height_thumb = max(1, bottom - top)
        travel = max(1, height - pad * 2 - height_thumb)
        fraction = (y - self._drag_offset - pad) / travel
        fraction = max(0.0, min(1.0 - span, fraction))
        try:
            self._command("moveto", fraction)
        except tk.TclError:
            pass


class ScrollFrame(tk.Frame):
    """A vertical scroller whose body is a normal frame of real widgets."""

    def __init__(self, master, palette: theme.Palette, scale: float = 1.0):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.canvas = tk.Canvas(self, bg=palette.base, highlightthickness=0, bd=0)
        self.bar = ScrollBar(self, palette, scale, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar.pack(side="right", fill="y")
        self.body = tk.Frame(self.canvas, bg=palette.base)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._body_changed)
        self.canvas.bind("<Configure>", self._canvas_changed)
        self.canvas.bind("<Enter>", lambda _event: self._wheel(True))
        self.canvas.bind("<Leave>", lambda _event: self._wheel(False))
        self.bar.bind("<Enter>", lambda _event: self._wheel(True), add="+")
        self.bar.bind("<Leave>", lambda _event: self._wheel(False), add="+")
        self.bar.bind("<MouseWheel>", self._scroll)

    def _body_changed(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _canvas_changed(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)

    def _wheel(self, active: bool) -> None:
        if active:
            self.canvas.bind_all("<MouseWheel>", self._scroll)
        else:
            self.canvas.unbind_all("<MouseWheel>")

    def _scroll(self, event):
        self.canvas.yview_scroll(int(-event.delta / 120), "units")
        return "break"

    def to_top(self) -> None:
        self.canvas.yview_moveto(0)


class InfoBar(tk.Frame):
    """One error line above the page; hidden until the backend reports a failure."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0):
        super().__init__(master, bg=palette.surface)
        self.palette = palette
        self.scale = scale
        self.label = tk.Label(self, text="", bg=palette.surface, fg=palette.danger,
                              font=fonts["text"], anchor="w", justify="left",
                              wraplength=theme.px(640, scale))
        self.label.pack(side="left", fill="x", expand=True, padx=theme.px(14, scale),
                        pady=theme.px(10, scale))
        self.close_button = tk.Button(self, text="\u2715", command=self.hide,
                                      bg=palette.surface, fg=palette.muted, bd=0, relief="flat",
                                      activebackground=palette.surface_hover,
                                      activeforeground=palette.text, cursor="hand2",
                                      font=fonts["small"])
        self.close_button.pack(side="right", padx=theme.px(10, scale))

    def show(self, message: str) -> None:
        self.label.configure(text=message)
        if not self.winfo_manager():
            self.pack(fill="x", pady=(0, theme.px(12, self.scale)))

    def hide(self) -> None:
        self.label.configure(text="")
        self.pack_forget()


class Expander(tk.Frame):
    """A disclosure header and its body, drawn with the same card edge as the rest."""

    def __init__(self, master, title: str, palette: theme.Palette, fonts, scale: float = 1.0,
                 on_toggle=None):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.scale = scale
        self._on_toggle = on_toggle
        self._open = True
        self._title = title
        self._hover = False
        self.header = tk.Frame(self, bg=palette.surface, cursor="hand2", takefocus=True,
                               highlightthickness=theme.px(1, scale),
                               highlightbackground=palette.line, highlightcolor=palette.accent)
        self.header.pack(fill="x")
        self.title_label = tk.Label(self.header, text=title, anchor="w",
                                    bg=palette.surface, fg=palette.text,
                                    font=fonts["text"], cursor="hand2")
        self.title_label.pack(side="left", padx=(theme.px(18, scale), 0),
                              pady=theme.px(12, scale))
        self.chevron = tk.Label(self.header, text="\u25be", anchor="e",
                                bg=palette.surface, fg=palette.muted,
                                font=fonts["text"], cursor="hand2")
        self.chevron.pack(side="right", padx=(0, theme.px(18, scale)))
        for widget in (self.header, self.title_label, self.chevron):
            widget.bind("<Button-1>", self._clicked, add="+")
            widget.bind("<Enter>", lambda _event: self._hover_in(), add="+")
            widget.bind("<Leave>", lambda _event: self._hover_out(), add="+")
        self.header.bind("<space>", self._clicked, add="+")
        self.header.bind("<Return>", self._clicked, add="+")
        self.header.bind("<FocusIn>", lambda _event: self._focus(True), add="+")
        self.header.bind("<FocusOut>", lambda _event: self._focus(False), add="+")
        self.body = tk.Frame(self, bg=palette.base)
        self.body.pack(fill="x", padx=theme.px(18, scale), pady=(theme.px(10, scale), 0))

    def _clicked(self, _event=None) -> str:
        self.toggle()
        return "break"

    def _hover_in(self) -> None:
        self._hover = True
        self.header.configure(bg=self.palette.surface_hover)
        self.title_label.configure(bg=self.palette.surface_hover)
        self.chevron.configure(bg=self.palette.surface_hover)

    def _hover_out(self) -> None:
        self._hover = False
        self.header.configure(bg=self.palette.surface)
        self.title_label.configure(bg=self.palette.surface)
        self.chevron.configure(bg=self.palette.surface)

    def _focus(self, focused: bool) -> None:
        self.header.configure(highlightbackground=self.palette.accent if focused
                              else self.palette.line)

    def toggle(self) -> None:
        self._open = not self._open
        if self._open:
            self.body.pack(fill="x", padx=theme.px(18, self.scale),
                           pady=(theme.px(10, self.scale), 0))
            self.chevron.configure(text="\u25be")
        else:
            self.body.pack_forget()
            self.chevron.configure(text="\u25b8")
        if self._on_toggle is not None:
            self._on_toggle()

    @property
    def open(self) -> bool:
        return self._open
