"""Read the pieces on a board image.

Each of the 64 cells is shrunk to 48×48. The square's own color is estimated from the cell's
border and removed, leaving the piece's "foreground" pixels. A cell with almost no foreground
is empty. Otherwise it's compared with stored piece samples: score = share of foreground
pixels where both shape and color agree. Because the background is removed first, the same
samples work on light, dark and highlighted squares.

Samples are learned automatically from a board in the STARTING position (learn_from_start),
once per theme, and saved to vision/themes/<theme>/pieces.npz.
"""
from __future__ import annotations

from pathlib import Path

import chess
import cv2
import numpy as np

from chess_assistant.core.models import SquareReading

SIZE = 48
EMPTY_FRACTION = 0.04       # less foreground than this = empty square
FG_THRESHOLD = 36           # color difference from the square color that counts as "piece"
MIN_BLOB = int(0.03 * SIZE * SIZE)  # smaller pixel groups are specks, not pieces
COLOR_MATCH = 60            # max color difference for a pixel to count as matching a sample
_KERNEL = np.ones((3, 3), np.uint8)
START_ROWS = "rnbqkbnr"


def split_cells(board_img: np.ndarray) -> list[np.ndarray]:
    """64 cells in screen order (row by row from the top-left), each SIZE×SIZE."""
    h, w = board_img.shape[:2]
    cells = []
    for row in range(8):
        for col in range(8):
            y0, y1 = round(row * h / 8), round((row + 1) * h / 8)
            x0, x1 = round(col * w / 8), round((col + 1) * w / 8)
            cells.append(cv2.resize(board_img[y0:y1, x0:x1], (SIZE, SIZE), interpolation=cv2.INTER_AREA))
    return cells


def foreground(cell: np.ndarray) -> np.ndarray:
    """Boolean mask of the pixels that differ from the square color (the piece)."""
    ring = np.concatenate([cell[:2].reshape(-1, 3), cell[-2:].reshape(-1, 3),
                           cell[:, :2].reshape(-1, 3), cell[:, -2:].reshape(-1, 3)])
    bg = np.median(ring, axis=0)
    diff = (np.abs(cell.astype(np.int16) - bg.astype(np.int16)).max(axis=2) > FG_THRESHOLD).astype(np.uint8)
    # A white piece on a light square is mostly just its dark outline: fill everything the
    # outline encloses (whatever the border can't reach without crossing the outline).
    closed = cv2.morphologyEx(diff, cv2.MORPH_CLOSE, _KERNEL)
    outside = np.zeros((SIZE + 2, SIZE + 2), np.uint8)
    outside[1:-1, 1:-1] = closed
    cv2.floodFill(outside, None, (0, 0), 2)
    filled = (outside[1:-1, 1:-1] != 2).astype(np.uint8)
    # Drop small specks such as the coordinate letters drawn on edge squares.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(filled, connectivity=8)
    keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= MIN_BLOB]
    return np.isin(labels, keep)


def square_of_cell(index: int, white_bottom: bool) -> chess.Square:
    row, col = divmod(index, 8)
    return chess.square(col, 7 - row) if white_bottom else chess.square(7 - col, row)


class PieceRecognizer:
    def __init__(self, symbols: list[str], images: np.ndarray, masks: np.ndarray):
        self.symbols = np.array(symbols)
        self.images = images.astype(np.int16)    # (N, SIZE, SIZE, 3)
        self.masks = masks.astype(bool)          # (N, SIZE, SIZE)

    # --- reading ---------------------------------------------------------------------
    def read_cell(self, cell: np.ndarray) -> SquareReading:
        fg = foreground(cell)
        if fg.mean() < EMPTY_FRACTION:
            return SquareReading(None, 1.0)
        union = fg[None] | self.masks
        color_ok = np.abs(self.images - cell.astype(np.int16)[None]).max(axis=3) <= COLOR_MATCH
        both = fg[None] & self.masks & color_ok
        scores = both.sum(axis=(1, 2)) / np.maximum(union.sum(axis=(1, 2)), 1)
        best_per_symbol: dict[str, float] = {}
        for sym, s in zip(self.symbols, scores):
            best_per_symbol[sym] = max(best_per_symbol.get(sym, 0.0), float(s))
        ranked = sorted(best_per_symbol.items(), key=lambda kv: -kv[1])
        best_sym, best = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        return SquareReading(str(best_sym), best - second)

    def read_board(self, board_img: np.ndarray) -> list[SquareReading]:
        """Readings in screen order (index 0 = top-left cell)."""
        return [self.read_cell(c) for c in split_cells(board_img)]

    # --- saving ----------------------------------------------------------------------
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, symbols=self.symbols, images=self.images.astype(np.uint8), masks=self.masks)

    @classmethod
    def load(cls, path: Path) -> "PieceRecognizer | None":
        if not path.exists():
            return None
        data = np.load(path)
        return cls(list(data["symbols"]), data["images"], data["masks"])

    # --- learning --------------------------------------------------------------------
    @classmethod
    def learn_from_start(cls, board_img: np.ndarray) -> "tuple[PieceRecognizer, bool] | None":
        """If the board shows the starting position, learn the pieces from it.

        Returns (recognizer, white_bottom), or None if it isn't the starting position.
        """
        cells = split_cells(board_img)
        masks = [foreground(c) for c in cells]
        occupied = [m.mean() >= EMPTY_FRACTION for m in masks]
        for i, occ in enumerate(occupied):
            if occ != (i // 8 in (0, 1, 6, 7)):
                return None

        def brightness(rows):
            vals = [cv2.cvtColor(cells[i], cv2.COLOR_BGR2GRAY)[masks[i]].mean()
                    for i in range(64) if i // 8 in rows]
            return float(np.mean(vals))

        white_bottom = brightness((6, 7)) > brightness((0, 1))
        start = chess.Board()
        symbols, images, fg = [], [], []
        for i in range(64):
            if not occupied[i]:
                continue
            piece = start.piece_at(square_of_cell(i, white_bottom))
            if piece is None:
                return None
            symbols.append(piece.symbol())
            images.append(cells[i])
            fg.append(masks[i])
        return cls(symbols, np.array(images), np.array(fg)), white_bottom


def placement_from_readings(readings: list[SquareReading], white_bottom: bool) -> str:
    board = chess.Board(None)
    for i, r in enumerate(readings):
        if r.piece:
            board.set_piece_at(square_of_cell(i, white_bottom), chess.Piece.from_symbol(r.piece))
    return board.board_fen()


def guess_white_bottom(readings: list[SquareReading], previous: bool) -> bool:
    """White pieces sit lower on screen than black ones when white is at the bottom."""
    white_rows = [i // 8 for i, r in enumerate(readings) if r.piece and r.piece.isupper()]
    black_rows = [i // 8 for i, r in enumerate(readings) if r.piece and r.piece.islower()]
    if not white_rows or not black_rows:
        return previous
    diff = np.mean(white_rows) - np.mean(black_rows)
    if abs(diff) < 1.0:
        return previous   # too mixed to tell; keep what we had
    return diff > 0
