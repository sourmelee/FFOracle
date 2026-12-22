"""Command line of FFOracle: the window without arguments, otherwise one headless command."""

from __future__ import annotations

import sys

from . import __version__


def _bake_ffsmith_cli(argv):
    """Handle --bake-ffsmith <out_dir> [--obb PATH | --proper DIR] [--limit N] [--only KEY]."""
    from .android_export.ffsmith_bake import bake
    idx = argv.index("--bake-ffsmith")
    rest = argv[idx + 1:]
    usage = ("usage: python fforacle.py --bake-ffsmith <out_dir> "
             "[--obb PATH | --proper DIR] [--limit N] [--only KEY]")
    if not rest or rest[0].startswith("--"):
        print(usage, file=sys.stderr)
        return 2
    out_dir = rest[0]
    def get_opt(name):
        return rest[rest.index(name) + 1] if name in rest else None
    obb = get_opt("--obb")
    proper = get_opt("--proper")
    limit = get_opt("--limit")
    only = get_opt("--only")
    if obb is None and proper is None:
        print("error: provide --obb PATH or --proper DIR", file=sys.stderr)
        return 2
    man = bake(obb_path=obb, out_dir=out_dir, proper_dir=proper,
               limit=int(limit) if limit else None, only=only)
    print("Baked %d maps, %d tilesheets -> %s"
          % (len(man["maps"]), len(man["tilesheets"]), out_dir))
    return 0


def main():
    """Entry point: dispatch to a headless CLI if requested, else launch GUI."""
    argv = sys.argv[1:]
    if "--version" in argv or "-V" in argv:
        print(f"FFOracle v{__version__}")
        sys.exit(0)
    from .android_export.cli import is_android_cli, run as _run_android_cli
    if is_android_cli(argv):
        sys.exit(_run_android_cli(argv))
    if "--pack-obb" in argv:
        idx = argv.index("--pack-obb")
        rest = argv[idx+1:]
        if len(rest) < 2:
            print("usage: python fforacle.py --pack-obb <input-folder> <output.obb>",
                  file=sys.stderr)
            sys.exit(2)
        in_folder, out_obb = rest[0], rest[1]
        from .containers.obb import folder_to_obb
        n = folder_to_obb(in_folder, out_obb)
        print(f"Packed {in_folder!r} -> {out_obb!r} ({n:,} bytes)")
        sys.exit(0)
    # Bake an FFSmith engine asset bundle from the Android OBB. The engine
    # consumes these directly; see Engine/docs/ASSET_PIPELINE.md.
    if "--bake-ffsmith" in argv:
        sys.exit(_bake_ffsmith_cli(argv))
    cli_flags = {"--compare", "--list-kinds", "--sp", "--obb", "--apk",
                 "--raw", "--show-identical", "--link-id"}
    if any(a in cli_flags or a.startswith("--compare=") for a in argv):
        from .comparison import run_cli
        sys.exit(run_cli(argv))

    from .gui_stub import HAS_GUI
    if not HAS_GUI:
        print("ERROR: Tkinter and/or PIL.ImageTk are not available; the GUI "
              "cannot start. Parser modules in `ffd.*` still import fine for "
              "headless analysis.", file=sys.stderr)
        sys.exit(1)
    print(f"FFOracle v{__version__} -- starting GUI...")
    from .gui_core.app import FFDApp
    FFDApp().mainloop()
