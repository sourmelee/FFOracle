"""Exports Final Fantasy for MSX2 to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff1nes.export import _text
from ..ff1nes.scripts import BLOCK, BY_MAP
from ..parts import write_parts
from .data import Ff1MsxGame
from .scripts import Ff1MsxAiService, Ff1MsxEventService


def _scripts(game):
    name = lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"people/from{n * BLOCK:02X}"
    yield from rom_export.events(Ff1MsxEventService(game), name, "02X")
    yield from rom_export.monster_scripts(Ff1MsxAiService(game))


PARTS = rom_export.parts(_text, _scripts, saved=True)


def export(game: Ff1MsxGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
