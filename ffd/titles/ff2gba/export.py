"""Exports Final Fantasy II for Game Boy Advance to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff2wsc.scripts import BY_MAP
from ..parts import write_parts
from ..rom_common import write_csv
from .data import Ff2GbaGame
from .scripts import Ff2GbaAiService, Ff2GbaEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_').replace(',', '')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    service = Ff2GbaEventService(game)
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"{service.LISTS[group][0]}/from{service.LISTS[group][1] + service._numbers(group, n)[0]}"
    yield from rom_export.events(service, name)
    yield from rom_export.monster_scripts(Ff2GbaAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff2GbaGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
