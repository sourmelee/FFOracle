"""Exports Final Fantasy IV of the PSP disc to a folder: text, scripts, pictures, maps, recordings."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .. import rom_export
from ..parts import write_parts
from ..rom_common import write_csv
from .data import LANGUAGES, PspGame
from .scripts import BLOCK, PspAiService, PspEventService


def _text(game):
    for label, make in game.texts().items():
        yield f"text/{label.lower().replace(': ', '_').replace(',', '').replace(' ', '_')}.csv", lambda p, m=make: write_csv(p, [list(r) for r in m()], LANGUAGES)


def _scripts(game):
    yield from rom_export.events(PspEventService(game), lambda _group, n: f"all/scripts{n * BLOCK:04d}")


PARTS = rom_export.parts(_text, _scripts)


def export(game: PspGame, folder: Path, parts: Iterable[str], log=print, stopped=lambda: False) -> int:
    """Write the chosen parts below ``folder``; returns the number of files written."""
    return write_parts(PARTS, game, folder, parts, log, stopped)
