"""M4: the explanation pipeline with a fake Ollama client (no server needed), plus one live test.

Run the live test with:  $env:RUN_LIVE=1; pytest tests/test_llm_mocked.py
"""
import os
from types import SimpleNamespace

import httpx
import pytest

from chess_assistant.core.config import LLMConfig
from chess_assistant.explain.cache import ExplanationCache
from chess_assistant.explain.explainer import INSTALL_HINT, Explainer
from chess_assistant.explain.facts import build_facts
from chess_assistant.explain.llm import OllamaBackend, clean_output
from chess_assistant.explain.prompts import PROMPT_VERSION

FEN = "r2qk2r/ppp2ppp/8/4N3/8/8/PPP2PPP/R3K2R w KQkq - 0 1"
GOOD = "Nxf7 takes the pawn on f7 and forks the queen on d8 and the rook on h8."


class FakeClient:
    """Stands in for ollama.Client. `reply` is the text, or an exception to raise."""

    def __init__(self, reply=GOOD, models=("qwen3:8b",), down=False):
        self.reply, self.models, self.down, self.calls = reply, models, down, 0

    def list(self):
        if self.down:
            raise httpx.ConnectError("connection refused")
        return SimpleNamespace(models=[SimpleNamespace(model=m) for m in self.models])

    def chat(self, **kwargs):
        self.calls += 1
        assert kwargs["think"] is False and kwargs["keep_alive"] == "30m"
        if isinstance(self.reply, Exception):
            raise self.reply
        return SimpleNamespace(message=SimpleNamespace(content=self.reply))


def make(client):
    cfg = LLMConfig()
    backend = OllamaBackend(cfg, client=client)
    backend.warm_up = lambda: None
    exp = Explainer(cfg, backend=backend, cache=ExplanationCache(":memory:"))
    exp.start(blocking=True)
    return exp


@pytest.fixture
def facts():
    return build_facts(FEN, "e5f7")


def test_success_then_cached(facts):
    client = FakeClient()
    exp = make(client)
    assert exp.ready
    first = exp.explain(1, facts)
    assert (first.source, first.text, first.position_id) == ("llm", GOOD, 1)
    second = exp.explain(2, facts)
    assert second.source == "cache" and client.calls == 1


def test_timeout_falls_back_to_template(facts):
    exp = make(FakeClient(reply=httpx.ReadTimeout("timed out")))
    e = exp.explain(1, facts)
    assert e.source == "template" and e.text.startswith("Nxf7")


def test_ollama_not_running(facts):
    exp = make(FakeClient(down=True))
    assert not exp.ready and exp.status == INSTALL_HINT
    assert exp.explain(1, facts).source == "template"


def test_hallucinated_square_rejected(facts):
    exp = make(FakeClient(reply="Nxf7 forks the queen and threatens mate on g7."))
    e = exp.explain(1, facts)
    assert e.source == "template"
    assert exp.cache.get(FEN, "e5f7", PROMPT_VERSION, "qwen3:8b") is None   # bad text is never cached


def test_clean_output():
    assert clean_output("<think>hmm</think>\n**Nf3** develops   the `knight`.") == "Nf3 develops the knight."


def test_missing_model_is_detected():
    backend = OllamaBackend(LLMConfig(model="llama3.2"), client=FakeClient(models=("qwen3:8b",)))
    assert not backend.has_model()
    backend = OllamaBackend(LLMConfig(model="llama3.2"), client=FakeClient(models=("llama3.2:latest",)))
    assert backend.has_model()


@pytest.mark.skipif(os.environ.get("RUN_LIVE") != "1", reason="set RUN_LIVE=1 to call the local Ollama")
def test_live_ollama(facts):
    exp = Explainer(LLMConfig(), cache=ExplanationCache(":memory:"))
    exp.start(blocking=True)
    assert exp.ready, exp.status
    e = exp.explain(1, facts)
    assert e.text
    print(f"\n[{e.source}] {e.text}")
