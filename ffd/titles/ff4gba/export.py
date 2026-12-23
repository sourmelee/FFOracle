"""Exports Final Fantasy IV Advance to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import AdvanceGame
from .scripts import BLOCK, BY_MAP, AdvanceAiService, AdvanceEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    yield from rom_export.events(AdvanceEventService(game), lambda group, n: f"maps/map{n:03d}" if group == BY_MAP else f"all/scripts{n * BLOCK:04d}")
    yield from rom_export.monster_scripts(AdvanceAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: AdvanceGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
