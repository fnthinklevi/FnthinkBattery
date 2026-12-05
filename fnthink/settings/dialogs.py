"""Small modal viewers shared by the pages and the icon catalogue."""
from __future__ import annotations

import tkinter as tk

from . import theme
from .widgets import ActionButton


def show_text(parent, title: str, body: str, palette, fonts, scale: float, close: str) -> tk.Toplevel:
    window = tk.Toplevel(parent)
    window.title(title)
    window.configure(bg=palette.base)
    window.transient(parent.winfo_toplevel())
    window.geometry("%dx%d" % (theme.px(660, scale), theme.px(540, scale)))
    text = tk.Text(window, bg=palette.base, fg=palette.text, font=fonts["small"], wrap="word",
                   bd=0, padx=theme.px(14, scale), pady=theme.px(14, scale),
                   insertbackground=palette.text, selectbackground=palette.accent)
    scroll = tk.Scrollbar(window, command=text.yview, width=theme.px(12, scale))
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    text.insert("1.0", body)
    text.configure(state="disabled")
    ActionButton(window, close, window.destroy, palette, fonts, scale).pack(
        anchor="e", padx=theme.px(14, scale), pady=theme.px(10, scale))
    window.bind("<Escape>", lambda _event: window.destroy())
    window.focus_set()
    return window


def license_text(attributions, empty: str) -> str:
    rows = attributions if isinstance(attributions, list) else []
    if not rows:
        return empty
    blocks = []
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
        if block:
            blocks.append(block)
    return "\n\n".join(blocks)
