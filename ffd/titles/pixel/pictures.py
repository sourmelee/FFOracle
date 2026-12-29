"""Pictures of a Pixel Remaster for the gallery: figures of maps and battles, weapons, monsters, sheets of squares, grounds of battle.

The bundles are opened when a picture is first drawn. A figure is a sheet of its poses as the game cuts them. Pictures that a bundle stores packed (effects,
large windows) are unpacked by FFSentinel's ``pr_textures.py``; one form, used by Android alone, is not read. No Tk.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from functools import lru_cache

from PIL import Image

from ..rom_common import Picture
from .data import PixelGame, rgba

RES = "Assets/GameAssets/Serial/Res/"
#: the letter in the name of a map figure -> what the makers keep under it, where the names say it
FIGURES = {"P": "On maps: the party", "N": "On maps: people", "V": "On maps: vehicles"}
ACROSS = 8                                 # poses in a row of a sheet


def _folders(game: PixelGame, start: str) -> dict:
    """Folder -> the paths of its pictures, for the pictures below ``Res/start``."""
    found, at = defaultdict(list), (RES + start).lower()
    for key, path in game.files.paths.items():
        if key.startswith(at) and key.endswith(".png"):
            found[os.path.dirname(path)].append(path)
    return {folder: sorted(paths) for folder, paths in sorted(found.items())}


def _sprites(game: PixelGame, path: str, names=None) -> dict:
    """Name -> picture of the sprites in the bundle of ``path``: all, or those with these names, in small letters."""
    bundle = game.files.home(path)
    return game.media.sprites(bundle, None if names is None else {n for n in game.media.pieces(bundle) if n.lower() in names})


def _one(game: PixelGame, path: str) -> Image.Image:
    """The sprite that a picture file became, by its name."""
    name = os.path.basename(path)[:-4]
    found = _sprites(game, path, {name.lower()})
    hit = found.get(name) or next((p for n, p in found.items() if n.lower() == name.lower()), None)
    if hit is None:
        raise ValueError(f"{name} is stored in a form that is not read yet")
    return rgba(hit)


def _sheet(game: PixelGame, paths: list) -> Image.Image:
    """The poses of a figure side by side, in the order of their names; each in a cell as large as the largest."""
    names = {os.path.basename(p)[:-4].lower() for p in paths}
    found = _sprites(game, paths[0], names)
    poses = [rgba(p) for n, p in sorted(found.items()) if n.lower() in names] or [rgba(p) for _n, p in sorted(_sprites(game, paths[0]).items())]
    if not poses:
        raise ValueError("stored in a form that is not read yet")
    w, h = max(p.width for p in poses), max(p.height for p in poses)
    out = Image.new("RGBA", (w * min(ACROSS, len(poses)), h * -(-len(poses) // ACROSS)))
    for i, pose in enumerate(poses):
        out.paste(pose, (i % ACROSS * w + (w - pose.width) // 2, i // ACROSS * h + h - pose.height))
    return out


def _cell(game: PixelGame, paths: list):
    """Size of a pose, for the thumbnail; read with the sheet."""
    found = _sprites(game, paths[0])
    return (max(p.width for p in found.values()), max(p.height for p in found.values())) if found else None


# ------------------------------------------------------------------ kinds
def characters(game: PixelGame):
    G, plain = game.files, game.reader.plain
    worn = {}
    for row in G.table("character_asset").rows if "character_asset" in G.tables else ():
        who = plain(G.title("job", row.get("job_id")) or G.title("character_status", row.get("character_id")))
        if row.get("asset_name") and who:
            worn.setdefault(str(row["asset_name"]).lower(), who)
    for start, group in (("Chara/Map/", None), ("Chara/Battle/", "In battle"), ("Chara/Face/", "Faces"), ("Battle/BattleWeapon/", "Weapons"), ("Battle/battle_shield/", "Shields")):
        for folder, paths in _folders(game, start).items():
            key = os.path.basename(folder).lower()
            if folder.lower().rstrip("/") == (RES + start).lower().rstrip("/"):          # pictures that lie in no folder of their own
                for path in paths:
                    yield Picture(os.path.basename(path)[:-4].lower(), "", group or "On maps: other", lambda p=path: _one(game, p))
                continue
            letter = re.match(r"mo_ff\d_([a-z])", key)
            yield Picture(key, worn.get(key, ""), group or FIGURES.get(letter[1].upper() if letter else "", f"On maps: figures {letter[1].upper()}" if letter else "On maps: other"),
                          lambda p=paths: _sheet(game, p))


def monsters(game: PixelGame):
    G, plain = game.files, game.reader.plain
    names = defaultdict(list)
    assets = {f"{r['group_name']}_{r['asset_name']}".lower(): r["id"] for r in G.table("monster_asset").rows} if "monster_asset" in G.tables else {}
    for row in G.table("monster").rows:
        name = plain(G.title("monster", row["id"]))
        if name and name not in names[row.get("monster_asset_id")]:
            names[row.get("monster_asset_id")].append(name)
    for folder, paths in _folders(game, "Battle/Monster/").items():
        for path in paths:
            key = os.path.basename(path)[:-4].lower()
            yield Picture(key, ", ".join(names.get(assets.get(key), ())[:4]) or ("shadow" if key.endswith("shadow") else ""), os.path.basename(folder), lambda p=path: _one(game, p))


@lru_cache(maxsize=8)
def _sheets(game: PixelGame) -> dict:
    """Path in small letters -> package, for the pictures that floors name as their squares."""
    G, out = game.files, {}
    for package in G.maps:
        at = f"{game.reader.MAPS}{package}/"
        for spec in G.package(package)["map"]:
            if spec["tilemap"] and G.has(at + spec["tilemap"] + ".json"):
                for sheet in G.data(at + spec["tilemap"] + ".json")["tilesets"]:
                    out.setdefault(G.beside(package, sheet["image"]).lower(), package)
    return out


def _stored(game: PixelGame, path: str, squares: bool) -> Image.Image:
    """A picture of a map's folder. A sheet of squares lies with its uppermost line first, against every other picture of the games."""
    b = game.files.home(path)
    _name, w, h, form, data = b.picture(b.find(path, 28))
    rows = game.media.lines(w, h, form, data)
    return Image.frombytes("RGBA", (w, h), b"".join(rows[::-1] if squares else rows))


