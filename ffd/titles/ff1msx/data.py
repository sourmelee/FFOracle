"""Final Fantasy for MSX2 (Micro Cabin, 1989): the loaded game disk.

The game keeps the Famicom's tables, texts and maps byte for byte, in files with names; its pictures, people, songs and program are its own.
FFSentinel's ``ff1_msx.py`` puts the bytes back to where the cartridge has them, so that everything of ``ff1nes`` that reads numbers reads
these too; formats and evidence are in its ``docs/games/ff1-msx.md``. The disk with the English translation, or the American cartridge,
stands in for the English beside the Japanese; the translated disk in the first field is read by itself. Nothing here needs Tk.
"""
from __future__ import annotations

from functools import cached_property
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

from ..ff1nes.data import MAPS, WORLD, Ff1Game
from ..ff1wsc.data import american
from ..ffsentinel import tool

KEY, ENGLISH, USER = "ff1-msx", "ff1-msx-english", "ff1-msx-user"
LABELS = {KEY: "MSX2"}
#: file of a song -> what it is for, where neither the list of maps nor the world says it
SONGS = {"OPENING": "the opening", "PRERO": "the title", "SHOP": "shops", "MENU": "menu", "SENTOH": "battle", "SYO_RI": "a battle is won", "ENDING": "the end", "DIED": "all are dead",
         "SAVE_": "saving", "GET": "something is given", "RANCHON": "nothing plays it"}
FIRST_SOUND = 25                           # the cartridge has 24 songs
WORLDLY = {"on foot, by canoe": "World", "by ship": "the ship", "by airship": "the airship"}


def pil(picture, clear: bool = False) -> Image.Image:
    """A picture of FFSentinel's reader; ``clear``: dot 0 is seen through."""
    image = Image.frombytes("RGB", (picture.wide, picture.high), picture.rgb()[2])
    if clear:
        image = image.convert("RGBA")
        image.putalpha(Image.frombytes("L", image.size, bytes(255 if v else 0 for v in picture.dots)))
    return image


def grounds(rom, art):
    """(maps, world): FFSentinel's readers of the cartridge, which know what the squares do, with the pictures of the disk ``art``."""
    reader, places, b = tool("ff1_nes_media"), tool("ff1_msx").BOOK["squares"], rom.b
    maps, world = reader.Maps(rom), reader.World(rom)

    def lines(sheet, tiles):
        """A square of four tiles as 16 lines of red, green and blue, the way the shared pages ask for it."""
        colours = [bytes(c) for c in art.file(sheet).colours]
        return [b"".join(colours[c] for c in line) for line in art.square(sheet, tiles)]

    def square(m, v):
        n = maps.tiles(m)
        first = int(reader.M["squares"]["tiles"], 16) + 0x200 * n
        return lines(places["sets"] % n, [b[first + 0x80 * i + v] & 0x7F for i in range(4)])
    maps.square, maps.picture = square, art.map
    world.square, world.picture = lambda v: lines(places["world"], [b[int(t, 16) + v] for t in reader.M["world"]["tiles"]]), art.world
    return maps, world


