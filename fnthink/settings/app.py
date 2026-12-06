"""Process entry point for ``fnthink_battery.pyw --settings``.

The backend (``fnthink.settings_host``) starts this process, owns the data and
talks JSON Lines over stdin/stdout. This module owns exactly one thing: the
window. It never reads config.json, never imports the tray, never polls devices.
"""
from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
import tkinter as tk

from . import theme, ui_scale
from .protocol import ProtocolError, SettingsClient
from .window import SettingsWindow
from .window_state import FILE_NAME, load, save

POLL_MS = 30


def _log() -> logging.Logger:
    logger = logging.getLogger("fnthink.settings")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("settings: %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="FnthinkBattery --settings", add_help=False)
    parser.add_argument("--data-dir", default="")
    parser.add_argument("--page", default="")
    known, _unknown = parser.parse_known_args(argv)
    return known


class SettingsApp:
    def __init__(self, client: SettingsClient, data_dir: Path, start_page: str = ""):
        self.client = client
        self.log = _log()
        self.state_file = data_dir / FILE_NAME
        self.ui_file = data_dir / ui_scale.FILE_NAME
        self.saved = load(self.state_file)
        self.ui_scale_mode = ui_scale.load(self.ui_file)
        self.start_page = start_page if start_page in (
            "general", "devices", "icons", "notifications", "advanced", "about") else ""

        initial = self.saved
        if self.start_page:
            initial = initial.with_page(self.start_page)
        payload = client.state
        self.window = SettingsWindow(
            root=self._make_root(),
            state=initial,
            palette=theme.palette(theme.is_light_theme()),
            labels=payload.get("labels") if isinstance(payload.get("labels"), dict) else {},
            client=client,
            on_close=self._on_close,
            on_page=self._on_page,
            ui_scale_mode=self.ui_scale_mode,
            on_ui_scale=self._on_ui_scale,
        )
        self.root = self.window.root
        self.closed = False
        self.root.after_idle(lambda: self.client.visibility(True))

    def _make_root(self) -> tk.Tk:
        theme.enable_dpi_awareness()
        self.log.info("dpi awareness=%s", theme.dpi_awareness())
        root = tk.Tk(className="FnthinkBatterySettings")
        root.tk.call("tk", "scaling", 1.0)  # sizes are computed from DPI ourselves
        return root

    def run(self) -> int:
        self.root.after(POLL_MS, self._pump)
        self.root.mainloop()
        return 0

    def _pump(self) -> None:
        if self.closed:
            return
        for _ in range(20):
            message = self.client.poll()
            if message is None:
                break
            try:
                self._handle(message)
            except Exception:  # one bad message must not kill the window
                self.log.exception("failed to handle %r", message.get("type"))
        if not self.closed:
            self.root.after(POLL_MS, self._pump)

    def _handle(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "show":
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()
            device = message.get("deviceKey")
            if isinstance(device, str) and device:
                self.window.selected_device_key = device
            page = message.get("page")
            if isinstance(page, str) and page:
                self.window.show_page(page, notify=False)
            self.window.apply_model(self.client.state)
            request = message.get("requestId")
            self.client.visibility(True, request if isinstance(request, int) else None)
        elif kind == "state":
            self.client.state = message
            self.window.apply_model(message)
        elif kind == "result":
            if not message.get("ok"):
                text = message.get("message") or message.get("errorCode") or ""
                self.window.show_error(str(text))
        elif kind == "catalog":
            self.window.handle_catalog(message)
        elif kind == "preview":
            self.window.handle_preview(message)
        elif kind == "shutdown":
            self._shutdown()
        elif kind == "transportClosed":
            self._shutdown()
        elif kind == "closing":
            self._shutdown()

    def _on_page(self, page: str) -> None:
        # The page is part of the window state only; no backend command needed.
        self.window.state = self.window.snapshot()

    def _on_ui_scale(self, mode: str) -> None:
        self.ui_scale_mode = ui_scale.normalize(mode)
        try:
            ui_scale.save(self.ui_file, self.ui_scale_mode)
        except (OSError, ValueError):
            self.log.exception("cannot save the interface scale")

    def _on_close(self, snapshot) -> None:
        try:
            save(self.state_file, snapshot)
        except (OSError, ValueError):
            self.log.exception("cannot save the window state")
        try:
            self.client.closing()
        except OSError:
            pass
        self.client.close()
        self.closed = True

    def _shutdown(self) -> None:
        if not self.closed:
            try:
                save(self.state_file, self.window.snapshot())
            except (OSError, ValueError):
                self.log.exception("cannot save the window state")
            self.closed = True
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main(argv: list[str] | None = None) -> int:
    arguments = parse_args(sys.argv[1:] if argv is None else argv)
    data_dir = Path(arguments.data_dir) if arguments.data_dir else Path.home() / ".fnthinkbattery"
    client = SettingsClient()
    try:
        client.start()
    except (ProtocolError, OSError) as error:
        _log().error("handshake failed: %s", error)
        return 1
    try:
        app = SettingsApp(client, data_dir, arguments.page)
    except tk.TclError as error:
        _log().error("cannot create window: %s", error)
        return 1
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
