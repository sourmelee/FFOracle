#!/usr/bin/env python3
"""Final Fantasy VII as a game module (``module/1``) for FFSeraph's second core, built from your own files.

    python tools/ff7_module.py --plan
    python tools/ff7_module.py --ffrk PATH --disc DISC --out FOLDER

The recipe is FFSentinel's ``data/ff7_module_recipe.json`` (copied unchanged): which map of your Record Keeper dump is which place of the
game, the names its files bear, the walls written by hand, who walks and how a walking figure's sheet is laid out. This tool reads the
dump and writes the module under the game's own names:

    FOLDER/module.json  ffseraph-game.txt  tables.ffmd
    FOLDER/maps/NAME.json  NAME.map      FOLDER/tilesets/NAME-N.png
    FOLDER/figures/NAME.png              FOLDER/tables/characters.json  figures.json
    FOLDER/icons/NAME.png                FOLDER/sounds/NAME.wav      FOLDER/music/NAME.ogg
    FOLDER/monsters/NAME.png             FOLDER/backdrops/NAME.png

That is what walking needs. The game's own tables come from ``--disc`` (a disc image of the PlayStation game, USA, or its folder of
files), as FFSentinel's ``ff7_module_tables.py`` reads them from the kernel: characters, curves of growth, commands, attacks, items,
weapons, armour, accessories and Materia, each column a field of the schema; the look of its menus
(the window's frame and colours, the hand) and their sounds, which the game's own sound program plays on FFSentinel's bench. The rules the module names read them (levels, equipment,
Materia, the bag, what items and spells do outside battle), so a module is not whole without them. From outside
the kernel come the limit breaks, the shops with their prices, and monsters, their attacks and scripts and the 1,024 battles. Texts and
places to go to are not built yet.
The module is your game: write it outside every repository, such as ``modules/ff7`` beside FFSeraph. Nothing of Final Fantasy Dimensions
is read or written. PATH is the app's data folder or an archive of it, as the window's Sources take it.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RECIPE = "data/ff7_module_recipe.json"
CHECKER = ROOT / "ffd" / "titles" / "ffsentinel" / "tools" / "module_check.py"
#: plays a console game's songs into a module that is built
PLAYER = CHECKER.with_name("module_songs_play.py")
#: two cells of the port's sheet (column, row) that lie elsewhere on Dimensions' own
CELLS = {(3, 1): "waves wide", (2, 5): "walks on"}


#: the tool of FFSentinel that writes the game's own tables, look and sounds, and the one that opens its disc (tools/ff8_module.py and ff9_module.py bring their own)
TABLES, SCHEMA = "ff7_module_tables", "schemas/ff7_psx.json"


def opened(disc):
    """The PlayStation game as ``TABLES`` reads it."""
    from ffd.titles import ffsentinel
    return ffsentinel.tool("ff7_psx").Game(str(disc))


def recipe(path=None, name=RECIPE) -> dict:
    """The recipe: FFSentinel's copy, or a file of your own."""
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    from ffd.titles import ffsentinel
    return ffsentinel.load_json(name)


def plan(book: dict, tables=TABLES, schema=SCHEMA) -> str:
    """What the recipe makes, in words; needs no game file."""
    lines = [f"{book['module']['title']} (module {book['module']['id']}, version {book['module']['version']})"]
    for m in book["maps"]:
        lines.append(f"  maps/{m['name']}.map: {m['place']}, from map {m['from']['map']} of the dump [{m['label']}]; sheets "
                     f"{', '.join(m['sheets'])}; {len(m['walls'][0])} x {len(m['walls'])} squares, {sum(l.count('.') for l in m['walls'])} to walk on")
    for f in book["figures"]:
        lines.append(f"  figures/{f['name']}.png: " + (f"hero {f['from']['hero']} of the dump" if "hero" in f["from"] else f"figure {f['from']['figure']} of the dump's theatre"))
    for what, of in (("monsters", "of"), ("backdrops", "grounds")):
        for p in book.get(what, {}).get("pictures", ()):
            source, kind = p['from'], 'monster' if what == 'monsters' else 'ground'
            origin = f"the figure {source['figure']}" if 'figure' in source else f"{kind} {source.get('monster', source.get('ground'))} of the dump"
            lines.append(f"  {what}/{p['name']}.png: {origin} for {', '.join(map(str, p[of]))} [{p['label']}]")
    sheet = book["figure_sheet"]
    from ffd.titles import ffsentinel
    lines += ["from the disc:"] + ["  " + line for line in ffsentinel.tool(tables).plan(ffsentinel.load_json(schema)).splitlines()]
    lines.append(f"  a figure's sheet: laid out as Dimensions lays out a member's, every dot {sheet['scale']} times")
    lines.append("  characters: " + ", ".join(f"{c['name']} ({c['figure']})" for c in book["characters"]))
    return "\n".join(lines)


