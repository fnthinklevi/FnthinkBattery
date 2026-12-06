"""Small widget kit shared by the settings pages.

Every control is a real tkinter widget so each one has its own window handle;
the accessibility bridge planned for PR3 needs that. Styling is flat here -
rounded corners, shadows and transitions belong to the effects pass.
"""
from __future__ import annotations

import math
import os
import tkinter as tk

from . import theme

try:
    from PIL import Image as _PILImage
    from PIL import ImageDraw as _PILImageDraw
    from PIL import ImageFont as _PILImageFont
    from PIL import ImageTk as _PILImageTk
except Exception:  # Pillow is optional for the settings preview harness.
    _PILImage = _PILImageDraw = _PILImageFont = _PILImageTk = None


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
    fill = options.pop("fill", "")
    outline = options.pop("outline", "")
    width = options.pop("width", 1)
    tags = options.pop("tags", ())
    if options or _PILImage is None:
        polygon_options = {"fill": fill, "outline": outline, "width": width}
        if tags:
            polygon_options["tags"] = tags
        return canvas.create_polygon(_rounded_points(x0, y0, x1, y1, radius), **polygon_options)

    image_width = int(round(x1 - x0))
    image_height = int(round(y1 - y0))
    if image_width <= 0 or image_height <= 0:
        return 0
    key = (image_width, image_height, round(radius), fill, outline, round(width))
    cache = getattr(canvas, "_rounded_photos", None)
    if cache is None:
        cache = {}
        canvas._rounded_photos = cache
    photo = cache.get(key)
    if photo is None:
        try:
            photo = _rounded_photo(image_width, image_height, radius, fill, outline, width)
            photo = _PILImageTk.PhotoImage(photo, master=canvas)
        except Exception:
            photo = False
        cache[key] = photo
    if photo:
        return canvas.create_image(round(x0), round(y0), anchor="nw", image=photo, tags=tags)
    polygon_options = {"fill": fill, "outline": outline, "width": width}
    if tags:
        polygon_options["tags"] = tags
    return canvas.create_polygon(_rounded_points(x0, y0, x1, y1, radius), **polygon_options)


