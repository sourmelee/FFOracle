"""Exports Final Fantasy for Game Boy Advance to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff1wsc.scripts import BY_MAP
from ..parts import write_parts
from ..rom_common import write_csv
from .data import Ff1GbaGame
from .scripts import LISTS, Ff1GbaAiService, Ff1GbaEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_').replace(',', '')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    service = Ff1GbaEventService(game)
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"{LISTS[group][0]}/from{service._numbers(group, n)[0]}"
    yield from rom_export.events(service, name)
    yield from rom_export.monster_scripts(Ff1GbaAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff1GbaGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
