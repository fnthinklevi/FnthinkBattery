"""Notifications: low-battery threshold, full charge, sound and full-screen quiet."""
from __future__ import annotations

from .base import Page


class NotificationsPage(Page):
    id = "notifications"

    def build(self) -> None:
        ctx = self.ctx
        self.section("settings.battery_alerts")
        card = self.card(ctx.tr("preferences.low"), hint=ctx.tr("settings.low_hint"),
                         icon="\u25d4", tint="#3b82f6")
        self.low = self.choice([], ctx.setting("low", 20),
                               lambda value: ctx.command("setGlobal", {"key": "low", "value": value}),
                               parent=card.control_slot)
        self.low.pack()

        card = self.card(ctx.tr("preferences.full"), icon="\u26a1", tint="#8b5cf6")
        self.full = self.toggle(bool(ctx.setting("full_alert")),
                                lambda value: ctx.command("setGlobal", {"key": "full_alert", "value": value}),
                                parent=card.control_slot)
        self.full.pack()

        card = self.card(ctx.tr("preferences.low_sound"), hint=ctx.tr("settings.sound_hint"),
                         icon="\u266b", tint="#22c55e")
        self.sound = self.toggle(bool(ctx.setting("low_sound")),
                                 lambda value: ctx.command("setGlobal", {"key": "low_sound", "value": value}),
                                 parent=card.control_slot)
        self.sound.pack()

        self.section("settings.fullscreen")
        card = self.card(ctx.tr("preferences.quiet"), hint=ctx.tr("settings.quiet_hint"),
                         icon="\u25a3", tint="#f59e0b")
        self.quiet = self.toggle(bool(ctx.setting("quiet_fullscreen")),
                                 lambda value: ctx.command("setGlobal", {"key": "quiet_fullscreen", "value": value}),
                                 parent=card.control_slot)
        self.quiet.pack()

    def apply(self, state: dict) -> None:
        super().apply(state)
        ctx = self.ctx
        self.low.set_options(ctx.threshold_options(ctx.setting("low", 20)), ctx.setting("low", 20))
        self.full.set(bool(ctx.setting("full_alert")))
        self.sound.set(bool(ctx.setting("low_sound")))
        self.quiet.set(bool(ctx.setting("quiet_fullscreen")))
