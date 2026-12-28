"""The pages of Final Fantasy VIII for PlayStation. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff8AiService, Ff8EventService
from .tables import Ff8Tables

GAME = Game("Final Fantasy VIII", LABELS, {KEY: "a disc of Final Fantasy VIII for PlayStation (.chd, USA), or all four"}, game_of, Ff8Tables, Ff8EventService, Ff8AiService, export,
            sound_notes={KEY: "The 98 songs as MIDI, a track for each channel; the 6,044 waves as WAV: sets 0 and 5 are always there, a song brings its own, sets 800 on are those of the fields' sounds; "
                              "the 146 sounds of the game, which are short songs, as MIDI. The game stores no titles; each song shows where the scripts load it by its number."},
            usage_hint="Find every script that leads to a field.",
            ai_note="five scripts for each monster: at the start, on its turn, when hit, when it dies, after a blow")
make_pages(globals(), GAME, {"Psx": KEY})
