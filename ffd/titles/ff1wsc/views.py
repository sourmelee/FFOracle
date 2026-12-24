"""The pages of Final Fantasy for the WonderSwan Color. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff1WscAiService, Ff1WscEventService
from .tables import Ff1WscTables

GAME = Game("Final Fantasy", LABELS, {KEY: "a Final Fantasy cartridge file for the WonderSwan Color (.wsc, Japan)"}, game_of, Ff1WscTables, Ff1WscEventService, Ff1WscAiService, export,
            sound_notes={KEY: "Songs 0 to 61 are music, those from 62 on sounds: each written as MIDI from the tracks of the console's four voices, with its counted repeats, up to where it begins again. The waves they play are offered as WAV."},
            usage_hint="(a number; op: hexadecimal, such as 2d)",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Wsc": KEY})
