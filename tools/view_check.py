#!/usr/bin/env python3
"""Open every workbench view with your game files and report the ones that fail or stay blank.

    python tools/view_check.py --sp-dir Mobile/Scratchpads --obb Android/main.obb
    python tools/view_check.py --obb Android/main.obb --mobile --only "Data Browser" "Script Tools"
    python tools/view_check.py --title ff5.obb

Each view is opened after the files are loaded, as in normal use. A view is "blank" when every
list, table, text box and picture in it is empty. Views that need a chosen file (a save, a census) are
expected to be blank and are listed as such. ``--mobile`` switches views with a platform choice
to Mobile. A view of a game whose files you did not name is
skipped. Nothing is written except the optional ``--json`` report. Needs a display (on Linux
without one: ``xvfb-run -a python tools/view_check.py ...``). Exit code 1 when a view fails.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

#: views that show nothing until the user opens a file or starts a run
NEEDS_INPUT = {"SaveEditorTab", "CharacterWorkshopTab", "AndroidExportTab",
               "PortOutputTab", "BattleUIPortTab", "SpriteConverterTab", "TilesetGenealogyTab",
               "BscChecksTab", "BuildTab", "BattleCensusTab", "FFSmithBakeTab", "ObbToolsTab", "Ff5ExportTab", "DimensionsExportTab"}


def widgets(root):
    yield root
    for child in root.winfo_children():
        yield from widgets(child)


def content(view):
    """Number of filled lists, tables, text boxes and picture areas in a view."""
    from tkinter import Canvas, Listbox, Text, ttk
    filled = 0
    for w in widgets(view):
        if isinstance(w, ttk.Treeview):
            filled += bool(w.get_children())
        elif isinstance(w, Listbox):
            filled += bool(w.size())
        elif isinstance(w, Text):
            filled += bool(w.get("1.0", "end").strip())
        elif isinstance(w, Canvas):
            filled += any(w.type(item) == "image" for item in w.find_all())
    return filled


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--sp-dir", type=Path, help="folder with Mobile .sp scratchpads")
    p.add_argument("--obb", type=Path, help="Android .obb or a folder of extracted assets")
    p.add_argument("--title", type=Path, nargs="*", default=[], metavar="FILE",
                   help="archives, cartridges and discs of other games; recognised by their contents")
    p.add_argument("--jar", type=Path, help="Mobile .jar")
    p.add_argument("--only", nargs="*", metavar="LABEL", help="labels of the views to open")
    p.add_argument("--mobile", action="store_true", help="choose Mobile where a view offers a platform")
    p.add_argument("--wait", type=float, default=3.0, help="seconds each view may load (default 3)")
    p.add_argument("--json", type=Path, help="write the results here")
    a = p.parse_args(argv)

    from ffd.gui_core.app import FFDApp
    from ffd.ports.session import slot_label

    class CheckApp(FFDApp):
        def _maybe_auto_load_last_project(self):
            pass

    app, errors = CheckApp(), []
    app.report_callback_exception = lambda *exc: errors.append(
        "".join(traceback.format_exception(*exc)).strip().splitlines()[-1])

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.update()
            time.sleep(0.01)

    if a.sp_dir:
        for sp in sorted(a.sp_dir.glob("*.sp")):
            app.data.set_sp(slot_label(sp.stem), str(sp))
    for kind in ("jar", "obb"):
        if getattr(a, kind):
            app.data.set_archive(kind, str(getattr(a, kind)))
    for path in a.title:
        app.data.set_archive("obb", str(path))
    pump(0.5)

    from ffd.gui_core import editions, registry
    loaded = {e.family for e in editions.EDITIONS if e.loaded(app.data)}
    rows = []
    for cls in app.TAB_ORDER:
        label = app._label(cls)
        if a.only and label not in a.only:
            continue
        entry, _page, family = registry.find(cls)
        if family not in {None, *loaded} or any(e.family == family and not entry.needs <= e.capabilities for e in editions.EDITIONS):
            continue                                        # of a game that is not loaded, or a page its edition does not offer
        errors.clear()
        start = time.monotonic()
        view = app.open_view(cls)
        built = time.monotonic() - start
        if view is not None and a.mobile and hasattr(view, "platform"):
            view.platform.set("Mobile")
            view.on_data_change()
        pump(a.wait)
        filled = content(view) if view is not None else 0
        state = ("failed" if view is None or errors else "ok" if filled else
                 "needs input" if cls.__name__ in NEEDS_INPUT or cls.__name__.endswith("ExtractTab") else "blank")
        rows.append({"view": label, "class": cls.__name__, "state": state, "filled": filled,
                     "open_seconds": round(built, 2), "errors": list(dict.fromkeys(errors))})
        print(f"{state:<12} {built:6.2f} s  {label}" + "".join(f"\n    {e}" for e in rows[-1]["errors"]),
              flush=True)
    if a.json:
        a.json.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    bad = [r["view"] for r in rows if r["state"] in ("failed", "blank")]
    print(f"{len(rows) - len(bad)} of {len(rows)} views fine" + (f"; check: {', '.join(bad)}" if bad else ""))
    app.destroy()
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
