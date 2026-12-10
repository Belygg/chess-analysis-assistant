"""M5: overlay math: square centers, arrow shape, physical → logical board rectangle."""
import math

import chess
import pytest

from chess_assistant.core.models import Rect
from chess_assistant.ui.geometry import arrow_polygon, physical_rect_to_logical, square_center


def test_square_centers_white_bottom():
    assert square_center(chess.A8, 800, True) == (50, 50)
    assert square_center(chess.H1, 800, True) == (750, 750)
    assert square_center(chess.E4, 800, True) == (450, 450)


def test_square_centers_black_bottom():
    assert square_center(chess.H1, 800, False) == (50, 50)
    assert square_center(chess.A8, 800, False) == (750, 750)
    assert square_center(chess.E4, 800, False) == (350, 350)


@pytest.mark.parametrize("dpr", [1.0, 1.25, 1.5])
def test_board_rect_to_logical(dpr):
    # A 600 px board at physical (2220, 120) on a second monitor starting at physical x=1920.
    x, y, w, h = physical_rect_to_logical(Rect(2220, 120, 600, 600), (1920, 0), (1920, 0), dpr)
    assert (x, y) == pytest.approx((1920 + 300 / dpr, 120 / dpr))
    assert (w, h) == pytest.approx((600 / dpr, 600 / dpr))
    # The e4 center then lands back on the right physical pixel.
    cx, cy = square_center(chess.E4, w, True)
    assert ((x + cx - 1920) * dpr + 1920, (y + cy) * dpr) == pytest.approx((2220 + 337.5, 120 + 337.5))


def test_arrow_polygon_shape():
    pts = arrow_polygon(0, 0, 100, 0, width=10, head_len=30, head_width=20)
    assert len(pts) == 7
    assert pts[3] == (100, 0)                          # tip
    assert pts[0] == pytest.approx((0, 5)) and pts[6] == pytest.approx((0, -5))
    assert pts[2] == pytest.approx((70, 10))           # head starts 30 before the tip
    assert arrow_polygon(5, 5, 5, 5, 10, 30, 20) == []


def test_arrow_head_never_longer_than_arrow():
    pts = arrow_polygon(0, 0, 0, 20, width=4, head_len=100, head_width=10)
    head_start_y = pts[2][1]
    assert math.isclose(head_start_y, 20 - 20 * 0.6)
