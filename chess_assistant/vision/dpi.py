"""DPI awareness and coordinate conversion.

Windows display scaling (125%, 150%...) makes apps draw bigger. A program that is not
"DPI aware" is lied to: Windows gives it scaled coordinates, so screenshots and window
positions stop matching. We declare the process "per-monitor DPI aware v2", which means
every coordinate we see is a real physical pixel on every monitor.

Qt 6 does this automatically when a QApplication is created. Scripts that capture the
screen without Qt (the tools/ scripts) must call make_dpi_aware() first.
"""
from __future__ import annotations

import ctypes
import sys

# Special handle value meaning "per-monitor aware v2" (from the Windows SDK).
_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)


def make_dpi_aware() -> None:
    """Call once at program start, before any capture or window is created."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(_PER_MONITOR_AWARE_V2)
    except (AttributeError, OSError):
        # Older Windows: fall back to the Windows 8.1 API (2 = per-monitor aware).
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()


def physical_to_logical(
    x: float,
    y: float,
    monitor_phys_origin: tuple[int, int],
    monitor_logical_origin: tuple[int, int],
    dpr: float,
) -> tuple[float, float]:
    """Convert a physical pixel (mss) to a Qt logical pixel on the same monitor.

    dpr is Qt's devicePixelRatio for that monitor: 1.0 at 100%, 1.25 at 125%, 1.5 at 150%.
    """
    px, py = monitor_phys_origin
    lx, ly = monitor_logical_origin
    return (x - px) / dpr + lx, (y - py) / dpr + ly


def physical_monitor_rects() -> dict[str, tuple[int, int, int, int]]:
    """Every monitor's rectangle in physical pixels, keyed by device name (like DISPLAY1 with a backslash-dot prefix).

    Qt's QScreen.name() returns the same device name on Windows, which is how a QScreen
    (logical pixels) is matched with its physical rectangle. Needs DPI awareness (Qt sets it).
    Returns (left, top, right, bottom).
    """
    if sys.platform != "win32":
        return {}
    from ctypes import wintypes

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                    ("szDevice", wintypes.WCHAR * 32)]

    out: dict[str, tuple[int, int, int, int]] = {}
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                       ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def callback(hmon, _hdc, _rect, _data):
        info = MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            out[info.szDevice] = (r.left, r.top, r.right, r.bottom)
        return 1

    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(callback), 0)
    return out
