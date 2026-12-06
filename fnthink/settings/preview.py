"""The 80 px device preview shared by the Devices and Tray icons pages."""
from __future__ import annotations

import tkinter as tk

from . import theme
from .widgets import Card


class PreviewCard(Card):
    def __init__(self, master, ctx, device_page: bool):
        super().__init__(master, ctx.palette, ctx.fonts, ctx.scale, title="", hint="",
                         icon="\u25c9", tint="#8b5cf6")
        self.ctx = ctx
        self.device_page = device_page
        self._signature = None
        self._request = None
        self._photo = None
        self.title = self.title_label
        self.hint = self.hint_label
        self.image = tk.Label(self.control_slot, bg=ctx.palette.card)
        self.image.pack()
        self.bind("<Configure>", self._wrap, add="+")

    def _wrap(self, _event=None) -> None:
        width = max(200, self.winfo_width() - theme.px(160, self.ctx.scale))
        self.hint.configure(wraplength=width)

    def refresh(self, state: dict) -> None:
        device = None
        key = self.ctx.selected_device_key
        for item in state.get("devices") or []:
            if isinstance(item, dict) and item.get("key") == key:
                device = item
                break
        if self.device_page:
            if device is None:
                self.set_title(self.ctx.tr("settings.preview_unavailable"))
                self.set_hint("")
                self.image.configure(image="")
                self._signature = None
                return
            self.set_title(str(device.get("name") or ""))
            self.set_hint(str(device.get("description") or ""))
            signature = (key, device.get("level"), device.get("charging"), device.get("online"),
                         device.get("lowOverride"), device.get("paused"),
                         bool(state.get("iconLightTaskbar")), self.ctx.setting("low"),
                         self.ctx.setting("ring_style"))
        else:
            self.set_title(self.ctx.tr("settings.preview"))
            self.set_hint(self.ctx.tr("settings.preview_empty" if device else "settings.preview_unavailable"))
            signature = (key,)
        if not key:
            return
        if signature != self._signature:
            self._signature = signature
            self._request = self.ctx.client.preview(key)

    def handle(self, message: dict) -> None:
        if self._request is None or message.get("id") != self._request:
            return
        png = message.get("png")
        if not isinstance(png, str) or not png:
            return
        try:
            photo = tk.PhotoImage(data=png)
        except tk.TclError:
            return
        if photo.width() != 80 or photo.height() != 80:
            return
        self._photo = photo
        self.image.configure(image=photo)
