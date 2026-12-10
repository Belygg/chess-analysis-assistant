"""Saves LLM explanations in a small sqlite file so a repeated position is explained instantly."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from chess_assistant.core.config import PROJECT_ROOT


class ExplanationCache:
    def __init__(self, path: str | Path):
        path = Path(path)
        self.path = path if path.is_absolute() or str(path) == ":memory:" else PROJECT_ROOT / path
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False) if str(path) == ":memory:" else None
        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS explanations ("
                " fen TEXT, move_uci TEXT, prompt_version TEXT, model TEXT, text TEXT,"
                " created TEXT DEFAULT CURRENT_TIMESTAMP,"
                " PRIMARY KEY (fen, move_uci, prompt_version, model))"
            )

    def _connect(self) -> sqlite3.Connection:
        # A new connection per call keeps this safe to use from several worker threads.
        return self._memory_conn or sqlite3.connect(self.path, timeout=5)

    def get(self, fen: str, move_uci: str, prompt_version: str, model: str) -> str | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT text FROM explanations WHERE fen=? AND move_uci=? AND prompt_version=? AND model=?",
                (fen, move_uci, prompt_version, model),
            ).fetchone()
        return row[0] if row else None

    def put(self, fen: str, move_uci: str, prompt_version: str, model: str, text: str) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO explanations (fen, move_uci, prompt_version, model, text)"
                " VALUES (?, ?, ?, ?, ?)",
                (fen, move_uci, prompt_version, model, text),
            )
