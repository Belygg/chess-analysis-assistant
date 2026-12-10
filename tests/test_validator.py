"""M4: the validator accepts true text and rejects made-up squares, moves and pieces."""
import pytest

from chess_assistant.core.models import EngineLine
from chess_assistant.explain.facts import build_facts
from chess_assistant.explain.template_fallback import template_text
from chess_assistant.explain.validator import validate

FEN = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
LINE = EngineLine("f1b5", "Bb5", 25, None, 52.3, ["Bb5", "Nf6", "O-O", "Nxe4", "Re1"], 18)


@pytest.fixture
def facts():
    return build_facts(FEN, "f1b5", LINE, "Best")


def test_true_text_passes(facts):
    text = ("Bb5 moves the bishop from f1 to b5, where it attacks the knight on c6. "
            "The main line continues Nf6 O-O Nxe4 Re1.")
    assert validate(text, facts).ok


def test_unknown_square_rejected(facts):
    r = validate("Bb5 attacks the knight on c6 and prepares a strike on h7.", facts)
    assert not r.ok and "unknown square h7" in r.problems


def test_unknown_move_rejected(facts):
    r = validate("Bb5 prepares Qxf7 next.", facts)
    assert not r.ok and any("Qxf7" in p for p in r.problems)


def test_wrong_piece_on_square_rejected(facts):
    r = validate("Bb5 attacks the bishop on c6.", facts)
    assert not r.ok and "no bishop on c6 after the move" in r.problems


def test_old_square_only_while_describing_the_move(facts):
    assert validate("The bishop on f1 moves to b5.", facts).ok
    # Seen live from qwen3: talking about the moved piece on its old square afterwards.
    assert not validate("The bishop on f1 is hanging after the move.", facts).ok


def test_pv_square_outside_main_line_sentence_rejected(facts):
    # The first-Ollama-test bug: treating the opponent's Nf6 as something Bb5 supports.
    bad = validate("Bb5 supports the knight on f6.", facts)
    assert not bad.ok
    good = validate("The main line continues with Black replying Nf6.", facts)
    assert good.ok, good.problems


@pytest.mark.parametrize("fen,move", [
    (FEN, "f1b5"),
    ("r2qk2r/ppp2ppp/8/4N3/8/8/PPP2PPP/R3K2R w KQkq - 0 1", "e5f7"),
    ("r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4", "e1g1"),
    ("4k3/8/8/8/4N3/8/8/K3R3 w - - 0 1", "e4c5"),
    ("rnbqkb1r/pppp1ppp/5n2/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3", "f3e5"),
])
def test_template_text_always_passes(fen, move):
    f = build_facts(fen, move)
    text = template_text(f)
    assert text.startswith(f["move_san"])
    assert validate(text, f).ok, (text, validate(text, f).problems)
