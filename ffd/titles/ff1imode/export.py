"""Exports Final Fantasy for i-mode phones to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff1wsc.export import _text
from ..parts import write_parts
from .data import Ff1ImodeGame
from .scripts import Ff1ImodeAiService, Ff1ImodeEventService


def _scripts(game):
    service = Ff1ImodeEventService(game)
    yield from rom_export.events(service, lambda group, n: f"maps/map{n:03d}" if group == service.BY_MAP else f"common/from{service._numbers(group, n)[0]}")
    yield from rom_export.monster_scripts(Ff1ImodeAiService(game))


PARTS = rom_export.parts(_text, _scripts, saved=True)


def export(game: Ff1ImodeGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
