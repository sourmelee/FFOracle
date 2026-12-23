"""Pictures of Final Fantasy VI (SNES, PlayStation, Advance), for the gallery pages and the export."""
from __future__ import annotations

from typing import Iterator

from PIL import Image

from ..ffsentinel import picture_names, tool
from ..rom_common import Picture, picture
from .data import AdvanceGame, RomGame

KINDS = ("characters", "monsters", "tilesets", "backgrounds", "effects")
ADDED_ESPERS = {416: 29, 417: 28, 418: 30}  # Advance: Diabolos, Cactuar, Gilgamesh; whom 419 shows is not known
BONUS = 0x4C000                            # bytes from one gallery picture to the next
LAYERS = (("sprite", 0), ("layer_1", 1), ("layer_3", 2))


def pictures(game: RomGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds,
            "effects": _effects}[kind](game)


def _characters(game):
    rom, names, seen = game.rom, game.rom.names("characters"), picture_names("ff6")
    faces = seen["advance_portraits" if isinstance(game, AdvanceGame) else "portraits"]
    for i in range(165):
        yield Picture(f"sprite{i:03d}", names[i] if i < 14 else seen["field_sprites"].get(str(i), ""), "Party and people: poses" if i < 22 else "People and objects",
                      lambda n=i: picture(*rom.sprite(n)), (16, 24) if rom.sprite_span(i)[1] // 32 in rom.POSES_OF else None)
    for i in range(rom.PORTRAITS):
        yield Picture(f"portrait{i:02d}", names[i] if i < 14 else faces.get(str(i), ""), "Portraits", lambda n=i: picture(*rom.portrait(n)))
    for i in range(8):
        yield Picture(f"window{i}", f"Window {i + 1}", "Window patterns", lambda n=i: picture(*rom.window(n), clear=None))


def figure_name(espers, i, advance) -> str:
    """Battle pictures behind the monsters: the 27 Espers in the order of their table (all looked at), then figures of scenes."""
    if 384 <= i < 384 + 27:
        return espers[i - 384]
    if advance and i in ADDED_ESPERS:
        return espers[ADDED_ESPERS[i]]
    if advance and i == 415:
        return "Leviathan"
    return picture_names("ff6")["battle_figures"].get(str(i), "Record without a name" if i < 384 else "")


def _monsters(game):
    names, espers = game.rom.names("monsters"), game.rom.names("espers")
    for i in range(game.rom.PICTURES):         # the Advance puts its new Espers and monsters behind the scene figures
        added = i - 36 if i >= 420 else -1
        name = (names[i] if i < 384 else names[added] if added > 0 else "") or figure_name(espers, i, isinstance(game, AdvanceGame))
        yield Picture(f"monster{i:03d}", name, "Monsters" if i < 384 or added > 0 else "Espers and scene figures",
                      lambda n=i: picture(*game.rom.monster_image(n)))


def _backgrounds(game):
    def make(i, part):
        canvases, palette = game.rom.background(i)
        return picture(canvases[part], palette, clear=None if part == 0 else 16)

    for i in range(56):
        row = game.rom.cut(game.rom.at(0x270000) + 6 * i, 6)
        for part in range(2 if row[4] not in (0xFF, row[3]) else 1):
            yield Picture(f"background{i:02d}" + ("b" if part else ""), picture_names("ff6")["backgrounds"][i] + (", second part" if part else ""), "Battle backgrounds", lambda n=i, k=part: make(n, k))
    if game.key == "ff6-psx":
        yield from _bonus(game.rom.disc)


def _bonus(disc):
    """The picture gallery of the disc's bonus menu: 118 pictures of 640 x 480, read one at a time."""
    def make(sector):
        tim = tool("tim").Tim(disc.c.read(sector, BONUS))
        image = Image.frombytes("P", (tim.width, tim.height), tim.data)
        image.putpalette([v for colour in tim.colours[0] for v in tim.rgba(colour)[:3]])
        return image.convert("RGBA")

    for k in range(1, 6):
        sector, size = disc.files[f"OMAKEDIR/GALLERY{k}.BIN"]
        for i in range(size // BONUS):
            yield Picture(f"gallery{k}_{i:02d}", f"Gallery {k}, picture {i + 1}", "Bonus menu of the disc: picture gallery", lambda s=sector + i * BONUS // 2048: make(s))


def _tilesets(game):
    """The 256 tiles of a layer for each combination of tileset, graphics and palette in use."""
    seen = {}
    for number in range(game.worlds, len(game.map_numbers)):
        head = game.header(number)
        for layer in (0, 1):
            if head["tilemaps"][layer]:
                key = head["tilesets"][layer], tuple(head["graphics"]), head["palette"], head["tile_animation"]
                seen.setdefault(key, (layer, []))[1].append(number)
    for (tileset, graphics, palette, moving), (layer, numbers) in sorted(seen.items()):
        names = list(dict.fromkeys(filter(None, map(game.place, numbers))))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps without a name"
        yield Picture(f"tileset{tileset:02d}_{'-'.join(map(str, graphics))}_{palette:02d}_{moving:02d}", label, f"Tileset {tileset:02d}",
                      lambda n=numbers[0], k=layer: picture(*game.rom.tileset_image(n, k)))


def _item_attacks(game) -> dict:
    """Attack record -> the item that is used or thrown with it (C1/BC18: items from 0xE0 on, u16 offsets at D1/0000)."""
    rom, items, out = game.rom, game.rom.names("items"), {}
    if not isinstance(game, AdvanceGame):
        for k in range(32):
            at = rom.u(rom.at(0x110000) + 2 * k)
            if at != 0xFFFF and at % 14 == 0 and 0xE0 + k < len(items):
                out[at // 14] = f"{items[0xE0 + k]} (item)"
    return out


def _effects(game):
    """One picture an attack: the frames of its sprites, of layer 1 and of layer 3 below each other."""
    rom, names = game.rom, game.rom.names("magic")

    def make(rows):
        strips = [picture(rom.effect(n), rom.effect_palette(p), clear=8) for n, p in rows]
        out = Image.new("RGBA", (max(s.width for s in strips), sum(s.height for s in strips)))
        y = 0
        for strip in strips:
            out.paste(strip, (0, y))
            y += strip.height
        return out

    used = _item_attacks(game)
    summons = game.rom.names("espers") if isinstance(game, AdvanceGame) else []       # the Advance lists them behind the attacks
    for i in range(rom.ATTACKS):
        a = rom.attack_animation(i)
        rows = [(a[key] & 0x7FFF, a["palettes"][k]) for key, k in LAYERS if a[key] != 0xFFFF and a[key] & 0x7FFF < rom.effects()]
        rows = [r for r in rows if rom.u(rom.at(0x14D000) + 6 * r[0]) & 63]
        if rows:
            esper = i - 406 if summons else -1
            name = (names[i].strip() if i < len(names) else summons[esper] if 0 <= esper < len(summons) else "") or used.get(i, "")
            group = "Attacks: frames in order" if i < 256 else "Summons" if esper >= 0 else "Items and special attacks"
            yield Picture(f"attack{i:03d}", name, group,
                          lambda r=rows: make(r))
