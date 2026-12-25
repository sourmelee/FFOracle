"""Data Browser tables of Final Fantasy II for the WonderSwan Color, from FFSentinel's ``ff2_wsc.json``.

This version took over the tables of the Famicom, so what reads them there reads them here: only what is laid out in another way, or new,
has its own code. What a field means and where the program reads it is the note of its table in the JSON.
"""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from typing import Dict

from ...services.tables import Row
from ..ff2nes import tables as nes
from ..ff2nes.data import SERVICE, SERVICES
from ..ff2nes.tables import KINDS, WEAPONS, Ff2Tables
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Choice
from ..wsc_common import CHANCES, WORLD, WscTables
from .data import MONSTERS, NAMED_ACTS, SPELL_NAMES

ARMOUR, BARE_HAND = 0x6F, 0x30             # number of armour 0, which is none; an empty hand
KEEPERS = {0: "spells", 1: "weapons", 2: "armour", 3: "things"}


class Ff2WscTables(WscTables, Ff2Tables):
    BOOK = "ff2_wsc"
    SPELLS, NAMED_SPELLS = 79, 70           # rows of the spells; those that have a name: spells and acts of monsters
    TABLES = {**{k: v for k, v in nes.TABLES.items() if k != "map_headers"}, "map_headers": ("Maps", ["song", "chance", "encounters", "ground", "ways", "chests"])}
    SOURCE = {"monsters": ("monsters", "ranks"), "formations": ("formations", "ready_first"), "encounters": ("groups",), "weapons": ("weapons",), "armour": ("armour",), "spells": ("spells",), "uses": ("uses",),
              "acts": ("acts",), "rewards": ("rewards",), "shops": ("shops",), "chests": ("chests",)}
    OWN_BYTES = {
        "monsters": {"magic_defence": [17, 18]}, "encounters": nes.OWN_BYTES["encounters"], "acts": nes.OWN_BYTES["acts"], "rewards": nes.OWN_BYTES["rewards"],
        "formations": {"no_running": [0], "sizes": [1, 2], "monsters": [3, 6, 9, 12], "numbers": [4, 7, 10, 13], "other_numbers": [5, 8, 11, 14], "ready_first": [15]},
        "shops": {"goods": list(range(8)), "open_byte": [8], "keeper": [9]}, "chests": {"holds": [0, 1, 2, 3]},
        "party": {"who": [0], "left_handed": [0], "front_row": [0], "own_name": [2, 3, 4, 5, 6, 7], "hp": [8, 9, 10, 11], "mp": [12, 13, 14, 15], "strength": [16], "agility": [17], "stamina": [18], "intelligence": [19], "spirit": [20],
                  "magic_power": [21], "equipment": list(range(22, 29)), "spells": [*range(29, 45), *range(62, 94)], "weapon_levels": list(range(46, 62)), "evasion_level": [94, 95], "magic_defence_level": [96], "open_bytes": [1, 45]}}
    HIDDEN = frozenset(("formations", "encounters", "acts", "rewards", "shops", "chests"))
    NAMED = {"monsters": ("names", MONSTERS), "items": ("names", 0), "weapons": ("names", 0x30), "armour": ("names", ARMOUR)}
    MEANING = {
        **{(table, field): text.split(" | 0")[0] for (table, field), text in nes.MEANING.items() if table != "map_headers"},     # without the places in the Famicom's program
        ("monsters", "hp"): "hit points | HIGH", ("monsters", "mp"): "magic points | HIGH", ("monsters", "size"): "of its picture | HIGH", ("monsters", "rows_of_colours"): "of its picture | HIGH",
        ("formations", "no_running"): "bit 0 of the first byte | HIGH | E000:A1E4", ("formations", "sizes"): "a half byte for each kind | HIGH", ("formations", "numbers"): "fewest and most of each kind | HIGH | E000:A1E4",
        ("formations", "other_numbers"): "the same for the other line-up (bit 7 of a formation's number) | HIGH", ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64, as on the Famicom | HIGH that the rows are equal",
        ("encounters", "chances"): "as on the Famicom", ("items", "sells_for"): "gil; the same words as on the Famicom, where things below 16 cannot be sold | HIGH | 3D2C4A", ("items", "told"): "what the menu says about it | HIGH", ("items", "in_battle"): "its row of what things do, numbered as on the Famicom | HIGH", ("spells", "told"): "what the menu says about it | HIGH",
        ("shops", "goods"): "four wares and their prices | HIGH | 3D2A11", ("shops", "keeper"): "what the shop deals in | MEDIUM", ("shops", "places"): "maps where the one who serves stands; it keeps its number of the Famicom",
        ("shops", "open_byte"): "open", ("party", "open_bytes"): "bytes 1 and 45, open",
        ("chests", "holds"): "gil, a thing, or a thing that is guarded | HIGH | D000:82D6", ("chests", "battle"): "the formation that guards the thing: the chest's number less 224 | HIGH on the Famicom", ("chests", "places"): "maps where it stands",
        ("map_headers", "song"): "HIGH", ("map_headers", "chance"): "a battle at a step when the number drawn from 0 to 255 is below | HIGH | 3B000A", ("map_headers", "encounters"): "its row of the encounters | HIGH | B000:0452",
        ("map_headers", "ground"): "the ground behind a battle | HIGH", ("map_headers", "ways"): "maps one can walk to from here", ("map_headers", "chests"): "numbers of its chests", ("map_headers", "layers"): "its three layers: below, above, and what the squares do | HIGH",
        ("map_headers", "tiles"): "numbers of its pictures of tiles, none left out | HIGH", ("map_headers", "colours"): "numbers of its rows of colours | HIGH", ("map_headers", "famicom"): "the map of the Famicom that is the same place, by chests, people and ways",
        ("map_headers", "kind"): "0 the world and places outside, 1 inside | MEDIUM"}

    def __init__(self, game=None):
        super().__init__(game)
        nes_book = tool("ff2_nes").BOOK
        self.book = {**nes_book, "whom": {**nes_book["whom"], "7": "one of the own side"}}       # things may be pointed at one here

    @cached_property
    def words(self):
        return tool("ff2_nes").BOOK["bits"]

    def meaning(self, key, name):
        return super().meaning(key, name) or ("as they stand when the member begins or joins | HIGH | 3D25A0" if key == "party" and name in self.OWN_BYTES["party"] else "")

    # ------------------------------------------------------------ names
    def pair(self, key, i):
        if key == "spells" and i < 70:
            n = SPELL_NAMES + i if i < NAMED_ACTS else 384 + i - NAMED_ACTS
            return self.game.own("names", n), self.game.lent("names", n)
        return super().pair(key, i) if key in self.NAMED and not (key == "armour" and i == 0) else ("", "")

    def name(self, key, i):
        if key == "spells":
            return self.game.marked(*self.pair(key, i)) if i < self.NAMED_SPELLS else self._new_spells.get(i, f"new {i + 1}")
        return super().name(key, i)

    @cached_property
    def _new_spells(self) -> Dict[int, str]:
        """Rows of the spells behind the Famicom's 70 have no name: what uses them says what they are."""
        out = {}
        for thing in range(0x10, self.LAST_BOOK):
            row = self.use_of(thing) if not 0x30 <= thing <= 0x6F else self.rom.row("weapons", thing - 0x30)["use"]
            if row not in (None, 0xFF) and self.rom.row("uses", row)["spell"] > self.NAMED_SPELLS:
                out[self.rom.row("uses", row)["spell"] - 1] = f"what {self.game.item(thing)} does"
        return out

    def _named(self, key, i, **more):
        return Row(i, self.name(key, i), **more)

    # ---------------------------------------------------------- battles
    def _line_up(self, i, other=False):
        return ", ".join(f"{self.name('monsters', m)} x{lo}" + (f" to {hi}" if hi != lo else "") for m, lo, hi in self.rom.formation(i, other)) if i < self.rom.count("formations") else ""

    def _reward(self, v):
        return f"{self.rom.row('gil', v & 15)['gil']} gil" if v >= 0xF0 else self.game.item(v) if v else "nothing"

    def _acts_of(self, i):
        row = self.rom.row("monsters", i)["acts"]
        return None if row == 0xFF else row

    def _having(self, field):
        out = defaultdict(list)
        for i in range(self.rom.count("monsters")):
            row = self._acts_of(i) if field == "acts" else self.rom.row("monsters", i)[field]
            if row is not None:
                out[row].append(i)
        return out

    def _rows_monsters(self):
        rows = []
        for i in range(self.rom.count("monsters")):
            m, acts = self.rom.row("monsters", i), self._acts_of(i)
            fields = {"hp": m["hp"], "mp": m["mp"], "attack": m["attack"], "hits": m["hits"], "accuracy": m["accuracy"], "touch": self.touch(m["touch"]), "defence": m["defence"], "magic_defence": f"{m['magic_count']} times, {m['magic_chance']} of 100",
                      "evade_count": m["evade_count"], "evade_chance": m["evade_chance"], "kinds": self.bits(m["kinds"], "kinds"), **{k: self.bits(m[k], "elements") for k in ("weak", "resists", "absorbs")}, "fear": m["fear"],
                      "acts": Named(acts, ", ".join(dict.fromkeys(self.act(a).partition(", level")[0] for a, _c in self.acts(acts)))) if acts is not None else "attack only", "rank": self.rom.row("ranks", i)["rank"],
                      "rewards": Named(m["rewards"], ", ".join(dict.fromkeys(map(self._reward, self.rom.row("rewards", m["rewards"]).values())))), "size": m["size"], "rows_of_colours": m["rows_of_colours"]}
            rows.append(self._named("monsters", i, body=self._body("monsters", i), fields=fields, links=[("acts", "acts", acts)] * (acts is not None) + [("leaves", "rewards", m["rewards"])]))
        return rows

    def _rows_formations(self):
        rows = []
        for i in range(self.rom.count("formations")):
            raw, first, other = self.rom.row("formations", i), self.rom.formation(i), self.rom.formation(i, True)
            kinds = list(dict.fromkeys(m for m, _lo, _hi in (*first, *other)))
            sizes = [size >> shift & 15 for size in (raw["sizes_0"], raw["sizes_1"]) for shift in (4, 0)]
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in first], "other_numbers": self._line_up(i, True),
                      "no_running": "yes" if raw["no_running"] else "", "ready_first": self.rom.row("ready_first", i)["chance"], "sizes": [size for k, size in enumerate(sizes) if raw[f"monster_{k}"] != 0xFF]}
            rows.append(Row(i, self._line_up(i), body=self._body("formations", i), fields=fields, links=[("monster", "monsters", m) for m in kinds]))
        return rows

    def _rows_encounters(self):
        rows, users, maps = [], defaultdict(list), defaultdict(list)
        for number in self.game.every_map[1:]:
            chance, row, _ground = self.game.fights(number)
            if chance:
                users[row].append(self.game.area(number))
                maps[row].append(number)
        for i in range(self.rom.count("world_zones")):
            later, y, x = i >> 6, i >> 3 & 7, i & 7
            users[self.rom.row("world_zones", i)["group"]].append(f"world {32 * x},{32 * y}" + (" later" if later else ""))
        for i in range(self.rom.count("groups")):
            numbers, where = list(self.rom.row("groups", i).values()), list(dict.fromkeys(users.get(i, ())))
            fields = {"formations": [Named(self.formation_of(f, i)[0], self.met(f, i)) for f in numbers], "chances": [f"{n} of 64" for n in CHANCES], "where": where or "nothing names it"}
            rows.append(Row(i, ", ".join(where[:3]) + (f" and {len(where) - 3} more" if len(where) > 3 else ""), body=self._body("encounters", i), fields=fields,
                            links=[("met", "formations", f) for f in dict.fromkeys(self.formation_of(n, i)[0] for n in numbers)] + [("map", "map_headers", n) for n in maps[i]]))
        return rows

    # ------------------------------------------------------------ things
    def wares(self, i):
        return self.rom.shop(i)[1]

    def _rows_items(self):
        rom, sold, chests, left, rows = self.rom, defaultdict(list), defaultdict(list), defaultdict(list), []
        for i in range(rom.count("shops")):
            for x, price in self.wares(i):
                sold[x].append((i, price))
        for number in self._chests():
            kind, value = rom.chest(number)
            if kind != "gil":
                chests[value].append(number)
        for row, monsters in self._having("rewards").items():
            for v in dict.fromkeys(rom.row("rewards", row).values()):
                if v < 0xF0:
                    left[v] += monsters
        who = {shop: number for number, shop in self.game.SHOPS.items()}
        for i in range(1, 256):
            use = self.use_of(i) if not 0x30 <= i <= 0x6F else rom.row("weapons", i - 0x30)["use"]
            use = None if use == 0xFF else use
            fields = {"kind": next(word for below, word in KINDS if i < below), "sells_for": rom.sale(i) if 0x10 <= i < 0xC0 and i not in (0x2F, 0x30) else "", "in_battle": self.use(use) if use is not None else "", "sold_in": [f"shop {s}, {price} gil" for s, price in sold[i]], "in_chests": chests[i],
                      "left_by": [Named(m, self.name("monsters", m)) for m in sorted(left[i])], "told": self.game.said("told", i)}
            links = [("does", "uses", use)] * (use is not None)
            links += [("weapon", "weapons", i - 0x30)] if 0x30 <= i <= 0x6F else [("armour", "armour", i - ARMOUR)] if 0x70 <= i <= 0x97 else [("spell", "spells", i - 0xC0)] if 0xC0 <= i <= 0xE7 else []
            links += [("shop", "shops", who[s]) for s, _price in sold[i]] + [("chest", "chests", c) for c in chests[i]] + [("left by", "monsters", m) for m in sorted(left[i])]
            rows.append(self._named("items", i, fields=fields, links=links))
        return rows

    def _rows_spells(self):
        rows = super()._rows_spells()
        for row in rows:
            row.fields["picture"] = f"{self.rom.row('spells', row.id)['picture']:02X}"
            if row.id < NAMED_ACTS:
                row.fields["told"] = self.game.said("told", SPELL_NAMES + row.id)
        return rows

    # ------------------------------------------------------------ people
    def _rows_party(self):
        rows, table = [], self.game.book["tables"]["party"]
        for i in range(table["count"]):
            m, at = self.rom.member(i), int(table["at"], 16) + table["size"] * i
            worn = [v for v in (m["head"], m["body"], m["arms"], m["right"], m["left"], *m["things"]) if v and v != BARE_HAND]
            fields = {"who": m["who"], "own_name": m["name"], "hp": f"{m['hp']} of {m['most_hp']}", "mp": f"{m['mp']} of {m['most_mp']}", **{k: m[k] for k in ("strength", "agility", "stamina", "intelligence", "spirit", "magic_power")},
                      "equipment": [self.game.item(v) for v in worn], "spells": [f"{self.game.item(SPELL_NAMES - 1 + v)}, level {level}" for v, level in m["spells"]], "weapon_levels": [f"{WEAPONS[k]} {level}" for k, level in m["weapons"].items()] or "all 1",
                      "evasion_level": m["evasion"], "magic_defence_level": m["magic_defence"], "left_handed": "yes" if m["left_handed"] else "", "front_row": "yes" if m["front_row"] else "",
                      "open_bytes": [self.rom.b[at + 1], self.rom.b[at + 45]]}
            lender = self.game.lender
            english = "" if lender is None else lender.member(i)["name"] if self.game.official else lender.other.party(i)["name"] if i < 9 and lender.other is not None else ""
            rows.append(Row(i, self.game.marked(m["name"], english), body=bytes(self.rom.b[at:at + table["size"]]), fields=fields, links=[("has", "items", v) for v in dict.fromkeys(worn)]))
        return rows

    def _rows_shops(self):
        stands, rows = defaultdict(list), []
        for number in self.game.every_map:
            for p in self.game.objects(number)["people"]:
                if p["serves"] and number not in stands[p["serves"]]:
                    stands[p["serves"]].append(number)
        for who in sorted((*self.game.SHOPS, *SERVICES)):
            i, maps = self.game.SHOPS.get(who), stands[who]
            places, links = [self.game.map_label(n) for n in maps] or "no map", [("map", "map_headers", n) for n in maps]
            if who in SERVICES:
                rows.append(Row(who, SERVICE[who], fields={"goods": "", "places": places}, links=links))
                continue
            wares = self.wares(i)
            rows.append(Row(who, f"shop {i}: {self.goods(i)}", body=self._body("shops", i), fields={"goods": [Named(x, f"{self.game.item(x)}, {price} gil") for x, price in wares], **self._keeper(i), "places": places},
                            links=links + [("sells", "items", x) for x, _price in wares]))
        return rows

    def _keeper(self, i) -> dict:
        return {"keeper": Choice(self.rom.shop(i)[0], {str(k): v for k, v in KEEPERS.items()}), "open_byte": self.rom.row("shops", i)["unknown_8"]}

    # ------------------------------------------------------------ places
    def _rows_chests(self):
        rows, places = [], self._chests()
        for i in range(256):
            kind, value = self.rom.chest(i)
            here = places.get(i, ())
            if not value and not here:
                continue
            fight = i & 31 if kind == "guarded" else None
            fields = {"holds": f"{value} gil" if kind == "gil" else Named(value, self.game.item(value)), "battle": Named(fight, self.name("formations", fight)) if fight is not None else "",
                      "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in here] or "no square is this chest"}
            rows.append(Row(i, f"{value} gil" if kind == "gil" else self.game.item(value), body=self._body("chests", i), fields=fields, links=[("thing", "items", value)] * (kind != "gil") + [("battle", "formations", fight)] * (fight is not None)
                            + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in here)]))
        return rows

    def _head(self, head) -> dict:
        return {"kind": head["kind"], "layers": [head[k] for k in ("lower", "upper", "does")], "tiles": [t for t in head["tiles"] if t != 0xFFFF], "colours": [c for c in head["colours"] if c != 0xFFFF]}

    def _rows_map_headers(self):
        rows = []
        for number in self.game.every_map:
            head, (chance, row, ground), found = self.rom.header(number), self.game.fights(number), self.game.objects(number)
            ways, chests = list(dict.fromkeys(e["map"] for e in found["exits"])), sorted({c["number"] for c in found["chests"]})
            there = self.game.famicom.get(number)
            fields = {"song": head["song"], "chance": chance if number != WORLD else "by the way of travelling", "encounters": row if chance and number != WORLD else "", "ground": ground, "ways": [self.game.map_label(n) for n in ways], "chests": chests, **self._head(head), "famicom": there if there is not None else ""}
            rows.append(Row(number, self.game.place(number), fields=fields, links=[("encounters", "encounters", row)] * bool(chance and number != WORLD) + [("way", "map_headers", n) for n in ways] + [("chest", "chests", c) for c in chests]))
        return rows


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n`` of a table, for Compare; what is new keeps a number of its own."""
    if table in ("map", "map_headers", "maps"):
        return 256 if n == WORLD else game.partners.get(n, ("WonderSwan Color", n))
    new = {"spells": 70, "uses": 135, "party": 9}.get(table)
    return ("WonderSwan Color", n) if new is not None and n >= new else n
