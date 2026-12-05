"""The settings window, written in tkinter.

The parent process (``fnthink.settings_host``) owns application state; this
package only draws it and sends edits back over the JSON Lines protocol.
"""
from __future__ import annotations

__all__ = ["main"]


def main(argv=None) -> int:
    from .app import main as run

    return run(argv)
