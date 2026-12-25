"""Rebuild the lost chapters of Final Fantasy Legends from your own files, in a small window or without one.

    python tools/chapter_rebuilder.py                                              # the window
    python tools/chapter_rebuilder.py --obb main.obb --dumps Scratchpads --out Rebuilt   # the window, filled in
    python tools/chapter_rebuilder.py --run --obb main.obb --dumps Scratchpads --out Rebuilt   # no window

The same work as ``tools/bridge.py rebuild`` and FFOracle's page Ports > Lost chapters. FFTrainman's packages carry it as one program.
Your files are only read. What comes out holds game data: do not share it.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def window(values) -> int:
    try:
        import tkinter as tk
        from ffd.bridge.window import RebuildPane
        from ffd import theme
        root = tk.Tk()
        theme.apply(root, "light")
    except Exception as e:                                                                       # no Tk, or TclError: no display
        print(f"No window here ({e}). Use --run.", file=sys.stderr)
        return 2
    root.title("Rebuild the lost chapters")
    root.geometry("860x620")
    pane = RebuildPane(root, values)
    pane.pack(fill="both", expand=True)
    root.protocol("WM_DELETE_WINDOW", lambda: pane.may_close() and root.destroy())
    root.mainloop()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--obb", help="your Android main.obb")
    p.add_argument("--dumps", help="the folder with your .sp dumps, under any name")
    p.add_argument("--out", help="folder for the rebuilt chapters")
    p.add_argument("--jar", help="the phone's jar (a few more pictures)")
    p.add_argument("--run", action="store_true", help="work at once, without a window")
    args = p.parse_args(argv)
    if not args.run:
        return window({k: getattr(args, k) for k in ("obb", "dumps", "out", "jar")})
    if not (args.obb and args.dumps and args.out):
        p.error("--run needs --obb, --dumps and --out")
    from ffd.bridge import rebuild
    try:
        rebuild.rebuild(args.obb, args.dumps, args.out, args.jar, progress=lambda i, n, name: print(f"[{i}/{n}] {name}", flush=True))
    except (OSError, ValueError) as e:
        print(f"This did not work: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
