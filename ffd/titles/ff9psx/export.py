"""Exports Final Fantasy IX for PlayStation to a folder: tables, text, scripts, pictures, maps."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import Ff9Game
from .scripts import Ff9AiService, Ff9EventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    yield from rom_export.events(Ff9EventService(game), lambda group, n: f"world_{n}" if group else f"{n:04d}")
    yield from rom_export.monster_scripts(Ff9AiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff9Game, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
