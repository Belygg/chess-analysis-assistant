"""Windows-only window tweaks for the overlay, done through ctypes.

- click-through: mouse clicks go to the window underneath (the browser),
- no-activate: the overlay never steals keyboard focus,
- exclude-from-capture: screenshots (ours included) don't see the overlay, so our own
  arrows never confuse the board reader. Needs Windows 10 version 2004 or newer.
"""
from __future__ import annotations

import ctypes
import logging
import sys

log = logging.getLogger(__name__)

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
LWA_COLORKEY = 0x1
LWA_ALPHA = 0x2

# The overlay paints this color where it should be see-through.
KEY_COLOR = (255, 0, 255)


def make_click_through(hwnd: int) -> None:
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.GetWindowLongW.restype = ctypes.c_long
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    # Qt's WindowTransparentForInput flag already sets LAYERED | TRANSPARENT; this makes sure.
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    if not style & WS_EX_LAYERED:
        log.warning("overlay window is not layered; clicks may not pass through")


def make_layered(hwnd: int) -> None:
    """Needed before use_color_key on a window that takes clicks (Qt doesn't layer those)."""
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, user32.GetWindowLongW(hwnd, GWL_EXSTYLE) | WS_EX_LAYERED)


def use_color_key(hwnd: int, opacity: float) -> bool:
    """Make KEY_COLOR pixels invisible and the rest `opacity` (0..1) see-through.

    Used instead of Qt's per-pixel transparency because Windows refuses to exclude
    per-pixel-transparent windows from screen capture (error 8 on Windows 10 22H2).
    """
    if sys.platform != "win32":
        return False
    r, g, b = KEY_COLOR
    return bool(ctypes.windll.user32.SetLayeredWindowAttributes(
        hwnd, r | (g << 8) | (b << 16), int(opacity * 255), LWA_COLORKEY | LWA_ALPHA))


def exclude_from_capture(hwnd: int) -> bool:
    """True if Windows accepted it. If False, hide the overlay while capturing instead."""
    if sys.platform != "win32":
        return False
    ok = bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE))
    if not ok:
        log.warning("SetWindowDisplayAffinity failed; the overlay may appear in screenshots")
    return ok
