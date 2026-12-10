"""M2: win % formula, labels, and (if Stockfish is installed) a real MultiPV search."""
from pathlib import Path

import chess
import pytest

from chess_assistant.core.config import ClassificationConfig, load_config
from chess_assistant.core.models import EngineLine
from chess_assistant.engine.classify import classify_loss, classify_played, label_lines
from chess_assistant.engine.winprob import format_score, win_pct

CLS = ClassificationConfig()


def test_win_pct_basics():
    assert win_pct(0) == 50.0
    assert win_pct(100) == pytest.approx(59.1, abs=0.1)     # one pawn up ≈ 59% on lichess
    assert win_pct(-100) == pytest.approx(100 - win_pct(100))
    assert win_pct(None, 3) == 100.0
    assert win_pct(None, -2) == 0.0
    assert 99 < win_pct(2000) < 100


def test_format_score():
    assert format_score(35, None) == "+0.35"
    assert format_score(-120, None) == "-1.20"
    assert format_score(None, 3) == "mate in 3"
    assert format_score(None, -2) == "mated in 2"


@pytest.mark.parametrize("loss,label", [
    (0.0, "Best"), (1.9, "Excellent"), (2.0, "Excellent"), (4.0, "Good"),
    (9.9, "Inaccuracy"), (15.0, "Mistake"), (20.0, "Mistake"), (20.1, "Blunder"), (80, "Blunder"),
])
def test_classify_loss_boundaries(loss, label):
    assert classify_loss(loss, CLS) == label


def _line(win):
    return EngineLine("e2e4", "e4", 0, None, win, ["e4"], 20)


def test_label_lines_relative_to_best():
    assert label_lines([_line(60), _line(59), _line(52), _line(30)], CLS) == ["Best", "Excellent", "Inaccuracy", "Blunder"]
    assert label_lines([], CLS) == []


def test_classify_played():
    assert classify_played(55.0, 55.0, CLS) == "Best"
    assert classify_played(55.0, 60.0, CLS) == "Best"      # engine was too pessimistic: no loss
    assert classify_played(90.0, 10.0, CLS) == "Blunder"


_cfg = load_config()
needs_stockfish = pytest.mark.skipif(not Path(_cfg.engine.path).exists(), reason="Stockfish not found")


@needs_stockfish
def test_stockfish_multipv_and_mate():
    from chess_assistant.engine.stockfish import StockfishEngine

    _cfg.engine.depth = 10
    with StockfishEngine(_cfg.engine) as sf:
        updates = []
        lines = sf.analyse(chess.STARTING_FEN, multipv=3, on_update=updates.append)
        assert len(lines) == 3
        assert lines[0].win_pct >= lines[1].win_pct >= lines[2].win_pct
        assert updates and len(updates[-1]) == 3
        assert lines[0].pv_san[0] == lines[0].move_san

        # Scholar's mate: Qxf7# is mate in 1 for white.
        lines = sf.analyse("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4", multipv=2)
        assert lines[0].move_san == "Qxf7#" and lines[0].mate_in == 1 and lines[0].win_pct == 100.0

        # Game over: no lines.
        assert sf.analyse("7k/5QQ1/8/8/8/8/8/K7 b - - 0 1") == []
