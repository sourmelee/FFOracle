"""Pictures of Final Fantasy IV for Nintendo DS for the Gallery: the 2D files of the cartridge, the drawn maps, the menus painted, the films of its effects and the
textures of its models. The models themselves are not drawn yet, so there is no page for monsters. No Tk."""
from __future__ import annotations

from collections import defaultdict

from PIL import Image

from ..ff3nds.pictures import _image, effect_pictures
from ..ffsentinel import tool
from ..rom_common import Picture

ENGLISH = "N"                               # the folder of the pictures with English words
LANGUAGE = {"N/": "", "F/": "French", "S/": "Spanish"}
#: folders and first letters of the files that hold textures
TEXTURES = (("OBJ/MONSTER/", "Skins of monsters"), ("OBJ/", "People and objects"), ("FACE/", "Faces"), ("STAGEMNG_T/", "Towns"), ("STAGEMNG_D/", "Dungeons"), ("STAGEMNG_f", "Worlds"), ("MAP/", "Grounds of battle and scenes"), ("EFFECT/", "Effects"), ("", "Other models"))
#: first letters of 2D files -> group of the page Backgrounds
GROUPS = (("battle_bg", "Under the touch screen in battle"), ("mini_bg", "Whyt's small games"), ("mini", "Whyt's small games"), ("paint", "Whyt's face, painted by the player"), ("conte", "Drawings of scenes"), ("e19", "Drawings of scenes"),
          ("e26", "The makers' names, at the end"), ("np", "Names of the members, when they appear"), ("the_end", "Drawings of scenes"), ("title", "Title, logos and notices"), ("se_logo", "Title, logos and notices"),
          ("mt_logo", "Title, logos and notices"), ("ai_logo", "Title, logos and notices"), ("cr_logo", "Title, logos and notices"), ("battle", "Battle"))


def _language(name) -> str:
    return next((said for start, said in LANGUAGE.items() if name.startswith(start)), "")


class _Files:
    def __init__(self, game):
        self.reader, self.files = tool("nds_2d"), game.files_2d

    def colours(self, name):
        """A file's own colours, or those of the first neighbour that has some."""
        own = self.files.get(name, "NCLR")
        if own is not None:
            return own
        folder = name.rpartition("/")[0]
        return next((self.files.get(n, "NCLR") for n in sorted(self.files.names) if n.rpartition("/")[0] == folder and "NCLR" in self.files.names[n]), None)

    def tiles(self, name):
        return self.files.get(name, "NCBR") or self.files.get(name, "NCGR")

    def screen(self, name) -> Image.Image:
        picture = _image(self.reader.paint_screen(self.files.get(name, "NSCR"), self.tiles(name), self.colours(name)))
        return picture.crop((0, 0, picture.width, 192)) if picture.height == 256 else picture

    def cell(self, name, i) -> Image.Image:
        return _image(self.reader.paint_cell(self.files.get(name, "NCER"), i, self.tiles(name), self.colours(name)))

    def shown(self, *endings):
        """The files that have all of these, English words only once in three languages, no drawn maps."""
        for name, have in sorted(self.files.names.items()):
            if all(e in have for e in endings) and ("NCBR" in have or "NCGR" in have) and not name.startswith("NAVIMAP/") and not _language(name) and self.colours(name) is not None:
                yield name


def _group(short):
    return next((group for start, group in GROUPS if short.startswith(start)), "Windows and signs")


def _characters(game):
    files, names = _Files(game), game.reader.schema["characters"]
    order = (0, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13)
    for name in files.files.names:
        short = name.rpartition("/")[2]
        if name.startswith(f"{ENGLISH}/") and short.startswith("np") and short[2:].isdigit() and "NCER" in files.files.names[name]:
            for i, cell in enumerate(files.files.get(name, "NCER").cells):
                if cell:
                    who = int(short[2:])
                    yield Picture(f"{short}_{i:02d}", names[order[who]] if who < len(order) else "", "Names, as they are written when somebody appears", lambda n=name, i=i: files.cell(n, i))


