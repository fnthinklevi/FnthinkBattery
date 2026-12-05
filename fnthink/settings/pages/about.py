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
                            title="FnthinkBattery", hint=ctx.tr("settings.version", version=ctx.state.get("version", "")))
        self.version.pack(fill="x", pady=(0, theme.px(6, ctx.scale)))

        self.section("settings.support")
        for title, action in (("menu.diagnostics", "diagnostics"),
                              ("settings.data_folder", "openData"),
                              ("settings.project", "openProject"),
                              ("settings.issue", "openIssue")):
            card = self.card(ctx.tr(title))
            ActionButton(card.control_slot, ctx.tr("settings.open"),
                         lambda name=action: ctx.command(name), ctx.palette, ctx.fonts, ctx.scale).pack()

        card = self.card(ctx.tr("settings.iconify_licenses"))
        ActionButton(card.control_slot, ctx.tr("settings.open"),
                     lambda: ctx.client.catalog("licenses"), ctx.palette, ctx.fonts, ctx.scale).pack()
        footer = tk.Label(self.body, text=ctx.tr("settings.fonts"), bg=ctx.palette.base,
                          fg=ctx.palette.muted, font=ctx.fonts["small"], anchor="w",
                          justify="left", wraplength=theme.px(620, ctx.scale))
        footer.pack(fill="x", pady=(theme.px(12, ctx.scale), 0))

    def apply(self, state: dict) -> None:
        super().apply(state)
        self.version.set_hint(self.ctx.tr("settings.version", version=state.get("version", "")))

    def show_licenses(self, attributions) -> None:
        window = tk.Toplevel(self.frame)
        window.title(self.ctx.tr("settings.iconify_licenses"))
        window.configure(bg=self.ctx.palette.base)
        window.geometry("%dx%d" % (theme.px(640, self.ctx.scale), theme.px(520, self.ctx.scale)))
        text = tk.Text(window, bg=self.ctx.palette.base, fg=self.ctx.palette.text,
                       font=self.ctx.fonts["small"], wrap="word", bd=0, padx=12, pady=12)
        text.pack(fill="both", expand=True)
        rows = attributions if isinstance(attributions, list) else []
        if not rows:
            text.insert("1.0", self.ctx.tr("settings.iconify_no_licenses"))
        for row in rows:
            if not isinstance(row, dict):
                continue
            block = "\n".join(str(part) for part in (
                row.get("name") or row.get("id") or "",
                row.get("collection") or "",
                row.get("author") or "",
                row.get("license") or "",
                row.get("licenseUrl") or "",
                row.get("sourceUrl") or "",
                row.get("licenseText") or "",
                row.get("notices") or "",
            ) if part)
            text.insert("end", block + "\n\n")
        text.configure(state="disabled")
        ActionButton(window, self.ctx.tr("settings.close"), window.destroy,
                     self.ctx.palette, self.ctx.fonts, self.ctx.scale).pack(
            anchor="e", padx=theme.px(12, self.ctx.scale), pady=theme.px(10, self.ctx.scale))
