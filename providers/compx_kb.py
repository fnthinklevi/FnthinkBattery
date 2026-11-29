# Copyright (c) 2026 fnthinklevi
# SPDX-License-Identifier: MIT

"""Compx 2.4 GHz keyboards on receiver 3554:FA09 (MCHOSE G98 and siblings).

The receiver is a bare dongle: the keyboard itself never appears on USB in 2.4 GHz
mode, everything goes through this device. Its command collection is ff02:0002 on
interface 1 with 20-byte input and output reports and report id 0x13. Two command
sets are documented for that collection:

  * ``0x05`` (PSD / identity) - the Compx keyboard protocol used by AULA's own
    F75/F99 Pro, captured from AULA HUB and replayed on hardware by
    dark_siders/keyboard-control, src/devices/aula_f75.rs ("Ресивер 2.4G
    (Compx 3554:FA09)", confirmed 2026-09-14). The receiver answers

        13 0A 01 00 04 <fw> <level> 01 ...

    with the level in byte 6 and byte 7 = 0x01 for the 2.4 GHz link. The F75 note
    is explicit that the F99's command 0x0B gets *no* answer on this receiver and
    that 0x05 carries both identity and the charge.

  * ``0x4A`` (getBattery) - MCHOSE's own web driver (M HUB), the exchange
    providers/mchose_kb.py reads from 41E4:2001/2004. Same 20-byte report id 0x13,
    answer ``13 4A 01 00 02 <level> <flags> ... <sum>``.

MCHOSE's plain G98 enumerates as ``3554:FA09`` "CX 2.4G Wireless Receiver", not as
the 41E4 pair, so neither existing provider can read it: pulsar.py only claims the
17-byte Compx *mouse* frame, and Windows refuses that write on a 20-byte output
report (ERROR_INVALID_PARAMETER, 87) - the reason issue #247 reports this receiver
as silent. This provider sends both 20-byte candidates and accepts whichever
answer arrives, so a G98 serves either firmware generation.

The receiver does not answer while the keyboard sleeps on the link (the F75 notes
say a key press wakes it), so the query is retried over ~0.6 s per frame and the
icon is allowed to refresh on input (wake_on_input). Silence is the offline signal
and the last level is kept, greyed, for ASLEEP_KEEP seconds.
"""
from __future__ import annotations

import time
from typing import Dict, List, Optional, Tuple

try:
    import hid
except ImportError:              # pragma: no cover
    hid = None

from . import hidlist
from .base import DeviceStatus, Provider, hexdump, log

VID = 0x3554
PID = 0xFA09
PAGE, USAGE = 0xFF02, 0x0002
INTERFACE = 1
REPORT_SIZE = 20

REPORT_ID = 0x13
CMD_PSD = 0x05                  # Compx / AULA F75: identity + charge in one answer
CMD_MCHOSE = 0x4A               # MCHOSE M HUB getBattery
PSD_HEADER = 0x0A               # second byte of the 0x05 answer
MCHOSE_HEADER = 0x4A            # second byte of the 0x4A answer

ATTEMPTS = 3
WINDOW = 0.6                    # s to wait for each frame (answer is ~30 ms awake)
READ_MS = 100
ASLEEP_KEEP = 300               # s a silent receiver keeps showing its last level

# The dongle reports itself as "CX" / "2.4G Wireless Receiver"; both are the ODM's
# strings, not a model name, so the known board is shown instead.
DEFAULT_NAME = "MCHOSE G98"
GENERIC_NAMES = {"", "CX", "2.4G WIRELESS RECEIVER", "CX 2.4G WIRELESS RECEIVER",
                 "2.4G RECEIVER"}


def psd_request() -> List[int]:
    """The 0x05 query: report id 0x13, command, zeros (20 bytes)."""
    frame = [REPORT_ID, CMD_PSD]
    return frame + [0x00] * (REPORT_SIZE - len(frame))


def mchose_request() -> List[int]:
    """The M HUB getBattery frame: 13 4A 01 + 16 zeros + additive checksum."""
    body = [REPORT_ID, CMD_MCHOSE, 0x01] + [0x00] * 16
    return body + [sum(body) & 0xFF]


