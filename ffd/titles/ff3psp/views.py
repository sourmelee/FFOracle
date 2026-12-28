"""The pages of Final Fantasy III for PSP: the shared ones of ``titles.rom_pages`` with what the Nintendo DS entry changes in them. No pages for battle: the
program is closed, and the rules are proved for the cartridge only."""
from __future__ import annotations

from ..ff3nds.tables import Ff3NdsTables
from ..ff3nds.views import UNREAD, Numbered, OpensThings
from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff3PspAiService, Ff3PspEventService

GAME = Game("Final Fantasy III", LABELS, {KEY: "the disc of Final Fantasy III for PSP (.chd, USA)"}, game_of, Ff3NdsTables, Ff3PspEventService, Ff3PspAiService, export,
            usage_hint="(a number or a name; a flag of bank b: b x 10000 + its number, boxes are bank 1; op: hexadecimal)",
            ai_note=Ff3PspAiService.note,
            sound_notes={KEY: "Songs of the 3D game (def) and of the Famicom (bit), titles from the disc's gallery: ATRAC3plus (.at3), for a player that knows it. Short sounds: WAV."})
make_pages(globals(), GAME, {"Psp": KEY})


class PspMapTab(OpensThings, PspMapTab):                   # noqa: F821 (made by make_pages)
    __doc__ = PspMapTab.__doc__                            # noqa: F821


class PspBrowserTab(PspBrowserTab):                        # noqa: F821
    __doc__ = PspBrowserTab.__doc__                        # noqa: F821
    UNREAD_NOTE = UNREAD


class PspTextTab(Numbered, PspTextTab):                    # noqa: F821
    __doc__ = PspTextTab.__doc__                           # noqa: F821
