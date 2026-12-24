"""Exports Final Fantasy III for the Famicom to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import Ff3Game
from .scripts import BLOCK, BY_MAP, BY_NUMBER, Ff3AiService, Ff3EventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"{'scenes' if group == BY_NUMBER else 'events'}/from{n * BLOCK:03d}"
    yield from rom_export.events(Ff3EventService(game), name)
    yield from rom_export.monster_scripts(Ff3AiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff3Game, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
