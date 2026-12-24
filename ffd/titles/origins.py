"""What both games of Final Fantasy Origins for PlayStation share in FFOracle. One disc holds two programs; both stand on the data of the
WonderSwan Color, so their editions build on that version's. The disc also lends its English to the WonderSwan Color. No Tk.
"""
from __future__ import annotations

import re
from typing import List, Optional

from PIL import Image

from .wsc_common import one_line

DISC = "ff1-psx"                           # the loaded disc, for both editions
#: first map -> the place, in the disc's own words where they name a map; runs follow each other. Two names were left in Japanese there
PLACES = {1: "Terra Cavern", 6: "Elven Castle", 7: "Elfheim", 17: "Onlak", 23: "Sunken Shrine", 31: "Temple of Chaos", 32: "Temple of Chaos, 2000 years ago", 40: "Titan's Cave", 41: "Mt. Gulg", 47: "Crescent Lake",
          55: "Sage's Cave", 56: "Castle Cornelia", 58: "Cornelia", 66: "Ice Cavern", 71: "Gaia", 77: "Citadel of Trials", 80: "Tower of Mirage", 83: "Waterfall Cavern", 84: "Dragon's Cave", 87: "Mt. Duergar", 88: "Western Keep",
          89: "Marsh Cave", 92: "Flying Fortress", 97: "Matoya's Cave", 98: "Pravoca", 106: "Melmond", 112: "Lufenia", 114: "Desert Caravan", 116: "Gaia", 118: "scene: the bridge", 119: "scene: the canal", 120: "scene: the airship",
          121: "scene: the desert", 122: "scene: the Sunken Shrine", 123: "scene: the view"}


def pil(picture) -> Image.Image:
    """A picture of FFSentinel's readers of the disc."""
    return Image.frombytes("RGBA", (picture.width, picture.height), picture.rgba())


def disc_path(data) -> Optional[str]:
    """The loaded disc, whose English stands beside the Japanese of the WonderSwan Color."""
    disc = data.titles.get(DISC)
    return disc.path if disc is not None else None


class OriginsGame:
    """Goes before the game of the WonderSwan Color: this one has English of its own and borrows nothing."""
    CONSOLE = "PlayStation"

    def __init__(self, key, path, names=None, version=""):
        super().__init__(key, path, None, version or "USA")

    def _lender(self, path):
        return None

    def drawn(self, number):
        return pil(self.draw(number))


def first_area(number: int) -> str:
    """The place that map ``number`` of Final Fantasy belongs to."""
    return PLACES[max(first for first in PLACES if first <= number)]


#: what a name of a map of Final Fantasy II ends in: a room of a town, or a floor
_ROOM = re.compile(r"'s? (Inn|Item Shop|Weapon Shop|Weapon|Armor Shop|Armor|Magic Shop|Sanctuary|Pub)$")
_FLOOR = re.compile(r" (B?\d+F?|Entrance)$")


def second_area(name: str) -> str:
    """The place of a map of Final Fantasy II by its name, without floor or room."""
    return _FLOOR.sub("", _ROOM.sub("", name))


def told(text: str, disc, once: bool = False) -> str:
    """A text of the disc in one line, its codes in words. The WonderSwan Color borrows it in this form. ``once``: what a thing is
    stands there up to three times, broken into lines for three windows, and one is enough."""
    def code(m):
        n, value = m[1], m[2]
        if n == "F7":
            word = int(value, 16) & 15
            return disc.text("keywords", word - 1) if word else ""
        return f"[member {int(value, 16)}]" if n == "F3" else "[thing or sum]" if n == "F1" else ""
    pages = [one_line(page) for page in re.split(r"\n\n+", re.sub(r"<([0-9A-F]{2})(?: ([0-9A-F]+))?>", code, text))]
    bare = lambda page: page.replace(" / ", " ")
    return " / ".join(page for i, page in enumerate(pages) if page and not (once and bare(page) in map(bare, pages[:i])))


def wav_samples(groups) -> List[dict]:
    """``[(name, bytes of the sound chip's blocks)]`` as samples to save."""
    from .ffsentinel import tool

    def make(raw):
        sound = tool("ff1_psx_sound")
        samples, loop = sound.wave(raw)
        return sound.wav(samples, loop=loop)
    return [{"name": name, "make": lambda raw=raw: make(raw)} for name, raw in groups]


def game_of(data, key: str, make):
    """The loaded game of an edition of the disc, shared by every view, or ``None``."""
    disc = data.titles.get(DISC)
    if disc is None:
        return None
    if not hasattr(disc, "games"):
        disc.games = {}
    if key not in disc.games:
        disc.games[key] = make(key, disc.path, None, disc.version)
    return disc.games[key]