def parse_reply(resp) -> Optional[Tuple[int, Optional[bool]]]:
    """(level, charging) from either answer, or None.

    ``charging`` is None when the answer does not carry a charge state. The 0x05
    (PSD) answer only proves the board is on the 2.4 GHz link; its byte 7 is a
    link flag, not a charging flag. The 0x4A answer carries MCHOSE's flags byte:
    the high nibble is the charge state (0 = on battery, 1 = charging), the same
    semantics providers/mchose_kb.py measured on the K87/G98 Pro. The 0x4A query
    is therefore sent first, so a board that answers both still reports whether
    it is charging.
    """
    if not isinstance(resp, (bytes, bytearray, list, tuple)):
        return None
    try:
        r = bytes(resp)
    except (TypeError, ValueError):
        return None
    if len(r) != REPORT_SIZE or r[0] != REPORT_ID:
        return None

    if r[1] == PSD_HEADER:
        level, link = r[6], r[7]
        if link != 0x01 or not 0 < level <= 100:
            return None
        return level, None

    if r[1] == MCHOSE_HEADER and r[2] == 0x01 and r[3] == 0x00:
        if r[-1] != (sum(r[:-1]) & 0xFF):
            return None
        level = r[5]
        if not 0 < level <= 100:
            return None
        state = (r[6] >> 4) & 0x0F
        return level, (None if state > 1 else bool(state))

    return None


class CompxKeyboardProvider(Provider):
    name = "compx_kb"

    def __init__(self):
        self._diag: List[str] = []
        # key -> (name, level, charging, when it was last read)
        self._last: Dict[str, Tuple[str, int, Optional[bool], float]] = {}

    def _read(self, path: bytes) -> Optional[Tuple[int, Optional[bool]]]:
        dev = hid.device()
        try:
            dev.open_path(path)
        except (OSError, IOError) as e:
            self._diag.append(f"    open: {e}")
            return None
        try:
            try:
                dev.set_nonblocking(False)
            except Exception:
                pass
            # key-press events share this collection; drop the stale tail first
            while True:
                try:
                    if not dev.read(REPORT_SIZE, 1):
                        break
                except (OSError, ValueError):
                    break
            for attempt in range(ATTEMPTS):
                for frame, cmd in ((mchose_request(), "4a"), (psd_request(), "05")):
                    try:
                        sent = dev.write(frame)
                    except (OSError, ValueError) as e:
                        self._diag.append(f"    write({cmd}): {e}")
                        continue
                    if type(sent) is not int or sent != REPORT_SIZE:
                        self._diag.append(f"    write({cmd}) refused/short ({sent})")
                        continue
                    deadline = time.time() + WINDOW
                    while time.time() < deadline:
                        try:
                            resp = dev.read(REPORT_SIZE, READ_MS)
                        except (OSError, ValueError) as e:
                            self._diag.append(f"    read({cmd}): {e}")
                            break
                        if not resp:
                            continue
                        got = parse_reply(resp)
                        if got:
                            self._diag.append(f"    answer {cmd} (attempt {attempt + 1}): "
                                              f"{hexdump(resp, 10)} -> {got[0]}%")
                            return got
            self._diag.append("    no answer on 0x05 or 0x4A (keyboard asleep?)")
            return None
        finally:
            try:
                dev.close()
            except Exception:
                pass

    def poll(self) -> List[DeviceStatus]:
        self._diag = []
        if hid is None:
            return []
        try:
            infos = hidlist.enumerate(VID)
        except Exception as e:  # pragma: no cover
            log.warning("hid.enumerate(compx_kb): %s", e)
            return []

        out: List[DeviceStatus] = []
        seen = set()
        present = False
        for d in infos:
            if d.get("vendor_id") != VID or d.get("product_id") != PID:
                continue
            if (d.get("usage_page"), d.get("usage")) != (PAGE, USAGE):
                continue
            if d.get("interface_number") != INTERFACE:
                continue
            present = True
            key = f"compx_kb:{PID:04x}"
            if key in seen:
                continue
            product = (d.get("product_string") or "").strip()
            name = DEFAULT_NAME if product.upper() in GENERIC_NAMES else product
            self._diag.append(f"[COMPX-KB] {name} pid={PID:04x} product='{product}'")
            got = self._read(d["path"])
            if not got:
                continue
            level, charging = got
            seen.add(key)
            self._last[key] = (name, level, charging, time.time())
            state = (" charging" if charging else " on 2.4G"
                     if charging is not None else " charge state unknown")
            self._diag.append(f"  -> {key}: {level}%{state}")
            out.append(DeviceStatus(key, name, level, bool(charging), True, "compx_kb",
                                    kind="keyboard", wake_on_input=True,
                                    charging_known=charging is not None))

        if present and not seen:
            # the receiver is plugged in but the board did not answer: show it asleep,
            # with the last level while it is recent, so a key press refreshes it
            key = f"compx_kb:{PID:04x}"
            last = self._last.get(key)
            fresh = last is not None and time.time() - last[3] <= ASLEEP_KEEP
            out.append(DeviceStatus(key, last[0] if last else DEFAULT_NAME,
                                    last[1] if fresh else None,
                                    bool(last[2]) if fresh else False, False,
                                    "compx_kb", kind="keyboard", wake_on_input=True,
                                    charging_known=bool(fresh and last[2] is not None)))
        return out

    def diagnostics(self) -> List[str]:
        return list(self._diag)