def figure_sheet(game, hero: int, sheet: dict, side: bool = False):
    """(a hero's sheet laid out as Dimensions lays out a member's, RGBA dots of 256 x 512; notes). ``side``: the figure of the battle in every direction, for a hero
    whose face and back are only black shapes in the dump (Mog)."""
    from ffd.titles.ffrk import port
    try:
        if side:
            raise LookupError
        whole, notes = port.sheet(game, hero, "field")
    except LookupError:                                      # no figure that turns round: the one of the battle, which looks to the left
        source = port.sources(game).get(hero)
        if source is None:
            raise
        whole, notes = port.layout(game, [source.figure], "field")[0], ["Record Keeper never shows this hero's face or back: the side stands in"]
    return laid_out(whole, sheet), notes


def theatre_sheet(game, number: int, sheet: dict):
    """The same for somebody who is no hero of the dump and only walks in its theatre."""
    from ffd.titles.ffrk import port
    files = [s.file for s in game.shows("Theatre figures").get(number, ()) if s.part == str(number)]
    if not files:
        raise LookupError(f"the dump's theatre has no figure {number}")
    return laid_out(port.layout(game, files[:1], "field")[0], sheet), ["only the theatre shows this figure: it has no poses for a battle"]


def laid_out(whole, sheet: dict):
    """The port's sheet of a hero as Dimensions lays out a member's own. The poses are those FFOracle's port of a hero to Dimensions takes (``ffd/titles/ffrk/port.py``, ``FIELD``), each on the cell it
    stands for, every dot ``scale`` times."""
    from PIL import Image
    from ffd.titles import ffsentinel
    from ffd.titles.ffrk import port
    pictures = ffsentinel.tool("module_pictures")
    wide, high = port.CELL
    poses = {}
    for column, row in port.FIELD:
        name = CELLS.get((column, row)) or next(n for n, at in pictures.CELLS.items() if at == (row, column))
        cell = whole.crop((column * wide, row * high, (column + 1) * wide, (row + 1) * high))
        cell = cell.resize((wide * sheet["scale"], high * sheet["scale"]), Image.NEAREST)
        poses[name] = cell.width, cell.height, cell.tobytes()
    return pictures.sheet(poses)


#: a small ball of light, for what lies on a map and is no chest (Materia); drawn here, every dot twice
ORB = ("..kkkk..", ".kggggk.", "kgwwgggk", "kgwggggk", "kggggddk", "kgggdddk", ".kddddk.", "..kkkk..")
ORB_INKS = {"k": (8, 48, 24, 255), "g": (56, 208, 96, 255), "w": (216, 255, 224, 255), "d": (24, 136, 64, 255)}


def chest_sheet(game, chest: dict):
    """A sheet of tiles with a closed chest on its second square and an opened one on the third; the first stays empty, as 0 stands for nothing in the table ``chests``.
    The dump draws a chest on 32 x 32 dots, a square of the module, or on 16 x 16, which are taken twice as large, dot for dot; ``loose`` in the recipe: as files of
    their own instead of parts of one. Behind them what ``more`` names (``drawn: orb``)."""
    from PIL import Image
    from ffd.titles.ffrk import tiles as T
    out, of = Image.new("RGBA", (512, 512), (0, 0, 0, 0)), chest["from"]
    for square, name in ((1, of["closed"]), (2, of["opened"])):
        picture = game.store.picture(f"lang/ab/{of['object']}/{name}") if of.get("loose") else game.store.part(f"lang/ab/{of['object']}.png", name)
        if (picture.w, picture.h) not in ((32, 32), (16, 16)):
            raise ValueError(f"{name} is {picture.w} x {picture.h} dots, a square has 32 x 32")
        out.paste(picture.image().convert("RGBA").resize((32, 32), Image.NEAREST), (32 * square, 0))
    for square, one in enumerate(chest.get("more", ()), start=3):
        if one.get("drawn") != "orb":
            raise ValueError(f"nobody knows how {one['name']} is drawn")
        for y, row in enumerate(ORB):
            for x, ink in enumerate(row):
                if ink in ORB_INKS:
                    out.paste(ORB_INKS[ink], (32 * square + 8 + 2 * x, 12 + 2 * y, 32 * square + 10 + 2 * x, 14 + 2 * y))
    return T.paletted(out)


