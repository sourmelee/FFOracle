"""Data Browser tables of Final Fantasy for the WonderSwan Color, from FFSentinel's ``ff1_wsc.json``.

Tables and fields are called as in the Famicom edition where both versions have them. What a field means and where the program reads it
is the note of its table in the JSON.
"""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from typing import Dict, List

from ...services.tables import Row
from ..ff1nes import tables as nes
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Choice
from ..wsc_common import CHANCES, WORLD, WscTables

WEAPONS, ARMOUR = 0x40, 0x70               # number of the first weapon and of the first piece of armour
#: rows of the encounters that are no field of the common set: number here -> (set of the JSON, what it is)
RIVERS, SOUTH, SEA, OTHER, INSIDE = 64, 65, 66, {"3": 100, "4": 200}, 1000
#: kind of ground of the world -> number of its picture, set of formations (C000:4642)
GROUNDS = range(1, 13)
#: line-ups on the screen; the Famicom counts the second and the third the other way round
FIELDS = {0: nes.FIELDS[0], 1: nes.FIELDS[2], 2: nes.FIELDS[1], 3: nes.FIELDS[3], 4: "one large one"}
KINDS = ((0x01, "none"), (0x12, "thing of the story"), (0x20, "none"), (0x26, "thing"), (0x40, "none"), (0x68, "weapon"), (0x70, "none"), (0x98, "armour"), (0x100, "none"))
ACT = "each act by its row of the spells less 65"


