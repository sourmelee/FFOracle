"""The workbench pages of Final Fantasy IV for SNES and PlayStation (``SnesMapTab``, ``PsxMapTab``, ...)."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import LABELS, game_of
from .scripts import RomAiService, RomEventService
from .tables import RomTables

GAME = Game("Final Fantasy IV", LABELS, {"ff4-snes": "a Final Fantasy IV cartridge file (.sfc; Japan, Easy Type, or USA as Final Fantasy II)",
                                        "ff4-psx": "the Final Fantasy IV disc of Final Fantasy Chronicles (.chd, USA)"},
            game_of, RomTables, RomEventService, RomAiService, export,
            sound_notes={"ff4-psx": "Recordings (WAV) under the numbers of the cartridge's songs, with their loops; then the tones of the sound effects."},
            usage_hint="(a number; dialogue: 0 to 511, third bank from 512 on; op: hexadecimal, such as ec)",
            ai_note="what a monster does in its turns, then its answers; the first condition that holds decides, a script goes on where it stopped")
make_pages(globals(), GAME, {"Snes": "ff4-snes", "Psx": "ff4-psx"})
