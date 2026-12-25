"""Data Browser tables of Final Fantasy for the Famicom and the NES, from FFSentinel's ``ff1_nes.json``.

A table here is a table of the schema with names put to its numbers, or several of them joined (a spell with its price
and who may learn it). What a field means and where the program reads it is the note of its table in the schema.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Bits, Choice
from .data import CHANCES, MAPS, WORLD, Ff1Game

#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["hp", "damage", "hits", "accuracy", "evade", "absorb", "magic_defence", "weak", "resists", "acts", "experience", "gil"]),
    "formations": ("Formations", ["monsters", "numbers", "other_numbers", "surprise", "no_running", "met_in"]),
    "encounters": ("Encounters", ["formations", "rate", "where"]),
    "items": ("Things, spells and sums by name", ["kind", "price", "sells_for", "sold_in", "in_chests"]),
    "weapons": ("Weapons", ["damage", "hit", "critical", "critical_in_fact", "elements", "strong_against", "casts", "worn_by"]),
    "armour": ("Armour", ["kind", "absorb", "weight", "resists", "casts", "worn_by"]),
    "spells": ("Spells and acts of monsters", ["kind", "chance", "power", "elements", "whom", "message", "price", "learnt_by"]),
    "acts": ("Acts of monsters", ["spell_chance", "spells", "act_chance", "acts", "monsters"]),
    "classes": ("Classes", ["hp", "strength", "agility", "intelligence", "vitality", "luck", "hit_a_level", "magic_defence_a_level", "weapons", "spells"]),
    "levels": ("Levels", ["class", "level", "experience", "rises", "charges"]),
    "shops": ("Shops, inns and clinics", ["kind", "goods", "places"]),
    "chests": ("Chests", ["holds", "places"]),
    "map_headers": ("Maps", ["squares", "song", "rate", "encounters", "ways"]),
}
#: browser table -> tables of the schema whose rows it joins; a record's bytes are theirs, one behind the other
SOURCE = {"monsters": ("monsters",), "formations": ("formations",), "encounters": ("encounters",), "items": (), "weapons": ("weapons",), "armour": ("armour",), "spells": ("spells",), "acts": ("acts",),
          "classes": ("classes",), "levels": ("growth",), "shops": (), "chests": ("chests",), "map_headers": ()}
#: fields whose bytes the schema gives under another name, or not at all
OWN_BYTES = {
    "formations": {"tiles": [0], "field": [0], "pictures": [1], "monsters": [2, 3, 4, 5], "numbers": [6, 7, 8, 9], "colours": [10, 11], "surprise": [12], "no_running": [13], "colours_of_kinds": [13], "other_numbers": [14, 15]},
    "encounters": {"formations": list(range(8))}, "acts": {"spell_chance": [0], "act_chance": [1], "spells": list(range(2, 11)), "acts": list(range(11, 16))}, "chests": {"holds": [0]},
    "classes": {"class": [0], "unused": list(range(11, 16))}, "map_headers": {"squares": [0], "rate": [1]}}
#: table -> fields of the schema that OWN_BYTES takes the place of
HIDDEN = {"formations", "encounters", "acts", "chests"}
#: what the schema has no words for: (table, field) -> meaning
MEANING = {
    ("monsters", "hp"): "hit points | HIGH", ("monsters", "damage"): "each blow is drawn from this to twice this | HIGH | 0C:A7F5", ("monsters", "hits"): "how many times it strikes | HIGH | 0C:A5BC", ("monsters", "accuracy"): "added to 168 against the evade | HIGH | 0C:A71D",
    ("monsters", "critical"): "a number of 0 to 200 not above this adds the damage again, without absorb | HIGH | 0C:A83E", ("monsters", "touch"): "the state its blow leaves behind | HIGH | 0C:A853",
    ("monsters", "touch_element"): "element of the touch; the program never reads it and takes `weak` in its place | HIGH that nothing reads it, its name MEDIUM | 0C:A5BA",
    ("monsters", "morale"): "runs when this, less twice the first member's level less 1, plus 0 to 50, is below 80 | HIGH | 0C:B22B", ("monsters", "acts"): "its row of the acts; none: it only strikes | HIGH | 0C:B2A2",
    ("monsters", "met_in"): "formations with it",
    ("formations", "monsters"): "up to four kinds | HIGH | 0B:A12A", ("formations", "numbers"): "fewest and most of each kind | HIGH | 0B:A12A", ("formations", "other_numbers"): "the second line-up, which only the first two kinds have (bit 7 of a formation's number) | HIGH | 0B:A12A",
    ("formations", "surprise"): "taken from (agility + luck of the first member) / 8 + 0 to 100; up to 10 the monsters begin, from 90 on the party | HIGH | 0C:93D6", ("formations", "no_running"): "bit 0 of the flags: no running, and nobody is taken by surprise | HIGH | 0C:A3E1",
    ("formations", "tiles"): "which of the 16 sets of tiles | HIGH | 0F:EB09", ("formations", "field"): "0 nine small ones, 1 four large ones, 2 both, 3 a fiend, 4 the last enemy | HIGH | 0B:A1A0", ("formations", "pictures"): "two bits for each kind: which of the set's four pictures | HIGH | 0B:A1A0",
    ("formations", "colours"): "its two rows of colours | HIGH | 0B:A199", ("formations", "colours_of_kinds"): "bits 7 to 4: which of the two rows each kind has | HIGH | 0B:A199", ("formations", "met_in"): "rows of the encounters, and maps with a square that holds this battle",
    ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64 | HIGH | 0F:C56A", ("encounters", "chances"): "of each of the eight | HIGH | 0F:C56A", ("encounters", "rate"): "a battle at a step in so many of 256 cases | HIGH | 0F:C74E, 0F:C4FD",
    ("encounters", "where"): "a field of the world (32 by 32 squares), the rivers, the sea, or a map | HIGH | 0F:C518",
    ("items", "kind"): "by its number, as the list of names is laid out | HIGH", ("items", "price"): "gil; for a sum of gil in a chest the sum itself | HIGH | 0F:ED48", ("items", "sells_for"): "half the price | HIGH | 0E:AAC7", ("items", "sold_in"): "shops that have it among their goods",
    ("items", "in_chests"): "numbers of the chests that hold it",
    ("weapons", "critical_in_fact"): "the program takes the weapon's number, 1 to 40, for its critical value (bare hands of classes 2 and 8: twice the level less 1) | HIGH, shown on the running program | 0C:AD9C",
    ("weapons", "elements"): "never comes into battle: the program puts 0 there | HIGH, shown on the running program | 0C:AD79", ("weapons", "strong_against"): "never comes into battle: the program puts 0 there | HIGH, shown on the running program | 0C:AD79",
    ("weapons", "worn_by"): "a set bit forbids it | HIGH | 0E:BC43", ("armour", "worn_by"): "a set bit forbids it | HIGH | 0E:BC7E", ("armour", "kind"): "one of each kind at a time | HIGH | 0E:BCE4",
    ("spells", "message"): "shown when it works | HIGH | 0C:B169", ("spells", "price"): "gil in a shop | HIGH | 0F:ED48", ("spells", "learnt_by"): "a set bit forbids it | HIGH | 0E:AAFA", ("spells", "level"): "eight spells a level, four white, then four black | HIGH",
    ("spells", "outside"): "what it does from the menu | HIGH, run beside the program | 0E:AEFB", ("spells", "used_by"): "monsters with it among their spells or acts, and what casts it when used in battle",
    ("acts", "spell_chance"): "a spell is cast when a number of 0 to 128 is below this | HIGH | 0C:B2BF", ("acts", "act_chance"): "and else an act when another is below this | HIGH | 0C:B2EF", ("acts", "spells"): "in this order, from the front again after the last | HIGH | 0C:B2C9",
    ("acts", "acts"): "in this order, from the front again after the last | HIGH | 0C:B2F8", ("acts", "monsters"): "monsters with this row",
    ("classes", "class"): "HIGH", ("classes", "unused"): "five bytes 0 | HIGH that they are not copied", ("classes", "hit_a_level"): "HIGH | 0B:9C4D", ("classes", "magic_defence_a_level"): "HIGH | 0B:9C5B", ("classes", "weapons"): "that it may use | HIGH | 0E:BC43",
    ("classes", "armour"): "that it may wear | HIGH | 0E:BC7E", ("classes", "spells"): "that it may learn | HIGH | 0E:AAFA",
    ("levels", "class"): "the higher class goes on with the same rows | HIGH | 0B:9DF4", ("levels", "level"): "the level that is reached | HIGH", ("levels", "experience"): "in all | HIGH | 0B:9C01",
    ("shops", "kind"): "HIGH | 0F:EC44", ("shops", "goods"): "up to five, or the price of a night or of a life | HIGH | 0E:A7E4", ("shops", "places"): "maps with a door into it",
    ("chests", "holds"): "HIGH | 0F:DDEF", ("chests", "places"): "maps where a square is this chest",
    ("map_headers", "squares"): "which of the eight sets of squares | HIGH | 0F:C204", ("map_headers", "song"): "goes by the set of squares | HIGH | 0F:CFC5", ("map_headers", "rate"): "a battle at a step in so many of 256 cases | HIGH | 0F:C74E", ("map_headers", "encounters"): "its row: 64 + the map | HIGH | 0F:CDC9",
    ("map_headers", "ways"): "maps one can walk to from here", ("map_headers", "chests"): "numbers of its chests"}
KINDS = ((0x01, "none"), (0x12, "thing of the story"), (0x16, "none"), (0x1C, "thing"), (0x44, "weapon"), (0x6C, "armour"), (0xB0, "sum of gil"), (0xF0, "spell"), (0xFC, "class"), (0x100, "word of the menu"))
PIECES = {0: "body", 1: "shield", 2: "head", 3: "hand"}
FIELDS = {0: "nine small ones", 1: "four large ones", 2: "large and small ones", 3: "a fiend", 4: "the last enemy"}
SIZE = {"u8": 1, "u16": 2, "u24": 3}


class Ff1Tables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game: Ff1Game = None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index = game, game and game.rom, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}
        self.book = tool("ff1_nes").BOOK

    def available(self) -> bool:
        return self.game is not None

    # ----------------------------------------------------------- schema
    def meaning(self, key, name) -> str:
        text = MEANING.get((key, name))
        if text:
            return text
        for source in SOURCE.get(key, ()):
            table = self.book["tables"][source]
            if any(f[0] == name for f in table["fields"]) or name in OWN_BYTES.get(key, ()):
                return f"{table.get('note', name.replace('_', ' '))} | table {source} at {table['at']}"
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        """Field -> its bytes in the record."""
        if key not in self._maps:
            out, start = dict(OWN_BYTES.get(key, {})), 0
            for source in SOURCE.get(key, ()):
                for f in self.book["tables"][source]["fields"]:
                    if key not in HIDDEN and not f[0].startswith("unused_"):
                        out.setdefault(f[0], list(range(start, start + SIZE[f[1]])))
                    start += SIZE[f[1]]
            self._maps[key] = out
        return self._maps[key]

    def _body(self, key, i) -> bytes:
        out = b""
        for table in SOURCE[key]:
            t = self.book["tables"][table]
            at = int(t["at"], 16) + t["size"] * i
            out += bytes(self.rom.b[at:at + t["size"]])
        return out

    def bits(self, value, names):
        return Bits(value, self.book["bits"][names])

    # ----------------------------------------------------------- reading
    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            if key not in self.specs:
                raise KeyError(key)
            rows = getattr(self, "_rows_" + key)()
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    def pair(self, key, i) -> tuple:
        """(name on the cartridge, English or "") of a record."""
        if key == "spells":
            place = ("names", 0xB0 + i) if i < 0x40 else ("names", 0x19 + i - 0x40) if i < 0x42 else ("attacks", i - 0x42)
        else:
            place = {"monsters": ("monsters", i), "items": ("names", i), "weapons": ("names", 0x1C + i), "armour": ("names", 0x44 + i), "classes": ("names", 0xF0 + i)}.get(key)
        return self.game.pair(*place) if place else ("", "")

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        if key == "formations":
            return self._line_up(i)
        if key in ("monsters", "spells", "items", "weapons", "armour", "classes"):
            own, english = self.pair(key, i)
            return f"{own} ({english})" if english and english != own else own
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def _named(self, key, i, **more) -> Row:
        own, english = self.pair(key, i)
        return Row(i, english or own, jp=own if english else "", **more)

    # ---------------------------------------------------------- battles
    def _line_up(self, i, other=False) -> str:
        return ", ".join(f"{self.name('monsters', m)} x{lo}" + (f" to {hi}" if hi != lo else "") for m, lo, hi in self.rom.formation(i | 0x80 * other)) if i < 128 else ""

    def met(self, number) -> str:
        """The line-up of a formation as a number with bit 7 names it."""
        return self._line_up(number & 0x7F, bool(number & 0x80))

    def _having(self) -> Dict[int, list]:
        """Row of the acts -> monsters that have it."""
        out = defaultdict(list)
        for i in range(self.rom.count("monsters")):
            out[self.rom.row("monsters", i)["acts"]].append(i)
        return out

    def _kinds(self, i) -> list:
        """The monsters of formation ``i``, of both line-ups."""
        return list(dict.fromkeys(m for number in (i, i | 0x80) for m, _lo, _hi in self.rom.formation(number)))

    def _rows_monsters(self):
        rows, met = [], defaultdict(list)
        for f in range(self.rom.count("formations")):
            for m in self._kinds(f):
                met[m].append(f)
        for i in range(self.rom.count("monsters")):
            m = self.rom.row("monsters", i)
            acts = m["acts"] if m["acts"] != 0xFF else None
            fields = {**m, "acts": Named(acts, self._acts_name(acts)) if acts is not None else "strikes only", "touch": self.bits(m["touch"], "states"), "kinds": self.bits(m["kinds"], "kinds"),
                      **{k: self.bits(m[k], "elements") for k in ("touch_element", "weak", "resists")}, "met_in": met[i]}
            rows.append(self._named("monsters", i, body=self._body("monsters", i), fields=fields, links=[("acts", "acts", acts)] * (acts is not None) + [("met", "formations", f) for f in met[i]]))
        return rows

    def _rows_formations(self):
        rows, where = [], defaultdict(list)
        for i in range(self.rom.count("encounters")):
            for f in dict.fromkeys(v & 0x7F for v in self.rom.row("encounters", i).values()):
                if self._used(i):
                    where[f].append(("encounters", i))
        for number in range(MAPS):
            for t in self.game.objects(number)["triggers"]:
                if t["what"] == "battle" and ("map_headers", number) not in where[t["number"] & 0x7F]:
                    where[t["number"] & 0x7F].append(("map_headers", number))
        for i in range(self.rom.count("formations")):
            raw, kinds = self.rom.row("formations", i), self._kinds(i)
            count = lambda number: [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in self.rom.formation(number)]
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": count(i), "other_numbers": self._line_up(i, True), "surprise": raw["surprise"], "no_running": "yes" if raw["flags"] & 1 else "",
                      "tiles": raw["kind_and_tiles"] & 15, "field": Choice(raw["kind_and_tiles"] >> 4, {str(k): v for k, v in FIELDS.items()}), "pictures": [raw["pictures"] >> 2 * k & 3 for k in range(4)],
                      "colours": [raw["colours_0"], raw["colours_1"]], "colours_of_kinds": [raw["flags"] >> 7 - k & 1 for k in range(4)],
                      "met_in": [self.row("encounters", n).name if table == "encounters" else f"square of map {self.game.map_label(n)}" for table, n in where[i]] or "nothing names it"}
            rows.append(Row(i, self._line_up(i) or self._line_up(i, True), body=self._body("formations", i), fields=fields,
                            links=[("monster", "monsters", m) for m in kinds] + [("met", table, n) for table, n in where[i]]))
        return rows

    def _used(self, i) -> bool:
        """Whether a place has battles: a map without any may still have a row (0F:C74E)."""
        return i < 0x40 or i in (0x40, 0x41, 0x42) or bool(i - 0x40 < MAPS and self.game.rate(i - 0x40))

    def _place(self, i) -> str:
        if i < 0x40:
            return f"World from {32 * (i & 7)},{32 * (i >> 3)}"
        parts = {0x40: "rivers of the north", 0x41: "rivers of the south", 0x42: "the sea"}
        return parts.get(i) or (self.game.map_label(i - 0x40) if i - 0x40 < MAPS else "no map")

    def _rows_encounters(self):
        rows, world = [], int(self.book["values"]["world_rates"]["at"], 16)
        for i in range(self.rom.count("encounters")):
            numbers, used = list(self.rom.row("encounters", i).values()), self._used(i)
            rate = self.rom.b[world + (i == 0x42)] if i <= 0x42 else self.game.rate(i - 0x40) if i - 0x40 < MAPS else 0
            fields = {"formations": [Named(f & 0x7F, self.met(f)) for f in numbers], "chances": [f"{n} of 64" for n in CHANCES], "rate": rate, "where": self._place(i) if used else f"{self._place(i)}: no battles by chance"}
            rows.append(Row(i, self._place(i), body=self._body("encounters", i), fields=fields, links=[("met", "formations", f) for f in dict.fromkeys(n & 0x7F for n in numbers)] + [("map", "map_headers", i - 0x40)] * (0x43 <= i < 0x40 + MAPS)))
        return rows

    def _acts_name(self, i) -> str:
        spell, act, spells, acts = self.rom.acts(i)
        return ", ".join(dict.fromkeys(self.name("spells", s) for s in ((*spells,) if spell else ()) + ((*acts,) if act else ())))

    def _rows_acts(self):
        rows, having = [], self._having()
        for i in range(self.rom.count("acts")):
            spell, act, spells, acts = self.rom.acts(i)
            named = lambda numbers: [Named(s, self.name("spells", s)) for s in numbers]
            fields = {"spell_chance": f"{spell} of 129" if spell else "never", "spells": named(spells) if spell else "", "act_chance": f"{act} of 129" if act else "never", "acts": named(acts) if act else "", "monsters": [Named(m, self.name("monsters", m)) for m in having[i]]}
            rows.append(Row(i, self._acts_name(i), body=self._body("acts", i), fields=fields, links=[("spell", "spells", s) for s in dict.fromkeys((*spells, *acts))] + [("monster", "monsters", m) for m in having[i]]))
        return rows

    # ------------------------------------------------------------ things
    def cast(self, v):
        """What a piece casts when used in battle: the row of the spells + 1, 0 nothing."""
        return Named(v, self.name("spells", v - 1)) if v else ""

    def _classes(self, numbers) -> str:
        """Classes in words; who is allowed after the change of class only is named by the higher class."""
        numbers = set(numbers)
        if len(numbers) == 12:
            return "every class"
        return ", ".join(self.name("classes", c) for c in sorted(numbers) if c < 6 or c - 6 not in numbers) or "nobody"

    def _rows_items(self):
        rom, sold, chests, rows = self.rom, defaultdict(list), defaultdict(list), []
        for s in range(self.book["values"]["shops"]["count"]):
            for x in rom.shop(s)[1]:
                sold[x].append(s)
        for number in self._chests():
            chests[rom.row("chests", number)["thing"]].append(number)
        for i in range(1, 256):
            kind = next(word for below, word in KINDS if i < below)
            if kind == "none":
                continue
            price = rom.price(i) if i < rom.count("prices") else 0
            links = [("weapon", "weapons", i - 0x1C)] if kind == "weapon" else [("armour", "armour", i - 0x44)] if kind == "armour" else [("spell", "spells", i - 0xB0)] if kind == "spell" else [("class", "classes", i - 0xF0)] if kind == "class" else []
            fields = {"kind": kind, "price": price or "", "sells_for": price // 2 if kind in ("weapon", "armour") and price else "", "sold_in": sold[i], "in_chests": chests[i]}
            rows.append(self._named("items", i, fields=fields, links=links + [("shop", "shops", s) for s in sold[i]] + [("chest", "chests", c) for c in chests[i]]))
        return rows

    def _rows_weapons(self):
        rows = []
        for i in range(self.rom.count("weapons")):
            raw = self.rom.row("weapons", i)
            fields = {**raw, "critical_in_fact": i + 1, "casts": self.cast(raw["casts"]), "elements": self.bits(raw["elements"], "elements"), "strong_against": self.bits(raw["strong_against"], "kinds"), "picture": f"{raw['picture']:02X}", "colours": f"{raw['colours']:02X}",
                      "worn_by": self._classes(self.rom.usable("weapons", i))}
            rows.append(self._named("weapons", i, body=self._body("weapons", i), fields=fields, links=[("thing", "items", 0x1C + i)] + [("casts", "spells", raw["casts"] - 1)] * bool(raw["casts"])))
        return rows

    def _rows_armour(self):
        rows, kinds = [], self.rom.fixed("armour_kinds")
        for i in range(self.rom.count("armour")):
            raw = self.rom.row("armour", i)
            fields = {**raw, "kind": Choice(self.rom.b[kinds + i], {str(k): v for k, v in PIECES.items()}), "resists": self.bits(raw["resists"], "elements"), "casts": self.cast(raw["casts"]), "worn_by": self._classes(self.rom.usable("armour", i))}
            rows.append(self._named("armour", i, body=self._body("armour", i), fields=fields, links=[("thing", "items", 0x44 + i)] + [("casts", "spells", raw["casts"] - 1)] * bool(raw["casts"])))
        return rows

    def _rows_spells(self):
        rows, users, menu = [], defaultdict(list), tool("ff1_nes_menu").SPELLS
        having = self._having()
        for i in range(self.rom.count("acts")):
            spell, act, spells, acts = self.rom.acts(i)
            for s in dict.fromkeys(((*spells,) if spell else ()) + ((*acts,) if act else ())):
                users[s] += [("monsters", m) for m in having[i]]
        for table in ("weapons", "armour"):
            for i in range(self.rom.count(table)):
                if self.rom.row(table, i)["casts"]:
                    users[self.rom.row(table, i)["casts"] - 1].append((table, i))
        for i in range(self.rom.count("spells")):
            raw, learnt = self.rom.row("spells", i), i < 0x40
            message = self.rom.row("messages", i)["message"] if learnt else 0
            fields = {**raw, "kind": Choice(raw["kind"], {str(int(k, 16)): v for k, v in self.book["spell_kinds"].items()}), "elements": self.bits(raw["elements"], "elements"), "whom": Choice(raw["whom"], self.book["whom"]),
                      "power": self.bits(raw["power"], "states") if raw["kind"] in (3, 8, 18) else self.bits(raw["power"], "elements") if raw["kind"] == 10 else raw["power"],
                      "picture": f"{raw['picture']:02X}" if raw["picture"] else "none", "colours": f"{raw['colours']:02X}", "message": self.game.said("battle", message - 1) if message else "",
                      "price": self.rom.price(0xB0 + i) if learnt else "", "level": f"{i // 8 + 1}, {'white' if i % 8 < 4 else 'black'}" if learnt else "", "learnt_by": self._classes(self.rom.learnable(i)) if learnt else "",
                      "outside": self._outside(menu[i]) if i in menu else "", "used_by": [self.name(table, n) for table, n in users[i]]}
            rows.append(self._named("spells", i, body=self._body("spells", i), fields=fields, links=[("thing", "items", 0xB0 + i)] * learnt + [("used by", table, n) for table, n in users[i]]))
        return rows

    @staticmethod
    def _outside(what) -> str:
        """An entry of FFSentinel's list of spells that work from the menu, in words."""
        if what[1] in ("one", "all"):
            return f"gives {'one member' if what[1] == 'one' else 'everyone'} {what[2]} to {what[2] + what[3]} hit points"
        return {"full": "gives one member all hit points; a dead one stays dead", "state": f"heals {'poison' if what[2:] == (3,) else 'stone'}",
                "life": "a dead member lives again with " + ("1 hit point" if what[2:] == (1,) else "all hit points"), "back one map": "back one map", "out to the world": "out to the world"}[what[1]]

    # ------------------------------------------------------------ classes
    def _rows_classes(self):
        rows, rise = [], self.book["values"]["growth_by_class"]
        for c in range(12):
            raw = self.rom.row("classes", c) if c < 6 else {}
            fields = {"class": Named(raw["class"], self.name("classes", raw["class"])) if raw else f"from class {c - 6} by the change of class", **{k: raw.get(k, "") for k in ("hp", "strength", "agility", "intelligence", "vitality", "luck", "damage", "hit", "evade", "magic_defence")},
                      "unused": [raw[f"unused_{k}"] for k in range(5)] if raw else "", "hit_a_level": self.rom.b[int(rise["hit"], 16) + c], "magic_defence_a_level": self.rom.b[int(rise["magic_defence"], 16) + c],
                      "weapons": sum(c in self.rom.usable("weapons", i) for i in range(40)), "armour": sum(c in self.rom.usable("armour", i) for i in range(40)), "spells": sum(c in self.rom.learnable(i) for i in range(64))}
            links = [("weapon", "weapons", i) for i in range(40) if c in self.rom.usable("weapons", i)] + [("armour", "armour", i) for i in range(40) if c in self.rom.usable("armour", i)] + [("spell", "spells", i) for i in range(64) if c in self.rom.learnable(i)]
            rows.append(self._named("classes", c, body=self._body("classes", c) if raw else b"", fields=fields, links=links))
        return rows

    def _rows_levels(self):
        rows = []
        for c in range(6):
            for k, (level, total, rises, charges) in enumerate(self.rom.levels(c)):
                fields = {"class": Named(c, self.name("classes", c)), "level": level, "experience": total, "rises": self.bits(rises, "rises"), "charges": self.bits(charges, "charges")}
                rows.append(Row(49 * c + k, f"{self.game.short('names', 0xF0 + c)}, level {level}", body=self._body("levels", 49 * c + k), fields=fields, links=[("class", "classes", c)]))
        return rows

    # ------------------------------------------------------------ places
    def _rows_shops(self):
        doors, rows, table = defaultdict(list), [], self.book["values"]["shops"]
        for number in self.game.map_numbers:
            for t in self.game.objects(number)["triggers"]:
                if "shop" in t:
                    doors[t["shop"]].append(number)
        for i in range(table["count"]):
            kind, goods, price = self.rom.shop(i)
            maps = list(dict.fromkeys(doors[i]))
            fields = {"kind": Choice(kind, self.book["shop_kinds"]), "goods": f"{price} gil" if price is not None else [Named(x, f"{self.game.item(x)}, {self.rom.price(x)} gil") for x in goods], "places": [self.game.map_label(n) for n in maps] or "no map"}
            if goods or price is not None:
                rows.append(Row(i, ", ".join(dict.fromkeys(self.game.area(n) for n in maps)) + f": {self.book['shop_kinds'][str(kind)]}", fields=fields, links=[("sells", "items", x) for x in goods] + [("map", "map_headers", n) for n in maps if n != WORLD]))
        return rows

    def _chests(self) -> Dict[int, list]:
        """Chest -> [(map, x, y)]."""
        out = defaultdict(list)
        for number in range(MAPS):
            for c in self.game.objects(number)["chests"]:
                out[c["number"]].append((number, c["x"], c["y"]))
        return dict(sorted(out.items()))

    def _rows_chests(self):
        rows, places = [], self._chests()
        for i in range(256):
            thing = self.rom.row("chests", i)["thing"]
            fields = {"holds": Named(thing, self.game.item(thing)), "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in places.get(i, ())] or "no square is this chest"}
            rows.append(Row(i, self.game.item(thing), body=self._body("chests", i), fields=fields, links=[("thing", "items", thing)] * (self.row("items", thing) is not None) + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in places.get(i, ()))]))
        return rows

    def _rows_map_headers(self):
        rows, sets, rates = [], self.book["tables"]["tiles_by_map"], self.book["tables"]["rates"]
        for number in range(MAPS):
            found, chance = self.game.objects(number), self.game.rate(number)
            ways = list(dict.fromkeys(e["map"] for e in found["exits"] if "map" in e))
            fields = {"squares": self.game.media.tiles(number), "song": self.game.song(number), "rate": chance or f"{self.rom.row('rates', number + 1)['below']}, but no square brings a battle", "encounters": 0x40 + number if chance else "", "ways": [self.game.map_label(n) for n in ways], "chests": sorted({c["number"] for c in found["chests"]})}
            rows.append(Row(number, self.game.place(number), body=bytes((self.rom.b[int(sets["at"], 16) + number], self.rom.b[int(rates["at"], 16) + number + 1])), fields=fields,
                            links=[("encounters", "encounters", 0x40 + number)] * bool(chance) + [("way", "map_headers", n) for n in ways] + [("chest", "chests", c) for c in fields["chests"]]))
        return rows

    def engine_view(self, key, row):
        return []
