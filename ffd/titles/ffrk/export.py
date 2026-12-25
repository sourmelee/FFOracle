"""Exports Record Keeper to a folder: tables, text, scripts, pictures, maps, songs."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import Part, write_parts
from ..rom_common import write_csv
from .data import FfrkGame
from .scripts import GROUPS, FfrkAiService, FfrkEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.replace(':', '').replace(' ', '_').lower()}.csv", lambda p, m=make: write_csv(p, m())


def _scripts(game):
    ai = FfrkAiService(game)
    for slot, _label, _empty in ai.scripts(0):
        yield f"enemy_scripts/{slot}.txt", lambda p, s=slot: p.write_text(game.program.script(s), encoding="utf-8")


def _cues(game):
    yield from rom_export.events(FfrkEventService(game), lambda group, n: f"{GROUPS[group].split()[0].lower()}/{game.menu_folders[n].replace('/', '_') if group == 3 else n}")


_SHARED = rom_export.parts(_text, _scripts)
PARTS = {"tables": _SHARED["tables"], "text": _SHARED["text"], "scripts": Part("Scripts of enemies (text)", True, _scripts), "cues": Part("What happens when in scenes, abilities and theatre (text)", False, _cues),
         "pictures": Part("Pictures: poses, bosses, shows, grounds (PNG)", False, rom_export.pictures), "maps": Part("Dungeon maps (PNG) and what moves on them (JSON)", False, rom_export.maps),
         "music": Part("Songs of the Japanese app (OGG)", True, rom_export.music), "samples": Part("Sounds of the Japanese app (OGG)", False, rom_export.samples)}


def export(game: FfrkGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
