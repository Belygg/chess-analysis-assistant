"""Background work for the UI. Qt rule: only the main thread may touch windows, so workers
report back by emitting signals; Qt delivers them to the connected slots on the main thread.

- VisionWorker: finds the board on any monitor, reads it when the picture is stable, tracks the game.
- EngineWorker: owns Stockfish, always analyses the newest position, stops outdated searches.
- ExplainService: explanations on a small thread pool (template first, AI text when ready).
"""
from __future__ import annotations

import logging
import queue
import threading
import time

import chess
import cv2
import numpy as np
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from chess_assistant.core.config import ClassificationConfig, EngineConfig, VisionConfig
from chess_assistant.core.models import AnalysisResult, BoardGeometry, BoardState, Rect
from chess_assistant.engine.classify import label_lines
from chess_assistant.engine.stockfish import StockfishEngine
from chess_assistant.explain.explainer import Explainer
from chess_assistant.vision.board_locator import grid_score, highlighted_cells, locate_board
from chess_assistant.vision.capture import ScreenCapture
from chess_assistant.vision.recognizer import (PieceRecognizer, guess_white_bottom,
                                               placement_from_readings, square_of_cell)
from chess_assistant.vision.state_tracker import StateTracker
from chess_assistant.vision.themes import Theme

log = logging.getLogger(__name__)

SCAN_INTERVAL_S = 1.0        # how often to look for a board when there is none
RELOCATE_INTERVAL_S = 1.5    # how often to re-check where the board is (page scrolled, window moved)
STILL_THERE_SCORE = 0.6      # grid score below this = the board may have gone away
MISSES_BEFORE_LOST = 3       # one bad frame (window redrawing) must not lose the game


