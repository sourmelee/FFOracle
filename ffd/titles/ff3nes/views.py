"""The pages of Final Fantasy III for the Famicom. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from .data import KEY, LABELS, game_of
from . import export
from .scripts import Ff3AiService, Ff3EventService
from .tables import Ff3Tables

GAME = Game("Final Fantasy III", LABELS, {KEY: "a Final Fantasy III cartridge file (.nes, Japan)"}, game_of, Ff3Tables, Ff3EventService, Ff3AiService, export,
            sound_notes={KEY: "The 65 songs, read from the cartridge's own sound program and written as MIDI: two square waves, a triangle and noise, two passes of the loop. "
                              "The 97 sound effects are offered as WAV, each played once."},
            usage_hint="Find every scene, person or square that uses a thing, a flag, a text or a command.",
            ai_note="Monsters of this game have no scripts. The program decides for each in turn: this is its rule, with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Nes": KEY})
