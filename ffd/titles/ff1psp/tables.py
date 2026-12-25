"""Data Browser tables of Final Fantasy of the PSP line, from FFSentinel's ``ff1_psp.json``: those of *Dawn of Souls* under the same names, with
Labyrinth of Time. The PSP borrows them, since its program is encrypted; without a lender it shows the names that its archive has."""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property

from ...services.tables import Row
from ..ff1gba.data import CHAOS
from ..ff1gba.tables import NEW_FORMATIONS, OF_CHAOS, Ff1GbaTables, of_the_famicom as of_dawn
from ..ffsentinel import tool
from .data import CLOSED, FIRST, KINDS, LABYRINTH

SPANS = 7                                  # spans of time in Labyrinth of Time, before the last


class Ff1PspTables(Ff1GbaTables):
    BOOK = "ff1_psp"
    TABLES = {key: (label, [*columns, *(["quick"] if key == "monsters" else [])]) for key, (label, columns) in Ff1GbaTables.TABLES.items()}
    OWN_BYTES = {**Ff1GbaTables.OWN_BYTES, "spells": {"learnt_by": [14, 15]}, "encounters": {"formations": list(range(8))},
                 "formations": {"open_bytes": [0], "no_running": [1], "surprise": [2], "monsters": [3, 6, 9, 12], "numbers": [4, 5, 7, 8, 10, 11, 13, 14], "other_numbers": list(range(15, 30))},
                 "map_headers": {"wide": [0, 1, 2, 3], "high": [0, 1, 2, 3], "picture_set": [4], "rooms": [5], "own_name": [6], "texts": list(range(16, 24)), "open_bytes": [7, *range(8, 16), *range(24, 40)]}}
    FORMATIONS = (*range(128), *range(NEW_FORMATIONS, 616))
    MEANING = {**Ff1GbaTables.MEANING, ("monsters", "quick"): "added to its agility when the order of a round is drawn | HIGH | the Java of the Android version", ("map_headers", "texts"): "packs that have what is said here | HIGH",
               ("formations", "surprise"): "taken from the lot at the start: more makes it likelier that the monsters begin | HIGH | the Java of the Android version",
               ("map_headers", "open_bytes"): "doors and their number, a show over the map; the rest is open", ("map_headers", "picture_set"): "which pack of squares | HIGH", ("map_headers", "own_name"): "HIGH",
               ("encounters", "rate"): "chances of 1024 at the first and at the sixteenth step since the last battle | HIGH"}

    def __init__(self, game=None):
        super().__init__(game)
        if game is not None:
            if game.open and "dungeons" not in game.book["tables"]:                  # the old Android version has the older game only
                self.specs = {key: spec for key, spec in self.specs.items() if key not in ("dungeons", "hoards")}
            if game.program_from or not game.open:
                word = "borrowed" if game.open else "names only"
                self.specs = {key: type(spec)(key, f"{spec.label} ({word})", spec.columns if game.open else ["told"] if key not in ("monsters", "classes") else ["numbers"]) for key, spec in self.specs.items() if game.open or key in NAMES_ONLY}

    def rows(self, key):
        if key not in self._rows and self.game is not None and key in self.specs:
            rows = getattr(self, "_rows_" + key)() if self.game.open else self._names(key)
            for row in rows if self.game.borrowed else ():
                row.fields["source"] = self.game.borrowed
            for row in rows if self.game.open else ():                               # the old Android version tells of places that it does not have
                row.links[:] = [at for at in row.links if at[1] != "map_headers" or at[2] < self.game.rom.maps_count]
            self._index[key], self._rows[key] = {row.id: row for row in rows}, rows
        return super().rows(key)

    def meaning(self, key, name):
        if name == "source":
            return "the version whose program has this record | HIGH: both hold the same 260 maps, of the same names in the same order"
        return super().meaning(key, name)

    @cached_property
    def _hoarded(self):
        return super()._hoarded if "hoards" in self.specs else defaultdict(list)

    def _names(self, key):
        """What the archive of the PSP says about a list whose numbers are out of reach: names and descriptions in its own order."""
        game, first = self.game, FIRST.get(key)
        if key == "items":
            return [Row(n, game.item(n), body=b"", fields={"kind": KINDS[game.rom.split(n)[0]], "told": game.own("items_told", n), "numbers": CLOSED}) for n in game.things]
        if key in ("weapons", "armour"):
            return [Row(i, name, body=b"", fields={"told": game.own("items_told", first + i), "numbers": CLOSED}) for i in range(1, game.book["texts"][key]["count"]) for name in [game.item(first + i)] if name]
        if key == "spells":
            return [Row(i, game.act(i), body=b"", fields={"told": game.own("spells_told", i) if i < 65 else "", "numbers": CLOSED}) for i in range(1, 65 + len(game.rom.named_list("acts")))]
        return [Row(i, game.own(key, i), body=b"", fields={"numbers": CLOSED}) for i in range(game.book["texts"][key]["count"])]

    def part(self, number, k, many):
        if number >= LABYRINTH:
            return f"up to {5 * k + 5} minutes after one came in" if k < SPANS else "later"
        return super().part(number, k, many)

    def _rows_map_headers(self):
        rows = super()._rows_map_headers()
        for row in rows:
            row.fields["texts"] = ", ".join(self.rom.packs_of(row.id))
            if self.rom.files is None:
                row.fields.update(wide="in the archive that the app fetched", high="")
        return rows

    def formation_of(self, number, _row=None):
        return (number, False) if number >= NEW_FORMATIONS else super().formation_of(number)


#: tables of which the archive of the PSP has the names
NAMES_ONLY = ("monsters", "items", "weapons", "armour", "spells", "classes")


def of_the_famicom(game, table: str, n: int):
    """The number of the Famicom edition for record ``n``, for Compare. What *Dawn of Souls* added keeps that version's number, what is new here one of its own."""
    reader = tool("ff1_psp")
    if table == "items":
        kind, i = game.rom.split(n)
        there = reader.there(kind, i)
        there = None if there is None else FIRST[kind] + there
    else:
        there = None if n >= FIRST_NEW.get(table, n + 1) else reader.there(table, n)
    if there is None:
        return "PSP line", n
    own = of_dawn(game, table, n)
    return ("Advance", there) if isinstance(own, tuple) and own[0] == "Advance" else own


#: first number that *Dawn of Souls* does not have
FIRST_NEW = {"map": LABYRINTH, "maps": LABYRINTH, "map_headers": LABYRINTH, "encounters": OF_CHAOS + 10 * (LABYRINTH - CHAOS), "formations": 369, "chests": 256, "acts": 69}
