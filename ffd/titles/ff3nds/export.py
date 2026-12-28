"""Exports Final Fantasy III for Nintendo DS to a folder: tables, texts, scripts, pictures, plans of the maps, music and sounds."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import Part, write_parts
from .data import PERMANENT, Ff3NdsGame
from .scripts import SHARED, Ff3NdsAiService, Ff3NdsEventService


def _text(game):
    def write(path, make):
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["number", "text"])
            writer.writerows([record.number, record[0][0]] for record in make())
    for label, make in game.texts().items():
        name = label.partition(":")[0].removesuffix(".msd").replace(" ", "_").lower()
        yield f"text/{'' if label.partition(':')[0] in PERMANENT or label not in game.reader.message_files() else 'maps/'}{name}.csv", lambda p, m=make: write(p, m)


def _scripts(game):
    yield from rom_export.events(Ff3NdsEventService(game), lambda group, n: "global" if group == SHARED else game.plans.names[n])
    yield from rom_export.monster_scripts(Ff3NdsAiService(game))


def _pictures(game):
    for kind in ("characters", "tilesets", "backgrounds", "effects", "interface"):
        for p in game.pictures(kind):
            yield f"pictures/{kind}/{p.key}.png", lambda path, make=p.make: make().save(path)


PARTS = {**rom_export.parts(_text, _scripts), "pictures": Part("Pictures and menus (PNG)", True, _pictures)}


def export(game: Ff3NdsGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
