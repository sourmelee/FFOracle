"""Battle and field effects of Final Fantasy V, Android, for the Effect Player.

``btlefc_sp.dat`` has the form that Final Fantasy Dimensions has (``docs/formats/effects.md``), so that game's player reads it. What a record is
for comes from everything that plays one: spells, weapons, throws, the battle scripts, the events of maps, the program itself, and the records that
hold others. FFSentinel's page on the pictures of this edition lists who plays which bank (``BattleClass::EffectPlay`` and its callers).
"""
from __future__ import annotations

import struct
from bisect import bisect_right
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Tuple

from ...services.assets import decode_image_bytes
from ...services.effects import record_offset
from ...services.names import effect_index, effect_parts, unique
from ..ffsentinel import picture_names
from .data import Ff5Android, Ff5BscService

FILE = "btlefc_sp.dat"
WORDS, ACTIONS, STROKES, WAITS, SPELLS, SUMMONS, SCENES, TITLES, GROUNDS = range(9)
BANKS = {WORDS: "numbers and words", ACTIONS: "actions and throws", STROKES: "the weapon in the hand", WAITS: "before magic", SPELLS: "spells, hits, parts",
         SUMMONS: "summons once more", SCENES: "scenes", TITLES: "title", GROUNDS: "battle backgrounds"}
#: fields of a spell -> what is shown then
MOMENTS = {"cast": "", "party": " (on the party)", "enemy": " (on all monsters)", "hit": " (the blow)"}
SPELLBLADE, NOT_THROWN = 1, 23                          # a category of magic; the throw that everything has which cannot be thrown
#: what the program plays by itself
FIXED = {(ACTIONS, 0): "A member falls", (ACTIONS, 1): "A monster falls", (ACTIONS, 2): "A blow without a weapon", (STROKES, 0): "Mini strikes", (STROKES, 1): "Frog strikes",
         (WAITS, 0): "Spellblade", (WAITS, 1): "White Magic", (WAITS, 2): "Black Magic", (WAITS, 3): "Blue Magic", (WAITS, 4): "Time Magic", (WAITS, 5): "Summoning",
         (WAITS, 6): "Song", (WAITS, 8): "Predict", (WAITS, 9): "Combine", (WAITS, 13): "Dark Arts", (SPELLS, 0xE3): "An image is lost",
         (SCENES, 0): "Into a battle", (SCENES, 1): "Into a battle, another way", (SCENES, 8): "Points of light", (SCENES, 49): "A boss falls",
         (TITLES, 1): "Title, Japanese", (TITLES, 2): "Title, other languages"}
EFFECT, WAIT_EFFECT, ATTACK_EFFECT, SHOW = 0x1B, 0x1D, 0x66, 0x25


class Ff5Assets:
    """The files of the game as the Effect Player asks for them."""

    def __init__(self, game: Ff5Android):
        self.files = game.files

    def get(self, name):
        return self.files.get(name)

    def image(self, stem):
        raw = self.files.get(stem + ".dat")
        return decode_image_bytes(raw) if raw else None

    @staticmethod
    def describe() -> str:
        return "Final Fantasy V, Android"