class VisionWorker(QObject):
    board_found = Signal(object)        # BoardGeometry (also re-sent when it moves or flips)
    board_lost = Signal()
    position_changed = Signal(object)   # BoardState
    status = Signal(str)

    def __init__(self, cfg: VisionConfig, themes: list[Theme]):
        super().__init__()
        self.cfg, self.themes = cfg, themes
        self._commands: queue.Queue[str] = queue.Queue()
        self._running = False
        self._thread: threading.Thread | None = None
        self._last_status = ""

    # Commands from the main thread (thread-safe: they just go into a queue).
    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run, name="vision", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def redetect(self) -> None:
        self._commands.put("redetect")

    def flip(self) -> None:
        self._commands.put("flip")

    def toggle_side(self) -> None:
        self._commands.put("side")

    def set_paused(self, paused: bool) -> None:
        self._commands.put("pause" if paused else "resume")

    # --- the loop (runs in its own thread) ---------------------------------------------
    def _say(self, text: str) -> None:
        if text != self._last_status:
            self._last_status = text
            self.status.emit(text)

    def _run(self) -> None:
        cap = ScreenCapture()    # mss handles must be created in the thread that uses them
        self.geom: BoardGeometry | None = None
        self.theme: Theme | None = None
        self.recognizers: dict[str, PieceRecognizer | None] = {}
        self.tracker = StateTracker()
        self.white_bottom = True
        self.flip_override: bool | None = None
        self.position_id = 0
        paused = False
        last_scan = last_locate = 0.0
        last_thumb: np.ndarray | None = None
        processed_thumb: np.ndarray | None = None
        stable = misses = 0
        self.last_rect: Rect | None = None
        while self._running:
            while not self._commands.empty():
                cmd = self._commands.get()
                if cmd == "pause":
                    paused = True
                    self._say("Paused.")
                elif cmd == "resume":
                    paused, processed_thumb = False, None
                    self._last_status = ""
                elif cmd == "redetect":
                    self._lose_board()
                    last_scan = 0.0
                elif cmd == "flip" and self.geom:
                    self.flip_override = not self.white_bottom
                    self.white_bottom = self.flip_override
                    self.tracker.reset()
                    processed_thumb = None
                    self._emit_geometry()
                elif cmd == "side":
                    pos = self.tracker.toggle_side_to_move()
                    if pos:
                        self._emit_position(pos)
            if paused:
                time.sleep(0.2)
                continue

            now = time.monotonic()
            if self.geom is None:
                if now - last_scan < SCAN_INTERVAL_S:
                    time.sleep(0.1)
                    continue
                last_scan = now
                if not self._scan(cap):
                    self._say("Looking for a chess board on your screens...")
                    continue
                last_locate, processed_thumb, stable = now, None, 0
            elif now - last_locate > RELOCATE_INTERVAL_S:
                last_locate = now
                if not self._relocate(cap):
                    misses = self._miss(misses)
                    continue

            img = cap.grab_rect(self.geom.rect)
            if grid_score(img, self.theme) < STILL_THERE_SCORE:
                if not self._relocate(cap):
                    misses = self._miss(misses)
                    continue
                img = cap.grab_rect(self.geom.rect)
            misses = 0

            thumb = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 64), interpolation=cv2.INTER_AREA)
            same = last_thumb is not None and not _changed(thumb, last_thumb)
            stable = stable + 1 if same else 0
            last_thumb = thumb
            if stable >= self.cfg.stable_frames and (processed_thumb is None or _changed(thumb, processed_thumb)):
                processed_thumb = thumb
                if not self._read(img):
                    processed_thumb = None      # try again on the next stable frame
                    time.sleep(0.5)
            time.sleep(1 / self.cfg.fps)
        cap.close()

    def _miss(self, misses: int) -> int:
        misses += 1
        if misses >= MISSES_BEFORE_LOST:
            self._lose_board()
            return 0
        time.sleep(0.15)
        return misses

    def _scan(self, cap: ScreenCapture) -> bool:
        for mon in cap.monitors[1:]:
            img = cap.grab_rect(Rect(mon["left"], mon["top"], mon["width"], mon["height"]))
            found = locate_board(img, self.themes)
            if found:
                rect = Rect(mon["left"] + found.x, mon["top"] + found.y, found.width, found.height)
                if rect != self.last_rect or (self.theme and found.theme.name != self.theme.name):
                    self.tracker.reset()     # a different board: start a new game
                self.theme, self.last_rect = found.theme, rect
                self.geom = BoardGeometry(rect, 0, self.white_bottom, found.theme.name)
                self._emit_geometry()
                return True
        return False

    def _relocate(self, cap: ScreenCapture) -> bool:
        """Look again for the board on its monitor. False if it isn't there right now."""
        r = self.geom.rect
        for mon in cap.monitors[1:]:
            if mon["left"] <= r.left + r.width / 2 < mon["left"] + mon["width"] and \
               mon["top"] <= r.top + r.height / 2 < mon["top"] + mon["height"]:
                img = cap.grab_rect(Rect(mon["left"], mon["top"], mon["width"], mon["height"]))
                found = locate_board(img, [self.theme])
                if found:
                    new = Rect(mon["left"] + found.x, mon["top"] + found.y, found.width, found.height)
                    if new != r:
                        self.geom = BoardGeometry(new, 0, self.white_bottom, self.theme.name)
                        self.last_rect = new
                        self._emit_geometry()
                    return True
        return False

    def _lose_board(self) -> None:
        if self.geom is not None:
            self.geom = None
            self.board_lost.emit()

    def _emit_geometry(self) -> None:
        self.geom = BoardGeometry(self.geom.rect, 0, self.white_bottom, self.geom.theme)
        self.board_found.emit(self.geom)

    def _read(self, img: np.ndarray) -> bool:
        """Read the board picture; emit a new position if it changed. False = couldn't read it."""
        name = self.theme.name
        if name not in self.recognizers:
            self.recognizers[name] = PieceRecognizer.load(self.theme.folder / "pieces.npz")
        rec = self.recognizers[name]
        if rec is None:
            learned = PieceRecognizer.learn_from_start(img)
            if learned is None:
                self._say("New board style. Open the STARTING position on it once so I can learn the pieces.")
                return False
            rec, self.white_bottom = learned
            rec.save(self.theme.folder / "pieces.npz")
            self.recognizers[name] = rec
            self._emit_geometry()
            log.info("learned pieces for %s", name)

        readings = rec.read_board(img)
        if min(r.confidence for r in readings) < self.cfg.min_square_confidence:
            self._say("Board unclear (a piece being dragged or an animation?)")
            return False
        wb = self.flip_override if self.flip_override is not None else guess_white_bottom(readings, self.white_bottom)
        placement = placement_from_readings(readings, wb)
        board = chess.Board(None)
        board.set_board_fen(placement)
        if len(board.pieces(chess.KING, chess.WHITE)) != 1 or len(board.pieces(chess.KING, chess.BLACK)) != 1:
            self._say("Board unclear (can't see both kings)")
            return False
        if wb != self.white_bottom:
            self.white_bottom = wb
            self._emit_geometry()
        side_hint, move_hint = _last_move_hint(highlighted_cells(img, self.theme), readings, wb)
        pos = self.tracker.update(placement, wb, side_hint, move_hint)
        self._say(f"Watching the board ({self.theme.name.replace('_', ' ')}).")
        if pos:
            self._emit_position(pos)
        return True

    def _emit_position(self, pos) -> None:
        self.position_id += 1
        self.position_changed.emit(BoardState(self.position_id, pos.fen, pos.last_move, 1.0, "screen", pos.inferred))


