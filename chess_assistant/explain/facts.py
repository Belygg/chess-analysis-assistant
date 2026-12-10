"""Stage A of the explanations: compute concrete facts about one candidate move.

The result is a JSON-friendly dict (schema in PLAN.md §4). The LLM may only talk about what is
in here, and validator.py checks its text against it.

Usage:
    facts = build_facts(fen, "g1f3", line=engine_line, label="Best")
"""
from __future__ import annotations

import chess

from chess_assistant.core.models import EngineLine
from chess_assistant.engine.winprob import format_score
from chess_assistant.explain import tactics as T


def build_facts(fen: str, move_uci: str, line: EngineLine | None = None, label: str | None = None) -> dict:
    before = chess.Board(fen)
    move = chess.Move.from_uci(move_uci)
    if not before.is_legal(move):
        raise ValueError(f"illegal move {move_uci} in {fen}")
    mover, opponent = before.turn, not before.turn
    piece = before.piece_at(move.from_square)

    after = before.copy(stack=False)
    after.push(move)

    facts: dict = {
        "fen": fen,
        "side": T.color_name(mover),
        "move_san": before.san(move),
        "move_uci": move_uci,
        "piece": chess.piece_name(piece.piece_type),
        "from": chess.square_name(move.from_square),
        "to": chess.square_name(move.to_square),
        "capture": _capture(before, move),
        "check": after.is_check(),
        "checkmate": after.is_checkmate(),
        "castling": _castling(before, move),
        "promotion": chess.piece_name(move.promotion) if move.promotion else None,
    }

    to = move.to_square
    attacked = after.attacks(to)
    facts["attacks_after"] = [
        {**T.piece_ref(after, sq), "defended": bool(after.attackers(opponent, sq))}
        for sq in attacked & after.occupied_co[opponent]
    ]
    facts["defends_after"] = [T.piece_ref(after, sq) for sq in attacked & after.occupied_co[mover]]

    # Threats: what the mover could win next move, new compared with before the move.
    old_threats = {t["uci"] for t in T.threats(before)}
    facts["new_threats"] = [
        _strip(t) for t in T.threats_if_passing(after, mover) if t["uci"] not in old_threats
    ]

    # Opponent threats: before the move (if it were their turn) vs after the move.
    opp_before = T.threats_if_passing(before, opponent)
    opp_after = T.threats(after)
    after_ucis = {t["uci"] for t in opp_after}
    before_ucis = {t["uci"] for t in opp_before}
    facts["opponent_threats_stopped"] = [
        {**_strip(t), "why": _why_stopped(t, move, after)} for t in opp_before if t["uci"] not in after_ucis
    ]
    facts["opponent_threats_allowed"] = [_strip(t) for t in opp_after if t["uci"] not in before_ucis]

    # Taking a piece worth at least as much as ours is a trade, not "hanging", even if it can be
    # taken back.
    trade = facts["capture"] is not None and (
        T.VALUES[chess.PAWN if before.is_en_passant(move) else before.piece_type_at(to)]
        >= T.VALUES[piece.piece_type]
    )
    if trade:
        for t in facts["opponent_threats_allowed"]:
            if t.get("target", {}).get("square") == facts["to"]:
                t["type"] = "recapture"
    facts["hanging_after"] = {
        "own": [p for p in T.hanging_pieces(after, mover) if not (trade and p["square"] == facts["to"])],
        "opponent": T.hanging_pieces(after, opponent),
    }

    center_before = {sq for sq in T.CENTER if before.is_attacked_by(mover, sq)}
    center_after = {sq for sq in T.CENTER if after.is_attacked_by(mover, sq)}
    facts["center_control"] = {
        "before": len(center_before),
        "after": len(center_after),
        "squares_added": [chess.square_name(s) for s in sorted(center_after - center_before)],
        "squares_lost": [chess.square_name(s) for s in sorted(center_before - center_after)],
    }
    facts["mobility"] = {"before": _mobility(before, mover), "after": _mobility(after, mover)}

    facts["king_safety"] = {
        "own_pawn_shield": {"before": T.pawn_shield(before, mover), "after": T.pawn_shield(after, mover)},
        "enemy_attacks_on_own_king_zone": {
            "before": T.attack_count(before, opponent, T.king_zone(before, mover)),
            "after": T.attack_count(after, opponent, T.king_zone(after, mover)),
        },
        "own_attacks_on_enemy_king_zone": {
            "before": T.attack_count(before, mover, T.king_zone(before, opponent)),
            "after": T.attack_count(after, mover, T.king_zone(after, opponent)),
        },
    }

    facts["tactics"] = _tactics(before, after, move, mover, opponent)

    if line is not None:
        facts["pv"] = _labelled_pv(line.pv_san, mover)
        facts["eval"] = {
            "score": format_score(line.score_cp, line.mate_in),
            "win_pct": round(line.win_pct, 1),
            "label": label,
        }
    return facts


def _capture(board: chess.Board, move: chess.Move) -> dict | None:
    if not board.is_capture(move):
        return None
    if board.is_en_passant(move):
        sq = chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))
        return {"square": chess.square_name(sq), "piece": "pawn", "en_passant": True}
    target = board.piece_at(move.to_square)
    defended = bool(board.attackers(target.color, move.to_square))
    return {**T.piece_ref(board, move.to_square), "defended": defended}


def _castling(board: chess.Board, move: chess.Move) -> str | None:
    if board.is_kingside_castling(move):
        return "kingside"
    if board.is_queenside_castling(move):
        return "queenside"
    return None


def _mobility(board: chess.Board, color: chess.Color) -> int:
    b = board.copy(stack=False)
    b.turn = color
    return b.pseudo_legal_moves.count()


def _strip(threat: dict) -> dict:
    return {k: v for k, v in threat.items() if k != "uci"}


def _why_stopped(threat: dict, move: chess.Move, after: chess.Board) -> str:
    t = chess.Move.from_uci(threat["uci"])
    if t.from_square == move.to_square:
        return "attacker captured"
    if threat["type"] == "mate":
        return "mate square covered"
    if t.to_square == move.from_square:
        return "threatened piece moved away"
    if after.is_legal(t):
        return "target now defended"
    return "capture now blocked"


def _tactics(before: chess.Board, after: chess.Board, move: chess.Move,
             mover: chess.Color, opponent: chess.Color) -> list[dict]:
    out = []
    targets = T.fork_targets(after, move.to_square)
    if len(targets) >= 2:
        out.append({"type": "fork", "by": T.piece_ref(after, move.to_square), "targets": targets})

    old_pins = T.pinned_pieces(before, opponent)
    for sq, pinner in T.pinned_pieces(after, opponent).items():
        if old_pins.get(sq) != pinner:
            out.append({
                "type": "pin",
                "pinned": T.piece_ref(after, sq),
                "by": T.piece_ref(after, pinner),
                "to": T.piece_ref(after, after.king(opponent)),
            })

    out.extend(T.discovered_attacks(before, after, move, mover))

    if after.is_checkmate():
        out.append({"type": "checkmate"})
    return out


def _labelled_pv(pv_san: list[str], mover: chess.Color) -> list[dict]:
    """Main line with the side of each move, so nobody reads it as one side's plan."""
    side = mover
    out = []
    for san in pv_san:
        out.append({"side": T.color_name(side), "san": san})
        side = not side
    return out
