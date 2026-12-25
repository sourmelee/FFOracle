"""The pages of Final Fantasy II, 20th Anniversary Edition: PSP and the old Android version. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import ANDROID, LABELS, PSP, game_of
from .scripts import Ff2PspAiService, Ff2PspEventService
from .tables import Ff2PspTables

GAME = Game("Final Fantasy II", LABELS, {PSP: "the PSP disc of Final Fantasy II, 20th Anniversary Edition (.chd)", ANDROID: "the app of the old Android version of Final Fantasy II (.apk)"},
            game_of, Ff2PspTables, Ff2PspEventService, Ff2PspAiService, export,
            sound_notes={PSP: "The sounds of the disc, as WAV. It keeps its songs as ATRAC3, which is not decoded yet; the Android version has the same songs.",
                         ANDROID: "The songs under the names of the game's own player, then its sounds, as they are in the expansion file: Ogg Vorbis."},
            usage_hint="(a number; op: hexadecimal, such as 0f)",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Psp": PSP, "Android": ANDROID})
