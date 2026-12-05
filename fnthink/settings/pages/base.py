"""Shared plumbing for the six settings pages."""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..widgets import ActionButton, Card, Expander, InfoBar, ScrollFrame, Section, Choice, Toggle, format_text


class PageContext:
    """Everything a page may touch; pages never reach into the window itself."""

    def __init__(self, window, parent):
        self.window = window
        self.parent = parent
        self.client = window.client
        self.palette = window.palette
        self.fonts = window.fonts
        self.scale = window.scale

    @property
    def state(self) -> dict:
        return self.client.state or {}

    @property
    def selected_device_key(self):
        return self.window.selected_device_key

    def tr(self, key: str, **values) -> str:
        return format_text(self.window.text(key), **values)

    def setting(self, key: str, default=None):
        settings = self.state.get("settings")
        if isinstance(settings, dict) and key in settings:
            return settings[key]
        return default

    def command(self, name: str, args: dict | None = None) -> int:
        return self.client.command(name, args or {})

    def options(self, name: str) -> list[tuple]:
        result = []
        for item in (self.state.get("options") or {}).get(name, []):
            if isinstance(item, dict):
                result.append((item.get("value"), str(item.get("label", ""))))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                result.append((item[0], str(item[1])))
        return result

    def threshold_options(self, extra=None) -> list[tuple]:
        options = self.options("thresholds")
        if extra is not None and all(value != extra for value, _label in options):
            options.append((extra, self.tr("choice.off") if extra == 0 else "%d%%" % extra))
        return options


class Page:
    id = "general"

    def __init__(self, ctx: PageContext):
        self.ctx = ctx
        self.state: dict = ctx.state
        self._applying = False
        self.frame = tk.Frame(ctx.parent, bg=ctx.palette.base)
        self.scroll = ScrollFrame(self.frame, ctx.palette, ctx.scale)
        self.scroll.pack(fill="both", expand=True)
        self.info = InfoBar(self.scroll.body, ctx.palette, ctx.fonts, ctx.scale)
        self.body = tk.Frame(self.scroll.body, bg=ctx.palette.base)
        self.body.pack(fill="both", expand=True, padx=theme.px(theme.PAD, ctx.scale),
                       pady=(theme.px(8, ctx.scale), theme.px(theme.PAD, ctx.scale)))
        self.build()

    # ---------------- building blocks

    def build(self) -> None:
        raise NotImplementedError

    def apply(self, state: dict) -> None:
        self.state = state
        self._applying = True
        try:
            self.apply_toggles()
        finally:
            self._applying = False

    def show_error(self, message: str) -> None:
        self.info.show(message)

    def on_hide(self) -> None:
        """Called before another page replaces this one; pages stop background work."""

    def section(self, key: str) -> Section:
        section = Section(self.body, self.ctx.tr(key), self.ctx.palette, self.ctx.fonts, self.ctx.scale)
        section.pack(fill="x", pady=(theme.px(14, self.ctx.scale), theme.px(4, self.ctx.scale)))
        return section

    def card(self, title: str, control=None, hint: str = "") -> Card:
        card = Card(self.body, self.ctx.palette, self.ctx.fonts, self.ctx.scale,
                    title=title, hint=hint)
        card.pack(fill="x", pady=(0, theme.px(6, self.ctx.scale)))
        if control is not None:
            widget = control(card.control_slot) if callable(control) else control
            if widget is not None and widget.master is card.control_slot:
                widget.pack()
        return card

    def button(self, text: str, command, parent=None) -> ActionButton:
        return ActionButton(parent or self.body, text, command, self.ctx.palette, self.ctx.fonts, self.ctx.scale)

    def toggle(self, value: bool, on_change, parent=None) -> Toggle:
        return Toggle(parent or self.body, value=value, on_change=self._guard(on_change),
                      palette=self.ctx.palette, scale=self.ctx.scale)

    def choice(self, options, value, on_change, width: int = 22, parent=None) -> Choice:
        widget = Choice(parent or self.body, self.ctx.palette, self.ctx.fonts, self.ctx.scale,
                        on_change=self._guard(on_change), width=width)
        widget.set_options(options, value)
        return widget

    def _guard(self, callback):
        def guarded(value):
            if not self._applying:
                callback(value)
        return guarded

    # ---------------- common page patterns

    def global_toggle(self, key: str, label: str | None = None, hint: str = "") -> Card:
        card = self.card(self.ctx.tr(label or "preferences." + key),
                         hint=self.ctx.tr(hint) if hint else "")
        toggle = self.toggle(bool(self.ctx.setting(key)),
                             lambda value: self.ctx.command("setGlobal", {"key": key, "value": value}),
                             parent=card.control_slot)
        toggle.pack()
        self._bind_toggle(toggle, key)
        return card

    def _bind_toggle(self, toggle: Toggle, key: str) -> None:
        self._toggle_bindings = getattr(self, "_toggle_bindings", [])
        self._toggle_bindings.append((toggle, key))

    def apply_toggles(self) -> None:
        for toggle, key in getattr(self, "_toggle_bindings", []):
            toggle.set(bool(self.ctx.setting(key)))

    def apply_error(self, error: str) -> None:
        if error:
            self.info.show(self.ctx.tr("settings.error", error=error))
        else:
            self.info.hide()
