"""The 80 px device preview shared by the Devices and Tray icons pages."""
from __future__ import annotations

import tkinter as tk

from . import theme


class PreviewCard(tk.Frame):
    def __init__(self, master, ctx, device_page: bool):
        super().__init__(master, bg=ctx.palette.surface)
        self.ctx = ctx
        self.device_page = device_page
        self._signature = None
        self._request = None
        self._photo = None
        pad = theme.px(16, ctx.scale)
        texts = tk.Frame(self, bg=ctx.palette.surface)
        texts.pack(side="left", fill="both", expand=True, padx=(pad, 0), pady=pad)
        self.title = tk.Label(texts, text="", bg=ctx.palette.surface, fg=ctx.palette.text,
                              font=ctx.fonts["head"], anchor="w")
        self.title.pack(fill="x")
        self.hint = tk.Label(texts, text="", bg=ctx.palette.surface, fg=ctx.palette.muted,
                             font=ctx.fonts["small"], anchor="w", justify="left")
        self.hint.pack(fill="x", pady=(theme.px(4, ctx.scale), 0))
        self.image = tk.Label(self, bg=ctx.palette.surface)
        self.image.pack(side="right", padx=pad, pady=pad)
        self.bind("<Configure>", self._wrap)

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
                self.title.configure(text=self.ctx.tr("settings.preview_unavailable"))
                self.hint.configure(text="")
                self.image.configure(image="")
                self._signature = None
                return
            self.title.configure(text=str(device.get("name") or ""))
            self.hint.configure(text=str(device.get("description") or ""))
            signature = (key, device.get("level"), device.get("charging"), device.get("online"),
                         device.get("lowOverride"), device.get("paused"),
                         bool(state.get("iconLightTaskbar")), self.ctx.setting("low"),
                         self.ctx.setting("ring_style"))
        else:
            self.title.configure(text=self.ctx.tr("settings.preview"))
            self.hint.configure(text=self.ctx.tr("settings.preview_empty" if device else "settings.preview_unavailable"))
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
