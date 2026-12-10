"""Stockfish wrapper: analyse a FEN with several candidate lines (MultiPV).

Usage:
    with StockfishEngine(cfg.engine) as sf:
        lines = sf.analyse(fen)                      # blocks until the search is done
        lines = sf.analyse(fen, on_update=print)     # also reports partial results as depth grows

`stop_event` (a threading.Event) lets another thread cancel a search early, e.g. when a new
position appears on the screen.
"""
from __future__ import annotations

import subprocess
import sys
import threading
from typing import Callable

import chess
import chess.engine

from chess_assistant.core.config import ClassificationConfig, EngineConfig
from chess_assistant.core.models import AnalysisResult, EngineLine
from chess_assistant.engine.classify import label_lines
from chess_assistant.engine.winprob import win_pct


class StockfishEngine:
    def __init__(self, cfg: EngineConfig):
        self.cfg = cfg
        # CREATE_NO_WINDOW: without it, starting the app by double-click (no console) makes
        # Windows open an empty console window for Stockfish.
        flags = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        self.engine = chess.engine.SimpleEngine.popen_uci(cfg.path, **flags)
        self.engine.configure({"Threads": cfg.threads, "Hash": cfg.hash_mb})

    def __enter__(self) -> "StockfishEngine":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.engine.quit()

    def limit(self) -> chess.engine.Limit:
        if self.cfg.mode == "time":
            return chess.engine.Limit(time=self.cfg.time_s)
        return chess.engine.Limit(depth=self.cfg.depth)

    def analyse(
        self,
        fen: str,
        multipv: int | None = None,
        on_update: Callable[[list[EngineLine]], None] | None = None,
        stop_event: threading.Event | None = None,
    ) -> list[EngineLine]:
        """Ranked candidate lines, best first. Empty list if the game is over."""
        board = chess.Board(fen)
        n_legal = board.legal_moves.count()
        if n_legal == 0:
            return []
        k = min(multipv or self.cfg.multipv, n_legal)

        latest: dict[int, EngineLine] = {}   # multipv index (1 = best) -> newest line
        reported_depth = 0
        with self.engine.analysis(board, self.limit(), multipv=k) as search:
            for info in search:
                if stop_event is not None and stop_event.is_set():
                    search.stop()
                    break
                line = _to_line(board, info)
                if line is None:
                    continue
                latest[info.get("multipv", 1)] = line
                # Stockfish sends all k lines for a depth, the last one being multipv == k.
                # Report once per completed depth so the UI gets a consistent set.
                if on_update and info.get("multipv", 1) == k and line.depth > reported_depth:
                    reported_depth = line.depth
                    on_update(_ranked(latest))
        return _ranked(latest)


def analyse_position(
    sf: StockfishEngine, fen: str, cls_cfg: ClassificationConfig, position_id: int = 0, **kwargs
) -> AnalysisResult:
    """analyse() plus a classification label for every line."""
    lines = sf.analyse(fen, **kwargs)
    return AnalysisResult(position_id=position_id, fen=fen, lines=lines, labels=label_lines(lines, cls_cfg))


def _ranked(latest: dict[int, EngineLine]) -> list[EngineLine]:
    # Sort by win % so a line that got better at a deeper depth moves up.
    return sorted((latest[i] for i in sorted(latest)), key=lambda l: -l.win_pct)


def _to_line(board: chess.Board, info: dict) -> EngineLine | None:
    pv = info.get("pv")
    score = info.get("score")
    if not pv or score is None or "depth" not in info:
        return None
    pov = score.pov(board.turn)
    cp, mate = pov.score(), pov.mate()
    return EngineLine(
        move_uci=pv[0].uci(),
        move_san=board.san(pv[0]),
        score_cp=cp,
        mate_in=mate,
        win_pct=win_pct(cp, mate),
        pv_san=pv_to_san(board, pv),
        depth=info["depth"],
    )


def pv_to_san(board: chess.Board, pv: list[chess.Move]) -> list[str]:
    b = board.copy(stack=False)
    out = []
    for move in pv:
        if not b.is_legal(move):
            break
        out.append(b.san(move))
        b.push(move)
    return out
