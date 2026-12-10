"""Turn an engine score (centipawns or mate) into a winning chance in percent.

Uses the same formula as lichess, so our numbers match its analysis board.
"""
from __future__ import annotations

import math

_K = 0.00368208


def win_pct(score_cp: int | None, mate_in: int | None = None) -> float:
    """Win % (0..100) for the side the score belongs to.

    score_cp: centipawns (100 = one pawn up). mate_in: moves to mate, negative if getting mated.
    Exactly one of the two should be given.
    """
    if mate_in is not None:
        return 100.0 if mate_in > 0 else 0.0
    if score_cp is None:
        raise ValueError("need score_cp or mate_in")
    return 50 + 50 * (2 / (1 + math.exp(-_K * score_cp)) - 1)


def format_score(score_cp: int | None, mate_in: int | None) -> str:
    """'+0.35', '-1.20', 'mate in 3', 'mated in 2'."""
    if mate_in is not None:
        return f"mate in {mate_in}" if mate_in > 0 else f"mated in {-mate_in}"
    return f"{score_cp / 100:+.2f}"
