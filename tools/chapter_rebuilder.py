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


def self_test() -> int:
    """For packed programs: is everything there that a run needs?"""
    from ffd.bridge import files, rebuild, songs, window                                        # noqa: F401
    from ffd.ports.model import load_portset
    from ffd.titles.ffsentinel import tool
    import numpy
    counts = [len(load_portset(files.DATA / name).items) for name in ("approved_ports.json", "palette_shape_candidates.json")]
    beside = ROOT / "ffd" / "sprites" / "mappings" / "character_main.json" if not hasattr(sys, "_MEIPASS") else Path(sys._MEIPASS) / "ffd/sprites/mappings/character_main.json"
    ok = beside.is_file() and min(counts) > 100 and len(files.titles()) >= 5 and (files.DATA / "custom_palettes.json").is_file() and hasattr(tool("mfi"), "Song") and (files.DATA / "phone_texts.json").is_file()
    try:
        import soundfile
        import io
        b = io.BytesIO()
        soundfile.write(b, numpy.zeros((4410, 2), "float32"), 44100, format="OGG", subtype="VORBIS")
        ok = ok and abs(len(songs._samples(b.getvalue())) - 2205) < 2
    except (ImportError, OSError) as e:
        print(f"soundfile: {e}")
        ok = False
    print("self-test: " + ("ok" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--obb", help="your Android main.obb")
    p.add_argument("--dumps", help="the folder with your .sp dumps, under any name")
    p.add_argument("--out", help="folder for the rebuilt chapters")
    p.add_argument("--jar", help="the phone's jar (a few more pictures)")
    p.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--accepted", help="character sheets accepted in FFOracle's review (local/recreation/remaster), with --run")
    p.add_argument("--accepted-pictures", help="the folder of pictures that was reviewed")
    p.add_argument("--only", help="scenario numbers with commas, with --run (2, 6, 7, 8, 9, 10, 11, 12, 14; 0, 3, 4, 5 with doors)")
    p.add_argument("--texts", action="store_true", help="with --run: only the English texts")
    p.add_argument("--run", action="store_true", help="work at once, without a window")
    args = p.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.run:
        return window({k: getattr(args, k) for k in ("obb", "dumps", "out", "jar")})
    if not (args.obb and args.dumps and args.out):
        p.error("--run needs --obb, --dumps and --out")
    if bool(args.accepted) != bool(args.accepted_pictures):
        p.error("--accepted and --accepted-pictures belong together")
    from ffd.bridge import rebuild
    try:
        if args.texts:
            rebuild.texts(args.obb, args.dumps, args.out, args.jar)
            return 0
        rebuild.rebuild(args.obb, args.dumps, args.out, args.jar, [int(x) for x in args.only.split(",")] if args.only else None,
                        accepted=args.accepted, accepted_pictures=args.accepted_pictures, progress=lambda i, n, name: print(f"[{i}/{n}] {name}", flush=True))
    except (OSError, ValueError) as e:
        print(f"This did not work: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
