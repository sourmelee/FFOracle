"""Exports Final Fantasy IV for the WonderSwan Color to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import WscGame
from .scripts import WscAiService, WscEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    yield from rom_export.events(WscEventService(game), lambda _group, n: f"maps/map{n:03d}")
    yield from rom_export.monster_scripts(WscAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: WscGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
