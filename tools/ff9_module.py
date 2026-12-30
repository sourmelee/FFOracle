#!/usr/bin/env python3
"""Final Fantasy IX as a game module (``module/1``) for FFSeraph's second core, built from your own files.

    python tools/ff9_module.py --plan
    python tools/ff9_module.py --ffrk PATH --disc DISC --out FOLDER

The same as ``tools/ff7_module.py`` for the third game, by FFSentinel's ``data/ff9_module_recipe.json`` (copied unchanged): eleven
places of the Evil Forest, the Ice Cavern and Dali's underground from your Record Keeper dump with walls written by hand; the walking figures of the twelve who can come along (two of them
only from the dump's theatre); and from ``--disc`` (an image of any of the four discs of the PlayStation game, USA: they carry the same
tables) the game's own tables as FFSentinel's ``ff9_module_tables.py`` reads them out of the programs: characters, levels, items with what
they teach, weapons, defences, bonuses, abilities, actions, commands, what a new game begins with. The two looks of its menus, grey and
blue, are painted by the game's own routines and its menu's sounds played by its own sound program, both on FFSentinel's bench. The rules
the module names read them (levels, equipment, abilities learned from what is worn, the bag, what items and spells do outside battle, shops
and synthesis, and battles with Trance and the monsters' own scripts). With them come the people, chests and songs of the eleven places, the
battles that come by chance there and the five that wait, with the pictures the dump has of their monsters and places.

    FOLDER/module.json  ffseraph-game.txt  tables.ffmd
    FOLDER/maps/NAME.json  NAME.map      FOLDER/tilesets/NAME-N.png
    FOLDER/figures/NAME.png              FOLDER/tables/NAME.json
    FOLDER/icons/NAME.png                FOLDER/sounds/NAME.wav
    FOLDER/monsters/NAME.png             FOLDER/backdrops/NAME.png

Scenes and what a story changes are not built yet. The module is your game: write it outside every repository, such as
``modules/ff9`` beside FFSeraph. Nothing of Final Fantasy Dimensions is read or written. PATH is the app's data folder or an archive of it.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RECIPE, TABLES, SCHEMA = "data/ff9_module_recipe.json", "ff9_module_tables", "schemas/ff9_psx.json"


def _builder():
    """tools/ff7_module.py, which builds any module of this kind; by its place, as FFSentinel's tools have like names."""
    spec = importlib.util.spec_from_file_location("fforacle_ff7_module", ROOT / "tools" / "ff7_module.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BUILDER = _builder()


def opened(disc):
    """The disc as FFSentinel's ``ff9_psx.Disc`` opens it."""
    from ffd.titles import ffsentinel
    return ffsentinel.tool("ff9_psx").Disc(str(disc))


def recipe(path=None) -> dict:
    return BUILDER.recipe(path, RECIPE)


def plan(book: dict) -> str:
    return BUILDER.plan(book, TABLES, SCHEMA)


def build(game, book: dict, out: Path, log=print, disc=None, tables=None, music=True) -> list:
    """Write the module into ``out``, checked and packed; ``disc`` as ``opened`` takes it, or made-up ``tables``. Returns the notes."""
    return BUILDER.build(game, book, out, log, disc=disc, tables=tables, by=TABLES, opened=opened, music=music)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--plan", action="store_true", help="print what the recipe makes; needs no game file")
    p.add_argument("--ffrk", type=Path, help="your Record Keeper dump: the app's data folder or an archive of it")
    p.add_argument("--disc", type=Path, help="your disc of Final Fantasy IX (PlayStation, USA), an image of any of the four: the game's own tables, looks and sounds")
    p.add_argument("--out", type=Path, help="the folder to write the module into, outside every repository (modules/ff9 beside FFSeraph)")
    p.add_argument("--recipe", type=Path, help="a recipe of your own instead of FFSentinel's")
    BUILDER.song_options(p)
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
    for line in build(data.FfrkGame(found), book, a.out, disc=a.disc, music=a.songs != "none" and not a.songs_from):
        print("note:", line)
    print(f"written: {a.out}")
    return BUILDER.add_songs(a)


if __name__ == "__main__":
    sys.exit(main())
