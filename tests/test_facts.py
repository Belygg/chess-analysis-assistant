"""M3: facts for hand-picked positions (fork, pin, hanging piece, discovered attack, castling...)."""
import pytest

from chess_assistant.core.models import EngineLine
from chess_assistant.explain.facts import build_facts


def test_basic_fields():
    f = build_facts("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "g1f3")
    assert (f["move_san"], f["piece"], f["from"], f["to"], f["side"]) == ("Nf3", "knight", "g1", "f3", "white")
    assert f["capture"] is None and not f["check"] and f["castling"] is None
    assert f["center_control"]["squares_added"] == ["d4", "e5"]


def test_knight_fork():
    # Nxf7 forks the queen on d8 and the rook on h8.
    f = build_facts("r2qk2r/ppp2ppp/8/4N3/8/8/PPP2PPP/R3K2R w KQkq - 0 1", "e5f7")
    fork = next(t for t in f["tactics"] if t["type"] == "fork")
    assert {x["square"] for x in fork["targets"]} == {"d8", "h8"}
    assert f["capture"] == {"square": "f7", "piece": "pawn", "defended": True}
    assert {"square": "f7", "piece": "knight"} in f["hanging_after"]["own"]   # the king can take it


def test_pin():
    # Bb5 pins the knight on c6 to the king on e8 (d7 pawn is gone).
    f = build_facts("r1bqkbnr/ppp2ppp/2n5/4p3/4P3/5N2/PPP2PPP/RNBQKB1R w KQkq - 0 4", "f1b5")
    pin = next(t for t in f["tactics"] if t["type"] == "pin")
    assert pin["pinned"] == {"square": "c6", "piece": "knight"}
    assert pin["by"] == {"square": "b5", "piece": "bishop"}
    assert pin["to"]["square"] == "e8"


def test_hanging_piece_after_greedy_capture():
    # Petrov: 3.Nxe5 leaves the e4 pawn attacked by the f6 knight and undefended.
    f = build_facts("rnbqkb1r/pppp1ppp/5n2/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f3e5")
    assert {"square": "e4", "piece": "pawn"} in f["hanging_after"]["own"]
    assert f["capture"]["defended"] is False


def test_discovered_check():
    # Moving the knight off the e-file uncovers the rook's check on the king on e8.
    f = build_facts("4k3/8/8/8/4N3/8/8/K3R3 w - - 0 1", "e4c5")
    assert f["check"]
    d = next(t for t in f["tactics"] if t["type"] == "discovered_check")
    assert d["by"] == {"square": "e1", "piece": "rook"}


def test_castling_and_king_shield():
    f = build_facts("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4", "e1g1")
    assert f["castling"] == "kingside" and f["piece"] == "king"
    assert f["king_safety"]["own_pawn_shield"]["after"] == 3


def test_threat_stopped():
    # Black threatens Nxe4 (undefended pawn); Nc3 defends it.
    f = build_facts("rnbqkb1r/pppp1ppp/5n2/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "b1c3")
    stopped = {t["move"]: t["why"] for t in f["opponent_threats_stopped"]}
    assert stopped.get("Nxe4") == "target now defended"


def test_new_threat_and_allowed():
    # 1.e4 e5 2.Qh5: threatens Qxe5+ and Qxf7+; nothing of white's hangs.
    f = build_facts("rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2", "d1h5")
    moves = {t["move"] for t in f["new_threats"]}
    assert "Qxe5+" in moves


def test_trade_is_not_hanging():
    # Bxc6 takes a knight that the pawns can take back: a trade, not a hanging bishop.
    f = build_facts("r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 3 3", "b5c6")
    assert f["hanging_after"]["own"] == []
    assert any(t["type"] == "recapture" for t in f["opponent_threats_allowed"])


def test_pv_is_labelled_by_side():
    line = EngineLine("f1b5", "Bb5", 25, None, 52.3, ["Bb5", "Nf6", "O-O"], 18)
    f = build_facts("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f1b5", line, "Best")
    assert f["pv"] == [{"side": "white", "san": "Bb5"}, {"side": "black", "san": "Nf6"}, {"side": "white", "san": "O-O"}]
    assert f["eval"] == {"score": "+0.25", "win_pct": 52.3, "label": "Best"}


def test_illegal_move_raises():
    with pytest.raises(ValueError):
        build_facts("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2e5")
