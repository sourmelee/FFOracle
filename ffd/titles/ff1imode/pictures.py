"""Pictures of Final Fantasy for i-mode phones, for the gallery pages and the export. Every file is laid from GIF pictures; its frames are shown in one row."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..imode import in_rows, short
from ..rom_common import Picture
from ..wsc_common import WORLD, side
from .data import Ff1ImodeGame

#: the files of the lot of signs
SIGNS = ("Signs, numbers and moods", "Wares, and those who wear them", "The title", "The view from the hill")


def pictures(game: Ff1ImodeGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}[kind](game)


def _characters(game):
    for c, file in enumerate(game.g.pictures("common_pc")):
        if file:
            name = game.tables.name("classes", c) if c < 12 else f"file {c}"
            yield Picture(f"battle{c:02d}", name, "Party: on the maps and in battle", lambda n=c: side(game.frames("common_pc", n)), (32, 32))
    where, colours = defaultdict(list), defaultdict(set)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            colours[p["look"]].add(p["colours"])
            if game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look, file in enumerate(game.g.pictures("common_npc")):
        if file:
            for c in sorted(colours[look]) or [0]:
                yield Picture(f"look{look:02d}_{c}", short(where[look]) if where[look] else "no map has it", "People on the maps, in every table of colours that a map gives them", lambda n=look, k=c: side(game.frames("common_npc", n, k)), (16, 20))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        r = game.g.row("monsters", i)
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=r["picture"], k=r["colours"]: game.frames("battle_monster", n, k)[0])


def _tilesets(game):
    used = defaultdict(list)
    for number in game.every_map:
        kind, colours, rooms, *_ = game.g.map(number).head
        for k in (colours, rooms) if kind > 1 else (colours,):
            if game.area(number) not in used[kind, k]:
                used[kind, k].append(game.area(number))
    for (kind, k), names in sorted(used.items()):
        yield Picture(f"set{kind}_{k}", short(names), "Sets of squares, 16 by 16 dots each, in every table of colours that a map uses", lambda n=kind, c=k: game.frames("map_chip", n, c, (0,))[0])
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _backgrounds(game):
    where = defaultdict(list)
    for number in game.every_map[1:]:
        if game.row_of(number) is not None and game.area(number) not in where[game.g.map(number).head[3]]:
            where[game.g.map(number).head[3]].append(game.area(number))
    for i, file in enumerate(game.g.pictures("battle_bg")):
        if file:
            yield Picture(f"ground{i:02d}", short(where[i]) if where[i] else "the world and battles of the story", "Battle backgrounds", lambda n=i: game.frames("battle_bg", n, None, (0,))[0])


def _effects(game):
    for lot, group, name in (("battle_effect_weapon", "Strokes of weapons: their frames, not the show itself", "stroke"), ("battle_effect_magic", "Spells and acts: their frames, not the show itself", "effect")):
        users = defaultdict(list)
        for table, first in (("spells", 1),) if name == "effect" else (("weapons", 1),):
            for i in range(first, game.g.count(table)):
                r = game.g.row(table, i)
                n = r["look"]
                words = (game.act(i) if i < 65 else "") if name == "effect" else game.tables.name("weapons", i - 1)
                if words and words not in users[n]:
                    users[n].append(words)
        for i, file in enumerate(game.g.pictures(lot)):
            if file:
                yield Picture(f"{name}{i:02d}", short(users[i]) or "nothing names it", group, lambda n=i, at=lot: in_rows(game.frames(at, n)))


def _interface(game):
    for i, file in enumerate(game.g.pictures("common_ian")):
        if file:
            yield Picture(f"signs{i:02d}", SIGNS[i] if i < len(SIGNS) else f"file {i}", "Signs and the title", lambda n=i: in_rows(game.frames("common_ian", n), 640))

