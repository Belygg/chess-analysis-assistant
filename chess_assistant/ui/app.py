"""Create the QApplication with the right high-DPI settings."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication


def create_app() -> QApplication:
    # Must happen before QApplication exists: use the exact scale (1.25, not rounded to 1),
    # so physical ↔ logical conversion is exact at 125% / 150%.
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Chess Assistant")
    return app
