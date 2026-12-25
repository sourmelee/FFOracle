"""What both games of Final Fantasy I & II: Dawn of Souls (Game Boy Advance) share in FFOracle. One cartridge holds two programs; both stand
on the data of the older versions, so their editions build on those of the WonderSwan Color and the PlayStation. No Tk.
"""
from __future__ import annotations

import re
from functools import cached_property
from typing import Dict, List

from PIL import Image

from .ffsentinel import tool
from .origins import pil
from .wsc_common import one_line, side

CARTRIDGE = "ff1-gba"                      # the loaded cartridge, for both editions
_NOTHING = Image.new("RGBA", (16, 16))


class DawnGame:
    """Goes before the game of an older version: it has English of its own, one file for both games and pictures of another make."""
    CONSOLE = "Game Boy Advance"
    PART = ""                              # the class of FFSentinel's ``dawn_gba_media`` that reads the game
    GENERATION = ""                        # "FF1" or "FF2", for the numbers that songs had

    def _lender(self, path):
        return None

    def _reader_with_pictures(self):
        return getattr(tool("dawn_gba_media"), self.PART)(self.path)

    # ------------------------------------------------------------- maps
    def drawn_map(self, number: int, closed: bool = False) -> Image.Image:
        """A map as the reader draws it, each kind of square once. ``closed``: one with rooms as one sees it from outside them."""
        media = tool("dawn_gba_media")
        rows, halves, pictures, table, ground = self.media.map_parts(number, closed)
        out, kept = Image.new("RGBA", (16 * len(rows[0][0]), 16 * len(rows[0])), tuple(ground)), {}
        for layer, half in zip(rows, halves):
            cut = {}
            for y, line in enumerate(layer):
                for x, square in enumerate(line):
                    if square not in cut:
                        cut[square] = _square(media, [media.tile(pictures, table, e, kept) for e in half(square)])
                    if cut[square] is not None:
                        out.paste(cut[square], (16 * x, 16 * y), cut[square])
        return out

    def squares(self, number: int, closed: bool = False) -> Image.Image:
        """Every square that map ``number`` could be laid from, 16 in a row."""
        media = tool("dawn_gba_media")
        rows, halves, pictures, table, _ground = self.media.map_parts(number, closed)
        kinds = max(256, max(max(line) for line in rows[0]) + 1)
        out, kept = Image.new("RGBA", (256, kinds)), {}
        for half in halves:
            for n in range(kinds):
                cut = _square(media, [media.tile(pictures, table, e, kept) for e in half(n)])
                if cut is not None:
                    out.paste(cut, (16 * (n % 16), 16 * (n // 16)), cut)
        return out

    # --------------------------------------------------------- pictures
    def frames(self, kind: str, i: int, *more) -> List[Image.Image]:
        """The pictures that a look, member or weapon is made of, without the empty ones."""
        return [pil(p) for p in getattr(self.media, kind + "_images")(i, *more) if p is not None and p.width and p.height] or [_NOTHING]

    # ------------------------------------------------------------ music
    @cached_property
    def sound(self):
        return tool("dawn_gba_sound").Sound(self.path)

    @cached_property
    def entries(self) -> Dict[int, int]:
        """Number of a song on the WonderSwan Color -> its entry in the cartridge's list, which has the songs of both games."""
        return dict(map(tuple, tool("ff2_gba").BOOK["sound"]["older"][self.GENERATION]))

    @cached_property
    def songs(self) -> List[dict]:
        """Those of this game first, then what neither older game has, then the sounds that both games share."""
        sound, book = self.sound, tool("ff2_gba").BOOK["sound"]
        other = {here for generation, pairs in book["older"].items() if generation != self.GENERATION for _there, here in pairs}
        own = set(self.entries.values()) | set(self.song_uses)
        songs = sorted((i for i in range(book["songs"]) if sound.song(i)[4] and (i in own or i not in other)), key=lambda i: (i not in own, i))
        title = lambda i: ", ".join(f"song {n} of Final Fantasy {'I' * g} on the WonderSwan Color" for g, n in sound.older(i))
        return ([{"number": i, "name": f"song{i:03d}", "title": title(i), "where": self.song_uses.get(i, []), "make": lambda n=i: sound.song_midi(n)} for i in songs]
                + [{"number": i, "name": f"sound{i:03d}", "title": "a sound", "where": [], "make": lambda n=i: sound.song_midi(n)} for i in range(book["songs"], sound.NSONGS) if sound.song(i)[4]])

    @cached_property
    def samples(self) -> List[dict]:
        """The waves of the cartridge, which both games play."""
        return [{"name": f"wave{i:03d}", "make": lambda w=at: self.sound.sample_wav(w)} for i, at in enumerate(self.sound.samples())]


def _square(media, tiles):
    """Four tiles as a square of 16 by 16 dots, or ``None`` where nothing is seen."""
    if all(t is None or not any(any(c) for row in t for c in row) for t in tiles):
        return None
    to = media.Picture(16, 16, [bytearray(64) for _ in range(16)])
    for k, t in enumerate(tiles):
        if t is not None:
            media.put(to, t, 8 * (k & 1), 8 * (k >> 1))
    return pil(to)


def once(text: str) -> str:
    """What a thing is stands up to three times in its message, broken into lines for windows of three widths: once is enough. What a book teaches
    may stand before, and the last time may go on with what the others leave out."""
    words, at = text.split(), 0
    while at < len(words):
        same = next((n for n in range((len(words) - at) // 2, 1, -1) if words[at:at + n] == words[at + n:at + 2 * n] and (at == 0 or words[at + n - 1].endswith("."))), 0)
        words[at:at + same] = []
        at += not same
    return " ".join(words)


def rows_of(frames, across: int = 10) -> Image.Image:
    """Pictures in rows, each in a field of the largest size."""
    lines = [side(frames[k:k + across]) for k in range(0, len(frames), across)]
    high = max(line.height for line in lines)
    out = Image.new("RGBA", (max(line.width for line in lines), high * len(lines)))
    for i, line in enumerate(lines):
        out.paste(line, (0, i * high + high - line.height))
    return out


def spoken(text: str, member, word) -> str:
    """A message in one line. ``member``, ``word``: number of a code -> what stands there."""
    def code(m):
        n, value = m[1], int(m[2] or 0)
        return member(value) if n == "F3" else word(value) if n == "F7" else "[thing or sum]" if n == "F1" else ""
    return one_line(re.sub(r"\n\n+", "\n", re.sub(r"<([0-9A-F]{2})(?: (\d+))?>", code, text))).replace("\u2019", "'").replace("\u2212", "-")


def game_of(data, key: str, make):
    """The loaded game of an edition of the cartridge, shared by every view, or ``None``."""
    file = data.titles.get(CARTRIDGE)
    if file is None:
        return None
    if not hasattr(file, "games"):
        file.games = {}
    if key not in file.games:
        file.games[key] = make(key, file.path, None, file.version)
    return file.games[key]
