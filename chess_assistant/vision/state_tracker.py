"""Turn a sequence of piece placements (what the screen shows) into full positions.

The screen shows where pieces are, but not whose turn it is, castling rights or en passant.
- If the new placement is reachable from the last known position by one legal move (or two,
  when a bot answers instantly), that move is played: everything is then exact.
- Otherwise the tracker starts over from the placement. Whose turn it is comes from the site's
  last-move highlight when the reader saw one (`side_hint`: the side that did NOT just move);
  without it, the side at the bottom of the screen is guessed (you, in a game vs a bot) and the
  position is marked `inferred`. Castling is allowed where king and rook are still at home.
"""
from __future__ import annotations

from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class TrackedPosition:
    fen: str
    last_move: str | None    # UCI of the move that led here, if known
    inferred: bool


class StateTracker:
    def __init__(self) -> None:
        self.board: chess.Board | None = None
        self.inferred = False

    def reset(self) -> None:
        self.board = None

    def update(self, placement: str, white_bottom: bool, side_hint: bool | None = None,
               last_move_hint: str | None = None) -> TrackedPosition | None:
        """New position for this placement, or None if nothing changed.

        side_hint: chess.WHITE/BLACK to move according to the last-move highlight, if seen.
        """
        if self.board is not None and self.board.board_fen() == placement:
            return None
        if self.board is not None:
            moves = self._find_moves(self.board, placement)
            if moves:
                for m in moves:
                    self.board.push(m)
                self.inferred = False   # a legal move matched, so whose turn it is is now known
                return TrackedPosition(self.board.fen(), moves[-1].uci(), self.inferred)
        self.board = self._fresh_board(placement, white_bottom, side_hint)
        return TrackedPosition(self.board.fen(), last_move_hint if side_hint is not None else None, self.inferred)

    def toggle_side_to_move(self) -> TrackedPosition | None:
        if self.board is None:
            return None
        b = chess.Board(self.board.fen())
        b.turn = not b.turn
        b.ep_square = None
        if not b.is_valid():
            return None
        self.board, self.inferred = b, True
        return TrackedPosition(b.fen(), None, True)

    @staticmethod
    def _find_moves(board: chess.Board, placement: str) -> list[chess.Move] | None:
        for m in board.legal_moves:
            board.push(m)
            hit = board.board_fen() == placement
            board.pop()
            if hit:
                return [m]
        for m in board.legal_moves:
            board.push(m)
            for reply in board.legal_moves:
                board.push(reply)
                hit = board.board_fen() == placement
                board.pop()
                if hit:
                    board.pop()
                    return [m, reply]
            board.pop()
        return None

    def _fresh_board(self, placement: str, white_bottom: bool, side_hint: bool | None) -> chess.Board:
        board = chess.Board(None)
        board.set_board_fen(placement)
        if placement == chess.Board().board_fen():
            self.inferred = False
            return chess.Board()
        self.inferred = side_hint is None
        board.turn = side_hint if side_hint is not None else (chess.WHITE if white_bottom else chess.BLACK)
        board.castling_rights = _home_castling_rights(board)
        if not board.is_valid():
            # e.g. the side we guessed would be able to capture the enemy king: try the other side.
            board.turn = not board.turn
        return board


def _home_castling_rights(board: chess.Board) -> int:
    rights = 0
    for color, king_sq, rooks in ((chess.WHITE, chess.E1, (chess.H1, chess.A1)),
                                  (chess.BLACK, chess.E8, (chess.H8, chess.A8))):
        if board.piece_at(king_sq) != chess.Piece(chess.KING, color):
            continue
        for rook_sq in rooks:
            if board.piece_at(rook_sq) == chess.Piece(chess.ROOK, color):
                rights |= chess.BB_SQUARES[rook_sq]
    return rights
