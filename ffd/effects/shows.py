"""The battle shows of the SNES games - spells, summons, weapons, items, commands - played by the cartridge's own program.

FFSentinel's bench (``snes_bench``) runs the battle program of the loaded cartridge; its stages (``ff4_snes_stage`` ...) set up a
battle and ask it for one show after another. Here the shows get their names, and a ``Reel`` runs one of them in the background and
keeps what the picture chip needs for every frame; ``snes_screen`` draws from that. How the bench works and what it leaves out:
FFSentinel ``docs/platforms/snes-bench.md``. Nothing here needs Tk.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Dict, List

from PIL import Image

from . import snes_screen

#: edition -> (reader module, class) of its stage
STAGES = {"ff4-snes": ("ff4_snes_stage", "Ff4Stage"), "ff5-snes": ("ff5_snes_stage", "Ff5Stage"), "ff6-snes": ("ff6_snes_stage", "Ff6Stage")}
#: editions with the same scripts whose own program is not run -> the cartridge that lends its shows
LENDERS = {"ff4-psx": "ff4-snes", "ff5-psx": "ff5-snes", "ff5-gba": "ff5-snes", "ff6-psx": "ff6-snes", "ff6-gba": "ff6-snes"}
OTHER_COLOURS = 0x20                       # bit of the background number in FF4 (03/F76E)
#: table that names a group of shows; every other group is one of spells and attacks
NAMED = {"Weapons": "items", "Items": "items", "Tools of a member": "items", "Commands": "commands", "Animals, Gaia and others": "other_actions"}
RATE = 60.0988                             # frames a second of the American and the Japanese console
MOST = 1200                                # frames after which a show that has no end is left alone
MEMBER, MONSTER = "member", "monster"
BLOCK = 0x1000


@dataclass(frozen=True)
class Entry:
    group: str
    number: int
    name: str
    show: object

    @property
    def label(self) -> str:
        return f"{self.number:03d}  {self.name}".rstrip()


class Shows:
    """What a cartridge can show. ``game``: the edition on the page; ``cartridge``: the loaded cartridge that plays, often the same."""

    def __init__(self, game, cartridge):
        from ..titles.ffsentinel import tool
        module, name = STAGES[cartridge.key]
        self.game, self.cartridge, self.borrowed = game, cartridge, game is not cartridge
        self.stage = getattr(tool(module), name)(cartridge.rom)
        self.stage.LONGEST = MOST
        self.busy = threading.Lock()       # one show at a time: they share the machine

    @cached_property
    def groups(self) -> Dict[str, List[Entry]]:
        out: Dict[str, List[Entry]] = {}
        for show in self.stage.shows():
            out.setdefault(show.group, []).append(Entry(show.group, show.number, self._name(show), show))
        return out

    def _name(self, show) -> str:
        kind = NAMED.get(show.group, "spells" if self.cartridge.key == "ff4-snes" else "magic")
        lent = self.cartridge.tables.name(kind, show.number) or show.name
        if not self.borrowed:
            return lent
        at = (kind, show.number)
        if self.game.key == "ff6-gba" and kind == "magic" and 54 <= show.number < 81:
            at = "espers", show.number - 54                # the Advance has a table of its own for them; 54 to 56 are new spells there
        own = self.game.tables.name(*at)
        return f"{own} [SNES: {lent}]" if own and lent and own != lent else own or lent

    @cached_property
    def grounds(self) -> Dict[str, int]:
        """Name of a battle background, as in the gallery -> its number for the battle."""
        out = {}
        for picture in self.cartridge.pictures("backgrounds"):
            number = picture.key.removeprefix("background")
            out[f"{number}  {picture.name}".strip()] = int(number.rstrip("b")) | (OTHER_COLOURS if number.endswith("b") else 0)
        return out

    @cached_property
    def formations(self) -> List[str]:
        tables = self.cartridge.tables
        count = len(tables.rows("formations"))
        return [f"{i}  {tables.name('formations', i)}".strip() for i in range(count)]

    def play(self, entry: Entry, by: str = MEMBER, formation: int = 0, ground: int = 0) -> "Reel":
        return Reel(self, entry, by, formation, ground)


class Reel:
    """One show. The bench runs in the background and is far quicker than the game; ``count`` grows until ``done``."""
    rate = RATE

    def __init__(self, shows: Shows, entry: Entry, by: str, formation: int, ground: int):
        self.shows, self.entry, self.by, self.scene = shows, entry, by, (formation, ground)
        self.frames: List[tuple] = []      # (packed lines, blocks of picture memory, objects)
        self.steps: List[tuple] = []       # (frame, object or None for a sound effect, words)
        self.done, self.error, self.endless = False, "", False
        self._stop, self._thread = False, None
        self._joined = None, b""
        self._drawn: Dict[tuple, Image.Image] = {}

    @property
    def count(self) -> int:
        return len(self.frames)

    @property
    def seconds(self) -> float:
        return self.count / self.rate

    # ---- running
    def start(self) -> "Reel":
        self._thread = threading.Thread(target=self.run, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop = True

    def wait(self, seconds=None) -> "Reel":
        if self._thread is not None:
            self._thread.join(seconds)
        return self

    def run(self) -> "Reel":
        try:
            with self.shows.busy:
                self._run()
        except Exception as exc:           # a changed cartridge, or a battle that does not begin: say so, keep the window
            if self.count >= MOST:
                self.endless = True
            else:
                self.error = str(exc) or type(exc).__name__
        self.done = True
        return self

    def _run(self) -> None:
        stage = self.shows.stage
        if self._stop:
            return
        stage.open(*self.scene)
        lines, blocks = None, (b"",) * 16
        for number, frame in enumerate(stage.play(self.entry.show, self.by)):
            if self._stop:
                return
            lines = snes_screen.pack(frame.lines, lines)   # what did not change is kept once
            memory = [frame.vram[k:k + BLOCK] for k in range(0, 0x10000, BLOCK)]
            if any(a != b for a, b in zip(blocks, memory)):
                blocks = tuple(old if old == new else new for old, new in zip(blocks, memory))
            self.steps += [(number, None, f"sound effect {n}") for n in frame.sounds]
            self.steps += [(number, who, stage.words(at)) for who, at in frame.course]
            self.frames.append((lines, blocks, frame.oam))

    # ---- pictures
    def frame(self, index: int, without=()) -> Image.Image:
        key = index, tuple(without)
        if key not in self._drawn:
            lines, blocks, objects = self.frames[index]
            if self._joined[0] is not blocks:
                self._joined = blocks, b"".join(blocks)
            if len(self._drawn) >= 64:
                self._drawn.pop(next(iter(self._drawn)))
            self._drawn[key] = Image.fromarray(snes_screen.draw(lines, self._joined[1], objects, without))
        return self._drawn[key]

    def save(self, path, scale: int = 1, without=(), every: int = 2, log=lambda done, all_: None) -> int:
        """The show as an animated PNG or GIF, by the ending of ``path``; every ``every``-th frame. Returns the number of pictures."""
        pictures, times = [], []
        gif = Path(path).suffix.lower() == ".gif"
        for index in range(0, self.count, every):
            image = self.frame(index, without)
            if pictures and image.tobytes() == pictures[-1].tobytes():
                times[-1] += every                         # nothing moved: the picture before stays
            else:
                pictures.append(image)
                times.append(every)
            log(index + 1, self.count)
        big = [p.resize((p.width * scale, p.height * scale), Image.NEAREST) for p in pictures] if scale > 1 else pictures
        if gif:
            big = [p.quantize(256, dither=Image.Dither.NONE) for p in big]
        more = {"append_images": big[1:], "duration": [max(20 if gif else 1, round(n * 1000 / self.rate)) for n in times], "loop": 0} if len(big) > 1 else {}
        big[0].save(Path(path), format="GIF" if gif else "PNG", save_all=len(big) > 1, **more)
        return len(big)
