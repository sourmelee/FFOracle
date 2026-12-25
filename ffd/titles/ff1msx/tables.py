"""Data Browser tables of Final Fantasy for MSX2: those of the Famicom, with what this program does in another way."""
from __future__ import annotations

import re

from ...services.tables import TableSpec
from ..ff1nes.tables import MEANING as FAMICOM, TABLES, Ff1Tables

#: what is not as on the Famicom, or has another place: (table, field) -> meaning
MEANING = {
    ("weapons", "critical"): "a number of 0 to 200 not above this adds the damage again. On the Famicom the weapon's number serves in its place | HIGH | BATTLE.COM 91FA",
    ("weapons", "elements"): "never comes into battle: the routine that adds it is there (BATTLE.COM 9545) and nobody calls it | HIGH",
    ("weapons", "strong_against"): "never comes into battle: the routine that adds it is there (BATTLE.COM 9545) and nobody calls it | HIGH",
    ("weapons", "picture"): "bits 6 to 2: which of 32 figures is shown beside the member | HIGH | BATTLE.COM A537", ("weapons", "colours"): "bits 3 to 0: which of 16 rows of three colours | HIGH | BATTLE.COM AF68",
    ("spells", "picture"): "bits 6 to 2: the first of the two figures that are shown beside the member | HIGH | BATTLE.COM A54E", ("spells", "colours"): "bits 3 to 0: which of 16 rows of three colours | HIGH | BATTLE.COM AF68",
    ("spells", "learnt_by"): "a word for each spell: a set bit forbids it | HIGH | SMAP.COM 31F8", ("spells", "outside"): "what it does from the menu on the Famicom | MEDIUM here: the listing was read, not run",
    ("encounters", "rate"): "a battle at a step in so many of 256 cases; at sea as many as on foot (the Famicom has 3 there) | HIGH | MAIN.COM 435C",
    ("levels", "rises"): "these rise for certain, each other one in 85 of 256 cases | HIGH | BATTLE.COM 872D", ("classes", "magic_defence_a_level"): "the changed black belt keeps its 4; on the Famicom it falls to 1 | HIGH | BATTLE.COM 8835",
    ("map_headers", "song"): "from a list by map, given here by the number of the cartridge's song with the same tune | HIGH | MAIN.COM 057D",
    **{("formations", name): "kept from the Famicom, whose pictures it chose; here every monster has a picture of its own | MEDIUM" for name in ("tiles", "pictures", "colours", "colours_of_kinds")}}
_PLACE = re.compile(r"\| (?=[0-9A-F]{2}:[0-9A-F]{4})")
_ADDRESS = re.compile(r"\b[0-9A-F]{2}:[0-9A-F]{4}\b")
_TABLE = re.compile(r"\| table (\w+) at [0-9A-F]+$")


class Ff1MsxTables(Ff1Tables):
    def __init__(self, game=None):
        super().__init__(game)
        label, columns = TABLES["weapons"]
        self.specs["weapons"] = TableSpec("weapons", label, [c for c in columns if c != "critical_in_fact"])

    def meaning(self, key, name) -> str:
        """The Famicom's words hold here too, since the numbers were compared one by one; the places they name are those of the cartridge."""
        if (key, name) in MEANING:
            return MEANING[key, name]
        text = super().meaning(key, name)
        if (key, name) in FAMICOM:
            return _PLACE.sub("| as on the Famicom, there at ", text)
        return _TABLE.sub(self._file, f"on the Famicom: {text}" if _ADDRESS.search(text) else text)

    def _file(self, found) -> str:
        """The file of the disk with a table, and the place in it."""
        at = int(self.book["tables"][found[1]]["at"], 16)
        return next((f"| {name} {place + at - first:04X}" for first, count, name, place in (self.rom.filled if self.rom else ()) if first <= at < first + count), found[0])

    def _rows_weapons(self):
        rows = super()._rows_weapons()
        for row in rows:
            del row.fields["critical_in_fact"]
        return rows