class Ff1WscTables(WscTables):
    BOOK = "ff1_wsc"
    TABLES = {
        "monsters": nes.TABLES["monsters"], "formations": nes.TABLES["formations"],
        "encounters": ("Encounters", ["formations", "rate", "where"]),
        "items": ("Things by name", ["kind", "price", "sells_for", "sold_in", "in_chests", "told"]),
        "weapons": ("Weapons", ["damage", "hit", "critical", "elements", "strong_against", "casts", "worn_by"]),
        "armour": ("Armour", ["absorb", "weight", "resists", "casts", "worn_by"]),
        "spells": ("Spells and acts of monsters", ["kind", "chance", "power", "elements", "whom", "price", "learnt_by", "told"]),
        "acts": nes.TABLES["acts"],
        "classes": ("Classes", ["hp", "strength", "agility", "intelligence", "vitality", "luck", "damage", "weapons", "spells"]),
        "levels": nes.TABLES["levels"],
        "shops": ("Shops", ["kind", "goods", "places"]),
        "inns": ("Inns and churches", ["kind", "price", "place"]),
        "chests": nes.TABLES["chests"],
        "grounds": ("Kinds of ground of the world", ["picture", "formations", "rate"]),
        "map_headers": ("Maps", ["wide", "high", "song", "rate", "encounters", "ways"]),
    }
    SOURCE = {"monsters": ("monsters",), "formations": ("formations", ("formations", 128)), "weapons": ("weapons", "weapons_worn", "weapon_prices"), "armour": ("armour", "armour_worn", "armour_prices"),
              "spells": ("spells", "spells_learnt", "spell_prices"), "acts": ("acts",), "classes": ("classes",), "levels": ("growth",)}
    OWN_BYTES = {
        "formations": {"field": [0], "no_running": [1], "surprise": [2], "monsters": [3, 6, 9, 12], "numbers": [4, 5, 7, 8, 10, 11, 13, 14], "other_numbers": [*range(18, 30)], "other_flags": [15, 16, 17]},
        "acts": {"spell_chance": [0], "act_chance": [1], "spells": list(range(2, 11)), "acts": list(range(11, 16))}, "encounters": {"formations": list(range(8))}, "chests": {"holds": [0, 1]},
        "weapons": {"worn_by": [8, 9], "price": [10, 11]}, "armour": {"worn_by": [4, 5], "price": [6, 7]}, "spells": {"learnt_by": [7, 8], "price": [9, 10]}, "map_headers": {"layout": [0], "picture_set": [1], "standing": [2], "rooms": [3]}}
    HIDDEN = frozenset(("formations", "acts", "encounters", "chests"))
    FORMATIONS = range(128)                # those with a row of their own; the second line-ups are told with the first
    NAMED = {"monsters": ("monsters", 0), "items": ("items", 0), "weapons": ("items", WEAPONS), "armour": ("items", ARMOUR)}
    MEANING = {
        ("monsters", "hp"): "hit points; those of the last ten enemies are twice the Famicom's | HIGH", ("monsters", "acts"): "its row of the acts; none: it only strikes | HIGH", ("monsters", "met_in"): "formations with it",
        ("formations", "monsters"): "up to four kinds | HIGH", ("formations", "numbers"): "fewest and most of each kind | HIGH", ("formations", "other_numbers"): "the second line-up, a row of its own here: 128 further on | HIGH",
        ("formations", "other_flags"): "the first three bytes of the second line-up: its field, running, surprise", ("formations", "surprise"): "as on the Famicom, asked of the first member who stands | HIGH | 6000:1E58",
        ("formations", "no_running"): "HIGH", ("formations", "field"): "what kind of line-up stands on the screen; 1 and 2 have changed places since the Famicom | HIGH, by the sizes of the monsters",
        ("formations", "met_in"): "rows of the encounters, maps with a square that holds this battle, and scripts",
        ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64 | HIGH | C000:45E7", ("encounters", "chances"): "of each of the eight | HIGH",
        ("encounters", "rate"): "chances of 1024 at the first and at the sixteenth step since the last battle | HIGH | 7000:48D6", ("encounters", "where"): "a field of the world (32 by 32 squares), a kind of ground, or a map | HIGH | C000:462D",
        ("items", "kind"): "by its number | HIGH", ("items", "price"): "gil | HIGH | 7000:006A", ("items", "sells_for"): "half the price, as on the Famicom | MEDIUM", ("items", "sold_in"): "shops that have it among their goods",
        ("items", "in_chests"): "numbers of the chests that hold it", ("items", "told"): "what the menu says about it | HIGH",
        ("weapons", "worn_by"): "a set bit allows it (the Famicom forbids by it) | HIGH | 7000:001C", ("weapons", "price"): "gil | HIGH | 7000:0083", ("weapons", "elements"): "come into battle here, which they do not on the Famicom | HIGH | 6000:02FA",
        ("weapons", "strong_against"): "comes into battle here, which it does not on the Famicom | HIGH | 6000:02FA", ("weapons", "critical"): "the program takes the weapon's place in the list instead, as on the Famicom | HIGH | 6000:02F9",
        ("armour", "worn_by"): "a set bit allows it | HIGH | 7000:0032", ("armour", "price"): "gil | HIGH | 7000:009D",
        ("spells", "where"): "bit 0 from the menu, bit 1 in battle | MEDIUM", ("spells", "number"): "its place in its own list", ("spells", "price"): "gil in a shop | HIGH | 7000:00ED", ("spells", "learnt_by"): "a set bit allows it | HIGH | 7000:005C",
        ("spells", "level"): "four white and four black spells a level | HIGH", ("spells", "told"): "what the menu says about it | HIGH", ("spells", "used_by"): "monsters with it among their spells or acts, and what casts it when used in battle",
        ("acts", "spell_chance"): "a spell is cast when a number of 0 to 128 is below this | HIGH", ("acts", "act_chance"): "and else an act when another is below this | HIGH", ("acts", "spells"): "in this order, from the front again after the last | HIGH",
        ("acts", "acts"): f"in this order, from the front again after the last; {ACT} | HIGH", ("acts", "monsters"): "monsters with this row",
        ("classes", "weapons"): "that it may use | HIGH", ("classes", "armour"): "that it may wear | HIGH", ("classes", "spells"): "that it may learn | HIGH", ("classes", "told"): "what is said when a party is made | HIGH",
        ("classes", "second_list"): "a second list with other numbers that nothing reads (38A9A5) | HIGH", ("levels", "class"): "the higher class goes on with the same rows | HIGH", ("levels", "level"): "the level that is reached | HIGH",
        ("levels", "experience"): "in all | HIGH | 6000:0B8E", ("shops", "kind"): "HIGH", ("shops", "goods"): "HIGH | 38EA1B", ("shops", "places"): "maps where it is, worked out by the program | HIGH | F000:650D",
        ("inns", "price"): "gil a night, or for a life | HIGH | F000:5BCD, 5C69", ("inns", "kind"): "HIGH", ("inns", "place"): "its map",
        ("chests", "holds"): "a thing, or from 256 on a sum out of a list; 0: an event gives what is in it | HIGH | F000:4E20", ("chests", "places"): "maps where it stands",
        ("grounds", "picture"): "behind a battle | HIGH | C000:4646", ("grounds", "formations"): "which rows of the encounters | HIGH | C000:467D", ("grounds", "rate"): "chances of 1024 by steps since the last battle | HIGH | 7000:48F0",
        ("map_headers", "song"): "a byte a map | HIGH | 3F7769", ("map_headers", "rate"): "chances of 1024 at the first and at the sixteenth step | HIGH | 7000:48D6", ("map_headers", "encounters"): "its row | HIGH | C000:469F",
        ("map_headers", "ways"): "maps one can walk to from here", ("map_headers", "chests"): "numbers of its chests", ("map_headers", "layout"): "which layout | HIGH | 7000:24C8", ("map_headers", "picture_set"): "which of the 49 sets of tiles and squares | HIGH | 7000:4776",
        ("map_headers", "standing"): "which list of what stands there | HIGH", ("map_headers", "rooms"): "1: it has rooms that are shown when one stands inside | HIGH", ("map_headers", "wide"): "squares across | HIGH", ("map_headers", "high"): "squares down | HIGH",
        ("map_headers", "ground"): "the picture behind a battle | HIGH | C000:469F"}

    @cached_property
    def words(self):
        return tool("ff1_nes").BOOK["bits"]

    def _body(self, key, i):
        return bytes(self.rom.header(i)) if key == "map_headers" else super()._body(key, i)

    def pair(self, key, i):
        return super().pair(key, i) if key in self.NAMED else ("", "")

    def name(self, key, i):
        if key == "spells":
            return self.game.act(i)
        if key == "classes":
            return self.game.said("classes", i + 2 * (i > 5))
        return super().name(key, i)

    # ---------------------------------------------------------- battles
    def _of(self, i) -> list:
        """[(monster, fewest, most)] of a formation, without those that only come in its other line-up."""
        return [kind for kind in self.rom.formation(i) if kind[2]]

    def _line_up(self, i, other=False) -> str:
        return ", ".join(f"{self.name('monsters', m)} x{lo}" + (f" to {hi}" if hi != lo else "") for m, lo, hi in self._of(i | 0x80 * other)) if i in self.FORMATIONS else ""

    @staticmethod
    def _line_ups(i) -> tuple:
        """The rows of the list that formation ``i`` has: its line-up and the second one."""
        return i, i | 0x80

    def _kinds(self, i) -> list:
        """The monsters of formation ``i``, of both line-ups."""
        return list(dict.fromkeys(m for number in self._line_ups(i) for m, _lo, _hi in self._of(number)))

    def _having(self) -> Dict[int, list]:
        """Row of the acts -> monsters that have it."""
        out = defaultdict(list)
        for i in range(self.rom.count("monsters")):
            out[self.rom.row("monsters", i)["acts"]].append(i)
        return out

    def _rows_monsters(self):
        rows, met = [], defaultdict(list)
        for f in self.FORMATIONS:
            for m in self._kinds(f):
                met[m].append(f)
        for i in range(self.rom.count("monsters")):
            m = self.rom.row("monsters", i)
            acts = m["acts"] if m["acts"] != 0xFF else None
            fields = {**m, "acts": Named(acts, self._acts_name(acts)) if acts is not None else "strikes only", "touch": self.bits(m["touch"], "states"), "kinds": self.bits(m["kinds"], "kinds"),
                      **{k: self.bits(m[k], "elements") for k in ("touch_element", "weak", "resists")}, "met_in": met[i]}
            rows.append(self._named("monsters", i, body=self._body("monsters", i), fields=fields, links=[("acts", "acts", acts)] * (acts is not None) + [("met", "formations", f) for f in met[i]]))
        return rows

    @cached_property
    def _met(self) -> Dict[int, list]:
        """Formation -> [(table, number, words)] of what names it."""
        out = defaultdict(list)
        for i, _where, _rate, numbers in self._encounters:
            for f in dict.fromkeys(self.formation_of(v)[0] for v in numbers):
                out[f].append(("encounters", i, self._place(i)))
        for number in self.game.every_map:
            for f in dict.fromkeys(self.formation_of(t["formation"])[0] for t in self.game.objects(number)["triggers"] if "formation" in t):
                out[f].append(("map_headers", number, f"square of map {self.game.map_label(number)}"))
        for n, formation in enumerate(self._fixed()):
            out[self.formation_of(formation)[0]].append((None, n, f"battle {n} of the scripts"))
        return out

    def _fixed(self) -> list:
        """The formations of the battles that scripts begin by number."""
        at = self.rom.at(self.game.book["encounters"]["fixed"])
        return [self.rom.b[at + 2 * n] for n in range(9)]

    def _rows_formations(self):
        rows = []
        for i in range(128):
            raw, kinds, where = self.rom.row("formations", i), self._kinds(i), self._met[i]
            second = self.rom.row("formations", i + 128)
            count = [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in self._of(i)]
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": count, "other_numbers": self._line_up(i, True), "surprise": raw["surprise"], "no_running": "yes" if raw["no_running"] & 1 else "",
                      "field": Choice(raw["field"], {str(k): v for k, v in FIELDS.items()}), "other_flags": [second["field"], second["no_running"], second["surprise"]], "met_in": [words for _t, _n, words in where] or "nothing names it"}
            rows.append(Row(i, self._line_up(i) or self._line_up(i, True), body=self._body("formations", i), fields=fields, links=[("monster", "monsters", m) for m in kinds] + [("met", t, n) for t, n, _w in where if t]))
        return rows

    @cached_property
    def _encounters(self) -> list:
        """[(row, where, chances, eight formations)]: the fields of the world, its rivers and sea, the fields that differ on two kinds of ground, the maps."""
        sets, rom = self.game.book["encounters"]["sets"], self.rom
        read = lambda name, i: list(rom.b[rom.at(sets[name][0]) + 8 * i:][:8])
        field = lambda i: f"World from {32 * (i & 7)},{32 * (i >> 3)}"
        out = [(i, field(i), None, read("0", i)) for i in range(64)]
        out += [(RIVERS, "rivers", self._rate(6), read("1", 0)), (SOUTH, "rivers of the south on the Famicom; nothing reads this row", None, read("1", 1)), (SEA, "the sea", self._rate(12), read("2", 0))]
        for name, first in OTHER.items():
            ground = next(k for k in GROUNDS if self._ground(k)[1] == int(name))
            out += [(first + i, f"{field(i)}, on ground {ground}", self._rate(ground), read(name, i)) for i in range(64) if read(name, i) != read("0", i)]
        return out + [(INSIDE + m, self.game.map_label(m), self.game.rate(m), rom.encounters(m)) for m in self.game.every_map[1:] if self.game.rate(m)]

    def _ground(self, kind) -> tuple:
        """(picture, set of formations) of a kind of ground of the world: 1 and 2 stand at twice their number, the others 3 further on (7000:494B)."""
        at = self.rom.at(self.game.book["encounters"]["ground"]) + 2 * (2 * kind if kind < 3 else kind + 3)
        return self.rom.b[at], self.rom.b[at + 1]

    def _rate(self, kind) -> list:
        """Sixteen chances of 1024 of a kind of ground of the world (7000:48F0)."""
        return self.rom.rates_world(kind - 1)

    @staticmethod
    def _growing(rate) -> str:
        return f"{rate[0]} to {rate[-1]} of 1024" if rate else ""

    def _place(self, i) -> str:
        return next((where for n, where, _rate, _numbers in self._encounters if n == i), "")

    def _rows_encounters(self):
        rows = []
        for i, where, rate, numbers in self._encounters:
            at = self.rom.at(self.game.book["encounters"]["maps"]) + 8 * (i - INSIDE) if i >= INSIDE else None
            fields = {"formations": [Named(self.formation_of(f)[0], self.met(f)) for f in numbers], "chances": [f"{n} of 64" for n in CHANCES], "rate": self._growing(rate) or "by the kind of ground", "where": where}
            rows.append(Row(i, where, body=bytes(numbers) if at is None else bytes(self.rom.b[at:at + 8]), fields=fields,
                            links=[("met", "formations", f) for f in dict.fromkeys(self.formation_of(n)[0] for n in numbers)] + [("map", "map_headers", i - INSIDE)] * (i >= INSIDE)))
        return rows

    def _rows_grounds(self):
        rows, names = [], {0: "the common rows, by field", 1: "the rivers' row", 2: "the sea's row"}
        differ = {k: sum(first <= i < first + 64 for i, *_ in self._encounters) for k, first in OTHER.items()}
        for kind in GROUNDS:
            picture, which = self._ground(kind)
            words = names[which] if which < 3 else f"the common rows; {differ[str(which)]} fields have their own"
            links = [("met", "encounters", RIVERS if which == 1 else SEA)] if which in (1, 2) else [("met", "encounters", i) for i, *_ in self._encounters if which > 2 and OTHER[str(which)] <= i < OTHER[str(which)] + 64]
            rows.append(Row(kind, f"ground {kind}", fields={"picture": picture, "formations": words, "rate": self._rate(kind)}, links=links))
        return rows

    def _acts_name(self, i) -> str:
        spell, act, spells, acts = self.rom.acts(i)
        return ", ".join(dict.fromkeys(self.game.act(s) for s in ((*spells,) if spell else ()) + (tuple(a + 65 for a in acts) if act else ())))

    def _rows_acts(self):
        rows, having = [], self._having()
        for i in range(self.rom.count("acts")):
            spell, act, spells, acts = self.rom.acts(i)
            acts = [a + 65 for a in acts]
            named = lambda numbers: [Named(s, self.game.act(s)) for s in numbers]
            fields = {"spell_chance": f"{spell} of 129" if spell else "never", "spells": named(spells) if spell else "", "act_chance": f"{act} of 129" if act else "never", "acts": named(acts) if act else "", "monsters": [Named(m, self.name("monsters", m)) for m in having[i]]}
            rows.append(Row(i, self._acts_name(i), body=self._body("acts", i), fields=fields, links=[("spell", "spells", s) for s in dict.fromkeys((*spells, *acts))] + [("monster", "monsters", m) for m in having[i]]))
        return rows

    # ------------------------------------------------------------ things
    def cast(self, v):
        """What a piece casts when used in battle: the row of the spells, 0 nothing."""
        return Named(v, self.game.act(v)) if v else ""

    def more(self, _key, _i) -> dict:
        """Fields of a record that only a later edition has."""
        return {}

    def _classes(self, numbers) -> str:
        """Classes in words; who is allowed after the change of class only is named by the higher class."""
        numbers = set(numbers)
        if len(numbers) == 12:
            return "every class"
        return ", ".join(self.name("classes", c) for c in sorted(numbers) if c < 6 or c - 6 not in numbers) or "nobody"

    def _rows_items(self):
        rom, sold, chests, rows = self.rom, defaultdict(list), defaultdict(list), []
        for s in range(self.game.book["shops"]["count"]):
            kind, goods = rom.shop(s)
            for x in goods if kind not in (4, 5) else ():
                sold[x].append(s)
        for number in self._chests():
            kind, value = rom.chest(number)
            if kind == "thing":
                chests[value].append(number)
        for i in range(1, 256):
            kind = next(word for below, word in KINDS if i < below)
            if kind == "none":
                continue
            price = rom.price(i) or 0
            links = [("weapon", "weapons", i - WEAPONS)] if kind == "weapon" else [("armour", "armour", i - ARMOUR)] if kind == "armour" else []
            fields = {"kind": kind, "price": price or "", "sells_for": price // 2 if kind in ("weapon", "armour") and price else "", "sold_in": sold[i], "in_chests": chests[i], "told": self.game.said("items_told", i), **self.more("items", i)}
            rows.append(self._named("items", i, fields=fields, links=links + [("shop", "shops", s) for s in sold[i]] + [("chest", "chests", c) for c in chests[i]]))
        return rows

    def _gear(self, key, first):
        rows = []
        for i in range(self.rom.count(key)):
            raw = {k: v for k, v in self.rom.row(key, i).items() if k not in ("classes", "unused")}
            bits = {"elements": self.bits(raw["elements"], "elements"), "strong_against": self.bits(raw["strong_against"], "kinds"), **{k: f"{raw[k]:02X}" for k in ("picture", "colours") if k in raw}} if key == "weapons" else {"resists": self.bits(raw["resists"], "elements")}
            fields = {**raw, **bits, "casts": self.cast(raw["casts"]), "worn_by": self._classes(self.rom.classes_of(key + "_worn", i)), "price": self.rom.price(first + i), **self.more("items", first + i)}
            rows.append(self._named(key, i, body=self._body(key, i), fields=fields, links=[("thing", "items", first + i)] + [("casts", "spells", raw["casts"])] * bool(raw["casts"])))
        return rows

    def _rows_weapons(self):
        return self._gear("weapons", WEAPONS)

    def _rows_armour(self):
        return self._gear("armour", ARMOUR)

    def _rows_spells(self):
        rows, users, having = [], defaultdict(list), self._having()
        for i in range(self.rom.count("acts")):
            spell, act, spells, acts = self.rom.acts(i)
            for s in dict.fromkeys(((*spells,) if spell else ()) + (tuple(a + 65 for a in acts) if act else ())):
                users[s] += [("monsters", m) for m in having[i]]
        for table in ("weapons", "armour"):
            for i in range(self.rom.count(table)):
                if self.rom.row(table, i)["casts"]:
                    users[self.rom.row(table, i)["casts"]].append((table, i))
        book = tool("ff1_nes").BOOK
        for i in range(1, self.rom.count("spells") + 1):
            raw, learnt = self.rom.row("spells", i - 1), i < 65
            fields = {**raw, "kind": Choice(raw["kind"], {str(int(k, 16)): v for k, v in book["spell_kinds"].items()}), "elements": self.bits(raw["elements"], "elements"), "whom": Choice(raw["whom"], book["whom"]),
                      "power": self.bits(raw["power"], "states") if raw["kind"] in (3, 8, 18) else self.bits(raw["power"], "elements") if raw["kind"] == 10 else raw["power"],
                      "price": self.rom.row("spell_prices", i - 1)["gil"] if learnt else "", "level": f"{(i - 1) % 32 // 4 + 1}, {'white' if i < 33 else 'black'}" if learnt else "",
                      "learnt_by": self._classes(self.rom.classes_of("spells_learnt", i - 1)) if learnt else "", "told": self.game.said("spells_told", i) if learnt else "", "used_by": [self.name(t, n) for t, n in users[i]], **self.more("spells", i)}
            source = self._sources("spells")
            body = b"".join(self._record(s, i - 1) for s, _f in source if i <= self.game.book["tables"][s]["count"])
            rows.append(Row(i, self.game.act(i), body=body, fields=fields, links=[("used by", t, n) for t, n in users[i]]))
        return rows

    # ------------------------------------------------------------ classes
    def _begins(self, c) -> tuple:
        """(what class ``c`` begins with, a second list with other numbers)"""
        return self.rom.row("classes", c), self.rom.row("classes_2", c)

    def _rows_classes(self):
        rows, rom = [], self.rom
        for c in range(12):
            raw, second = self._begins(c) if c < 6 else ({}, {})
            held = {k: [i for i in range(n) if c in rom.classes_of(t, i)] for k, t, n in (("weapons", "weapons_worn", 40), ("armour", "armour_worn", 40), ("spells", "spells_learnt", 64))}
            stats = ("hp", "strength", "agility", "intelligence", "vitality", "luck", "damage", "hit", "evade", "magic_defence", "magic")
            told = self.game.own("classes_told", c) if c < 6 and "classes_told" in self.game.TEXTS else ""
            fields = {**{k: raw.get(k, "") for k in stats}, "second_list": (", ".join(f"{k.replace('_', ' ')} {second[k]}" for k in stats if second[k] != raw[k]) or "the same") if second else "", **{k: len(v) for k, v in held.items()},
                      "told": told if c < 6 else f"from class {c - 6} by the change of class"}
            links = [("weapon", "weapons", i) for i in held["weapons"]] + [("armour", "armour", i) for i in held["armour"]] + [("spell", "spells", i + 1) for i in held["spells"]]
            rows.append(Row(c, self.name("classes", c), body=self._body("classes", c) if raw else b"", fields=fields, links=links))
        return rows

    def _levels(self, c) -> list:
        """[(level, experience in all, bits of what rises, bits of the levels of spells that gain a charge)]"""
        return self.rom.levels(c)

    def _rows_levels(self):
        rows = []
        for c in range(6):
            for k, (level, total, rises, charges) in enumerate(self._levels(c)):
                fields = {"class": Named(c, self.name("classes", c)), "level": level, "experience": total, "rises": self.bits(rises, "rises"), "charges": self.bits(charges, "charges")}
                rows.append(Row(49 * c + k, f"{self.name('classes', c)}, level {level}", body=self._body("levels", 49 * c + k), fields=fields, links=[("class", "classes", c)]))
        return rows

    # ------------------------------------------------------------ places
    def _rows_shops(self):
        doors, rows, book = defaultdict(list), [], self.game.book["shops"]
        for number in self.game.every_map[1:]:
            for t in self.game.objects(number)["triggers"]:
                for s in t.get("shops", ()):
                    if number not in doors[s]:
                        doors[s].append(number)
        for i in range(book["count"]):
            kind, goods = self.rom.shop(i)
            spells = kind in (4, 5)
            price = lambda x: self.rom.row("spell_prices", x - 1)["gil"] if spells else self.rom.price(x)
            named = [Named(x, f"{self.game.act(x) if spells else self.game.item(x)}, {price(x)} gil") for x in goods]
            rows.append(Row(i, ", ".join(dict.fromkeys(self.game.area(n) for n in doors[i])) + f": {book['kinds'][str(kind)]}", fields={"kind": Choice(kind, book["kinds"]), "goods": named, "places": [self.game.map_label(n) for n in doors[i]] or "no map"},
                            links=[("sells", "spells" if spells else "items", x) for x in goods] + [("map", "map_headers", n) for n in doors[i]]))
        return rows

    def _rows_inns(self):
        return [Row(m, f"{self.game.area(m)}, {kind}", fields={"kind": kind, "price": gil, "place": self.game.map_label(m)}, links=[("map", "map_headers", m)]) for m, (kind, gil) in sorted(self.game.fees.items())]

    def _rows_chests(self):
        rows, places, at = [], self._chests(), self.rom.at(self.game.book["chests"]["at"])
        for i in range(self.game.book["chests"]["count"]):
            kind, value = self.rom.chest(i)
            raw, here = self.rom.u(at + 2 * i), places.get(i, ())
            fields = {"holds": Named(raw, self.game.chest(i)), "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in here] or "no map has it"}
            rows.append(Row(i, self.game.chest(i), body=bytes(self.rom.b[at + 2 * i:at + 2 * i + 2]), fields=fields, links=[("thing", "items", value)] * (kind == "thing") + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in here)]))
        return rows

    def _head(self, number) -> dict:
        return dict(zip(("layout", "picture_set", "standing", "rooms"), self.rom.header(number)))

    def _rows_map_headers(self):
        rows, grounds = [], self.rom.at(self.game.book["encounters"]["grounds_of_maps"])
        for number in self.game.every_map:
            found, rate, shape = self.game.objects(number), self.game.rate(number), self.rom.layout(number)
            ways = list(dict.fromkeys(e["map"] for e in found["exits"] if "map" in e))
            chests = sorted({c["number"] for c in found["chests"]})
            fields = {"wide": shape[0] if shape else "no map", "high": shape[1] if shape else "", **self._head(number), "song": self.game.song(number), "rate": self._growing(rate) if number != WORLD else "by the kind of ground",
                      "encounters": INSIDE + number if rate else "", "ground": self.rom.b[grounds + number] if number != WORLD else "by the kind of ground", "ways": [self.game.map_label(n) for n in ways], "chests": chests}
            rows.append(Row(number, self.game.place(number), body=self._body("map_headers", number), fields=fields,
                            links=[("encounters", "encounters", INSIDE + number)] * bool(rate) + [("way", "map_headers", n) for n in ways] + [("chest", "chests", c) for c in chests]))
        return rows


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n`` of a table, for Compare; what is new keeps a number of its own."""
    reader, own = tool("ff1_wsc"), ("WonderSwan Color", n)
    if table == "items":
        return game.there["items"].get(n, (None, own))[1]
    if table == "spells":
        return game.there["spells"][n][1] - 0xB0 if n < 65 else n - 65 + 0x42 if n < 91 else (0x40, 0x41, own)[n - 91]
    if table == "encounters":
        return 64 + game.partners[n - INSIDE] if n - INSIDE in game.partners else n if n <= SEA else own
    if table in ("shops", "chests"):
        return game.rom.pairs(table).get(n, own)
    if table in ("map", "map_headers", "maps"):
        return 256 if n == WORLD else game.partners.get(n, own)
    return n
