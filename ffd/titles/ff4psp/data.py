"""Final Fantasy IV and the Interlude as the PSP disc holds them, for the pages. Nothing here needs Tk.

The disc keeps texts, scripts, maps and pictures in files; the tables of monsters, items, shops, people, doors and chests lie in
its program, which is locked, so this entry has no Data Browser: the same game with its tables is Final Fantasy IV Advance.
Formats and evidence: FFSentinel's ``docs/games/ff4-psp.md``.
"""
from __future__ import annotations

import re
from functools import cached_property
from typing import Dict, List, Optional

from ...services.tables import DataContext
from ..ff4phone.psp import SHEETS, SQUARE, Disc, disc_of, plain, sha
from ..ffsentinel import tool
from ..rom_common import Picture

KEY = "ff4-psp"
LABELS = {KEY: "PSP (Complete Collection)"}
LANGUAGES = ("en", "fr", "jp")
MEMBERS = 14
MONSTERS = 780                             # names in the list of the disc
NOTHING = {"exits": [], "triggers": [], "people": [], "chests": []}
#: kind of an argument -> the list of the disc's texts with its names, and what to add to the number
NAMED = {"item": ("items", 0), "spell": ("spells", 0), "monster": ("monsters", 0), "member": ("members", 2), "map": ("places", 0)}


class PspTables(DataContext):
    """No tables: they lie in the locked program. Names of the numbers in scripts come from the disc's texts."""
    ENGINE_NOTE = ""
    specs: dict = {}

    def __init__(self, game=None):
        self.game = game

    def available(self) -> bool:
        return False

    def rows(self, _key) -> list:
        return []

    def row(self, _key, _rid):
        return None

    def name(self, kind: str, number: int) -> str:
        return self.game.name(kind, number) if self.game else ""


