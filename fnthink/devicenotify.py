# Copyright (c) 2026 fnthinklevi
# SPDX-License-Identifier: MIT

"""Wake the poller when Windows reports a device connection or removal.

The app polls on a timer, so a mouse that was just paired could wait up to a
minute for its first reading. Windows broadcasts WM_DEVICECHANGE to every
top-level window; a hidden window of our own can hear it, and a short debounce
lets the driver finish enumerating before the poll starts.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading

log = logging.getLogger("fnthink_battery")

WM_DEVICECHANGE = 0x0219
DBT_DEVICEARRIVAL = 0x8000
DBT_DEVICEREMOVECOMPLETE = 0x8004
DBT_DEVNODES_CHANGED = 0x0007   # what an unregistered top-level window actually receives
                                # for a USB/Bluetooth HID connect or disconnect
DEVICE_EVENTS = (DBT_DEVICEARRIVAL, DBT_DEVICEREMOVECOMPLETE, DBT_DEVNODES_CHANGED)
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002

CLASS_NAME = "FnthinkBatteryDeviceChange"


class DeviceChangeWatcher:
    """A hidden top-level window and its message loop, on a thread of its own."""

    def __init__(self, notify, *, debounce: float = 2.0):
        self._notify = notify
        self._debounce = debounce
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._running = False
        self._hwnd = None
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    def start(self) -> bool:
        if sys.platform != "win32":
            return False
        if self._thread is not None:
            return self._running
        self._thread = threading.Thread(target=self._run, name="device-events", daemon=True)
        self._thread.start()
        return self._ready.wait(2) and self._running

    def running(self) -> bool:
        return self._running

    def stop(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            hwnd = self._hwnd
        if hwnd:
            try:
                ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass

    # ---------------- thread
    def _schedule(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            timer = threading.Timer(self._debounce, self._fire)
            timer.daemon = True
            self._timer = timer
            timer.start()

    def _fire(self) -> None:
        with self._lock:
            self._timer = None
            if not self._running:
                return
        try:
            self._notify()
        except Exception:
            log.exception("device events: the refresh request failed")

    def _run(self) -> None:
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        wndproc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                          wintypes.WPARAM, wintypes.LPARAM)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", wndproc_type),
                        ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                        ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                        ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                        ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.CreateWindowExW.restype = wintypes.HWND

        def on_message(hwnd, msg, wparam, lparam):
            if msg == WM_DEVICECHANGE and wparam in DEVICE_EVENTS:
                self._schedule()
                return 0
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        proc = wndproc_type(on_message)
        hinstance = kernel32.GetModuleHandleW(None)
        wc = WNDCLASS(0, proc, 0, 0, hinstance, None, None, None, None, CLASS_NAME)
        atom = user32.RegisterClassW(ctypes.byref(wc))
        if not atom and ctypes.get_last_error() not in (0, 1410):   # 1410: class exists
            log.warning("device events: RegisterClass failed (%s)", ctypes.get_last_error())
            self._ready.set()
            return
        # A top-level window (no parent): only those receive the broadcast.
        hwnd = user32.CreateWindowExW(0, CLASS_NAME, CLASS_NAME, 0, 0, 0, 0, 0,
                                      None, None, hinstance, None)
        if not hwnd:
            log.warning("device events: CreateWindow failed (%s)", ctypes.get_last_error())
            self._ready.set()
            return
        self._hwnd = hwnd
        self._running = True
        self._ready.set()
        log.info("device events: listening for WM_DEVICECHANGE")
        message = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
        finally:
            self._running = False
            self._hwnd = None
            try:
                user32.UnregisterClassW(CLASS_NAME, hinstance)
            except Exception:
                pass
