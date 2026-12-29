"""The pages of the six Pixel Remasters. The pages themselves are the shared ones of ``titles.rom_pages``; each game has its own set."""
from __future__ import annotations

from ..rom_pages import Game, make_pages
from . import NUMBERS, STEAM, TITLES
from . import export
from .calculator import make_page
from .data import LABELS, game_of
from .effects_tab import EffectPage
from .rules_tab import RulesTab
from .scripts import PixelAiService, PixelEventService
from .sound import NOTE
from .tables import PixelTables

WHAT = "the Steam folder of {} (Pixel Remaster), the one with GameAssembly.dll"
GAMES = {n: Game(TITLES[n], LABELS, {STEAM[n]: WHAT.format(TITLES[n])}, game_of, PixelTables, PixelEventService, PixelAiService, export,
                 usage_hint="Find every script that names a row of a table (a number or a name), or a floor.",
                 sound_notes={STEAM[n]: NOTE}, ai_note=PixelAiService.note, languages={STEAM[n]: ("ja", "en", "fr", "de", "it", "es", "pt", "ru", "ko", "zhc", "zht", "th")})
         for n in NUMBERS}
for _n, _game in GAMES.items():
    make_pages(globals(), _game, {f"Pr{_n}": STEAM[_n]})


class _Scripts:
    """The search for uses begins with a kind this game has."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.u_kind.get() not in self.USAGE_KINDS:
            self.u_kind.set(self.USAGE_KINDS[0])


for _n in NUMBERS:
    _name = f"Pr{_n}ScriptTab"
    globals()[_name] = type(_name, (_Scripts, globals()[_name]), {"__module__": __name__, "__doc__": globals()[_name].__doc__})
    globals()[f"Pr{_n}RulesTab"] = type(f"Pr{_n}RulesTab", (RulesTab,), {"NUMBER": _n, "EDITION": STEAM[_n], "GAME": GAMES[_n], "__module__": __name__,
                                                                        "__doc__": f"Rules of Battle of {TITLES[_n]} (Pixel Remaster)."})
    globals()[f"Pr{_n}ShowTab"] = type(f"Pr{_n}ShowTab", (EffectPage,), {"NUMBER": _n, "EDITION": STEAM[_n], "GAME": GAMES[_n], "__module__": __name__,
                                                                         "__doc__": f"Effect Player of {TITLES[_n]} (Pixel Remaster)."})
    globals()[f"Pr{_n}CalculatorTab"] = make_page(_n)
    globals()[f"Pr{_n}CalculatorTab"].GAME = GAMES[_n]
    globals()[f"Pr{_n}CalculatorTab"].__module__ = __name__
