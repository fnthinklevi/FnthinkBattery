"""JSON Lines client for the settings backend.

The parent process (fnthink.settings_host) owns application state and writes one
JSON object per line to our standard output. This module speaks that protocol
and never touches application data itself: everything arrives in the ``state``
message and every edit is a ``command`` the backend validates.

The wire format is shared with the retired C# window, so the message shapes are
fixed. Keep them in sync with ``fnthink/settings_host.py``.
"""
from __future__ import annotations

import json
import os
import queue
import sys
import threading
import time

PROTOCOL = 1
MAX_MESSAGE = 4 * 1024 * 1024
# The backend answers a handshake within seconds; a longer wait means it died.
STARTUP_TIMEOUT = 12.0


class ProtocolError(Exception):
    """The backend sent a line this client cannot accept."""


def sanitize(value):
    """Replace unpaired UTF-16 surrogates in every string of a JSON value.

    Windows drivers can hand us a device name containing a lone surrogate (see
    ``i18n.tooltip``). A str with one of those cannot be encoded as UTF-8, and
    the settings wire is UTF-8. Sanitizing at both ends of the pipe keeps one
    broken driver string from taking down the whole settings window; the
    replacement character is visible, while the device key still identifies
    the device for every command.
    """
    if isinstance(value, str):
        return "".join("\ufffd" if 0xD800 <= ord(character) <= 0xDFFF else character
                       for character in value)
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, tuple):
        return tuple(sanitize(item) for item in value)
    if isinstance(value, dict):
        return {sanitize(key) if isinstance(key, str) else key: sanitize(item)
                for key, item in value.items()}
    return value


