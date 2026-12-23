#!/usr/bin/env python3
"""Compare two editions of a game and write what differs as CSV and text files (the Compare page without a window).

  python tools/compare_editions.py --a "Final Fantasy VI (Japan).sfc" --b "Final Fantasy III.smc"
  python tools/compare_editions.py --a main.obb --b Chapter1.sp --out local/compare --part tables scripts

Without ``--out`` only the overview is printed. An edition may need several files (Final Fantasy VI for Android: the .obb and
libFF6.so). A chapter of the i-mode version finds its scenario through the .obb on the other side. The files that are written
hold names and texts of the game: keep them out of the repository."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ffd.comparison.editions import PARTS, Comparison, sides, tally, write_differences  # noqa: E402
from ffd.comparison.matching import STATES  # noqa: E402


def load(paths):
    from ffd.data.ffdata import FFData
    data = FFData()
    for path in paths:
        if path.suffix.lower() == ".sp":
            from ffd.constants import SP_SLOTS
            from ffd.ports.session import slot_label
            label = slot_label(path.stem)
            data.set_sp(label if label in SP_SLOTS else SP_SLOTS[0], path)
        else:
            data.set_archive("obb", path)                  # finds out by itself which game it is
    return data


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--a", type=Path, nargs="+", required=True, metavar="FILE", help="files of the first edition")
    parser.add_argument("--b", type=Path, nargs="+", required=True, metavar="FILE", help="files of the second edition")
    parser.add_argument("--out", type=Path, help="folder for the lists of differences")
    parser.add_argument("--part", nargs="+", choices=PARTS, default=["tables", "texts", "scripts", "battle"],
                        help="what to compare; pictures and maps take minutes (default: tables texts scripts battle)")
    args = parser.parse_args(argv)
    first, second = load(args.a), load(args.b)
    left, right = sides(first), sides(second)
    archive = next((s for s in left + right if s.key == "ffd-android"), None)
    if archive:                                            # an i-mode chapter needs it to know its scenario
        left, right = sides(first, archive), sides(second, archive)
    if not left or not right:
        print("error: no game that FFOracle can compare in", " ".join(map(str, args.b if left else args.a)), file=sys.stderr)
        return 2
    try:
        comparison = Comparison(left[0], right[0])
    except ValueError as exc:
        print("error:", exc, file=sys.stderr)
        return 2
    print(f"A: {comparison.a.label}\nB: {comparison.b.label}")
    for part, _key, label, make, check in comparison.sections():
        if part in args.part:
            count = tally([check(p) for p in make()])
            print(f"{PARTS[part]:<15} {label:<34} " + ", ".join(f"{state or 'not comparable'} {count[state]}" for state in (*STATES, "") if count[state]), flush=True)
    if args.out:
        print(f"{write_differences(comparison, args.out, args.part, log=lambda _line: None)} files in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
