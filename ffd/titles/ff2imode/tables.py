"""Data Browser tables of Final Fantasy II for i-mode phones: those of the WonderSwan Color under the same names, with the numbers of this version.

What is laid out in another way has its own code: things, shops, members, chests and maps. What a field means is the note of its table in
FFSentinel's ``ff2_imode.json``, or that of the WonderSwan Color where both programs do the same.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property

from ...services.tables import Row
from ..ff2nes.tables import WEAPONS
from ..ff2wsc.data import NAMED_ACTS, SPELL_NAMES
from ..ff2wsc.tables import Ff2WscTables, of_the_famicom as of_wsc
from ..ffsentinel import tool
from ..rom_common import Named
from ..wsc_common import WORLD

FIRST_BOOK = 152                           # the thing that teaches the first spell
FIRST_SHOP = 0xC0                          # shops are people there, from this kind on
GROUPS = {1: "uses", 2: "weapons", 3: "armour"}
#: ``sort`` of a thing
SORTS = {0: "thing of the story", 3: "thing", 5: "shield", 6: "dagger", 7: "staff", 8: "spear", 9: "sword", 10: "axe", 11: "bow", 12: "for the head", 13: "for the body: clothes", 14: "for the body", 15: "for the arms", 16: "book"}


class Ff2ImodeTables(Ff2WscTables):
    BOOK = "ff2_imode"
    TABLES = {**Ff2WscTables.TABLES, "items": ("Things and books by name", ["kind", "sells_for", "in_battle", "sold_in", "in_chests", "left_by", "told"]), "shops": ("Shops", ["goods", "places"]),
              "map_headers": ("Maps", ["layout", "song", "chance", "encounters", "ground", "way_back", "ways", "chests"])}
    SOURCE = {"monsters": ("monsters",), "formations": ("formations",), "encounters": ("groups",), "weapons": ("weapons",), "armour": ("armour",), "spells": ("spells",), "uses": ("uses",), "acts": ("acts",), "rewards": ("rewards",),
              "shops": ("shops",), "chests": ("chests",), "map_headers": ("maps",), "items": ("things",)}
    #: field here -> fields of the JSON, where the two differ
    NAMES = {"monsters": {"magic_defence": ("magic_count", "magic_chance"), "rows_of_colours": ("colours",)}, "encounters": {"formations": ("formation",)}, "acts": {"acts": ("act",)}, "rewards": {"rewards": ("reward",)},
             "formations": {"no_running": ("no_running",), "sizes": ("sizes",), "monsters": ("monster",), "numbers": ("number",), "other_numbers": ("other",)}, "shops": {"goods": ("ware",)}, "chests": {"places": ("map", "x", "y"), "holds": ("holds",)},
             "map_headers": {"chance": ("battle_chance",), "encounters": ("group",)}, "items": {"kind": ("sort",), "sells_for": ("price",), "told": ("told", "told_long")}}
    MEANING = {**{(table, field): text for (table, field), text in Ff2WscTables.MEANING.items() if table not in ("shops", "chests", "map_headers", "items")},
               ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64, as on the Famicom | HIGH", ("formations", "ready_first"): "chance of 100, less ten, that the monsters begin: here that of the first monster | HIGH", ("monsters", "ready_first"): "chance of 100, less ten, that the monsters begin when this one leads. On the Famicom the same list goes by the number of the formation: a slip | HIGH",
               ("monsters", "strike"): "the show of its blow | HIGH", ("monsters", "strike_colours"): "and the colours of that | HIGH", ("monsters", "picture"): "its picture file | HIGH", ("weapons", "stroke"): "the show as it is swung | HIGH", ("weapons", "strike"): "the show where it lands | HIGH",
               ("weapons", "stroke_colours"): "HIGH", ("weapons", "strike_colours"): "HIGH", ("items", "sells_for"): "gil; a shop asks twice as much | HIGH", ("items", "kind"): "what the program sorts it under | HIGH", ("items", "told"): "what the menu says about it | HIGH",
               ("items", "in_battle"): "its row of the uses | HIGH", ("items", "sold_in"): "shops that have it", ("items", "in_chests"): "numbers of the chests that hold it", ("items", "left_by"): "monsters that may leave it",
               ("shops", "goods"): "four things, each at twice what it brings | HIGH", ("shops", "places"): "maps where a script opens it",
               ("chests", "holds"): "a thing, or a sum out of a short list of the program | HIGH", ("chests", "battle"): "the formation that guards it: the chest's number less 202 | HIGH", ("chests", "places"): "where it stands | HIGH",
               ("map_headers", "song"): "HIGH", ("map_headers", "chance"): "a battle at a step, of 255 | HIGH", ("map_headers", "encounters"): "its row of the encounters | HIGH", ("map_headers", "ground"): "the ground behind a battle | HIGH",
               ("map_headers", "way_back"): "1: the way in is kept, for the spell that leads out | HIGH", ("map_headers", "ways"): "maps one can walk to from here", ("map_headers", "chests"): "numbers of its chests", ("map_headers", "layout"): "151 layouts serve 306 maps: all inns are one | HIGH",
               ("map_headers", "squares"): "set of squares | HIGH", ("map_headers", "outside"): "the square around the layout | HIGH", ("map_headers", "famicom"): "the map of the Famicom that is the same place", ("party", "open_bytes"): "0 in every row"}

    @cached_property
    def _bytes(self):
        """Table of the JSON -> field -> its bytes, by the kinds that the table names itself."""
        out = {}
        for name, table in tool("ff2_imode").BOOK["tables"].items():
            raw = self.game.g.parts("tables")[table["part"]] if self.game else b""
            at, sizes = 0, [1 if kind in (2, 3) else 2 for kind in raw[4:4 + len(table["fields"])]]
            out[name] = {}
            for field, size in zip(table["fields"], sizes):
                out[name][field] = list(range(at, at + size))
                at += size
        return out

    def byte_map(self, key):
        if key not in self.SOURCE:
            return {}
        own, names, out = self._bytes[self.SOURCE[key][0]], self.NAMES.get(key, {}), {}
        for name, parts in names.items():
            out[name] = [b for field, at in own.items() if any(field == p or re.fullmatch(p + r"_\d", field) for p in parts) for b in at]
        taken = {b for at in out.values() for b in at}
        return {**out, **{field: at for field, at in own.items() if field not in out and not taken & set(at)}}

    def _body(self, key, i):
        return self.rom.record(self.SOURCE[key][0], i) if key in self.SOURCE else b""

    def meaning(self, key, name):
        text = self.MEANING.get((key, name), "")
        if not text and key in ("monsters", "formations", "weapons", "armour", "spells", "uses", "acts", "rewards", "encounters", "party"):
            return "as on the WonderSwan Color"
        return " | ".join(part for part in text.split(" | ") if not re.match(r"[0-9A-F]{4}:|[0-9A-F]{6}$", part))

    def name(self, key, i):
        if key == "armour":
            return self.game.item(self._thing["armour"].get(i, 0)) if i else ""
        return super().name(key, i)

    @cached_property
    def _thing(self) -> dict:
        """Table -> row -> the thing that it belongs to."""
        out = {name: {} for name in GROUPS.values()}
        for i in range(1, self.game.g.count("things")):
            r = self.game.g.row("things", i)
            if r["group"] in GROUPS:
                out[GROUPS[r["group"]]][r["row"]] = i
        return out

    def use_of(self, thing):
        """The row of ``uses`` of a thing, or ``None``."""
        row = self.game.g.row("things", thing) if 0 < thing < self.game.g.count("things") else {}
        return row["row"] if row.get("group") == 1 and row["row"] and row["sort"] else None

    # ---------------------------------------------------------- battles
    def _rows_formations(self):
        rows = super()._rows_formations()
        for row in rows:                                    # the program asks the first monster, not the formation
            row.fields["ready_first"] = self.rom.row("ready_first", self.rom.row("formations", row.id)["monster_0"])["chance"]
        return rows

    def _rows_monsters(self):
        rows = super()._rows_monsters()
        for row in rows:
            raw = self.rom.row("monsters", row.id)
            row.fields.update({k: raw[k] for k in ("ready_first", "picture", "strike", "strike_colours")})
        return rows

    # ------------------------------------------------------------ things
    def _rows_items(self):
        g, sold, chests, left, rows = self.game.g, defaultdict(list), defaultdict(list), defaultdict(list), []
        for i in range(self.rom.count("shops")):
            for x, price in self.wares(i):
                sold[x].append((i, price))
        for number in range(self.rom.count("chests")):
            kind, value = self.rom.chest(number)
            if kind != "gil":
                chests[value].append(number)
        for row, monsters in self._having("rewards").items():
            for v in dict.fromkeys(self.rom.row("rewards", row).values()):
                if v < 0xF0:
                    left[v] += monsters
        for i in range(1, g.count("things")):
            raw = g.row("things", i)
            group = GROUPS.get(raw["group"])
            use = self.use_of(i) if group == "uses" else self.rom.row("weapons", raw["row"])["use"] if group == "weapons" else None
            use = None if use == 0xFF else use
            fields = {"kind": SORTS.get(raw["sort"], raw["sort"]), "sells_for": raw["price"] or "", "in_battle": self.use(use) if use is not None else "", "sold_in": [f"shop {s}, {price} gil" for s, price in sold[i]], "in_chests": chests[i],
                      "left_by": [Named(m, self.name("monsters", m)) for m in sorted(left[i])], "told": self.game.said("told", i) if i < SPELL_NAMES else self.game.words(g.said("things", i, "told_long"))}
            links = [("does", "uses", use)] * (use is not None) + ([(group.rstrip("s"), group, raw["row"])] if group in ("weapons", "armour") else [])
            links += [("shop", "shops", s) for s, _price in sold[i]] + [("chest", "chests", c) for c in chests[i]] + [("left by", "monsters", m) for m in sorted(left[i])]
            rows.append(Row(i, self.game.item(i), body=g.record("things", i), fields=fields, links=links))
        return rows

    def _rows_spells(self):
        """As the older versions show them, but for the bytes of the show, which have other numbers here."""
        rows = super()._rows_spells()
        for row in rows:
            for name in ("colours", "look", "picture", "show_1", "show_2", "show_3"):
                del row.fields[name]
            row.fields["show"] = [self.rom.row("spells", row.id)[k] for k in ("show", "show_1", "show_2", "show_3")]
            row.links[:] = [("book", "items", FIRST_BOOK + row.id)] * (row.id < NAMED_ACTS)       # the names of spells are no things here
        return rows

    # ------------------------------------------------------------ people
    def _rows_party(self):
        rows = []
        for i in range(self.rom.count("party")):
            m = self.rom.member(i)
            worn = [v for v in (m["head"], m["body"], m["arms"], m["right"], m["left"], *m["things"]) if 0 < v and v != 0x30]
            fields = {"who": m["who"], "own_name": m["name"], "hp": f"{m['hp']} of {m['most_hp']}", "mp": f"{m['mp']} of {m['most_mp']}", **{k: m[k] for k in ("strength", "agility", "stamina", "intelligence", "spirit", "magic_power")},
                      "equipment": [self.game.item(v) for v in worn], "spells": [f"{self.name('spells', v - 1)}, level {level}" for v, level in m["spells"]], "weapon_levels": [f"{WEAPONS[k]} {level}" for k, level in m["weapons"].items()] or "all 1",
                      "evasion_level": m["evasion"], "magic_defence_level": m["magic_defence"], "left_handed": "yes" if m["left_handed"] else "", "front_row": "yes" if m["front_row"] else "", "open_bytes": [m["spare"]]}
            english = self.game.lender.member(i)["name"] if self.game.official and self.game.lender is not None else ""
            rows.append(Row(i, self.game.marked(m["name"], english), body=b"", fields=fields, links=[("has", "items", v) for v in dict.fromkeys(worn)]))
        return rows

    def _rows_shops(self):
        stands, rows = defaultdict(list), []
        for number in self.game.every_map:
            found = self.game.objects(number)
            for item in (*found["people"], *found["triggers"]):
                for s in item.get("shops", ()):
                    if number not in stands[s]:
                        stands[s].append(number)
        for i in range(self.rom.count("shops")):
            wares, maps = self.wares(i), stands[i]
            rows.append(Row(i, (", ".join(dict.fromkeys(f"{self.game.area(n)}, {self.game.room(n)}".rstrip(", ") for n in maps)) or "nowhere") + f": {self.goods(i)}", body=self._body("shops", i), fields={"goods": [Named(x, f"{self.game.item(x)}, {price} gil") for x, price in wares],
                            "places": [self.game.map_label(n) for n in maps] or "nothing opens it"}, links=[("map", "map_headers", n) for n in maps] + [("sells", "items", x) for x, _price in wares]))
        return rows

    def goods(self, i):
        return ", ".join(self.game.item(x) for x, _price in self.wares(i))

    # ------------------------------------------------------------ places
    def _rows_chests(self):
        rows = []
        for i, (m, x, y, _thing, _gil) in enumerate(self.rom.held):
            kind, value = self.rom.chest(i)
            fight = self.game.g.guard(i)
            what = self.game.item(value) if kind != "gil" else f"{value if value is not None else 'a sum of'} gil"
            rows.append(Row(i, what, body=self._body("chests", i), fields={"holds": Named(value, what) if kind != "gil" else what, "battle": Named(fight, self.name("formations", fight)) if fight is not None else "", "places": [f"{self.game.map_label(m)} at {x},{y}"]},
                            links=[("thing", "items", value)] * (kind != "gil") + [("battle", "formations", fight)] * (fight is not None) + [("map", "map_headers", m)]))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number in self.game.every_map:
            raw, (chance, row, ground), found = self.game.g.row("maps", number), self.game.fights(number), self.game.objects(number)
            ways, chests = list(dict.fromkeys(e["map"] for e in found["exits"])), [c["number"] for c in found["chests"]]
            there = self.game.famicom.get(number)
            fields = {"layout": raw["layout"], "squares": raw["squares"], "outside": raw["outside"], "song": raw["song"], "chance": chance if number != WORLD else "by the way of travelling", "encounters": row if chance and number != WORLD else "", "ground": ground, "way_back": raw["way_back"],
                      "ways": [self.game.map_label(n) for n in ways], "chests": chests, "famicom": there if there is not None else ""}
            rows.append(Row(number, self.game.place(number), body=self._body("map_headers", number), fields=fields,
                            links=[("encounters", "encounters", row)] * bool(chance and number != WORLD) + [("way", "map_headers", n) for n in ways] + [("chest", "chests", c) for c in chests]))
        return rows


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n`` of a table, for Compare."""
    if table in ("map", "map_headers", "maps"):
        return 256 if n == WORLD else game.partners.get(n, ("WonderSwan Color", game.there(n)))
    if table in ("shops", "chests"):                     # the older games let towns with the same wares share a shop; the first here has its number
        there = game.partners_there[f"{table}_from_wsc"]
        return ("i-mode", n) if there.index(there[n]) != n else there[n] + (FIRST_SHOP if table == "shops" else 0)
    if table == "items" and n >= SPELL_NAMES:
        return "i-mode", n
    return of_wsc(game, table, n)