class PspGame:
    """The loaded disc: scenes as maps, scripts, texts in three languages, pictures and recordings."""
    worlds = 0
    samples: list = []

    def __init__(self, disc: Disc):
        self.key, self.disc, self.book = KEY, disc, disc.book
        self.version = "USA (ULUS-10560)"
        self.fingerprint = sha(disc, "ff4")[:16]
        self.tables = PspTables(self)
        self.scripts = tool("ff4_psp").Scripts(disc.archive)

    # -------------------------------------------------------------- names
    def name(self, kind: str, number: int) -> str:
        """The disc's own name of an item, spell, monster, member or map; "" beyond the list."""
        table, add = NAMED.get(kind.rstrip("s") if kind != "places" else "map", (None, 0))
        if table is None or number < 0 or (kind.startswith("member") and number >= MEMBERS):
            return ""
        return self.disc.name_at(self.book["texts"][table] + add + number)

    # --------------------------------------------------------------- maps
    @cached_property
    def map_numbers(self) -> tuple:
        return tuple(sorted(map(int, self.book["scenes"])))

    def scene(self, number: int) -> tuple:
        return tuple(self.book["scenes"][str(number)].split("/"))

    def place(self, number: int) -> str:
        return self.name("places", number)

    def objects(self, _number: int) -> dict:
        return NOTHING

    def map_image(self, number: int):
        return self.disc.draw(*self.scene(number)), SQUARE

    def notes(self, number: int) -> List[str]:
        file, layout = self.scene(number)
        w, h, _layers, levels = self.disc.scenes.layout(file, layout)
        return [f"picture: {file}/{layout} of the disc, {w} x {h} squares of {SQUARE} dots, {len(levels)} level{'s' * (len(levels) != 1)} of squares to walk on",
                f"the number is that of the same map in Final Fantasy IV Advance, found by the squares one can walk on; its name is text {self.book['texts']['places'] + number} of the disc",
                "people, doors and chests lie in the program of the disc, which is locked: see this map in the Advance edition"]

    @staticmethod
    def line(_kind: str, _item: dict) -> str:
        return ""

    @staticmethod
    def starts(_item: dict, _summary: str) -> bool:
        return False

    # --------------------------------------------------------------- text
    def said(self, number: int, language: str = "en") -> str:
        return plain(self.disc.texts.text(number, language))

    @cached_property
    def shown(self) -> List[int]:
        """The texts that a script shows."""
        found = set()
        for i in range(1, len(self.scripts.raw) + 1):
            found.update(args["text"] for _at, op, args in self.scripts.script(i) if op is not None and "text" in args)
        return sorted(found)

    def _records(self, numbers) -> list:
        raw = {k: self.disc.texts.raw(k) for k in LANGUAGES}
        words = tool("ff4_psp").words
        return [tuple(plain(words(raw[k][i])) if i < len(raw[k]) else "" for k in LANGUAGES) for i in numbers]

    def texts(self) -> Dict[str, object]:
        """label -> a function giving [(English, French, Japanese)]."""
        count = len(self.disc.texts.raw("en"))
        places = self.book["texts"]["places"]
        return {"Shown by the scripts of Final Fantasy IV and the Interlude": lambda: self._records(self.shown),
                "Names: places": lambda: self._records(range(places, places + max(self.map_numbers) + 1)),
                "Every text of the disc, both games": lambda: self._records(range(count))}

    # ----------------------------------------------------------- pictures
    def pictures(self, kind: str):
        return {"characters": self._characters, "monsters": self._monsters, "backgrounds": self._backgrounds, "tilesets": self._tilesets}.get(kind, lambda: iter(()))()

    def _from(self, path: str, pattern: str, group: str, key=None, name=None, cell=None):
        for file, raw in sorted(self.disc.inside(path).items()):
            found = re.fullmatch(pattern, file)
            if found:
                yield Picture(key(found) if key else re.sub(r"\W", "_", file[:-4]), name(found) if name else "", group, lambda r=raw: self.disc.picture(r), cell)

    def _characters(self):
        seen = set()
        for path in sorted(p for p in self.disc.archive.files if re.fullmatch(r"data/CN_.*_char\.lzs", p)):
            for p in self._from(path, r"fChara_(\d+)\.tm2", "Figures of the maps: poses", lambda m: f"figure{int(m[1]):03d}", cell=(32, 32)):
                if p.key not in seen:
                    seen.add(p.key)
                    yield p
        yield from self._from("data/mainchar.lzs", r"([a-z]+)_(\d+)\.tm2", "Party on the maps", name=lambda m: m[1].title(), cell=(32, 32))
        yield from self._from("data/battle/BattleFF4Char.lzs", r"bchara_4_(\w+)\.tm2", "Party in battle: poses",
                              name=lambda m: self.name("members", int(m[1])) if m[1].isdigit() else m[1].title(), cell=(48, 48))
        for path in sorted(p for p in self.disc.archive.files if re.fullmatch(r"data/menu/menu_common(_\d+)?\.lzs", p)):
            for p in self._from(path, r"face_4_(\d+)\.tm2", "Portraits", name=lambda m: self.name("members", int(m[1]))):
                if p.key not in seen:
                    seen.add(p.key)
                    yield p

    def _monsters(self):
        for path in sorted(p for p in self.disc.archive.files if p.startswith("data/menu/monster/ms_")):
            found = re.fullmatch(r"ms_(\d+)([a-z]?)", path.rsplit("/", 1)[-1][:-4])
            number, palette = int(found[1]), ord(found[2]) - 96 if found[2] else 0
            yield Picture(f"monster{number:03d}_{palette}", self.name("monsters", number) if number < MONSTERS else "", "Monsters of both games, as the bestiary of the disc shows them",
                          lambda p=path: self.disc.picture(next(iter(self.disc.inside(p).values()))))

    def _backgrounds(self):
        for path in sorted(p for p in self.disc.archive.files if p.startswith("data/battle/bg/")):
            yield Picture(f"background{path.rsplit('/', 1)[-1][3:-4]}", "", "Battle backgrounds", lambda p=path: self.disc.picture(next(iter(self.disc.inside(p).values()))))

    def _tilesets(self):
        """The sheets of the scenes that a map of this game uses."""
        for file in sorted({self.scene(n)[0] for n in self.map_numbers}):
            used = ", ".join(dict.fromkeys(self.place(n).split(",")[0] for n in self.map_numbers if self.scene(n)[0] == file))
            yield Picture(f"sheets_{file[3:]}", used[:70], SHEETS, lambda f=file: self.disc.sheets(f))

    @staticmethod
    def picture_of(_table: str, _row) -> Optional[tuple]:
        return None

    # -------------------------------------------------------------- sound
    @cached_property
    def songs(self) -> List[dict]:
        return [{"number": i, "name": f"song{i:03d}", "title": title, "where": [], "ext": ".at3", "make": lambda p=path: self.disc.archive.raw(p)}
                for i, (path, title) in enumerate(self.disc.songs())]


def game_of(data, key: str = KEY) -> Optional[PspGame]:
    """The loaded game, opened once."""
    disc = disc_of(data) if key == KEY else None
    if disc is None:
        return None
    if getattr(disc, "game", None) is None:
        disc.game = PspGame(disc)
    return disc.game
