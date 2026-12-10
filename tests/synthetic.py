"""Draw fake screenshots of a board (theme colors + letter-shaped pieces) for vision tests."""
import chess
import cv2
import numpy as np

from chess_assistant.vision.themes import Theme


def render_board(board: chess.Board, theme: Theme, size: int = 480, white_bottom: bool = True,
                 highlight: tuple[chess.Square, ...] = ()) -> np.ndarray:
    sq = size / 8
    img = np.zeros((size, size, 3), np.uint8)
    for s in chess.SQUARES:
        f, r = chess.square_file(s), chess.square_rank(s)
        col, row = (f, 7 - r) if white_bottom else (7 - f, r)
        light = (f + r) % 2 == 1
        if s in highlight:
            color = (theme.light_hl if light else theme.dark_hl)[0]
        else:
            color = (theme.light if light else theme.dark)[0]
        x0, y0, x1, y1 = round(col * sq), round(row * sq), round((col + 1) * sq), round((row + 1) * sq)
        img[y0:y1, x0:x1] = color
        piece = board.piece_at(s)
        if piece:
            text = piece.symbol().upper()
            fill = (250, 250, 250) if piece.color else (30, 30, 30)
            edge = (30, 30, 30) if piece.color else (250, 250, 250)
            scale = sq / 30
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, scale, 2)
            org = (int(x0 + (sq - tw) / 2), int(y0 + (sq + th) / 2))
            # Letter shape, then a thicker outline around it (real piece sets have outlines).
            shape = np.zeros(img.shape[:2], np.uint8)
            cv2.putText(shape, text, org, cv2.FONT_HERSHEY_DUPLEX, scale, 255, max(2, int(sq / 12)))
            outline = cv2.dilate(shape, np.ones((3, 3), np.uint8), iterations=max(1, int(sq / 30)))
            img[outline > 0] = edge
            img[shape > 0] = fill
    return img


def render_screen(board_img: np.ndarray, x: int, y: int, w: int = 1600, h: int = 900) -> np.ndarray:
    screen = np.full((h, w, 3), (40, 38, 36), np.uint8)
    cv2.rectangle(screen, (20, 20), (300, 120), (90, 160, 120), -1)   # some unrelated UI
    bh, bw = board_img.shape[:2]
    screen[y:y + bh, x:x + bw] = board_img
    return screen
