"""Final Fantasy II of Final Fantasy Origins for PlayStation: the loaded disc.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff2-psx.md``. The program is new, its data are those of the
WonderSwan Color with the same numbers, so this edition is that one's with other files behind it. All texts lie in one list here, and all
scripts in another. Nothing here needs Tk.
"""
from __future__ import annotations

import re
from functools import cached_property
from typing import Dict, List

from PIL import Image

from ..ff2nes.data import SERVICE
from ..ff2wsc.data import CHEST, DOOR, MONSTERS, OUT, SERVE, Ff2WscGame, line_lists
from ..ffsentinel import tool
from ..origins import OriginsGame, game_of as disc_game, pil, second_area, told, wav_samples
from ..wsc_common import CHANCES, WORLD

KEY = "ff2-psx"
LABELS = {KEY: "PlayStation"}
PEOPLE = 542                               # the first script of a person
#: ways that the program follows itself: the reader's word -> what this edition calls it
STANDS_FOR = {"to a map": OUT, "door": DOOR, "chest": CHEST, "person 195": PEOPLE + 195}


class Ff2PsxGame(OriginsGame, Ff2WscGame):
    TOOL = "ff2_psx"
    #: the first is all: scripts and tables name texts by their place in it
    TEXTS = {"lines": "All text", "names": "Names", "monsters": "Names: monsters", "acts": "Names: what monsters do", "places": "Names: places", "keywords": "Names: words", "states": "Names: states", "told": "What a thing, word or spell is"}
    SERVE = {PEOPLE + (script & 0x7FFF): who for script, who in SERVE.items()}

    def __init__(self, key, path, names=None, version=""):
        super().__init__(key, path, None, version)
        book, disc = self.book, self.rom
        self.book = {**book, "commands": disc.book["commands"], "texts": {name: {"count": count} for name, (_first, count, *_note) in book["texts"]["lists"].items()}}
        self.map_numbers = self.every_map = tuple(sorted(disc.maps()))

    def _reader(self):
        """Apart from the one with pictures, which calls some of those like the records here."""
        return tool("ff2_psx").Disc(self.path)

    @cached_property
    def tables(self):
        from .tables import Ff2PsxTables
        return Ff2PsxTables(self)

    # ------------------------------------------------------------- text
    @cached_property
    def text_place(self) -> Dict[str, int]:
        return {"lines": 0}

    def own(self, name, i):
        return told(self.rom.name(i) if name == "names" else self.rom.text(name, i), self.rom, name == "told")

    def texts(self, borrowed=True):
        read = lambda name: lambda: [self.own(name, i) for i in range(self.book["texts"][name]["count"])]
        here = self.rom.wsc_line                            # lists of lines by the numbers of the WonderSwan Color, two of which have none here
        lines = lambda numbers: lambda: [self.own("lines", here(i)) if here(i) is not None else "" for i in numbers]
        first, last = self.WORDS_OF_THE_MENU
        return {"All text": read("lines"), **{label: lines(numbers) for label, numbers in line_lists().items()}, "Names: things, people, words": lambda: [self.own("names", i) for i in range(MONSTERS)],
                **{label: read(name) for name, label in self.TEXTS.items() if name not in ("lines", "names")}, "Words of the menus": lambda: [self.own("lines", i) for i in range(first, last)],
                "A menu of the developers": lambda: [self.own("lines", i) for i in self.DEVELOPERS]}

    WORDS_OF_THE_MENU, DEVELOPERS = (2092, 2714), range(813, 889)

    # ------------------------------------------------------------- maps
    def room(self, number):
        own = self.rom.place(number)
        return next((word for end, word in {"Inn": "inn", "Item Shop": "things", "Weapon Shop": "weapons", "Weapon": "weapons", "Armor Shop": "armour", "Armor": "armour", "Magic Shop": "magic", "Sanctuary": "sanctuary", "Pub": "pub"}.items() if own.endswith(end)), "")

    def place(self, number):
        """The disc's name of a map, floor and all."""
        return "World" if number == WORLD else self.rom.place(number)

    def area(self, number):
        """The place without the floor or the room."""
        return "World" if number == WORLD else second_area(self.rom.place(number))

    def ways(self, number):
        return [(kind, x, y, STANDS_FOR.get(what, what), value, place) for kind, x, y, what, value, place in self.rom.ways(number)[0]]

    def draw(self, number):
        return self.media.map_image(number)

    def drawn(self, number):
        """Both layers of a map, each square cut once; the world as it is at the beginning."""
        head = self.rom.header(number)
        _file, pages, tables, *_rest = self.media.area(head["file"])
        wide, high, cut = head["width"], head["height"], {}
        out = Image.new("RGBA", (16 * wide, 16 * high))
        painted = tool("ff2_psx_media").painted
        for name in ("lower", "upper"):
            for y, row in enumerate(self.rom.layer(number, name)[0]):
                for x, v in enumerate(row):
                    if v >> 8 >= len(pages) or not v and name == "upper":
                        continue
                    if v not in cut:
                        colours = tables[min(1 if v >> 8 == 3 else head["colours"], len(tables) - 1)]
                        cut[v] = pil(painted(pages[v >> 8], colours, 16 * (v & 15), v & 240, 16, 16))
                    out.alpha_composite(cut[v], (16 * x, 16 * y))
        return out

    def standing(self, number):
        file = self.rom.header(number)["file"]
        for p in self.objects(number)["people"] if number != WORLD else ():
            if p["look"] is not None and p["x"] + p["y"]:
                found = self.media.figure(file, p["look"])
                if found:
                    yield p["x"], p["y"], pil(found[0])

    def fights(self, number):
        return (*self.rom.chance(number), self.rom.header(number)["grounds"][0])

    def notes(self, number):
        found, head = self.objects(number), self.rom.header(number)
        if number == WORLD:
            return ["256 x 256 squares", f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits']})} maps", f"the disc has it {len(self.rom.maps()[number])} times, with other pictures: Tilesets, World", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        used = self.used(number) or (48, 48)
        lines = ["48 x 48 squares" + (f", of which {used[0]} x {used[1]} are used" if used != (48, 48) else ""), f"file {head['file']}, table of colours {head['colours']}", f"music: song {self.song(number)}"]
        if number in self.famicom:
            lines.append(f"on the Famicom: map {self.famicom[number]}")
        chance, row, ground = self.fights(number)
        lines.append(f"ground behind a battle: {ground}")
        if chance:
            return lines + ["", f"a battle at a step in {chance} of 256 cases (row {row}):", *(f"  {n} of 64: {self.tables.formation_of(f, row)[0]} {self.tables.met(f, row)}" for f, n in zip(self.rom.row("groups", row).values(), CHANCES))]
        return lines + ["", "no battles by chance"]

    @cached_property
    def famicom(self) -> Dict[int, int]:
        """The maps have the numbers of the WonderSwan Color, which knows their partners."""
        known = tool("ff2_wsc").BOOK["maps"]["famicom"]
        return {here: there for here, there in ((int(a), int(b)) for a, b in (pair.split("=") for pair in known.split())) if here in self.rom.maps()}

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff2PsxEventService
        return Ff2PsxEventService(self)

    def script(self, number):
        if isinstance(number, str):
            return "a part of the program" + (f", which is script {int(number.split()[1], 16)} on the WonderSwan Color" if number.startswith("script") else "")
        return super().script(number)

    def person(self, p):
        return super().person(p) if p["serves"] not in SERVICE or p["serves"] in self.SHOPS else SERVICE[p["serves"]]

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    # ------------------------------------------------------------ music
    @cached_property
    def _songs(self) -> dict:
        return self.sound.songs()

    @cached_property
    def songs(self) -> List[dict]:
        """The songs under the numbers of the scripts, then the sounds, of which many are sets of up to a few hundred."""
        middle = tool("ff2_psx_sound")
        songs = [{"number": n, "name": f"song{n:03d}", "title": "", "where": self.song_uses.get(n, []), "make": song.midi} for n, song in sorted(self._songs.items())]
        few = [(i, k, raw) for i in range(self.book["sound"]["effects"][1]) for k, raw in enumerate(self.sound.effects(i)[:8])]
        return songs + [{"number": i, "name": f"sound{i:03d}_{k}", "title": "a sound", "where": [], "make": lambda i=i, raw=raw: middle.midi(middle.effect(raw), f"sound {i}")} for i, k, raw in few]

    @cached_property
    def samples(self) -> List[dict]:
        return wav_samples((f"bank{bank.number:04d}_{i:03d}", raw) for bank in self.sound.banks() for i, (raw, _loop, _fine, _key) in bank.waves().items())


def game_of(data, key: str):
    return disc_game(data, key, Ff2PsxGame)