def _backgrounds(game):
    plans = game.plans
    for number, name in plans.names.items():
        if plans._drawing(number):
            yield Picture(f"map_{name}", plans.place(number).partition("  ")[2], "Maps of the touch screen", lambda n=plans._drawing(number): _drawn(game, n))
    files = _Files(game)
    found = [(_group(name.rpartition("/")[2]), name) for name in files.shown("NSCR")]
    for group, name in sorted(found, key=lambda x: (x[0] == "Windows and signs", x)):
        short = name.rpartition("/")[2]
        yield Picture(name.replace("/", "_"), short, group, lambda n=name: files.screen(n))


def _drawn(game, name):
    wide, high, dots = game.drawn.paint(name, marks=False)
    return Image.frombytes("RGBA", (wide, high), bytes(dots)).crop((0, 0, 256, 192))


def _interface(game):
    menus, files = game.menus, _Files(game)
    for name, (file, _node) in sorted(menus.menus.items()):
        yield Picture(f"menu_{name}".replace(" ", "_").replace("(", "").replace(")", ""), name, "Menus", lambda n=name: _image(menus.draw(n)))
    for name in files.shown("NCER"):
        for i, cell in enumerate(files.files.get(name, "NCER").cells):
            if cell:
                yield Picture(f"{name.replace('/', '_')}_{i:02d}", "", f"Signs and windows: {name.rpartition('/')[2]}", lambda n=name, i=i: files.cell(n, i))


def _effects(game):
    return effect_pictures(game, tool("ff3_nds_effects"), _image)


def skin(monster) -> str:
    """The file of the texture that a monster's model wears."""
    return f"m{monster['model']:03d}_00{'_%02d' % monster['skin'] if monster['skin'] > 0 else ''}"


def skin_picture(game, monster):
    """(page, key) of the first texture of a monster's skin, or ``None``."""
    file = f"OBJ/MONSTER/{skin(monster)}.ntxp.lz"
    if monster["model"] < 0 or file not in game.reader.rom.ids:
        return None
    first = next((t for b in tool("nds_textures").blocks(game.reader.rom.get(file)) for t in b.textures), None)
    return first and ("tilesets", f"{skin(monster)}__{first[0]}")


def _textures(game):
    """The textures of the models, each once: what is glued on them, flat."""
    reader, rom, seen, monsters = tool("nds_textures"), game.reader.rom, set(), defaultdict(list)
    names = game.reader.monster_names()
    for r in game.reader.table("monster_parameter"):
        if r["model"] >= 0 and names.get(r["number"]):
            monsters[skin(r)].append(names[r["number"]])
    done = set()
    for start, group in TEXTURES:
        for file in sorted(rom.ids):
            if file in done or not file.startswith(start):
                continue
            done.add(file)
            try:
                blocks = reader.blocks(rom.get(file))
            except (ValueError, IndexError):
                continue
            short = file.rpartition("/")[2].split(".")[0]
            place = game.plans.reader.place(short)[0] if start in ("STAGEMNG_T/", "STAGEMNG_D/") and short in game.plans.reader.files else ""
            who = ", ".join(dict.fromkeys(monsters.get(short, ()))) if start == "OBJ/MONSTER/" else ""
            for block in blocks:
                for name, *_rest in block.textures:
                    key = f"{short}__{name}"
                    if key not in seen:
                        seen.add(key)
                        yield Picture(key, who or place, group, lambda f=file, n=name: _image(_paint(reader, rom, f, n)))


def _paint(reader, rom, file, name):
    return next(b for b in reader.blocks(rom.get(file)) if any(x[0] == name for x in b.textures)).paint(name)


KINDS = {"characters": _characters, "monsters": lambda _g: (), "tilesets": _textures, "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}


def pictures(game, kind: str):
    return KINDS[kind](game)
