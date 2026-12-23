"""Exports Final Fantasy VI (Android, SNES, PlayStation, Advance) to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import RomGame
from .scripts import BY_ADDRESS, BY_MAP, RomAiService, RomEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m(), getattr(game, "languages", ("text",)))


def _scripts(game):
    name = {BY_MAP: "maps/map{:03d}", BY_ADDRESS: "all/ca+{:02x}000"}
    yield from rom_export.events(RomEventService(game), lambda group, n: name.get(group, "program").format(n), "05X")
    yield from rom_export.monster_scripts(RomAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: RomGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
