#!/usr/bin/env python3
"""Dungeon maps of Final Fantasy Record Keeper as tilesets of Final Fantasy Dimensions (ffd.titles.ffrk.tiles).

    python tools/ffrk_tilesets.py com.dena.west.FFRK --out tilesets                                        all games
    python tools/ffrk_tilesets.py com.dena.west.FFRK --out tilesets --game "Final Fantasy IV" --dat        one game, also as .dat
    python tools/ffrk_tilesets.py com.dena.west.FFRK --out pack --map 104013 104020 --first 80             named mc80_0.png, mc81_0.png ...

Per game there are the sheets (512 x 512) and in maps/ every map as a picture, for the editor Tiled (.tmx) and as tile words (.json). index.csv lists all.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ffd.titles.ffrk import data, tiles                               # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data", help="data folder of Record Keeper, or an archive of it")
    p.add_argument("--out", required=True, help="folder to write into")
    p.add_argument("--game", action="append", help='folder of a game, e.g. "Final Fantasy IV"; can be given several times')
    p.add_argument("--map", type=int, nargs="+", help="only the tilesets of these maps")
    p.add_argument("--dat", action="store_true", help="also write files of the Android game")
    p.add_argument("--first", type=int, help="name the sheets like files of the game, from this tileset number (own ones begin at 80, the last is 127)")
    args = p.parse_args(argv)
    title = data.open_files(Path(args.data))
    if title is None or title.key != data.KEY:
        p.error("this is not the data of Record Keeper")
    game, found, missing = data.FfrkGame(title), [], {}
    for name, maps in tiles.maps_of(game).items():
        if (args.game and name not in args.game) or (args.map and not set(args.map) & set(maps)):
            continue
        sets, why = tiles.build(game, name)
        found += [t for t in sets if not args.map or any(m.number in args.map for m in t.maps)]
        missing[name] = {n: w for n, w in why.items() if not args.map or n in args.map}
    try:
        print(tiles.write(found, missing, Path(args.out), args.dat, args.first), "sheets")
    except ValueError as exc:
        p.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
