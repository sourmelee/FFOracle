"""The pages of Final Fantasy II for the WonderSwan Color. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff2WscAiService, Ff2WscEventService
from .tables import Ff2WscTables

GAME = Game("Final Fantasy II", LABELS, {KEY: "a Final Fantasy II cartridge file for the WonderSwan Color (.wsc, Japan)"}, game_of, Ff2WscTables, Ff2WscEventService, Ff2WscAiService, export,
            sound_notes={KEY: "Songs are written as MIDI from the tracks of the console's four voices, each track once with its counted repeats, up to where it begins again. The waves they play are offered as WAV."},
            usage_hint="(a number; op: hexadecimal, such as 0f)",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Wsc": KEY})
