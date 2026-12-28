"""Final Fantasy III for PSP (USA), read from its disc.

The disc holds the data of the Nintendo DS game under the makers' names, so everything here is that game's (``ff3nds``) but for what the disc does in its own
way: texts in three languages, pictures, songs and sounds, effects, the worlds' squares. Its program is encrypted and stays closed; the rules of battle are proved
for the cartridge only, so the pages of battle are with the Nintendo DS entry. Readers: FFSentinel's ``ff3_psp.py`` and ``ff3_psp_media.py``; formats and
evidence in its ``docs/games/ff3-psp.md``. No Tk.
"""
from __future__ import annotations

from functools import cached_property
from typing import Dict, List, Optional

from ..ff3nds.data import Ff3NdsGame, Line
from ..ffsentinel import tool

KEY = "ff3-psp"
LABELS = {KEY: "PSP"}
#: the lists of messages, with what they hold
LISTS = {"battle": "battle", "item": "things, magic and their descriptions", "menu": "menus", "permanent": "names and words used everywhere", "prologue": "the prologue",
         "special": "special", "maps": "maps, all in one list", "gallery": "the gallery", "mognet": "Mognet"}


class Ff3PspGame(Ff3NdsGame):
    key = KEY
    saves = ()
    saves_note = ""

    def __init__(self, path, version: str = "USA"):
        self.path, self.version, self.saved, self.disc = str(path), f"PSP, {version}", None, None
        self.reader = tool("ff3_psp").Game(self.path)

    @property
    def fingerprint(self) -> str:
        return f"ff3psp-1:{self.reader.rom.code}"

    @property
    def rules(self):
        raise AttributeError("the rules are proved for the Nintendo DS cartridge only")

    @cached_property
    def map_reader(self):
        return tool("ff3_psp").Maps(self.reader)

    @cached_property
    def media(self):
        return tool("ff3_psp_media").Media(self.reader)

    # ------------------------------------------------- pictures and sound
    @cached_property
    def flat(self) -> dict:
        """The 2D files by name; those with English words begin with ``E/``."""
        return self.media.flat("E")

    @cached_property
    def effects(self):
        return tool("ff3_psp_media").Effects(self.reader)

    def sound_name(self, _bank: int, _number: int) -> str:
        return ""                                           # the disc's archives of sounds have no names

    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @cached_property
    def songs(self) -> List[dict]:
        """The songs of the 3D game, then those of the Famicom, as the disc holds them: ATRAC3plus in RIFF, which nothing here decodes."""
        rows, read = self.media.songs(), self.reader.rom.file
        return [{"number": n, "name": f"{kind}{n:02d}", "title": title + ("" if kind == "def" else ", Famicom"), "where": self._heard(n), "ext": ".at3", "make": lambda f=files[kind]: read(f)}
                for kind in ("def", "bit") for n, title, files in rows]

    @cached_property
    def samples(self) -> List[dict]:
        wav, out = tool("ff3_psp_media").wav, []
        for name in self.media.banks():
            short = name.rpartition("/")[2].partition(".")[0].lower()
            out += [{"name": f"{short}_{i:02d}", "make": lambda r=rate, w=wave: wav(r, w)} for i, (rate, wave) in enumerate(self.media.waves(name))]
        return out

    # ------------------------------------------------------------- texts
    def texts(self) -> Dict[str, object]:
        """Label -> function that gives the messages (``Line``): the nine lists in English, then in French and Spanish."""
        def lines(language, name):
            return [Line(number, text) for number, _a, _b, text in self.reader.lists(language)[name] if number is not None]
        languages = tool("ff3_psp").LANGUAGES
        return {(f"{name}: {what}" if language == "E" else f"{name}, {languages[language]}"): (lambda k=language, n=name: lines(k, n)) for language in languages for name, what in LISTS.items()}


def game_of(data, key: str) -> Optional[Ff3PspGame]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = Ff3PspGame(files.path, files.version or "USA")
    return files.game