def tilesets(game: PixelGame):
    named = _sheets(game)
    for folder, paths in _folders(game, "Map/Map_").items():
        if not re.fullmatch(r"map_\d+", os.path.basename(folder).lower()):
            continue
        for path in paths:
            squares = path.lower() in named or path.lower()[:-4] in named
            key = f"{os.path.basename(folder)}_{os.path.basename(path)[:-4]}".lower()
            yield Picture(key, "" if squares else "named by no floor; shown as it is stored", os.path.basename(folder), lambda p=path, s=squares: _stored(game, p, s))


def backgrounds(game: PixelGame):
    for start, group in (("Battle/Background/", "Grounds of battle"), ("Map/Map_Far/", "Far grounds of maps"), ("Map/Map_Near/", "Near grounds of maps")):
        for folder, paths in _folders(game, start).items():
            for path in paths:
                key = os.path.basename(path)[:-4].lower()
                try:
                    _one(game, path)       # a few grounds that move are stored packed: they are left out
                except ValueError:
                    continue
                yield Picture(key if start.startswith("Battle") else f"{os.path.basename(folder)}_{key}".lower(), "", group, lambda p=path: _one(game, p))


def _any(game: PixelGame, path: str) -> Image.Image:
    """The sprite of a picture file, or the picture as it is stored where no sprite was cut from it."""
    try:
        return _one(game, path)
    except ValueError:
        return _stored(game, path, False)


#: where the pictures of battle effects lie, below ``Assets/GameAssets``
EFFECTS = ("Common/Res/Effects/", "Serial/Res/Effects/", "Common/Res/Battle/", "Serial/Res/Battle/Effect")
#: what the other kinds show
SHOWN = tuple(("Serial/Res/" + s).lower() for s in ("Chara/Map/", "Chara/Battle/", "Chara/Face/", "Battle/BattleWeapon/", "Battle/battle_shield/", "Battle/Monster/", "Battle/Background/",
                                                    "Map/Map_Far/", "Map/Map_Near/"))


def _others(game: PixelGame, of_battle: bool):
    """Every picture that no other kind shows, under the folder it lies in."""
    root, effect = "assets/gameassets/", tuple(s.lower() for s in EFFECTS)
    for key, path in sorted(game.files.paths.items()):
        at = key.removeprefix(root)
        if not key.endswith(".png") or at == key or at.startswith(SHOWN) or re.match(r"serial/res/map/map_\d+/", at) or at.startswith(effect) != of_battle:
            continue
        folder, name = os.path.split(path[len(root):-4])
        folder = re.sub(r"^(Common|Serial)/|\bRes/|/Textures|/Sprites$", "", folder)
        yield Picture(f"{folder}_{name}".replace("/", "_").lower(), "", "/".join(folder.split("/")[:1 if folder.startswith("Gallery") else 2]), lambda p=path: _any(game, p))


def effects(game: PixelGame):
    """The pictures that battle effects are put together from; how they move is not read."""
    return _others(game, True)


def interface(game: PixelGame):
    """Windows, icons, buttons, small maps, the gallery of paintings, skies of the worlds and all else that no other page shows."""
    return _others(game, False)


KINDS = {"characters": characters, "monsters": monsters, "tilesets": tilesets, "backgrounds": backgrounds, "effects": effects, "interface": interface}


def pictures(game: PixelGame, kind: str):
    return KINDS[kind](game)
