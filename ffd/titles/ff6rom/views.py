"""The workbench pages of Final Fantasy VI for Android, SNES, PlayStation and Advance (``SnesMapTab``, ...)."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .android import LANGUAGES
from .data import LABELS, game_of
from .scripts import RomAiService, RomEventService
from .tables import RomTables

GAME = Game("Final Fantasy VI", LABELS, {"ff6-android": "the .obb of Final Fantasy VI for Android and its libFF6.so (or the app)",
                                         "ff6-snes": "a Final Fantasy VI cartridge file (.sfc; Japan, or USA as Final Fantasy III)",
                                         "ff6-psx": "the Final Fantasy VI disc of Anthology (.chd, USA)",
                                         "ff6-gba": "a Final Fantasy VI Advance file (.gba, USA)"},
            game_of, RomTables, RomEventService, RomAiService, export, event_id="05X",
            usage_hint="(a number; event: distance from CA/0000, such as 0x5e33; op: hexadecimal, such as 4d)",
            sound_notes={"ff6-android": "Recordings: songs as Ogg Vorbis, most effects as WAV. Titles come from the game, places from the map headers."},
            languages={"ff6-android": tuple(LANGUAGES.values())})
make_pages(globals(), GAME, {"Android": "ff6-android", "Snes": "ff6-snes", "Psx": "ff6-psx", "Gba": "ff6-gba"})
