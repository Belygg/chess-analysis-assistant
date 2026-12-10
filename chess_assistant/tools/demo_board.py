"""A simple playable board in its own window, for testing the assistant without a browser.

Click a piece, then the square to move it to (legal moves only; promotes to a queen).
Run the assistant so it also watches this board's colors:

    python -m chess_assistant.tools.demo_board
    python -m chess_assistant.main --extra-theme demo

Options: --fen "<FEN>" to start elsewhere, --black-bottom, --moves "e4 e5 Nf3" to play moves
automatically (one every --interval seconds) for hands-free tests.
"""
from __future__ import annotations

import argparse
import sys

import chess
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from chess_assistant.ui.app import create_app
from chess_assistant.vision.themes import BUILTIN

_T = BUILTIN["demo"]
LIGHT = QColor(_T.light[0][2], _T.light[0][1], _T.light[0][0])
DARK = QColor(_T.dark[0][2], _T.dark[0][1], _T.dark[0][0])
GLYPHS = {"k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟"}


class DemoBoard(QWidget):
    def __init__(self, board: chess.Board, white_bottom: bool = True):
        super().__init__(None, Qt.WindowType.WindowStaysOnTopHint)  # new windows open behind others otherwise
        self.board, self.white_bottom = board, white_bottom
        self.selected: chess.Square | None = None
        self.setWindowTitle("Demo board")
        self.resize(480, 480)

    def _sq(self) -> float:
        return min(self.width(), self.height()) / 8

    def _square_at(self, x: float, y: float) -> chess.Square | None:
        sq = self._sq()
        col, row = int(x // sq), int(y // sq)
        if not (0 <= col < 8 and 0 <= row < 8):
            return None
        return chess.square(col, 7 - row) if self.white_bottom else chess.square(7 - col, row)

    def play(self, move: chess.Move) -> None:
        self.board.push(move)
        self.setWindowTitle(f"Demo board: {self.board.fen()}")
        self.update()

    def mousePressEvent(self, e) -> None:
        sq = self._square_at(e.position().x(), e.position().y())
        if sq is None:
            return
        if self.selected is not None:
            move = chess.Move(self.selected, sq)
            if self.board.piece_type_at(self.selected) == chess.PAWN and chess.square_rank(sq) in (0, 7):
                move.promotion = chess.QUEEN
            self.selected = None
            if self.board.is_legal(move):
                self.play(move)
                return
        if self.board.color_at(sq) == self.board.turn:
            self.selected = sq
        self.update()

    def paintEvent(self, e) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#303030"))
        sq = self._sq()
        font = QFont("Segoe UI Symbol")
        font.setPixelSize(int(sq * 0.78))
        for s in chess.SQUARES:
            f, r = chess.square_file(s), chess.square_rank(s)
            col, row = (f, 7 - r) if self.white_bottom else (7 - f, r)
            cell = QRectF(col * sq, row * sq, sq, sq)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)   # exact square colors
            p.fillRect(cell, LIGHT if (f + r) % 2 else DARK)
            if s == self.selected:
                p.setPen(QPen(QColor("#f59e0b"), 3))
                p.drawRect(cell.adjusted(2, 2, -2, -2))
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            piece = self.board.piece_at(s)
            if piece:
                path = QPainterPath()
                path.addText(QPointF(0, 0), font, GLYPHS[piece.symbol().lower()])
                path.translate(cell.center() - path.boundingRect().center())
                white = piece.color == chess.WHITE
                p.setPen(QPen(QColor("#1b1b1b"), 1.4))
                p.setBrush(QColor("#fafafa") if white else QColor("#1b1b1b"))
                p.drawPath(path)
        p.end()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fen", default=chess.STARTING_FEN)
    parser.add_argument("--black-bottom", action="store_true")
    parser.add_argument("--moves", default="", help='SAN moves to auto-play, e.g. "e4 e5 Nf3"')
    parser.add_argument("--interval", type=float, default=4.0)
    parser.add_argument("--pos", help="window position x,y")
    args = parser.parse_args()

    app = create_app()
    win = DemoBoard(chess.Board(args.fen), white_bottom=not args.black_bottom)
    if args.pos:
        x, y = (int(v) for v in args.pos.split(","))
        win.move(x, y)
    win.show()
    pending = args.moves.split()

    def next_move() -> None:
        if pending:
            win.play(win.board.parse_san(pending.pop(0)))
            QTimer.singleShot(int(args.interval * 1000), next_move)

    if pending:
        QTimer.singleShot(int(args.interval * 1000), next_move)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
