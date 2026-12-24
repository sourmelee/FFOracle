"""The pages of Final Fantasy IV for the WonderSwan Color. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import WscAiService, WscEventService
from .tables import WscTables

GAME = Game("Final Fantasy IV", LABELS, {KEY: "a Final Fantasy IV cartridge file for the WonderSwan Color (.wsc, Japan)"}, game_of, WscTables, WscEventService, WscAiService, export,
            sound_notes={KEY: "Songs from 151 on are music, those below sounds: each written as MIDI from the tracks of the console's four voices. The 106 waves they play are offered as WAV."},
            usage_hint="(a number; op: hexadecimal, such as 6e)",
            ai_note="a turn and, for some, an answer to being hit; a jump names the place it goes to")
make_pages(globals(), GAME, {"Wsc": KEY})
