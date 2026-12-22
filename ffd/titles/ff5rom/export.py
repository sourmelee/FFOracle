"""Exports a console edition of Final Fantasy V to a folder: tables, text, scripts, pictures, maps, music."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import RomGame
from .scripts import BLOCK, RomAiService, RomEventService

NAMES = ("places", "items", "monsters", "spells", "jobs", "commands", "passives", "actions")


def names(game: RomGame, kind: str) -> list:
    """Every name of a kind; empty when the edition keeps none."""
    try:
        return game.rom.names(kind)
    except KeyError:
        return []


def _text(game):
    yield "text/dialogue.csv", lambda p: write_csv(p, map(game.dialogue, range(game.dialogues)))
    for kind in NAMES:
        if names(game, kind):
            yield f"text/{kind}.csv", lambda p, k=kind: write_csv(p, names(game, k))


def _scripts(game):
    yield from rom_export.events(RomEventService(game), lambda group, n: f"maps/map{n:03d}" if group == 0 else f"all/events{n * BLOCK:04d}")
    yield from rom_export.monster_scripts(RomAiService(game))


PARTS = rom_export.parts(_text, _scripts)


def export(game: RomGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
