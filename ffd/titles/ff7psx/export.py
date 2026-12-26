"""Exports Final Fantasy VII for PlayStation to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import WORLDS, Ff7Game
from .scripts import Ff7AiService, Ff7EventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    yield from rom_export.events(Ff7EventService(game), lambda _group, n: f"world{WORLDS[n][0]}" if n in WORLDS else f"{n:03d}_{game.fields[n].name}")
    yield from rom_export.monster_scripts(Ff7AiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: Ff7Game, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
