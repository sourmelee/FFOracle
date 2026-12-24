"""The pages of Final Fantasy II for the Famicom. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff2AiService, Ff2EventService
from .tables import Ff2Tables

GAME = Game("Final Fantasy II", LABELS, {KEY: "a Final Fantasy II cartridge file (.nes, Japan)"}, game_of, Ff2Tables, Ff2EventService, Ff2AiService, export,
            sound_notes={KEY: "The 31 songs, read from the cartridge's own sound program and written as MIDI: two square waves and a triangle, two passes of the loop. "
                              "The 29 sounds of a battle are offered as WAV, each played once."},
            event_id="02X",
            usage_hint="Find every person and scene that uses a thing, a person (flag), a text, a formation or a step.",
            ai_note="Monsters of this game have no scripts. Each draws one of eight acts: this is the program's rule, with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Nes": KEY})
