"""The explanation panel: a dark, see-through, rounded card that floats on top of everything.

- Drag it anywhere by grabbing any empty part of it; resize from the bottom-right corner.
- Keep it off the board: it shows up in screen captures, so on top of the board it would
  confuse the reader.
- It shows what it is given and emits signals for clicks; it computes nothing itself.
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSizeGrip, QStyledItemDelegate,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from chess_assistant.core.config import Config
from chess_assistant.core.models import AnalysisResult, BoardState, Explanation
from chess_assistant.engine.winprob import format_score
from chess_assistant.ui import win32

LABEL_COLORS = {
    "Best": "#4ade80", "Excellent": "#86efac", "Good": "#cbd5e1",
    "Inaccuracy": "#facc15", "Mistake": "#fb923c", "Blunder": "#f87171",
}
BADGES = {"llm": "AI · verified", "cache": "AI · verified", "template": "quick explanation"}
BG = QColor(28, 29, 33)
BORDER = QColor(70, 72, 80)
RADIUS = 14

STYLE = """
QWidget { color: #eceef2; font-family: "Segoe UI"; font-size: 10pt; }
QLabel#title { font-weight: 600; font-size: 10.5pt; }
QLabel#dim, QLabel#badge { color: #9ca3af; font-size: 9pt; }
QLabel#explanation { font-size: 10.5pt; }
QLabel#move { font-weight: 600; font-size: 11pt; }
QPushButton { background: #3a3c43; border: none; border-radius: 10px; padding: 3px 10px;
              color: #e5e7eb; font-size: 9pt; }
QPushButton:hover { background: #4a4d55; }
QPushButton:checked { background: #6366f1; }
QPushButton#close { background: transparent; font-size: 11pt; padding: 0 6px; }
QPushButton#close:hover { background: #7f1d1d; }
QTreeWidget { background: transparent; border: none; outline: none; }
QTreeWidget::item { padding: 3px 0; }
QTreeWidget::item:selected { background: #3a3c43; border-radius: 6px; }
QTreeWidget::item:hover { background: #2f3137; }
QHeaderView { background: transparent; border: none; }
QHeaderView::section { background: transparent; color: #9ca3af; border: none; font-size: 8.5pt; padding: 2px; }
"""


class _KeepColors(QStyledItemDelegate):
    """Selected rows normally switch to one highlight text color; keep each cell's own color."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        fg = index.data(Qt.ItemDataRole.ForegroundRole)
        if fg is not None:
            option.palette.setBrush(QPalette.ColorRole.HighlightedText, fg)
        else:
            option.palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#eceef2"))


class GlassPanel(QWidget):
    move_selected = Signal(int)          # row index (0 = best move)
    flip_requested = Signal()
    side_requested = Signal()
    pause_toggled = Signal(bool)
    quit_requested = Signal()

    def __init__(self, cfg: Config):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.opacity = cfg.panel.opacity
        self.arrow_colors = cfg.overlay.arrow_colors
        self.color_key = sys.platform == "win32"   # see OverlayWindow for why
        if not self.color_key:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setWindowOpacity(self.opacity)
        self.setStyleSheet(STYLE)
        self.resize(cfg.panel.width, cfg.panel.height)
        self.position_id = -1
        self.result: AnalysisResult | None = None
        self._win32_done = False

        title = QLabel("♞  Chess Assistant", objectName="title")
        self.flip_btn = QPushButton("Flip", toolTip="Board is upside down? (Ctrl+Alt+F)")
        self.side_btn = QPushButton("Side", toolTip="Wrong side to move? (Ctrl+Alt+S)")
        self.pause_btn = QPushButton("Pause", checkable=True, toolTip="Stop watching the screen (Ctrl+Alt+P)")
        close_btn = QPushButton("✕", objectName="close", toolTip="Quit")
        self.flip_btn.clicked.connect(self.flip_requested)
        self.side_btn.clicked.connect(self.side_requested)
        self.pause_btn.toggled.connect(self.pause_toggled)
        close_btn.clicked.connect(self.quit_requested)
        header = QHBoxLayout()
        header.addWidget(title)
        header.addStretch()
        for b in (self.flip_btn, self.side_btn, self.pause_btn, close_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            header.addWidget(b)

        self.status = QLabel("Starting...", objectName="dim", wordWrap=True)
        self.position = QLabel("", objectName="dim", wordWrap=True)

        self.moves = QTreeWidget()
        self.moves.setHeaderLabels(["", "Move", "Eval", "Win %", ""])
        self.moves.setRootIsDecorated(False)
        self.moves.setItemDelegate(_KeepColors(self.moves))
        self.moves.setIndentation(0)
        self.moves.setColumnWidth(0, 22)
        self.moves.setColumnWidth(1, 70)
        self.moves.setColumnWidth(2, 80)
        self.moves.setColumnWidth(3, 55)
        self.moves.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.moves.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.moves.setFixedHeight(130)
        self.moves.currentItemChanged.connect(self._row_changed)

        self.exp_move = QLabel("", objectName="move")
        self.badge = QLabel("", objectName="badge")
        self.explanation = QLabel("", objectName="explanation", wordWrap=True)
        self.explanation.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.explanation.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.ai_status = QLabel("", objectName="dim", wordWrap=True)

        exp_header = QHBoxLayout()
        exp_header.addWidget(self.exp_move)
        exp_header.addStretch()
        exp_header.addWidget(self.badge)

        footer = QHBoxLayout()
        footer.addWidget(self.ai_status, stretch=1)
        footer.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 10, 8)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self.status)
        layout.addWidget(self.position)
        layout.addWidget(self.moves)
        layout.addLayout(exp_header)
        layout.addWidget(self.explanation, stretch=1)
        layout.addLayout(footer)

    # --- look and feel ---------------------------------------------------------------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._win32_done:
            hwnd = int(self.winId())
            if self.color_key:
                win32.make_layered(hwnd)
                win32.use_color_key(hwnd, self.opacity)
            self._win32_done = True

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        if self.color_key:
            p.fillRect(self.rect(), QColor(*win32.KEY_COLOR))
            # No antialiasing: blended corner pixels would show as a pink fringe.
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        else:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -1, -1), RADIUS, RADIUS)
        p.setPen(QPen(BORDER, 1))
        p.setBrush(BG)
        p.drawPath(path)
        p.end()

    def mousePressEvent(self, event) -> None:
        # Clicking any empty part of the panel starts a drag (Windows moves the window natively).
        if event.button() == Qt.MouseButton.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    # --- content ---------------------------------------------------------------------
    def set_status(self, text: str) -> None:
        self.status.setText(text)

    def set_ai_status(self, text: str) -> None:
        self.ai_status.setText(text)

    def show_position(self, state: BoardState) -> None:
        turn = "White" if " w " in state.fen else "Black"
        text = f"{turn} to move"
        if state.last_move:
            text += f" · last move {state.last_move}"
        if state.inferred:
            text += " · side to move guessed, press Side if wrong"
        self.position.setText(text)
        self.position_id = state.position_id
        self.result = None
        self.moves.clear()
        self.exp_move.setText("")
        self.badge.setText("")
        self.explanation.setText("Thinking...")

    def show_waiting(self) -> None:
        """Shown on the opponent's turn: nothing is calculated then."""
        self.explanation.setText("Opponent's turn. Waiting for their move...")

    def show_analysis(self, result: AnalysisResult) -> None:
        if result.position_id != self.position_id:
            return
        keep = self.selected_index() if self.result else 0
        self.result = result
        self.moves.blockSignals(True)
        self.moves.clear()
        for i, (line, label) in enumerate(zip(result.lines, result.labels)):
            item = QTreeWidgetItem(["●", line.move_san, format_score(line.score_cp, line.mate_in),
                                    f"{line.win_pct:.0f}", label])
            if self.arrow_colors:
                item.setForeground(0, QBrush(QColor(self.arrow_colors[i % len(self.arrow_colors)])))
            item.setForeground(4, QBrush(QColor(LABEL_COLORS.get(label, "#eceef2"))))
            self.moves.addTopLevelItem(item)
        if result.lines:
            self.moves.setCurrentItem(self.moves.topLevelItem(min(keep, len(result.lines) - 1)))
        else:
            self.explanation.setText("Game over.")
        self.moves.blockSignals(False)

    def show_explanation(self, exp: Explanation) -> None:
        if exp.position_id != self.position_id or exp.move_uci != self.selected_move_uci():
            return  # an answer for an old position or another move: ignore
        if exp.source == "template" and self.badge.text().startswith("AI"):
            return  # never replace AI text with the quick text for the same move
        self.exp_move.setText(exp.facts.get("move_san", exp.move_uci))
        self.badge.setText(BADGES.get(exp.source, exp.source))
        self.explanation.setText(exp.text)

    def selected_index(self) -> int:
        item = self.moves.currentItem()
        return max(0, self.moves.indexOfTopLevelItem(item)) if item else 0

    def selected_move_uci(self) -> str | None:
        if not self.result or not self.result.lines:
            return None
        return self.result.lines[min(self.selected_index(), len(self.result.lines) - 1)].move_uci

    def _row_changed(self, current, _previous) -> None:
        if current is not None:
            self.badge.setText("")
            self.move_selected.emit(self.moves.indexOfTopLevelItem(current))
