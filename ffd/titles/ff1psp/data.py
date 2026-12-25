"""Final Fantasy of the PSP line: the 20th Anniversary Edition for PSP, the 3DS version and the old Android version: the loaded files.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff1-psp.md``. All three hold one game. The PSP keeps maps, pictures
and texts in the open, its tables and event scripts in an encrypted program; the 3DS image has everything; the Android app has the program only,
since it fetched the rest from the publisher. So one lends the other what it lacks, and what is borrowed says so. Monsters, things, spells, maps,
chests, lines and scripts keep the numbers of *Dawn of Souls*; five pieces of armour and a spell stand between them. New is Labyrinth of Time, the
maps from 212 on. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ff1gba.data import CHAOS, FIRST, KINDS, Ff1GbaGame
from ..ff1wsc.data import ROOM
from ..ffsentinel import tool
from ..origins import pil
from ..wsc_common import WORLD, one_line
from .textures import texture

PSP, N3DS, ANDROID = KEYS = ("ff1-psp", "ff1-3ds", "ff1-android")
LABELS = {PSP: "PSP (20th Anniversary)", N3DS: "Nintendo 3DS", ANDROID: "Android (old version)"}
NAMES = {PSP: "the PSP version", N3DS: "the 3DS version", ANDROID: "the Android version"}
LABYRINTH = 212                            # maps from here on belong to Labyrinth of Time
SQUARE, SMALL = 32, 8                      # dots of a square, and of one of the world as shown
CLOSED = "the program of the disc is encrypted, so its numbers cannot be read; load the 3DS version or the Android app, which lend theirs"


class Ff1PspGame(Ff1GbaGame):
    """``path``: the edition's own file. ``program``: the file that lends tables and scripts; ``files``: the one that lends texts, maps and pictures;
    ``music``: the 3DS version, which alone has songs that can be read."""
    TOOL = "ff1_psp"

    def __init__(self, key, path, program=None, files=None, version="", music=None):
        self._recordings = music
        self._lent = program and program[1], files and files[1]
        self.program_from, self.files_from = program and program[0], files and files[0]
        super(Ff1GbaGame, self).__init__(key, path, None, version)       # its own lists of texts stand below
        rom = self.rom
        self.open = rom.b is not None      # whether tables and scripts can be read
        borrowed = [f"{what} borrowed from {NAMES[of]}" for what, of in (("tables, shops, chests and scripts", self.program_from), ("texts, maps and pictures", self.files_from)) if of]
        self.version = f"{LABELS[key]}, {version}" + "".join(f"; {b}" for b in borrowed) + ("" if self.open else "; " + CLOSED)
        reader = tool("ff1_psp")
        lines = reader.BOOK["program"]["lines"]["count"]
        counts = {"lines": lines if self.open else 0, "archive": len(self.archive_lines), "spells": rom.count("spells"), "monsters": rom.count("monsters"), "classes": 12, "plans": rom.maps_count, "dungeons": 4,
                  "spells_told": 65, "items": 44, "weapons": 68, "armour": 76, "keys": 37}
        self.book = {**rom.book, "texts": {name: {"count": n} for name, n in counts.items()}, "maps": {**rom.book["maps"], "count": rom.maps_count}}
        self.book["texts"] = {**self.book["texts"], **{name: self.book["texts"][name] for name in self.TEXTS}}
        self.every_map = tuple(range(rom.maps_count))
        self.map_numbers = self.every_map if rom.files is not None else ()
        if rom.files is None:              # the app alone: what is on a map is known, not the map
            rom.layer = lambda number: [[0]]

    TEXTS = {"lines": "Lines of people and squares", "archive": "Texts of the maps, as they lie in the archive", "spells": "Names: spells and acts of monsters", "monsters": "Names: monsters", "classes": "Names: classes", "plans": "Names: places",
             "spells_told": "What a spell does"}

    def _reader_with_pictures(self):
        media = tool("ff1_psp_media").Media(self.path, *self._lent)
        media.texture = texture
        return media

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256("|".join(map(str, (self.path, *self._lent))).encode()).hexdigest()

    @cached_property
    def tables(self):
        from .tables import Ff1PspTables
        return Ff1PspTables(self)

    @property
    def borrowed(self) -> str:
        """What stands beside a record that another version lends."""
        return f"borrowed from {NAMES[self.program_from]}" if self.program_from else ""

    # ------------------------------------------------------------- text
    @cached_property
    def archive_lines(self) -> List[tuple]:
        """[(pack, number)] of every text of the maps."""
        files = self.rom.files
        if files is None:
            return []
        packs = sorted(n[2:-4].lower() for n in files.rows if n.startswith("USEVM") and n != "USEVMCMN12.PCK")        # that one is the same in small letters
        return [(p, i) for p in packs for i in range(len(self.rom.messages("us" + p + ".pck")))]

    def own(self, name, i):
        rom = self.rom
        if name == "archive":
            pack, number = self.archive_lines[i]
            return one_line(rom.said(pack, number))
        if name == "lines":
            return one_line(rom.line(i)) if self.open else ""
        if name == "dungeons":
            return DUNGEONS[i]
        if name == "spells":
            return (rom.spell(i) or (f"spell {i}" if rom.files is None else "")) if i else ""
        text = super().own(name, i).replace("\u2019", "'")
        return text or (f"{name[:-1] if name != 'classes' else 'class'} {i}" if rom.files is None and name in ("monsters", "classes") else "")

    def said_on(self, number, i) -> str:
        """Line ``i`` as somebody says it on map ``number``."""
        return one_line(self.rom.line(i, number)) if number is not None else self.own("lines", i)

    @cached_property
    def things(self):
        """The number of everything that has a name; without the archive that names them, of everything."""
        return [n for kind, first in FIRST.items() for n in range(first + 1, first + self.book["texts"][kind]["count"]) if self.rom.files is None or self.rom.name(n)]

    def item(self, i):
        return super().item(i) or (f"{KINDS[self.rom.split(i)[0]]} {self.rom.split(i)[1]}" if i else "")

    def act(self, i):
        name = self.own("spells", i)
        thing = None if not name.startswith("act ") else self.done_by.get(i)
        return f"what {self.item(thing)} does" if thing else f"row {i}" if name.startswith("act ") else name

    @cached_property
    def done_by(self):
        return super().done_by if self.open else {}

    # ------------------------------------------------------------- maps
    def place(self, number):
        name = "World" if number == WORLD else self.own("plans", number)
        if number >= LABYRINTH:
            return f"{name}, map {number}"
        return super().place(number) if self.open and self.rom.files is not None else name + (f": {ROOM[number]}" if number in ROOM and name else "")

    def area(self, number):
        if number >= CHAOS or self.rom.files is None:                               # a dungeon is asked for in the program, and its name in the archive
            return self.own("plans", number) or f"map {number}" if number >= LABYRINTH or not self.open or self.rom.files is None else super().area(number)
        return super().area(number)

    def objects(self, number):
        if not self.open:
            return {"exits": [], "triggers": [], "people": [], "chests": []}
        return super().objects(number)

    def map_layers(self, number, closed=False):
        return self.media.map_layers(number, closed)

    def drawn_map(self, number, closed=False, dots=SQUARE):
        """A map from its squares, each kind cut once. ``dots``: size of a square in the picture."""
        rows = self.rom.layer(number)
        out = Image.new("RGBA", (dots * len(rows[0]), dots * len(rows)), (0, 0, 0, 255))
        for sheet, squares in self.map_layers(number, closed):
            sheet, cut = self._sheet(sheet), {}
            for y, line in enumerate(squares):
                for x, e in enumerate(line):
                    if e is None:
                        continue
                    if e not in cut:
                        cut[e] = _square(sheet, *e, dots)
                    if cut[e] is not None:
                        out.alpha_composite(cut[e], (dots * x, dots * y))
        return out

    def _sheet(self, sheet):
        """A picture of the reader as one of Pillow; the last few stay in memory."""
        kept = self.__dict__.setdefault("_sheets", {})
        if id(sheet) not in kept:
            while len(kept) > 7:
                del kept[next(iter(kept))]
            kept[id(sheet)] = sheet, pil(sheet)
        return kept[id(sheet)][1]

    def squares(self, number, closed=False):
        """The squares that map ``number`` is laid from, 16 in a row."""
        rows = self.rom.layer(number)
        layers = [(self._sheet(s), squares) for s, squares in self.map_layers(number, closed)]
        looks = {}
        for y, line in enumerate(rows):
            for x, n in enumerate(line):
                looks.setdefault(n, []).append((x, y)) if n not in looks else None
        out = Image.new("RGBA", (16 * SQUARE, SQUARE * max(1, -(-len(looks) // 16))))
        for k, n in enumerate(sorted(looks)):
            x, y = looks[n][0]
            for sheet, squares in layers:
                cut = _square(sheet, *squares[y][x], SQUARE) if squares[y][x] else None
                if cut is not None:
                    out.alpha_composite(cut, (k % 16 * SQUARE, k // 16 * SQUARE))
        return out

    def map_image(self, number):
        """(image, pixels per square); the world with 8 for a square, all others as they are, with everybody who can stand there."""
        if number not in self._images:
            dots = SMALL if number == WORLD else SQUARE
            picture = self.drawn_map(number, dots=dots)
            for x, y, figure in self.standing(number):
                picture.alpha_composite(figure, (max(0, dots * x + dots // 2 - figure.width // 2), max(0, dots * (y + 1) - figure.height)))
            if len(self._images) >= self.kept // 2:
                self._images.pop(next(iter(self._images)))
            self._images[number] = picture, dots
        return self._images[number]

    def standing(self, number):
        for p in self.objects(number)["people"] if number != WORLD else ():
            if p["look"] < len(self.media.looks()):
                frames, stands = self.media.look_images(p["look"]), self.media.look_stands(p["look"])
                k = stands[p["way"]] if p["way"] < len(stands) else 0
                if k < len(frames) and frames[k] is not None:
                    yield p["x"], p["y"], pil(frames[k])

    def notes(self, number):
        if not self.open:
            rows = self.rom.layer(number)
            return [f"{len(rows[0])} x {len(rows)} squares", f"layer {self.rom.layers[number]}, pictures {self.rom.tiles_of(number)}", "", "Who stands here, where its ways lead, chests and battles:", CLOSED + "."]
        lines = super().notes(number)
        if self.program_from:
            lines.insert(1, f"people, ways, chests and battles: {self.borrowed}")
        if self.files_from:
            lines.insert(1, f"picture and names: borrowed from {NAMES[self.files_from]}")
        if self.rom.files is not None and self.rom.files.kind == "3ds":
            lines.append("drawn flat from its squares: the 3DS builds a model from them")
        return lines

    @cached_property
    def fees(self):
        return super().fees if self.open else {}

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff1PspEventService
        return Ff1PspEventService(self)

    # --------------------------------------------------------- pictures
    def pictures(self, kind):
        from .pictures import pictures
        return pictures(self, kind)

    def picture_of(self, table, row):
        """As before, for a record that has a picture: the Golden Staff names none."""
        at = super().picture_of(table, row)
        shown = self.rom.files is not None and (table != "weapons" or self.media.weapon_images(row.id))
        return at if shown else None

    def frames(self, kind, i, *more):
        found = [pil(p) for p in getattr(self.media, kind + "_images")(i, *more) if p is not None and p.width and p.height]
        return found or [Image.new("RGBA", (16, 16))]

    # ------------------------------------------------------------ music
    @cached_property
    def _music(self):
        """(image of the 3DS version, {name: place}) that has the songs as streams, or ``None``."""
        rom = self.rom
        path = self._recordings
        if path is None:
            return None
        image = rom.own.image if self.key == N3DS else tool("ctr").Ctr(path)
        return image, tool("ctr_sound").songs(image)

    @cached_property
    def song_names(self) -> Dict[int, str]:
        """Number of a song -> its title in the game's own player."""
        if self.rom.files is None:
            return {}
        numbers = [*range(1, 35), *range(62, 67)]
        return dict(zip(numbers, self.rom.messages("fm_mplayer.pck")))

    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        out = defaultdict(list)
        for number in self.every_map if self.open else ():
            where = ROOM.get(number, self.area(number))
            if where and where not in out[self.song(number)]:
                out[self.song(number)].append(where)
        return out

    @cached_property
    def songs(self) -> List[dict]:
        if self._music is None:
            return []
        image, places = self._music
        lent = "" if self.key == N3DS else f" ({NAMES[N3DS]}'s recording)"
        make = lambda at: lambda: tool("ctr_sound").Sound(image.read(*at)).wav()
        return [{"number": n, "name": f"song{n:02d}", "title": self.song_names.get(n, "") + lent, "where": self.song_uses.get(n, []), "make": make(places[f"bgm{n:02d}"]), "ext": ".wav"} for n in (int(name[3:]) for name in sorted(places))]

    @cached_property
    def samples(self) -> List[dict]:
        if self._music is None:
            return []
        image, _places = self._music
        sound = tool("ctr_sound")
        found = [w for name, at in image.files.items() if name.lower().endswith(".bcsar") for w in sound.waves(image.read(*at))]
        return [{"name": f"sound{i:03d}", "make": lambda w=w: sound.Sound(w).wav()} for i, w in enumerate(found)]

    def tune(self, number) -> Optional[str]:
        return self.song_names.get(number)


