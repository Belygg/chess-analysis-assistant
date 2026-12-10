"""Puts the explanation steps together: facts → cache → LLM → validator → template fallback.

Usage:
    explainer = Explainer(cfg.llm)
    explainer.start()                       # background: check Ollama, download model, warm up
    quick = explainer.template(position_id, facts)   # instant
    full = explainer.explain(position_id, facts)     # may take a second; never raises
"""
from __future__ import annotations

import logging
import threading

from chess_assistant.core.config import LLMConfig
from chess_assistant.core.models import Explanation
from chess_assistant.explain.cache import ExplanationCache
from chess_assistant.explain.llm import LLMBackend, ProgressCallback, make_backend
from chess_assistant.explain.prompts import PROMPT_VERSION, SYSTEM_PROMPT, user_message
from chess_assistant.explain.template_fallback import template_text
from chess_assistant.explain.validator import validate

log = logging.getLogger(__name__)

INSTALL_HINT = "Install Ollama from ollama.com for AI explanations. Showing simple explanations for now."


class Explainer:
    def __init__(self, cfg: LLMConfig, backend: LLMBackend | None = None,
                 cache: ExplanationCache | None = None, use_default_backend: bool = True):
        self.cfg = cfg
        self.backend = backend if backend is not None or not use_default_backend else make_backend(cfg)
        self.cache = cache if cache is not None else ExplanationCache(cfg.cache_path)
        self.ready = False          # True once the model is downloaded and reachable
        self.status = "Starting AI explanations..."

    def start(self, progress_cb: ProgressCallback | None = None, blocking: bool = False) -> None:
        """Check the backend, download the model if needed and warm it up."""
        if blocking:
            self._prepare(progress_cb)
        else:
            threading.Thread(target=self._prepare, args=(progress_cb,), daemon=True).start()

    def _prepare(self, progress_cb: ProgressCallback | None) -> None:
        def report(text: str, frac: float | None = None) -> None:
            self.status = text
            if progress_cb:
                progress_cb(text, frac)

        if self.backend is None:
            report("AI explanations are off. Showing simple explanations.")
            return
        if not self.backend.available():
            report(INSTALL_HINT)
            return
        try:
            self.backend.ensure_model(report)
            report(f"Loading {self.cfg.model}...")
            self.backend.warm_up()
        except Exception as e:
            log.warning("LLM setup failed: %s", e)
            report(f"AI explanations unavailable ({e}). Showing simple explanations.")
            return
        self.ready = True
        report(f"AI explanations ready ({self.cfg.model}).")

    def template(self, position_id: int, facts: dict) -> Explanation:
        return Explanation(position_id, facts["move_uci"], template_text(facts), "template", True, facts)

    def explain(self, position_id: int, facts: dict) -> Explanation:
        """Best available explanation. Falls back to the template text on any problem."""
        fen, move = facts["fen"], facts["move_uci"]
        cached = self.cache.get(fen, move, PROMPT_VERSION, self.cfg.model)
        if cached:
            return Explanation(position_id, move, cached, "cache", True, facts)
        if not self.ready or self.backend is None:
            return self.template(position_id, facts)
        try:
            text = self.backend.generate(SYSTEM_PROMPT, user_message(facts))
        except Exception as e:
            log.info("LLM call failed for %s %s: %s", fen, move, e)
            return self.template(position_id, facts)
        result = validate(text, facts)
        if not text or not result.ok:
            log.info("LLM text rejected for %s %s: %s | %r", fen, move, result.problems, text)
            return self.template(position_id, facts)
        self.cache.put(fen, move, PROMPT_VERSION, self.cfg.model, text)
        return Explanation(position_id, move, text, "llm", True, facts)
