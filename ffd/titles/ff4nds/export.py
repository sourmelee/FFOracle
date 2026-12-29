"""Exports Final Fantasy IV for Nintendo DS to a folder: tables, texts in three languages, scripts, pictures, maps, music and sounds."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff3nds.data import JAPANESE
from ..ff3nds.export import _pictures
from ..parts import Part, write_parts
from .data import Ff4NdsGame
from .scripts import SCENES, SHARED, Ff4NdsAiService, Ff4NdsEventService


def _text(game):
    def write(path, make):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["number", "text"])
            writer.writerows([record.number, record[0][0]] for record in make())
    files = game.text_files
    for label, make in game.texts().items():
        file, language, folder = files.get(label, (JAPANESE.replace(" ", "_").lower(), "english", ""))
        name = file.rpartition("/")[2].partition(".")[0] + ("_2" if label.endswith("(a second file)") else "")
        yield f"text/{language}/{folder}{name}.csv", lambda p, m=make: write(p, m)


def _scripts(game):
    yield from rom_export.events(Ff4NdsEventService(game), lambda group, n: "global" if group == SHARED else f"battles/scene_{n:02}" if group == SCENES else game.plans.names[n])
    yield from rom_export.monster_scripts(Ff4NdsAiService(game))


PARTS = {**rom_export.parts(_text, _scripts), "pictures": Part("Pictures and menus (PNG)", True, _pictures)}


def export(game: Ff4NdsGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
