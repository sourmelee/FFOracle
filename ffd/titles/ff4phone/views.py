"""The workbench pages of the phone versions (``Ff4PhoneMapTab``, ``AfterYearsMapTab``, ...) and of The After Years on the PSP disc, which keeps the files of the phone version."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import LABELS, choose_view, game_of
from .scripts import PhoneAiService, PhoneEventService
from .tables import PhoneTables

NOTE = "Songs and sounds of the i-mode version as MIDI, with the titles in the files. The S!-appli version has the same songs in a format that is not read."
PSP_NOTE = "Recordings of both games as the disc holds them (ATRAC3plus, .at3): the new arrangement, then the one of the Super Famicom. FFOracle cannot play them; save one and open it in a player that can."
GAME = Game("Final Fantasy IV", LABELS, {"ff4-phone": "a dump of Final Fantasy IV for phones (the .jar of the S!-appli version, or an i-mode scratchpad, .sp)",
                                         "ff4ay-phone": "a dump of The After Years for phones (an i-mode scratchpad, .sp)",
                                         "ff4ay-psp": "the disc of Final Fantasy IV: The Complete Collection for PSP (.chd, USA)"},
            game_of, PhoneTables, PhoneEventService, PhoneAiService, export, sound_notes={**dict.fromkeys(LABELS, NOTE), "ff4ay-psp": PSP_NOTE},
            usage_hint="(a number; op: hexadecimal, such as 50)", ai_note="what a monster does in its turn, then its answer to an attack", choose=choose_view)
make_pages(globals(), GAME, {"Ff4Phone": "ff4-phone", "AfterYears": "ff4ay-phone", "AfterYearsPsp": "ff4ay-psp"})
