"""M0 checks: config loads, coordinate math is right, template cell math is right."""
import chess
import pytest

from chess_assistant.core.config import load_config
from chess_assistant.tools.capture_templates import cell_bounds, square_color
from chess_assistant.vision.dpi import physical_to_logical


def test_config_loads():
    cfg = load_config()
    assert cfg.engine.multipv == 4
    assert cfg.classification.mistake == 20.0
    assert cfg.llm.provider == "ollama"
    assert cfg.llm.base_url.startswith("http://localhost")
    assert "toggle_overlay" in cfg.hotkeys


@pytest.mark.parametrize("dpr", [1.0, 1.25, 1.5, 2.0])
def test_physical_to_logical_on_primary_monitor(dpr):
    # A point 300 physical px from the monitor's corner is 300/dpr logical px away.
    assert physical_to_logical(300, 600, (0, 0), (0, 0), dpr) == (300 / dpr, 600 / dpr)


def test_physical_to_logical_on_second_monitor():
    # Second monitor starts at physical x=3840 (4K at 200%) and logical x=1920.
    x, y = physical_to_logical(3840 + 150, 75, (3840, 0), (1920, 0), 1.5)
    assert (x, y) == (1920 + 100, 50)


def test_square_colors():
    assert square_color(chess.A1) == "dark"
    assert square_color(chess.H1) == "light"
    assert square_color(chess.E4) == "light"


def test_cell_bounds_orientation():
    # White at the bottom: a8 is the top-left cell, h1 the bottom-right.
    assert cell_bounds(chess.A8, 100, white_bottom=True) == (0, 0, 100, 100)
    assert cell_bounds(chess.H1, 100, white_bottom=True) == (700, 700, 800, 800)
    # Black at the bottom: h1 is the top-left cell.
    assert cell_bounds(chess.H1, 100, white_bottom=False) == (0, 0, 100, 100)
