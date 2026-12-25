"""Final Fantasy II, 20th Anniversary Edition: the PSP disc and the old Android version: the loaded files.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff2-psp.md``. Both hold one game: that of *Dawn of Souls* with the Arcane
Labyrinth. The disc keeps texts, scripts, maps and pictures in the open and its tables in an encrypted program; the Android version has its program in
the clear in the app, and the same files in an expansion file. So one lends the other what it lacks, and what is borrowed says so. Two books and two
spells stand between those of *Dawn of Souls*, so things, spells, uses, lines and scripts moved a little: the reader's ``here`` and ``there`` tell the
partners. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
import re
from functools import cached_property
from typing import Dict, List, Optional

import numpy as np
from PIL import Image

from ..dawn import once
from ..ff2gba.data import FIRST_NEW_MAP, Ff2GbaGame, PEOPLE as DAWN_PEOPLE, SELLS as DAWN_SELLS
from ..ff2psx.data import Ff2PsxGame
from ..ff2wsc.data import CHEST, DOOR, SERVE
from ..ffsentinel import tool
from ..origins import pil
from ..wsc_common import WORLD, one_line

PSP, ANDROID = KEYS = ("ff2-psp", "ff2-android")
EXPANSION = "ff2-android-data"                               # the second file of the Android version
LABELS = {PSP: "PSP (20th Anniversary)", ANDROID: "Android (old version)"}
NAMES = {PSP: "the PSP version", ANDROID: "the Android version"}
LABYRINTH = 393                            # maps from here on belong to the Arcane Labyrinth
SQUARE, TILE, SMALL = 32, 16, 8            # dots of a square, of a tile, and of a square of the world as shown
CLOSED = "the program of the disc is encrypted, so names of things and monsters, numbers, people and ways cannot be read; load the app of the Android version, which lends them"
_here = tool("ff2_psp").here
PEOPLE = _here("scripts", DAWN_PEOPLE)     # the first script of a person
_CODE = re.compile(r"<([0-9A-F]{2})(?: (\d+))?>")


class Ff2PspGame(Ff2GbaGame):
    """``path``: the edition's own file. ``program``: the app that lends tables, names, people and ways to the disc; ``files``: the archive that the app needs, its own expansion
    file or the disc."""
    TOOL = "ff2_psp"
    SERVE = {PEOPLE + (script & 0x7FFF): who for script, who in SERVE.items()}
    SELLS, STANDS_FOR = _here("scripts", DAWN_SELLS), {"door": DOOR, "chest": CHEST, "person 195": PEOPLE + 195}
    TEXTS = {**Ff2GbaGame.TEXTS, "passing": "Words of a battle and of the menus"}

    def __init__(self, key, path, program=None, files=None, version=""):
        reader = tool("ff2_psp")
        self.key, self.path, self.names, self.official, self.lender = key, str(path), None, False, None
        self.program_from = program[0] if program else None
        self.files_from = files[0] if files and files[0] == PSP else None
        archive = files[1] if files else path if key == PSP else None
        self._own = archive, program[1] if program else path if key == ANDROID else None
        self.rom = self.media = tool("ff2_psp_media").Media(*self._own)
        self.open, self.has_files = self.rom.b is not None, self.rom.files is not None      # tables, names, people and ways; texts, scripts, maps and pictures
        borrowed = [f"{what} borrowed from {NAMES[of]}" for what, of in (("tables, names, people and ways", self.program_from), ("texts, scripts, maps and pictures", self.files_from)) if of]
        self.version = f"{LABELS[key]}, {version}" + "".join(f"; {b}" for b in borrowed) + ("" if self.open else "; " + CLOSED)
        book = reader.BOOK
        count = {**{name: listed["count"] for name, listed in book["names"].items() if isinstance(listed, dict)}, **{name: listed[1] for name, listed in book["texts"]["lists"].items()}, "lines": self.rom.lines_count, "spells": 42}
        self.book = {**book, "commands": self.rom.book["commands"], "texts": {name: {"count": count[name]} for name in self.TEXTS}, "tables": {**book["tables"], "groups": {**book["tables"]["groups"], "rebirth_from": 116},
                     "chests": {**book["tables"]["chests"], "guards": tool("ff2_gba").BOOK["tables"]["chests"]["guards"]}}}
        self.every_map = tuple(self.rom.maps())
        self.map_numbers = self.every_map if self.has_files else ()
        self._objects, self._images = {}, {}

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256("|".join(map(str, self._own)).encode()).hexdigest()

    @cached_property
    def tables(self):
        from .tables import Ff2PspTables
        return Ff2PspTables(self)

    @property
    def borrowed(self) -> str:
        """What stands beside a record that another version lends."""
        return f"borrowed from {NAMES[self.program_from]}" if self.program_from else ""

    # ------------------------------------------------------------- text
    def own(self, name, i):
        rom = self.rom
        if name == "lines":
            return self._spoken(rom.string(i)) if self.has_files and 0 <= i < rom.lines_count else ""
        if name in self.book["names"] or name == "spells":
            return rom.text(name, i).replace("\u2019", "'") if self.open else ""
        text = rom.text(name, i) if self.has_files else ""
        return self._spoken(once(text) if name == "told" else text)

    def _spoken(self, text):
        def code(m):
            n, value = int(m[1], 16), int(m[2] or 0)
            return f"[member {n - 0xC2}]" if 0xC2 <= n <= 0xC6 else self.rom.text("keywords", (value - 1) % self.book["texts"]["keywords"]["count"]) if n == 0xC9 else "[thing or sum]" if 0xB3 <= n <= 0xB9 else ""
        return one_line(re.sub(r"\n\n+", "\n", _CODE.sub(code, text))).replace("\u2019", "'")

    def texts(self, borrowed=True):
        found = super().texts(borrowed) if self.has_files else {}
        if not self.open or not self.has_files:          # names of things, spells and monsters are in the program, all others in the archive
            wanted = [label for name, label in self.TEXTS.items() if name != "lines" and (name in self.book["names"] or name == "spells") == self.open]
            read = lambda name: lambda: [self.own(name, i) for i in range(self.book["texts"][name]["count"])]
            closed = {label for name, label in self.TEXTS.items() if name in self.book["names"] or name == "spells"}
            found = {label: make for label, make in found.items() if label not in closed} or {self.TEXTS[name]: read(name) for name in self.TEXTS if self.TEXTS[name] in wanted}
            if "All text" not in found:
                parts = list(found.values())
                found = {"All text": lambda: [text for make in parts for text in make()], **found}
        return found

    @cached_property
    def new_lines(self) -> List[int]:
        """Lines that scripts of this version say and no older version has."""
        older = tool("ff2_gba").BOOK["lines_from_psx"]
        old = {number for a, z, add in older for number in range(a + add, z + add + 1)}
        first = self.text_place["lines"]
        return sorted(n for n in {n - first for e in self.events.by_number.values() for _op, _text, links in e["scripts"] for kind, n in links if kind == "dialogue"} if self.rom.dawn_line(n) not in old)

    # ------------------------------------------------------------- maps
    def place(self, number):
        name = "World" if number == WORLD else self.rom.place(number) if self.has_files else ""
        return name or f"map {number}"

    def map_label(self, number):
        return super().map_label(number) if self.open else self.place(number)

    def area(self, number):
        return super().area(number) if self.open and self.has_files else self.place(number)

    @staticmethod
    def new_map(number):
        return "new since Dawn of Souls: the Arcane Labyrinth" if number >= LABYRINTH else "Soul of Rebirth" if number >= FIRST_NEW_MAP else ""

    def objects(self, number):
        if not self.open:
            return {"exits": [], "triggers": [], "people": [], "chests": []}
        if number not in self._objects and number >= LABYRINTH:
            for chest in super().objects(number)["chests"]:          # chests of its own, whose flags follow the others 288 places on
                chest["chest"] = chest["number"] = chest["number"] + self.book["labyrinth"]["chests"]["flag"]
        return super().objects(number)

    @cached_property
    def rich(self) -> dict:
        """Number of a chest of the labyrinth -> its four [('thing' or 'gil', value)]: usually, after a neighbouring word, after one of the same group, after the partner."""
        return {self.book["labyrinth"]["chests"]["flag"] + 1 + i: found for i, found in enumerate(self.rom.labyrinth_chests())}

    def chest(self, number):
        if number <= self.book["labyrinth"]["chests"]["flag"]:
            return super().chest(number)
        if number not in self.rich:
            return "its contents are in the archive"
        usual, near, same, _partner = [f"{value} gil" if kind == "gil" else self.item(value) for kind, value in self.rich[number]]
        return f"{usual}; after a neighbouring word {near}, after one of the same group or the partner {same}"

    @staticmethod
    def _entries(rows):
        return np.array(rows, dtype=np.uint16)

    def drawn_map(self, number, closed=False, dots=TILE):
        """A map from its tiles, all of a layer at once. ``dots``: size of a tile in the picture."""
        rows, sheet, table, ground = self.media.map_parts(number)
        tiles = np.frombuffer(bytes(sheet).ljust(256 * 1024, b"\0")[:256 * 1024], np.uint8).reshape(1024, 16, 16)
        colours = np.zeros((16, 256, 4), np.uint8)
        for k, row in enumerate(table[:16]):
            if row:
                colours[k, :len(row)] = np.frombuffer(b"".join(row), np.uint8).reshape(-1, 4)
        out = None
        for layer in rows:
            entries = self._entries(layer)
            kinds, where = np.unique(entries, return_inverse=True)
            cut = tiles[kinds & 1023]
            cut = np.where((kinds & 0x400 != 0)[:, None, None], cut[:, :, ::-1], cut)
            cut = np.where((kinds & 0x800 != 0)[:, None, None], cut[:, ::-1], cut)
            drawn = colours[(kinds >> 12)[:, None, None], cut]
            if dots != TILE:                               # each tile made small once
                drawn = np.stack([np.asarray(Image.fromarray(t).resize((dots, dots), Image.Resampling.BOX)) for t in drawn])
            high, wide = entries.shape
            picture = Image.fromarray(np.ascontiguousarray(drawn[where.reshape(high, wide)].transpose(0, 2, 1, 3, 4).reshape(high * dots, wide * dots, 4)))
            if out is None:
                out = Image.new("RGBA", picture.size, tuple(ground))
            out.alpha_composite(picture)
        return out

    def map_image(self, number):
        """(image, dots of a square); the world with 8 for a square, all others as they are, with everybody who can stand there."""
        if number not in self._images:
            dots = SMALL if number == WORLD else SQUARE
            picture = self.drawn_map(number, dots=dots // 2)
            for x, y, figure in self.standing(number):
                picture.alpha_composite(figure, (max(0, dots * x + dots // 2 - figure.width // 2), max(0, dots * (y + 1) - figure.height)))
            used = self.used(number)
            if used:
                picture = picture.crop((0, 0, dots * used[0], dots * used[1]))
            while len(self._images) >= self.kept // 2:
                self._images.pop(next(iter(self._images)))
            self._images[number] = picture, dots
        return self._images[number]

    def used(self, number):
        """The part of a map that has something on it. From the labyrinth on the layers of squares are those of another map, so the tiles tell."""
        if number == WORLD:
            return None
        found = np.zeros((96, 96), bool)
        rows, sheet, _table, _ground = self.media.map_parts(number)
        full = np.frombuffer(bytes(sheet).ljust(256 * 1024, b"\0")[:256 * 1024], np.uint8).reshape(1024, 256).any(axis=1)
        for layer in rows:
            found |= full[self._entries(layer) & 1023]
        if not found.any():
            return None
        down, across = np.nonzero(found.any(axis=1))[0].max() // 2 + 1, np.nonzero(found.any(axis=0))[0].max() // 2 + 1
        places = [(item["x"] + 1, item["y"] + 1) for items in self.objects(number).values() for item in items]
        return tuple(min(48, max(int(v) for v in x)) for x in zip((across, down), *places))

    def notes(self, number):
        if not self.open:
            return [*([] if number == WORLD else ["48 x 48 squares"]), "", "Who stands here, where its ways lead, chests and battles:", CLOSED + "."]
        lines = [line for line in super().notes(number) if line]
        if self.program_from:
            lines.insert(1, f"people, ways, chests and battles: {self.borrowed}")
        if self.files_from:
            lines.insert(1, f"picture, texts and scripts: borrowed from {NAMES[self.files_from]}")
        first, words = self.book["labyrinth"]["first_map"], self.book["labyrinth"]["words"]
        if first <= number < first + words:
            lines.append("opened by this word: what it gives points for, and which words quiet its battles and enrich its chests, is in the table Words of the labyrinth")
        if number >= self.book["maps"]["packs"]:
            lines.append("its files lie loose in the archive, without the pack that every other map has")
        return lines

    @cached_property
    def famicom(self) -> Dict[int, int]:
        return super().famicom if self.open else {}

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff2PspEventService
        return Ff2PspEventService(self)

    # --------------------------------------------------------- pictures
    def pictures(self, kind):
        from .pictures import pictures
        return pictures(self, kind)

    def picture_of(self, table, row):
        return super().picture_of(table, row) if self.has_files else None

    def frames(self, kind, i, *more):
        return [pil(p) for p in getattr(self.media, kind + "_images")(i, *more) if p is not None and p.width and p.height] or [Image.new("RGBA", (16, 16))]

    # ------------------------------------------------------------ music
    @cached_property
    def entries(self) -> Dict[int, int]:
        return dict(map(tuple, tool("ff2_gba").BOOK["sound"]["older"]["FF2"]))

    @cached_property
    def song_uses(self):
        return super().song_uses if self.open and self.has_files else {}

    @cached_property
    def songs(self) -> List[dict]:
        """Those of the Android version; the disc keeps them as ATRAC3."""
        found = tool("ff2_psp_media").songs(self.rom) if self.has_files else {}
        return [{"number": n, "name": f"song{n:02d}", "title": self.rom.song_title(n), "where": self.song_uses.get(n, []), "make": make, "ext": ".ogg"} for n, make in sorted(found.items())]

    @cached_property
    def samples(self) -> List[dict]:
        found = tool("ff2_psp_media").sounds(self.rom) if self.has_files else {}
        return [{"name": name, "make": make, "ext": ".wav" if self.rom.files.kind == "psp" else ".ogg"} for name, make in found.items()]


def game_of(data, key: str) -> Optional[Ff2PspGame]:
    """The loaded game of an edition, shared by every view, or ``None``. It is read again when what lends to it comes or goes."""
    file = data.titles.get(key)
    if file is None:
        return None
    given = lambda *keys: next(((k, data.titles[k].path) for k in keys if k in data.titles), None)
    program = given(ANDROID) if key == PSP else None
    files = given(EXPANSION, PSP) if key == ANDROID else None
    if getattr(file, "lent", None) != (program, files) or getattr(file, "game", None) is None:
        file.game, file.lent = Ff2PspGame(key, file.path, program, files, file.version), (program, files)
    return file.game
