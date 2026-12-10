"""Data passed between modules: capture → FEN → engine results → facts → text → UI.

These are plain dataclasses (like a typed dict). Workers send copies of them to each
other through Qt signals, so no two threads ever change the same object.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class Rect:
    """A rectangle in PHYSICAL screen pixels (what mss captures)."""
    left: int
    top: int
    width: int
    height: int


@dataclass(frozen=True)
class BoardGeometry:
    rect: Rect               # board rectangle, physical pixels, whole-desktop coordinates
    monitor_index: int       # mss monitor number (1 = first real monitor)
    white_bottom: bool       # True if white plays from the bottom of the screen
    theme: str               # e.g. "chesscom_green"

    @property
    def square_size(self) -> float:
        return self.rect.width / 8


@dataclass(frozen=True)
class SquareReading:
    piece: str | None        # FEN letter ("P", "n", ...) or None for an empty square
    confidence: float        # best match score minus second best; higher is surer


@dataclass(frozen=True)
class BoardState:
    position_id: int         # increases on every new position; used to drop stale results
    fen: str                 # full FEN incl. side to move, castling, en passant
    last_move: str | None    # UCI like "e2e4", if known
    confidence: float
    source: Literal["screen", "pgn"] = "screen"
    inferred: bool = False   # True if side to move / castling were guessed, not tracked


@dataclass(frozen=True)
class EngineLine:
    move_uci: str
    move_san: str
    score_cp: int | None     # centipawns from the side to move's view (None if mate)
    mate_in: int | None      # moves to mate (negative = getting mated)
    win_pct: float           # 0..100 for the side to move
    pv_san: list[str]
    depth: int


@dataclass(frozen=True)
class AnalysisResult:
    position_id: int
    fen: str
    lines: list[EngineLine]                    # ranked best first
    labels: list[str]                          # classification per line ("Best", ...)
    played_move_label: str | None = None       # classification of the move just played


@dataclass
class Explanation:
    position_id: int
    move_uci: str
    text: str
    source: Literal["llm", "template", "cache"]
    verified: bool = False
    facts: dict[str, Any] = field(default_factory=dict)
