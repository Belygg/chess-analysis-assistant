"""Find a chess board in a screenshot.

1. Mark pixels that have one of the theme's square colors.
2. Each connected blob that is roughly square and big enough is a candidate.
3. A candidate counts as a board if its 8×8 cells alternate light/dark correctly
   (checked on small patches near each cell's corners, where pieces rarely are).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from chess_assistant.vision.themes import Theme

COLOR_TOLERANCE = 14     # max difference per color channel
MIN_BOARD_PX = 160
MIN_GRID_SCORE = 0.8


@dataclass(frozen=True)
class FoundBoard:
    x: int
    y: int
    width: int
    height: int
    theme: Theme
    score: float


def color_mask(img: np.ndarray, colors, tol: int = COLOR_TOLERANCE) -> np.ndarray:
    img16 = img.astype(np.int16)
    mask = np.zeros(img.shape[:2], bool)
    for c in colors:
        mask |= np.abs(img16 - np.array(c, np.int16)).max(axis=2) <= tol
    return mask.astype(np.uint8)


def _near(color: np.ndarray, palette, tol: int = COLOR_TOLERANCE) -> bool:
    return any(np.abs(color - np.array(p)).max() <= tol for p in palette)


def grid_score(board_img: np.ndarray, theme: Theme) -> float:
    """Fraction of the 64 cells whose corner patches show the expected square color.
    The top-left square on screen is always light (a8 with white at the bottom, h1 otherwise)."""
    h, w = board_img.shape[:2]
    good = 0
    for row in range(8):
        for col in range(8):
            x0, x1 = col * w / 8, (col + 1) * w / 8
            y0, y1 = row * h / 8, (row + 1) * h / 8
            palette = theme.all_light if (row + col) % 2 == 0 else theme.all_dark
            # Small patches just inside each corner; coordinates/pieces may cover some of them.
            for fx, fy in ((0.12, 0.12), (0.88, 0.12), (0.12, 0.88), (0.88, 0.88)):
                px, py = int(x0 + (x1 - x0) * fx), int(y0 + (y1 - y0) * fy)
                patch = board_img[max(0, py - 1):py + 2, max(0, px - 1):px + 2].reshape(-1, 3)
                if _near(np.median(patch, axis=0), palette):
                    good += 1
                    break
    return good / 64


def highlighted_cells(board_img: np.ndarray, theme: Theme) -> list[int]:
    """Screen-order indices (0 = top-left) of cells showing the last-move highlight color."""
    h, w = board_img.shape[:2]
    out = []
    for i in range(64):
        row, col = divmod(i, 8)
        palette = theme.light_hl if (row + col) % 2 == 0 else theme.dark_hl
        if not palette:
            continue
        x0, y0 = col * w / 8, row * h / 8
        hits = 0
        for fx, fy in ((0.12, 0.12), (0.88, 0.12), (0.12, 0.88), (0.88, 0.88)):
            px, py = int(x0 + w / 8 * fx), int(y0 + h / 8 * fy)
            patch = board_img[max(0, py - 1):py + 2, max(0, px - 1):px + 2].reshape(-1, 3)
            hits += _near(np.median(patch, axis=0), palette)
        if hits >= 2:   # two corners agree, so a piece or label covering one corner doesn't matter
            out.append(i)
    return out


def locate_board(img: np.ndarray, themes: list[Theme], min_size: int = MIN_BOARD_PX) -> FoundBoard | None:
    """The biggest board found in `img` (BGR screenshot), or None."""
    best: FoundBoard | None = None
    for theme in themes:
        mask = color_mask(img, theme.all_light + theme.all_dark)
        n, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        for i in range(1, n):
            x, y, w, h, area = (int(v) for v in stats[i])
            if w < min_size or h < min_size or abs(w - h) > 0.04 * max(w, h) or area < 0.3 * w * h:
                continue
            score = grid_score(img[y:y + h, x:x + w], theme)
            if score >= MIN_GRID_SCORE and (best is None or w * h > best.width * best.height):
                best = FoundBoard(x, y, w, h, theme, score)
    return best
