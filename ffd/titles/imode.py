"""What Final Fantasy and Final Fantasy II for i-mode phones share in FFOracle: dumps apart or joined, borrowed English, maps, songs, scripts. No Tk.

A phone kept the whole game in its scratchpad (``.sp``); the program (``.jar``) beside it holds a few lists. The same game was sold for several
phones: the dumps of one game differ in their songs and sounds, which were made anew for the sound chip of each phone, and hardly in anything
else. Joined, everything is shown once, from the latest version, and the songs of every phone stand side by side. The readers are FFSentinel's;
formats and evidence are in its ``docs/games/ff1-imode.md`` and ``ff2-imode.md``.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field, replace
from functools import cached_property
from importlib import import_module
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
from PIL import Image

from .ff4phone.data import JOINED, choose_view, chosen_view  # noqa: F401  (every edition of dumps keeps its choice in one place)
from .ffsentinel import tool
from .origins import pil
from .wsc_common import WscEventService, one_line

FF1, FF2 = "ff1-imode", "ff2-imode"
LABELS = {FF1: "i-mode", FF2: "i-mode"}
READERS = {FF1: "ff1_imode", FF2: "ff2_imode"}
#: phones by the age of their version, the latest first: joined, tables, texts, maps and pictures come from the first that is loaded
ORDER = {FF1: ("N905i", "N900iS", "P900iV", "P900i"), FF2: ("P900iV", "P901iS")}
SIZES = (409_600, 409_664)                 # a scratchpad, without and with the 64 bytes that a dump has before it
NO_PROGRAM = "without its .jar: keep that beside the .sp"
_CODE = re.compile(r"%([a-z])(\d?)")


@dataclass(frozen=True)
class Dump:
    slot: str                              # the phone, or "other"
    label: str
    path: str
    version: str
    sha: str
    edition: str
    game: object = field(repr=False, compare=False)         # FFSentinel's reader


def identify(path) -> Optional[Dump]:
    """What a file is, when it is a scratchpad with one of the two games."""
    path = Path(path)
    if path.stat().st_size not in SIZES:
        return None
    for edition, reader in READERS.items():
        try:
            game = tool(reader).Game(str(path))
        except (ValueError, KeyError, IndexError, OSError):
            continue
        phone, version = game.known or ("other", "a version that is not known yet")
        version += "" if game.jar is not None else f", {NO_PROGRAM}"
        return Dump(phone, phone if phone != "other" else path.stem, str(path), version, hashlib.sha256(path.read_bytes()).hexdigest(), edition, game)
    return None


def dumps_of(data, edition: str) -> List[Dump]:
    """The loaded dumps, the latest version first. Those with one label get a number."""
    order = ORDER[edition]
    found = sorted((files.dump for name, files in data.titles.items() if name.startswith(edition + ":")), key=lambda d: (d.game.jar is None, order.index(d.slot) if d.slot in order else len(order), d.path))
    out, labels = [], set()
    for dump in found:
        label, n = dump.label, 2
        while label in labels:
            label, n = f"{dump.label} ({n})", n + 1
        labels.add(label)
        out.append(dump if label == dump.label else replace(dump, label=label))
    return out


class ImodeGame:
    """Goes before the game of the WonderSwan Color, whose data these versions took over. ``rom`` answers as the reader of that cartridge does."""
    CONSOLE = "i-mode"
    SONGS_FROM_WSC = 0                     # what a song has there less its number here

    def __init__(self, key, dumps: List[Dump], view: str, names=None, official: bool = False):
        self.all_dumps, self.view = dumps, view
        self.views = [JOINED, *(d.label for d in dumps)] if len(dumps) > 1 else [dumps[0].label]
        self.dumps = dumps if view not in [d.label for d in dumps] else [d for d in dumps if d.label == view]
        if len(dumps) == 1:
            self.view = self.views[0]
        self.g = self.dumps[0].game
        super().__init__(key, self.dumps[0].path, names, "Japan, " + "; ".join(f"{d.label} {d.version}" for d in self.dumps), official)

    def without_english(self):
        return type(self)(self.key, self.all_dumps, self.view)

    @property
    def view_note(self) -> str:
        return "everything once, from the latest version; the songs and sounds of every phone" if len(self.dumps) > 1 else "this dump alone"

    @cached_property
    def saves(self):
        """The saved games of the dumps that are shown."""
        return import_module(type(self).__module__.rpartition(".")[0] + ".saves").saves(self)

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256("|".join([*(d.sha for d in self.dumps), str(self.names)]).encode()).hexdigest()

    # ------------------------------------------------------------- text
    def words(self, text: str) -> str:
        """A text in one line: signs for a new line and a new window, and names in place of their numbers."""
        def code(m):
            return {"n": "\n", "c": "\n"}.get(m[1]) or (self.member_name(int(m[2])) if m[1] == "p" and m[2] else "")
        return unicodedata.normalize("NFKC", one_line(_CODE.sub(code, text))).replace("...", "…")

    def member_name(self, n: int) -> str:
        return f"[member {n}]"

    # ------------------------------------------------------------- maps
    def draw(self, number):
        raise NotImplementedError

    @staticmethod
    def laid(rows, sheets) -> Image.Image:
        """A map from ``rows`` of squares and sheets of 16 squares a row, ``(picture, left, top)``; a square of the second sheet is 256 higher."""
        squares = np.array([list(r) for r in rows], dtype=np.int32)
        cut = []
        for sheet, left, top in sheets:
            picture = np.zeros((256, 256, 4), np.uint8)
            dots = np.frombuffer(sheet.rgba(), np.uint8).reshape(sheet.height, sheet.width, 4)[:256 - top, :256 - left]
            picture[top:top + dots.shape[0], left:left + dots.shape[1]] = dots
            cut.append(picture.reshape(16, 16, 16, 16, 4).swapaxes(1, 2).reshape(256, 16, 16, 4))
        high, wide = squares.shape
        return Image.fromarray(np.ascontiguousarray(np.concatenate(cut)[squares.ravel()].reshape(high, wide, 16, 16, 4).swapaxes(1, 2).reshape(16 * high, 16 * wide, 4)), "RGBA")

    # --------------------------------------------------------- pictures
    def frames(self, lot: str, i: int, colours: Optional[int] = None, some=None) -> List[Image.Image]:
        """The frames of a picture file, those that show something."""
        file = self.g.pictures(lot)[i]
        drawn = (file.drawn(k, colours) for k in (file.frames if some is None else some) if k in file.frames) if file else ()
        return [pil(d[0]) for d in drawn if d and d[0].width and d[0].height] or [Image.new("RGBA", (16, 16))]

    # ------------------------------------------------------------ music
    def _tracks(self, sounds: bool) -> List[dict]:
        """Songs or sounds of every dump, equal ones once: ``{number, name, title, where, make}``."""
        out, names, mfi = [], self._titles, tool("mfi")
        many = len(self.dumps) > 1
        for dump in self.dumps:
            for n, raw in enumerate(dump.game.sounds() if sounds else dump.game.songs()):
                if len(raw) < 2:
                    continue
                same = next((t for t in out if t["number"] == n and t["raw"] == raw), None)
                if same:
                    same["phones"].append(dump.label)
                    continue
                out.append({"number": n, "raw": raw, "phones": [dump.label], "title": names.get((sounds, n), ""), "where": ["effects and menus"] if sounds else list(self.song_uses.get(n, [])),
                            "make": lambda raw=raw: mfi.Song(raw).midi()})
        for t in out:
            t["name"] = f"{'sound' if sounds else 'song'}{t['number']:02d}" + (f"_{'_'.join(t['phones'])}" if many else "")
            t["title"] = f"{t['title']} ({', '.join(t['phones'])})".strip() if many else t["title"]
        return sorted(out, key=lambda t: (t["number"], self.dumps_order(t["phones"][0])))

    def dumps_order(self, label):
        return next((i for i, d in enumerate(self.dumps) if d.label == label), 0)

    @cached_property
    def _titles(self) -> Dict[tuple, str]:
        """(a sound?, number) -> the name that the song itself has: only some dumps have them, and they are used for the others."""
        out, mfi = {}, tool("mfi")
        for dump in self.all_dumps:
            for sounds, tracks in ((False, dump.game.songs()), (True, dump.game.sounds())):
                for n, raw in enumerate(tracks):
                    title = unicodedata.normalize("NFKC", mfi.Song(raw).title) if len(raw) > 1 else ""
                    if title and not title.isascii():
                        out.setdefault((sounds, n), title)
        return out

    @cached_property
    def songs(self) -> List[dict]:
        return self._tracks(False) + self._tracks(True)

    samples: List[dict] = []


def game_of(data, edition: str, make, view: Optional[str] = None, lent=(None, False)):
    """The loaded dumps of an edition as a game, shared by every page, or ``None``. ``view``: else the chosen one; ``lent``: (file that lends the
    English, whether it is the disc of Origins)."""
    dumps = dumps_of(data, edition)
    if not dumps:
        return None
    view = view or chosen_view(data, edition)
    if view != JOINED and view not in [d.label for d in dumps]:
        view = JOINED
    wanted = (tuple((d.label, d.path, d.sha) for d in dumps), lent, edition, view)
    games = data.__dict__.setdefault("_imode_games", {})
    if wanted not in games:
        for old in [k for k in games if k[2] == edition and k[:2] != wanted[:2]]:
            del games[old]
        games[wanted] = make(edition, dumps, view, *lent)
    return games[wanted]


# ------------------------------------------------------------------ pictures
def short(names) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def in_rows(frames, wide: int = 960, most: int = 96) -> Image.Image:
    """Pictures in rows, left to right."""
    frames, x, y, high, at = frames[:most], 0, 0, 0, []
    for f in frames:
        if x and x + f.width > wide:
            x, y, high = 0, y + high + 2, 0
        at.append((x, y))
        x, high = x + f.width + 2, max(high, f.height)
    out = Image.new("RGBA", (max(p[0] + f.width for p, f in zip(at, frames)), y + high))
    for p, f in zip(at, frames):
        out.paste(f, p)
    return out


# ------------------------------------------------------------------ scripts
class ImodeEventService(WscEventService):
    """Scripts that belong to maps, and those that all maps share. A script is a small machine with a stack; what it reckons is written as one line,
    at the place of its first command, which is where jumps lead."""
    USAGE = ("items", "flag", "dialogue", "formations", "map", "op")
    COMMON = 1
    PUSHES, SUM, POP, WHEN, JUMP = (), 0, 0, 0, 0      # commands of the machine

    def __init__(self, game):
        super().__init__(game)
        self._said = {}
        count = 0
        for start in self._all():
            self._said[start] = count
            count += sum(op == 10 for _p, op, _v in game.g.listing(self.code(start)))

    def _all(self):
        """Every script in the order in which FFSentinel's reader lists what is said."""
        raise NotImplementedError

    def code(self, start) -> bytes:
        raise NotImplementedError

    def maps(self):
        many = len(self.game.common_scripts)
        return [(self.BY_MAP, 0, m) for m in self.game.every_map if self._starts(m)] + [(self.COMMON, 0, i) for i in range(-(-many // self.BLOCK))]

    def group_label(self, group):
        return "Maps: on entering, their squares and people" if group == self.BY_MAP else "Scripts that all maps share"

    def _numbers(self, group, block):
        return range(block * self.BLOCK, min(block * self.BLOCK + self.BLOCK, len(self.game.common_scripts)))

    def map_label(self, group, _pack, number):
        return self.game.map_label(number) if group == self.BY_MAP else "scripts {0} to {1}".format(*(lambda r: (r[0], r[-1]))(self._numbers(group, number)))

    # ------------------------------------------------------------ commands
    def _read(self, start):
        code = self.code(start)
        stack, out, line = [], [], self._said[start]
        to = lambda place: "goes to the end" if place >= len(code) else f"goes on at {place:04X}"
        first = None                       # place of the first command of what is on the stack

        def flush():
            nonlocal first
            for place, text, links in stack:
                out.append((place, self.PUSHES[0], f"puts {text} on the stack", links))
            stack.clear()
            first = None
        for place, op, v in self.game.g.listing(code):
            if op in self.PUSHES:
                text, links = self._pushed(op, v)
                stack.append((place if first is None else first, text, links))
                first = stack[-1][0]
            elif op == self.SUM and len(stack) >= 2:
                (_p, b, more), (at, a, links) = stack.pop(), stack.pop()
                how = self.game.g.book["sums"][v[0]] if v[0] < len(self.game.g.book["sums"]) else f"a sum{v[0]} b"
                stack.append((at, how.replace("a ", f"{a} ", 1).removesuffix(" b") + f" {b}", links + more))
            elif op == self.POP and stack:
                at, value, links = stack.pop()
                text, more = self._popped(v, value)
                out.append((at, op, text, more + links))
            elif op == self.WHEN and stack:
                at, value, links = stack.pop()
                out.append((at, op, f"if {value}, {to(v[0])}", links))
            else:
                flush()
                if op == 10:
                    number = self.game.text_place["lines"] + line
                    out.append((place, op, f"says text {number} {self.game.said('lines', line)}", [("dialogue", number)]))
                    line += 1
                elif op == self.JUMP:
                    out.append((place, op, to(v[0]), []))
                else:
                    text, links = self.told(op, v)
                    out.append((place, op, text, links))
            if not stack:
                first = None
        flush()
        return [self._line_at(place, op, text, links) for place, op, text, links in out]

    def _line_at(self, place, op, text, links):
        """``does`` and ``deeds`` are what Compare matches by: a command without its place, and what it does to the story."""
        full = f"{place:04X}  {text}"
        self.does[full] = "" if text.startswith(("goes on at", "goes to the end")) else re.sub(r", goes (on at [0-9A-F]+|to the end)$", "", text)
        self.deeds[full] = ""
        return op, full, links

    def _pushed(self, op, v):
        raise NotImplementedError

    def _popped(self, v, value):
        raise NotImplementedError

    def first(self, start) -> Optional[int]:
        """The first line that a script says, by the way it is written; ``None`` when it says nothing."""
        found = next((n for _op, _text, links in self.lines(start) for kind, n in links if kind == "dialogue"), None)
        return None if found is None else found - self.game.text_place["lines"]

    def songs_of(self, number) -> List[int]:
        """The songs that the scripts of a map play."""
        found = [v[0] for start in self._of(number) for _p, op, v in self.game.g.listing(self.code(start)) if op == self.SONG]
        return list(dict.fromkeys(found))

    # ------------------------------------------------------------ events
    def _of(self, number) -> list:
        """The scripts of a map."""
        raise NotImplementedError

    def _starts(self, number):
        """[(title, number of the script, its lines)]: every script of a map that does something, with who starts it."""
        found, who = self.game.objects(number), {}
        for kind, what in (("exits", "square"), ("triggers", "square"), ("people", "person")):
            for item in found[kind]:
                if item.get("script") is not None:
                    who.setdefault(item["script"], []).append(f"{what} at {item['x']},{item['y']}")
        out = []
        for start in self._of(number):
            names = who.get(start[1], [])
            title = self.game.OPENS.get(start[1]) if not names else ""
            title = title or (", ".join(names[:2]) + (f" and {len(names) - 2} more" if len(names) > 2 else "") if names else "nobody starts it here")
            if self.lines(start):
                out.append((title, start[1], self.lines(start)))
        return out

    def events(self, group, number):
        if group == self.BY_MAP:
            return {"events": [self._event(n, title, lines) for title, n, lines in self._starts(number)]}
        return {"events": [self._event(n, f"script {n}", self.lines((None, n))) for n in self._numbers(group, number)]}

