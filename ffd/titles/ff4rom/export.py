"""Exports Final Fantasy IV (SNES, PlayStation) to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import WORLD, WORLDS, RomGame
from .scripts import BLOCK, BY_MAP, RomAiService, RomEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    def name(group, n):
        if group != BY_MAP:
            return f"all/scripts{n * BLOCK:03d}"
        return f"maps/{WORLDS[n - WORLD].lower()}" if n >= WORLD else f"maps/map{n:03d}"
    yield from rom_export.events(RomEventService(game), name)
    yield from rom_export.monster_scripts(RomAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: RomGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
