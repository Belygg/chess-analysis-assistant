"""Stage B of the explanations: let a language model turn the facts into sentences.

Every backend has the same small interface (LLMBackend), so a different one (embedded model,
cloud API) can be added later without touching the rest of the app. Today there is one:
OllamaBackend, which talks to the free local Ollama server.
"""
from __future__ import annotations

import logging
import re
from typing import Callable

from chess_assistant.core.config import LLMConfig

log = logging.getLogger(__name__)

# progress_cb(status_text, fraction 0..1 or None)
ProgressCallback = Callable[[str, float | None], None]


class LLMUnavailable(Exception):
    """The backend can't be reached or the model isn't there."""


class LLMBackend:
    name = "base"

    def available(self) -> bool:
        """True if the server/library is there (the model may still need downloading)."""
        raise NotImplementedError

    def has_model(self) -> bool:
        raise NotImplementedError

    def ensure_model(self, progress_cb: ProgressCallback | None = None) -> None:
        """Download the model if it's missing. Slow; call it from a background thread."""
        raise NotImplementedError

    def warm_up(self) -> None:
        """Load the model into memory so the first real explanation is fast."""
        raise NotImplementedError

    def generate(self, system: str, user: str) -> str:
        raise NotImplementedError


class OllamaBackend(LLMBackend):
    name = "ollama"

    def __init__(self, cfg: LLMConfig, client=None):
        self.cfg = cfg
        if client is None:
            import ollama
            client = ollama.Client(host=cfg.base_url, timeout=cfg.timeout_s)
        self.client = client

    def available(self) -> bool:
        try:
            self.client.list()
            return True
        except Exception as e:  # connection refused, timeout, ...
            log.info("Ollama not reachable at %s: %s", self.cfg.base_url, e)
            return False

    def has_model(self) -> bool:
        try:
            names = {m.model for m in self.client.list().models}
        except Exception:
            return False
        wanted = self.cfg.model if ":" in self.cfg.model else self.cfg.model + ":latest"
        return wanted in names

    def ensure_model(self, progress_cb: ProgressCallback | None = None) -> None:
        if self.has_model():
            return
        # Downloads take minutes, so this uses a client without the short timeout.
        import ollama
        client = ollama.Client(host=self.cfg.base_url)
        for p in client.pull(self.cfg.model, stream=True):
            if progress_cb:
                frac = p.completed / p.total if getattr(p, "total", None) and p.completed else None
                progress_cb(f"Downloading {self.cfg.model}: {p.status}", frac)

    def warm_up(self) -> None:
        # An empty prompt just loads the model into GPU memory. Cold loads can take a minute.
        import ollama
        ollama.Client(host=self.cfg.base_url).generate(
            model=self.cfg.model, prompt="", keep_alive=self.cfg.keep_alive
        )

    def generate(self, system: str, user: str) -> str:
        try:
            resp = self.client.chat(
                model=self.cfg.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                options={"num_predict": self.cfg.max_tokens, "temperature": 0.2},
                think=False,
                keep_alive=self.cfg.keep_alive,
            )
        except Exception as e:
            raise LLMUnavailable(str(e)) from e
        return clean_output(resp.message.content or "")


def clean_output(text: str) -> str:
    """Drop any <think>...</think> block and markdown symbols, collapse whitespace."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = text.replace("**", "").replace("`", "")
    return " ".join(text.split())


def make_backend(cfg: LLMConfig) -> LLMBackend | None:
    if cfg.provider == "ollama":
        return OllamaBackend(cfg)
    if cfg.provider in ("none", ""):
        return None
    raise ValueError(f"unknown LLM provider {cfg.provider!r}")
