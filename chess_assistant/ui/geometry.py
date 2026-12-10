"""Pure math for the overlay (no Qt here, so it is easy to test).

- square_center: where a square's middle is inside the overlay window.
- arrow_polygon: outline of an arrow from one point to another.
- physical_rect_to_logical: board rectangle from the screenshot (physical pixels)
  to Qt window coordinates (logical pixels) on the board's monitor.
"""
from __future__ import annotations

import math

import chess

from chess_assistant.core.models import Rect
from chess_assistant.vision.dpi import physical_to_logical


def square_center(square: chess.Square, board_size: float, white_bottom: bool) -> tuple[float, float]:
    """Center of `square` in overlay coordinates; the overlay covers exactly the board."""
    sq = board_size / 8
    file, rank = chess.square_file(square), chess.square_rank(square)
    col = file if white_bottom else 7 - file
    row = 7 - rank if white_bottom else rank
    return (col + 0.5) * sq, (row + 0.5) * sq


def arrow_polygon(x1: float, y1: float, x2: float, y2: float,
                  width: float, head_len: float, head_width: float) -> list[tuple[float, float]]:
    """7-point outline of an arrow whose tip is at (x2, y2)."""
    length = math.hypot(x2 - x1, y2 - y1)
    if length == 0:
        return []
    ux, uy = (x2 - x1) / length, (y2 - y1) / length   # unit vector along the arrow
    nx, ny = -uy, ux                                   # unit vector across it
    head_len = min(head_len, length * 0.6)
    bx, by = x2 - ux * head_len, y2 - uy * head_len    # where the head starts
    w, hw = width / 2, head_width / 2
    return [
        (x1 + nx * w, y1 + ny * w),
        (bx + nx * w, by + ny * w),
        (bx + nx * hw, by + ny * hw),
        (x2, y2),
        (bx - nx * hw, by - ny * hw),
        (bx - nx * w, by - ny * w),
        (x1 - nx * w, y1 - ny * w),
    ]


def physical_rect_to_logical(rect: Rect, monitor_phys_origin: tuple[int, int],
                             monitor_logical_origin: tuple[int, int], dpr: float) -> tuple[float, float, float, float]:
    """(x, y, width, height) in Qt logical pixels."""
    x, y = physical_to_logical(rect.left, rect.top, monitor_phys_origin, monitor_logical_origin, dpr)
    return x, y, rect.width / dpr, rect.height / dpr
