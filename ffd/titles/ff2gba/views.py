"""The pages of Final Fantasy II for Game Boy Advance. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff2GbaAiService, Ff2GbaEventService
from .tables import Ff2GbaTables

GAME = Game("Final Fantasy II", LABELS, {KEY: "the cartridge Final Fantasy I & II: Dawn of Souls (.gba, USA)"}, game_of, Ff2GbaTables, Ff2GbaEventService, Ff2GbaAiService, export,
            sound_notes={KEY: "The songs of this game, then those that no older version has, then the sounds, which both games of the cartridge share. Each is written as MIDI; the waves they play are offered as WAV."},
            usage_hint="(a number; op: hexadecimal, such as 0f)",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Gba": KEY})
