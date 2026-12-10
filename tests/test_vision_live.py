"""Board finder, piece learning/reading and state tracking, on drawn boards."""
import chess
import pytest

from chess_assistant.vision.board_locator import locate_board
from chess_assistant.vision.recognizer import (PieceRecognizer, guess_white_bottom,
                                               placement_from_readings)
from chess_assistant.vision.state_tracker import StateTracker
from chess_assistant.vision.themes import BUILTIN, load_themes
from synthetic import render_board, render_screen

THEMES = load_themes(["chesscom_green", "lichess_brown"])
MIDGAME = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R w KQkq - 1 5"


@pytest.mark.parametrize("theme", ["chesscom_green", "lichess_brown"])
@pytest.mark.parametrize("x,y,size", [(400, 150, 480), (713, 91, 616), (100, 300, 333)])
def test_locate_board(theme, x, y, size):
    board_img = render_board(chess.Board(MIDGAME), BUILTIN[theme], size=size,
                             highlight=(chess.F8, chess.C5))
    found = locate_board(render_screen(board_img, x, y), THEMES)
    assert found is not None
    assert (found.x, found.y, found.width, found.height) == (x, y, size, size)
    assert found.theme.name == theme


def test_no_board_on_screen():
    import numpy as np
    assert locate_board(np.full((600, 800, 3), 40, np.uint8), THEMES) is None


@pytest.fixture(scope="module")
def recognizer():
    learned = PieceRecognizer.learn_from_start(render_board(chess.Board(), BUILTIN["chesscom_green"]))
    assert learned is not None
    rec, white_bottom = learned
    assert white_bottom
    return rec


def test_learn_detects_flipped_start():
    _, white_bottom = PieceRecognizer.learn_from_start(
        render_board(chess.Board(), BUILTIN["chesscom_green"], white_bottom=False))
    assert white_bottom is False


def test_learn_refuses_non_start_position():
    assert PieceRecognizer.learn_from_start(render_board(chess.Board(MIDGAME), BUILTIN["chesscom_green"])) is None


@pytest.mark.parametrize("white_bottom", [True, False])
@pytest.mark.parametrize("size", [480, 400, 560])
def test_read_board(recognizer, white_bottom, size):
    board = chess.Board(MIDGAME)
    img = render_board(board, BUILTIN["chesscom_green"], size=size, white_bottom=white_bottom,
                       highlight=(chess.E1, chess.G1))
    readings = recognizer.read_board(img)
    assert guess_white_bottom(readings, not white_bottom) == white_bottom
    assert placement_from_readings(readings, white_bottom) == board.board_fen()
    # Sure at the size it learned at; still correct (just less sure) when the board is zoomed.
    assert min(r.confidence for r in readings) > (0.15 if size == 480 else 0.02)


def test_save_and_load(recognizer, tmp_path):
    recognizer.save(tmp_path / "pieces.npz")
    loaded = PieceRecognizer.load(tmp_path / "pieces.npz")
    img = render_board(chess.Board(MIDGAME), BUILTIN["chesscom_green"])
    assert placement_from_readings(loaded.read_board(img), True) == chess.Board(MIDGAME).board_fen()


def test_tracker_follows_moves_exactly():
    t = StateTracker()
    game = chess.Board()
    first = t.update(game.board_fen(), True)
    assert first.fen == chess.STARTING_FEN and not first.inferred
    for san in ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"]:
        game.push_san(san)
        pos = t.update(game.board_fen(), True)
        assert pos.fen == game.fen() and pos.last_move == game.peek().uci()
    assert t.update(game.board_fen(), True) is None          # unchanged → nothing


def test_tracker_two_plies_and_en_passant():
    t = StateTracker()
    game = chess.Board()
    t.update(game.board_fen(), True)
    for san in ["e4", "a6"]:
        game.push_san(san)
    assert t.update(game.board_fen(), True).fen == game.fen()   # bot answered instantly
    for san in ["e5", "d5"]:
        game.push_san(san)
    pos = t.update(game.board_fen(), True)
    assert pos.fen == game.fen() and " d6 " in pos.fen          # en passant square known


def test_tracker_resync_guesses_and_toggle():
    t = StateTracker()
    pos = t.update(chess.Board(MIDGAME).board_fen(), white_bottom=False)
    assert pos.inferred and " b " in pos.fen and pos.fen.split()[2] == "KQkq"   # kings + rooks at home
    toggled = t.toggle_side_to_move()
    assert " w " in toggled.fen


def test_highlight_tells_whose_turn(recognizer):
    from chess_assistant.ui.workers import _last_move_hint
    from chess_assistant.vision.board_locator import highlighted_cells

    board = chess.Board(MIDGAME)            # white to move
    board.push_san("O-O")                   # now black to move; chess.com highlights e1 and g1
    for white_bottom in (True, False):
        img = render_board(board, BUILTIN["chesscom_green"], white_bottom=white_bottom,
                           highlight=(chess.E1, chess.G1))
        cells = highlighted_cells(img, BUILTIN["chesscom_green"])
        assert len(cells) == 2
        readings = recognizer.read_board(img)
        side, move = _last_move_hint(cells, readings, white_bottom)
        assert side == chess.BLACK and move == "e1g1"
        t = StateTracker()
        pos = t.update(placement_from_readings(readings, white_bottom), white_bottom, side, move)
        assert " b " in pos.fen and not pos.inferred and pos.last_move == "e1g1"
