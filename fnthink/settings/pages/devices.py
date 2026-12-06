"""Devices: selection, naming, appearance and per-device alerts."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog

from .. import theme
from ..catalog import IconCatalog
from ..preview import PreviewCard
from ..widgets import ActionButton
from .base import Page


class DevicesPage(Page):
    id = "devices"

    def build(self) -> None:
        self._toggle_bindings = []
        self.device_widgets = {}
        ctx = self.ctx
        self._signature = None

        self.section("settings.devices")
        select_card = self.card(ctx.tr("settings.select_device"), icon="\u25c9", tint="#3b82f6")
        self.selector = self.choice([], None, self._select_device, parent=select_card.control_slot)
        self.selector.pack()

        device = self.device
        if device is None:
            self.no_devices = tk.Label(self.body, text=ctx.tr("settings.no_devices"),
                                       bg=ctx.palette.base, fg=ctx.palette.muted,
                                       font=ctx.fonts["text"], anchor="w")
            self.no_devices.pack(fill="x", pady=theme.px(8, ctx.scale))
        else:
            self.preview = PreviewCard(self.body, ctx, True)
            self.preview.pack(fill="x", pady=(0, theme.px(6, ctx.scale)))
            self._build_device(device)

        self.section("settings.compatibility")
        self.global_toggle("bluetooth")
        self.global_toggle("keep_disconnected")
        self._signature = self._current_signature()

    @property
    def device(self):
        key = self.ctx.selected_device_key
        for item in self.state.get("devices") or []:
            if item.get("key") == key:
                return item
        return None

    def _current_signature(self):
        keys = tuple(item.get("key") for item in self.state.get("devices") or [])
        return keys, self.ctx.selected_device_key

    def _select_device(self, key) -> None:
        if key:
            self.ctx.command("selectDevice", {"deviceKey": key})

    def _set_device(self, field: str, value) -> None:
        device = self.device
        if device is not None:
            self.ctx.command("setDevice", {"deviceKey": device.get("key"), "field": field, "value": value})

    def _build_device(self, device: dict) -> None:
        ctx = self.ctx

        editor_card = self.card(ctx.tr("settings.rename"), icon="\u270e", tint="#8b5cf6")
        editor = tk.Frame(editor_card.control_slot, bg=ctx.palette.card)
        editor.pack(fill="x")
        field = tk.Frame(editor, bg=ctx.palette.surface_hover)
        field.pack(side="left", fill="x", expand=True, padx=(0, theme.px(8, ctx.scale)))
        entry = tk.Entry(field, bg=ctx.palette.surface_hover, fg=ctx.palette.text,
                         insertbackground=ctx.palette.text, relief="flat", bd=0,
                         font=ctx.fonts["text"], width=16, highlightthickness=0)
        entry.pack(fill="x", padx=theme.px(10, ctx.scale), pady=theme.px(6, ctx.scale))
        entry.insert(0, str(device.get("name", "")))
        entry.bind("<FocusIn>", lambda _event: field.configure(highlightbackground=ctx.palette.accent), add="+")
        entry.bind("<FocusOut>", lambda _event: field.configure(highlightbackground=ctx.palette.line), add="+")
        apply = ActionButton(editor, ctx.tr("settings.change_name"),
                             lambda: self._commit_name(entry), ctx.palette, ctx.fonts, ctx.scale)
        apply.pack(side="right")
        entry.bind("<Return>", lambda _event: self._commit_name(entry))
        entry.bind("<Escape>", lambda _event: entry.delete(0, "end") or entry.insert(0, str(self.device.get("name", ""))))
        self.device_widgets["name"] = entry

        reset_card = self.card(ctx.tr("settings.reset_name"), icon="\u21ba", tint="#22c55e")
        ActionButton(reset_card.control_slot, ctx.tr("settings.reset"),
                     lambda: self._set_device("reset_name", None), ctx.palette, ctx.fonts, ctx.scale).pack()

        show_card = self.card(ctx.tr("settings.show_device"), icon="\u25a3", tint="#f59e0b")
        self.show_device = self.toggle(not bool(device.get("hidden")),
                                       lambda value: self._set_device("hidden", not value),
                                       parent=show_card.control_slot)
        self.show_device.pack()

        pictogram_card = self.card(ctx.tr("settings.pictogram"), icon="\u25a6", tint="#06b6d4")
        self.pictogram = self.choice(ctx.options("pictograms"), device.get("pictogram", ""),
                                     lambda value: self._set_device("pictogram", value),
                                     parent=pictogram_card.control_slot)
        self.pictogram.pack()

        self.brand_card = self.card(ctx.tr("menu.controller_logo"), icon="\u2699", tint="#8b5cf6")
        self.brand = self.choice(ctx.options("brands"), device.get("brand", "default"),
                                 lambda value: self._set_device("brand", value),
                                 parent=self.brand_card.control_slot)
        self.brand.pack()
        self.color_card = self.card(ctx.tr("controller.color"), icon="\u25d0", tint="#ec4899")
        self.brand_color = self.toggle(bool(device.get("brandColor")),
                                       lambda value: self._set_device("brand_color", value),
                                       parent=self.color_card.control_slot)
        self.brand_color.pack()

        self.low_card = self.card(ctx.tr("menu.device_low"), icon="\u26a1", tint="#8b5cf6")
        self.low = self.choice(self._low_options(device), device.get("lowOverride"),
                               lambda value: self._set_device("low_override", value),
                               parent=self.low_card.control_slot)
        self.low.pack()
        self.device_widgets.update(brand=self.brand, color=self.brand_color, low=self.low)

        self.section("settings.iconify_title")
        self.icon_catalog = IconCatalog(self.body, self)
        self.icon_catalog.pack(fill="x")
        self.device_widgets["catalog"] = self.icon_catalog

        custom = self.card(ctx.tr("settings.custom_icon"), hint=ctx.tr("settings.import_hint"),
                           icon="\u2b07", tint="#3b82f6")
        self.import_button = ActionButton(custom.control_slot, ctx.tr("settings.import_icon"),
                                          self._choose_icon, ctx.palette, ctx.fonts, ctx.scale)
        self.import_button.pack()
        self.device_widgets["import_icon"] = self.import_button

    def _choose_icon(self) -> None:
        device = self.device
        if device is None:
            return
        path = filedialog.askopenfilename(
            parent=self.frame.winfo_toplevel(),
            title=self.ctx.tr("settings.import_icon"),
            filetypes=[(self.ctx.tr("settings.icon_files"), "*.svg *.png *.ico"),
                       ("SVG", "*.svg"), ("PNG", "*.png"), ("ICO", "*.ico")])
        if path:
            self.ctx.command("importIcon", {"deviceKey": device.get("key"), "path": path})

    def _low_options(self, device: dict):
        ctx = self.ctx
        default = ctx.setting("low", 0)
        label = ctx.tr("menu.default_off") if default == 0 else ctx.tr("menu.default_low", level=default)
        options = [(None, label)]
        options.extend(ctx.threshold_options(device.get("lowOverride")))
        return options

    def _commit_name(self, entry: tk.Entry) -> None:
        device = self.device
        if device is None:
            return
        value = entry.get().strip()[:60]
        if value and value != device.get("name"):
            self._set_device("name", value)

    def apply(self, state: dict) -> None:
        super().apply(state)
        signature = self._current_signature()
        if signature != self._signature:
            self._rebuild()
            return
        self.selector.set_options(self._device_options(), self.ctx.selected_device_key)
        device = self.device
        if device is None:
            return
        self.show_device.set(not bool(device.get("hidden")))
        self.pictogram.set_options(self.ctx.options("pictograms"), device.get("pictogram", ""))
        self.brand.set_options(self.ctx.options("brands"), device.get("brand", "default"))
        self.brand_color.set(bool(device.get("brandColor")))
        self.low.set_options(self._low_options(device), device.get("lowOverride"))
        if "name" in self.device_widgets:
            entry = self.device_widgets["name"]
            if self.root_focus_is_not(entry):
                entry.delete(0, "end")
                entry.insert(0, str(device.get("name", "")))
        preview = getattr(self, "preview", None)
        if preview is not None:
            preview.refresh(state)
        catalog = self.device_widgets.get("catalog")
        if catalog is not None:
            catalog._refresh_current()
        visible = bool(self.ctx.options("brands")) and (
            bool(device.get("controller")) or device.get("pictogram") == "gamepad")
        for card in (self.brand_card, self.color_card):
            if visible and not card.winfo_manager():
                card.pack(fill="x", before=self.low_card)
            elif not visible and card.winfo_manager():
                card.pack_forget()

    def root_focus_is_not(self, widget) -> bool:
        return self.frame.focus_get() is not widget

    def on_hide(self) -> None:
        catalog = self.device_widgets.get("catalog")
        if catalog is not None:
            catalog.suspend()

    def handle_preview(self, message: dict) -> None:
        preview = getattr(self, "preview", None)
        if preview is not None:
            preview.handle(message)

    def _device_options(self):
        hidden = self.ctx.tr("settings.hidden")
        result = []
        for item in self.state.get("devices") or []:
            label = str(item.get("name", item.get("key", "")))
            if item.get("hidden"):
                label += " - " + hidden
            result.append((item.get("key"), label))
        return result

    def _rebuild(self) -> None:
        state = self.state
        for child in list(self.body.winfo_children()):
            if child is not self.header:
                child.destroy()
        self.build()
        self._signature = self._current_signature()
        self.apply(state)
