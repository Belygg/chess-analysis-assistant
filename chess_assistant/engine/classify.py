"""Label moves Best / Excellent / Good / Inaccuracy / Mistake / Blunder by how much win % they lose."""
from __future__ import annotations

from chess_assistant.core.config import ClassificationConfig
from chess_assistant.core.models import EngineLine

LABELS = ["Best", "Excellent", "Good", "Inaccuracy", "Mistake", "Blunder"]


def classify_loss(loss: float, cfg: ClassificationConfig) -> str:
    """loss = win % the mover gives up compared with the best move (0 or more)."""
    thresholds = [cfg.best, cfg.excellent, cfg.good, cfg.inaccuracy, cfg.mistake]
    for label, limit in zip(LABELS, thresholds):
        if loss <= limit + 1e-9:
            return label
    return "Blunder"


def label_lines(lines: list[EngineLine], cfg: ClassificationConfig) -> list[str]:
    """One label per engine line, measured against the top line."""
    if not lines:
        return []
    best = lines[0].win_pct
    return [classify_loss(max(0.0, best - line.win_pct), cfg) for line in lines]


def classify_played(win_before: float, win_after: float, cfg: ClassificationConfig) -> str:
    """Label a move that was actually played.

    win_before: mover's win % with best play (eval of the position before the move).
    win_after: mover's win % after the move (eval of the new position, flipped to the mover's view).
    """
    return classify_loss(max(0.0, win_before - win_after), cfg)
