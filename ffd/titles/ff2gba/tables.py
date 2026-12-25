"""Data Browser tables of Final Fantasy II for Game Boy Advance, from FFSentinel's ``ff2_gba.json``: those of the PlayStation with the same
numbers, what is new behind them, and what the program keeps in another way."""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property

from ...services.tables import Row
from ..ff2nes.tables import WEAPONS
from ..ff2psx.tables import Ff2PsxTables
from ..ff2wsc.data import SPELL_NAMES
from ..ff2wsc.tables import ARMOUR, BARE_HAND, Ff2WscTables, of_the_famicom as of_wsc
from ..rom_common import Named
from ..schema_tables import Choice

KEEPERS = {0: "armour", 1: "weapons", 2: "things", 3: "magic"}
FIRST_WEAPON, LAST_BOOK = 0x30, 0xC0        # three new weapons and the bracers stand behind the books
MEMBERS = 11                               # rows of the party that the program takes: 9 members, Leon of the first battle, Scott
FIRST_GUARDED = 224                        # chests from here on bring a battle, whose formation is counted from here too
OLD_FORMATIONS = 128                       # of those from here on none has a second line-up


def kind_of(i: int, last_book: int = LAST_BOOK) -> str:
    """What thing ``i`` is, by its number."""
    return next(word for below, word in ((0x10, "thing of the story"), (0x2F, "thing"), (0x30, "place"), (0x31, "bare hand"), (0x3A, "shield"), (0x70, "weapon"), (0x98, "armour"), (last_book, "book"), (0x100, "thing of the story")) if i < below)


