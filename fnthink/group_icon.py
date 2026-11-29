# Copyright (c) 2026 fnthinklevi
# SPDX-License-Identifier: MIT

"""One tray icon for every device: a single ring cut into one segment per device.

The per-device icons in `icons.py` answer "how full is this device?". A tray with
four of them is unreadable at 16 px, so this module draws one ring whose segments
are the devices: each segment is filled to that device's level and takes the same
colour rules as a single ring (green while charging, amber near the low alert,
red at or below it). A small badge carries the device count, and a bolt marks a
charging device when there is room for it.
"""
from __future__ import annotations

import math
from typing import Iterable, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from . import icons

SS = 4                                  # supersampling, as in icons.py
SIZE = icons.SIZE
GAP = 10.0                              # degrees left blank between two segments


def render(devices: Sequence[Tuple[Optional[int], bool, bool, int, str]],
           *, light_taskbar: Optional[bool] = None, size: int = SIZE, pulse: float = 1.0,
           ring_style: str = "thin", count_badge: bool = True) -> Image.Image:
    """Draw the aggregate icon.

    `devices` holds (level, charging, online, low threshold, kind) per device.
    One device is drawn exactly like the single-device icon, so switching the
    aggregate mode on changes nothing while only one device is connected.
    """
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise ValueError("icon size must be a positive integer")
    if light_taskbar is None:
        light_taskbar = icons.taskbar_is_light()
    fg = (0, 0, 0) if light_taskbar else (255, 255, 255)
    items = list(devices)
    if not items:
        return icons.render(None, False, False, light_taskbar=light_taskbar, size=size,
                            ring_style=ring_style)
    if len(items) == 1:
        level, charging, online, low, kind = items[0]
        return icons.render(level, charging, online, low, light_taskbar, kind,
                            pulse=pulse, size=size, ring_style=ring_style)

    shown = items[:4]                   # more segments than four turn into mush at 16 px
    s = SIZE * SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = 31.5 * SS
    width = round((4.0 if ring_style == "thin" else 6.5) * SS)
    box = (s / 2 - radius, s / 2 - radius, s / 2 + radius, s / 2 + radius)

    d.ellipse(box, outline=fg + (icons.neutral_alpha(70),), width=width)
    span = 360.0 / len(shown)
    for index, (level, charging, online, low, _kind) in enumerate(shown):
        start = -90 + index * span + GAP / 2
        end = -90 + (index + 1) * span - GAP / 2
        d.arc(box, start, end, fill=fg + (icons.neutral_alpha(45),), width=width)
        if not online:
            continue                    # asleep: the faint track only
        colour = icons.arc_color(level, charging, low, fg)
        # A single ring keeps a full battery faint so it does not glare; in a group
        # every segment must read at the same strength, otherwise a 100% segment
        # looks like an empty track next to a 56% one.
        opacity = 255
        if level is None:
            # Unknown but connected: a steady half segment, never a made-up level.
            middle = start + (end - start) / 2
            d.arc(box, start, middle, fill=colour + (opacity,), width=width)
            _caps(d, box, radius, width, start, middle, colour + (opacity,))
            continue
        filled = end - start
        if level < 100:
            filled *= max(level, 2) / 100.0
        d.arc(box, start, start + filled, fill=colour + (opacity,), width=width)
        _caps(d, box, radius, width, start, start + filled, colour + (opacity,))

    sampling = Image.Resampling.BOX if size < SIZE else Image.Resampling.LANCZOS
    img = img.resize((size, size), sampling)
    if count_badge and len(items) > 1:
        _count(img, size, len(items), fg)
    return img


def _caps(d: ImageDraw.ImageDraw, box, radius: float, width: float,
          start: float, end: float, colour) -> None:
    """Round the ends of an arc, as icons.render does for its single ring."""
    rr = radius - width / 2
    for angle in (start, end):
        t = math.radians(angle)
        x, y = box[0] + radius + rr * math.cos(t), box[1] + radius + rr * math.sin(t)
        d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=colour)


def _count(img: Image.Image, size: int, count: int, fg: tuple) -> None:
    """The device count in the middle of the ring: a 24 px taskbar cannot fit a
    corner chip, but it can show one digit inside an empty ring."""
    d = ImageDraw.Draw(img)
    text = "9+" if count > 9 else str(count)
    d.text((size / 2, size / 2 - size * 0.02), text, fill=fg + (250,), anchor="mm",
           font=icons._font(max(7, round(size * 0.34))))


def describe(devices: Iterable[str]) -> str:
    """The tooltip: one line per device."""
    return "\n".join(text for text in devices if text)
