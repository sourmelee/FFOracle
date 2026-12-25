"""Pictures of Final Fantasy II for i-mode phones, for the gallery pages and the export. Every file is laid from GIF pictures; its frames are shown in one row."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..imode import in_rows, short
from ..rom_common import Picture
from ..wsc_common import WORLD, side
from .data import Ff2ImodeGame

#: the first ten figures are the party, the next those one travels with
PARTY, TRAVEL = 9, {10: "the canoe", 11: "the snowcraft", 12: "the ship", 13: "the chocobo", 14: "the airship"}


def pictures(game: Ff2ImodeGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}[kind](game)


def _characters(game):
    where, colours = defaultdict(list), defaultdict(set)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            colours[p["look"]].add(p["colours"])
            if game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look, file in enumerate(game.g.pictures("figures")):
        if file is None:
            continue
        if look < PARTY:
            yield Picture(f"battle{look}", game.tables.row("party", look).name, "Party: on the maps and in battle", lambda n=look: in_rows(game.frames("figures", n)), (32, 32))
            continue
        for c in sorted(colours[look]) or [0]:
            yield Picture(f"look{look:02d}_{c}", short(where[look]) or TRAVEL.get(look, "no map has it"), "People on the maps and what one travels with, in every table of colours that a map gives them", lambda n=look, k=c: side(game.frames("figures", n, k)), (16, 20))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        r = game.g.row("monsters", i)
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=r["picture"], k=r["colours"]: game.frames("monsters", n, k)[0])


def _tilesets(game):
    used = defaultdict(list)
    for number in game.every_map:
        n = game.g.row("maps", number)["squares"]
        if game.area(number) not in used[n]:
            used[n].append(game.area(number))
    for n in range(game.g.count("tile_sets")):
        r = game.g.row("tile_sets", n)
        yield Picture(f"set{n:02d}", short(used[n]) or "no map has it", "Sets of squares, 16 by 16 dots each", lambda s=r: game.frames("tiles", s["sheet"], None, (s["frame"],))[0])
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _backgrounds(game):
    where = defaultdict(list)
    for number in game.every_map[1:]:
        chance, _row, ground = game.fights(number)
        if chance and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for n in range(game.g.count("grounds")):
        r = game.g.row("grounds", n)
        yield Picture(f"ground{n:02d}", short(where[n]) or "the world and battles of the story", "Battle backgrounds", lambda s=r: game.frames("grounds", s["sheet"], None, (s["frame"],))[0])


def _effects(game):
    names = {0: "weapons as they are swung", 1: "where a blow lands", 2: "one who casts"}
    users = defaultdict(list)
    for i in range(game.rom.count("spells")):
        n = game.g.row("spells", i + 1)["show"]
        if game.tables.name("spells", i) not in users[n]:
            users[n].append(game.tables.name("spells", i))
    for i, file in enumerate(game.g.pictures("shows")):
        if file:
            yield Picture(f"show{i:02d}", names.get(i) or short(users[i]) or "nothing names it", "Weapons and spells: their frames, not the show itself", lambda n=i: in_rows(game.frames("shows", n)))


def _interface(game):
    for i, (file, name) in enumerate(zip(game.g.pictures("signs"), ("Signs of the maps and menus", "The title", "Faces"))):
        if file:
            yield Picture(f"signs{i:02d}", name, "Signs, the title and faces", lambda n=i: in_rows(game.frames("signs", n), 640))