class Ff2GbaTables(Ff2PsxTables):
    BOOK, SPELLS = "ff2_gba", 80
    NAMED = {"monsters": ("monsters", 0), "items": ("things", 0), "weapons": ("things", 0), "armour": ("things", 0)}
    TABLES = {**Ff2PsxTables.TABLES, "items": ("Things and books by name", Ff2PsxTables.TABLES["items"][1]), "monsters": ("Monsters", [*Ff2PsxTables.TABLES["monsters"][1], "ready_first"]),
              "formations": ("Formations", [c for c in Ff2PsxTables.TABLES["formations"][1] if c != "ready_first"])}
    SOURCE = {**Ff2PsxTables.SOURCE, "monsters": ("monsters", "ranks", "ready_first"), "formations": ("formations",)}
    OWN_BYTES = {
        **Ff2WscTables.OWN_BYTES,
        "monsters": {"magic_defence": [15, 16], "rank": [28], "ready_first": [29]},
        "formations": {"no_running": [0], "sizes": [1, 2], "monsters": [4, 8, 12, 16], "numbers": [5, 9, 13, 17], "other_numbers": [6, 10, 14, 18], "open_bytes": [3, 7, 11, 15, 19]},
        "shops": {"keeper": [0], "goods": list(range(2, 10)), "number": [10], "open_bytes": [1, 11]}, "chests": {"holds": [0, 1, 2, 3]},
        "party": {"who": [0], "left_handed": [0], "front_row": [0], "own_name": list(range(2, 18)), "hp": [18, 19, 20, 21], "mp": [22, 23, 24, 25], "strength": [26], "agility": [27], "stamina": [28], "intelligence": [29], "spirit": [30],
                  "magic_power": [31], "equipment": list(range(35, 42)), "spells": [*range(58, 74), *range(90, 122)], "weapon_levels": list(range(74, 90)), "evasion_level": [122, 123], "magic_defence_level": [124, 125],
                  "open_bytes": [1, 32, 33, 34, *range(42, 58), 126, 127]}}
    MEANING = {**{at: text for at, text in Ff2PsxTables.MEANING.items() if at not in (("monsters", "open_byte"), ("weapons", "unknown_9"), ("map_headers", "file"), ("map_headers", "colours"))},
               ("monsters", "ready_first"): "where it is the first in the line: the monsters are ready first when this less 10 is above a number from 0 to 99 and the first member's agility is not above another | HIGH | 809FD54",
               ("formations", "sizes"): "a half byte for each kind | HIGH", ("formations", "open_bytes"): "0 in every formation", ("shops", "keeper"): "what the shop deals in | HIGH: so it is for 39 of 42", ("shops", "number"): "how many wares | HIGH",
               ("shops", "open_bytes"): "0 in every shop", ("shops", "places"): "maps where the one who opens it stands: his number less 192 is the shop | HIGH", ("items", "in_battle"): "its row of what things do | HIGH",
               ("items", "sells_for"): "gil; things below 16 cannot be sold | HIGH | EDFBFE", ("items", "told"): "what the menu says about it | HIGH", ("items", "kind"): "by its number | HIGH",
               ("party", "open_bytes"): "bytes 1, 32 to 34, 42 to 57, 126 and 127, open: 0 for all but Scott", ("party", "own_name"): "letters of the program's own set | HIGH",
               ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64; from row 116 on the number of a formation without a second line-up | HIGH | 80CD874, 80968C4",
               ("map_headers", "song"): "its entry in the cartridge's list of songs | HIGH", ("map_headers", "kind"): "0 the world and places outside, 1 inside | MEDIUM",
               ("map_headers", "layers"): "its three layers: below, above, and what the squares do; + 8000: the layer of an older map | HIGH", ("map_headers", "tiles"): "numbers of its pictures of 64 tiles | HIGH",
               ("map_headers", "colours"): "numbers of its rows of colours | HIGH", ("map_headers", "chance"): "a battle at a step when the number drawn from 0 to 255 is below | HIGH", ("map_headers", "encounters"): "its row of the encounters | HIGH",
               ("chests", "battle"): "the formation that guards the thing: script 118 | HIGH, for the five of Soul of Rebirth MEDIUM"}
    MEANING.update({(table, name): "0 in every row" for table, names in {"monsters": ("open_2", "open_23", "open_24", "open_26"), "weapons": ("open_9", "open_10", "open_11"), "armour": ("open_6", "open_7"), "uses": ("open_6", "open_7")}.items() for name in names})

    def meaning(self, key, name):
        text = Ff2WscTables.meaning(self, key, name)
        return text.replace(" | 3D25A0", " | 25CD50")

    def _record(self, source, i):
        return bytes(self.rom.member_bytes(i) if source == "party" else self.rom.record(source, i))

    # ------------------------------------------------------------ names
    def thing_of(self, table, i):
        """The thing that weapon or armour ``i`` is: the new ones stand behind the books."""
        new = self.game.book["tables"][table].get("new", {})
        return new[str(i)] if i and str(i) in new else (FIRST_WEAPON if table == "weapons" else ARMOUR) + i

    @cached_property
    def new_things(self):
        """{table: {thing: number of the weapon or armour}} of those behind the books."""
        return {table: {thing: int(i) for i, thing in self.game.book["tables"][table]["new"].items() if thing} for table in ("weapons", "armour")}

    def pair(self, key, i):
        if key in ("weapons", "armour"):
            return (self.game.item(self.thing_of(key, i)) if i or key == "weapons" else "", "")
        if key == "spells":
            named = self.game.book["texts"]["spells"]["count"]
            return (self.game.own("spells", i) if i < named else self.game.own("acts", i - named) if i < named + 30 else "", "")
        return super().pair(key, i)

    def formation_of(self, number, row=None):
        """Soul of Rebirth takes the whole number; a script names no second line-up, so from 128 on it is one of the new formations."""
        whole = row >= self.game.book["tables"]["groups"]["rebirth_from"] if row is not None else number >= OLD_FORMATIONS
        return (number, False) if whole else super().formation_of(number)

    # ------------------------------------------------------------ things
    def use_of(self, thing):
        """The row of ``uses`` of a thing or book, or ``None``. The new weapons follow behind the books."""
        if thing in self.new_things["weapons"]:
            return self.rom.row("weapons", self.new_things["weapons"][thing])["use"]
        return Ff2PsxTables.use_of(thing) if thing < self.LAST_BOOK else None

    def _rows_monsters(self):
        rows = super()._rows_monsters()
        for row in rows:
            row.fields["ready_first"] = self.rom.row("ready_first", row.id)["chance"]
        return rows

    def _ready(self, _i):
        return {}                                          # goes by the monster here

    def _rows_formations(self):
        rows = super()._rows_formations()
        for row in rows:
            raw = self.rom.row("formations", row.id)
            sizes = [size for byte in (raw["sizes_0"], raw["sizes_1"]) for size in (byte >> 4, byte & 15)]
            row.fields["sizes"] = [size for k, size in enumerate(sizes) if raw[f"monster_{k}"] != 0xFF]
        return rows

    def _rows_acts(self):
        return Ff2WscTables._rows_acts(self)                # with the row of chances, which is here as on the older versions

    def _rows_items(self):
        rom, sold, chests, left, rows = self.rom, defaultdict(list), defaultdict(list), defaultdict(list), []
        for i in range(rom.count("shops")):
            for x, price in self.wares(i):
                sold[x].append((i, price))
        for number in self._chests():
            for value in self.in_chest(number):
                chests[value].append(number)
        for row, monsters in self._having("rewards").items():
            for v in dict.fromkeys(rom.row("rewards", row).values()):
                if v < 0xF0:
                    left[v] += monsters
        who = {shop: number for number, shop in self.game.SHOPS.items()}
        for i in range(1, self.game.book["texts"]["things"]["count"]):
            weapon = i - FIRST_WEAPON if 0x30 <= i <= 0x6F else self.new_things["weapons"].get(i)
            armour = i - ARMOUR if 0x70 <= i <= 0x97 else self.new_things["armour"].get(i)
            kind = "weapon" if i in self.new_things["weapons"] else "armour" if i in self.new_things["armour"] else kind_of(i, self.LAST_BOOK)
            use = rom.row("weapons", weapon)["use"] if weapon is not None else self.use_of(i)
            use = None if use == 0xFF else use
            fields = {"kind": kind, "sells_for": rom.sale(i) or "", "in_battle": self.use(use) if use is not None else "", "sold_in": [f"shop {s}, {price} gil" for s, price in sold[i]], "in_chests": chests[i],
                      "left_by": [Named(m, self.name("monsters", m)) for m in sorted(left[i])], "told": self.game.own("told", i)}
            links = [("does", "uses", use)] * (use is not None) + [("weapon", "weapons", weapon)] * (weapon is not None) + [("armour", "armour", armour)] * (armour is not None)
            links += [("shop", "shops", who[s]) for s, _price in sold[i]] + [("chest", "chests", c) for c in chests[i]] + [("left by", "monsters", m) for m in sorted(left[i])]
            rows.append(self._named("items", i, fields=fields, links=links))
        return rows

    def _gear(self, key, rows):
        """Links of weapons and armour to the things that they are."""
        for row in rows:
            row.links = [("thing", "items", self.thing_of(key, row.id)) if table == "items" else (label, table, n) for label, table, n in row.links]
        return rows

    def _rows_weapons(self):
        return self._gear("weapons", super()._rows_weapons())

    def _rows_armour(self):
        return self._gear("armour", super()._rows_armour())

    def _rows_spells(self):
        rows = super()._rows_spells()
        for row in rows:
            row.links = [link for link in row.links if link[1] != "items"]           # spells have no number among the things here
            if row.id < self.game.book["texts"]["spells"]["count"]:
                row.fields["told"] = self.game.own("told", self.game.book["texts"]["things"]["count"] + row.id)
        return rows

    # ------------------------------------------------------------ people
    def _rows_party(self):
        rows = []
        for i in range(MEMBERS):
            m, body = self.rom.member(i), self._record("party", i)
            worn = [v for v in (m["head"], m["body"], m["arms"], m["right"], m["left"], *m["things"]) if v and v != BARE_HAND]
            fields = {"who": m["who"], "hp": f"{m['hp']} of {m['most_hp']}", "mp": f"{m['mp']} of {m['most_mp']}", **{k: m[k] for k in ("strength", "agility", "stamina", "intelligence", "spirit", "magic_power")},
                      "equipment": [self.game.item(v) for v in worn], "spells": [f"{self.game.own('spells', v - 1)}, level {level}" for v, level in m["spells"]], "weapon_levels": [f"{WEAPONS[k]} {level}" for k, level in m["weapons"].items()] or "all 1",
                      "evasion_level": m["evasion"], "magic_defence_level": m["magic_defence"], "left_handed": "yes" if m["left_handed"] else "", "front_row": "yes" if m["front_row"] else "", "open_bytes": [body[k] for k in self.OWN_BYTES["party"]["open_bytes"]]}
            rows.append(Row(i, m["name"], body=body, fields=fields, links=[("has", "items", v) for v in dict.fromkeys(worn)]))
        return rows

    def _keeper(self, i):
        raw = self.rom.row("shops", i)
        return {"keeper": Choice(raw["keeper"], {str(k): v for k, v in KEEPERS.items()}), "number": raw["number"], "open_bytes": [raw["open_1"], raw["open_11"]]}

    # ------------------------------------------------------------ places
    def in_chest(self, number) -> list:
        kind, value = self.rom.chest(number)
        return [value] if kind != "gil" else []

    def guard_of(self, number) -> int:
        """The formation that guards a chest."""
        return number - FIRST_GUARDED if number < 256 else self.game.book["tables"]["chests"]["guards"][str(number)]

    def _rows_chests(self):
        rows, places = [], self._chests()
        for i in range(self.rom.count("chests")):
            (kind, value), here = self.rom.chest(i), places.get(i, ())
            if not value and not here:
                continue
            fight = self.guard_of(i) if kind == "guarded" else None
            fields = {"holds": f"{value} gil" if kind == "gil" else Named(value, self.game.item(value)), "battle": Named(fight, self.name("formations", fight)) if fight is not None else "",
                      "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in here] or "no square is this chest"}
            rows.append(Row(i, f"{value} gil" if kind == "gil" else self.game.item(value), body=self._body("chests", i), fields=fields, links=[("thing", "items", value)] * (kind != "gil") + [("battle", "formations", fight)] * (fight is not None)
                            + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in here)]))
        return rows

    def _head(self, head):
        return {"kind": head["kind"], "layers": [f"{head[k] & 0x3FFF}{' of an older map' if head[k] & 0x8000 else ''}" for k in ("lower", "upper", "does")], "tiles": [t for t in head["pictures"] if t != 0xFFFF], "colours": [c for c in head["colours"] if c != 0xFFFF]}


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n``, by way of the PlayStation's, for Compare."""
    new = {"items": LAST_BOOK, "monsters": 128, "formations": OLD_FORMATIONS, "encounters": 116, "weapons": 64, "armour": 41, "acts": 59, "rewards": 60, "chests": 256, "spells": 79, "uses": 138, "party": 10, "shops": 0x100}.get(table)
    return ("Advance", n) if new is not None and n >= new else of_wsc(game, table, n)
