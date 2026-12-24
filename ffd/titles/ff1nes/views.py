"""The pages of Final Fantasy for the Famicom and the NES. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff1AiService, Ff1EventService
from .tables import Ff1Tables

GAME = Game("Final Fantasy", LABELS, {KEY: "a Final Fantasy cartridge file (.nes, Japan or USA)"}, game_of, Ff1Tables, Ff1EventService, Ff1AiService, export,
            sound_notes={KEY: "The 24 songs, read from the cartridge's own sound program and written as MIDI: two square waves and a triangle, two passes of the loop. "
                              "The three sounds of a battle are offered as WAV, each played once; the other sounds are made by the program where it needs them."},
            event_id="02X",
            usage_hint="Find every person and square that uses a thing, a person, a text, a formation or a map.",
            ai_note="Monsters of this game have no scripts. Each goes through its lists of spells and acts: this is the program's rule, with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Nes": KEY})
