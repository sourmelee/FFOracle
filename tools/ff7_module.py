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
    FOLDER/icons/NAME.png                FOLDER/sounds/NAME.wav

That is what walking needs. The game's own tables come from ``--disc`` (a disc image of the PlayStation game, USA, or its folder of
files), as FFSentinel's ``ff7_module_tables.py`` reads them from the kernel: characters, curves of growth, commands, attacks, items,
weapons, armour, accessories and Materia, each column a field of the schema; the look of its menus
(the window's frame and colours, the hand) and their sounds, which the game's own sound program plays on FFSentinel's bench. The rules the module names read them (levels, equipment,
Materia, the bag, what items and spells do outside battle), so a module is not whole without them. Monsters, battles, shops and texts are not built yet.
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
ROWS = ("up", "down", "left", "right")


def recipe(path=None) -> dict:
    """The recipe: FFSentinel's copy, or a file of your own."""
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    from ffd.titles import ffsentinel
    return ffsentinel.load_json(RECIPE)


def plan(book: dict) -> str:
    """What the recipe makes, in words; needs no game file."""
    lines = [f"{book['module']['title']} (module {book['module']['id']}, version {book['module']['version']})"]
    for m in book["maps"]:
        lines.append(f"  maps/{m['name']}.map: {m['place']}, from map {m['from']['map']} of the dump [{m['label']}]; sheets "
                     f"{', '.join(m['sheets'])}; {len(m['walls'][0])} x {len(m['walls'])} squares, {sum(l.count('.') for l in m['walls'])} to walk on")
    for f in book["figures"]:
        lines.append(f"  figures/{f['name']}.png: hero {f['from']['hero']} of the dump")
    sheet = book["figure_sheet"]
    from ffd.titles import ffsentinel
    lines += ["from the disc:"] + ["  " + line for line in ffsentinel.tool("ff7_module_tables").plan(ffsentinel.load_json("schemas/ff7_psx.json")).splitlines()]
    lines.append(f"  a figure's sheet: rows {', '.join(sheet['rows'])}; cells {', '.join(sheet['columns'])}; walk {sheet['walk']}, {sheet['ticks']} steps a cell")
    lines.append("  characters: " + ", ".join(f"{c['name']} ({c['figure']})" for c in book["characters"]))
    return "\n".join(lines)


def figure_sheet(game, hero: int, sheet: dict):
    """(a hero's walking sheet at the dump's own size, notes). Four rows; the row to the right is the row to the left, mirrored."""
    from PIL import Image
    from ffd.titles.ffrk import port
    files = port.figures_of(game, hero, "field")
    steps = port.side_steps(game, files)
    wide, high = port.CELL
    out, notes = Image.new("RGBA", (len(sheet["columns"]) * wide, len(ROWS) * high)), []
    if len(steps) < 2:
        notes.append("only one stride to the side is drawn: both cells of that walk show it")
    for row, facing in enumerate(ROWS):
        for column, listed in enumerate(sheet["poses"]["left" if facing == "right" else facing]):
            wanted = [steps[i] if name == port.STEP else (name, i) for name, i in listed if name != port.STEP or i < len(steps)]
            image, across, used = port._pose(game, files, wanted)
            if image is None:
                raise LookupError(f"hero {hero} has none of the poses of the cell {facing}, {sheet['columns'][column]}")
            if used != f"{wanted[0][0]} {wanted[0][1]}":
                notes.append(f"{facing}, {sheet['columns'][column]}: {used} stands in for {wanted[0][0]} {wanted[0][1]}")
            cell = Image.new("RGBA", port.CELL)
            cell.paste(image, (across, high - image.height))                    # on its feet
            if facing == "right":
                cell = cell.transpose(Image.FLIP_LEFT_RIGHT)                    # Record Keeper's figures look to the left
            out.paste(cell, (column * wide, row * high))
    return out, notes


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
    lines += [" ],", ' "walls": ['] + rows(m["walls"]) + [" ],", ' "start": %s}' % json.dumps(m["start"])]
    return "\n".join(lines) + "\n"


