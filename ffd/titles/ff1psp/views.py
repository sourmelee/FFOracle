"""The pages of Final Fantasy of the PSP line: PSP, 3DS and the old Android version. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import ANDROID, LABELS, N3DS, PSP, game_of
from .scripts import Ff1PspAiService, Ff1PspEventService
from .tables import Ff1PspTables

_SONGS = "The songs under the names of the game's own player, then its sounds, as WAV."
GAME = Game("Final Fantasy", LABELS, {PSP: "the PSP disc of Final Fantasy, 20th Anniversary Edition (.chd)", N3DS: "a decrypted image of Final Fantasy for 3DS (.cci, .cxi or .cia)", ANDROID: "the app of the old Android version of Final Fantasy (.apk)"},
            game_of, Ff1PspTables, Ff1PspEventService, Ff1PspAiService, export,
            sound_notes={N3DS: _SONGS, PSP: "The disc keeps its songs as ATRAC3, which is not decoded yet. With the 3DS version beside it, that version's recordings of the same songs stand here.",
                         ANDROID: "The app fetched its songs from the publisher. With the 3DS version beside it, that version's recordings stand here."},
            usage_hint="(a number; op: hexadecimal, such as 2d)",
            ai_note="Monsters have no scripts here. The program has one rule, shown with the numbers of the chosen monster.")
make_pages(globals(), GAME, {"Psp": PSP, "N3ds": N3DS, "Android": ANDROID})
