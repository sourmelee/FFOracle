"""Final Fantasy III for Nintendo DS (USA), read from its cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff3-nds.md`` and ``ff3-nds-rules.md``. So far the tables,
the texts and the rules of battle are read; maps, event scripts, pictures and sound are not, and the edition has no pages for them. No Tk.
"""
from __future__ import annotations

from functools import cached_property
from typing import Dict, List, Optional

from ..ffsentinel import tool

KEY = "ff3-nds"
LABELS = {KEY: "Nintendo DS"}
CODE = b"AFFE"                              # the cartridge's own code at 0Ch of its header: the American release
#: the files of messages that stay loaded, with what they hold
PERMANENT = {"eureka_battle.msd": "battle", "eureka_item.msd": "things, magic and their descriptions", "eureka_menu.msd": "menus",
             "eureka_mognet.msd": "Mognet", "eureka_permanent.msd": "names and words used everywhere", "eureka_prologue.msd": "the prologue",
             "eureka_special.msd": "special"}
JAPANESE = "Still in Japanese"


class Line(list):
    """The strings of one message, with the number the game knows it by."""

    def __init__(self, number, text):
        super().__init__([[text]])
        self.number = number


class Ff3NdsGame:
    key = KEY

    def __init__(self, path, version: str = "USA"):
        self.path, self.version = str(path), f"Nintendo DS, {version}"
        self.reader = tool("ff3_nds").Game(self.path)

    @property
    def fingerprint(self) -> str:
        return f"ff3nds-1:{self.reader.rom.code}"

    @cached_property
    def tables(self):
        from .tables import Ff3NdsTables
        return Ff3NdsTables(self)

    @cached_property
    def rules(self):
        from .battle import Rules
        return Rules(self)

    def picture_of(self, _table, _row):
        return None                         # pictures are not read yet

    # ------------------------------------------------------------- texts
    def messages(self, file: str) -> List[Line]:
        """The numbered messages of one file, in the file's order."""
        read = tool("ff3_nds").messages
        return [Line(number, text) for number, _a, _b, text in read(self.reader.rom.file(file)) if number is not None]

    def japanese(self) -> List[Line]:
        """Every message that the American cartridge still holds in Japanese, each with its file before the text."""
        module = tool("ff3_nds")
        return [Line(number, f"[{file}] {text}") for file in self.reader.message_files()
                for number, _a, _b, text in module.messages(self.reader.rom.file(file)) if number is not None and module.japanese(text)]

    def texts(self) -> Dict[str, object]:
        """Label -> function that gives the messages (``Line``), the files that stay loaded first, then those of the maps."""
        files = self.reader.message_files()
        out = {f"{name}: {what}": (lambda name=name: self.messages(name)) for name, what in PERMANENT.items() if name in files}
        out[JAPANESE] = self.japanese
        out.update({name: (lambda name=name: self.messages(name)) for name in files if name not in PERMANENT})
        return out


def game_of(data, key: str) -> Optional[Ff3NdsGame]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = Ff3NdsGame(files.path, files.version or "USA")
    return files.game
