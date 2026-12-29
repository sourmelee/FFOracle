"""The pages of Final Fantasy VII for PlayStation. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff7AiService, Ff7EventService
from .tables import Ff7Tables

GAME = Game("Final Fantasy VII", LABELS, {KEY: "a disc of Final Fantasy VII for PlayStation (.chd, USA), or all three"}, game_of, Ff7Tables, Ff7EventService, Ff7AiService, export,
            sound_notes={KEY: "The songs of the fields, the world and the small games as MIDI, a track for each of up to 24 channels; the instruments as WAV; the 721 sounds, "
                              "which are short songs, as MIDI. The game stores no titles; each song shows where it is heard."},
            usage_hint="Find every script that gives an item or a Materia, begins a battle, opens a shop, leads to a field or asks for a saved byte.",
            ai_note="what a monster does each turn, and what it answers to; characters have scripts of the same kind")
make_pages(globals(), GAME, {"Psx": KEY})
