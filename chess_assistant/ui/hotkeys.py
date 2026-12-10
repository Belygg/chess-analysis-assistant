"""Global hotkeys (work even when the browser has focus). pynput runs its own thread; each
hotkey only emits a Qt signal, and the main thread does the actual work."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)


class Hotkeys(QObject):
    triggered = Signal(str)   # the action name from config.toml [hotkeys], e.g. "flip"

    def __init__(self, mapping: dict[str, str]):
        super().__init__()
        self.mapping = mapping
        self._listener = None

    def start(self) -> None:
        from pynput import keyboard
        combos = {combo: (lambda name=name: self.triggered.emit(name)) for name, combo in self.mapping.items()}
        try:
            self._listener = keyboard.GlobalHotKeys(combos)
            self._listener.start()
        except Exception as e:  # a bad combo in config.toml shouldn't stop the app
            log.warning("hotkeys disabled: %s", e)

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