DUNGEONS = ("Earthgift Shrine", "Hellfire Chasm", "Lifespring Grotto", "Whisperwind Cove")


def _square(sheet, n, mirrored, upside, dots):
    across = sheet.width // SQUARE
    x, y = n % across * SQUARE, n // across * SQUARE
    if y >= sheet.height:
        return None
    cut = sheet.crop((x, y, x + SQUARE, y + SQUARE))
    if not cut.getchannel("A").getbbox():
        return None
    if mirrored:
        cut = cut.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if upside:
        cut = cut.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return cut if dots == SQUARE else cut.resize((dots, dots), Image.Resampling.BOX)


def game_of(data, key: str) -> Optional[Ff1PspGame]:
    """The loaded game of an edition, shared by every view, or ``None``. It is read again when what lends to it comes or goes."""
    file = data.titles.get(key)
    if file is None:
        return None
    lender = lambda *keys: next(((k, data.titles[k].path) for k in keys if k in data.titles), None)
    program = lender(N3DS, ANDROID) if key == PSP else None
    files = lender(PSP, N3DS) if key == ANDROID else None
    music = data.titles[N3DS].path if N3DS in data.titles else None
    if getattr(file, "lent", None) != (program, files, music) or getattr(file, "game", None) is None:
        file.game, file.lent = Ff1PspGame(key, file.path, program, files, file.version, music), (program, files, music)
    return file.game
