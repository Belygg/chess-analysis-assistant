"""Load config.toml and the .env file.

Usage:
    from chess_assistant.core.config import load_config
    cfg = load_config()
    cfg.engine.multipv      # -> 4
"""
from __future__ import annotations

import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Installed app (built with PyInstaller): config.toml, data/ and stockfish/ sit next to the .exe.
FROZEN = getattr(sys, "frozen", False)
PROJECT_ROOT = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.toml"


def _from_root(path: str) -> str:
    """Relative paths in config.toml are relative to the project / install folder, not the working dir."""
    p = Path(path)
    return str(p if p.is_absolute() else PROJECT_ROOT / p)


@dataclass
class EngineConfig:
    path: str
    threads: int = 4
    hash_mb: int = 256
    multipv: int = 4
    mode: str = "depth"
    depth: int = 20
    time_s: float = 1.5

    def __post_init__(self):
        self.path = _from_root(self.path)
        if self.threads <= 0:   # 0 = auto: half the CPU's threads, so the PC stays responsive
            self.threads = max(1, (os.cpu_count() or 2) // 2)


@dataclass
class ClassificationConfig:
    best: float = 0.0
    excellent: float = 2.0
    good: float = 5.0
    inaccuracy: float = 10.0
    mistake: float = 20.0


@dataclass
class VisionConfig:
    themes: list[str] = field(default_factory=lambda: ["chesscom_green", "lichess_brown"])
    recognizer: str = "template"
    fps: int = 8
    stable_frames: int = 3
    min_square_confidence: float = 0.15


@dataclass
class OverlayConfig:
    arrow_colors: list[str] = field(default_factory=list)
    arrow_opacity: float = 0.75
    show_arrows: int = 4


@dataclass
class PlayConfig:
    my_side: str = "bottom"   # "bottom", "white", "black" or "both"

    def __post_init__(self):
        if self.my_side not in ("bottom", "white", "black", "both"):
            raise ValueError(f'[play] my_side must be "bottom", "white", "black" or "both", not {self.my_side!r}')


@dataclass
class PanelConfig:
    opacity: float = 0.88
    width: int = 380
    height: int = 460


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "qwen3:8b"
    base_url: str = "http://localhost:11434"
    timeout_s: float = 8
    keep_alive: str = "30m"
    max_tokens: int = 300
    auto_explain_top_n: int = 1
    cache_path: str = "data/explanations.sqlite"   # relative to PROJECT_ROOT (see cache.py)


@dataclass
class Config:
    engine: EngineConfig
    classification: ClassificationConfig
    vision: VisionConfig
    overlay: OverlayConfig
    panel: PanelConfig
    play: PlayConfig
    llm: LLMConfig
    hotkeys: dict[str, str]


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> Config:
    """Read config.toml into typed dataclasses and load .env into environment variables."""
    load_dotenv(PROJECT_ROOT / ".env")  # optional; only needed for a cloud LLM backend
    with open(path, "rb") as f:
        raw = tomllib.load(f)
    return Config(
        engine=EngineConfig(**raw["engine"]),
        classification=ClassificationConfig(**raw.get("classification", {})),
        vision=VisionConfig(**raw.get("vision", {})),
        overlay=OverlayConfig(**raw.get("overlay", {})),
        panel=PanelConfig(**raw.get("panel", {})),
        play=PlayConfig(**raw.get("play", {})),
        llm=LLMConfig(**raw.get("llm", {})),
        hotkeys=dict(raw.get("hotkeys", {})),
    )
