"""Chess pattern helpers used by facts.py: piece values, hanging pieces, threats, forks, pins,
discovered attacks. All plain python-chess, no engine and no LLM.
"""
from __future__ import annotations

import chess

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
CENTER = [chess.D4, chess.E4, chess.D5, chess.E5]


def color_name(color: chess.Color) -> str:
    return "white" if color == chess.WHITE else "black"


def piece_ref(board: chess.Board, sq: chess.Square) -> dict:
    """{"square": "e5", "piece": "pawn"} for the piece on sq."""
    piece = board.piece_at(sq)
    return {"square": chess.square_name(sq), "piece": chess.piece_name(piece.piece_type) if piece else None}


def is_hanging(board: chess.Board, sq: chess.Square) -> bool:
    """Attacked and undefended, or attacked by a cheaper piece. Kings never count."""
    piece = board.piece_at(sq)
    if piece is None or piece.piece_type == chess.KING:
        return False
    attackers = board.attackers(not piece.color, sq)
    if not attackers:
        return False
    if not board.attackers(piece.color, sq):
        return True
    cheapest = min(VALUES[board.piece_type_at(a)] for a in attackers)
    return cheapest < VALUES[piece.piece_type]


def hanging_pieces(board: chess.Board, color: chess.Color) -> list[dict]:
    return [piece_ref(board, sq) for sq in chess.SquareSet(board.occupied_co[color]) if is_hanging(board, sq)]


def threats(board: chess.Board) -> list[dict]:
    """Captures that win material for the side to move, and immediate mates.

    A capture "wins material" if the target is undefended or worth more than the capturing piece.
    Each threat: {"move": "Bxf2+", "uci": ..., "type": "wins_material"|"mate", "target": {...}}.
    """
    out = []
    for move in board.legal_moves:
        if board.gives_check(move):
            board.push(move)
            mate = board.is_checkmate()
            board.pop()
            if mate:
                out.append({"type": "mate", "move": board.san(move), "uci": move.uci()})
                continue
        if not board.is_capture(move) or board.is_en_passant(move):
            continue
        target = board.piece_at(move.to_square)
        attacker = board.piece_at(move.from_square)
        defended = bool(board.attackers(target.color, move.to_square))
        if not defended or VALUES[target.piece_type] > VALUES[attacker.piece_type]:
            out.append({
                "type": "wins_material",
                "move": board.san(move),
                "uci": move.uci(),
                "target": piece_ref(board, move.to_square),
            })
    return out


def threats_if_passing(board: chess.Board, color: chess.Color) -> list[dict]:
    """What `color` could win next move if the other side did nothing (a "null move")."""
    if board.turn == color:
        return threats(board)
    if board.is_check():
        return []  # the side to move must answer the check; passing isn't meaningful
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    return threats(b)


def attack_count(board: chess.Board, color: chess.Color, squares) -> int:
    return sum(1 for sq in squares if board.is_attacked_by(color, sq))


def fork_targets(board: chess.Board, sq: chess.Square) -> list[dict]:
    """Enemy pieces the piece on sq attacks that are the king, undefended or worth more than it.
    Two or more of these is a fork."""
    piece = board.piece_at(sq)
    targets = []
    for t in board.attacks(sq) & board.occupied_co[not piece.color]:
        target = board.piece_at(t)
        if (target.piece_type == chess.KING
                or VALUES[target.piece_type] > VALUES[piece.piece_type]
                or not board.attackers(target.color, t)):
            targets.append(piece_ref(board, t))
    return targets


def pinned_pieces(board: chess.Board, color: chess.Color) -> dict[chess.Square, chess.Square]:
    """Pieces of `color` pinned to their own king -> square of the piece pinning them."""
    out = {}
    king = board.king(color)
    if king is None:
        return out
    for sq in chess.SquareSet(board.occupied_co[color]):
        if sq == king or not board.is_pinned(color, sq):
            continue
        ray = board.pin(color, sq)
        pinners = [s for s in ray if board.color_at(s) == (not color) and s != sq]
        if pinners:
            out[sq] = pinners[0]
    return out


def discovered_attacks(before: chess.Board, after: chess.Board, move: chess.Move, mover: chess.Color) -> list[dict]:
    """Attacks by the mover's sliders that the moved piece uncovered by leaving its square."""
    out = []
    for slider in chess.SquareSet(after.occupied_co[mover]):
        if slider == move.to_square or after.piece_type_at(slider) not in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            continue
        new = (after.attacks(slider) & ~before.attacks(slider)) & after.occupied_co[not mover]
        for target in new:
            if move.from_square in chess.SquareSet.between(slider, target):
                out.append({
                    "type": "discovered_check" if after.piece_type_at(target) == chess.KING else "discovered_attack",
                    "by": piece_ref(after, slider),
                    "target": piece_ref(after, target),
                })
    return out


def king_zone(board: chess.Board, color: chess.Color) -> chess.SquareSet:
    king = board.king(color)
    return board.attacks(king) if king is not None else chess.SquareSet()


def pawn_shield(board: chess.Board, color: chess.Color) -> int:
    """Own pawns on the 3 files around the king, 1-2 ranks in front of it."""
    king = board.king(color)
    if king is None:
        return 0
    kf, kr = chess.square_file(king), chess.square_rank(king)
    step = 1 if color == chess.WHITE else -1
    count = 0
    for f in range(max(0, kf - 1), min(7, kf + 1) + 1):
        for d in (1, 2):
            r = kr + step * d
            if 0 <= r <= 7 and board.piece_at(chess.square(f, r)) == chess.Piece(chess.PAWN, color):
                count += 1
    return count
