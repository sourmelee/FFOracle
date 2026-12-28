"""The pages of Final Fantasy VIII for PlayStation. The pages themselves are the shared ones of ``titles.rom_pages``."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import export
from .data import KEY, LABELS, game_of
from .scripts import Ff8AiService, Ff8EventService
from .tables import Ff8Tables

GAME = Game("Final Fantasy VIII", LABELS, {KEY: "the first disc of Final Fantasy VIII for PlayStation (.chd, USA)"}, game_of, Ff8Tables, Ff8EventService, Ff8AiService, export,
            usage_hint="Find every script that leads to a field.",
            ai_note="five scripts for each monster: at the start, on its turn, when hit, when it dies, after a blow")
make_pages(globals(), GAME, {"Psx": KEY})
