"""Pictures of Final Fantasy II for the Famicom, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import Picture
from .data import WORLD, Ff2Game, image

WAYS = ("right", "left", "down", "up")


def pictures(game: Ff2Game, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _rgba(rows) -> Image.Image:
    """An RGBA picture of rows of colours of the console; ``None`` is clear."""
    table = tool("ff2_nes_media").COLOURS
    out = Image.new("RGBA", (len(rows[0]), len(rows)))
    out.putdata([(0, 0, 0, 0) if c is None else (*table[3 * (c & 0x3F):3 * (c & 0x3F) + 3], 255) for row in rows for c in row])
    return out


def _side(frames, gap=0) -> Image.Image:
    """Pictures next to each other, each in the middle of a field of the largest size, standing on one line."""
    w, h = max(f.width for f in frames) + gap, max(f.height for f in frames)
    out = Image.new("RGBA", (w * len(frames), h))
    for i, frame in enumerate(frames):
        out.paste(frame, (i * w + (w - frame.width) // 2, h - frame.height))
    return out


def _tiles(data, row, across=8) -> Image.Image:
    """Tiles of 16 bytes as they lie in the cartridge, ``across`` a row."""
    count = len(data) // 16
    out = [[None] * (8 * across) for _ in range(8 * ((count + across - 1) // across))]
    for t in range(count):
        q = data[16 * t:16 * t + 16]
        for y in range(8):
            for x in range(8):
                c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                if c:
                    out[8 * (t // across) + y][8 * (t % across) + x] = row[c]
    return _rgba(out)


def _characters(game):
    media, battle, tables = game.media, game.battle, game.tables
    poses = [name.split(":")[0] for name in battle.POSE_NAMES]
    for who in range(9):
        name = tables.row("party", who).name
        name = f"{('First', 'Second', 'Third')[who]} member" if who < 3 else name[:1].upper() + name[1:]
        colours = lambda w=who: battle.row(0x7F if (battle.b[battle.BRIGHT] | battle.b[battle.BRIGHT + 1] << 8) >> w & 1 else 0x7E)
        yield Picture(f"battle{who}", name, "Party in battle: " + ", ".join(poses), lambda w=who: _side([_rgba(battle.member(w, pose)[2]) for pose in range(1, 9)]), (24, 24))
        yield Picture(f"tiles{who}", name, "Party in battle: its 32 tiles as they lie in the cartridge", lambda w=who, c=colours: _tiles(battle.b[battle.FIGURES + 0x200 * w:battle.FIGURES + 0x200 * (w + 1)], c()))
    for i in range(10, game.rom.count("weapons")):
        yield Picture(f"weapon{i:02d}", tables.name("weapons", i), "Weapons in battle, in their own colours", lambda n=i: _rgba(battle.stroke(n)[2]), (16, 16))
    first, who = {}, defaultdict(list)
    for number in range(256):
        for p in game.objects(number)["people"]:
            look = media.look(p["who"])
            first.setdefault(look, (number, p["who"]))
            place = game.area(number)
            if place and place not in who[look]:
                who[look].append(place)
    for look, (number, kind) in sorted(first.items()):
        if look == 19:                                      # no dot in it: the persons that only mark a place for a scene
            continue
        label = ", ".join(who[look][:3]) + (f" and {len(who[look]) - 3} more" if len(who[look]) > 3 else "")
        steps = [(way, frame) for way in range(4) for frame in (0, 1)] if look < 0x20 else [(2, 0)]
        group = "People on the maps: right, left, down, up, two steps each, in the colours of the first map that shows them" if look < 0x20 else "Things on the maps"
        yield Picture(f"look{look:02d}", label, group, lambda m=number, k=kind, s=steps: _side([_rgba(media.figure(m, k, way, frame)) for way, frame in s]), (16, 16))


def _monsters(game):
    where = game.battle.of_monster()
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: _rgba(game.battle.picture(*where[n])[2]))


def _backgrounds(game):
    used = defaultdict(list)
    for number in range(256):
        chance, _row, ground = game.fights(number)
        place = game.area(number)
        if chance and place and place not in used[ground]:
            used[ground].append(place)
    for ground in range(16):
        names = used.get(ground, [])
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        yield Picture(f"ground{ground:02d}", label, "Grounds behind a battle", lambda g=ground: _rgba(game.battle.ground(g)[2]))


def _effects(game):
    for i in range(game.rom.count("spells")):
        row = game.rom.row("spells", i)
        if row["look"] < game.battle.LOOK_COUNT and game.battle.look(row["look"], row["colours"]) is not None:
            yield Picture(f"look{i:02d}", game.tables.name("spells", i), "Tiles of what is shown for a spell or act, in its colours (how they move is not read)",
                          lambda r=row: _rgba(game.battle.look(r["look"], r["colours"])[2]))


def _squares(square, count=128, across=16) -> Image.Image:
    out = Image.new("RGB", (16 * across, 16 * ((count + across - 1) // across)))
    for v in range(count):
        out.paste(square(v), (v % across * 16, v // across * 16))
    return out


def _tilesets(game):
    """The 128 squares of a set, 16 a row, in the colours of the first map that uses it."""
    media, table = game.media, tool("ff2_nes_media").COLOURS
    used = defaultdict(list)
    for number in range(256):
        used[media.choice(number), media.kind(number) >> 5].append(number)

    def squares(number):
        tiles, _blocks, colours, _does = media.lists(number)
        patterns, palette = media.patterns(number), media.palette(number)

        def square(v):
            rgb, row = bytearray(768), palette[colours[v] & 3]
            for k in range(4):
                q = patterns[16 * tiles[k][v]:16 * tiles[k][v] + 16]
                for y in range(8):
                    for x in range(8):
                        c = row[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1] & 0x3F
                        at = 3 * (16 * (8 * (k >> 1) + y) + 8 * (k & 1) + x)
                        rgb[at:at + 3] = table[3 * c:3 * c + 3]
            return Image.frombytes("RGB", (16, 16), bytes(rgb))
        return _squares(square)
    for (choice, kind), numbers in sorted(used.items()):
        names = list(dict.fromkeys(game.area(n) for n in numbers if game.area(n)))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps that no way leads to"
        yield Picture(f"squares{choice:02x}_{kind}", label, "Sets of 128 squares", lambda n=numbers[0]: squares(n))
    yield Picture("squares_world", "World", "Sets of 128 squares", lambda: _squares(lambda v: Image.frombytes("RGB", (16, 16), b"".join(game.ground.square(v)))))
    yield Picture("world", "World", "The world, at half size", lambda: game.map_image(WORLD)[0])