def _last_move_hint(cells: list[int], readings, white_bottom: bool) -> tuple[bool | None, str | None]:
    """From the two highlighted last-move squares: (side to move, last move in UCI).
    The piece standing on a highlighted square is the one that just moved."""
    if len(cells) != 2:
        return None, None
    occupied = [i for i in cells if readings[i].piece]
    if len(occupied) != 1:
        return None, None
    to = occupied[0]
    frm = cells[0] if cells[1] == to else cells[1]
    mover_is_white = readings[to].piece.isupper()
    move = chess.Move(square_of_cell(frm, white_bottom), square_of_cell(to, white_bottom)).uci()
    return (not mover_is_white), move


def _changed(a: np.ndarray, b: np.ndarray) -> bool:
    """True if a few pixels of the 64×64 preview changed clearly. (An average over the whole
    picture misses a single pawn move: only 2 of 64 squares change.)"""
    return int((np.abs(a.astype(np.int16) - b.astype(np.int16)) > 25).sum()) >= 4


class EngineWorker(QObject):
    analysis_updated = Signal(object)    # AnalysisResult, partial (a depth finished)
    analysis_finished = Signal(object)   # AnalysisResult, final
    error = Signal(str)

    def __init__(self, cfg: EngineConfig, cls_cfg: ClassificationConfig):
        super().__init__()
        self.cfg, self.cls_cfg = cfg, cls_cfg
        self._cond = threading.Condition()
        self._pending: BoardState | None = None
        self._current_stop = threading.Event()
        self._running = False

    def start(self) -> None:
        self._running = True
        threading.Thread(target=self._run, name="engine", daemon=True).start()

    def stop(self) -> None:
        with self._cond:
            self._running = False
            self._current_stop.set()
            self._cond.notify()

    def cancel(self) -> None:
        """Stop the current search without starting a new one."""
        with self._cond:
            self._pending = None
            self._current_stop.set()

    def analyze(self, state: BoardState) -> None:
        with self._cond:
            self._pending = state
            self._current_stop.set()     # stop the outdated search right away
            self._cond.notify()

    def _run(self) -> None:
        try:
            sf = StockfishEngine(self.cfg)
        except Exception as e:
            self.error.emit(f"Could not start Stockfish ({e}). Check [engine] path in config.toml.")
            return
        try:
            while True:
                with self._cond:
                    while self._pending is None and self._running:
                        self._cond.wait()
                    if not self._running:
                        return
                    state, self._pending = self._pending, None
                    stop = self._current_stop = threading.Event()

                def result(lines):
                    return AnalysisResult(state.position_id, state.fen, lines, label_lines(lines, self.cls_cfg))

                lines = sf.analyse(state.fen, on_update=lambda ls: self.analysis_updated.emit(result(ls)),
                                   stop_event=stop)
                if not stop.is_set():
                    self.analysis_finished.emit(result(lines))
        finally:
            sf.close()


class ExplainService(QObject):
    """Runs explanations on a small thread pool.

    request() emits the template text right away, then the LLM text when it arrives.
    """
    explanation_ready = Signal(object)   # Explanation
    status_changed = Signal(str)

    def __init__(self, explainer: Explainer, threads: int = 2):
        super().__init__()
        self.explainer = explainer
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(threads)

    def start(self) -> None:
        """Check Ollama / download the model / warm up, in the background."""
        self.pool.start(_Task(lambda: self.explainer.start(
            blocking=True, progress_cb=lambda text, frac: self.status_changed.emit(text))))

    def request(self, position_id: int, facts: dict, use_llm: bool = True) -> None:
        self.explanation_ready.emit(self.explainer.template(position_id, facts))
        if use_llm and self.explainer.ready:
            self.pool.start(_Task(lambda: self.explanation_ready.emit(self.explainer.explain(position_id, facts))))


class _Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self) -> None:
        self.fn()
