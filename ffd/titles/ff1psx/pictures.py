"""Pictures of Final Fantasy for PlayStation, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..ffsentinel import tool
from ..origins import pil
from ..rom_common import Picture
from ..wsc_common import WORLD, side
from .data import Ff1PsxGame

POSES = 11


def pictures(game: Ff1PsxGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _few(names) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def _characters(game):
    media, tables = game.media, game.tables
    for c in range(12):
        yield Picture(f"battle{c:02d}", tables.name("classes", c), "Party in battle: 11 poses", lambda c=c: side([pil(media.member(c, pose)) for pose in range(POSES)]), (24, 24))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look in sorted(media.looks()):
        if look < game.book["pictures"]["people"]["count"] and media.look(look)[0]:
            yield Picture(f"look{look:02X}", _few(where[look]) or "in scenes only", "People on the maps: each way and step the look has", lambda k=look: _person(media, k), (16, 24))


def _person(media, look):
    ways = media.look(look)[0]
    return side([pil(media.figure(look, way, step)) for way in range(len(ways)) for step in range(len(ways[way]))])


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: pil(game.media.monster(n)))


def _tilesets(game):
    """Every map brings its own squares: the picture of the lower and of the upper ones, for the lit side of a map with rooms and for the other."""
    drawn, reader = tool("ff1_psx_media").drawn, tool("tim").Tim
    for number in game.map_numbers:
        pieces = game.media.block(game.book["maps"]["file"], number)
        for k, what in ((1, "lower"), (2, "upper"), (3, "lower, rooms closed"), (4, "upper, rooms closed")) if number != WORLD else ((1, "lower"), (3, "upper"), (4, "upper, more")):
            if k < len(pieces) and pieces[k]:
                yield Picture(f"map{number:03d}_{k}", game.place(number), f"Squares of the maps: {what}", lambda b=pieces[k]: pil(drawn(reader(b))))
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _backgrounds(game):
    grounds, picture = defaultdict(list), game.rom.at(game.book["encounters"]["grounds_of_maps"])
    for number in game.every_map[1:]:
        if game.rate(number) and game.area(number) not in grounds[game.rom.b[picture + number]]:
            grounds[game.rom.b[picture + number]].append(game.area(number))
    for kind in range(1, 13):
        grounds[game.tables._ground(kind)[0]].insert(0, f"World, ground {kind}")
    for i in range(game.book["blocks"]["FF1/BG.PAK"][0]):
        yield Picture(f"ground{i:02d}", _few(grounds.get(i, ["battles of the story"])), "Battle backgrounds", lambda n=i: pil(game.media.ground(n)))
    for i in range(game.book["blocks"]["FF1/ART_DAT.PAK"][0]):
        yield Picture(f"drawing{i:02d}", f"Drawing {i + 1}", "What the disc adds: drawings", lambda n=i: pil(game.media.drawing(n)))
    for i in range(game.book["blocks"]["FF1/IMAGE.DAT"][0]):
        yield Picture(f"photo{i:02d}", f"Picture {i + 1}", "What the disc adds: pictures from the films", lambda n=i: pil(game.media.photo(n)))


def _effects(_game):
    """The looks of spells and strokes are not read yet."""
    return iter(())
