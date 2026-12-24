"""Final Fantasy of Final Fantasy Origins for PlayStation: the loaded disc.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff1-psx.md``. The program is that of the WonderSwan Color carried
over, with its numbers of things, spells, maps, shops, chests, songs and scripts, so this edition is that one's with other files behind it.
New are the English text, the pictures and the easy game. Nothing here needs Tk.
"""
from __future__ import annotations

from functools import cached_property
from typing import List

from PIL import Image

from ..ff1wsc.data import MAPS, ROOM, Ff1WscGame
from ..ffsentinel import tool
from ..origins import OriginsGame, first_area, game_of as disc_game, pil, wav_samples
from ..wsc_common import WORLD, one_line

KEY = "ff1-psx"
LABELS = {KEY: "PlayStation"}


class Ff1PsxGame(OriginsGame, Ff1WscGame):
    TOOL = "ff1_psx"
    TEXTS = {"lines": "Lines of people and squares", "items": "Names: things", "spells": "Names: spells", "monsters": "Names: monsters", "acts": "Names: acts of monsters", "classes": "Names: classes", "plans": "Names: places",
             "states": "Names: states", "items_told": "What a thing is", "spells_told": "What a spell does", "shops": "Words in shops", "kinds_of_shops": "Names: kinds of shops", "world": "Words on the map of the world",
             "settings": "Words of the settings", "settings_easy": "Words of the settings, easy game", "bestiary_places": "Bestiary: places", "bestiary_resists": "Bestiary: what a monster resists",
             "bestiary_weak": "Bestiary: what a monster is weak to", "items_other": "An older list of things that nothing shows", "spells_other": "An older list of spells that nothing shows"}

    @cached_property
    def tables(self):
        from .tables import Ff1PsxTables
        return Ff1PsxTables(self)

    # ------------------------------------------------------------- text
    def own(self, name, i):
        if name in ("acts", "items_other", "spells_other"):
            return one_line(self.rom.plain(name, i))
        return super().own(name, i)

    def act(self, i: int) -> str:
        return one_line(self.rom.spell(i))

    # ------------------------------------------------------------- maps
    @cached_property
    def map_numbers(self) -> tuple:
        return tuple(m for m in range(MAPS) if self.rom.layout(m))

    def area(self, number: int) -> str:
        return "World" if number == WORLD else first_area(number)

    def place(self, number: int) -> str:
        """The disc's name of a map; a room is told with the town it is in."""
        if number == WORLD:
            return "World"
        if number not in self.map_numbers:
            return self.area(number)
        if number == 73:                                   # left in Japanese on the disc
            return "Gaia: Weapons and Armor"
        own = self.own("plans", number).replace("\u2019", "'")
        return f"{self.area(number)}: {own}" if number in ROOM else own

    def draw(self, number):
        """A map with rooms is drawn as one sees it from inside them, since its people and chests stand there."""
        return self.media.map_image(number)

    def drawn(self, number):
        """As the reader draws it, each kind of square once."""
        wide, high, rows, _end = self.rom.layout(number)
        squares = {v: pil(s) for v, s in self.media.squares(number).items()}
        out = Image.new("RGBA", (16 * wide, 16 * high))
        for y, row in enumerate(rows):
            for x, v in enumerate(row):
                out.paste(squares[v], (16 * x, 16 * y))
        return out

    def standing(self, number):
        for p in self.objects(number)["people"] if number != WORLD else ():
            if p["look"] != 0xFF:
                ways = self.media.look(p["look"])[0]
                yield p["x"], p["y"], pil(self.media.figure(p["look"], p["way"] if p["way"] < len(ways) else 0))

    def notes(self, number):
        return [line for line in super().notes(number) if not line.startswith("layout ")] + ([] if number == WORLD else ["", f"music: song {self.song(number)}"])

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff1PsxEventService
        return Ff1PsxEventService(self)

    # ------------------------------------------------------------ music
    @cached_property
    def songs(self) -> List[dict]:
        """The songs under the numbers of the WonderSwan Color, then the sounds."""
        songs = [{"number": n, "name": f"song{n:03d}", "title": "", "where": self.song_uses.get(n, []), "make": lambda n=n: self.sound.midi(n)} for n in self.sound.song_numbers()]
        return songs + [{"number": n, "name": f"sound{n:03d}", "title": "a sound", "where": [], "make": lambda n=n: self.sound.effect_midi(n)} for n in self.sound.effects()]

    @cached_property
    def samples(self) -> List[dict]:
        sound = self.sound
        return wav_samples((f"{'sounds' if k < 0 else f'bank{k:02d}'}_{i:02d}", raw) for k in range(-1, len(sound.banks())) for i, raw in enumerate(sound.waves(k)))


def game_of(data, key: str):
    return disc_game(data, key, Ff1PsxGame)
