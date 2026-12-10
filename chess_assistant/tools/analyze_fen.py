"""Analyse one position from the command line: engine lines, labels, facts and explanations.

Examples:
    python -m chess_assistant.tools.analyze_fen "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
    python -m chess_assistant.tools.analyze_fen "<FEN>" --explain all --no-llm
    python -m chess_assistant.tools.analyze_fen "<FEN>" --facts      # also print the facts JSON
"""
from __future__ import annotations

import argparse
import json
import logging
import time

import chess

from chess_assistant.core.config import load_config
from chess_assistant.engine.stockfish import StockfishEngine, analyse_position
from chess_assistant.engine.winprob import format_score
from chess_assistant.explain.explainer import Explainer
from chess_assistant.explain.facts import build_facts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fen", nargs="?", default=chess.STARTING_FEN)
    parser.add_argument("--depth", type=int, help="override [engine] depth")
    parser.add_argument("--multipv", type=int, help="override [engine] multipv")
    parser.add_argument("--explain", choices=["top", "all", "none"], default="top")
    parser.add_argument("--no-llm", action="store_true", help="template explanations only")
    parser.add_argument("--facts", action="store_true", help="print the facts JSON too")
    parser.add_argument("-v", "--verbose", action="store_true", help="log why LLM text was rejected")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, format="%(message)s")

    cfg = load_config()
    if args.depth:
        cfg.engine.mode, cfg.engine.depth = "depth", args.depth
    fen = chess.Board(args.fen).fen()  # validates and normalises

    explainer = None
    if args.explain != "none":
        explainer = Explainer(cfg.llm, use_default_backend=not args.no_llm)
        if not args.no_llm:
            print("Preparing the AI model (first time can take a minute)...")
            explainer.start(blocking=True, progress_cb=lambda text, frac: None)
            print(explainer.status)

    t0 = time.perf_counter()
    with StockfishEngine(cfg.engine) as sf:
        result = analyse_position(sf, fen, cfg.classification, multipv=args.multipv)
    print(f"\n{chess.Board(fen)}\n\n{fen}\nEngine: {time.perf_counter() - t0:.1f} s\n")

    if not result.lines:
        print("No legal moves (game over).")
        return

    print(f"{'#':>2}  {'move':<8}{'eval':>10}{'win%':>7}  {'label':<11}{'depth':>5}  main line")
    for i, (line, label) in enumerate(zip(result.lines, result.labels), 1):
        score = format_score(line.score_cp, line.mate_in)
        print(f"{i:>2}  {line.move_san:<8}{score:>10}{line.win_pct:>7.1f}  {label:<11}{line.depth:>5}  "
              + " ".join(line.pv_san[:8]))

    if explainer is None:
        return
    n = 1 if args.explain == "top" else len(result.lines)
    for i, (line, label) in enumerate(list(zip(result.lines, result.labels))[:n], 1):
        facts = build_facts(fen, line.move_uci, line, label)
        if args.facts:
            print(f"\nFacts for {line.move_san}:\n{json.dumps(facts, indent=1)}")
        t0 = time.perf_counter()
        exp = explainer.explain(0, facts)
        print(f"\n#{i} {line.move_san} [{exp.source}, {time.perf_counter() - t0:.1f} s]\n  {exp.text}")


if __name__ == "__main__":
    main()
