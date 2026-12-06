"""About: version, support links and the licences of downloaded icons."""
from __future__ import annotations

import tkinter as tk

from .. import theme
from ..widgets import ActionButton, Card, _rounded
from .base import Page


class AboutPage(Page):
    id = "about"

    def build(self) -> None:
        ctx = self.ctx
        self.version = Card(self.body, ctx.palette, ctx.fonts, ctx.scale,
                            title="FnthinkBattery",
                            hint=ctx.tr("settings.version", version=ctx.state.get("version", "")),
                            icon="\u26a1", tint="#3b82f6")
        self.version.title_label.configure(font=ctx.fonts["display"])
        self.version.pack(fill="x", pady=(0, theme.px(2, ctx.scale)))
        font = ctx.fonts["eyebrow"]
        badge_width = font.measure("WINDOWS") + theme.px(24, ctx.scale)
        badge_height = theme.px(24, ctx.scale)
        badge = tk.Canvas(self.version.control_slot, width=badge_width, height=badge_height,
                          bg=ctx.palette.card, highlightthickness=0, bd=0)
        badge.pack()
        _rounded(badge, 0, 0, badge_width, badge_height, badge_height / 2,
                 fill=ctx.palette.surface_hover, outline="")
        badge.create_text(badge_width / 2, badge_height / 2, text="WINDOWS",
                          font=font, fill=ctx.palette.muted)

        self.section("settings.support")
        links = [("\u2699", "menu.diagnostics", "diagnostics", "#3b82f6"),
                 ("\u25a3", "settings.data_folder", "openData", "#8b5cf6"),
                 ("\u25c9", "settings.project", "openProject", "#22c55e"),
                 ("\u2691", "settings.issue", "openIssue", "#f59e0b")]
        for glyph, title, action, tint in links:
            card = self.card(ctx.tr(title), icon=glyph, tint=tint)
            ActionButton(card.control_slot, ctx.tr("settings.open"),
                         lambda name=action: ctx.command(name), ctx.palette, ctx.fonts,
                         ctx.scale, variant="ghost").pack()

        card = self.card(ctx.tr("settings.iconify_licenses"), icon="\u24d8", tint="#ec4899")
        ActionButton(card.control_slot, ctx.tr("settings.open"),
                     lambda: ctx.client.catalog("licenses"), ctx.palette, ctx.fonts,
                     ctx.scale, variant="ghost").pack()

        footer = tk.Label(self.body, text=ctx.tr("settings.fonts"), bg=ctx.palette.base,
                          fg=ctx.palette.muted, font=ctx.fonts["small"], anchor="w",
                          justify="left", wraplength=theme.px(900, ctx.scale))
        footer.pack(fill="x", pady=(theme.px(16, ctx.scale), 0))

    def apply(self, state: dict) -> None:
        super().apply(state)
        self.version.set_hint(self.ctx.tr("settings.version", version=state.get("version", "")))

