"""Pictures of Final Fantasy III for Nintendo DS for the Gallery: the 2D files of the cartridge, its menus painted, the films of its effects and the textures
of its models. The models themselves are not drawn yet, so there is no page for monsters. No Tk."""
from __future__ import annotations

from collections import defaultdict

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import Picture
from .sandbox import HEROES
from .tables import JOBS

SCENES = {"DS/art00": "Drawing: the four heroes", "DS/hain": "Behind a scene: Hein's Castle", "DS/kurayami": "Behind a scene: darkness", "DS/tyourou": "Behind a scene: the Elder Tree",
          "DS/doga_une": "Doga and Unei", "DS/doga_une_back": "Doga and Unei: the back", "DS/eve_00": "The crystals' light", "DS/eve_01": "The crystals' rocks", "DS/eve_02": "A crystal",
          "DS/ending": "The end: the mountains"}
CUT = {"d01_03": "Altar Cave, the crystal's chamber (cut)", "d01_04": "Altar Cave B2 (cut)", "d01_05": "Altar Cave B3 (cut)"}


def _image(made) -> Image.Image:
    w, h, rgba = made
    return Image.frombytes("RGBA", (w, h), rgba)


class _Files:
    """The 2D files by the pictures they make."""

    def __init__(self, game):
        self.reader, self.files = tool("nds_2d"), game.menus.pictures

    def screen(self, name) -> Image.Image:
        f = self.files
        picture = _image(self.reader.paint_screen(f.get(name, "NSCR"), f.get(name, "NCGR"), f.get(name, "NCLR")))
        return picture.crop((0, 0, picture.width, 192)) if picture.height == 256 else picture        # the console shows 192 lines

    def tiles(self, name) -> Image.Image:
        return _image(self.reader.paint_tiles(self.files.get(name, "NCGR") or self.files.get(name, "NCBR"), self.files.get(name, "NCLR"), clear=False))

    def cell(self, name, i) -> Image.Image:
        f = self.files
        return _image(self.reader.paint_cell(f.get(name, "NCER"), i, f.get(name, "NCBR") or f.get(name, "NCGR"), f.get(name, "NCLR")))

    def whole(self, *endings):
        return [n for n, have in sorted(self.files.names.items()) if all(e in have for e in endings)]


def _characters(game):
    files = _Files(game)
    for hero, name in enumerate(HEROES, 1):
        for job, title in enumerate(JOBS):
            key = f"pc{hero}_{job + 1:02d}"
            if key in files.files.names:
                yield Picture(key, f"{name}, {title}", "The four heroes in every job", lambda k=key: files.tiles(k))


#: the order of the groups; names in ``_backgrounds``
ORDER = ("Behind", "Drawings", "Parchment", "Maps of", "Title", "Names")


def _backgrounds(game):
    return sorted(_screens(game), key=lambda p: next(i for i, start in enumerate(ORDER) if p.group.startswith(start)))


def _screens(game):
    files = _Files(game)
    for name in files.whole("NSCR", "NCGR", "NCLR"):
        short = name.rpartition("/")[2]
        if short.startswith("w_map"):
            group, title = "Parchment maps of the worlds", f"map {int(short[5:7])}"
        elif name in CUT:
            group, title = "Maps of dungeons for the upper screen: only these three, and nothing shows them", CUT[name]
        elif short.startswith(("art_", "profile")):
            group, title = "Drawings", ""
        elif short.startswith(("ope_", "end_")):
            group, title = "Names of the makers, opening and end", ""
        elif name.startswith("DS/"):
            group, title = "Behind scenes", SCENES.get(name, "")
        elif short.startswith(("menu", "mail")):
            continue
        else:
            group, title = "Title, logos and notices", ""
        yield Picture(short, title, group, lambda n=name: files.screen(n))


def _interface(game):
    files, menus = _Files(game), game.menus
    for name, (file, _node) in sorted(menus.menus.items(), key=lambda m: not menus.screens(m[0])):        # those with pictures of their own first
        shown = {1 if d else 0 for _depth, f, _x, _y, d in menus.frames(name) if f.get("width") or menus.words(f)} | ({0} if menus.screens(name) else set())
        for display in sorted(shown or {0}):
            yield Picture(f"menu_{name}{'_other' if display else ''}", f"{name}{', the other screen' if display else ''}", f"Menus: {file}", lambda n=name, d=display: _image(menus.draw(n)[d]))
    for name in files.whole("NCER"):
        have = files.files.names[name]
        if "NCLR" not in have or not ("NCBR" in have or "NCGR" in have):
            continue
        for i, cell in enumerate(files.files.get(name, "NCER").cells):
            if cell:
                yield Picture(f"{name.replace('/', '_')}_{i:02d}", "", f"Signs and windows: {name}", lambda n=name, i=i: files.cell(n, i))