def battle_pictures(game, book: dict, out: Path, made: dict, table, notes: list) -> dict:
    """What a battle shows besides the party (FFSentinel ``docs/modules/format.md``, "The pictures of a battle"): the monsters and the places the recipe
    names, from the dump, with the tables that say whose they are. Returns the names of the tables written."""
    from PIL import Image
    from ffd.titles.ffrk import sheets as S
    listed = {}
    monsters = book.get("monsters")
    if monsters and "monsters" in made:
        (out / "monsters").mkdir(exist_ok=True)
        rows, own = [], {}
        for number, row in enumerate(made["monsters"]["rows"]):
            own.setdefault((row.get("name") or "").strip(), []).append(number)
        for p in monsters["pictures"]:
            of = [n for name in p["of"] for n in own.get(name, ())]
            if not of:
                notes.append(f"{p['name']}: the game has nobody named {' or '.join(p['of'])}")
                continue
            if p["from"].get("figure"):                       # one of the party's own, who stands on the other side for once: as it stands, turned round
                sheet = Image.open(out / "figures" / f"{p['from']['figure']}.png").convert("RGBA").crop((1, 101, 49, 149))
                sheet.crop(sheet.getbbox()).transpose(Image.FLIP_LEFT_RIGHT).save(out / "monsters" / f"{p['name']}.png")
                rows += [{"monster": n, "picture": p["name"]} for n in of]
                continue
            number, part = int(p["from"]["monster"]), p["from"].get("part")
            files = [s.files[0] for s in S.sheets(game) if s.kind == S.MONSTERS and s.number == number and (part is None or s.part == part)]
            image = S.monster(game, files[0]) if files else None
            if image is None:
                raise LookupError(f"the dump has no picture {number} {part or ''} for {p['name']}")
            image = image.resize((image.width * monsters["scale"], image.height * monsters["scale"]), Image.NEAREST)    # as large as the figures: dot for dot, that many times
            image.save(out / "monsters" / f"{p['name']}.png")
            rows += [{"monster": n, "picture": p["name"]} for n in of]
        table("monster_pictures", {"monster": "ref:monsters", "picture": "text"}, sorted(rows, key=lambda r: r["monster"]))
        listed["monster_pictures"] = "tables/monster_pictures.json"
    if book.get("backdrops"):
        (out / "backdrops").mkdir(exist_ok=True)
        rows = []
        for p in book["backdrops"]["pictures"]:
            shows = game.shows("Grounds").get(int(p["from"]["ground"]))
            if not shows:
                raise LookupError(f"the dump has no ground of battle {p['from']['ground']} for {p['name']}")
            tags = game.tags(shows[0])
            tag = game.first_tag(tags)
            whole = Image.new("RGBA", game.size(shows[0]), (0, 0, 0, 255))
            whole.alpha_composite(game.draw(shows[0], tag, tags[tag][0]).convert("RGBA"))    # what moves over it stands still; what is clear is black
            whole.convert("RGB").save(out / "backdrops" / f"{p['name']}.png")
            rows += [{"ground": g, "picture": p["name"]} for g in p["grounds"]]
        table("backdrops", {"ground": "u16", "picture": "text"}, sorted(rows, key=lambda r: r["ground"]))
        listed["backdrops"] = "tables/backdrops.json"
    return listed


def _written(m: dict, layout, sheets) -> str:
    """A map as the format writes it: one row of tiles a line."""
    import numpy as np
    layers = sorted(((np.asarray(words), bool(over)) for words, over in layout.layers), key=lambda l: l[1])     # under the figures first
    if [len(m["walls"]), len(m["walls"][0])] != [layout.height, layout.width]:
        raise ValueError(f"{m['name']}: the walls are {len(m['walls'][0])} x {len(m['walls'])}, the map of the dump {layout.width} x {layout.height}")
    rows = lambda items: ["    " + json.dumps(r) + ("," if i < len(items) - 1 else "") for i, r in enumerate(items)]
    lines = ['{"map": %s, "size": %s, "dots": 32, "sheets": %s,' % (json.dumps(m["name"]), json.dumps([layout.width, layout.height]), json.dumps(list(sheets))), ' "layers": [']
    for n, (words, over) in enumerate(layers):
        lines += ['  {"under": %s, "tiles": [' % json.dumps(not over)] + rows([[int(v) for v in row] for row in words]) + ["  ]}" + ("," if n < len(layers) - 1 else "")]
    front = [' "front": ['] + rows(m["front"]) + [" ],"] if m.get("front") else []                  # which figures stand before the layers over them, square by square
    lines += [" ],", ' "walls": ['] + rows(m["walls"]) + [" ],"] + front + [' "start": %s}' % json.dumps(m["start"])]
    return "\n".join(lines) + "\n"


