"""Tray icons: display position, content, appearance and the icon catalogue."""
from __future__ import annotations

from .. import theme
from ..preview import PreviewCard
from .base import Page


class IconsPage(Page):
    id = "icons"

    def build(self) -> None:
        ctx = self.ctx
        self.preview = PreviewCard(self.body, ctx, False)
        self.preview.pack(fill="x", pady=(0, theme.px(6, ctx.scale)))
        self.section("settings.display")
        card = self.card(ctx.tr("settings.display_position"), hint=ctx.tr("settings.display_hint"),
                         icon="\u25a3", tint="#3b82f6")
        self.position = self.choice([], ctx.setting("display_mode", "taskbar"),
                                    lambda value: ctx.command("setGlobal", {"key": "display_mode", "value": value}),
                                    parent=card.control_slot)
        self.position.pack()

        self.group_card = self.card(ctx.tr("settings.group_icons"), hint=ctx.tr("settings.group_icons_hint"),
                                    icon="\u25a6", tint="#8b5cf6")
        self.group_icons = self.toggle(bool(ctx.setting("group_icons")),
                                       lambda value: ctx.command("setGlobal", {"key": "group_icons", "value": value}),
                                       parent=self.group_card.control_slot)
        self.group_icons.pack()

        self.content_section = self.section("settings.content")
        card = self.card(ctx.tr("settings.content"), icon="\u25c9", tint="#22c55e")
        self.content = self.choice(
            [("pictogram", ctx.tr("settings.pictogram")), ("percent", ctx.tr("settings.percentage")),
             ("ring", ctx.tr("settings.ring_only"))],
            self._content_mode(), lambda mode: ctx.command("setIconContent", {"mode": mode}),
            parent=card.control_slot)
        self.content.pack()

        card = self.card(ctx.tr("preferences.icon_style"), icon="\u25d0", tint="#f59e0b")
        self.filled = self.choice(
            [(False, ctx.tr("icon_style.outline")), (True, ctx.tr("icon_style.filled"))],
            bool(ctx.setting("filled_icons")),
            lambda value: ctx.command("setGlobal", {"key": "filled_icons", "value": value}),
            parent=card.control_slot)
        self.filled.pack()

        self.badges_card = self.card(ctx.tr("settings.fallback"), icon="\u25d4", tint="#06b6d4")
        self.badges = self.toggle(bool(ctx.setting("badges")),
                                  lambda value: ctx.command("setGlobal", {"key": "badges", "value": value}),
                                  parent=self.badges_card.control_slot)
        self.badges.pack()

        card = self.card(ctx.tr("preferences.animation"), icon="\u25b6", tint="#ec4899")
        self.animation_card = card
        self.animation = self.toggle(bool(ctx.setting("animation")),
                                     lambda value: ctx.command("setGlobal", {"key": "animation", "value": value}),
                                     parent=card.control_slot)
        self.animation.pack()

        card = self.card(ctx.tr("preferences.time_left"), hint=ctx.tr("settings.estimate_hint"),
                         icon="\u23f1", tint="#3b82f6")
        self.time_left = self.toggle(bool(ctx.setting("time_left")),
                                     lambda value: ctx.command("setGlobal", {"key": "time_left", "value": value}),
                                     parent=card.control_slot)
        self.time_left.pack()

        self.section("settings.appearance")
        card = self.card(ctx.tr("settings.ring_thickness"), icon="\u25ce", tint="#8b5cf6")
        self.ring = self.choice(
            [("thin", ctx.tr("settings.ring_thin")), ("classic", ctx.tr("settings.ring_classic"))],
            ctx.setting("ring_style", "thin"),
            lambda value: ctx.command("setGlobal", {"key": "ring_style", "value": value}),
            parent=card.control_slot)
        self.ring.pack()

        card = self.card(ctx.tr("preferences.theme"), icon="\u25d0", tint="#22c55e")
        self.theme = self.choice([], ctx.setting("icon_theme", "auto"),
                                 lambda value: ctx.command("setGlobal", {"key": "icon_theme", "value": value}),
                                 parent=card.control_slot)
        self.theme.pack()

    def _content_mode(self) -> str:
        if self.ctx.setting("percent_in_icon"):
            return "percent"
        if self.ctx.setting("badges"):
            return "pictogram"
        return "ring"

    def apply(self, state: dict) -> None:
        super().apply(state)
        ctx = self.ctx
        self.position.set_options(ctx.options("displayModes"), ctx.setting("display_mode", "taskbar"))
        self.group_icons.set(bool(ctx.setting("group_icons")))
        self.content.set_value(self._content_mode())
        self.filled.set_value(bool(ctx.setting("filled_icons")))
        self.badges.set(bool(ctx.setting("badges")))
        self.animation.set(bool(ctx.setting("animation")))
        self.time_left.set(bool(ctx.setting("time_left")))
        self.ring.set_value(ctx.setting("ring_style", "thin"))
        self.theme.set_options(ctx.options("iconThemes"), ctx.setting("icon_theme", "auto"))
        tray = ctx.setting("display_mode", "taskbar") == "tray"
        if tray and not self.group_card.winfo_manager():
            self.group_card.pack(fill="x")
        elif not tray and self.group_card.winfo_manager():
            self.group_card.pack_forget()
        percent = self._content_mode() == "percent"
        if percent and not self.badges_card.winfo_manager():
            self.badges_card.pack(fill="x", before=self.animation_card)
        elif not percent and self.badges_card.winfo_manager():
            self.badges_card.pack_forget()
        self.preview.refresh(state)

    def handle_preview(self, message: dict) -> None:
        self.preview.handle(message)
