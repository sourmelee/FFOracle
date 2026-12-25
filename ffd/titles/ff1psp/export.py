"""Exports Final Fantasy of the PSP line to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff1gba.export import _text
from ..ff1gba.scripts import LISTS
from ..ff1wsc.scripts import BY_MAP
from ..parts import write_parts
from .data import Ff1PspGame
from .scripts import Ff1PspAiService, Ff1PspEventService


def _scripts(game):
    if not game.open:
        return
    service = Ff1PspEventService(game)
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"{LISTS[group][0]}/from{service._numbers(group, n)[0]}"
    yield from rom_export.events(service, name)
    yield from rom_export.monster_scripts(Ff1PspAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff1PspGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
