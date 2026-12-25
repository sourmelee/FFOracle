"""Data Browser tables of Final Fantasy II, 20th Anniversary Edition, from FFSentinel's ``ff2_psp.json``: those of *Dawn of Souls* with the Arcane Labyrinth. The disc
borrows them from the Android version, since its program is encrypted; without a lender it shows what its texts say of things and spells."""
from __future__ import annotations

from functools import cached_property

from ...services.tables import Row
from ..ff2gba.tables import Ff2GbaTables, of_the_famicom as of_dawn
from ..ffsentinel import tool
from ..rom_common import Named
from .data import CLOSED

FIRST_BOOK, BOOK_USE = 0x98, 0x21           # the first book and its row of what things do
#: tables of whose records the archive tells something
TEXTS_ONLY = ("items", "spells")


class Ff2PspTables(Ff2GbaTables):
    BOOK, SPELLS, NAMED_SPELLS, SPLITS, LAST_BOOK = "ff2_psp", 82, 72, 63, 194
    OWN_BYTES = {**Ff2GbaTables.OWN_BYTES, "monsters": {"magic_defence": [15, 16], "rank": [26], "ready_first": [27]},
                 "formations": {"no_running": [0], "sizes": [1, 2], "monsters": [3, 6, 9, 12], "numbers": [4, 7, 10, 13], "other_numbers": [5, 8, 11, 14]},
                 "party": {name: [at for at in places if at < 126] for name, places in Ff2GbaTables.OWN_BYTES["party"].items()}}
    TABLES = {key: (label, [c for c in columns if (key, c) != ("formations", "open_bytes")]) for key, (label, columns) in Ff2GbaTables.TABLES.items()}
    TABLES["words"] = ("Words of the labyrinth", ["best_for", "points", "group", "ends_battles_with"])
    #: places in the cartridge say nothing here
    MEANING = {at: " | ".join(part for part in text.split(" | ") if not part.replace(", ", "").strip().isalnum() or part in ("HIGH", "MEDIUM", "LOW")) for at, text in Ff2GbaTables.MEANING.items() if at != ("formations", "open_bytes")}
    MEANING.update({("words", "points"): "each word gives 1 to 5 points for some of nine weapons; the last floor gives the one with most, the first of equals | HIGH | 192ADC, 192D28, script 881",
                    ("words", "best_for"): "the one weapon that the word gives five points for", ("words", "room"): "the map that the word opens | HIGH",
                    ("words", "group"): "groups 1 to 4 lie in a ring. After a word of the same group battles come 0.8 times as often, after one of a neighbouring group 1.2 times as often and with other chances for the eight formations | HIGH | 192B60, 1A67A4, 11BB70",
                    ("words", "ends_battles_with"): "one after the other, these two words end battles | HIGH | 192B60",
                    ("chests", "after_a_neighbour"): "in the labyrinth, when the word that opened the floor is of a neighbouring group | HIGH | C535C",
                    ("chests", "after_the_same_group"): "in the labyrinth, after a word of the same group or its partner | HIGH | C535C", ("encounters", "chances"): "for a labyrinth floor after a word of a neighbouring group: 3, 1, 12, 12, 6, 6, 12, 12 of 64 | HIGH | 11BB70"})

    def __init__(self, game=None):
        super().__init__(game)
        if game is not None and (game.program_from or not game.open):
            word = "borrowed" if game.open else "texts only"
            self.specs = {key: type(spec)(key, f"{spec.label} ({word})", spec.columns if game.open else ["told"]) for key, spec in self.specs.items() if game.open or key in TEXTS_ONLY}

    def formation_of(self, number, row=None):
        """On the labyrinth's maps bit 7 names the other line-up again, as in the main game. A battle of a script on its last floors takes the whole number, which is that of a formation then."""
        return self.rom.met(number, row) if row is not None else (number, False) if number in self._whole else self.rom.met(number)

    @cached_property
    def _whole(self):
        there = self.game.book["labyrinth"]["whole"]["maps"]
        return {n for numbers in there.values() if numbers != "all" for n in numbers}

    def use_of(self, thing):
        return thing - FIRST_BOOK + BOOK_USE if FIRST_BOOK <= thing < self.LAST_BOOK else super().use_of(thing)

    def _line_up(self, i, other=False):
        return super()._line_up(i, other) if self.game.open else ""

    def rows(self, key):
        if key not in self._rows and self.game is not None and key in self.specs and (self.game.borrowed or not self.game.open):
            rows = super().rows(key) if self.game.open else self._told(key)
            for row in rows if self.game.borrowed else ():
                row.fields["source"] = self.game.borrowed
            self._index[key], self._rows[key] = {row.id: row for row in rows}, rows
        return super().rows(key)

    def meaning(self, key, name):
        if name == "source":
            return "the version whose program has this record | HIGH: 5,507 files of both archives are the same byte for byte, all scripts have the same numbers"
        if name == "numbers":
            return "why they are missing"
        return super().meaning(key, name)

    # ------------------------------------------------- the Arcane Labyrinth
    def in_chest(self, number):
        if number <= self.game.book["labyrinth"]["chests"]["flag"]:
            return super().in_chest(number)
        return list(dict.fromkeys(value for kind, value in self.game.rich.get(number, ()) if kind == "thing"))

    def _rows_chests(self):
        rows, places = super()._rows_chests(), self._chests()
        for number in places if not self.game.rich else ():
            if number > self.game.book["labyrinth"]["chests"]["flag"]:
                rows.append(Row(number, "", body=b"", fields={"holds": self.game.chest(number), "battle": "", "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in places[number]]},
                                links=[("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in places[number])]))
        for number, cases in self.game.rich.items():
            names = [f"{value} gil" if kind == "gil" else self.game.item(value) for kind, value in cases]
            if not any(names) or number not in places:
                continue
            show = lambda k: Named(cases[k][1], names[k]) if cases[k][0] == "thing" else names[k]
            fields = {"holds": show(0), "after_a_neighbour": show(1), "after_the_same_group": show(2), "battle": "", "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in places[number]]}
            rows.append(Row(number, names[0], body=b"", fields=fields, links=[("thing", "items", v) for v in self.in_chest(number)] + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in places[number])]))
        return rows

    def _word(self, n):
        return self.game.area(self.game.book["labyrinth"]["first_map"] - 1 + n)

    def _rows_words(self):
        rows, rule = [], self.game.book["labyrinth"]
        prizes = [Named(v, self.game.item(v)) for v in rule["prizes"]]
        for n in range(1, rule["words"] + 1):
            group, goes, points = self.rom.word(n)
            room = rule["first_map"] - 1 + n
            fields = {"points": [f"{prizes[k].text} {v}" for k, v in sorted(points.items(), key=lambda kv: (-kv[1], kv[0]))], "best_for": prizes[max(points, key=points.get)] if points and max(points.values()) == 5 else "",
                      "group": group + 1 if group is not None else "none", "ends_battles_with": Named(goes, self._word(goes)) if goes else "", "room": self.game.map_label(room)}
            rows.append(Row(n, self._word(n), body=b"", fields=fields, links=[("map", "map_headers", room)] + [("ends battles with", "words", goes)] * bool(goes) + [("points for", "items", rule["prizes"][k]) for k in points]))
        return rows

    def _told(self, key):
        """What the archive of the disc says about things and spells, whose names are out of reach."""
        game, things = self.game, self.game.book["names"]["things"]["count"]
        first, count = (1, things - 1) if key == "items" else (things, self.game.book["texts"]["spells"]["count"])
        return [Row(i if key == "items" else i - first, f"{'thing' if key == 'items' else 'spell'} {i if key == 'items' else i - first}", body=b"", fields={"told": text, "numbers": CLOSED})
                for i in range(first, first + count) for text in [game.own("told", i)] if text]


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n``, by way of that of *Dawn of Souls*, for Compare."""
    dawn, kind = tool("ff2_gba").BOOK, {"items": "things", "spells": "spells", "uses": "uses"}.get(table)
    there = tool("ff2_psp").there(kind, n) if kind else n
    known = {"map_headers": dawn["maps"], "maps": dawn["maps"], "encounters": dawn["tables"]["groups"], "shops": {"count": 0x200}}.get(table) or dawn["tables"].get(table)
    return ("PSP line", n) if there is None or not kind and known and n >= known["count"] else of_dawn(game, table, there)
