"""Pictures of Record Keeper for the gallery pages and the export."""
from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import replace
from typing import Iterator

from PIL import Image

from ..rom_common import Picture
from .data import FfrkGame
from .drawing import M, layers_picture
from .tables import ONE

SHEET = 1600                               # the widest sheet of poses
#: folders of icons -> (title, table that names them)
ICONS = OrderedDict((
    ("soulstrike", ("Soul Breaks", "soul_breaks")), ("ability", ("Abilities", "abilities")), ("legend_materia", ("Legend Materia", "legend_materia")), ("record_materia", ("Record Materia", "record_materia")),
    ("equipment", ("Equipment", "equipment")), ("beast", ("Magicite", "magicite")), ("beast_active_skill", ("Magicite: skills", None)), ("beast_passive_skill", ("Magicite: passive skills", None)),
    ("historia_crystal", ("Historia crystals", "historia_crystals")), ("memory_crystal", ("Memory crystals", "memory_crystals")), ("buddy", ("Portraits of heroes", "heroes")), ("enemy", ("Portraits of enemies", None)),
    ("dungeon", ("Dungeons", None)), ("synchro", ("Synchro", None)), ("guardian", ("Guardians", None)), ("event", ("Events", None)), ("banner", ("Banners", None)), ("common_bg", ("Large pictures", None))))


def pictures(game: FfrkGame, kind: str) -> Iterator[Picture]:
    seen = {}
    for picture in {"characters": _characters, "monsters": _monsters, "tilesets": _maps, "backgrounds": _grounds, "effects": _effects, "interface": _icons}[kind](game):
        seen[picture.key] = seen.get(picture.key, 0) + 1            # a figure that lies in two folders, or a scene and a figure of one name
        yield picture if seen[picture.key] == 1 else replace(picture, key=f"{picture.key}_{seen[picture.key]}")


def poses(game: FfrkGame, show) -> Image.Image:
    """Every different frame of a figure once, in rows."""
    seen, cells = set(), []
    for move in M.figure(game.store, show.file).moves.values():
        for _seconds, layers in move["frames"]:
            mark = tuple(layers)
            if mark and mark not in seen:
                seen.add(mark)
                cells.append(layers_picture(game.store, layers).image())
    return _rows(cells)


def _rows(cells) -> Image.Image:
    if not cells:
        return Image.new("RGBA", (1, 1))
    wide, high = max(c.width for c in cells), max(c.height for c in cells)
    across = max(1, min(len(cells), SHEET // wide, 8))
    out = Image.new("RGBA", (across * wide, -(-len(cells) // across) * high))
    for i, c in enumerate(cells):
        out.paste(c, (i % across * wide + (wide - c.width) // 2, i // across * high + high - c.height))
    return out


def _characters(game):
    for number, files in game.shows("Heroes").items():
        for show in files:
            group = "Heroes and outfits: every pose" if show.part == "base" else "Small and as frogs"
            yield Picture(f"hero{number}{'' if show.part == 'base' else '_' + show.part}", game.show_name("Heroes", number), group, lambda s=show: poses(game, s))
    for number, files in game.shows("Theatre figures").items():
        for show in files:
            yield Picture(f"theatre{show.part}", game.show_name("Theatre figures", number), "Figures of the theatre: every pose", lambda s=show: poses(game, s))


def _monsters(game):
    for kind, group in (("Bosses", "Bosses"), ("Enemies", "Enemies"), ("Summons", "Summoned beasts")):
        for number, files in game.shows(kind).items():
            for show in files:
                yield Picture(f"{kind.lower()}_{show.part or number}{'_figure' if show.figure and kind == 'Bosses' else ''}", game.show_name(kind, number), group, lambda s=show: game.still(s))


def _maps(game):
    pattern = re.compile(r"lang/ab/original_scenario/battle_list/map/(\d+)/([^/]+)\.png$")
    for name in sorted(game.store.by):
        m = pattern.match(name)
        if m:
            yield Picture(f"map{m[1]}_{m[2]}", game.series(m[1]), "Pictures of dungeon maps", lambda n=name: game.store.picture(n).image())


def _grounds(game):
    for number, files in game.shows("Grounds").items():
        for show in files:
            if not show.figure:
                yield Picture(f"ground{number}_{show.part}", "", "Grounds of battle", lambda s=show: game.still(s, ()))


def _effects(game):
    named = game.named_shows
    for number in sorted(game.shows("Abilities"), key=lambda n: (n not in named, n)):
        for show in game.shows("Abilities")[number]:
            yield Picture(f"show{number}_{show.part}", named.get(number, ""), "Shows of Soul Breaks and abilities" if number in named else "Shows without a name: enemies, magicite, and what the account did not have", lambda s=show: game.still(s))


def largest(game: FfrkGame, folder: str) -> "OrderedDict[str, str]":
    """Icon -> its file; of several sizes the largest."""
    out, size = OrderedDict(), {}
    pattern = re.compile(rf"lang/image/{folder}/(?:(\d+)/)?([^/]+)\.png$")
    for name in sorted(game.store.by):
        m = pattern.match(name)
        if m:
            stem, pixels = re.fullmatch(r"(.*?)(?:_(48|64|74|80|96|112|128|256|512))?", m[2]).groups()
            if int(pixels or 0) >= size.get(stem, -1):
                size[stem], out[stem] = int(pixels or 0), name
    return out


def _icons(game):
    for folder, (group, table) in ICONS.items():
        names = {i: r["name"] for i, r in game.database.rows.get(table, {}).items()} if table else {}
        for stem, name in largest(game, folder).items():
            number = re.match(r"\d+", stem)
            yield Picture(f"{folder}_{stem}", names.get(int(number[0]), "") if number else "", f"Icons: {group}", lambda n=name: game.store.picture(n).image())


def picture_of(game: FfrkGame, table: str, row):
    """The picture of a record for the Data Browser, or ``None``."""
    if table == "heroes":
        shows = game.shows("Heroes").get(int(str(row.id)[:6]))
        return game.still(shows[0]) if shows else None
    if table == "figures":
        kind = next(many for many, one in ONE.items() if one == row.fields["kind"])
        return game.still(game.shows(kind)[row.fields["number"]][0])
    if table == "shows":
        return game.still(game.shows("Abilities")[row.id][0])
    folder = next((f for f, (_title, t) in ICONS.items() if t == table), None)
    if folder is None:
        return None
    icons = largest(game, folder)
    name = icons.get(str(row.id)) or next((n for stem, n in icons.items() if stem.startswith(f"{row.id}_")), None)
    return game.store.picture(name).image() if name else None
