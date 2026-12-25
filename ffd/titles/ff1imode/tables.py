"""Data Browser tables of Final Fantasy for i-mode phones: those of the WonderSwan Color under the same names, with the numbers of this version.

What is laid out in another way has its own code: things, encounters, shops, inns, chests and maps. What a field means is the note of its
table in FFSentinel's ``ff1_imode.json``, or that of the WonderSwan Color where both programs do the same.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property

from ...services.tables import Row
from ..ff1wsc import tables as wsc
from ..ff1wsc.tables import RIVERS, SEA, SOUTH, Ff1WscTables
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Choice
from ..wsc_common import SIZE, WORLD

WEAPONS, ARMOUR, STORY = 8, 49, 90         # number of the first weapon, the first piece of armour, the first thing of the story
#: what ``kind`` of a thing says
KINDS = ("sword", "katana", "dagger", "nunchaku", "axe", "hammer", "staff", "clothes", "armour", "bracelet", "shield", "helmet", "gloves")
SIGNS = "剣刀短棍斧槌杖服鎧腕盾兜篭"          # the first version writes the kind before the name, as one of these


class Ff1ImodeTables(Ff1WscTables):
    BOOK = "ff1_imode"
    TABLES = {**{k: v for k, v in Ff1WscTables.TABLES.items() if k != "grounds"},
              "classes": (Ff1WscTables.TABLES["classes"][0], [c for c in Ff1WscTables.TABLES["classes"][1] if c not in ("second_list", "damage", "magic")]), "encounters": ("Encounters", ["formations", "where"]), "weapons": ("Weapons", ["damage", "hit", "critical_in_fact", "elements", "strong_against", "casts", "worn_by"]), "items": ("Things by name", ["kind", "price", "sold_in", "in_chests", "told"]),
              "map_headers": ("Maps", ["wide", "high", "song", "encounters", "ground", "ways"])}
    SOURCE = {"monsters": ("monsters",), "formations": ("formations", ("formations", 128)), "weapons": ("weapons",), "armour": ("armour",), "spells": ("spells",), "acts": ("acts",), "levels": ("growth",), "items": ("things",),
              "encounters": ("groups",), "inns": ("inns",)}
    OWN_BYTES = {"formations": Ff1WscTables.OWN_BYTES["formations"], "encounters": {"formations": list(range(8))}, "acts": {"spell_chance": [0], "act_chance": [1], "spells": list(range(2, 11)), "acts": list(range(11, 16))},
                 "map_headers": {"picture_set": [0], "colours": [1, 2], "ground": [3], "encounters": [4]}, "weapons": {"picture": [0], "colours": [1], "worn_by": [2, 3], "damage": [4], "hit": [5], "casts": [6], "elements": [7], "strong_against": [8]},
                 "armour": {"worn_by": [0, 1], "absorb": [2], "weight": [3], "casts": [4], "resists": [5]}}
    NAMED = {"monsters": ("monsters", 0), "items": ("items", 0), "weapons": ("items", WEAPONS), "armour": ("items", ARMOUR)}
    MEANING = {**{(table, field): text for (table, field), text in Ff1WscTables.MEANING.items() if table not in ("grounds", "classes", "inns", "chests", "map_headers", "encounters", "items")},
               ("encounters", "formations"): "each of the eight is as likely as the others here | HIGH | class a of the program", ("encounters", "chances"): "of each of the eight | HIGH",
               ("encounters", "where"): "a field of the world (32 by 32 squares), rivers, the sea, or maps whose head names the row | HIGH",
               ("encounters", "rate"): "a counter begins at -2 to -5; each step a battle comes when a number of 0 to 99 is below it, else it grows by one, to 15 at most | HIGH | class a of the program",
               ("weapons", "critical_in_fact"): "the weapon's number, 1 to 40, as in every version before; the list has no other value any more | HIGH | class a of the program", ("items", "kind"): "what the program shows a sign for | HIGH", ("items", "price"): "gil | HIGH", ("items", "sold_in"): "shops that have it", ("items", "in_chests"): "numbers of the chests that hold it", ("items", "told"): "what the menu says about it | HIGH",
               ("classes", "hp"): "with which it begins | HIGH | the program has these as constants", ("classes", "told"): "what is said when a party is made | HIGH", ("classes", "weapons"): "that it may use | HIGH", ("classes", "armour"): "that it may wear | HIGH",
               ("classes", "spells"): "that it may learn | HIGH", ("inns", "price"): "gil a night, or for a life | HIGH", ("inns", "kind"): "HIGH", ("inns", "place"): "its map",
               ("chests", "holds"): "a thing or gil, from lists in the program | HIGH", ("chests", "places"): "where it stands | HIGH",
               ("map_headers", "song"): "played by the script that runs when the map opens | HIGH", ("map_headers", "encounters"): "its row; none: no battles | HIGH", ("map_headers", "ground"): "the picture behind a battle | HIGH",
               ("map_headers", "picture_set"): "which of ten sets of squares | HIGH", ("map_headers", "colours"): "table of colours of the set, and of the insides of rooms | HIGH", ("map_headers", "wide"): "squares across | HIGH", ("map_headers", "high"): "squares down | HIGH",
               ("map_headers", "ways"): "maps one can walk to from here", ("map_headers", "chests"): "numbers of its chests", ("map_headers", "there"): "the same map on the WonderSwan Color, where the rooms of towns are maps of their own"}

    def _record(self, source, i):
        return self.rom.record(source, i) if i < self.rom.count(source) else b""

    def _body(self, key, i):
        if key == "map_headers":
            return bytes(self.game.g.map(i).head)
        if key == "formations":
            return b"".join(self._record("formations", n) for n in (i, i + 128))
        return self._record(self.SOURCE[key][0], i) if key in self.SOURCE else b""

    def byte_map(self, key):
        """Field -> its bytes, counted behind the texts with which a record begins."""
        if key in self.OWN_BYTES or key not in self.SOURCE:
            return dict(self.OWN_BYTES.get(key, {}))
        out, at = {}, 0
        for name, kind in tool(self.BOOK).BOOK["tables"][self.SOURCE[key][0]]["fields"]:
            if kind != "text":
                out.setdefault({"acts_row": "acts", "classes": "learnt_by"}.get(name, name), []).extend(range(at, at + SIZE[kind]))
                at += SIZE[kind]
        return out

    def meaning(self, key, name):
        text = self.MEANING.get((key, name)) or Ff1WscTables.MEANING.get((key, name))
        if text:                                            # without the places in the other program
            return " | ".join(part for part in text.split(" | ") if not wsc_place(part))
        if key == "classes":
            return "with which it begins | HIGH"
        if key in ("formations", "monsters", "weapons", "armour", "spells", "acts", "levels"):
            return "as on the WonderSwan Color, whose numbers this version has"
        return ""

    def name(self, key, i):
        return self.game.said("classes", i) if key == "classes" else super().name(key, i)

    # ---------------------------------------------------------- battles
    def _fixed(self):
        return []

    @staticmethod
    def formation_of(number, _row=None):
        """The last two second line-ups were moved down to the end of the list."""
        moved = {int(k): v for k, v in tool("ff1_imode").BOOK["wsc"]["formations"].items()}
        number = moved.get(number, number)
        return number & 0x7F, bool(number & 0x80)

    def _line_ups(self, i):
        return i, self._second(i)

    @staticmethod
    def _second(i):
        """The row of the second line-up of formation ``i``."""
        back = {v: int(k) for k, v in tool("ff1_imode").BOOK["wsc"]["formations"].items()}
        return back.get(i + 128, i + 128)

    def _line_up(self, i, other=False):
        return ", ".join(f"{self.name('monsters', m)} x{lo}" + (f" to {hi}" if hi != lo else "") for m, lo, hi in self._of(self._second(i) if other else i)) if i in self.FORMATIONS else ""

    @cached_property
    def _met(self):
        out = defaultdict(list)
        for i, where, numbers in self._groups():
            for f in dict.fromkeys(self.formation_of(v)[0] for v in numbers):
                out[f].append(("encounters", i, where))
        for number in self.game.every_map:
            for start in self.game.events._of(number):
                for _op, _text, links in self.game.events.lines(start):
                    for kind, f in links:
                        if kind == "formations" and ("map_headers", number) not in [x[:2] for x in out[f]]:
                            out[f].append(("map_headers", number, f"script of map {self.game.map_label(number)}"))
        return out

    def _groups(self) -> list:
        """[(row, where, eight formations)]"""
        maps = defaultdict(list)
        for number in self.game.every_map[1:]:
            row = self.game.row_of(number)
            if row is not None:
                maps[row].append(number)
        where = {**{i: f"World from {32 * (i & 7)},{32 * (i >> 3)}" for i in range(64)}, RIVERS: "rivers", SOUTH: "rivers of the south on the Famicom", SEA: "the sea"}
        return [(i, where.get(i) or ", ".join(self.game.map_label(n) for n in maps[i]) or "nothing names it", list(self.rom.row("groups", i).values())) for i in range(self.rom.count("groups"))]

    def _place(self, i):
        return next((where for n, where, _numbers in self._groups() if n == i), "")

    def _rows_encounters(self):
        rows = []
        for i, where, numbers in self._groups():
            maps = [n for n in self.game.every_map[1:] if self.game.row_of(n) == i]
            fields = {"formations": [Named(self.formation_of(f)[0], self.met(f)) for f in numbers], "chances": ["1 of 8"] * 8, "rate": "a counter, the same everywhere", "where": where}
            rows.append(Row(i, where, body=self._body("encounters", i), fields=fields, links=[("met", "formations", f) for f in dict.fromkeys(self.formation_of(n)[0] for n in numbers)] + [("map", "map_headers", n) for n in maps]))
        return rows

    def _rows_formations(self):
        rows = []
        for i in self.FORMATIONS:
            raw, second, kinds, where = self.rom.row("formations", i), self.rom.row("formations", self._second(i)), self._kinds(i), self._met[i]
            body = self._record("formations", i) + self._record("formations", self._second(i))
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in self._of(i)], "other_numbers": self._line_up(i, True), "surprise": raw["surprise"],
                      "no_running": "yes" if raw["no_running"] & 1 else "", "field": Choice(raw["field"], {str(k): v for k, v in wsc.FIELDS.items()}), "other_flags": [second["field"], second["no_running"], second["surprise"]],
                      "met_in": [words for _t, _n, words in where] or "nothing names it"}
            rows.append(Row(i, self._line_up(i) or self._line_up(i, True), body=body, fields=fields, links=[("monster", "monsters", m) for m in kinds] + [("met", t, n) for t, n, _w in where]))
        return rows

    # ------------------------------------------------------------ things
    def _rows_weapons(self):
        rows = self._gear("weapons", WEAPONS)
        for row in rows:                                    # the value of the older lists is gone, their mistake is the rule
            row.fields["critical_in_fact"] = row.id + 1
        return rows

    def _rows_armour(self):
        return self._gear("armour", ARMOUR)

    def _rows_items(self):
        rom, game, sold, chests, rows = self.rom, self.game, defaultdict(list), defaultdict(list), []
        for s in range(rom.count("shops")):
            kind, goods = rom.shop(s)
            for x in goods if kind not in (4, 5) else ():
                sold[x].append(s)
        for number in range(len(rom.held)):
            kind, value = rom.chest(number)
            if kind == "thing":
                chests[value].append(number)
        for i in range(1, rom.count("things")):
            raw = game.g.row("things", i)
            if not game.own("items", i):
                continue
            link = [("weapon", "weapons", i - WEAPONS)] if WEAPONS <= i < WEAPONS + 40 else [("armour", "armour", i - ARMOUR)] if ARMOUR <= i < ARMOUR + 40 else []
            kind = "thing of the story" if i >= STORY else "thing" if not link else KINDS[raw["kind"]] if raw.get("kind", 255) < len(KINDS) else KINDS[SIGNS.index(raw["name"][0])] if raw["name"][0] in SIGNS else link[0][0]
            fields = {"kind": kind, "price": raw["price"] or "", "sold_in": sold[i], "in_chests": chests[i], "told": game.said("items_told", i)}
            rows.append(self._named("items", i, body=self._body("items", i), fields=fields, links=link + [("shop", "shops", s) for s in sold[i]] + [("chest", "chests", c) for c in chests[i]]))
        return rows

    def _begins(self, c):
        return self.rom.row("classes", c), {}

    def _rows_classes(self):
        rows = super()._rows_classes()
        for row in rows:
            for name in ("second_list", "damage", "magic"):  # the damage of a bare hand is worked out here
                del row.fields[name]
        return rows

    # ------------------------------------------------------------ places
    def _rows_shops(self):
        doors, rows, book = defaultdict(list), [], self.game.book["shops"]
        for number in self.game.every_map:
            for t in self.game.objects(number)["triggers"]:
                for s in t.get("shops", ()):
                    if number not in doors[s]:
                        doors[s].append(number)
        for i in range(book["count"]):
            kind, goods = self.rom.shop(i)
            spells = kind in (4, 5)
            price = lambda x: self.rom.row("spell_prices", x - 1)["gil"] if spells else self.rom.price(x)
            named = [Named(x, f"{self.game.act(x) if spells else self.game.item(x)}, {price(x)} gil") for x in goods]
            rows.append(Row(i, (", ".join(dict.fromkeys(self.game.area(n) for n in doors[i])) or "nowhere") + f": {book['kinds'][str(kind)]}", fields={"kind": Choice(kind, book["kinds"]), "goods": named, "places": [self.game.map_label(n) for n in doors[i]] or "nothing opens it"},
                            links=[("sells", "spells" if spells else "items", x) for x in goods] + [("map", "map_headers", n) for n in doors[i]]))
        return rows

    def _rows_inns(self):
        rows = []
        for m, found in sorted(self.game.fees.items()):
            for k, (kind, gil) in enumerate(sorted(found, reverse=True)):
                rows.append(Row(10 * m + k, f"{self.game.area(m)}, {kind}", fields={"kind": kind, "price": gil, "place": self.game.map_label(m)}, links=[("map", "map_headers", m)]))
        return rows

    def _rows_chests(self):
        rows = []
        for i, (m, x, y, _thing, _gil) in enumerate(self.rom.held):
            kind, value = self.rom.chest(i)
            rows.append(Row(i, self.game.chest(i), fields={"holds": Named(value, self.game.item(value)) if kind == "thing" else f"{value} gil", "places": [f"{self.game.map_label(m)} at {x},{y}"]},
                            links=[("thing", "items", value)] * (kind == "thing") + [("map", "map_headers", m)]))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number in self.game.every_map:
            M, found, row = self.game.g.map(number), self.game.objects(number), self.game.row_of(number)
            ways, chests = list(dict.fromkeys(e["map"] for e in found["exits"])), [c["number"] for c in found["chests"]]
            fields = {"wide": len(M.squares[0]), "high": len(M.squares), "picture_set": M.head[0], "colours": list(M.head[1:3]), "song": self.game.song(number) if number != WORLD else "", "encounters": row if row is not None else "", "ground": M.head[3] if number != WORLD else "by the square",
                      "ways": [self.game.map_label(n) for n in ways], "chests": chests, "there": self.game.partners_there["maps"][number]}
            rows.append(Row(number, self.game.place(number), body=self._body("map_headers", number), fields=fields,
                            links=[("encounters", "encounters", row)] * (row is not None) + [("way", "map_headers", n) for n in ways] + [("chest", "chests", c) for c in chests]))
        return rows


#: town -> the rooms of its inn and its church on the WonderSwan Color, which are maps there
INNS_THERE = {7: (8, 16), 8: (18, 22), 9: (72, 76), 34: (48, 54), 38: (59, 65), 65: (99, 105), 66: (107,)}


def wsc_place(part: str) -> bool:
    """Whether a part of a note is a place in the program of the WonderSwan Color."""
    return bool(re.fullmatch(r"[0-9A-F]{4}:[0-9A-F]{4}(, [0-9A-F]{4})*|[0-9A-F]{6}|[0-9A-F]{4}:[0-9A-F]{4}.*", part))


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n`` of a table, for Compare: by way of the WonderSwan Color."""
    there, own = game.partners_there, ("i-mode", n)
    if table in ("monsters", "formations", "acts", "weapons", "armour", "classes", "levels"):
        return n
    if table == "items":
        w = game.g.thing_wsc(n)
        return next((m for _list, m in [game.there["items"].get(w, (None, None))] if m), ("WonderSwan Color", w) if w else own)
    if table == "encounters":
        maps = [m for m in game.every_map[1:] if game.row_of(m) == n]
        return n if n <= SEA else 64 + game.partners[maps[0]] if maps and maps[0] in game.partners else own
    if table in ("map", "map_headers", "maps"):
        return 256 if n == WORLD else game.partners.get(n, ("WonderSwan Color", there["maps"][n]))
    if table == "inns":
        rooms = INNS_THERE.get(n // 10, ())
        return wsc.of_the_famicom(game, table, rooms[n % 10]) if n % 10 < len(rooms) else own
    return wsc.of_the_famicom(game, table, n)