def encode(message: dict) -> str:
    """One wire line, UTF-8, no spaces around separators."""
    message = sanitize(message)
    return json.dumps(message, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"


def decode(line: str) -> dict:
    """Validate one line before any field is read."""
    if not isinstance(line, str):
        raise ProtocolError("settings message is not text")
    # surrogatepass only makes the length check total; the parsed strings are
    # sanitized below before any caller sees them.
    if len(line.encode("utf-8", "surrogatepass")) > MAX_MESSAGE:
        raise ProtocolError("settings message too large")
    try:
        message = json.loads(line)
    except ValueError as error:
        raise ProtocolError("invalid settings JSON: %s" % error) from error
    if not isinstance(message, dict) or not isinstance(message.get("type"), str):
        raise ProtocolError("settings message has no type")
    return sanitize(message)


def _open_standard(handle_id: int, mode: str):
    """Wrap a Win32 standard handle when Python's own stream is None.

    A windowed executable (pythonw, PyInstaller --noconsole) sets sys.stdin and
    sys.stdout to None even when the parent passed real pipes. The handles are
    still there; open them so the protocol works in the packaged app too.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        import msvcrt

        kernel32 = ctypes.windll.kernel32
        kernel32.GetStdHandle.restype = ctypes.c_void_p
        handle = kernel32.GetStdHandle(handle_id)
        invalid = ctypes.c_void_p(-1).value
        if not handle or handle == invalid:
            return None
        flags = os.O_RDONLY if "r" in mode else 0
        descriptor = msvcrt.open_osfhandle(int(handle), flags)
        return open(descriptor, mode, encoding="utf-8", newline="", buffering=1)
    except (ImportError, OSError, ValueError):
        return None


def _utf8_stream(stream, handle_id: int, mode: str):
    """Use UTF-8 on a standard stream, whatever Windows chose for its console.

    PyInstaller's windowed bootloader can leave sys.stdin/sys.stdout as text
    wrappers with the ANSI code page. The parent always writes and reads UTF-8
    JSON Lines, so re-encode those wrappers before the first read or write.
    """
    if stream is not None:
        try:
            stream.reconfigure(encoding="utf-8", errors="strict", newline="")
            return stream
        except (AttributeError, OSError, ValueError):
            pass
    return _open_standard(handle_id, mode)


def standard_streams():
    """The protocol streams, always decoded and encoded as UTF-8."""
    reader = _utf8_stream(sys.stdin, -10, "r")
    writer = _utf8_stream(sys.stdout, -11, "w")
    return reader, writer


class SettingsClient:
    """Blocking handshake, then a reader thread feeding a queue for the UI.

    Tk owns the main thread, so reads happen on a daemon thread and the window
    drains :meth:`poll` from an ``after`` callback. Writes take a lock because
    the reader thread answers ``shutdown`` while the UI may still close.
    """

    def __init__(self, reader=None, writer=None):
        if reader is None or writer is None:
            standard_reader, standard_writer = standard_streams()
            reader = reader if reader is not None else standard_reader
            writer = writer if writer is not None else standard_writer
        self._reader = reader
        self._writer = writer
        if self._reader is None or self._writer is None:
            raise ProtocolError("settings process has no stdin/stdout pipe")
        self._write_lock = threading.Lock()
        self._incoming: "queue.Queue[dict]" = queue.Queue()
        self._closed = threading.Event()
        self._thread = None
        self._next_id = 0
        self.session = ""
        self.state: dict = {}

    # ---------------- transport

    def _send(self, message: dict) -> None:
        with self._write_lock:
            self._writer.write(encode(message))
            self._writer.flush()

    def _read(self) -> dict:
        line = self._reader.readline(MAX_MESSAGE + 1)
        if not line:
            raise ProtocolError("settings backend closed the stream")
        if not line.endswith("\n"):
            raise ProtocolError("unterminated or oversized settings message")
        return decode(line)

    def start(self, timeout: float = STARTUP_TIMEOUT) -> dict:
        """Send ``hello`` and return the first ``state``.

        The backend may answer out of order only in the sense that ``welcome``
        carries the session id the state is checked against; anything else
        before the state is a protocol violation.
        """
        self._send({"type": "hello", "protocol": PROTOCOL, "uiVersion": "1"})
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProtocolError("settings handshake timed out")
            # readline has no deadline; the parent enforces its own 12 s limit
            # and kills the process, so a hang here ends with a dead pipe.
            message = self._read()
            kind = message["type"]
            if kind == "welcome":
                if message.get("protocol") != PROTOCOL or not isinstance(message.get("sessionId"), str):
                    raise ProtocolError("incompatible settings protocol")
                self.session = message["sessionId"]
                continue
            if kind == "state":
                if message.get("protocol") != PROTOCOL or message.get("sessionId") != self.session:
                    raise ProtocolError("settings session mismatch")
                self.state = message
                break
            if kind == "shutdown":
                raise ProtocolError("settings backend shut down during initialization")
            raise ProtocolError("unexpected settings message: " + kind)
        self._thread = threading.Thread(target=self._read_loop, name="settings-reader", daemon=True)
        self._thread.start()
        return self.state

    def _read_loop(self) -> None:
        try:
            while not self._closed.is_set():
                self._incoming.put(self._read())
        except (ProtocolError, OSError, ValueError):
            self._closed.set()
            self._incoming.put({"type": "transportClosed"})

    def poll(self, timeout: float = 0.0):
        """Next backend message, or None. Never blocks the Tk thread by default."""
        try:
            return self._incoming.get(timeout=timeout) if timeout else self._incoming.get_nowait()
        except queue.Empty:
            return None

    @property
    def closed(self) -> bool:
        return self._closed.is_set()

    # ---------------- requests

    def _request_id(self) -> int:
        self._next_id = (self._next_id + 1) % 2147483647
        return self._next_id

    def command(self, name: str, args: dict | None = None) -> int:
        request = self._request_id()
        self._send({"type": "command", "protocol": PROTOCOL, "id": request,
                    "name": name, "args": args or {}})
        return request

    def catalog(self, action: str, *, device_key: str | None = None, query: str = "",
                start: int = 0, size: int = 50, icon_id: str = "") -> int:
        request = self._request_id()
        self._send({"type": "catalog", "protocol": PROTOCOL, "id": request, "action": action,
                    "deviceKey": device_key, "query": query, "start": start,
                    "size": size, "iconId": icon_id})
        return request

    def preview(self, device_key: str | None, transition: bool = False) -> int:
        request = self._request_id()
        message = {"type": "preview", "id": request, "deviceKey": device_key}
        if transition:
            message["transition"] = True
        self._send(message)
        return request

    def visibility(self, visible: bool, request_id: int | None = None) -> None:
        message = {"type": "visibility", "visible": bool(visible)}
        if request_id is not None:
            message["requestId"] = request_id
        self._send(message)

    def closing(self) -> None:
        self._send({"type": "closing"})

    def close(self) -> None:
        self._closed.set()
