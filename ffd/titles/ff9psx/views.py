"""The pages of Final Fantasy IX for PlayStation. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff9AiService, Ff9EventService
from .tables import Ff9Tables

GAME = Game("Final Fantasy IX", LABELS, {KEY: "a disc of Final Fantasy IX for PlayStation (.chd, USA), or all four"}, game_of, Ff9Tables, Ff9EventService, Ff9AiService, export,
            sound_notes={KEY: "The songs as MIDI, a track for each channel; the waves of every set and the long waves of the fields as WAV; the sounds, which are short songs, as MIDI. The four discs "
                              "together have 113 songs and 1,060 sounds. The game stores no titles; each song shows the fields whose scripts name it."},
            usage_hint="Find every script that leads to a field, begins a battle or hands out a thing.",
            ai_note="the script of a battle: what each monster does at its turn, when struck, and when it falls")
make_pages(globals(), GAME, {"Psx": KEY})
