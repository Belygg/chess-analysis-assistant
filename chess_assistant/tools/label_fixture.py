"""Save a screenshot plus its known position as a test fixture (used to test piece recognition).

How to use:
  1. Open a position on chess.com or lichess. Copy its FEN (chess.com: Share → FEN;
     lichess analysis board: the FEN box under the board).
  2. Run, for example:
       python -m chess_assistant.tools.label_fixture --site chesscom --fen "<FEN>" --white-bottom yes
  3. You have a few seconds (--delay) to switch to the browser; then the monitor is captured.

Writes tests/fixtures/screens/<site>/<name>.png and adds an entry to labels.json there.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import chess
import cv2

from chess_assistant.core.config import PROJECT_ROOT
from chess_assistant.vision.capture import ScreenCapture
from chess_assistant.vision.dpi import make_dpi_aware

FIXTURE_ROOT = PROJECT_ROOT / "tests" / "fixtures" / "screens"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--site", required=True, choices=["chesscom", "lichess"])
    parser.add_argument("--fen", required=True, help="full FEN or just the piece-placement part")
    parser.add_argument("--white-bottom", required=True, choices=["yes", "no"])
    parser.add_argument("--monitor", type=int, default=1, help="mss monitor number (1 = main)")
    parser.add_argument("--delay", type=float, default=3.0, help="seconds to wait before capturing")
    parser.add_argument("--name", help="file name without extension (default: timestamp)")
    args = parser.parse_args()

    # Validate the FEN now so a typo doesn't end up in the test data.
    fen = args.fen.strip()
    board = chess.Board(fen) if " " in fen else chess.Board(fen + " w - - 0 1")
    placement = board.board_fen()

    make_dpi_aware()
    print(f"Capturing monitor {args.monitor} in {args.delay:.0f} s — switch to the board now...")
    time.sleep(args.delay)
    cap = ScreenCapture()
    image = cap.grab_monitor(args.monitor)
    cap.close()

    out_dir = FIXTURE_ROOT / args.site
    out_dir.mkdir(parents=True, exist_ok=True)
    name = args.name or datetime.now().strftime("%Y%m%d_%H%M%S")
    image_path = out_dir / f"{name}.png"
    cv2.imwrite(str(image_path), image)

    labels_path = out_dir / "labels.json"
    labels = json.loads(labels_path.read_text()) if labels_path.exists() else {}
    labels[image_path.name] = {
        "placement": placement,
        "white_bottom": args.white_bottom == "yes",
        "side_to_move": "w" if board.turn == chess.WHITE else "b",
        "full_fen_given": " " in fen,
    }
    labels_path.write_text(json.dumps(labels, indent=2))
    print(f"Saved {image_path} ({image.shape[1]}x{image.shape[0]} px) and updated {labels_path.name}")


if __name__ == "__main__":
    main()
