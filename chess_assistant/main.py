"""Chess Assistant: watches your screens for a chess board, draws the engine's best moves on it
as arrows and explains them in a floating panel.

    python -m chess_assistant.main
    python -m chess_assistant.main --no-llm          # quick explanations only
    python -m chess_assistant.main --extra-theme demo   # also watch the demo board (tools/demo_board.py)

For the analysis board, games vs bots and reviewing your own games. Not for rated games
against people: chess.com and lichess ban engine use.
"""
from __future__ import annotations

import argparse
import logging
import sys

from PySide6.QtGui import QGuiApplication

from chess_assistant.core.config import load_config
from chess_assistant.core.models import AnalysisResult, BoardState
from chess_assistant.explain.explainer import Explainer
from chess_assistant.explain.facts import build_facts
from chess_assistant.ui.app import create_app
from chess_assistant.ui.hotkeys import Hotkeys
from chess_assistant.ui.overlay import OverlayWindow
from chess_assistant.ui.panel import GlassPanel
from chess_assistant.ui.workers import EngineWorker, ExplainService, VisionWorker
from chess_assistant.vision.themes import load_themes

log = logging.getLogger("chess_assistant")


def is_my_turn(fen: str, my_side: str, white_bottom: bool) -> bool:
    """Should this position be analysed? my_side is [play] my_side from config.toml."""
    if my_side == "both":
        return True
    white_to_move = fen.split()[1] == "w"
    mine_is_white = white_bottom if my_side == "bottom" else my_side == "white"
    return white_to_move == mine_is_white


class App:
    def __init__(self, args):
        self.cfg = cfg = load_config()
        self.overlay = OverlayWindow(cfg.overlay)
        self.panel = GlassPanel(cfg)
        self.vision = VisionWorker(cfg.vision, load_themes(cfg.vision.themes + args.extra_theme))
        self.engine = EngineWorker(cfg.engine, cfg.classification)
        self.explain = ExplainService(Explainer(cfg.llm, use_default_backend=not args.no_llm))
        self.hotkeys = Hotkeys(cfg.hotkeys)

        self.state: BoardState | None = None
        self.result: AnalysisResult | None = None
        self.board_visible = False
        self.white_bottom = True     # from the board reader; decides whose side is "mine"
        self.hidden = False          # everything hidden by the toggle hotkey

        v, e, p = self.vision, self.engine, self.panel
        v.board_found.connect(self.on_board_found)
        v.board_lost.connect(self.on_board_lost)
        v.position_changed.connect(self.on_position)
        v.status.connect(p.set_status)
        v.status.connect(lambda t: log.info("status: %s", t))
        e.analysis_updated.connect(self.on_analysis)
        e.analysis_finished.connect(self.on_analysis_finished)
        e.error.connect(p.set_status)
        self.explain.explanation_ready.connect(p.show_explanation)
        self.explain.explanation_ready.connect(
            lambda e: log.info("explanation %d %s [%s]: %s", e.position_id, e.move_uci, e.source, e.text))
        self.explain.status_changed.connect(self.on_ai_status)
        p.move_selected.connect(self.on_move_selected)
        p.flip_requested.connect(v.flip)
        p.side_requested.connect(v.toggle_side)
        p.pause_toggled.connect(self.on_pause)
        p.quit_requested.connect(QGuiApplication.quit)
        self.hotkeys.triggered.connect(self.on_hotkey)

    def start(self) -> None:
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.panel.move(screen.right() - self.panel.width() - 24, screen.top() + 80)
        self.panel.show()
        self.engine.start()
        self.vision.start()
        self.explain.start()
        self.hotkeys.start()

    def stop(self) -> None:
        self.vision.stop()
        self.engine.stop()
        self.hotkeys.stop()

    # --- vision ----------------------------------------------------------------------
    def on_board_found(self, geometry) -> None:
        self.white_bottom = geometry.white_bottom
        self.overlay.place_on_board(geometry)
        self.board_visible = True
        if not self.hidden:
            self.overlay.show()

    def on_board_lost(self) -> None:
        self.board_visible = False
        self.white_bottom = True     # from the board reader; decides whose side is "mine"
        self.overlay.clear()
        self.overlay.hide()

    def on_position(self, state: BoardState) -> None:
        log.info("position %d: %s (last move %s%s)", state.position_id, state.fen, state.last_move,
                 ", side guessed" if state.inferred else "")
        self.state, self.result = state, None
        self.overlay.clear()
        self.panel.show_position(state)
        if self.is_my_turn(state):
            self.engine.analyze(state)
        else:
            self.engine.cancel()
            self.panel.show_waiting()

    def is_my_turn(self, state: BoardState) -> bool:
        return is_my_turn(state.fen, self.cfg.play.my_side, self.white_bottom)

    # --- engine ----------------------------------------------------------------------
    def on_analysis(self, result: AnalysisResult) -> None:
        if self.state is None or result.position_id != self.state.position_id:
            return  # for an old position
        first = self.result is None
        self.result = result
        self.panel.show_analysis(result)
        self.overlay.set_lines(result.lines)
        self.overlay.set_selected(self.panel.selected_index())
        if first and result.lines:
            self.explain_row(self.panel.selected_index(), use_llm=False)   # quick text right away

    def on_analysis_finished(self, result: AnalysisResult) -> None:
        log.info("analysis %d: %s", result.position_id,
                 ", ".join(f"{l.move_san} {lab}" for l, lab in zip(result.lines, result.labels)))
        self.on_analysis(result)
        if result.position_id == self.state.position_id and result.lines:
            for i in range(min(self.cfg.llm.auto_explain_top_n, len(result.lines))):
                if i == self.panel.selected_index():
                    self.explain_row(i)

    # --- explanations ----------------------------------------------------------------
    def on_move_selected(self, index: int) -> None:
        self.overlay.set_selected(index)
        self.explain_row(index)

    def explain_row(self, index: int, use_llm: bool = True) -> None:
        r = self.result
        if r is None or index >= len(r.lines):
            return
        line = r.lines[index]
        facts = build_facts(r.fen, line.move_uci, line, r.labels[index])
        self.explain.request(r.position_id, facts, use_llm)

    def on_ai_status(self, text: str) -> None:
        self.panel.set_ai_status(text)
        if self.explain.explainer.ready and self.result:
            self.explain_row(self.panel.selected_index())

    # --- controls --------------------------------------------------------------------
    def on_pause(self, paused: bool) -> None:
        self.vision.set_paused(paused)
        if paused:
            self.overlay.hide()
        elif self.board_visible and not self.hidden:
            self.overlay.show()

    def on_hotkey(self, name: str) -> None:
        if name == "toggle_overlay":
            self.hidden = not self.hidden
            for w in (self.overlay, self.panel):
                w.setVisible(not self.hidden and (w is self.panel or self.board_visible))
        elif name == "pause":
            self.panel.pause_btn.toggle()
        elif name == "redetect":
            self.vision.redetect()
        elif name == "flip":
            self.vision.flip()
        elif name == "toggle_side":
            self.vision.toggle_side()
        elif name == "explain_selected":
            self.explain_row(self.panel.selected_index())


