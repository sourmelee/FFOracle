"""Pictures of Final Fantasy III for PSP for the Gallery: the disc's 2D files, the panels of its menus put together, the films of its effects and the textures
of its models. The models themselves are not drawn yet, so there is no page for monsters. No Tk."""
from __future__ import annotations

from collections import defaultdict

from PIL import Image

from ..ff3nds.pictures import effect_pictures
from ..ff3nds.sandbox import HEROES
from ..ff3nds.tables import JOBS
from ..ffsentinel import tool
from ..rom_common import Picture

#: first letters of 2D files -> group of the page Backgrounds
SCENES = (("g_", "The disc's gallery"), ("w_map0", "Parchment maps"), ("mastercard_", "Certificates of the jobs"), ("art_", "Drawings"), ("profile", "Drawings"), ("pic", "Drawings"), ("E/ending", "Drawings"),
          ("ope_", "Names of the makers"), ("E/end_", "Names of the makers"), ("se_logo", "Notices"), ("mt_logo", "Notices"), ("alert", "Notices"), ("copyright", "Notices"), ("mail_panel", "Drawings"))
#: folders and first letters of the files that hold textures
TEXTURES = (("MODEL/GMO/f", "Skins of monsters"), ("MODEL/GMO/OBJ/MONSTER/", "Skins of monsters"), ("MAP/BATTLE/", "Grounds of battle"), ("MAP/DUNGEON/", "Dungeons"), ("MAP/TOWN/", "Towns"), ("MAP/SHOP/", "Shops"),
            ("MODEL/TEX/j", "The four heroes"), ("MODEL/TEX/n", "People"), ("MODEL/TEX/", "Objects"), ("j", "Faces of the four heroes"), ("n", "Faces of people"), ("MODEL/GMO/", "Objects"))


def _image(p) -> Image.Image:
    return Image.frombytes("RGBA", (p.width, p.height), b"".join(map(bytes, p.rows)))


def _made(made) -> Image.Image:
    w, h, rows = made
    return Image.frombytes("RGBA", (w, h), b"".join(map(bytes, rows)))


def _scene(name):
    return next((group for start, group in SCENES if name.startswith(start)), None)


def _head(name):
    return name.startswith("menu_pc")


def _characters(game):
    for name, r in game.flat.items():
        if _head(name):
            who, job = int(name[7]), int(name[9:11])
            said = f"{HEROES[who - 1]}, {JOBS[job - 1]}" if who and job else "nobody"
            yield Picture(f"pc{who}_{job:02d}", said, "Heads in the menus", lambda r=r: _image(r.paint()))


def _backgrounds(game):
    titles = {name: title for title, name, _w, _h in game.media.gallery()}
    order = [start for start, _group in SCENES]
    for name, r in sorted(game.flat.items(), key=lambda x: next((i for i, s in enumerate(order) if x[0].startswith(s)), 99)):
        group = _scene(name)
        if not group or name.startswith("E/mastercard"):
            continue
        said = titles.get(name, "not in the gallery") if name.startswith("g_") else ""
        if name.startswith("mastercard_"):
            n = int(name[-3:])
            words = game.flat.get(f"E/mastercard_{n + 24:03d}")
            said = JOBS[n - 1] if n <= len(JOBS) else "the metal card"
            yield Picture(name, said, group, lambda r=r, w=words: Image.alpha_composite(_image(r.paint()), _image(w.paint())) if w else _image(r.paint()))
            continue
        yield Picture(name.replace("/", "_"), said, group, lambda r=r: _image(r.paint()))


def _interface(game):
    for name, r in game.flat.items():
        if _head(name) or _scene(name) and not name.startswith("E/mastercard"):
            continue
        key = name.replace("/", "_")
        for i in range(len(r.pictures)):
            yield Picture(f"{key}{f'_{i}' if i else ''}", name, "Words of the certificates" if name.startswith("E/mastercard") else "Signs, letters and windows", lambda r=r, i=i: _image(r.paint(i)))
        for i, piece in enumerate(r.pieces):
            if len(piece.parts) > 3:
                yield Picture(f"{key}_piece_{i:02d}", piece.parts[0].get("NAME", ""), f"Put together: {name}", lambda r=r, i=i: _made(r.compose(i)))


def _effects(game):
    return effect_pictures(game, tool("ff3_psp_media"), _made)


def _textures(game):
    """The pictures inside the models, flat; a picture that a second file repeats is shown once."""
    reader, rom, seen, monsters, names = tool("ff3_psp_media"), game.reader.rom, set(), defaultdict(list), game.reader.monster_names()
    for r in game.reader.table("monster_parameter"):
        own = f"MODEL/GMO/f{r['model']:03d}_{r['number']:03d}.gmo"
        monsters[own if own in rom.ids else f"MODEL/GMO/f{r['model']:03d}.gmo"].append(names.get(r["number"], ""))
    done = set()
    for start, group in TEXTURES:
        for file in sorted(rom.ids):
            if file in done or not file.startswith(start) or "/" in file and "/" not in start or not file.endswith((".gmo", ".face")):
                continue
            done.add(file)
            data, short = rom.file(file), file.rpartition("/")[2].split(".")[0]
            for i, (at, size) in enumerate(reader.gims(data)):
                picture = data[at:at + size]
                if hash(picture) in seen:
                    continue
                seen.add(hash(picture))
                who = list(dict.fromkeys(filter(None, monsters.get(file, ()))))
                place = " ".join((game.plans.reader.place(short)[0] or "").split()) if start in ("MAP/DUNGEON/", "MAP/TOWN/") else ""
                yield Picture(f"{short}__{i:02d}", ", ".join(who) or place, group, lambda b=picture: _image(reader.gim(b)))


KINDS = {"characters": _characters, "monsters": lambda _g: (), "tilesets": _textures, "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}


def pictures(game, kind):
    return KINDS[kind](game)