def build(game, book: dict, out: Path, log=print, disc=None, tables=None) -> list:
    """Write the module into ``out`` (which must be empty or new) and have it checked and packed. Returns the notes.
    ``disc``: the PlayStation game as FFSentinel's ``ff7_psx.Game`` opens it, for the game's own tables; or ``tables``: those tables
    as ``ff7_module_tables`` writes them (made-up ones, for tests)."""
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
    series, named = T.maps_of(game), {}
    for m in book["maps"]:
        number = int(m["from"]["map"])
        of = next((name for name, numbers in series.items() if number in numbers), None)
        if of is None:
            raise LookupError(f"the dump has no map {number}")
        log(f"{m['name']}: the tiles of {of} ...")
        tilesets, missing = T.build(game, of)
        found = next(((t, q) for t in tilesets for q in t.maps if q.number == number), None)
        if found is None:
            raise LookupError(f"map {number} has no tiles: {missing.get(number, 'not cut')}")
        tileset, layout = found
        if len(m["sheets"]) != len(tileset.sheets) or named.setdefault(tileset.number, m["sheets"]) != m["sheets"]:
            raise ValueError(f"{m['name']}: {len(tileset.sheets)} sheets of tiles in the dump, and the recipe names {m['sheets']}")
        for name, pixels in zip(m["sheets"], tileset.sheets):
            T.paletted(T.sheet_picture(pixels)).save(out / "tilesets" / f"{name}.png")
        (out / "maps" / f"{m['name']}.json").write_text(_written(m, layout, m["sheets"]), encoding="utf-8", newline="\n")
    # --- who walks
    sheet = book["figure_sheet"]
    for f in book["figures"]:
        picture, said = figure_sheet(game, int(f["from"]["hero"]), sheet)
        notes += [f"{f['name']}: {line}" for line in said]
        picture.resize((picture.width * sheet["scale"], picture.height * sheet["scale"]), Image.NEAREST).save(out / "figures" / f"{f['name']}.png")
    # --- tables and the manifest
    module, source = book["module"], {**book["module"]["sources"][0], "from": "the owner's dump: theatre figures of the heroes; names of the characters"}
    def table(name, columns, rows):
        (out / "tables" / f"{name}.json").write_text(json.dumps({"table": name, "source": source, "columns": columns, "rows": rows}, indent=1) + "\n", encoding="utf-8", newline="\n")
    names = [f["name"] for f in book["figures"]]
    table("figures", {"name": "text", "cell_w": "u16", "cell_h": "u16", "foot_x": "u16", "foot_y": "u16", "walk": "list:u8", "ticks": "u8"},
          [{"name": n, "cell_w": sheet["cell"][0], "cell_h": sheet["cell"][1], "foot_x": sheet["foot"][0], "foot_y": sheet["foot"][1], "walk": sheet["walk"], "ticks": sheet["ticks"]} for n in names])
    listed, sources = {"figures": "tables/figures.json"}, list(module["sources"])
    from ffd.titles import ffsentinel                        # the game's own tables; its characters get their figures
    writer = ffsentinel.tool("ff7_module_tables")
    if tables is not None:                                   # made-up tables bring a made-up look and sounds
        made, icons = tables, writer.made_up_look()[1] if "look" in tables else {}
        heard = writer.made_up_sounds()[1] if "menu_sounds" in tables else {}
    else:                                                    # the game's own look: the window's colours, its frame and the hand from the disc
        g = ffsentinel.tool("ff7_psx").Game(str(disc))
        made = writer.tables(g)
        made["look"], icons = writer.look(g, book["look"])
        made["menu_sounds"], heard = writer.menu_sounds(g, book["menu_sounds"])    # played by the game's own sound program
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


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--plan", action="store_true", help="print what the recipe makes; needs no game file")
    p.add_argument("--ffrk", type=Path, help="your Record Keeper dump: the app's data folder or an archive of it")
    p.add_argument("--disc", type=Path, help="your disc of Final Fantasy VII (PlayStation, USA), an image or its folder of files: the game's own tables are written too")
    p.add_argument("--out", type=Path, help="the folder to write the module into, outside every repository (modules/ff7 beside FFSeraph)")
    p.add_argument("--recipe", type=Path, help="a recipe of your own instead of FFSentinel's")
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
    notes = build(data.FfrkGame(found), book, a.out, disc=a.disc)
    for line in notes:
        print("note:", line)
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
