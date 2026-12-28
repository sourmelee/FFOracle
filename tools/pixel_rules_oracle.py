#!/usr/bin/env python3
"""pixel_rules_oracle.py — the rules of battle of the Pixel Remasters beside the ORIGINAL routines of the Steam programs.

Research/verification tool, the Pixel Remaster counterpart of the ARM oracles (see ``docs/development/pixel_rules_oracle.md``). The rules are
FFSentinel's ``pr_rules.py`` (plain functions of numbers and lists), copied by ``tools/ffsentinel_sync.py``; this launcher only finds them.

    python tools/pixel_rules_oracle.py replay                       # every rule against the kept cases: no game, no emulator
    python tools/pixel_rules_oracle.py GAME_FOLDER                  # every rule of that game beside the routine of YOUR program, 300 cases
    python tools/pixel_rules_oracle.py GAME_FOLDER --cases 3000 --only attack
    python tools/pixel_rules_oracle.py GAME_FOLDER --tell 17        # one case: in, out, and the makers' own notes as the routine writes them

``GAME_FOLDER`` is the folder that Steam installed (``FINAL FANTASY II PR``). Running a routine needs the optional ``unicorn`` (>= 2);
``replay`` needs nothing. The program is mapped at run time and never stored; the kept cases hold only made-up inputs and the answers.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ffd.titles.ffsentinel import tool  # noqa: E402


def main(argv=None) -> int:
    rules = tool("pr_rules")
    old = sys.argv
    sys.argv = [old[0]] + list(sys.argv[1:] if argv is None else argv)
    try:
        return rules.main()
    finally:
        sys.argv = old


if __name__ == "__main__":
    raise SystemExit(main())
