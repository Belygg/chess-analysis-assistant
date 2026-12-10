"""Check LLM text against the facts before showing it.

The text is rejected (and the template text shown instead) if it mentions:
- a square that appears nowhere in the facts,
- a move (like "Bxf2+") that appears nowhere in the facts,
- a piece type that appears nowhere in the facts,
- "the <piece> on <square>" when that piece is on that square neither before nor after the move,
- a square that is only in the main line (pv), outside a sentence about the main line.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import chess

SQUARE_RE = re.compile(r"\b[a-h][1-8]\b")
SAN_RE = re.compile(r"(?<![\w-])(?:O-O-O|O-O|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8])(?:=[QRBN])?[+#]?")
PIECES = ["king", "queen", "rook", "bishop", "knight", "pawn"]
PIECE_RE = re.compile(r"\b(king|queen|rook|bishop|knight|pawn)s?\b", re.I)
PIECE_ON_RE = re.compile(r"\b(king|queen|rook|bishop|knight|pawn)\s+(?:on|at)\s+([a-h][1-8])\b", re.I)
SQUARE_PIECE_RE = re.compile(r"\b([a-h][1-8])[- ](king|queen|rook|bishop|knight|pawn)\b", re.I)
MAIN_LINE_WORDS = re.compile(r"\bline\b|continu|follow|repl|respond|answer|recapture", re.I)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass
class ValidationResult:
    ok: bool
    problems: list[str] = field(default_factory=list)


def _strings(obj, skip_keys=()) -> list[str]:
    """All string values inside a nested dict/list."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for k, v in obj.items() if k not in skip_keys for s in _strings(v, skip_keys)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v, skip_keys)]
    return []


def _norm_san(san: str) -> str:
    return san.rstrip("+#")


def validate(text: str, facts: dict) -> ValidationResult:
    problems: list[str] = []
    non_pv = " ".join(_strings(facts, skip_keys=("fen", "pv")))
    pv_sans = [m["san"] for m in facts.get("pv", [])]

    known_squares = set(SQUARE_RE.findall(non_pv))
    pv_squares = set(SQUARE_RE.findall(" ".join(pv_sans))) - known_squares
    known_sans = {_norm_san(s) for s in SAN_RE.findall(non_pv)} | {_norm_san(s) for s in pv_sans}
    known_sans.add(_norm_san(facts["move_san"]))
    known_pieces = {p for p in PIECES if re.search(rf"\b{p}\b", non_pv)} | {"king"}
    known_pieces |= {_piece_of_san(s) for s in pv_sans}

    before = chess.Board(facts["fen"])
    after = before.copy(stack=False)
    after.push(chess.Move.from_uci(facts["move_uci"]))

    for sentence in SENTENCE_RE.split(text):
        about_line = bool(MAIN_LINE_WORDS.search(sentence)) or any(
            _norm_san(s) in {_norm_san(p) for p in pv_sans[1:]} for s in SAN_RE.findall(sentence)
        )
        for sq in SQUARE_RE.findall(sentence):
            if sq in known_squares:
                continue
            if sq in pv_squares:
                if not about_line:
                    problems.append(f"square {sq} is only in the main line but used outside it")
                continue
            problems.append(f"unknown square {sq}")
        for san in SAN_RE.findall(sentence):
            if _norm_san(san) not in known_sans:
                problems.append(f"unknown move {san}")
        for piece in PIECE_RE.findall(sentence):
            if piece.lower() not in known_pieces:
                problems.append(f"unknown piece {piece.lower()}")
        if not about_line:
            claims = PIECE_ON_RE.findall(sentence) + [(p, s) for s, p in SQUARE_PIECE_RE.findall(sentence)]
            describes_move = facts["to"] in sentence or _norm_san(facts["move_san"]) in sentence
            for piece, sq in claims:
                if _piece_is_on(piece.lower(), sq, after):
                    continue
                # A piece that is only there BEFORE the move (the mover's old square, a captured
                # piece) may only be named while describing the move itself.
                if not (describes_move and _piece_is_on(piece.lower(), sq, before)):
                    problems.append(f"no {piece.lower()} on {sq} after the move")

    return ValidationResult(ok=not problems, problems=sorted(set(problems)))


def _piece_of_san(san: str) -> str:
    if san.startswith("O-O"):
        return "king"
    return {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}.get(san[0], "pawn")


def _piece_is_on(piece: str, sq: str, *boards: chess.Board) -> bool:
    ptype = PIECES.index(piece)
    wanted = [chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN][ptype]
    s = chess.parse_square(sq)
    return any(b.piece_type_at(s) == wanted for b in boards)
