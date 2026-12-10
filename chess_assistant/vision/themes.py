"""Board color themes: the square colors the board finder looks for.

Colors are B, G, R (OpenCV order). Each theme lists the normal light/dark colors and,
separately, the same squares with the site's last-move highlight on them.
A theme.toml in vision/themes/<name>/ (written by tools/capture_templates.py) overrides
the normal colors with measured ones.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from chess_assistant.core.config import FROZEN, PROJECT_ROOT

# Learned pieces are saved here. The installed app keeps them in its data folder, starting empty,
# because another PC's piece set and screen scaling may differ.
THEMES_DIR = PROJECT_ROOT / "data" / "themes" if FROZEN else Path(__file__).resolve().parent / "themes"

BGR = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    name: str
    light: tuple[BGR, ...]          # normal light square (first) and close variants
    dark: tuple[BGR, ...]
    light_hl: tuple[BGR, ...] = ()  # light square with the last-move highlight on it
    dark_hl: tuple[BGR, ...] = ()

    @property
    def all_light(self) -> tuple[BGR, ...]:
        return self.light + self.light_hl

    @property
    def all_dark(self) -> tuple[BGR, ...]:
        return self.dark + self.dark_hl

    @property
    def folder(self) -> Path:
        return THEMES_DIR / self.name


BUILTIN = {
    # chess.com green: #EBECD0 / #739552; last move = yellow at 50% on top.
    "chesscom_green": Theme("chesscom_green",
                            light=((208, 236, 235), (210, 238, 238)), light_hl=((130, 246, 245),),
                            dark=((82, 149, 115), (86, 150, 118)), dark_hl=((67, 202, 185),)),
    # lichess brown: #F0D9B5 / #B58863; last move = rgba(155,199,0,.41) on top.
    "lichess_brown": Theme("lichess_brown",
                           light=((181, 217, 240),), light_hl=((107, 210, 205),),
                           dark=((99, 136, 181),), dark_hl=((58, 162, 170),)),
    # The board drawn by tools/overlay_demo.py.
    "demo": Theme("demo", light=((240, 228, 221),), dark=((173, 134, 111),)),
}


def load_themes(names: list[str]) -> list[Theme]:
    out = []
    for name in names:
        theme = BUILTIN.get(name)
        toml_path = THEMES_DIR / name / "theme.toml"
        if toml_path.exists():
            raw = tomllib.loads(toml_path.read_text())
            light, dark = tuple(raw["light_bgr"]), tuple(raw["dark_bgr"])
            theme = Theme(name, (light,), (dark,),
                          theme.light_hl if theme else (), theme.dark_hl if theme else ())
        if theme is None:
            raise ValueError(f"unknown theme {name!r}: not built in and no {toml_path}")
        out.append(theme)
    return out
