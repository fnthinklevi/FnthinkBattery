"""Small widget kit shared by the settings pages.

Every control is a real tkinter widget so each one has its own window handle;
the accessibility bridge planned for PR3 needs that. Styling is flat here -
rounded corners, shadows and transitions belong to the effects pass.
"""
from __future__ import annotations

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


class Card(tk.Frame):
    """A titled surface with an optional hint and one control on the right."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 title: str = "", hint: str = "", control: tk.Widget | None = None):
        super().__init__(master, bg=palette.surface)
        self.palette = palette
        self.scale = scale
        pad = theme.px(16, scale)
        self.columnconfigure(0, weight=1)

        text = tk.Frame(self, bg=palette.surface)
        text.grid(row=0, column=0, sticky="w", padx=(pad, theme.px(12, scale)), pady=pad)
        self.title_label = tk.Label(text, text=title, bg=palette.surface, fg=palette.text,
                                    font=fonts["text"], anchor="w", justify="left")
        self.title_label.pack(anchor="w")
        self.hint_label = tk.Label(text, text=hint, bg=palette.surface, fg=palette.muted,
                                   font=fonts["small"], anchor="w", justify="left",
                                   wraplength=theme.px(460, scale))
        if hint:
            self.hint_label.pack(anchor="w", pady=(theme.px(3, scale), 0))

        self.control_slot = tk.Frame(self, bg=palette.surface)
        self.control_slot.grid(row=0, column=1, sticky="e", padx=(0, pad), pady=pad)
        if control is not None:
            control.pack()

    def set_title(self, text: str) -> None:
        self.title_label.configure(text=text)

    def set_hint(self, text: str) -> None:
        self.hint_label.configure(text=text)
        if text and not self.hint_label.winfo_manager():
            self.hint_label.pack(anchor="w", pady=(theme.px(3, self.scale), 0))
        elif not text and self.hint_label.winfo_manager():
            self.hint_label.pack_forget()


class Section(tk.Label):
    def __init__(self, master, text: str, palette: theme.Palette, fonts, scale: float = 1.0):
        super().__init__(master, text=text, bg=palette.base, fg=palette.muted,
                         font=fonts["label"], anchor="w")
        self.configure(pady=theme.px(2, scale))


class ActionButton(tk.Button):
    def __init__(self, master, text: str, command, palette: theme.Palette, fonts, scale: float = 1.0):
        super().__init__(master, text=text, command=command, bg=palette.surface_hover,
                         fg=palette.text, activebackground=palette.surface_pressed,
                         activeforeground=palette.text, disabledforeground=palette.muted,
                         relief="flat", bd=0, padx=theme.px(14, scale), pady=theme.px(6, scale),
                         font=fonts["text"], cursor="hand2", takefocus=True,
                         highlightthickness=theme.px(1, scale),
                         highlightbackground=palette.surface_hover,
                         highlightcolor=palette.accent)
        self.palette = palette
        self.scale = scale

    def set_text(self, text: str) -> None:
        self.configure(text=text)


class Toggle(tk.Canvas):
    """A switch drawn on its own canvas; Space and Return flip it when focused."""

    def __init__(self, master, value: bool = False, on_change=None,
                 palette: theme.Palette | None = None, scale: float = 1.0):
        self.palette = palette or theme.DARK
        self.scale = scale
        self.width = theme.px(40, scale)
        self.height = theme.px(22, scale)
        super().__init__(master, width=self.width, height=self.height,
                         bg=master.cget("bg"), highlightthickness=0, bd=0, takefocus=True)
        self._value = bool(value)
        self._on_change = on_change
        self.bind("<Button-1>", self._clicked)
        self.bind("<space>", self._clicked)
        self.bind("<Return>", self._clicked)
        self.bind("<FocusIn>", lambda _event: self._draw())
        self.bind("<FocusOut>", lambda _event: self._draw())
        self._draw()

    @property
    def value(self) -> bool:
        return self._value

    def set(self, value: bool) -> None:
        value = bool(value)
        if value != self._value:
            self._value = value
            self._draw()

    def _clicked(self, _event=None):
        self._value = not self._value
        self._draw()
        if self._on_change is not None:
            self._on_change(self._value)
        return "break"

    def _draw(self) -> None:
        self.delete("all")
        p = self.palette
        radius = self.height / 2
        light = _luminance(p.base) > 0.5
        track = p.accent if self._value else ("#b0b0b0" if light else "#8a8a8a")
        self.create_oval(0, 0, self.height, self.height, fill=track, outline=track)
        self.create_oval(self.width - self.height, 0, self.width, self.height,
                         fill=track, outline=track)
        self.create_rectangle(radius, 0, self.width - radius, self.height,
                              fill=track, outline=track)
        inset = theme.px(3, self.scale)
        thumb = self.height - inset * 2
        left = self.width - self.height + inset if self._value else inset
        color = "#ffffff" if self._value else "#f2f2f2"
        self.create_oval(left, inset, left + thumb, inset + thumb, fill=color, outline=color)
        if self.focus_get() is self:
            self.create_rectangle(1, 1, self.width - 1, self.height - 1,
                                  outline=p.text, width=1, dash=(2, 2))


class Choice(tk.Menubutton):
    """A drop-down built from a real button and menu, so colours apply everywhere."""

    def __init__(self, master, palette: theme.Palette, fonts, scale: float = 1.0,
                 on_change=None, width: int = 20):
        super().__init__(master, text="", bg=palette.surface_hover, fg=palette.text,
                         activebackground=palette.surface_pressed, activeforeground=palette.text,
                         relief="flat", bd=0, padx=theme.px(12, scale), pady=theme.px(6, scale),
                         font=fonts["text"], anchor="w", cursor="hand2", takefocus=True,
                         width=width, highlightthickness=theme.px(1, scale),
                         highlightbackground=palette.surface_hover,
                         highlightcolor=palette.accent)
        self.palette = palette
        self.scale = scale
        self._on_change = on_change
        self._values: list = []
        self._labels: list[str] = []
        self._value = None
        self._applying = False
        self._menu = tk.Menu(self, tearoff=False, bg=palette.surface, fg=palette.text,
                             activebackground=palette.accent, activeforeground=palette.on_accent,
                             font=fonts["text"], bd=0)
        self.configure(menu=self._menu)

    @property
    def value(self):
        return self._value

    def set_options(self, options, value=None) -> None:
        """options: iterable of (value, label). Keeps the current value if present."""
        pairs = list(options)
        values = [pair[0] for pair in pairs]
        labels = [pair[1] for pair in pairs]
        if values == self._values and labels == self._labels:
            if value is not None:
                self.set_value(value)
            return
        self._values, self._labels = values, labels
        self._menu.delete(0, "end")
        for index, label in enumerate(labels):
            self._menu.add_radiobutton(label=label, value=index, variable=self._index_var(),
                                       command=lambda i=index: self._picked(i))
        if value is None:
            value = self._value
        self.set_value(value)

    def _index_var(self):
        if not hasattr(self, "_index"):
            self._index = tk.IntVar(master=self, value=-1)
        return self._index

    def set_value(self, value) -> None:
        self._value = value
        index = self._match(value)
        self._applying = True
        try:
            self._index_var().set(index)
            self.configure(text=self._labels[index] if index >= 0 else "")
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
        self._value = self._values[index]
        self.configure(text=self._labels[index])
        if not self._applying and self._on_change is not None:
            self._on_change(self._value)


class ScrollFrame(tk.Frame):
    """A vertical scroller whose body is a normal frame of real widgets."""

    def __init__(self, master, palette: theme.Palette, scale: float = 1.0):
        super().__init__(master, bg=palette.base)
        self.palette = palette
        self.canvas = tk.Canvas(self, bg=palette.base, highlightthickness=0, bd=0)
        self.bar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview,
                                width=theme.px(10, scale), troughcolor=palette.base,
                                bg=palette.surface_hover, activebackground=palette.surface_pressed,
                                relief="flat", bd=0)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar.pack(side="right", fill="y")
        self.body = tk.Frame(self.canvas, bg=palette.base)
        self._window = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._body_changed)
        self.canvas.bind("<Configure>", self._canvas_changed)
        self.canvas.bind("<Enter>", lambda _event: self._wheel(True))
        self.canvas.bind("<Leave>", lambda _event: self._wheel(False))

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
    def __init__(self, master, title: str, palette: theme.Palette, fonts, scale: float = 1.0,
                 on_toggle=None):
        super().__init__(master, bg=palette.base)
        self.scale = scale
        self._on_toggle = on_toggle
        self.header = tk.Button(self, text="\u25be  " + title, anchor="w",
                                command=self.toggle, bg=palette.surface, fg=palette.text,
                                activebackground=palette.surface_hover, activeforeground=palette.text,
                                relief="flat", bd=0, padx=theme.px(16, scale),
                                pady=theme.px(10, scale), font=fonts["text"], cursor="hand2")
        self.header.pack(fill="x")
        self.body = tk.Frame(self, bg=palette.base)
        self.body.pack(fill="x", padx=theme.px(16, scale), pady=(theme.px(8, scale), 0))
        self._open = True
        self._title = title

    def toggle(self) -> None:
        self._open = not self._open
        if self._open:
            self.body.pack(fill="x", padx=theme.px(16, self.scale), pady=(theme.px(8, self.scale), 0))
            self.header.configure(text="\u25be  " + self._title)
        else:
            self.body.pack_forget()
            self.header.configure(text="\u25b8  " + self._title)
        if self._on_toggle is not None:
            self._on_toggle()

    @property
    def open(self) -> bool:
        return self._open
