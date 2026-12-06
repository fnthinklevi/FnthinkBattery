"""General: language, autostart, polling and updates."""
from __future__ import annotations

import tkinter as tk

from .. import theme, ui_scale
from ..widgets import ActionButton, Toggle
from .base import Page


class GeneralPage(Page):
    id = "general"

    def build(self) -> None:
        ctx = self.ctx
        self.section("settings.application")
        card = self.card(ctx.tr("preferences.language"), icon="\u25c9", tint="#3b82f6")
        self.language = self.choice([], self.state.get("language", "en"),
                                    lambda value: ctx.command("setGlobal", {"key": "language", "value": value}),
                                    parent=card.control_slot)
        self.language.pack()

        card = self.card(ctx.tr("preferences.autostart"), icon="\u23fb", tint="#8b5cf6")
        self.autostart = self.toggle(bool(self.state.get("autostart")),
                                     lambda value: ctx.command("setGlobal", {"key": "autostart", "value": value}),
                                     parent=card.control_slot)
        self.autostart.pack()

        summary = ctx.window.desktop_scale_summary()
        card = self.card(
            ctx.tr("settings.ui_scale"),
            hint=ctx.tr("settings.ui_scale_hint", width=summary["width"],
                        height=summary["height"], percent=summary["percent"]),
            icon="\u25a3", tint="#6366f1")
        size_options = [(ui_scale.SYSTEM,
                         ctx.tr("settings.ui_scale_system", value=summary["systemPercent"]))]
        size_options.extend((value, value + "%") for value in ("90", "110", "125", "150"))
        self.ui_scale = self.choice(size_options, ctx.window.ui_scale_mode,
                                    ctx.window.request_ui_scale, parent=card.control_slot)
        self.ui_scale.pack()

        self.section("settings.polling")
        card = self.card(ctx.tr("preferences.interval"), hint=ctx.tr("settings.polling_hint"),
                         icon="\u23f1", tint="#22c55e")
        self.interval = self.choice([], ctx.setting("interval", 300),
                                    lambda value: ctx.command("setGlobal", {"key": "interval", "value": value}),
                                    parent=card.control_slot)
        self.interval.pack()

        self.section("settings.updates")
        card = self.card(ctx.tr("preferences.updates"), icon="\u21bb", tint="#f59e0b")
        self.update_check = self.toggle(bool(ctx.setting("update_check", True)),
                                        lambda value: ctx.command("setGlobal", {"key": "update_check", "value": value}),
                                        parent=card.control_slot)
        self.update_check.pack()

        card = self.card(ctx.tr("preferences.check_now"), icon="\u26a1", tint="#06b6d4")
        ActionButton(card.control_slot, ctx.tr("settings.check"),
                     lambda: ctx.command("checkUpdate"), ctx.palette, ctx.fonts, ctx.scale).pack()

        self.update_card = self.card("", icon="\u2b07", tint="#ec4899")
        self.download = ActionButton(self.update_card.control_slot, ctx.tr("menu.download_update"),
                                     lambda: ctx.command("startUpdate"), ctx.palette, ctx.fonts, ctx.scale)
        self.download.pack()
        self.update_status = tk.Label(self.body, text="", bg=ctx.palette.base, fg=ctx.palette.muted,
                                      font=ctx.fonts["small"], anchor="w", justify="left",
                                      wraplength=theme.px(620, ctx.scale))
        self.last = ""

    def apply(self, state: dict) -> None:
        super().apply(state)
        ctx = self.ctx
        self.language.set_options(ctx.options("languages"), state.get("language", "en"))
        self.autostart.set(bool(state.get("autostart")))
        self.ui_scale.set_value(ctx.window.ui_scale_mode)
        self.interval.set_options(ctx.options("intervals"), ctx.setting("interval", 300))
        self.update_check.set(bool(ctx.setting("update_check", True)))

        update = state.get("update") or {}
        version = update.get("version") or ""
        progress = update.get("progress")
        install_ok = bool(update.get("installOk"))
        if version:
            if not self.update_card.winfo_manager():
                self.update_card.pack(fill="x")
            if progress is not None:
                text = ctx.tr("menu.downloading", version=version, progress=progress)
            elif install_ok:
                text = ctx.tr("menu.install_update", version=version)
            else:
                text = ctx.tr("menu.download", version=version)
            self.download.set_text(text)
            self.update_card.set_title(text)
            self.download.configure(state="disabled" if progress is not None else "normal")
        else:
            if self.update_card.winfo_manager():
                self.update_card.pack_forget()

        message = update.get("message") or ""
        if message != self.last:
            self.last = message
            self.update_status.configure(text=message)
            if message and not self.update_status.winfo_manager():
                self.update_status.pack(fill="x", pady=(0, theme.px(6, ctx.scale)))
            elif not message and self.update_status.winfo_manager():
                self.update_status.pack_forget()