def setup_logging(verbose: bool) -> None:
    """Log to data/chess_assistant.log (always; there's no console when started by double-click)
    and to the console when there is one."""
    from logging.handlers import RotatingFileHandler

    from chess_assistant.core.config import PROJECT_ROOT

    log_path = PROJECT_ROOT / "data" / "chess_assistant.log"
    log_path.parent.mkdir(exist_ok=True)
    handlers: list[logging.Handler] = [RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=1,
                                                           encoding="utf-8")]
    if sys.stderr is not None:   # None when started with pythonw (no console)
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO if verbose else logging.WARNING,
                        format="%(asctime)s %(name)s: %(message)s", handlers=handlers, force=True)
    logging.getLogger("chess_assistant").setLevel(logging.INFO)   # positions etc. always go to the file
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # Crashes would otherwise vanish silently without a console.
    sys.excepthook = lambda *exc: logging.getLogger("chess_assistant").critical("crash", exc_info=exc)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-llm", action="store_true", help="quick explanations only, no AI")
    parser.add_argument("--extra-theme", action="append", default=[], help="also look for this board theme")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    setup_logging(args.verbose)

    qt_app = create_app()

    # Only one copy at a time (double-clicking twice would start two overlays).
    from PySide6.QtCore import QDir, QLockFile
    lock = QLockFile(QDir.temp().filePath("chess_assistant.lock"))
    if not lock.tryLock(100):
        log.warning("already running; not starting a second copy")
        sys.exit(0)

    app = App(args)
    qt_app.aboutToQuit.connect(app.stop)
    app.start()
    code = qt_app.exec()
    lock.unlock()
    sys.exit(code)


if __name__ == "__main__":
    main()
