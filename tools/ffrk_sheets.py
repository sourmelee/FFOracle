#!/usr/bin/env python3
"""Every figure of Final Fantasy Record Keeper as a sheet of Final Fantasy Dimensions, into folders by game and character (ffd.titles.ffrk.sheets).

    python tools/ffrk_sheets.py com.dena.west.FFRK --obb main.obb --out sheets                 all of it
    python tools/ffrk_sheets.py com.dena.west.FFRK --obb main.obb --out sheets --game "Final Fantasy VII" --who Cloud
    python tools/ffrk_sheets.py com.dena.west.FFRK --out sheets --what monster                 monsters need no main.obb
    python tools/ffrk_sheets.py com.dena.west.FFRK --list                                      games and characters, nothing is written

--what takes battle, field, small and monster; --dat adds the files of the Android game beside the PNG files. All paths are your own files.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ffd.ports.android import AndroidBase                             # noqa: E402
from ffd.titles.ffrk import data, sheets                              # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("data", help="data folder of Record Keeper, or an archive of it")
    p.add_argument("--obb", help="main.obb of Final Fantasy Dimensions")
    p.add_argument("--raw-dir", help="or a folder with its .dat files")
    p.add_argument("--out", help="folder to write into")
    p.add_argument("--what", nargs="+", choices=list(sheets.WHAT), default=list(sheets.WHAT))
    p.add_argument("--game", help='folder of a game, e.g. "Final Fantasy VII"')
    p.add_argument("--who", help="folder of a character or monster")
    p.add_argument("--dat", action="store_true", help="also write files of the Android game")
    p.add_argument("--list", action="store_true", help="only list what there is")
    args = p.parse_args(argv)
    title = data.open_files(Path(args.data))
    if title is None or title.key != data.KEY:
        p.error("this is not the data of Record Keeper")
    game = data.FfrkGame(title)
    chosen = [s for s in sheets.sheets(game) if s.group in args.what and args.game in (None, s.game) and args.who in (None, s.who)]
    if args.list or not args.out:
        for folder, n in Counter(s.folder for s in chosen).items():
            print(f"{folder}  {n}")
        return 0
    base = AndroidBase.from_obb(args.obb) if args.obb else AndroidBase.from_folders(args.raw_dir, None) if args.raw_dir else None
    if base is None and any(s.kind == sheets.CHARACTERS for s in chosen):
        p.error("characters need --obb or --raw-dir; or choose --what monster")
    print(sheets.write(game, base, Path(args.out), chosen, args.dat), "pictures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
