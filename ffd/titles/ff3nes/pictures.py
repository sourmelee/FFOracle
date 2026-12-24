"""Pictures of Final Fantasy III for the Famicom, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import Picture
from .data import WORLDS, Ff3Game, image

CLEAR = (1, 2, 3)                          # a colour no Famicom shows, drawn where a figure has nothing and then made clear
GREYS = [(None, 0x0F, 0x10, 0x30)] * 2
PARTY = {22: "A toad", 23: "Tiny"}


def pictures(game: Ff3Game, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": lambda _game: iter(())}[kind](game)


def _clear(picture) -> Image.Image:
    """RGBA: what was drawn in the colour of nothing is clear."""
    out = image(picture).convert("RGBA")
    out.putdata([(0, 0, 0, 0) if p[:3] == CLEAR else p for p in out.getdata()])
    return out


def _row(frames, per_row=9) -> Image.Image:
    """Pictures next to each other, standing on one line."""
    w, h = max(f.width for f in frames), max(f.height for f in frames)
    out = Image.new("RGBA", (w * min(per_row, len(frames)), h * ((len(frames) - 1) // per_row + 1)))
    for i, frame in enumerate(frames):
        out.paste(frame, (i % per_row * w, i // per_row * h + h - frame.height))
    return out


def _characters(game):
    media, tables = game.media, game.tables
    poses = list(tool("ff3_nes_media").BATTLE_POSES)
    first = {}                             # figure -> (map, bits of the person that choose its colours)
    for number in game.headers:
        for p in game.objects(number)["people"]:
            first.setdefault(p["figure"], (number, p["flags"]))
    for n in range(24):
        name = tables.name("jobs", n) if n < 22 else PARTY[n]
        yield Picture(f"party{n:02d}", name, "Party on the maps: up, down, left and its step, right and its step",
                      lambda n=n: _clear(media.figure_picture(n, media.party_colours(min(n, 22) if n != 23 else 0), (0, 1, 2, 3, 6, 7), CLEAR)), (16, 16))
    for n in range(22):
        yield Picture(f"battle{n:02d}", tables.name("jobs", n), "Party in battle: nine poses",
                      lambda n=n: _row([_clear(media.battle_figure(n, pose, 0, CLEAR)) for pose in poses]), (24, 24))
    for n in range(88):
        yield Picture(f"weapon{n:02d}", tables.name("items", n), "Weapons in battle: the weapon, then the mark of its blow",
                      lambda n=n: _clear(media.weapon_picture(n, CLEAR)), (16, 16))
    for figure in range(24, 120):
        if figure in first:
            number, flags = first[figure]
            group, own = game.split(number)
            colours = media.figure_colours(group, own)
            rows = [colours[flags >> 2 & 1], colours[flags >> 3 & 1]]
            yield Picture(f"figure{figure:03d}", f"first met in {game.area(number) or f'map {number}'}",
                          "People and things on the maps, in the colours of the first map that shows them",
                          lambda f=figure, r=rows: _clear(media.figure_picture(f, r, (0, 1, 2, 3, 6, 7) if f < 0x40 else (0, 1) if f < 0x58 else (0,), CLEAR)), (16, 16))
        else:
            yield Picture(f"figure{figure:03d}", "", "Figures that no person of a map shows (craft among them), in greys",
                          lambda f=figure: _clear(media.figure_picture(f, GREYS, (0, 1, 2, 3) if f < 0x40 else (0, 1) if f < 0x58 else (0,), CLEAR)), (16, 16))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: image(game.media.monster_picture(n)))


def _backgrounds(game):
    used = defaultdict(list)
    for number in game.headers:
        place = game.area(number)
        ground = game.fights(number)[2] & 31
        if place and place not in used[ground]:
            used[ground].append(place)
    for ground in range(24):
        names = used.get(ground, [])
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        yield Picture(f"ground{ground:02d}", label, "Grounds behind a battle", lambda g=ground: image(game.media.ground_picture(g)))


def _tilesets(game):
    """The 128 squares of a set, 16 a row, in the colours of the first map that uses it."""
    media, reader = game.media, tool("ff3_nes_media")
    used = defaultdict(list)
    for number, head in game.headers.items():
        group, own = game.split(number)
        used[head["tiles"], media.b[0xC00 + 0x100 * group + own] & 0x3F].append(number)

    def squares(number):
        group, own = game.split(number)
        head = media.header(group, own)
        return image(reader.Maps.draw(bytes(range(128)), 16, media.patterns(group, own), media.tiles(head["tiles"]), media.palette(group, own)))

    def world(number):
        whole, _tile = game.map_image(number)
        return whole
    for (tiles, look), numbers in sorted(used.items()):
        names = list(dict.fromkeys(game.area(n) for n in numbers if game.area(n)))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps without a name"
        yield Picture(f"squares{tiles}_{look:02d}", label, "Sets of squares, each with one of its sets of tiles", lambda n=numbers[0]: squares(n))
    for number, (_world, _group, name) in WORLDS.items():
        yield Picture(f"world{number - 512}", name, "Worlds, at half size", lambda n=number: world(n))
