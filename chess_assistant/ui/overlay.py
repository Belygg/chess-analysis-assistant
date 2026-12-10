"""Transparent, click-through window that sits exactly on the board and draws move arrows.

Usage:
    overlay = OverlayWindow(cfg.overlay)
    overlay.place_on_board(board_geometry)   # board rect from the screenshot, physical pixels
    overlay.set_lines(analysis.lines)        # ranked engine lines → arrows
"""
from __future__ import annotations

import math
import sys

import chess
from PySide6.QtCore import QPointF, QRect, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPolygonF, QScreen
from PySide6.QtWidgets import QWidget

from chess_assistant.core.config import OverlayConfig
from chess_assistant.core.models import BoardGeometry, EngineLine, Rect
from chess_assistant.ui import win32
from chess_assistant.ui.geometry import arrow_polygon, physical_rect_to_logical, square_center
from chess_assistant.vision.dpi import physical_monitor_rects


def physical_rect_of_screen(screen: QScreen) -> tuple[int, int, int, int] | None:
    """(left, top, right, bottom) in physical pixels for a QScreen.

    QScreen.name() isn't the Windows device name in every Qt version, so screens are matched
    by geometry: Qt keeps each screen's top-left corner at its physical position and divides
    the size by the scale factor.
    """
    g, dpr = screen.geometry(), screen.devicePixelRatio()
    best, best_err = None, None
    for left, top, right, bottom in physical_monitor_rects().values():
        err = (abs(left - g.x()) + abs(top - g.y())
               + abs((right - left) - g.width() * dpr) + abs((bottom - top) - g.height() * dpr))
        if best_err is None or err < best_err:
            best, best_err = (left, top, right, bottom), err
    return best


def screen_for_physical_rect(rect: Rect) -> tuple[QScreen, tuple[int, int]]:
    """The QScreen showing the middle of `rect`, and that monitor's physical top-left corner."""
    cx, cy = rect.left + rect.width / 2, rect.top + rect.height / 2
    for screen in QGuiApplication.screens():
        phys = physical_rect_of_screen(screen)
        if phys and phys[0] <= cx < phys[2] and phys[1] <= cy < phys[3]:
            return screen, (phys[0], phys[1])
    primary = QGuiApplication.primaryScreen()
    return primary, (primary.geometry().x(), primary.geometry().y())


class OverlayWindow(QWidget):
    def __init__(self, cfg: OverlayConfig):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        # Windows: an opaque window whose KEY_COLOR pixels Windows cuts out (see win32.use_color_key).
        # Elsewhere: Qt's normal per-pixel transparency.
        self.color_key = sys.platform == "win32"
        if not self.color_key:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.cfg = cfg
        self.lines: list[EngineLine] = []
        self.selected = 0
        self.white_bottom = True
        self.board_size = 0.0          # logical pixels
        self.offset = QPointF(0, 0)    # sub-pixel shift: the window sits on whole logical pixels
        self.capture_exclusion = True    # set False before show() to debug with screenshots
        self.excluded_from_capture = False
        self._win32_done = False

    # --- placement -------------------------------------------------------------------
    def place_on_board(self, geometry: BoardGeometry) -> None:
        screen, phys_origin = screen_for_physical_rect(geometry.rect)
        logical_origin = (screen.geometry().x(), screen.geometry().y())
        x, y, w, h = physical_rect_to_logical(geometry.rect, phys_origin, logical_origin, screen.devicePixelRatio())
        left, top = math.floor(x), math.floor(y)
        self.offset = QPointF(x - left, y - top)
        self.board_size = w
        self.white_bottom = geometry.white_bottom
        self.setScreen(screen)
        self.setGeometry(QRect(left, top, math.ceil(w + 1), math.ceil(h + 1)))
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._win32_done:
            hwnd = int(self.winId())
            win32.make_click_through(hwnd)
            if self.color_key:
                win32.use_color_key(hwnd, self.cfg.arrow_opacity)
            if self.capture_exclusion:
                self.excluded_from_capture = win32.exclude_from_capture(hwnd)
            self._win32_done = True

    # --- content ---------------------------------------------------------------------
    def set_lines(self, lines: list[EngineLine]) -> None:
        self.lines = list(lines[: self.cfg.show_arrows])
        self.selected = 0
        self.update()

    def set_selected(self, index: int) -> None:
        self.selected = index
        self.update()

    def clear(self) -> None:
        self.lines = []
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        if self.color_key:
            p.fillRect(self.rect(), QColor(*win32.KEY_COLOR))
        if not self.lines or self.board_size <= 0:
            p.end()
            return
        # No antialiasing with a color key: blended edge pixels would show as a pink fringe.
        p.setRenderHint(QPainter.RenderHint.Antialiasing, not self.color_key)
        p.translate(self.offset)
        sq = self.board_size / 8
        # Draw the worst first so the best arrow ends up on top.
        for rank in reversed(range(len(self.lines))):
            self._draw_arrow(p, self.lines[rank].move_uci, rank, sq)
        p.end()

    def _draw_arrow(self, p: QPainter, uci: str, rank: int, sq: float) -> None:
        move = chess.Move.from_uci(uci)
        x1, y1 = square_center(move.from_square, self.board_size, self.white_bottom)
        x2, y2 = square_center(move.to_square, self.board_size, self.white_bottom)
        width = sq * (0.22 if rank == 0 else 0.14)
        points = arrow_polygon(x1, y1, x2, y2, width, head_len=sq * 0.42, head_width=sq * (0.5 if rank == 0 else 0.4))
        colors = self.cfg.arrow_colors or ["#2ecc71"]
        color = QColor(colors[rank % len(colors)])
        if not self.color_key:  # with a color key, Windows applies the opacity to the whole window
            color.setAlphaF(self.cfg.arrow_opacity)
        p.setBrush(color)
        if rank == self.selected:
            p.setPen(QPen(QColor(255, 255, 255, 220), max(1.5, sq * 0.03)))
        else:
            p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
