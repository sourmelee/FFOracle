"""Exports Final Fantasy II, 20th Anniversary Edition, to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff2gba.export import _text
from ..ff2wsc.scripts import BY_MAP
from ..parts import write_parts
from .data import Ff2PspGame
from .scripts import Ff2PspAiService, Ff2PspEventService


def _scripts(game):
    service = Ff2PspEventService(game)
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"{service.LISTS[group][0]}/from{service.LISTS[group][1] + service._numbers(group, n)[0]}"
    yield from rom_export.events(service, name)
    if game.open:
        yield from rom_export.monster_scripts(Ff2PspAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff2PspGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
