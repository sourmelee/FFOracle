"""The lost phone chapters, made from the user's own files: Android's ``main.obb`` and the chapter dumps that are left.

One call does all: finds out which dump is which, arranges the four songs that no phone file has, builds the nine lost chapters and the
dumped ones "with doors" for visits from the Finale, and writes ``report.json`` and ``README.txt`` beside them. The files are new work
after Android's data; they hold game data and belong to whoever owns the sources.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from . import chapter as C
from . import files, language, packs, songs, switch

NAMES = {**C.LOST, **C.DUMPED}
#: the story dumps; with doors, the Finale visits them
STORY = (0, 3, 4, 5)
#: one of these is needed: the magic of the Prologue's dump is an older list
LATER = (3, 4, 5, 15)
README = """Final Fantasy Legends: rebuilt chapters

Made by FFOracle {version} from your own files. New work after the Android
version (Final Fantasy Dimensions) in the format of the i-mode version; these
are not recovered originals.

THE LOST CHAPTERS
02_Dragoon  06_Memorist  07_Dancer  08_Paladin  09_Ninja  10_Dusk
11_Finale_1  12_Finale_2  14_Ending

VISITS FROM THE FINALE
Files named "with_doors" are the dumped chapters with the doors that the Finale
needs. Use them only for that, and play these chapters from your own dumps.

HOW TO USE THEM
- Keep all .sp files in ONE folder. A door to a chapter whose file is missing
  stays closed. Finale 1 needs at least 04_Chapter4_with_doors.sp.
- Play them with FFTrainman 0.0.37 or later. They are larger than the 800,000
  bytes of a phone.
- A chapter starts from the clear save of the one before it. Dusk asks for two
  saves, one of each side.

WHAT IS NOT ORIGINAL
- report.json lists every stand-in and draft picture, every approved drawing
  and every converted effect, chapter by chapter.
- Songs 9, 10, 14 and 20 are new arrangements.
- Rooms can be a few cells wider than they were on the phone.

ENGLISH
english.ftlang holds the texts of the Android version for this game: story,
names, menus, battles. Keep it in the same folder and choose English under
Options in FFTrainman (0.0.39 or later).

These files hold game data: do not share them.
"""


class Stopped(Exception):
    """The user asked to stop."""


def file_name(s: C.Sources, scenario: int) -> str:
    return f"{scenario:02d}_{NAMES[scenario].replace(' ', '_')}{'_with_doors' if scenario in s.phone else ''}.sp"


def write(s: C.Sources, scenario: int, out: Path, values: str = "phone", ledger=None, log: Callable[[str], None] = print) -> dict:
    """Builds one chapter into ``out``; its row of ``report.json``."""
    built = C.build(s, scenario, values, ledger=ledger or switch.Originals())
    raw, over = C.scratchpad(s, built)
    name = file_name(s, scenario)
    part = out / (name + ".part")
    part.write_bytes(raw)                                                                         # a build that is stopped leaves no half file
    part.replace(out / name)
    listed = lambda rows: {k: sorted(map(str, v)) for k, v in rows.items() if v}                  # noqa: E731
    count: Dict[str, int] = {}
    for v in built.maps.values():
        key = "a dumped map that looks alike" if v.startswith("map ") else v
        count[key] = count.get(key, 0) + 1
    log(f"{name}: {len(built.maps)} maps, {len(raw):,} bytes" + (f" - {over:,} over what a phone holds: for FFTrainman only" if over else ""))
    for word, rows in (("stand-ins", built.stand_ins), ("placeholders", built.placeholders)):
        for k, v in rows.items():
            log(f"  {word}, {k}: {len(v)}")
    return {"file": name, "bytes": len(raw), "over the phone's size": over, "maps": len(built.maps), "maps from": count,
            "conversion": dict(sorted(built.report.items())), "stand-ins, not approved": listed(built.stand_ins), "placeholders": listed(built.placeholders),
            "approved pictures": listed(built.approved), "missing": {k: v for k, v in built.missing.items() if v}}


def reviewed() -> dict:
    """The character sheets that were accepted in this installation's Character review, where there are any."""
    from ..recreation.remaster import CHARACTERS, LOCAL
    here = (LOCAL / "characters.json").is_file() and (LOCAL / "reviews").is_dir() and CHARACTERS.is_dir()
    return {"accepted": LOCAL, "accepted_pictures": CHARACTERS} if here else {}


