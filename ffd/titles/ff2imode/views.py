"""The pages of Final Fantasy II for i-mode phones. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..imode import FF2, LABELS, choose_view
from ..rom_pages import Game, make_pages
from . import export
from .data import game_of
from .scripts import Ff2ImodeAiService, Ff2ImodeEventService
from .tables import Ff2ImodeTables

GAME = Game("Final Fantasy II", LABELS, {FF2: "a scratchpad of Final Fantasy II for i-mode phones (.sp), with its .jar beside it"}, game_of, Ff2ImodeTables, Ff2ImodeEventService, Ff2ImodeAiService, export,
            sound_notes={FF2: "Songs, then sounds, written as MIDI from the phone's own format (MFi). Each phone had them made for its own sound chip; joined, those of every dump stand side by side."},
            usage_hint="(a number; op: hexadecimal, such as 05)", choose=choose_view,
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Imode": FF2})
