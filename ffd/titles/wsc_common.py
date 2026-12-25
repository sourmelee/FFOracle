"""What the editions of Final Fantasy I and II for the WonderSwan Color and, on the same data, for PlayStation share: borrowed English,
texts, map pictures, songs, tables and scripts of commands. No Tk.

Neither game came out in English on the WonderSwan Color. The English beside the Japanese is lent by the disc of Final Fantasy Origins,
which translates this version line by line, or else by the American cartridge of the Famicom version, wherever both versions have the same
record. It always stands in brackets behind the name of its source.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..services.scripts import EventPacket
from ..services.tables import DataContext, Row, TableSpec
from .ff4wsc.data import image
from .ffsentinel import tool
from .schema_tables import Bits

WORLD = 0                                  # the world is map 0 of both cartridges
CHANCES = (12, 12, 12, 12, 6, 6, 3, 1)     # of 64: which of a row's eight formations is met
ORIGINS = "Origins", "Final Fantasy Origins for PlayStation"


class WscGame:
    """Reads one cartridge file. Parsed parts are kept."""
    worlds = 0
    world_numbers = (WORLD,)
    world_scale = "half"
    kept = 16                              # map pictures in memory
    TOOL = ""                              # FFSentinel's reader; its pictures and sounds are TOOL_media and TOOL_sound
    LENDER = ""                            # what the borrowed English is marked with
    LENT_BY = ""                           # and in words
    CONSOLE = "WonderSwan Color"
    #: list of texts of the cartridge -> label
    TEXTS: Dict[str, str] = {}

    def __init__(self, key: str, path, names=None, version: str = "", official: bool = False):
        """``names``: the file that lends its English; ``official``: it is the disc of Final Fantasy Origins."""
        self.key, self.path, self.names, self.official = key, str(path), names, official
        if official:
            self.LENDER, self.LENT_BY = ORIGINS
        self.media = self._reader_with_pictures()
        self.rom = self.media              # the same reader with pictures; Final Fantasy II has another one for its tables
        self.book = tool(self.TOOL).BOOK
        self.lender = self._lender(names) if names is not None else None
        self.version = f"{self.CONSOLE}, " + (version or "Japan") + (f", with English borrowed from {self.LENT_BY}, marked [{self.LENDER}: ...]" if self.lender is not None else "")
        self._objects: Dict[int, dict] = {}
        self._images: Dict[tuple, tuple] = {}

    def _reader_with_pictures(self):
        return tool(self.TOOL + "_media").Media(self.path)

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(bytes(self.rom.b) + str(self.names or "").encode()).hexdigest()

    @cached_property
    def sound(self):
        return tool(self.TOOL + "_sound").Sound(self.rom)

    # ------------------------------------------------------------- text
    def _lender(self, path):
        """The reader of the American cartridge."""
        raise NotImplementedError

    def own(self, name: str, i: int) -> str:
        """A text of the cartridge in one line, its codes in words."""
        raise NotImplementedError

    def english(self, name: str, i: int) -> str:
        """The American cartridge's words for the same text, or ""."""
        raise NotImplementedError

    def lent(self, name: str, i: int) -> str:
        return self.english(name, i) if self.lender is not None else ""

    def marked(self, own: str, english: str) -> str:
        """Japanese with the borrowed English behind it, which names its source."""
        return f"{own} [{self.LENDER}: {english}]" if english and english != own else own

    def said(self, name: str, i: int) -> str:
        return self.marked(self.own(name, i), self.lent(name, i))

    def short(self, name: str, i: int, most: int = 90) -> str:
        own, english = self.own(name, i), self.lent(name, i)
        return f"[{self.LENDER}: {english[:most]}]" if english else own[:most] or "an empty line"

    @cached_property
    def text_place(self) -> Dict[str, int]:
        """List of texts -> its first number in "All text"."""
        out, at = {}, 0
        for name in self.TEXTS:
            out[name], at = at, at + self.book["texts"][name]["count"]
        return out

    def texts(self, borrowed: bool = True) -> Dict[str, object]:
        """Label -> function that returns the lines; without ``borrowed`` only the cartridge's own words."""
        read = self.said if borrowed else self.own
        count = {name: self.book["texts"][name]["count"] for name in self.TEXTS}
        some = lambda name: lambda: [read(name, i) for i in range(count[name])]
        return {"All text": lambda: [read(name, i) for name in count for i in range(count[name])], **{label: some(name) for name, label in self.TEXTS.items()}}

    # ------------------------------------------------------------- maps
    def draw(self, number: int):
        """(picture, colours) of FFSentinel's reader."""
        return self.media.map_image(number)

    def drawn(self, number: int) -> Image.Image:
        return image(*self.draw(number))

    def used(self, number: int) -> Optional[tuple]:
        """(squares across, squares down) that a map uses, where its layout goes on empty; ``None`` when it uses all."""
        return None

    def standing(self, number: int):
        """(x, y, picture) of everybody who can stand on a map."""
        return ()

    def map_image(self, number: int):
        """(image, pixels per square). Everybody who can stand on a map does; the world is drawn at half size, 8 pixels a square."""
        if number not in self._images:
            result = self.drawn(number), 16
            for x, y, figure in self.standing(number):     # feet on the lower edge of the square
                result[0].alpha_composite(figure, (max(0, 16 * x + 8 - figure.width // 2), max(0, 16 * y + 16 - figure.height)))
            used = self.used(number)
            if used:
                result = result[0].crop((0, 0, 16 * used[0], 16 * used[1])), 16
            if number == WORLD:
                whole = result[0]
                result = whole.resize((whole.width // 2, whole.height // 2), Image.Resampling.BOX), 8
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def map_label(self, number: int) -> str:
        return "World" if number == WORLD else f"{number}  {self.place(number)}".rstrip()

    @cached_property
    def famicom(self) -> Dict[int, int]:
        """Map here -> the map of the Famicom that is the same place."""
        return self.rom.famicom()

    @cached_property
    def partners(self) -> Dict[int, int]:
        """The same, one map here for each there: the first of several that show parts or copies of it."""
        out = {}
        for here, there in sorted(self.famicom.items()):
            out.setdefault(there, here)
        return {here: there for there, here in out.items()}

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Does the event with this summary belong to the person or trigger?"""
        return f" at {item['x']},{item['y']}:" in summary

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        raise NotImplementedError

    # ------------------------------------------------------------ music
    @cached_property
    def samples(self) -> List[dict]:
        """The waves the four voices play: ``{name, make}``; ``make()`` returns a second of one as WAV."""
        return [{"name": f"wave{k:03d}", "make": lambda k=k: self.sound.wav(k)} for k in self.sound.waves()]


# ------------------------------------------------------------------ pictures
def side(frames, gap: int = 0) -> Image.Image:
    """Pictures next to each other, each in the middle of a field of the largest size, standing on one line."""
    w, h = max(f.width for f in frames) + gap, max(f.height for f in frames)
    out = Image.new("RGBA", (w * len(frames), h))
    for i, frame in enumerate(frames):
        out.paste(frame, (i * w + (w - frame.width) // 2, h - frame.height))
    return out


def tiles(found, colours, across: int = 16) -> Image.Image:
    """A sheet of ``[(tile, row of colours)]``, a tile being 64 numbers of colours."""
    sheet = tool("ff4_wsc_media").Picture(8 * across, 8 * max(1, -(-len(found) // across)))
    for k, (tile, row) in enumerate(found):
        sheet.tile(tile, 8 * (k % across), 8 * (k // across), 16 * row)
    return image(sheet, colours, clear=True)


# ------------------------------------------------------------------ tables
SIZE = {"u8": 1, "u16": 2, "u24": 3, "u32": 4, "s32": 4}


class WscTables(DataContext):
    """Records of FFSentinel's JSON of the cartridge, with names put to their numbers. The fields that both versions have are called as
    in the Famicom edition, so that Compare can set them beside each other."""
    ENGINE_NOTE = ""
    TABLES: Dict[str, tuple] = {}          # table -> (label, columns)
    SOURCE: Dict[str, tuple] = {}          # table -> tables of the JSON whose rows it joins, each a name or (name, first row)
    OWN_BYTES: Dict[str, dict] = {}        # fields whose bytes the JSON gives under another name
    HIDDEN = frozenset()                   # tables whose fields in the JSON all have another name here
    MEANING: Dict[tuple, str] = {}
    NAMED: Dict[str, tuple] = {}           # table -> (list of texts, number of row 0)

    def __init__(self, game=None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index = game, game and game.rom, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in self.TABLES.items()}

    def available(self) -> bool:
        return self.game is not None

    @cached_property
    def words(self) -> dict:
        """Names of bits, from the Famicom version: the numbers mean the same here."""
        raise NotImplementedError

    def bits(self, value, names):
        return Bits(value, [n or f"bit {i}" for i, n in enumerate(self.words[names])])

    def _sources(self, key):
        return [(s, 0) if isinstance(s, str) else s for s in self.SOURCE.get(key, ())]

    def meaning(self, key, name) -> str:
        text = self.MEANING.get((key, name))
        if text:
            return text
        for source, _first in self._sources(key):
            table = self.game.book["tables"][source] if self.game else tool(self.BOOK).BOOK["tables"][source]
            if any(f[0] == name for f in table["fields"]) or name in self.OWN_BYTES.get(key, ()):
                return f"{table.get('note') or 'as on the Famicom'} | table {source}" + (f" at {table['at']}" if "at" in table else "")
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        """Field -> its bytes in the joined record."""
        if key not in self._maps:
            out, start = dict(self.OWN_BYTES.get(key, {})), 0
            for source, _first in self._sources(key):
                for f in tool(self.BOOK).BOOK["tables"][source]["fields"]:
                    if key not in self.HIDDEN:
                        out.setdefault(f[0], list(range(start, start + SIZE[f[1]])))
                    start += SIZE[f[1]]
            self._maps[key] = out
        return self._maps[key]

    def _body(self, key, i) -> bytes:
        out = b""
        for source, first in self._sources(key):
            t = self.game.book["tables"][source]
            if first + i < t["count"]:
                out += self._record(source, first + i)
        return out

    def _record(self, source, i) -> bytes:
        """The bytes of row ``i`` of a table of the JSON."""
        t = self.game.book["tables"][source]
        at = int(t["at"], 16) + t["size"] * i
        return bytes(self.rom.b[at:at + t["size"]])

    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            if key not in self.specs:
                raise KeyError(key)
            rows = getattr(self, "_rows_" + key)()
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    def pair(self, key, i) -> tuple:
        """(name on the cartridge, borrowed English or "") of a record."""
        name, first = self.NAMED[key]
        return self.game.own(name, first + i), self.game.lent(name, first + i)

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        if key == "formations":
            return self._line_up(i)
        if key in self.NAMED:
            return self.game.marked(*self.pair(key, i))
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def _named(self, key, i, **more) -> Row:
        return Row(i, self.game.marked(*self.pair(key, i)), **more)

    @staticmethod
    def formation_of(number: int, _row=None) -> tuple:
        """(formation, whether its second line-up comes) that a number in a row of the encounters or in a script names."""
        return number & 0x7F, bool(number & 0x80)

    def met(self, number, row=None) -> str:
        """The line-up that such a number names."""
        return self._line_up(*self.formation_of(number, row))

    def chest_text(self, item) -> str:
        return self.game.line("chests", item)

    def _chests(self) -> Dict[int, list]:
        """Chest -> [(map, x, y)]."""
        out = defaultdict(list)
        for number in self.game.every_map:
            for c in self.game.objects(number)["chests"]:
                out[c["number"]].append((number, c["x"], c["y"]))
        return dict(sorted(out.items()))

    def engine_view(self, key, row):
        return []


# ------------------------------------------------------------------ scripts
class WscEventService:
    """The interface of ``services.scripts.EventService`` for a cartridge whose people and squares start scripts. A script line is
    ``(op, text, links)``; the text begins with the place of the command, since jumps name places."""
    USAGE = ("items", "flag", "dialogue", "formations", "map", "op")
    BLOCK = 32                             # scripts per entry of a list by number
    BY_MAP = 0

    def __init__(self, game):
        self.game, self._index, self._kept = game, None, {}
        self.does = {}                     # line -> what its command does, the same for this version and the PlayStation's
        self.deeds = {}                    # line -> what it does to the story, the same for every version; "" for one that only shows something

    def lines(self, start) -> list:
        """A script with every part it can go on to, in the order of the file. ``start`` tells it apart from all others."""
        if start not in self._kept:
            self._kept[start] = self._read(start)
        return self._kept[start]

    def _line(self, place, op, values):
        text, links = self.told(op, values)
        text = f"{place}  {text}"
        self.does[text] = repr(self._does(op, values))
        deed = self._deed(op, values)
        self.deeds[text] = repr(tuple(deed)) if deed else ""
        return op, text, links

    def _deed(self, _op, _values):
        """What a command does to the story, or ``None``, for editions whose commands have another layout."""
        return None

    @cached_property
    def by_number(self) -> dict:
        """Every script of the lists by the number that calls it, as an event."""
        return {self._called(group, e["event_id"]): e for group, _pack, block in self.maps() if group != self.BY_MAP for e in self.events(group, block)["events"]}

    @staticmethod
    def _called(_group, number):
        return number

    def _event(self, number, title, lines):
        said = next((text.partition(" text ")[2].partition(" ")[2] for _op, text, links in lines if any(k == "dialogue" for k, _n in links)), "")
        first = said or next((text.partition("  ")[2] for _op, text, _links in lines), "")
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"{title}: {first[:80]}"}

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "items":
            return f"thing {n} {self.game.item(n)}".rstrip()
        if kind == "formations":
            return f"formation {n} {self.game.tables.name('formations', n)}"
        if kind == "map":
            return f"map {self.game.map_label(n)}"
        return f"text {n}" if kind == "dialogue" else f"flag {n}" if kind == "flag" else f"{kind} {n}"

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]"""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                for i, event in enumerate(self.events(group, number)["events"]):
                    for line, (op, _text, links) in enumerate(event["scripts"]):
                        if op >= 0:
                            index["op", op].append((group, number, i, line))
                        for link in links:
                            index[link].append((group, number, i, line))
            self._index = dict(index)
        return self._index


def one_line(text: str) -> str:
    """A text without line ends and double blanks."""
    return " ".join(re.sub(r"\s*\n\s*", " / ", text.replace("\u3000", " ")).split()).strip("/ ")
