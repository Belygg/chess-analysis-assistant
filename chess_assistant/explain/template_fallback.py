"""Explanations without an LLM: fixed sentences filled in from the facts.

Shown instantly while the LLM works, and used whenever the LLM is missing, slow or wrong.
"""
from __future__ import annotations


def _p(ref: dict) -> str:
    return f"the {ref['piece']} on {ref['square']}"


def _join(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def template_text(facts: dict) -> str:
    s = []
    san, piece, to = facts["move_san"], facts["piece"], facts["to"]

    if facts.get("castling"):
        s.append(f"{san} castles {facts['castling']}.")
    elif facts.get("capture"):
        s.append(f"{san}: the {piece} takes {_p(facts['capture'])}.")
    else:
        s.append(f"{san} moves the {piece} from {facts['from']} to {to}.")
    if facts.get("promotion"):
        s.append(f"The pawn promotes to a {facts['promotion']}.")
    if facts.get("checkmate"):
        s.append("It is checkmate.")
    elif facts.get("check"):
        s.append("It gives check.")

    for t in facts.get("tactics", []):
        if t["type"] == "fork":
            s.append(f"It forks {_join([_p(x) for x in t['targets']])}.")
        elif t["type"] == "pin":
            s.append(f"{_p(t['by']).capitalize()} pins {_p(t['pinned'])} to the king.")
        elif t["type"] in ("discovered_attack", "discovered_check"):
            what = "check" if t["type"] == "discovered_check" else f"an attack on {_p(t['target'])}"
            s.append(f"It uncovers {what} by {_p(t['by'])}.")

    has_fork = any(t["type"] == "fork" for t in facts.get("tactics", []))
    attacked = [a for a in facts.get("attacks_after", []) if a["piece"] != "pawn" or not a["defended"]]
    if attacked and not has_fork:
        s.append(f"It attacks {_join([_p(a) for a in attacked[:2]])}.")

    threats = [t for t in facts.get("new_threats", []) if t["type"] == "wins_material"]
    if threats and not has_fork:
        s.append(f"It threatens {_join([t['move'] for t in threats[:2]])}.")
    if any(t["type"] == "mate" for t in facts.get("new_threats", [])):
        s.append("It threatens mate.")

    stopped = facts.get("opponent_threats_stopped", [])
    if stopped:
        s.append(f"It stops the opponent's {_join([t['move'] for t in stopped[:2]])}.")

    added = facts.get("center_control", {}).get("squares_added", [])
    if added and len(s) < 3:
        s.append(f"It adds control of {_join(added)}.")

    allowed = [t for t in facts.get("opponent_threats_allowed", []) if t["type"] != "recapture"]
    own_hanging = facts.get("hanging_after", {}).get("own", [])
    if allowed:
        s.append(f"Careful: the opponent can answer {_join([t['move'] for t in allowed[:2]])}.")
    elif own_hanging:
        s.append(f"Careful: {_join([_p(x) for x in own_hanging[:2]])} can be taken.")

    pv = facts.get("pv")
    if pv and len(pv) > 1:
        s.append("Main line: " + " ".join(m["san"] for m in pv[:6]) + ".")
    return " ".join(s)
