"""Exports a Pixel Remaster to a folder: tables, text, scripts, pictures, maps. Sound is not read yet."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import Part, write_parts
from ..rom_common import write_csv
from .data import PixelGame
from .scripts import BATTLES, LOOSE, PixelAiService, PixelEventService


def _text(game):
    for label, make in game.texts().items():
        name = label.partition(":")[0].lower().replace(" ", "_")
        yield f"text/{name}.csv", lambda p, m=make: write_csv(p, m(), game.languages)


def _scripts(game):
    service = PixelEventService(game)
    name = lambda group, n: "battle_scenes" if group == BATTLES else f"no_floor_{n}" if group == LOOSE else f"{n:05d}_{game.floors[n][1]}"
    yield from rom_export.events(service, name)
    yield from rom_export.monster_scripts(PixelAiService(game))


def _maps(game):
    def objects(path):
        import json
        path.write_text(json.dumps([{"map": n, "place": game.place(n), **game.objects(n)} for n in game.map_numbers], ensure_ascii=False, indent=1), encoding="utf-8")
    yield "maps/objects.json", objects
    for number in game.map_numbers:
        yield f"maps/{number:05d}_{game.floors[number][1]}.png", lambda p, n=number: game.map_image(n)[0].save(p)


def _pictures(game):
    def save(path, make):
        try:
            make().save(path)
        except ValueError:                 # stored in a form that is not read yet
            pass
    for kind in ("characters", "monsters", "tilesets", "backgrounds"):
        for p in game.pictures(kind):
            yield f"pictures/{kind}/{p.key}.png", lambda path, make=p.make: save(path, make)


PARTS = {"tables": Part("Data tables (JSON and CSV)", True, rom_export.tables), "text": Part("Text in twelve languages (CSV)", True, _text),
         "scripts": Part("Scripts of floors, battles and monsters (text)", True, _scripts), "pictures": Part("Pictures (PNG)", True, _pictures),
         "maps": Part("Maps (PNG) and the things on them (JSON)", False, _maps)}


def export(game: PixelGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