class Ff1MsxGame(Ff1Game):
    """Reads one game disk. ``names``: a disk with the English translation, or an American cartridge; ``user``: the disk with the saved game."""
    saves_note = "Load the user disk (disk 2 of 2) in Project > Sources to read its saved game."

    def __init__(self, key: str, path, names=None, version: str = "", lender: str = "", user=None):
        reader = tool("ff1_msx")
        self.key, self.path, self.names, self.lender, self.user = key, str(path), names, lender, user
        self.rom = reader.Rom(self.path)
        if names is not None and not self.rom.latin:
            self.rom.other = (tool("ff1_nes") if Path(str(names)).suffix.lower() == ".nes" else reader).Rom(str(names))
        self.art = tool("ff1_msx_media").Media(self.rom)
        self.media, self.ground = grounds(self.rom, self.art)
        self.battle = None                 # the Famicom's pictures of a battle: this game has its own
        self.book, self.own = tool("ff1_nes").BOOK, reader.BOOK
        self.version = "MSX2, " + (version or "Japan") + (f", with English borrowed from {lender or 'another version'}" if self.rom.other is not None else "")
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    def without_english(self) -> "Ff1MsxGame":
        return Ff1MsxGame(self.key, self.path, None, self.version.removeprefix("MSX2, ").partition(", with English")[0], user=self.user)

    @cached_property
    def tables(self):
        from .tables import Ff1MsxTables
        return Ff1MsxTables(self)

    @cached_property
    def people(self):
        from .scripts import MsxPeople
        return MsxPeople(self)

    @cached_property
    def saves(self):
        from .saves import saves
        return saves(self)

    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    # ------------------------------------------------------------- maps
    def map_image(self, number: int):
        """(image, pixels per square), as on the Famicom: people who are there in a new game stand on a map, the world is drawn at half size."""
        if number not in self._images:
            if number == WORLD:
                whole = pil(self.ground.picture())
                result = whole.resize((whole.width // 2, whole.height // 2), Image.Resampling.BOX), 8
            else:
                image = pil(self.media.picture(number, people=False))
                for p in self.objects(number)["people"]:
                    if p["there"]:
                        figure = pil(self.art.figure(self.media.look(p["who"])), True)
                        image.paste(figure, (16 * p["x"], 16 * p["y"]), figure)
                result = image, 16
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    # ------------------------------------------------------------ music
    @cached_property
    def song_files(self) -> Dict[int, str]:
        """Song -> its file. A song has the number of the cartridge's with the same tune, so that both editions can be compared."""
        return {n: name for name, n in sorted(self.own["songs"]["famicom"].items(), key=lambda x: x[1]) if name + ".BGM" in self.rom.disk.files}

    def _song(self, file: int) -> int:
        """The number of the song in file ``file`` of the disk."""
        return self.own["songs"]["famicom"][self.rom.disk.numbers[file][:-4]]

    def song(self, number: int) -> int:
        """The song of a map stands in a list of its own (MAIN.COM 057D)."""
        return self._song(self.rom.disk.at(self.own["songs"]["by_map"], MAPS)[number])

    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> the places whose maps have it, or what else it is for."""
        out = {i: [SONGS[name]] if name in SONGS else [] for i, name in self.song_files.items()}
        for how, file in self.own["songs"]["world"].items():
            out[self._song(file)].append(WORLDLY[how])
        for number in range(MAPS):
            if self.area(number) not in out[self.song(number)]:
                out[self.song(number)].append(self.area(number))
        return out

    @cached_property
    def songs(self) -> List[dict]:
        """The 21 songs and the 18 sounds, each as MIDI."""
        reader, disk = tool("ff1_msx_sound"), self.rom.disk
        songs, effects = reader.songs(disk), reader.effects(disk)
        out = [{"number": i, "name": f"song{i:02d}_{name.lower().strip('_')}", "title": name, "where": self.song_uses[i], "make": lambda s=songs[name]: s.midi(2)} for i, name in self.song_files.items()]
        return out + [{"number": FIRST_SOUND + i, "name": f"sound{i + 1:02d}", "title": f"sound {i + 1}", "where": [], "make": lambda n=i: effects.song(n).midi()} for i in range(len(effects.pieces))]

    samples: List[dict] = []


def game_of(data, key: str) -> Optional[Ff1MsxGame]:
    """The loaded game of the edition, shared by every view, or ``None``. English comes from a translation laid over the disk, else from the
    translated disk, else from the American cartridge."""
    files = data.titles.get(key)
    if files is None:
        return None
    base = getattr(files, "base", None)
    disk = files if base is not None else data.titles.get(ENGLISH)
    names, lender = (disk.path, "a fan translation") if disk is not None else (american(data), "the American cartridge")
    user = getattr(data.titles.get(USER), "path", None)
    game = getattr(files, "game", None)
    if game is None or (game.names, game.user) != (names, user):
        files.game = Ff1MsxGame(key, (base or files).path, names, (base or files).version, lender, user)
    return files.game
