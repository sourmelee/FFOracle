"""Pictures of Final Fantasy III for Nintendo DS for the Gallery: the 2D files of the cartridge and its menus, painted. Its figures, monsters and maps are
models, which are not read yet, so there are no pages for them. No Tk."""
from __future__ import annotations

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


KINDS = {"characters": _characters, "monsters": lambda _g: (), "tilesets": lambda _g: (), "backgrounds": _backgrounds, "effects": lambda _g: (), "interface": _interface}


def pictures(game, kind: str):
    return KINDS[kind](game)
