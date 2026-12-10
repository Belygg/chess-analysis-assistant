"""Screen capture with mss. Returns images as numpy arrays in OpenCV's BGR order."""
from __future__ import annotations

import mss
import numpy as np

from chess_assistant.core.models import Rect


class ScreenCapture:
    """Keep one mss handle open; it is faster than reopening it for every frame.

    Note: an mss handle must be used from the thread that created it, so create the
    ScreenCapture inside the worker thread that uses it.
    """

    def __init__(self) -> None:
        self._sct = mss.mss()

    @property
    def monitors(self) -> list[dict]:
        """mss monitor list: index 0 is the whole virtual desktop, 1.. are real monitors."""
        return self._sct.monitors

    def grab_monitor(self, index: int = 1) -> np.ndarray:
        return self._to_bgr(self._sct.grab(self._sct.monitors[index]))

    def grab_rect(self, rect: Rect) -> np.ndarray:
        region = {"left": rect.left, "top": rect.top, "width": rect.width, "height": rect.height}
        return self._to_bgr(self._sct.grab(region))

    def close(self) -> None:
        self._sct.close()

    @staticmethod
    def _to_bgr(shot) -> np.ndarray:
        # mss gives BGRA; drop the alpha channel and copy into a normal array.
        return np.array(shot)[:, :, :3].copy()
