"""Only the player's own moves are analysed ([play] my_side)."""
import pytest

from chess_assistant.main import is_my_turn

WHITE_TO_MOVE = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
BLACK_TO_MOVE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


@pytest.mark.parametrize("fen,my_side,white_bottom,expected", [
    (WHITE_TO_MOVE, "bottom", True, True),    # I play white (white at the bottom), my turn
    (BLACK_TO_MOVE, "bottom", True, False),   # ...the bot's turn
    (BLACK_TO_MOVE, "bottom", False, True),   # I play black (board flipped)
    (WHITE_TO_MOVE, "bottom", False, False),
    (WHITE_TO_MOVE, "black", True, False),
    (BLACK_TO_MOVE, "black", True, True),
    (BLACK_TO_MOVE, "both", True, True),
])
def test_is_my_turn(fen, my_side, white_bottom, expected):
    assert is_my_turn(fen, my_side, white_bottom) is expected