def build(game, book: dict, out: Path, log=print, disc=None, tables=None, by=TABLES, opened=opened, music=True) -> list:
    """Write the module into ``out`` (which must be empty or new) and have it checked and packed. Returns the notes.
    ``disc``: the PlayStation game as FFSentinel's ``ff7_psx.Game`` opens it, for the game's own tables; or ``tables``: those tables
    as ``ff7_module_tables`` writes them (made-up ones, for tests). ``by`` and ``opened``: the same for another game's disc
    (``tools/ff8_module.py``, ``tools/ff9_module.py``)."""
    from PIL import Image
    from ffd.titles.ffrk import tiles as T
    out, notes = Path(out), []
    if disc is None and tables is None:
        raise ValueError("the rules this module names read the game's own tables: give the disc (--disc)")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty; a module is built into a folder of its own")
    if out.name != book["module"]["id"]:
        raise ValueError(f"the folder must bear the module's id: {out.parent / book['module']['id']}")
    for part in ("maps", "tilesets", "figures", "tables"):
        (out / part).mkdir(parents=True, exist_ok=True)
    # --- maps and the sheets of their tiles
    series, named, cut = T.maps_of(game), {}, {}
    for m in book["maps"]:
        number = int(m["from"]["map"])
        of = next((name for name, numbers in series.items() if number in numbers), None)
        if of is None:
            raise LookupError(f"the dump has no map {number}")
        if of not in cut:
            log(f"{m['name']}: the tiles of {of} ...")
            cut[of] = T.build(game, of)
        tilesets, missing = cut[of]
        found = next(((t, q) for t in tilesets for q in t.maps if q.number == number), None)
        if found is None:
            raise LookupError(f"map {number} has no tiles: {missing.get(number, 'not cut')}")
        tileset, layout = found
        if len(m["sheets"]) != len(tileset.sheets) or named.setdefault(tileset.number, m["sheets"]) != m["sheets"]:
            raise ValueError(f"{m['name']}: {len(tileset.sheets)} sheets of tiles in the dump, and the recipe names {m['sheets']}")
        for name, pixels in zip(m["sheets"], tileset.sheets):
            T.paletted(T.sheet_picture(pixels)).save(out / "tilesets" / f"{name}.png")
        more = [book["chest_pictures"]["name"]] if book.get("chest_pictures") and any(c["map"] == m["name"] for c in book.get("chests", ())) else []    # behind the map's own sheets
        (out / "maps" / f"{m['name']}.json").write_text(_written(m, layout, [*m["sheets"], *more]), encoding="utf-8", newline="\n")
    if book.get("chest_pictures"):
        chest_sheet(game, book["chest_pictures"]).save(out / "tilesets" / f"{book['chest_pictures']['name']}.png")
    # --- who walks
    from ffd.titles import ffsentinel                        # the game's own tables; its characters get their figures
    sheet, pictures = book["figure_sheet"], ffsentinel.tool("module_pictures")
    for f in book["figures"]:
        dots, said = figure_sheet(game, int(f["from"]["hero"]), sheet, bool(f["from"].get("side"))) if "hero" in f["from"] else theatre_sheet(game, int(f["from"]["figure"]), sheet)
        notes += [f"{f['name']}: {line}" for line in said]
        pictures.write(str(out / "figures" / f"{f['name']}.png"), dots)
    # --- tables and the manifest
    module, source = book["module"], {**book["module"]["sources"][0], "from": "the owner's dump: theatre figures of the heroes; names of the characters"}
    def table(name, columns, rows):
        (out / "tables" / f"{name}.json").write_text(json.dumps({"table": name, "source": source, "columns": columns, "rows": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")
    names = [f["name"] for f in book["figures"]]
    table("figures", *pictures.table(names))
    listed, sources = {"figures": "tables/figures.json"}, list(module["sources"])
    writer = ffsentinel.tool(by)
    if tables is not None:                                   # made-up tables bring a made-up look and sounds
        made, icons = tables, writer.made_up_look()[1] if "look" in tables else {}
        heard = writer.made_up_sounds()[1] if "menu_sounds" in tables else {}
    else:                                                    # the game's own look: the window's colours, its frame and the hand from the disc
        g = opened(disc)
        made = writer.tables(g, book) if "gfs" in book or "ways" in book else writer.tables(g)       # what a recipe says besides pictures: names a disc leaves empty, who comes along, the ways between its places
        made["look"], icons = writer.look(g, book["look"])
        made["menu_sounds"], heard = writer.menu_sounds(g, book["menu_sounds"])    # played by the game's own sound program
        if book.get("effects"):                                  # the sounds its scenes ask for, in the same way
            made["effects"], more = writer.effects(g, book)
            heard = {**heard, **more}
        if music and "songs" in book:                            # played by the game's own sound program: a quarter of a minute each
            made["songs"] = writer.songs(g, book, str(out), log)
    writer.write_icons(str(out), icons)
    writer.write_sounds(str(out), heard)
    who = made["characters"]
    for n, c in enumerate(book["characters"]):
        if n >= len(who["rows"]) or who["rows"][n]["name"] != c["name"]:
            raise ValueError(f"the recipe's characters stand in the game's order: {c['name']} is not number {n} of the disc")
    figure = {c["name"]: names.index(c["figure"]) for c in book["characters"]}
    who["columns"]["figure"] = "ref:figures"
    for row in who["rows"]:
        row["figure"] = figure.get(row["name"])
    listed.update(battle_pictures(game, book, out, made, table, notes))
    listed = {**writer.write(str(out), made), **listed}
    if {"game": who["source"]["game"], "edition": who["source"]["edition"]} not in sources:
        sources.append({"game": who["source"]["game"], "edition": who["source"]["edition"]})
    manifest = {"format": "module/1", "id": module["id"], "title": module["title"], "author": "", "version": module["version"], "saves": module["saves"], "local": True,
                "sources": sources, "ruleset": module["ruleset"], "cheats": module["cheats"], "tables": listed, "start": module["start"]}
    (out / "module.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    done = subprocess.run([sys.executable, "-B", str(CHECKER), str(out), "--pack-maps", "--pack", str(out / "tables.ffmd"), "--card", str(out / "ffseraph-game.txt")],
                          capture_output=True, text=True)
    log((done.stdout + done.stderr).strip())
    if done.returncode:
        raise RuntimeError("the checker refuses the module")
    return notes


def song_options(p) -> None:
    """``--songs`` and ``--songs-from`` for the builders of this kind."""
    p.add_argument("--songs", choices=("maps", "all", "none"), default="maps", help="the songs of its places (the default; a quarter of a minute to three minutes each), every song of the game (half an hour), or none")
    p.add_argument("--songs-from", type=Path, metavar="MODULE", help="take the songs from the same module built before instead of playing them again")


def add_songs(a) -> int:
    """What the builder does not do itself, by FFSentinel's ``module_songs_play.py`` on the module that is built: every song, or the songs of a module built before."""
    if a.songs != "all" and not a.songs_from:
        return 0
    say = ["--from", str(a.songs_from)] if a.songs_from else [str(a.disc), "--songs", "all"]
    return subprocess.run([sys.executable, "-B", str(PLAYER), str(a.out), *say]).returncode


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--plan", action="store_true", help="print what the recipe makes; needs no game file")
    p.add_argument("--ffrk", type=Path, help="your Record Keeper dump: the app's data folder or an archive of it")
    p.add_argument("--disc", type=Path, help="your disc of Final Fantasy VII (PlayStation, USA), an image or its folder of files: the game's own tables are written too")
    p.add_argument("--out", type=Path, help="the folder to write the module into, outside every repository (modules/ff7 beside FFSeraph)")
    p.add_argument("--recipe", type=Path, help="a recipe of your own instead of FFSentinel's")
    song_options(p)
    a = p.parse_args(argv)
    book = recipe(a.recipe)
    if a.plan:
        print(plan(book))
        return 0
    if not a.ffrk or not a.out or not a.disc:
        p.error("--ffrk, --disc and --out are needed (or --plan)")
    from ffd.titles.ffrk import data
    found = data.open_files(a.ffrk)
    if found is None:
        p.error(f"{a.ffrk} is not a Record Keeper dump")
    notes = build(data.FfrkGame(found), book, a.out, disc=a.disc, music=a.songs != "none" and not a.songs_from)
    for line in notes:
        print("note:", line)
    print(f"written: {a.out}")
    return add_songs(a)


if __name__ == "__main__":
    sys.exit(main())
