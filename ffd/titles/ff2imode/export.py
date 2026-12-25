"""Exports Final Fantasy II for i-mode phones to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff1wsc.export import _text
from ..parts import write_parts
from .data import Ff2ImodeGame
from .scripts import Ff2ImodeAiService, Ff2ImodeEventService


def _scripts(game):
    service = Ff2ImodeEventService(game)
    yield from rom_export.events(service, lambda group, n: f"maps/map{n:03d}" if group == service.BY_MAP else f"common/from{service._numbers(group, n)[0]}")
    yield from rom_export.monster_scripts(Ff2ImodeAiService(game))


PARTS = rom_export.parts(_text, _scripts, saved=True)


def export(game: Ff2ImodeGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
