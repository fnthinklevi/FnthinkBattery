"""Advanced: status file and provider families."""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..widgets import Expander, Toggle
from .base import Page


class AdvancedPage(Page):
    id = "advanced"

    def build(self) -> None:
        ctx = self.ctx
        self.section("settings.integrations")
        card = self.card(ctx.tr("preferences.status_file"), hint=ctx.tr("settings.status_hint"))
        self.status_file = self.toggle(bool(ctx.setting("status_file")),
                                       lambda value: ctx.command("setGlobal", {"key": "status_file", "value": value}),
                                       parent=card.control_slot)
        self.status_file.pack()
        self.path = tk.Label(self.body, text=str(self.state.get("statusPath") or ""),
                             bg=ctx.palette.base, fg=ctx.palette.muted, font=ctx.fonts["small"],
                             anchor="w", justify="left", wraplength=theme.px(620, ctx.scale))
        self.path.pack(fill="x", padx=theme.px(16, ctx.scale), pady=(0, theme.px(6, ctx.scale)))

        self.section("settings.providers")
        self.expander = Expander(self.body, ctx.tr("settings.providers"), ctx.palette, ctx.fonts, ctx.scale)
        self.expander.pack(fill="x")
        tk.Label(self.expander.body, text=ctx.tr("settings.providers_hint"), bg=ctx.palette.base,
                 fg=ctx.palette.muted, font=ctx.fonts["small"], anchor="w", justify="left",
                 wraplength=theme.px(560, ctx.scale)).pack(
            fill="x", pady=(0, theme.px(8, ctx.scale)))
        self.provider_rows: dict[str, Toggle] = {}
        self._providers_signature = None

    def _rebuild_providers(self, providers) -> None:
        for child in self.expander.body.winfo_children():
            if isinstance(child, tk.Frame):
                child.destroy()
        self.provider_rows = {}
        for provider in providers:
            name = str(provider.get("name", ""))
            row = tk.Frame(self.expander.body, bg=self.ctx.palette.surface,
                           highlightthickness=1, highlightbackground=self.ctx.palette.line)
            row.pack(fill="x", pady=theme.px(3, self.ctx.scale))
            tk.Label(row, text=str(provider.get("label", name)), bg=self.ctx.palette.surface,
                     fg=self.ctx.palette.text, font=self.ctx.fonts["text"], anchor="w").pack(
                side="left", fill="x", expand=True, padx=theme.px(12, self.ctx.scale),
                pady=theme.px(8, self.ctx.scale))
            toggle = Toggle(row, value=bool(provider.get("enabled")),
                            on_change=self._guard(
                                lambda value, key=name: self.ctx.command("setProvider", {"name": key, "enabled": value})),
                            palette=self.ctx.palette, scale=self.ctx.scale)
            toggle.pack(side="right", padx=(0, theme.px(12, self.ctx.scale)),
                        pady=theme.px(8, self.ctx.scale))
            self.provider_rows[name] = toggle
        self._providers_signature = tuple((item.get("name"), item.get("label")) for item in providers)

    def apply(self, state: dict) -> None:
        super().apply(state)
        ctx = self.ctx
        self.status_file.set(bool(ctx.setting("status_file")))
        self.path.configure(text=str(state.get("statusPath") or ""))
        providers = state.get("providers") or []
        signature = tuple((item.get("name"), item.get("label")) for item in providers)
        if signature != self._providers_signature:
            self._rebuild_providers(providers)
        else:
            for provider in providers:
                toggle = self.provider_rows.get(str(provider.get("name")))
                if toggle is not None:
                    toggle.set(bool(provider.get("enabled")))