def _title(names, number) -> str:
    """Whose effect a file is: the spells and things that start it, by name."""
    who = list(dict.fromkeys(names.get(number, [])))
    return f"{number}: {', '.join(who[:3])}{f' and {len(who) - 3} more' if len(who) > 3 else ''}" if who else f"{number}"


def effect_pictures(game, reader, image):
    """The film of every part that throws pictures, cell beside cell, under the spell that starts it and the makers' name."""
    effects, names, first = game.effects, defaultdict(list), {}
    for thing, (number, _part) in game.effect_of.items():
        names[number].append(game.thing_name(thing))
        first[number] = min(thing, first.get(number, thing))
    for number in sorted(effects.by_number, key=lambda n: (first.get(n, 9999), n)):          # those of spells and things first, by their numbers
        for i, p in effects.members(number).items():
            if p.looks:
                yield Picture(f"effect{number:03d}_{i:02d}", ", ".join(filter(None, (_title(names, number).partition(": ")[2], effects.name(number, i)))), f"Effect {_title(names, number)}", lambda p=p: image(reader.cells(p)))


def _effects(game):
    return effect_pictures(game, tool("ff3_nds_effects"), _image)


def largest_film(game, number):
    """(page, key) of the part of an effect with the most to see, or ``None``."""
    effects = game.effects
    films = [(len(p.looks.cells) * p.looks.cell[0] * p.looks.cell[1], i) for i, p in effects.members(number).items() if p.looks] if number in effects.by_number else []
    return ("effects", f"effect{number:03d}_{max(films)[1]:02d}") if films else None


#: folders and first letters of the files that hold textures
TEXTURES = (("OBJ/MONSTER/", "Skins of monsters"), ("MAP/BATTLE/", "Grounds of battle"), ("MAP/FIELD/", "Worlds"), ("MAP/DUNGEON/", "Dungeons"), ("MAP/TOWN/", "Towns"), ("MAP/SHOP/", "Shops"),
            ("j", "Faces of the four heroes"), ("n", "Faces of people"), ("o", "Objects"))


def _textures(game):
    """The textures of the models, each once: what is glued on them, flat."""
    reader, rom, seen, monsters = tool("nds_textures"), game.reader.rom, set(), defaultdict(list)
    names = game.reader.monster_names()
    for r in game.reader.table("monster_parameter"):
        own = f"OBJ/MONSTER/f{r['model']:03d}_{r['number']:03d}.ntxp.lz"
        monsters[own if own in rom.ids else f"OBJ/MONSTER/f{r['model']:03d}.ntxp.lz"].append(names.get(r["number"], ""))

    def paint(file, name):
        return next(t for t in _blocks(game, reader, file) if any(x[0] == name for x in t.textures)).paint(name)
    for start, group in TEXTURES:
        for file in sorted(rom.ids):
            if not file.startswith(start) or "/" in file and "/" not in start:
                continue
            for block in _blocks(game, reader, file):
                for name, *_rest in block.textures:
                    short = file.rpartition("/")[2].split(".")[0]
                    key = f"{short}__{name}"
                    if key in seen:
                        continue
                    seen.add(key)
                    who = list(dict.fromkeys(filter(None, monsters.get(file, ()))))
                    place = " ".join((game.plans.reader.place(short)[0] or "").split()) if start in ("MAP/DUNGEON/", "MAP/TOWN/") else ""
                    yield Picture(key, ", ".join(who) or place, group, lambda f=file, n=name: _image(paint(f, n)))


def _blocks(game, reader, file):
    d = game.reader.rom.file(file)
    return reader.blocks(tool("nds").lz10(d)[0] if file.endswith(".lz") and d else d)


KINDS = {"characters": _characters, "monsters": lambda _g: (), "tilesets": _textures, "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}


def pictures(game, kind: str):
    return KINDS[kind](game)
