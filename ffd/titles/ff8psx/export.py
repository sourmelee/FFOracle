"""Exports Final Fantasy VIII for PlayStation to a folder: tables, text, scripts, pictures, maps."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import Ff8Game
from .scripts import Ff8AiService, Ff8EventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    yield from rom_export.events(Ff8EventService(game), lambda group, n: f"world_{n:02d}" if group else f"{n:03d}_{game.fields[n].name}")
    yield from rom_export.monster_scripts(Ff8AiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff8Game, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
