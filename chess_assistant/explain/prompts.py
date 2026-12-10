"""Prompt text for the LLM. Change PROMPT_VERSION whenever the prompt or the facts format
changes, so old cached explanations are not reused."""
from __future__ import annotations

import json

PROMPT_VERSION = "v3"

SYSTEM_PROMPT = """You explain chess moves to a club player.
You get a position (FEN), a candidate move and a JSON object of FACTS computed by a chess program.

Rules:
- Use ONLY the facts. Never mention a square, piece or move that is not in the facts.
- Be concrete: name pieces and squares ("the knight on f7 attacks the queen on d8").
- After the move, the moved piece stands on "to". Describe what it attacks from "to"
  ("the knight on f7 forks ..."), never from its old square "from".
- "side" is the player making the move. "opponent_..." fields are about the other player.
- "pv" is the expected main line. Moves alternate between white and black; each entry has its
  "side". The opponent's moves in the pv are replies, never something the candidate move supports.
  If you mention the main line, say so ("the main line continues ...").
- "new_threats" are things the mover could win next if the opponent did nothing.
- "opponent_threats_allowed" are things the opponent can now win; mention them if present.
- "hanging_after.own" lists the mover's pieces that can be taken after the move.
- No generic advice ("develop your pieces", "control the center") unless backed by a fact.
- 2 to 4 sentences, plain text, no lists, no markdown, no headings."""


def user_message(facts: dict) -> str:
    payload = {"fen": facts["fen"], "move": facts["move_san"], "facts": _without(facts, "fen")}
    return json.dumps(payload, separators=(",", ":"))


def _without(d: dict, *keys: str) -> dict:
    return {k: v for k, v in d.items() if k not in keys}
