"""Data Browser tables of Final Fantasy for PlayStation, from FFSentinel's ``ff1_psx.json``: those of the WonderSwan Color, with what the easy
game changes."""
from __future__ import annotations

from ...services.tables import Row
from ..ff1wsc import tables as wsc
from ..ff1wsc.tables import Ff1WscTables, of_the_famicom       # noqa: F401  (Compare asks this module for ``of_the_famicom``)
from ..rom_common import Named

_LEVELS = ["class", "level", "experience", "rises", "charges"]


class Ff1PsxTables(Ff1WscTables):
    BOOK = "ff1_psx"
    TABLES = {}
    for _key, _spec in Ff1WscTables.TABLES.items():
        TABLES[_key] = {"items": (_spec[0], ["kind", "price", "price_easy", "sells_for", "sold_in", "in_chests", "told"]),
                        "spells": (_spec[0], ["kind", "chance", "power", "elements", "whom", "price", "price_easy", "learnt_by", "told"]),
                        "weapons": (_spec[0], [c for c in _spec[1] if c != "critical"]), "classes": (_spec[0], [c for c in _spec[1] if c != "damage"]),
                        "map_headers": (_spec[0], ["wide", "high", "song", "rate", "encounters", "ways", "rooms"])}.get(_key, _spec)
        if _key == "levels":
            TABLES["levels_easy"] = ("Levels, easy game", _LEVELS)
    SOURCE = {**{k: v for k, v in Ff1WscTables.SOURCE.items() if k != "classes"}, "weapons": ("weapons",), "armour": ("armour",), "levels_easy": ("growth",)}
    OWN_BYTES = {**Ff1WscTables.OWN_BYTES, "weapons": {"worn_by": [0, 1], "classes": [0, 1]}, "armour": {"worn_by": [0, 1], "classes": [0, 1]}, "map_headers": {"rooms": [0]}}
    PLACES = {  # field -> where this program has what the WonderSwan Color's note tells
        ("weapons", "worn_by"): "a set bit allows it | HIGH | 8001C8F0", ("armour", "worn_by"): "a set bit allows it | HIGH | 8001C98C", ("spells", "learnt_by"): "a set bit allows it | HIGH",
("weapons", "elements"): "come into battle here, which they do not on the Famicom | HIGH | 800CD600",
        ("weapons", "strong_against"): "comes into battle here, which it does not on the Famicom | HIGH | 800CD600", ("weapons", "damage"): "HIGH. The critical value of a weapon is its place in the list, as on the Famicom; the table has no field for it | 800CD5D0", ("weapons", "price"): "gil | HIGH", ("armour", "price"): "gil | HIGH", ("items", "price"): "gil | HIGH", ("spells", "price"): "gil in a shop | HIGH",
        **{(table, "price_easy"): "gil in the easy game | HIGH" for table in ("items", "weapons", "armour", "spells")},
        ("map_headers", "rooms"): "1: it has rooms that are shown when one stands inside, 2: none | HIGH", ("inns", "price"): "gil a night, or for a life | HIGH", ("chests", "holds"): "a thing, or from 256 on a sum out of a list; 0: an event gives what is in it | HIGH",
        **{("classes", k): "at the start: the program writes the numbers one by one | HIGH" for k in ("hp", "strength", "agility", "intelligence", "vitality", "luck", "hit", "evade", "magic_defence", "magic")},
        ("levels", "charges"): "for the eight levels of spells | HIGH", **{("levels_easy", k): f"{text} | HIGH" for k, text in (
            ("class", "the higher class goes on with the same rows"), ("level", "the level that is reached: up to 99 here, 50 in the normal game"), ("experience", "in all"), ("rises", "what rises for certain, as in the normal game"),
            ("charges", "for the eight levels of spells"))}}
    #: the notes on the other program's places are not true here
    MEANING = {**{at: " | ".join(part for part in text.split(" | ") if part[:1] not in "0123456789ABCDEF" or part in ("HIGH", "MEDIUM", "LOW") or ":" not in part) for at, text in Ff1WscTables.MEANING.items() if at not in (("classes", "second_list"), ("weapons", "critical"))}, **PLACES}

    def _record(self, source, i):
        t = self.game.book["tables"][source]
        at = self.rom.at(t["at"]) + t["size"] * i
        return bytes(self.rom.b[at:at + t["size"]])

    def _body(self, key, i):
        return bytes(self.rom.header(i)[3:]) if key == "map_headers" else super()._body(key, 99 * (i // 49) + i % 49) if key == "levels" else super()._body(key, i)

    def more(self, key, i):
        if key == "spells":
            return {"price_easy": self.rom.spell_price(i, True) if i < 65 else ""}
        return {"price_easy": self.rom.price(i, True) or ""}

    def _begins(self, c):
        """Written one number at a time by the program; the damage is worked out there from the strength."""
        return {"magic": 0, **self.rom.start_values(c)}, {}       # it writes no charges for those who have none

    def _head(self, number):
        return {"rooms": self.rom.header(number)[3]}

    def _rows_classes(self):
        rows = super()._rows_classes()
        for row in rows:
            for name in ("second_list", "told", "damage"):
                del row.fields[name]
        return rows

    def _gained(self, c, level, easy=False) -> list:
        """What a level adds to the uses of the eight levels of spells. Only the higher class of the first two learns magic."""
        return self.rom.charges(c + 6 if c < 2 else c, level, easy)

    def _levels(self, c):
        return [(level, total, rises, sum(1 << n for n, more in enumerate(self._gained(c, level)) if more)) for level, total, rises, _charges in self.rom.levels(c)]

    def _rows_levels_easy(self):
        rows = []
        for c in range(6):
            for k, (level, total, rises, _charges) in enumerate(self.rom.levels(c, True)):
                rows.append(Row(99 * c + k, f"{self.name('classes', c)}, level {level}", body=self._body("levels_easy", 99 * c + k),
                                fields={"class": Named(c, self.name("classes", c)), "level": level, "experience": total, "rises": self.bits(rises, "rises"), "charges": [f"{more} for level {n + 1}" for n, more in enumerate(self._gained(c, level, True)) if more]}, links=[("class", "classes", c)]))
        return rows
