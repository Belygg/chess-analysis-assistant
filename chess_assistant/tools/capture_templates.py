"""Cut piece templates out of a screenshot of the STARTING position. Run once per theme.

How to use:
  1. Open a board in the starting position (chess.com: new analysis board;
     lichess: lichess.org/analysis). Keep default board and pieces. No highlights
     or arrows on the board, mouse away from it.
  2. Run, for example:
       python -m chess_assistant.tools.capture_templates --theme chesscom_green
     (or pass --image some_screenshot.png instead of capturing the screen)
  3. A window opens: drag a rectangle EXACTLY around the 64 squares, then press Enter.

Writes chess_assistant/vision/themes/<theme>/:
  wP_light.png, wP_dark.png, ..., bK_light.png   (each piece on the square colors it has)
  empty_light.png, empty_dark.png
  theme.toml                                     (average light/dark square colors)
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import chess
import cv2
import numpy as np

from chess_assistant.vision.capture import ScreenCapture
from chess_assistant.vision.dpi import make_dpi_aware

THEMES_DIR = Path(__file__).resolve().parents[1] / "vision" / "themes"
MAX_PREVIEW = 1400  # largest side of the selection window, so a 4K screenshot fits


def select_board(image: np.ndarray) -> tuple[int, int, int, int]:
    """Let the user drag a rectangle on a (shrunk) preview; return it in full-size pixels."""
    scale = min(1.0, MAX_PREVIEW / max(image.shape[:2]))
    preview = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    x, y, w, h = cv2.selectROI("Drag around the board, then press Enter", preview, showCrosshair=False)
    cv2.destroyAllWindows()
    if w == 0 or h == 0:
        raise SystemExit("No rectangle selected.")
    return round(x / scale), round(y / scale), round(w / scale), round(h / scale)


def square_color(square: chess.Square) -> str:
    # a1 is dark; a square is light when file + rank is odd.
    return "light" if (chess.square_file(square) + chess.square_rank(square)) % 2 else "dark"


def cell_bounds(square: chess.Square, size: float, white_bottom: bool) -> tuple[int, int, int, int]:
    """Pixel box (x0, y0, x1, y1) of a square inside the cropped board image."""
    file, rank = chess.square_file(square), chess.square_rank(square)
    col, row = (file, 7 - rank) if white_bottom else (7 - file, rank)
    return round(col * size), round(row * size), round((col + 1) * size), round((row + 1) * size)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--theme", required=True, help="folder name, e.g. chesscom_green")
    parser.add_argument("--image", help="use a saved screenshot instead of capturing")
    parser.add_argument("--monitor", type=int, default=1)
    parser.add_argument("--delay", type=float, default=3.0)
    parser.add_argument("--black-bottom", action="store_true", help="board is flipped")
    args = parser.parse_args()

    make_dpi_aware()
    if args.image:
        image = cv2.imread(args.image)
        if image is None:
            raise SystemExit(f"Could not read {args.image}")
    else:
        print(f"Capturing monitor {args.monitor} in {args.delay:.0f} s — switch to the board now...")
        time.sleep(args.delay)
        cap = ScreenCapture()
        image = cap.grab_monitor(args.monitor)
        cap.close()

    x, y, w, h = select_board(image)
    side = min(w, h)  # boards are square; ignore a slightly uneven selection
    board_img = image[y:y + side, x:x + side]
    size = side / 8
    white_bottom = not args.black_bottom

    out_dir = THEMES_DIR / args.theme
    out_dir.mkdir(parents=True, exist_ok=True)

    start = chess.Board()
    empty_pixels: dict[str, list[np.ndarray]] = {"light": [], "dark": []}
    for square in chess.SQUARES:
        x0, y0, x1, y1 = cell_bounds(square, size, white_bottom)
        cell = board_img[y0:y1, x0:x1]
        color = square_color(square)
        piece = start.piece_at(square)
        if piece is None:
            empty_pixels[color].append(cell.reshape(-1, 3))
            if len(empty_pixels[color]) == 1:
                cv2.imwrite(str(out_dir / f"empty_{color}.png"), cell)
            continue
        # "wP"/"bP" instead of "P"/"p": Windows file names ignore upper/lower case.
        # Pawns appear several times per square color; the last one simply overwrites.
        name = f"{'w' if piece.color else 'b'}{piece.symbol().upper()}_{color}.png"
        cv2.imwrite(str(out_dir / name), cell)

    light = np.median(np.vstack(empty_pixels["light"]), axis=0).astype(int)
    dark = np.median(np.vstack(empty_pixels["dark"]), axis=0).astype(int)
    (out_dir / "theme.toml").write_text(
        "# Median square colors measured from the starting position (B, G, R order).\n"
        f"light_bgr = [{light[0]}, {light[1]}, {light[2]}]\n"
        f"dark_bgr = [{dark[0]}, {dark[1]}, {dark[2]}]\n"
        f"template_square_px = {round(size)}\n"
    )
    print(f"Board {side}x{side} px at ({x}, {y}); square = {size:.1f} px")
    print(f"Saved {len(list(out_dir.glob('*.png')))} images and theme.toml to {out_dir}")


if __name__ == "__main__":
    main()