def arranged(android) -> Dict[int, bytes]:
    """The songs that no phone file has, from Android's chiptunes."""
    return {n: songs.transcribe(android[f"sndc0_{n}.dat"], n)[0] for n in songs.NEEDED if f"sndc0_{n}.dat" in android}


def texts(obb, dumps, out, jar=None, code: str = "en", log: Callable[[str], None] = print, android=None, phone=None) -> Path:
    """The language pack for FFTrainman, from Android's texts. Needs some seconds."""
    from ..containers.obb import load_obb_as_dict
    android = android or load_obb_as_dict(str(obb), mode="raw")
    found = language.entries(android, phone if phone is not None else files.load_dumps(dumps), jar, code, counted := {})
    path = Path(out) / {"en": "english", "fr": "french"}[code]
    path = path.with_suffix(".ftlang")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(language.write(found, code))
    log(f"{path.name}: {len(found):,} texts. " + ", ".join(f"{name} {a} of {a + b}" for name, (a, b) in counted.items()))
    return path


def rebuild(obb, dumps, out, jar=None, scenarios: Optional[Sequence[int]] = None, effort: int = 0, own_songs: Optional[Dict[int, bytes]] = None,
            accepted=None, accepted_pictures=None, log: Callable[[str], None] = print,
            progress: Callable[[int, int, str], None] = lambda done, of, name: None, stop: Callable[[], bool] = lambda: False) -> List[Path]:
    """Every lost chapter and, for the doors of the Finale, every dumped one. ``dumps``: a folder or files, under any name.
    ``progress(done, of, name)`` is called before each chapter and at the end; ``stop()`` is asked there too."""
    out, begun = Path(out), time.time()
    found = files.find_dumps(dumps)
    if not found:
        raise FileNotFoundError("No chapter dump found. Choose the folder with your .sp files (Chapter1.sp and so on, 800,064 bytes each).")
    if not any(g in found for g in LATER):
        raise FileNotFoundError("Chapter 1 alone is not enough: its magic list is an older one. Add the dump of Chapter 3, 4, 5 or the Gladiators' Hall.")
    log("Dumps: " + ", ".join(f"{C.DUMPED.get(g, 'ChapterOnline')} ({p.name})" for g, p in found.items()))
    absent = [C.DUMPED[g] for g in (*STORY, 15) if g not in found]
    if absent:
        log(f"Not there: {', '.join(absent)}. More pictures and texts will be Android's.")
    progress(0, 1, "reading your files")
    s = files.load(list(found.values()), obb, jar, True, accepted, accepted_pictures)
    if s.pictures:
        log(f"Character sheets accepted in the review: {len(s.pictures)}")
    s.world = True
    s.songs.update(arranged(s.android))
    s.songs.update(own_songs or {})
    wanted = [g for g in (scenarios if scenarios is not None else [*C.LOST, *(g for g in STORY if g in s.phone)])]
    out.mkdir(parents=True, exist_ok=True)
    before, packs.EFFORT = packs.EFFORT, effort
    rows, made = {}, []
    try:
        for i, g in enumerate(wanted):
            if stop():
                raise Stopped
            progress(i, len(wanted), NAMES[g])
            rows[g] = write(s, g, out, log=log)
            made.append(out / rows[g]["file"])
    finally:
        packs.EFFORT = before
    texts(obb, dumps, out, jar, log=log, android=s.android, phone={g: (s.before[g], s.phone[g]) for g in s.phone})
    from .. import __version__
    (out / "report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "README.txt").write_text(README.format(version=__version__), encoding="utf-8")
    progress(len(wanted), len(wanted), "done")
    for get in (getattr(s, "approved", None), getattr(s, "draft", None)):                         # a recipe may need the jar or a dump that is not there
        for stem, why in sorted(getattr(get, "failed", {}).items()):
            log(f"picture {stem} not made from its recipe: {why}")
    log(f"{len(made)} files in {out} after {time.time() - begun:.0f} seconds.")
    return made
