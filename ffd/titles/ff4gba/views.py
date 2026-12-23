"""The workbench pages of Final Fantasy IV Advance (``GbaMapTab``, ...)."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import LABELS, game_of
from .scripts import AdvanceAiService, AdvanceEventService
from .tables import AdvanceTables

GAME = Game("Final Fantasy IV", LABELS, {"ff4-gba": "a Final Fantasy IV Advance file (.gba, USA)"},
            game_of, AdvanceTables, AdvanceEventService, AdvanceAiService, export,
            sound_notes={"ff4-gba": "Songs and sounds as MIDI, samples as WAV. Titles are the game's own list; three songs only have the developers' name."},
            usage_hint="(a number; dialogue: the number of a text; op: hexadecimal, such as 7f)",
            ai_note="what a monster does in a turn, and from the line marked 'when hit' on its answer to a hit; numbers in front are places in the script, which jumps name")
make_pages(globals(), GAME, {"Gba": "ff4-gba"})
