"""The workbench pages of Final Fantasy IV with the Interlude on the PSP (``PspMapTab``, ...)."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, LANGUAGES, game_of
from .scripts import PspAiService, PspEventService
from .data import PspTables

GAME = Game("Final Fantasy IV", LABELS, {KEY: "the disc of Final Fantasy IV: The Complete Collection for PSP (.chd, USA)"},
            game_of, PspTables, PspEventService, PspAiService, export,
            sound_notes={KEY: "Recordings of both games as the disc holds them (ATRAC3plus, .at3): the new arrangement, then the one of the Super Famicom. FFOracle cannot play them; save one and open it in a player that can."},
            usage_hint="(a number; dialogue: the number of a text; op: hexadecimal, such as 7f)", languages={KEY: LANGUAGES},
            ai_note="which script a monster runs is written in the program of the disc, which is locked; the scripts themselves are in the list of events")
make_pages(globals(), GAME, {"Psp": KEY})
