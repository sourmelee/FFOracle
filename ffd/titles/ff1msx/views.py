"""The pages of Final Fantasy for MSX2. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff1MsxAiService, Ff1MsxEventService
from .tables import Ff1MsxTables

GAME = Game("Final Fantasy", LABELS, {KEY: "the game disk of Final Fantasy for MSX2 (.dsk)"}, game_of, Ff1MsxTables, Ff1MsxEventService, Ff1MsxAiService, export,
            sound_notes={KEY: "21 songs, then 18 sounds, written as MIDI: the MSX's own sound chip and the music cartridge (MSX-MUSIC) play together. Songs are numbered like the Famicom's."},
            event_id="02X",
            usage_hint="Find every person and square that uses a thing, a person, a text, a formation or a map.",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Msx": KEY})
