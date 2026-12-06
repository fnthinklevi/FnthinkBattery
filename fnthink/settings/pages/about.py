"""About: version, support links and the licences of downloaded icons."""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..widgets import ActionButton, Card
from .base import Page


class AboutPage(Page):
    id = "about"

    def build(self) -> None:
        ctx = self.ctx
        self.version = Card(self.body, ctx.palette, ctx.fonts, ctx.scale,
                            title="FnthinkBattery",
                            hint=ctx.tr("settings.version", version=ctx.state.get("version", "")))
        self.version.title_label.configure(font=ctx.fonts["display"])
        self.version.pack(fill="x", pady=(0, theme.px(8, ctx.scale)))
        badge = tk.Label(self.version.control_slot, text="WINDOWS", bg=ctx.palette.surface_hover,
                         fg=ctx.palette.muted, font=ctx.fonts["eyebrow"], padx=theme.px(10, ctx.scale),
                         pady=theme.px(5, ctx.scale))
        badge.pack()

        self.section("settings.support")
        links = [("\u2699", "menu.diagnostics", "diagnostics"),
                 ("\u25a3", "settings.data_folder", "openData"),
                 ("\u25c9", "settings.project", "openProject"),
                 ("\u2691", "settings.issue", "openIssue")]
        for glyph, title, action in links:
            card = Card(self.body, ctx.palette, ctx.fonts, ctx.scale,
                        title="%s   %s" % (glyph, ctx.tr(title)))
            card.pack(fill="x", pady=(0, theme.px(8, ctx.scale)))
            ActionButton(card.control_slot, ctx.tr("settings.open"),
                         lambda name=action: ctx.command(name), ctx.palette, ctx.fonts,
                         ctx.scale, variant="secondary").pack()

        card = Card(self.body, ctx.palette, ctx.fonts, ctx.scale,
                    title="\u24d8  " + ctx.tr("settings.iconify_licenses"))
        card.pack(fill="x", pady=(0, theme.px(8, ctx.scale)))
        ActionButton(card.control_slot, ctx.tr("settings.open"),
                     lambda: ctx.client.catalog("licenses"), ctx.palette, ctx.fonts,
                     ctx.scale, variant="secondary").pack()

        footer = tk.Label(self.body, text=ctx.tr("settings.fonts"), bg=ctx.palette.base,
                          fg=ctx.palette.muted, font=ctx.fonts["small"], anchor="w",
                          justify="left", wraplength=theme.px(900, ctx.scale))
        footer.pack(fill="x", pady=(theme.px(16, ctx.scale), 0))

    def apply(self, state: dict) -> None:
        super().apply(state)
        self.version.set_hint(self.ctx.tr("settings.version", version=state.get("version", "")))
