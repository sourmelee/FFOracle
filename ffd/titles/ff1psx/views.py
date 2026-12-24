"""The pages of Final Fantasy for PlayStation. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff1PsxAiService, Ff1PsxEventService
from .tables import Ff1PsxTables

GAME = Game("Final Fantasy", LABELS, {KEY: "the disc of Final Fantasy Origins for PlayStation (.chd, USA)"}, game_of, Ff1PsxTables, Ff1PsxEventService, Ff1PsxAiService, export,
            sound_notes={KEY: "The songs keep the numbers of the WonderSwan Color; the sounds follow. Each is written as MIDI from the disc's own sequence. The waves of the banks they play are offered as WAV."},
            usage_hint="(a number; op: hexadecimal, such as 2d)",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Psx": KEY})