def _rounded_photo(width: int, height: int, radius: float, fill: str, outline: str,
                   line_width: float):
    """Render a rounded rectangle at 4x and downsample it for clean HiDPI edges."""
    factor = 4
    canvas = _PILImage.new("RGBA", (width * factor, height * factor), (0, 0, 0, 0))
    draw = _PILImageDraw.Draw(canvas)
    corner = max(0, min(round(radius * factor), (width * factor) // 2,
                        (height * factor) // 2))
    boxes = [(0, 0, width * factor - 1, height * factor - 1)]
    stroke = max(1, round(line_width * factor)) if outline else 0
    draw.rounded_rectangle(
        boxes[0], radius=corner, fill=fill or None, outline=outline or None,
        width=stroke if outline else 1)
    return canvas.resize((width, height), _PILImage.Resampling.LANCZOS)


def _corner_photo(canvas: tk.Canvas, size: int, base: str, card: str, corner: str):
    """A square corner mask with an anti-aliased quarter-circle edge."""
    cache = getattr(canvas, "_corner_photos", None)
    if cache is None:
        cache = {}
        canvas._corner_photos = cache
    key = (size, base, card, corner)
    photo = cache.get(key)
    if photo is None:
        factor = 4
        pixels = size * factor
        image = _PILImage.new("RGBA", (pixels, pixels), base)
        draw = _PILImageDraw.Draw(image)
        centres = {
            "nw": (pixels, pixels),
            "ne": (0, pixels),
            "sw": (pixels, 0),
            "se": (0, 0),
        }
        centre_x, centre_y = centres[corner]
        draw.ellipse((centre_x - pixels, centre_y - pixels,
                      centre_x + pixels, centre_y + pixels), fill=card)
        photo = _PILImageTk.PhotoImage(
            image.resize((size, size), _PILImage.Resampling.LANCZOS), master=canvas)
        cache[key] = photo
    return photo


def _glyph_photo(canvas: tk.Canvas, glyph: str, size: int, color: str):
    """Rasterise a symbol glyph at 4x so Canvas text fringing does not show."""
    cache = getattr(canvas, "_glyph_photos", None)
    if cache is None:
        cache = {}
        canvas._glyph_photos = cache
    key = (glyph, size, color)
    cached = cache.get(key)
    if cached is not None:
        return cached
    box = max(12, round(size * 1.7))
    factor = 4
    pixels = box * factor
    image = _PILImage.new("RGBA", (pixels, pixels), (0, 0, 0, 0))
    draw = _PILImageDraw.Draw(image)
    font = None
    for filename in ("seguisym.ttf", "segoeui.ttf"):
        path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", filename)
        if not os.path.isfile(path):
            continue
        candidate = _PILImageFont.truetype(path, max(8, round(size * factor)))
        if candidate.getmask(glyph).getbbox():
            font = candidate
            break
    if font is None:
        cache[key] = False
        return False
    draw.text((pixels / 2, pixels / 2), glyph, font=font, fill=color, anchor="mm")
    if image.getbbox() is None:
        cache[key] = False
        return False
    result = _PILImageTk.PhotoImage(
        image.resize((box, box), _PILImage.Resampling.LANCZOS), master=canvas)
    cache[key] = (result, box)
    return cache[key]


def _draw_glyph(canvas: tk.Canvas, x: float, y: float, glyph: str, size: int,
                color: str, font=None) -> None:
    if _PILImage is not None:
        try:
            photo = _glyph_photo(canvas, glyph, size, color)
            if photo:
                image, box = photo
                canvas.create_image(round(x - box / 2), round(y - box / 2),
                                    anchor="nw", image=image)
                return
        except Exception:
            pass
    canvas.create_text(x, y, text=glyph, font=font, fill=color)


class Card(tk.Frame):
    """A neutral settings row with an optional coloured icon and a right control."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 title: str = "", hint: str = "", control: tk.Widget | None = None,
                 radius: int | None = None, icon: str = "", tint: str = ""):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.scale = scale
        source_radius = radius if radius is not None else theme.CARD_RADIUS
        self._radius = 0 if source_radius == 0 else theme.px(source_radius, scale)
        self.inner = tk.Frame(self, bg=palette.card)
        self.inner.pack(fill="both", expand=True)
        self.border = self.inner
        self.inner.columnconfigure(0, weight=1)
        pad = theme.px(14, scale)
        vpad = theme.px(12, scale)

        self.lead = tk.Frame(self.inner, bg=palette.card)
        self.lead.grid(row=0, column=0, sticky="nsew", padx=(pad, theme.px(10, scale)),
                       pady=(vpad, 0 if hint else vpad))
        self.lead.columnconfigure(1, weight=1)
        self._has_icon = bool(icon)
        if icon:
            tile = tk.Canvas(self.lead, width=theme.px(28, scale), height=theme.px(28, scale),
                             bg=palette.card, highlightthickness=0, bd=0)
            tile.grid(row=0, column=0, rowspan=2, padx=(0, theme.px(10, scale)))
            _rounded(tile, 1, 1, theme.px(27, scale), theme.px(27, scale), theme.px(7, scale),
                     fill=tint or palette.accent, outline="")
            _draw_glyph(tile, theme.px(14, scale), theme.px(14, scale), icon,
                        theme.px(theme.FONT_TEXT * 1.5, scale), "#ffffff", fonts["text"])

        text = tk.Frame(self.lead, bg=palette.card)
        text.grid(row=0, column=1, sticky="w")
        text.columnconfigure(0, weight=1)
        self.title_label = tk.Label(text, text=title, bg=palette.card, fg=palette.text,
                                    font=fonts.get("row", fonts["head"]), anchor="w", justify="left")
        self.title_label.pack(anchor="w")
        self.hint_label = tk.Label(self.inner, text=hint, bg=palette.card, fg=palette.muted,
                                   font=fonts["small"], anchor="w", justify="left",
                                   wraplength=theme.px(560, scale))
        if hint:
            self.hint_label.grid(row=1, column=0, columnspan=2, sticky="w",
                                 padx=(pad + (theme.px(38, scale) if icon else 0), pad),
                                 pady=(theme.px(3, scale), theme.px(10, scale)))

        self.control_slot = tk.Frame(self.inner, bg=palette.card)
        self.control_slot.grid(row=0, column=1, sticky="e", padx=(0, pad),
                               pady=theme.px(10, scale))
        if control is not None:
            control.pack()

        self._corners = {}
        self._corner_photos = {}
        if self._radius > 0:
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

    def enable_divider(self) -> None:
        """Draw the hairline that separates this row from the one above it."""
        if getattr(self, "_divider", None) is not None:
            return
        self._divider = tk.Frame(self, bg=self.palette.line, height=theme.px(1, self.scale))
        self._divider.pack(fill="x", padx=theme.px(14, self.scale), before=self.inner)

    def _wrap_hint(self, _event=None) -> None:
        width = self.winfo_width() - theme.px(32, self.scale)
        icon = theme.px(38, self.scale) if getattr(self, "_has_icon", False) else 0
        available = max(theme.px(160, self.scale), width - icon)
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
        if _PILImageTk is not None:
            try:
                photo = _corner_photo(canvas, radius, self.palette.base,
                                      self.palette.card, corner)
                self._corner_photos[corner] = photo
                canvas.create_image(0, 0, anchor="nw", image=photo)
                return
            except Exception:
                pass
        boxes = {
            "nw": (0, 0, radius * 2, radius * 2),
            "ne": (-radius, 0, radius, radius * 2),
            "sw": (0, -radius, radius * 2, radius),
            "se": (-radius, -radius, radius, radius),
        }
        canvas.create_oval(*boxes[corner], fill=self.palette.card,
                           outline=self.palette.card, width=1)

    def _place_corners(self, _event=None) -> None:
        if not self.winfo_exists():
            self._corner_job = None
            return
        self._corner_job = None
        if self._radius <= 0 or not self._corners:
            return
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
            self.hint_label.grid(row=1, column=0, columnspan=2, sticky="w",
                                 padx=(theme.px(14, self.scale)
                                       + (theme.px(38, self.scale) if self._has_icon else 0),
                                       theme.px(14, self.scale)),
                                 pady=(theme.px(3, self.scale), theme.px(10, self.scale)))
        elif not text and self.hint_label.winfo_manager():
            self.hint_label.grid_remove()
        if text:
            self.lead.grid_configure(pady=(theme.px(12, self.scale), 0))
        else:
            self.lead.grid_configure(pady=theme.px(12, self.scale))


class CardGroup(tk.Frame):
    """One rounded card that owns several setting rows and their hairlines."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.scale = scale
        self.radius = theme.px(theme.CARD_RADIUS, scale)
        self.inner = tk.Frame(self, bg=palette.card)
        self.inner.pack(fill="both", expand=True)
        self.rows: list[Card] = []
        self._corners = {}
        self._corner_photos = {}
        for corner in ("nw", "ne", "sw", "se"):
            canvas = tk.Canvas(self, width=self.radius, height=self.radius,
                               bg=palette.base, highlightthickness=0, bd=0)
            canvas.place(x=0, y=0, width=self.radius, height=self.radius)
            self._corners[corner] = canvas
            self._paint_corner(canvas, corner)
            tk.Misc.lift(canvas)
        self.bind("<Configure>", self._place_corners, add="+")
        self._corner_job = None
        self.bind("<Destroy>", self._cancel_corner_job, add="+")

    def add(self, card: Card) -> None:
        if self.rows:
            card.enable_divider()
        card.pack(fill="x")
        self.rows.append(card)
        self._place_corners()

    def _paint_corner(self, canvas: tk.Canvas, corner: str) -> None:
        radius = self.radius
        canvas.delete("all")
        if _PILImageTk is not None:
            try:
                photo = _corner_photo(canvas, radius, self.palette.base,
                                      self.palette.card, corner)
                self._corner_photos[corner] = photo
                canvas.create_image(0, 0, anchor="nw", image=photo)
                return
            except Exception:
                pass
        boxes = {
            "nw": (0, 0, radius * 2, radius * 2),
            "ne": (-radius, 0, radius, radius * 2),
            "sw": (0, -radius, radius * 2, radius),
            "se": (-radius, -radius, radius, radius),
        }
        canvas.create_oval(*boxes[corner], fill=self.palette.card,
                           outline=self.palette.card, width=1)

    def _cancel_corner_job(self, _event=None) -> None:
        job = getattr(self, "_corner_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
            self._corner_job = None

    def _place_corners(self, _event=None) -> None:
        if not self.winfo_exists():
            self._corner_job = None
            return
        self._corner_job = None
        width, height = self.winfo_width(), self.winfo_height()
        radius = self.radius
        positions = {
            "nw": (0, 0), "ne": (width - radius, 0),
            "sw": (0, height - radius), "se": (width - radius, height - radius),
        }
        for corner, (x, y) in positions.items():
            self._corners[corner].place(x=x, y=y, width=radius, height=radius)
            tk.Misc.lift(self._corners[corner])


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
        super().__init__(master, text=text, bg=palette.base, fg=palette.muted,
                         font=fonts["small"], anchor="w")
        self.configure(pady=theme.px(2, scale))


class ActionButton(tk.Canvas):
    """A small, fully drawn button with real rounded corners.

    Tk's native Button is a square Windows control; drawing it on a Canvas is
    the only way to keep the same radius and hover colour as the rest of the
    settings surface.
    """

    def __init__(self, master, text: str, command, palette: theme.Palette, fonts,
                 scale: float = 1.0, variant: str = "secondary"):
        self.variant = variant
        self.palette = palette
        self.scale = scale
        self._font = fonts["text"]
        self._command = command
        self._text = str(text)
        self._state = "normal"
        if variant == "primary":
            background, foreground = palette.accent, palette.on_accent
            hover, pressed = palette.accent_hover, palette.accent_hover
        elif variant == "ghost":
            background, foreground = palette.card, palette.accent
            hover, pressed = palette.surface_hover, palette.surface_pressed
        else:
            background, foreground = palette.surface_hover, palette.text
            hover, pressed = palette.surface_pressed, palette.surface_pressed
        self._background = background
        self._foreground = foreground
        self._hover = hover
        self._pressed = pressed
        self._pad_x = theme.px(14, scale)
        self._height = max(theme.px(30, scale),
                           self._font.metrics("linespace") + theme.px(14, scale))
        self._hovering = False
        self._pressed_visual = False
        super().__init__(master, width=self._measure(), height=self._height,
                         bg=master.cget("bg"), highlightthickness=0, bd=0,
                         takefocus=True, cursor="hand2")
        self.bind("<ButtonPress-1>", lambda _event: self._set_pressed(True), add="+")
        self.bind("<ButtonRelease-1>", lambda _event: self._set_pressed(False), add="+")
        self.bind("<Button-1>", self._clicked)
        self.bind("<space>", self._clicked)
        self.bind("<Return>", self._clicked)
        self.bind("<Enter>", lambda _event: self._set_hover(True), add="+")
        self.bind("<Leave>", lambda _event: self._set_hover(False), add="+")
        self.bind("<FocusIn>", lambda _event: self._draw(), add="+")
        self.bind("<FocusOut>", lambda _event: self._draw(), add="+")
        self.bind("<Configure>", lambda _event: self._draw(), add="+")
        self._draw()

    def _measure(self) -> int:
        return max(theme.px(62, self.scale),
                   self._font.measure(self._text) + self._pad_x * 2)

    def _apply_text(self) -> None:
        width = self._measure()
        super().configure(width=width)
        self._draw()

    def configure(self, **kwargs):
        text = kwargs.pop("text", None)
        state = kwargs.pop("state", None)
        command = kwargs.pop("command", None)
        if command is not None:
            self._command = command
        if text is not None:
            self._text = str(text)
            self._apply_text()
        if state is not None:
            self._state = str(state)
            self.configure(cursor="arrow" if self._state == "disabled" else "hand2")
            self._draw()
        if kwargs:
            return super().configure(**kwargs)
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        return super().cget(key)

    def invoke(self):
        if self._state == "disabled":
            return None
        if self._command is not None:
            return self._command()
        return None

    def set_text(self, text: str) -> None:
        self._text = str(text)
        self._apply_text()

    def _clicked(self, _event=None):
        if self._state == "disabled":
            return "break"
        self.invoke()
        return "break"

    def _set_hover(self, hovering: bool) -> None:
        self._hovering = hovering
        self._draw()

    def _set_pressed(self, pressed: bool) -> None:
        self._pressed_visual = pressed
        self._draw()

    def _draw(self) -> None:
        if not self.winfo_exists():
            return
        self.delete("all")
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        width = max(self._measure(), self.winfo_width())
        height = max(px(1), self.winfo_height()) if self.winfo_height() > 1 else self._height
        disabled = self._state == "disabled"
        if disabled:
            fill = self._background
            text = p.muted
        elif self._pressed_visual:
            fill = self._pressed
            text = self._foreground
        elif self._hovering:
            fill = self._hover
            text = self._foreground
        else:
            fill = self._background
            text = self._foreground
        radius = px(7)
        _rounded(self, 1, 1, width - 1, height - 1, radius, fill=fill, outline="")
        self.create_text(width / 2, height / 2, text=self._text, font=self._font,
                         fill=text, anchor="center")
        if self.focus_get() is self and not disabled:
            _rounded(self, 1, 1, width - 1, height - 1, radius, fill="",
                     outline=p.accent, width=px(1))


class Toggle(tk.Canvas):
    """A switch drawn on its own canvas; Space and Return flip it when focused.

    The thumb eases between the two ends instead of teleporting. The command is
    still sent immediately, so a click never waits for the animation.
    """

    def __init__(self, master, value: bool = False, on_change=None,
                 palette: theme.Palette | None = None, scale: float = 1.0):
        self.palette = palette or theme.DARK
        self.scale = scale
        self.width = theme.px(34, scale)
        self.height = theme.px(20, scale)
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
        track = p.accent if self._value else off
        _rounded(self, 1, 1, self.width - 1, self.height - 1, radius,
                 fill=track, outline="")
        inset = theme.px(3, self.scale)
        thumb = self.height - inset * 2
        travel = self.width - self.height
        left = inset + travel * self._position
        color = "#ffffff" if self._value else ("#f5f7fb" if not light else "#ffffff")
        _rounded(self, left, inset, left + thumb, inset + thumb, thumb / 2,
                 fill=color, outline="")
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
            self.configure(bg=self.palette.card)
        self.canvas = tk.Canvas(self, width=self.width, height=self.height,
                                bg=self._key if self._transparent else self.palette.card,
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
                     fill=p.card, outline=p.line, width=1)
        else:
            cv.create_rectangle(0, 0, self.width, self.height, fill=p.card, outline=p.line)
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
        self._request_width = max(theme.px(156, scale), theme.px(width * 8 + 28, scale))
        super().__init__(master, width=self._request_width, height=theme.px(30, scale),
                         bg=palette.card, highlightthickness=0, bd=0,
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
        if self._hover or self._open or focused:
            _rounded(self, px(1), px(1), width - px(1), height - px(1), px(8),
                     fill=p.surface_hover, outline=p.accent if focused or self._open else "")
        text = self._label
        available = width - px(38)
        if self._font.measure(text) > available:
            text = self._ellipsis(text, available)
        self.create_text(width - px(24), height / 2, text=text, anchor="e",
                         font=self._font, fill=p.text if self._hover or self._open else p.muted)
        self.create_text(width - px(10), height / 2, text="\u203a", anchor="e",
                         font=self._font, fill=p.muted)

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
        _rounded(self, left, top, right, bottom, radius, fill=color, outline="")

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


class SearchField(tk.Canvas):
    """A rounded search field that filters the navigation, not a fake ornament."""

    HEIGHT = 36

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 placeholder: str = "Search", on_change=None):
        self.palette = palette
        self.scale = scale
        self._font = fonts["text"]
        self._placeholder = placeholder
        self._on_change = on_change
        self._hint = None
        super().__init__(master, height=theme.px(self.HEIGHT, scale), bg=master.cget("bg"),
                         highlightthickness=0, bd=0, takefocus=False)
        self.var = tk.StringVar()
        self.entry = tk.Entry(self, textvariable=self.var, bg=palette.surface_hover,
                              fg=palette.text, insertbackground=palette.text,
                              relief="flat", bd=0, font=self._font, highlightthickness=0)
        self._window = self.create_window(theme.px(36, scale), theme.px(20, scale),
                                          anchor="w", window=self.entry,
                                          width=theme.px(120, scale), height=theme.px(26, scale))
        self._hint = tk.Label(self, text=placeholder, bg=palette.surface_hover,
                              fg=palette.muted, font=self._font, anchor="w")
        self._hint.bind("<Button-1>", lambda _event: self.entry.focus_set(), add="+")
        self._hint.place(x=theme.px(38, scale), rely=0.5, anchor="w")
        self.bind("<Configure>", self._draw, add="+")
        self.bind("<Button-1>", lambda _event: self.entry.focus_set(), add="+")
        self.entry.bind("<FocusIn>", lambda _event: self._draw(), add="+")
        self.entry.bind("<FocusOut>", lambda _event: self._draw(), add="+")
        self.entry.bind("<Escape>", lambda _event: self.var.set(""), add="+")
        self.var.trace_add("write", self._changed)
        self._draw()

    def get(self) -> str:
        return self.var.get()

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self._hint.configure(text=text)
        self._draw()

    def _changed(self, *_args) -> None:
        self._draw()
        if self._on_change is not None:
            self._on_change(self.var.get())

    def _draw(self, _event=None) -> None:
        if not self.winfo_exists():
            return
        self.delete("chrome")
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        width = max(px(120), self.winfo_width())
        height = max(px(30), self.winfo_height())
        focused = self.focus_get() is self.entry
        _rounded(self, px(1), px(1), width - px(1), height - px(1), px(10),
                 fill=p.surface_hover, outline=p.accent if focused else "", width=px(1),
                 tags="chrome")
        centre_y = height / 2
        _rounded(self, px(14), centre_y - px(6), px(26), centre_y + px(6), px(6),
                 fill="", outline=p.muted, width=px(1.5), tags="chrome")
        self.create_line(px(25), centre_y + px(5), px(30), centre_y + px(10),
                         fill=p.muted, width=px(1.5), tags="chrome")
        self.coords(self._window, px(36), height / 2)
        self.itemconfigure(self._window, width=max(px(60), width - px(48)),
                           height=px(26))
        if not self.var.get():
            self._hint.place(x=px(38), rely=0.5, anchor="w")
            self._hint.lift()
        else:
            self._hint.place_forget()
        self.tag_raise(self._window)

    def focus_set(self):
        self.entry.focus_set()
        return "break"


class Expander(tk.Frame):
    """A disclosure header and its body, drawn with the same card edge as the rest."""

    HEIGHT = 40

    def __init__(self, master, title: str, palette: theme.Palette, fonts, scale: float = 1.0,
                 on_toggle=None, icon: str = "\u25a0", tint: str = "", *, open: bool = False):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.fonts = fonts
        self.scale = scale
        self._on_toggle = on_toggle
        self._open = bool(open)
        self._title = title
        self._icon = icon
        self._tint = tint or palette.accent
        self._hover = False
        self.header = tk.Canvas(self, height=theme.px(self.HEIGHT, scale), bg=palette.base,
                                highlightthickness=0, bd=0, takefocus=True, cursor="hand2")
        self.header.pack(fill="x")
        self.header.bind("<Configure>", lambda _event: self._paint(), add="+")
        self.header.bind("<Button-1>", self._clicked, add="+")
        self.header.bind("<space>", self._clicked, add="+")
        self.header.bind("<Return>", self._clicked, add="+")
        self.header.bind("<Enter>", lambda _event: self._hover_in(), add="+")
        self.header.bind("<Leave>", lambda _event: self._hover_out(), add="+")
        self.header.bind("<FocusIn>", lambda _event: self._paint(), add="+")
        self.header.bind("<FocusOut>", lambda _event: self._paint(), add="+")
        self.body = tk.Frame(self, bg=palette.base)
        if self._open:
            self.body.pack(fill="x", pady=(theme.px(4, scale), 0))

    def _clicked(self, _event=None) -> str:
        self.toggle()
        return "break"

    def _hover_in(self) -> None:
        self._hover = True
        self._paint()

    def _hover_out(self) -> None:
        self._hover = False
        self._paint()

    def _paint(self) -> None:
        if not self.header.winfo_exists():
            return
        self.header.delete("all")
        p, px = self.palette, lambda value: theme.px(value, self.scale)
        width = max(px(120), self.header.winfo_width())
        height = max(px(30), self.header.winfo_height())
        focused = self.header.focus_get() is self.header
        _rounded(self.header, px(1), px(1), width - px(1), height - px(1), px(8),
                 fill=p.card if not self._hover else p.surface_hover,
                 outline=p.accent if focused else "", width=px(1))
        tile = px(26)
        tile_x, tile_y = px(12), (height - tile) / 2
        _rounded(self.header, tile_x, tile_y, tile_x + tile, tile_y + tile, px(7),
                 fill=self._tint, outline="")
        _draw_glyph(self.header, tile_x + tile / 2, tile_y + tile / 2, self._icon,
                    theme.px(theme.FONT_TEXT * 1.5, self.scale), "#ffffff",
                    self.fonts["text"])
        self.header.create_text(px(46), height / 2, text=self._title, anchor="w",
                                font=self.fonts["row"], fill=p.text)
        self.header.create_text(width - px(16), height / 2, text="\u25be" if self._open else "\u25b8",
                                anchor="e", font=self.fonts["text"], fill=p.muted)

    def toggle(self) -> None:
        self._open = not self._open
        if self._open:
            self.body.pack(fill="x", pady=(theme.px(4, self.scale), 0))
        else:
            self.body.pack_forget()
        self._paint()
        if self._on_toggle is not None:
            self._on_toggle()

    @property
    def open(self) -> bool:
        return self._open

