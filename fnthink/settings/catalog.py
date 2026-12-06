"""Iconify catalogue browser used by the Tray icons page.

The backend does the network and SVG work; this widget only asks for pages and
renders the PNG previews it gets back. Nothing here touches config.json.
"""
from __future__ import annotations

import base64
import tkinter as tk

from . import dialogs, theme
from .widgets import ActionButton, Expander

PAGE_SIZE = 50
TILE_W = 136
TILE_H = 112


def _clip(value, limit: int = 18) -> str:
    text = str(value or "")
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


class IconCatalog(tk.Frame):
    def __init__(self, master, page):
        super().__init__(master, bg=page.ctx.palette.base)
        self.page = page
        self.ctx = page.ctx
        self.device_key = page.ctx.selected_device_key or ""
        self.size = max(8, min(192, round(32 * self.ctx.scale)))
        self.query = ""
        self.start = 0
        self.total = None
        self.page_count = None
        self.has_more = False
        self.selected_id = ""
        self.notices = ""
        self.generation = 0
        self.detail_generation = 0
        self.pending: dict[int, dict] = {}
        self._images: dict[str, tk.PhotoImage] = {}
        self._buttons: dict[str, tk.Button] = {}
        self._preview_images = []
        self._searched = False
        self._debounce = None
        self._reflow_job = None
        self._closed = False
        self._build()
        self.bind("<Destroy>", self._on_destroy, add="+")

    # ---------------- layout

    def _build(self) -> None:
        ctx, palette = self.ctx, self.ctx.palette
        self.expander = Expander(self, ctx.tr("settings.iconify_title"), palette, ctx.fonts, ctx.scale,
                                 on_toggle=self._on_toggle, icon="\u25a6", tint="#f59e0b")
        self.expander.pack(fill="x", pady=(0, theme.px(6, ctx.scale)))
        body = self.expander.body

        self.hint = tk.Label(body, text=ctx.tr("settings.iconify_hint"), bg=palette.base, fg=palette.muted,
                             font=ctx.fonts["small"], anchor="w", justify="left",
                             wraplength=theme.px(640, ctx.scale))
        self.hint.pack(fill="x", pady=(0, theme.px(8, ctx.scale)))

        search_row = tk.Frame(body, bg=palette.base)
        search_row.pack(fill="x")
        self.entry = tk.Entry(search_row, bg=palette.surface_hover, fg=palette.text,
                              insertbackground=palette.text, relief="flat", bd=0,
                              font=ctx.fonts["text"], highlightthickness=0)
        self.entry.pack(side="left", fill="x", expand=True, ipady=theme.px(8, ctx.scale))
        self.entry.bind("<Return>", lambda _event: self.search())
        self.entry.bind("<KeyRelease>", self._typed)
        ActionButton(search_row, ctx.tr("settings.iconify_search_button"), self.search,
                     palette, ctx.fonts, ctx.scale).pack(side="left", padx=(theme.px(8, ctx.scale), 0))

        status_row = tk.Frame(body, bg=palette.base)
        status_row.pack(fill="x", pady=(theme.px(8, ctx.scale), theme.px(6, ctx.scale)))
        self.status = tk.Label(status_row, text=ctx.tr("settings.iconify_ready"), bg=palette.base,
                               fg=palette.muted, font=ctx.fonts["small"], anchor="w")
        self.status.pack(side="left")

        self.canvas = tk.Canvas(body, bg=palette.card, highlightthickness=0,
                                height=theme.px(300, ctx.scale))
        self.scroll = tk.Scrollbar(body, command=self.canvas.yview, width=theme.px(8, ctx.scale),
                                   bg=palette.base, troughcolor=palette.base,
                                   activebackground=palette.surface_hover,
                                   highlightthickness=0, bd=0, relief="flat")
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.pack(fill="x", expand=False)
        self.tiles = tk.Frame(self.canvas, bg=palette.card)
        self._tiles_window = self.canvas.create_window((0, 0), window=self.tiles, anchor="nw")
        self.tiles.bind("<Configure>", lambda _event: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._reflow)
        self.canvas.bind("<Enter>", lambda _event: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda _event: self.canvas.unbind_all("<MouseWheel>"))
        self._tile_widgets: list[tk.Widget] = []

        self.pager = tk.Frame(body, bg=palette.base)
        self.pager.pack(fill="x", pady=(theme.px(6, ctx.scale), 0))
        self.retry = ActionButton(body, ctx.tr("settings.iconify_retry"), self._retry, palette,
                                  ctx.fonts, ctx.scale)

        self.current = tk.Label(body, text="", bg=palette.base, fg=palette.text,
                                font=ctx.fonts["small"], anchor="w", justify="left",
                                wraplength=theme.px(640, ctx.scale))
        self.current.pack(fill="x", pady=(theme.px(10, ctx.scale), 0))
        priority = tk.Label(body, text=ctx.tr("settings.iconify_priority"), bg=palette.base,
                            fg=palette.muted, font=ctx.fonts["small"], anchor="w", justify="left",
                            wraplength=theme.px(640, ctx.scale))
        priority.pack(fill="x", pady=(theme.px(4, ctx.scale), theme.px(8, ctx.scale)))

        self.preview = tk.Frame(body, bg=palette.card)
        self.preview.pack(fill="x", pady=(0, theme.px(8, ctx.scale)))
        self.preview80 = tk.Label(self.preview, bg=self.preview.cget("bg"))
        self.preview80.pack(side="left", padx=theme.px(16, ctx.scale), pady=theme.px(16, ctx.scale))
        self.preview_actual = tk.Label(self.preview, bg=self.preview.cget("bg"))
        self.preview_actual.pack(side="left", padx=(0, theme.px(16, ctx.scale)))

        self.metadata = tk.Label(body, text=ctx.tr("settings.iconify_select"), bg=palette.base,
                                 fg=palette.muted, font=ctx.fonts["small"], anchor="w", justify="left",
                                 wraplength=theme.px(680, ctx.scale))
        self.metadata.pack(fill="x", pady=(0, theme.px(8, ctx.scale)))

        row = tk.Frame(body, bg=palette.base)
        row.pack(fill="x", pady=(0, theme.px(6, ctx.scale)))
        self.license_button = ActionButton(row, ctx.tr("settings.iconify_license"), self._show_license,
                                           palette, ctx.fonts, ctx.scale)
        self.license_button.pack(side="left")
        self.license_button.configure(state="disabled")
        self.all_button = ActionButton(row, ctx.tr("settings.iconify_licenses"), self._all_licenses,
                                       palette, ctx.fonts, ctx.scale)
        self.all_button.pack(side="left", padx=(theme.px(8, ctx.scale), 0))

        row = tk.Frame(body, bg=palette.base)
        row.pack(fill="x")
        self.restore = ActionButton(row, ctx.tr("settings.iconify_restore"),
                                    lambda: self.send("restore"), palette, ctx.fonts, ctx.scale)
        self.restore.pack(side="left")
        self.apply_button = ActionButton(row, ctx.tr("settings.iconify_apply"),
                                         lambda: self.send("apply", icon_id=self.selected_id),
                                         palette, ctx.fonts, ctx.scale)
        self.apply_button.pack(side="right")
        self.apply_button.configure(state="disabled")

        self._refresh_current()
        self.expander.toggle()  # start collapsed

    def _wheel(self, event) -> None:
        self.canvas.yview_scroll(int(-event.delta / 120), "units")

    def _reflow(self, _event=None) -> None:
        self._reflow_job = None
        if self._closed or not self.winfo_exists():
            return
        width = max(self.canvas.winfo_width(), theme.px(TILE_W, self.ctx.scale))
        self.canvas.itemconfigure(self._tiles_window, width=width)
        columns = max(1, int(width / theme.px(TILE_W, self.ctx.scale)))
        for index, widget in enumerate(self._tile_widgets):
            widget.grid(row=index // columns, column=index % columns, padx=theme.px(2, self.ctx.scale),
                        pady=theme.px(2, self.ctx.scale), sticky="nsew")
        for column in range(columns):
            self.tiles.grid_columnconfigure(column, weight=1)

    # ---------------- backend

    def _on_toggle(self) -> None:
        if self.expander.open:
            if not self._searched:
                self.search()
        elif self._searched or self.pending:
            self._invalidate()
            self.ctx.client.catalog("cancel", device_key=self.device_key, size=self.size)

    def _on_destroy(self, event) -> None:
        if event.widget is not self or self._closed:
            return
        self._closed = True
        if self._reflow_job is not None:
            try:
                self.after_cancel(self._reflow_job)
            except tk.TclError:
                pass
            self._reflow_job = None
        if self._searched or self.pending:
            try:
                self.ctx.client.catalog("cancel", device_key=self.device_key, size=self.size)
            except OSError:
                pass

    def suspend(self) -> None:
        """Stop network work and ignore replies while the page is hidden."""
        self._invalidate()
        if self._searched or self.pending:
            self.ctx.client.catalog("cancel", device_key=self.device_key, size=self.size)

    def _typed(self, _event=None) -> None:
        if self._debounce is not None:
            self.after_cancel(self._debounce)
        self._debounce = self.after(300, self.search)

    def _invalidate(self) -> None:
        self.generation += 1
        self.detail_generation += 1
        self.pending.clear()
        if self._debounce is not None:
            try:
                self.after_cancel(self._debounce)
            except tk.TclError:
                pass
            self._debounce = None

    def search(self, start: int = 0) -> None:
        if self._closed or not self.expander.open:
            return
        self.query = self.entry.get().strip()[:100]
        self.start = start
        self._invalidate()
        self.selected_id = ""
        self.notices = ""
        self.apply_button.configure(state="disabled")
        self.license_button.configure(state="disabled")
        self._clear_tiles()
        self._searched = True
        self._send("search", start=start)

    def _retry(self) -> None:
        self.retry.pack_forget()
        self._send("search", start=self.start)

    def _send(self, action: str, *, start: int = 0, icon_id: str = "") -> None:
        if not self.device_key:
            self._error()
            return
        request = self.ctx.client.catalog(action, device_key=self.device_key, query=self.query,
                                          start=start, size=self.size, icon_id=icon_id)
        if not request:
            self._error()
            return
        self.pending[request] = dict(action=action, generation=self.generation,
                                     detail_generation=self.detail_generation, start=start,
                                     icon_id=icon_id)
        if action == "search":
            self.status.configure(text=self.ctx.tr("settings.iconify_loading"))
            self.retry.pack_forget()

    def send(self, action: str, icon_id: str = "") -> None:
        if self._closed:
            return
        if action == "apply" and not icon_id:
            return
        self._send(action, icon_id=icon_id)
        if action == "apply":
            self.apply_button.configure(state="disabled")

    # ---------------- responses

    def handle(self, message: dict) -> None:
        if self._closed:
            return
        if message.get("prefetch"):
            return
        request_id = message.get("id")
        entry = self.pending.pop(request_id, None) if isinstance(request_id, int) else None
        if entry is None:
            return
        if message.get("deviceKey") != self.device_key or message.get("action") != entry["action"]:
            return
        if entry["generation"] != self.generation:
            return
        if entry["action"] in ("details", "apply") and entry["detail_generation"] != self.detail_generation:
            return
        if message.get("errorCode"):
            self._error(message.get("offline"))
            return
        action = entry["action"]
        if action == "search":
            if message.get("query") != self.query or message.get("start") != entry["start"]:
                return
            self._show_page(message)
        elif action == "details":
            detail = message.get("detail")
            if isinstance(detail, dict):
                self._show_detail(detail)
        elif action in ("apply", "restore"):
            if message.get("applied"):
                self.status.configure(text=self.ctx.tr("settings.iconify_saved"))
                self._refresh_current()
                if action == "restore":
                    self.selected_id = ""
                    self.apply_button.configure(state="disabled")
                    self.license_button.configure(state="disabled")
            else:
                self._error()
        elif action == "licenses":
            dialogs.show_text(self, self.ctx.tr("settings.iconify_licenses"),
                              dialogs.license_text(message.get("attributions"),
                                                   self.ctx.tr("settings.iconify_no_licenses")),
                              self.ctx.palette, self.ctx.fonts, self.ctx.scale,
                              self.ctx.tr("settings.close"))

    def _error(self, offline=None) -> None:
        key = "settings.iconify_offline_error" if offline else "settings.iconify_error"
        self.status.configure(text=self.ctx.tr(key))
        self.retry.pack(fill="x", pady=(theme.px(6, self.ctx.scale), 0))

    # ---------------- rendering

    def _clear_tiles(self) -> None:
        for widget in self._tile_widgets:
            widget.destroy()
        self._tile_widgets = []
        self._buttons = {}
        self._images.clear()
        self.pager.pack_forget()
        for child in self.pager.winfo_children():
            child.destroy()

    def _show_page(self, message: dict) -> None:
        items = message.get("items") if isinstance(message.get("items"), list) else []
        self.total = message.get("total") if isinstance(message.get("total"), int) else None
        self.page_count = message.get("pageCount") if isinstance(message.get("pageCount"), int) else None
        self.has_more = bool(message.get("hasMore"))
        self._clear_tiles()
        for index, item in enumerate(items[:PAGE_SIZE]):
            if isinstance(item, dict):
                self._add_tile(item, index)
        self.canvas.yview_moveto(0)
        if self._reflow_job is not None:
            try:
                self.after_cancel(self._reflow_job)
            except tk.TclError:
                pass
        self._reflow_job = self.after_idle(self._reflow)
        count = len(items)
        if count:
            status = message.get("offline") and "settings.iconify_offline" or (
                message.get("cached") and "settings.iconify_cached" or "settings.iconify_results")
            end = self.start + count
            suffix = " \u00b7 %d-%d" % (self.start + 1, end)
            if self.total is not None:
                suffix += " / %d" % self.total
            self.status.configure(text=self.ctx.tr(status) + suffix)
        else:
            self.status.configure(text=self.ctx.tr("settings.iconify_empty"))
        self.retry.pack_forget()
        self._render_pager()

    def _add_tile(self, item: dict, index: int) -> None:
        palette = self.ctx.palette
        photo = None
        preview = item.get("preview")
        if isinstance(preview, str) and preview:
            try:
                photo = tk.PhotoImage(data=preview)
            except tk.TclError:
                photo = None
        icon_id = str(item.get("id") or "")
        text = _clip(item.get("name") or icon_id, 18)
        collection = _clip(item.get("collection"), 16)
        label = text + ("\n" + collection if collection else "")
        options = dict(bg=palette.card, fg=palette.text, activebackground=palette.surface_hover,
                       activeforeground=palette.text, relief="flat", bd=0, padx=theme.px(4, self.ctx.scale),
                       pady=theme.px(4, self.ctx.scale), font=self.ctx.fonts["small"],
                       justify="center", cursor="hand2", width=16,
                       highlightthickness=0,
                       command=lambda name=icon_id: self.select(name))
        if photo is not None:
            options.update(image=photo, compound="top")
        button = tk.Button(self.tiles, text=label, **options)
        if photo is not None:
            button.image = photo
            self._images[icon_id] = photo
        button.grid(row=index, column=0)
        self._tile_widgets.append(button)
        self._buttons[icon_id] = button
        button.bind("<Double-Button-1>", lambda _event, name=icon_id: self.select(name))

    def select(self, icon_id: str) -> None:
        if not icon_id:
            return
        self.selected_id = icon_id
        self.detail_generation += 1
        self.notices = ""
        self.apply_button.configure(state="disabled")
        self.license_button.configure(state="disabled")
        self.preview80.configure(image="")
        self.preview_actual.configure(image="")
        self._preview_images = []
        self.metadata.configure(text=icon_id)
        self.status.configure(text=self.ctx.tr("settings.iconify_loading"))
        for name, tile in self._buttons.items():
            tile.configure(relief="flat", bd=0,
                           highlightthickness=1 if name == icon_id else 0,
                           highlightbackground=self.ctx.palette.accent)
        self._send("details", icon_id=icon_id)

    def _show_detail(self, detail: dict) -> None:
        if str(detail.get("id") or "") != self.selected_id:
            return
        lines = [str(detail.get(key) or "") for key in ("id", "collection")]
        author = str(detail.get("author") or "")
        license_name = str(detail.get("license") or "")
        if author:
            lines.append(self.ctx.tr("settings.iconify_author") + ": " + author)
        if license_name:
            lines.append(self.ctx.tr("settings.iconify_license") + ": " + license_name)
        self.metadata.configure(text="\n".join(line for line in lines if line))
        self.notices = dialogs.license_text([detail], "")
        for name, target in (("preview80", self.preview80), ("previewActual", self.preview_actual)):
            image = detail.get(name)
            if not isinstance(image, str) or not image:
                continue
            try:
                photo = tk.PhotoImage(data=image)
            except tk.TclError:
                continue
            self._preview_images.append(photo)
            target.configure(image=photo)
        self.apply_button.configure(state="normal")
        self.license_button.configure(state="normal" if self.notices else "disabled")
        self.status.configure(text=self.ctx.tr("settings.iconify_selected"))

    def _render_pager(self) -> None:
        for child in self.pager.winfo_children():
            child.destroy()
        if not self._tile_widgets and self.start == 0:
            self.pager.pack_forget()
            return
        self.pager.pack(fill="x", pady=(theme.px(6, self.ctx.scale), 0))
        page = self.start // PAGE_SIZE
        if self.page_count is not None:
            last = max(0, self.page_count - 1)
        else:
            last = page + (1 if self.has_more else 0)
        self._pager_button("<", max(0, self.start - PAGE_SIZE), page > 0)
        numbers = self._page_numbers(page, last)
        prior = -1
        for number in numbers:
            if prior >= 0 and number - prior > 1:
                tk.Label(self.pager, text="\u2026", bg=self.ctx.palette.base,
                         fg=self.ctx.palette.muted, width=2).pack(side="left")
            self._pager_button(str(number + 1), number * PAGE_SIZE, True, number == page)
            prior = number
        self._pager_button(">", self.start + PAGE_SIZE, self.has_more or page < last)

    @staticmethod
    def _page_numbers(page: int, last: int) -> list[int]:
        if last < 7:
            return list(range(last + 1))
        middle = max(1, min(page - 1, last - 3))
        return sorted(set([0] + list(range(middle, middle + 3)) + [last]))

    def _pager_button(self, text: str, target: int, enabled: bool, selected: bool = False) -> None:
        palette = self.ctx.palette
        button = tk.Button(self.pager, text=text, command=lambda: self.search(target), relief="flat", bd=0,
                           bg=palette.selected if selected else palette.card, fg=palette.text,
                           activebackground=palette.surface_hover, activeforeground=palette.text,
                           font=self.ctx.fonts["small"], cursor="hand2", highlightthickness=0,
                           width=max(2, len(text) + 1), state="normal" if enabled else "disabled")
        button.pack(side="left", padx=theme.px(2, self.ctx.scale))

    def _show_license(self) -> None:
        if self.notices:
            dialogs.show_text(self, self.ctx.tr("settings.iconify_licenses"), self.notices,
                              self.ctx.palette, self.ctx.fonts, self.ctx.scale,
                              self.ctx.tr("settings.close"))

    def _all_licenses(self) -> None:
        self.ctx.client.catalog("licenses", size=self.size)

    # ---------------- state

    def _refresh_current(self) -> None:
        device = None
        for item in self.ctx.state.get("devices") or []:
            if isinstance(item, dict) and item.get("key") == self.device_key:
                device = item
                break
        name = device.get("customIconName") if isinstance(device, dict) else ""
        if isinstance(name, str) and name:
            text = self.ctx.tr("settings.iconify_current") + ": " + name
        else:
            text = self.ctx.tr("settings.iconify_default")
        self.current.configure(text=text)
        hint = self.ctx.tr("settings.iconify_hint")
        if isinstance(device, dict) and device.get("customIconUnavailable"):
            hint += "\n\n" + self.ctx.tr("settings.iconify_saved_unavailable")
        self.hint.configure(text=hint)
