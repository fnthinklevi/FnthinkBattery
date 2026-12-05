"""The settings window, written in tkinter.

Replaces the C#/WinUI 3 settings application. The parent process
(``fnthink.settings_host``) still owns application state; this package only
draws it and sends edits back over the JSON Lines protocol.
"""
from __future__ import annotations

__all__ = ["main"]


def main(argv=None) -> int:
    from .app import main as run

    return run(argv)
