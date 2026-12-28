"""Exports Final Fantasy III for PSP to a folder: tables, texts in three languages, scripts, pictures, plans of the maps, songs and sounds."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..ff3nds.export import _pictures, _scripts
from ..parts import Part, write_parts
from .data import Ff3PspGame


def _text(game):
    def write(path, make):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["number", "text"])
            writer.writerows([record.number, record[0][0]] for record in make())
    for label, make in game.texts().items():
        name, _comma, language = label.partition(":")[0].partition(", ")
        yield f"text/{language.lower() or 'english'}/{name}.csv", lambda p, m=make: write(p, m)


PARTS = {**rom_export.parts(_text, _scripts), "pictures": Part("Pictures and menus (PNG)", True, _pictures)}


def export(game: Ff3PspGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