class EffectNames:
    """(bank, entry) -> what plays the record, in which colours, with which weapon."""

    def __init__(self, game: Ff5Android):
        self.game = game

    @cached_property
    def _weapons(self):
        return [row for row in self.game.tables.rows("items") if row.fields["attack_effect"] and row.name]

    @cached_property
    def _plays(self) -> List[Tuple[Tuple[int, int], int, str]]:
        """[((bank, entry), colour, name)] of all that names an effect by number; colour 0 = as drawn."""
        out = [(key, 0, name) for key, name in FIXED.items()]
        for row in self.game.tables.rows("magic"):
            f = row.fields
            name = f"Spellblade {row.name}" if row.name and f["category"] == SPELLBLADE else row.name
            for moment, when in MOMENTS.items():
                if row.name and f[moment + "_effect"] > 0:
                    out.append(((SPELLS, f[moment + "_effect"] - 1), f[moment + "_variant"], name + when))
        for row in self._weapons:
            f = row.fields
            if f["hit_effect"] > 0:
                out.append(((SPELLS, f["hit_effect"] - 1), f["hit_variant"], row.name))
            if f["thrown_effect"] != NOT_THROWN:
                out.append(((ACTIONS, f["thrown_effect"]), f["attack_variant"], row.name + " (thrown)"))
            for hand, side in enumerate(("right", "left")):
                out.append(((STROKES, 2 + 2 * f["attack_motion"] + hand), 0, f"{row.name} ({side} hand)"))
        scripts = Ff5BscService(self.game)
        for number, bank in enumerate(scripts.banks):
            names = {slot: label for slot, label, _empty in scripts.scripts(number)}
            for record in bank["records"]:
                name = names.get(record["slot"])
                for op, _name, args, _end in record["ins"].values() if name else ():
                    if op == EFFECT:
                        out.append(((args[2] + 1, args[3]), args[4], name))
                    elif op in (WAIT_EFFECT, ATTACK_EFFECT):
                        out.append(((args[0] + 1, args[1]), args[2], name))
        return out

    @cached_property
    def users(self) -> Dict[Tuple[int, int], List[str]]:
        out = defaultdict(list)
        for key, _colour, name in self._plays:
            if name not in out[key]:
                out[key].append(name)
        for number, name in picture_names("ff5_android")["backgrounds"].items():
            if str(number).isdigit():
                out[GROUNDS, int(number)].append(name)
        return out

    @cached_property
    def places(self) -> Dict[Tuple[int, int], List[str]]:
        """The maps whose events show it."""
        out = defaultdict(list)
        for key in self.game.map_refs:
            for event in self.game.map(*key).events:
                for raw in event["commands"]:
                    if raw[0] == SHOW:
                        name = self.game.map_name(*key) or f"map {key[0]}/{key[1]}"
                        if name not in out[raw[1], raw[2]]:
                            out[raw[1], raw[2]].append(name)
        return out

    @cached_property
    def _index(self):
        return effect_index(self.game.files[FILE])

    @cached_property
    def holders(self) -> Dict[Tuple[int, int], list]:
        """Record -> the records that hold it as a layer."""
        raw, out = self.game.files[FILE], defaultdict(list)
        for bank, count in enumerate(self._index):
            for entry in range(count):
                for child in dict.fromkeys(effect_parts(raw, bank, entry)["effects"]):
                    if child != (bank, entry):
                        out[child].append((bank, entry))
        return out

    @cached_property
    def copies(self) -> Dict[Tuple[int, int], Tuple[int, int]]:
        """Record of bank 5 -> the same record, byte for byte, in bank 4: the summons stand in both."""
        raw = self.game.files[FILE]
        at = {(bank, entry): record_offset(raw, bank, entry) for bank, count in enumerate(self._index) for entry in range(count)}
        ends = sorted({*at.values(), *struct.unpack_from(f"<{len(self._index)}i", raw, 4), len(raw)})
        body = {key: raw[place:ends[bisect_right(ends, place)]] for key, place in at.items() if key[0] in (SPELLS, SUMMONS)}
        first = {}
        for key, data in body.items():
            if key[0] == SPELLS:
                first.setdefault(data, key)
        return {key: first[data] for key, data in body.items() if key[0] == SUMMONS and data in first}

    def effect_name(self, bank, entry, limit=3) -> str:
        """"Fire, Fira +2"; a part of others is named by them."""
        key = self.copies.get((bank, entry), (bank, entry))
        for start, among in ("", self.users), ("scene in ", self.places):
            if among.get(key):
                return start + unique(among[key], limit)
        for start, among in ("part of ", self.users), ("part of a scene in ", self.places):
            names = [name for holder in self.holders.get(key, ()) for name in among.get(holder, ())]
            if names:
                return start + unique(names, limit)
        return ""

    def colour_names(self, bank, entry) -> Dict[int, str]:
        """Colour of a record -> what is shown in it."""
        out = defaultdict(list)
        for key, colour, name in self._plays:
            if key == (bank, entry):
                out[colour].append(name)
        return {colour: unique(names) for colour, names in out.items()}

    def weapons(self, bank, entry) -> List[Tuple[str, int, int]]:
        """[(name, picture, palette)] of the weapons that a record swings; all of them where it is no stroke of a kind of weapon."""
        motion = (entry - 2) // 2 if bank == STROKES and entry >= 2 else None
        own = [row for row in self._weapons if row.fields["attack_motion"] == motion]
        return [(row.name, row.fields["attack_effect"], row.fields["attack_variant"]) for row in own or self._weapons]
