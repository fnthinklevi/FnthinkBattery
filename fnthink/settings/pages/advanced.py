"""Advanced: status file and provider families."""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..widgets import Card, CardGroup, Expander, Toggle
from .base import Page


class AdvancedPage(Page):
    id = "advanced"

    def build(self) -> None:
        ctx = self.ctx
        self.section("settings.integrations")
        card = self.card(ctx.tr("preferences.status_file"), hint=ctx.tr("settings.status_hint"),
                         icon="\u25a3", tint="#3b82f6")
        self.status_file = self.toggle(bool(ctx.setting("status_file")),
                                       lambda value: ctx.command("setGlobal", {"key": "status_file", "value": value}),
                                       parent=card.control_slot)
        self.status_file.pack()
        self.path = tk.Label(self.body, text=str(self.state.get("statusPath") or ""),
                             bg=ctx.palette.base, fg=ctx.palette.muted, font=ctx.fonts["small"],
                             anchor="w", justify="left", wraplength=theme.px(620, ctx.scale))
        self.path.pack(fill="x", padx=theme.px(16, ctx.scale), pady=(0, theme.px(6, ctx.scale)))

        self.expander = Expander(self.body, ctx.tr("settings.providers"), ctx.palette, ctx.fonts, ctx.scale,
                                 on_toggle=self._providers_toggled, icon="\u2692", tint="#06b6d4")
        self.expander.pack(fill="x", pady=(theme.px(18, ctx.scale), 0))
        tk.Label(self.expander.body, text=ctx.tr("settings.providers_hint"), bg=ctx.palette.base,
                 fg=ctx.palette.muted, font=ctx.fonts["small"], anchor="w", justify="left",
                 wraplength=theme.px(560, ctx.scale)).pack(
            fill="x", pady=(0, theme.px(8, ctx.scale)))
        self.provider_rows: dict[str, Toggle] = {}
        self._providers_state = []
        self._providers_signature = None

    def _providers_toggled(self) -> None:
        # Building dozens of provider cards is the expensive part of Advanced.
        # Keep it out of the page-open path and do it only when the user asks
        # for the list.
        if self.expander.open:
            self._sync_providers(self._providers_state)

    def _sync_providers(self, providers) -> None:
        signature = tuple((item.get("name"), item.get("label")) for item in providers)
        if signature != self._providers_signature:
            self._rebuild_providers(providers)
            return
        for provider in providers:
            toggle = self.provider_rows.get(str(provider.get("name")))
            if toggle is not None:
                toggle.set(bool(provider.get("enabled")))

    def _rebuild_providers(self, providers) -> None:
        for child in self.expander.body.winfo_children():
            if isinstance(child, tk.Frame):
                child.destroy()
        self.provider_rows = {}
        tints = ("#3b82f6", "#8b5cf6", "#22c55e", "#f59e0b", "#06b6d4", "#ec4899")
        glyphs = ("\u25c9", "\u2699", "\u26a1", "\u25a6", "\u25d0", "\u2692")
        group = CardGroup(self.expander.body, self.ctx.palette, self.ctx.fonts, self.ctx.scale)
        group.pack(fill="x", pady=(0, theme.px(8, self.ctx.scale)))
        for index, provider in enumerate(providers):
            name = str(provider.get("name", ""))
            card = Card(group.inner, self.ctx.palette, self.ctx.fonts, self.ctx.scale,
                        title=str(provider.get("label", name)), icon=glyphs[index % len(glyphs)],
                        tint=tints[index % len(tints)], radius=0)
            toggle = Toggle(card.control_slot, value=bool(provider.get("enabled")),
                            on_change=self._guard(
                                lambda value, key=name: self.ctx.command("setProvider", {"name": key, "enabled": value})),
                            palette=self.ctx.palette, scale=self.ctx.scale)
            toggle.pack()
            group.add(card)
            self.provider_rows[name] = toggle
        self._providers_signature = tuple((item.get("name"), item.get("label")) for item in providers)

    def apply(self, state: dict) -> None:
        super().apply(state)
        ctx = self.ctx
        self.status_file.set(bool(ctx.setting("status_file")))
        self.path.configure(text=str(state.get("statusPath") or ""))
        self._providers_state = state.get("providers") or []
        if self.expander.open:
            self._sync_providers(self._providers_state)
