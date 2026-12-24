"""Exports Final Fantasy II for the Famicom to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import Ff2Game
from .scripts import BLOCK, BY_MAP, PEOPLE, Ff2AiService, Ff2EventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(', ', '_').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"people/from{n * BLOCK:02X}" if group == PEOPLE else "scenes"
    yield from rom_export.events(Ff2EventService(game), name, "02X")
    yield from rom_export.monster_scripts(Ff2AiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff2Game, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
