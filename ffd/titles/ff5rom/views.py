"""The workbench pages of Final Fantasy V for SNES, Advance and PlayStation (``SnesMapTab``, ...)."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import LABELS, game_of
from .scripts import RomAiService, RomEventService
from .tables import RomTables

GAME = Game("Final Fantasy V", LABELS, {"ff5-snes": "a Final Fantasy V cartridge file (.sfc)",
                                        "ff5-gba": "a Final Fantasy V Advance file (.gba, USA)",
                                        "ff5-psx": "the Final Fantasy V disc of Anthology (.chd, USA)"},
            game_of, RomTables, RomEventService, RomAiService, export,
            sound_note={"ff5-psx": " Recorded streams of the disc are not listed."})
make_pages(globals(), GAME, {"Snes": "ff5-snes", "Gba": "ff5-gba", "Psx": "ff5-psx"})
