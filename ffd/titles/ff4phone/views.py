"""The workbench pages of the phone versions (``Ff4PhoneMapTab``, ``AfterYearsMapTab``, ...)."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import LABELS, choose_view, game_of
from .scripts import PhoneAiService, PhoneEventService
from .tables import PhoneTables

NOTE = "Songs and sounds of the i-mode version as MIDI, with the titles in the files. The S!-appli version has the same songs in a format that is not read."
GAME = Game("Final Fantasy IV", LABELS, {"ff4-phone": "a dump of Final Fantasy IV for phones (the .jar of the S!-appli version, or an i-mode scratchpad, .sp)",
                                         "ff4ay-phone": "a dump of The After Years for phones (an i-mode scratchpad, .sp)"},
            game_of, PhoneTables, PhoneEventService, PhoneAiService, export, sound_notes=dict.fromkeys(LABELS, NOTE),
            usage_hint="(a number; op: hexadecimal, such as 50)", ai_note="what a monster does in its turn, then its answer to an attack", choose=choose_view)
make_pages(globals(), GAME, {"Ff4Phone": "ff4-phone", "AfterYears": "ff4ay-phone"})
