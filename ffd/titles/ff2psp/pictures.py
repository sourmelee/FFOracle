"""Pictures of Final Fantasy II, 20th Anniversary Edition, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

import numpy as np
from PIL import Image

from ..dawn import rows_of
from ..ff2wsc.pictures import _short
from ..ffsentinel import tool
from ..origins import pil
from ..rom_common import Picture
from ..wsc_common import WORLD
from .data import NAMES, Ff2PspGame

MEMBERS = 11
#: what the letter or digit behind the number of a face says
FACES = {"1": "a toad", "2": "in stone", "3": "a toad in stone", "4": "in blue", "5": "a toad in blue"}


def pictures(game: Ff2PspGame, kind: str) -> Iterator[Picture]:
    if not game.has_files:                 # the app without its expansion file and without the disc
        return iter(())
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _lent(game) -> str:
    return f" (borrowed from {NAMES[game.files_from]})" if game.files_from else ""


def _characters(game):
    lent, names = _lent(game), game.rom
    for who in range(MEMBERS):
        name = f"member {who}" if not game.open else names.member_name(who) if who != 9 else "Leon, a second time"
        yield Picture(f"battle{who}", name, "Party in battle: poses, as a toad, small" + lent, lambda w=who: rows_of([rows_of(game.frames("member", w + MEMBERS * k), 14) for k in range(3)], 1), (64, 64))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if p["look"] is not None and game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    looks = game.book["media"]["looks"]
    for look in game.media.looks():
        if looks[look] != "npcff":         # the one without a picture
            yield Picture(f"look{look:03d}", _short(where[look]) if where[look] else "in scenes only" if game.open else looks[look],
                          "People on the maps: every picture of the look, in the colours of the first who wears it" + lent, lambda k=look: rows_of(game.frames("look", k)))
    faces, names = game.media.faces(), game.book["media"]["faces"]
    for key, face in faces.items():
        yield Picture(f"face{key}", f"{names[int(key[:2]) - 1]}, {FACES.get(key[3:], 'in talk')}", "Faces" + lent, lambda p=face: pil(p))


def _monsters(game):
    lent = _lent(game)
    for i in range(len(game.book["media"]["monsters"])):
        group = "Monsters" if i < 128 else "Monsters of Soul of Rebirth and others" if i < 169 else "Monsters of the Arcane Labyrinth"
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i) if game.open else f"monster {i}", group + lent, lambda n=i: pil(game.media.monster_image(n)))


def _tilesets(game):
    """Maps are laid from lots of 64 tiles, shown once with the first map that has them, and from tiles that only they have."""
    first, where, lent = {}, defaultdict(list), _lent(game)
    for number in game.map_numbers[1:]:
        for slot, name in enumerate(game.media.slots(number)[0]):
            if name:
                first.setdefault(name, (number, slot))
                if game.area(number) not in where[name]:
                    where[name].append(game.area(number))
    for name, (number, slot) in sorted(first.items()):
        yield Picture(name[3:-4], _short(where[name]), "Lots of 64 tiles, in the colours that the first map gives most of them" + lent, lambda n=number, k=slot: _tiles(game, n, 64 * k, 64, 16))
    for number in game.map_numbers[1:]:
        if number in game.book["maps"]["without_own_tiles"]:
            continue
        new = any(name.startswith("map_n_") for name in game.rom.pack(number))
        yield Picture(f"own{number:03d}", game.map_label(number), ("All tiles of the maps of the Arcane Labyrinth" if new else "Tiles that only one map has") + lent, lambda n=number, k=1024 if new else 384: _tiles(game, n, 0, k, 32))
    yield Picture("world", "World", "The world, a quarter of its size" + lent, lambda: game.map_image(WORLD)[0])


def _tiles(game, number, first, count, across):
    """Tiles of a map, each in the row of colours that the map uses it with first; the others in the row that most have."""
    rows, sheet, table, _ground = game.media.map_parts(number)
    entries = np.concatenate([game._entries(layer).ravel() for layer in rows])
    entries = entries[(entries & 1023 >= first) & (entries & 1023 < first + count)]
    common = int(np.bincount(entries >> 12).argmax()) if len(entries) else 0
    kinds, at = np.unique(entries & 1023, return_index=True)
    row_of = {int(k): int(entries[i] >> 12) for k, i in zip(kinds, at)}
    usual = next(row for row in table if row)
    out = Image.new("RGBA", (16 * across, 16 * -(-count // across)))
    for k in range(count):
        dots = bytes(sheet[256 * (first + k):256 * (first + k) + 256])
        wanted = row_of.get(first + k, common)
        row = wanted < len(table) and table[wanted] or usual
        if len(dots) == 256 and any(dots):
            colours = np.zeros((256, 4), np.uint8)
            colours[:len(row)] = np.frombuffer(b"".join(row), np.uint8).reshape(-1, 4)
            out.paste(Image.fromarray(colours[np.frombuffer(dots, np.uint8).reshape(16, 16)]), (16 * (k % across), 16 * (k // across)))
    return out


def _backgrounds(game):
    where, lent = defaultdict(list), _lent(game)
    for number in game.every_map[1:] if game.open else ():
        chance, _row, ground = game.fights(number)
        if chance and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for i in range(len(game.book["media"]["grounds"])):
        yield Picture(f"ground{i:02d}", _short(where[i]) if where[i] else "the world and battles of the story" if game.open else f"ground {i}", "Battle backgrounds" + lent, lambda n=i: pil(game.media.ground_image(n)))
    media, files = tool("ff2_psp_media"), game.rom.files
    for name in game.media.drawings():     # the disc alone has them
        number = name[8:-4]
        yield Picture(name[:-4], f"{number.rstrip('s')}, small" if number.endswith("s") else number, "The gallery: drawings for the game and stills of the film" + lent, lambda n=name: pil(media.texture(files[n])))


def _effects(game):
    """Weapons as they are swung. The looks of spells are not read yet."""
    for i, name in enumerate(game.book["media"]["weapons"]):
        yield Picture(f"weapon{i:02d}", game.tables.name("weapons", i) if game.open else name.removeprefix("btl_w_"), "Weapons and shields in battle" + _lent(game), lambda n=i: rows_of(game.frames("weapon", n), 1), (64, 64))
