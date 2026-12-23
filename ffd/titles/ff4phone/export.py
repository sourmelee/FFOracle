"""Exports the phone versions to a folder: tables, text, scripts, pictures, maps, songs. What is shown (one dump, or all joined) is exported."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import Part, write_parts
from ..rom_common import write_csv
from .data import VARIANT, PhoneGame
from .pictures import KINDS
from .scripts import PhoneAiService, PhoneEventService


def _text(game):
    for label, make in game.texts().items():
        name = "".join(c if c.isalnum() else "_" for c in label.lower().replace(": ", "_"))
        yield f"text/{name}.csv", lambda p, m=make: write_csv(p, m())


def _file(number):
    return f"map{number % VARIANT:04d}" + chr(97 + number // VARIANT) * bool(number // VARIANT)


def _scripts(game):
    yield from rom_export.events(PhoneEventService(game), lambda _group, n: _file(n))
    yield from rom_export.monster_scripts(PhoneAiService(game))


def _maps(game):
    for path, write in rom_export.maps(game):
        stem = Path(path).stem
        yield (f"maps/{_file(int(stem[3:]))}.png" if stem.startswith("map") else path), write


def _pictures(game):
    for kind in KINDS:
        for p in game.pictures(kind):
            yield f"pictures/{kind}/{p.key}.png", lambda path, make=p.make: make().save(path)


PARTS = {k: v for k, v in rom_export.parts(_text, _scripts).items() if k != "samples"}
PARTS["maps"] = Part(PARTS["maps"].label, PARTS["maps"].default, _maps)
PARTS["pictures"] = Part(PARTS["pictures"].label, PARTS["pictures"].default, _pictures)
PARTS["music"] = Part("Songs and sounds of the i-mode version (MIDI)", True, rom_export.music)


def export(game: PhoneGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
