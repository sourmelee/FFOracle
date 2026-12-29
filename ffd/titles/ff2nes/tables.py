"""Data Browser tables of Final Fantasy II for the Famicom, from FFSentinel's ``ff2_nes.json``.

A table here is a table of the schema with names put to its numbers, or several of them joined (a monster with its rank
and rewards, a formation with who is ready first). What a field means and where the program reads it is the note of its
table in the schema.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Bits, Choice
from .data import CHANCES, SERVICE, SERVICES, SHOPS, Ff2Game

#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["hp", "mp", "attack", "hits", "accuracy", "defence", "magic_defence", "weak", "resists", "acts", "rank", "rewards"]),
    "formations": ("Formations", ["monsters", "numbers", "other_numbers", "no_running", "ready_first"]),
    "encounters": ("Encounters", ["formations", "where"]),
    "items": ("Things, books and words by name", ["kind", "sells_for", "in_battle", "sold_in", "in_chests", "left_by"]),
    "weapons": ("Weapons and shields", ["kind", "power", "chance", "evade", "magic_penalty", "elements", "strong_against", "touch", "use"]),
    "armour": ("Armour", ["defence", "weight", "magic_penalty", "magic_defence", "resists", "raises"]),
    "spells": ("Spells and what is done in battle", ["kind", "chance", "power", "elements", "states"]),
    "uses": ("What things and monsters do", ["spell", "level", "chance", "whom", "used_up", "users"]),
    "acts": ("Acts of monsters", ["acts", "monsters"]),
    "rewards": ("What monsters leave", ["rewards", "monsters"]),
    "party": ("Who begins and who joins", ["hp", "mp", "strength", "agility", "stamina", "intelligence", "spirit", "magic_power", "equipment", "spells", "weapon_levels"]),
    "shops": ("Shops and services", ["goods", "places"]),
    "chests": ("Chests", ["holds", "battle", "places"]),
    "map_headers": ("Map headers", ["x", "y", "song", "chance", "encounters", "ground", "sealed", "people_set", "way_out"]),
}
#: browser table -> tables of the schema whose rows it joins; a record's bytes are theirs, one behind the other
SOURCE = {"monsters": ("monsters", "ranks", "rewards_of"), "formations": ("formations", "ready_first"), "encounters": ("groups",), "items": (), "weapons": ("weapons",), "armour": ("armour",),
          "spells": ("spells",), "uses": ("uses",), "acts": ("acts",), "rewards": ("rewards",), "party": (), "shops": (), "chests": ("chest_things",), "map_headers": ()}
#: fields whose bytes the schema gives under another name, or not at all
OWN_BYTES = {
    "monsters": {"hits": [3], "accuracy": [3], "attack": [4], "touch": [4], "evade_count": [5], "evade_chance": [5], "defence": [6], "magic_count": [6], "magic_defence": [6, 7], "magic_chance": [7],
                 "kinds": [7], "resists": [8], "weak": [8], "fear": [9], "absorbs": [9], "rank": [10], "rewards": [11]},
    "formations": {"no_running": [0], "tiles": [0], "sizes": [1, 2], "colours": [3, 4], "monsters": [5], "numbers": [6], "other_numbers": [7], "ready_first": [8]},
    "encounters": {"formations": list(range(8))}, "acts": {"acts": list(range(8))}, "rewards": {"rewards": list(range(8))}, "chests": {"holds": [0]},
    "shops": {"goods": list(range(8))},
    "party": {"who": [0], "left_handed": [0], "states": [1], "own_name": [2, 3, 4, 5, 6, 7], "hp": [8, 9, 10, 11], "mp": [12, 13, 14, 15], "strength": [16], "agility": [17], "stamina": [18],
              "intelligence": [19], "spirit": [20], "magic_power": [21], "hits": [22], "accuracy": [23], "attack": [24], "equipment": list(range(25, 32)), "as_worked": list(range(32, 38)),
              "for_the_menu": list(range(38, 48)), "spells": [*range(48, 64), *range(80, 112)], "weapon_levels": list(range(64, 80)), "evasion_level": [112, 113], "magic_defence_level": [114, 115],
              "byte_74": [116], "front_row": [117], "of_the_game": list(range(118, 128))},
    "map_headers": {"people_set": [0], "ground_colours": [1, 2, 3], "people_colours": [4, 5], "way_out": [6], "squares": list(range(7, 16)), "song": [15]},
}
#: table -> fields of the schema that OWN_BYTES takes the place of
HIDDEN = {"monsters", "formations", "encounters", "acts", "rewards", "chests"}
#: what the schema has no words for: (table, field) -> meaning
MEANING = {
    ("monsters", "hp"): "one of the 32 words at 0C:8CC3 | HIGH | 0C:996E", ("monsters", "mp"): "one of the same 32 words | HIGH | 0C:9990",
    ("monsters", "hits"): "how many times it strikes | HIGH | 0C:9953", ("monsters", "accuracy"): "chance of 100 of each strike | HIGH", ("monsters", "attack"): "each blow is drawn from this to twice this | HIGH | 0C:AF85",
    ("monsters", "touch"): "what its attack leaves behind | HIGH | 0C:B10C", ("monsters", "magic_defence"): "how often it blocks a spell, and the chance of 100 | HIGH",
    ("monsters", "evade_count"): "how often it evades | HIGH", ("monsters", "evade_chance"): "chance of 100 of each | HIGH",
    ("monsters", "fear"): "the higher, the sooner it runs | HIGH | 0C:A35E", ("monsters", "absorbs"): "elements that heal it | HIGH | 0C:B4CC",
    ("monsters", "acts"): "its row of the acts; none: it only attacks | HIGH | 0C:A437", ("monsters", "rank"): "1 to 7; the mean of those met goes into what the members learn | HIGH | 05:A48D",
    ("monsters", "rewards"): "its row of what monsters leave | HIGH | 05:A9D6",
    ("formations", "numbers"): "fewest and most of each kind | HIGH | 0B:9898", ("formations", "other_numbers"): "the same for the other line-up, which stands in reverse order (bit 7 of a formation's number) | HIGH | 0B:98C2",
    ("formations", "no_running"): "bit 3 of the first byte | HIGH", ("formations", "ready_first"): "the monsters are ready first when this is above a number from 0 to 99 and the first member's agility is not above another | HIGH | 0B:983D",
    ("formations", "tiles"): "which of the eight sets of tiles | HIGH | 0F:FB62", ("formations", "sizes"): "size of the picture of each kind, 0 to 15 | HIGH | 0B:98D7", ("formations", "colours"): "its two rows of colours | HIGH",
    ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64 | HIGH | 0F:C5C8", ("encounters", "where"): "maps and fields of the world that name this row; a field is 32 by 32 squares",
    ("items", "kind"): "by its number, as the list of names is laid out | HIGH", ("items", "sells_for"): "gil; things below 16 cannot be sold | HIGH | 0E:8FCE",
    ("items", "in_battle"): "its row of what things do: number less 14, books less 119 | HIGH | 0C:A141",
    ("items", "sold_in"): "shops that have it among their wares, with the price there", ("items", "in_chests"): "numbers of the chests that hold it",
    ("items", "left_by"): "monsters with it in their row of rewards", ("encounters", "chances"): "of each of the eight | HIGH | 0F:C5C8",
    ("acts", "monsters"): "monsters with this row", ("rewards", "monsters"): "monsters with this row",
    ("weapons", "use"): "what using it in battle does | HIGH | 0C:A16C",
    ("uses", "users"): "the things that do this when used, and the monsters that have it among their acts",
    ("acts", "acts"): "eight acts, drawn with 19, 20, 20, 10, 10, 10, 5 and 6 chances of 100 | HIGH | 0C:A718", ("rewards", "rewards"): "eight rewards, drawn with the same chances as acts | HIGH | 05:AA4F",
    ("shops", "goods"): "four wares and their prices | HIGH | 0E:8EEF", ("shops", "places"): "maps where this person stands",
    ("chests", "holds"): "a thing, or gil by the chest's own number (208 to 223) | HIGH | 0F:EF56, 0F:EFAD", ("chests", "battle"): "chests 224 to 255 bring a battle after the thing | HIGH | 0F:EF64", ("chests", "places"): "maps where a square is this chest",
    ("party", "of_the_game"): "ten bytes that are the game's, not the member's; only those who begin have them | HIGH that they are read, some of their meaning open", ("party", "byte_74"): "open",
    ("party", "for_the_menu"): "ten bytes the menu shows, as last worked | HIGH", ("party", "as_worked"): "the six numbers with what armour adds, as last worked | HIGH",
    ("map_headers", "people_set"): "which set of people; bit 7 makes its chests hold gil: set on the twelve maps with chests 208 to 220 and no other | HIGH | 0F:EF4C", ("map_headers", "way_out"): "where on the world the squares that lead out put the party | HIGH | 0F:CB0D",
    ("map_headers", "squares"): "numbers of its chests, doors and ways, in the order they are met | HIGH | 00:9F24", ("map_headers", "song"): "HIGH | 0F:D0C9",
    ("map_headers", "chance"): "a battle at a step in so many of 256 cases | HIGH | 0F:D12A", ("map_headers", "encounters"): "its row of the encounters | HIGH | 0F:CF79", ("map_headers", "ground"): "the ground behind a battle | HIGH | 00:9400",
    ("map_headers", "sealed"): "Dezone and Teleport are refused here: bit 7 of the ground's byte | HIGH | 0F:D134", ("map_headers", "x"): "where the party stands on entering, across | HIGH | 0F:CAD8",
    ("map_headers", "y"): "the same, down | HIGH | 0F:CAD8", ("map_headers", "ground_colours"): "three rows of colours | HIGH | 00:9CF7", ("map_headers", "people_colours"): "two rows of colours | HIGH | 00:9D1E",
    ("map_headers", "layout"): "the number of its layout | HIGH | 0F:D346"}
ACTS = (19, 20, 20, 10, 10, 10, 5, 6)       # chances of 100 of the eight places of a row of acts or rewards (0C:A718, 05:AA4F)
WEAPONS = {0: "bare hand", 1: "shield", 2: "knife", 3: "staff", 4: "spear", 5: "sword", 6: "axe", 7: "bow"}
KINDS = ((0x01, "none"), (0x10, "thing of the story"), (0x2F, "thing"), (0x30, "place"), (0x31, "bare hand"), (0x3A, "shield"), (0x70, "weapon"), (0x98, "armour"), (0xC0, "book"), (0xE8, "spell"),
         (0xEB, "word of the menu"), (0xF1, "person"), (0x100, "word to learn"))
TOUCH = ("states", "passing states", "HP drawn", "MP drawn", "20 a hit more", "30 to 60 a hit, given as HP")
#: kinds of spell whose byte ``states`` is a set of states, or of passing states
STATES, PASSING, HEALING = (3, 16), (4,), 23


class Ff2Tables(DataContext):
    ENGINE_NOTE = ""
    SPELLS = 70                            # rows of the table of spells
    SPLITS = 61                            # the row that is all FF: the monster splits
    LAST_BOOK = 0xC0                       # the first thing behind the books

    def __init__(self, game: Ff2Game = None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index = game, game and game.rom, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}
        self.book = tool("ff2_nes").BOOK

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
        if key == "party" and name in OWN_BYTES["party"]:
            return "as they stand when the member begins or joins | HIGH | 00:9C51, 00:9C0C"
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        """Field -> its bytes in the joined record."""
        if key not in self._maps:
            out, start = dict(OWN_BYTES.get(key, {})), 0
            for source in SOURCE.get(key, ()):
                table = self.book["tables"][source]
                for at, f in enumerate(table["fields"]):
                    if key not in HIDDEN or f[0] in ("acts", "hp", "mp") and key == "monsters":
                        out.setdefault(f[0], []).append(start + at)
                start += table["size"]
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
        return Bits(value, [n or f"bit {i}" for i, n in enumerate(self.book["bits"][names])])

    def touch(self, value) -> Named:
        """What a blow leaves behind (0C:B10C): bit 0 or 1 says what the other bits are, else each bit is a thing of its own."""
        if value & 1:
            return Named(value, str(self.bits(value & 0xFE, "states")).partition("(")[2].rstrip(")"))
        if value & 2:
            return Named(value, str(self.bits(value & 0xFC, "passing")).partition("(")[2].rstrip(")"))
        return Named(value, ", ".join(TOUCH[b] for b in range(2, 6) if value >> b & 1))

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
        name = {"monsters": ("monsters", i), "spells": ("attacks", i), "items": ("names", i), "weapons": ("names", 0x30 + i), "armour": ("names", 0x6F + i)}.get(key)
        return self.game.pair(*name) if name and not (key == "armour" and i == 0) else ("", "")

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        if key == "formations":
            return self._line_up(i)
        if key in ("monsters", "spells", "items", "weapons", "armour"):
            own, english = self.pair(key, i)
            return f"{own} ({english})" if english and english != own else own
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def _named(self, key, i, **more) -> Row:
        own, english = self.pair(key, i)
        return Row(i, english or own, jp=own if english else "", **more)

    # ---------------------------------------------------------- battles
    def _line_up(self, i, other=False) -> str:
        return ", ".join(f"{self.name('monsters', m)} x{lo}" + (f" to {hi}" if hi != lo else "") for m, lo, hi in self.rom.formation(i, other)) if i < 128 else ""

    def met(self, number) -> str:
        """The line-up of a formation as a number with bit 7 names it."""
        return self._line_up(number & 0x7F, bool(number & 0x80))

    def act(self, act) -> str:
        """What act ``act`` of a monster is: 0 its attack, n the row n - 1 of ``uses``."""
        if not act:
            return "attack"
        row = self.rom.row("uses", act - 1)
        return f"{self.name('spells', row['spell'] - 1)}, level {row['level']}, on {self.book['whom'].get(str(row['whom']), row['whom'])}"

    def acts(self, i) -> list:
        """[(act, chance of 100)] of a row, equal acts added up."""
        found = Counter()
        for act, chance in zip(self.rom.row("acts", i).values(), ACTS):
            found[act] += chance
        return sorted(found.items(), key=lambda pair: -pair[1])

    def _rows_monsters(self):
        rows = []
        for i in range(self.rom.count("monsters")):
            m = self.rom.monster(i)
            fields = {"hp": m["hp"], "mp": m["mp"], "attack": m["attack"], "hits": m["hits"], "accuracy": m["accuracy"], "touch": self.touch(m["touch"]), "defence": m["defence"],
                      "magic_defence": f"{m['magic_count']} times, {m['magic_chance']} of 100", "evade_count": m["evade_count"], "evade_chance": m["evade_chance"], "kinds": self.bits(m["kinds"], "kinds"),
                      "weak": self.bits(m["weak"], "elements"), "resists": self.bits(m["resists"], "elements"), "absorbs": self.bits(m["absorbs"], "elements"), "fear": m["fear"],
                      "acts": Named(m["acts"], ", ".join(dict.fromkeys(self.act(a).partition(",")[0] for a, _c in self.acts(m["acts"])))) if m["acts"] is not None else "attack only", "rank": m["rank"],
                      "rewards": Named(m["rewards"], ", ".join(dict.fromkeys(self._reward(v) for v in self.rom.row("rewards", m["rewards"]).values())))}
            links = [("acts", "acts", m["acts"])] * (m["acts"] is not None) + [("leaves", "rewards", m["rewards"])]
            rows.append(self._named("monsters", i, body=self._body("monsters", i), fields=fields, links=links))
        return rows

    def _rows_formations(self):
        rows = []
        for i in range(self.rom.count("formations")):
            raw, first, other = self.rom.row("formations", i), self.rom.formation(i), self.rom.formation(i, True)
            count = lambda found: [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in found]
            kinds = list(dict.fromkeys(m for m, _lo, _hi in (*first, *other)))
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": count(first), "other_numbers": self._line_up(i, True), "no_running": "yes" if raw["flags"] & 8 else "",
                      "ready_first": self.rom.row("ready_first", i)["chance"], "tiles": raw["flags"] & 7, "sizes": [size for who, size, _row in self.game.battle.kinds(i) if who != 0xFF], "colours": [raw["colours_0"], raw["colours_1"]]}
            rows.append(Row(i, self._line_up(i), body=self._body("formations", i), fields=fields, links=[("monster", "monsters", m) for m in kinds]))
        return rows

    def _rows_encounters(self):
        users = defaultdict(list)
        for number in range(256):
            chance, row, _ground = self.game.fights(number)
            if chance:
                users[row].append(self.game.area(number) or f"map {number}")
        for i in range(self.rom.count("world_zones")):
            later, y, x = i >> 6, i >> 3 & 7, i & 7
            users[self.rom.row("world_zones", i)["group"]].append(f"world {32 * x},{32 * y}" + (" later" if later else ""))
        rows = []
        for i in range(self.rom.count("groups")):
            numbers, where = list(self.rom.row("groups", i).values()), list(dict.fromkeys(users.get(i, ())))
            fields = {"formations": [Named(f & 0x7F, self.met(f)) for f in numbers], "chances": [f"{n} of 64" for n in CHANCES], "where": where or "nothing names it"}
            rows.append(Row(i, ", ".join(where[:3]) + (f" and {len(where) - 3} more" if len(where) > 3 else ""), body=self._body("encounters", i), fields=fields,
                            links=[("met", "formations", f) for f in dict.fromkeys(n & 0x7F for n in numbers)]))
        return rows

    def _having(self, field) -> Dict[int, list]:
        out = defaultdict(list)
        for i in range(self.rom.count("monsters")):
            row = self.rom.monster(i)[field]
            if row is not None:
                out[row].append(i)
        return out

    def _rows_acts(self):
        rows, having = [], self._having("acts")
        for i in range(self.rom.count("acts")):
            if i == 27:                                 # belongs to no monster: the chances that a passing state ends (0C:AE54)
                names = self.book["bits"]["passing"]
                values = list(self.rom.row("acts", i).values())
                rows.append(Row(i, "chances of 100 that a passing state ends", body=self._body("acts", i), fields={"acts": [f"{n or 'bit 0'}: {v}" for n, v in zip(names, values)], "monsters": "none"}))
                continue
            raw = list(self.rom.row("acts", i).values())
            fields = {"acts": [Named(a, self.act(a)) for a in raw], "monsters": [Named(m, self.name("monsters", m)) for m in having[i]]}
            rows.append(Row(i, ", ".join(dict.fromkeys(self.act(a).partition(",")[0] for a, _c in self.acts(i))), body=self._body("acts", i), fields=fields,
                            links=[("act", "uses", a - 1) for a in dict.fromkeys(raw) if a] + [("monster", "monsters", m) for m in having[i]]))
        return rows

    def _reward(self, v) -> str:
        return f"{self.rom.gil(v & 15)} gil" if v >= 0xF0 else self.game.item(v) if v else "nothing"

    def _rows_rewards(self):
        rows, having = [], self._having("rewards")
        for i in range(self.rom.count("rewards")):
            raw = list(self.rom.row("rewards", i).values())
            fields = {"rewards": [Named(v, self._reward(v)) for v in raw], "monsters": [Named(m, self.name("monsters", m)) for m in having[i]]}
            rows.append(Row(i, ", ".join(dict.fromkeys(map(self._reward, raw))), body=self._body("rewards", i), fields=fields,
                            links=[("thing", "items", v) for v in dict.fromkeys(raw) if 0 < v < 0xF0] + [("monster", "monsters", m) for m in having[i]]))
        return rows

    # ------------------------------------------------------------ things
    def use(self, v):
        """A row of ``uses`` in words; FF is none."""
        if v == 0xFF:
            return "nothing"
        row = self.rom.row("uses", v)
        return Named(v, f"{self.name('spells', row['spell'] - 1)}, level {row['level']}" if 1 <= row["spell"] <= self.SPELLS else "")

    @staticmethod
    def use_of(thing):
        """The row of ``uses`` of a thing or book, or ``None`` (0C:A141)."""
        return thing - 0x0E if 0x10 <= thing <= 0x2E else thing - 0x77 if 0x98 <= thing <= 0xBF else None

    def _rows_items(self):
        sold, chests, left, rom = defaultdict(list), defaultdict(list), defaultdict(list), self.rom
        for i in range(rom.count("shops")):
            for x, price in self.wares(i):
                sold[x].append((i, price))
        for number in self._chests():
            if self.game.chest_gil(number) is None:
                chests[rom.row("chest_things", number)["thing"]].append(number)
        for row, monsters in self._having("rewards").items():
            for v in dict.fromkeys(rom.row("rewards", row).values()):
                if v < 0xF0:
                    left[v] += monsters
        rows = []
        for i in range(1, 256):
            kind = next(word for below, word in KINDS if i < below)
            use = self.use_of(i) if not 0x30 <= i <= 0x6F else rom.row("weapons", i - 0x30)["use"]
            fields = {"kind": kind, "sells_for": rom.price(i) if 0x10 <= i <= 0xBF and i not in (0x2F, 0x30) else "", "in_battle": self.use(use) if use not in (None, 0xFF) else "",
                      "sold_in": [f"shop {s}, {price} gil" for s, price in sold[i]], "in_chests": chests[i], "left_by": [Named(m, self.name("monsters", m)) for m in sorted(left[i])]}
            links = [("does", "uses", use)] if use not in (None, 0xFF) else []
            if 0x30 <= i <= 0x6F:
                links.append(("weapon", "weapons", i - 0x30))
            elif 0x70 <= i <= 0x97:
                links.append(("armour", "armour", i - 0x6F))
            elif 0xC0 <= i <= 0xE7:
                links.append(("spell", "spells", i - 0xC0))
            links += [("shop", "shops", 0xC0 + s) for s, _price in sold[i]] + [("chest", "chests", c) for c in chests[i]] + [("left by", "monsters", m) for m in sorted(left[i])]
            rows.append(self._named("items", i, fields=fields, links=links))
        return rows

    def _rows_weapons(self):
        rows = []
        for i in range(self.rom.count("weapons")):
            raw = self.rom.row("weapons", i)
            fields = {**raw, "kind": Choice(raw["kind"], {str(k): v for k, v in WEAPONS.items()}), "elements": self.bits(raw["elements"], "elements"),
                      "strong_against": self.bits(raw["strong_against"], "kinds"), "touch": self.touch(raw["touch"]), "use": self.use(raw["use"])}
            rows.append(self._named("weapons", i, body=self._body("weapons", i), fields=fields, links=[("thing", "items", 0x30 + i)] + [("use", "uses", raw["use"])] * (raw["use"] != 0xFF)))
        return rows

    def _rows_armour(self):
        rows = []
        for i in range(self.rom.count("armour")):
            raw = self.rom.row("armour", i)
            row = self._named("armour", i, body=self._body("armour", i), fields={**raw, "resists": self.bits(raw["resists"], "elements"), "raises": f"{raw['raises']:02X}"}, links=[("thing", "items", 0x6F + i)] * bool(i))
            row.name = row.name or "no armour"
            rows.append(row)
        return rows

    def _rows_spells(self):
        rows = []
        for i in range(self.rom.count("spells")):
            raw = self.rom.row("spells", i)
            kind = raw["kind"]
            states = self.bits(raw["states"], "states") if kind in STATES else self.bits(raw["states"], "passing") if kind in PASSING else self.bits(raw["states"], "kinds") if kind == 24 else f"{raw['states']:02X}"
            fields = {**raw, "kind": Choice(kind, self.book["spell_kinds"]), "elements": self.bits(raw["elements"], "elements"), "states": states, "colours": f"{raw['colours']:02X}",
                      "look": raw["look"] if raw["look"] != 0xFF else "none"}
            if kind == HEALING:                         # the byte holds what may stay; the bit that is not set is healed
                fields["states"] = Named(raw["states"], str(self.bits(~raw["states"] & 0xFF, "states")).partition("(")[2].rstrip(")") + " healed")
            if i == self.SPLITS:                        # a row of FF: no spell (its kind is 0)
                fields["elements"] = fields["states"] = "FF"
            rows.append(self._named("spells", i, body=self._body("spells", i), fields=fields, links=[("thing", "items", 0xC0 + i)] * (i < 40)))
        return rows

    def _rows_uses(self):
        users = defaultdict(list)
        for thing in range(0x10, self.LAST_BOOK):
            row = self.use_of(thing) if not 0x30 <= thing <= 0x6F else self.rom.row("weapons", thing - 0x30)["use"]
            if row not in (None, 0xFF):
                users[row].append(self.game.item(thing))
        for acts, monsters in self._having("acts").items():
            for act in dict.fromkeys(self.rom.row("acts", acts).values()):
                if act:
                    users[act - 1] += [self.name("monsters", m) for m in monsters]
        rows = []
        for i in range(self.rom.count("uses")):
            raw = self.rom.row("uses", i)
            spell = raw["spell"]
            real = 1 <= spell <= self.SPELLS
            fields = {**raw, "spell": Named(spell, self.name("spells", spell - 1)) if real else spell, "whom": Choice(raw["whom"], self.book["whom"]), "used_up": raw["used_up"], "users": users[i] or "nothing"}
            rows.append(Row(i, f"{self.name('spells', spell - 1)}, level {raw['level']}" if real else "nothing", body=self._body("uses", i), fields=fields, links=[("spell", "spells", spell - 1)] * real))
        return rows

    # ------------------------------------------------------------ people
    def _rows_party(self):
        rows, start, size = [], int(self.book["values"]["party"]["at"], 16), self.book["values"]["party"]["size"]
        for i in range(9):
            m = self.rom.party(i)
            body = bytes(self.rom.b[start + size * i:start + size * i + size])
            worn = [self.game.item(v) for v in body[25:32] if v]
            fields = {"who": m["who"], "own_name": m["name"] or "none: the player gives it", "hp": f"{m['hp']} of {m['most_hp']}", "mp": f"{m['mp']} of {m['most_mp']}",
                      **{k: m[k] for k in ("strength", "agility", "stamina", "intelligence", "spirit", "magic_power", "hits", "accuracy", "attack")}, "equipment": worn,
                      "spells": [f"{self.game.item(v)}, level {body[80 + 2 * k] + 1}" for k, v in enumerate(body[48:64]) if v], "weapon_levels": [f"{WEAPONS[k]} {body[64 + 2 * k] + 1}" for k in range(8) if body[64 + 2 * k]] or "all 1",
                      "evasion_level": m["evasion"], "magic_defence_level": m["magic_defence"], "left_handed": "yes" if m["left_handed"] else "", "front_row": "yes" if m["front_row"] else "",
                      "states": self.bits(m["states"], "states"), "as_worked": list(body[32:38]), "for_the_menu": list(body[38:48]), "byte_74": body[116], "of_the_game": body[118:128].hex(" ") if i < 3 else "none"}
            english = self.rom.other.party(i)["name"] if self.rom.other is not None else ""
            rows.append(Row(i, english or m["name"] or ("one of those who begin" if i < 3 else "guest without a name"), jp=m["name"] if english else "", body=body, fields=fields, links=[("has", "items", v) for v in dict.fromkeys(body[25:32]) if v]))
        return rows

    def wares(self, i) -> list:
        """[(thing, price)] of shop ``i``."""
        raw = list(self.rom.row("shops", i).values())
        return [(x, self.rom.price(p)) for x, p in zip(raw[::2], raw[1::2]) if x]

    def goods(self, i) -> str:
        return ", ".join(self.game.item(x) for x, _price in self.wares(i))

    def _rows_shops(self):
        stands = defaultdict(list)
        for number in range(256):
            for p in self.game.objects(number)["people"]:
                if p["who"] in SHOPS or p["who"] in SERVICES:
                    stands[p["who"]].append(number)
        rows, table = [], self.book["tables"]["shops"]
        for kind in (*SHOPS, *SERVICES):
            maps = list(dict.fromkeys(stands[kind]))
            places, links = [self.game.map_label(n) for n in maps] or "no map", [("map", "map_headers", n) for n in maps]
            if kind in SERVICES:
                rows.append(Row(kind, SERVICE[kind], fields={"goods": [text for text, _links in self.game.people._service(kind)], "places": places}, links=links))
                continue
            i = kind - 0xC0
            at = int(table["at"], 16) + 8 * i
            rows.append(Row(kind, f"shop {i}: {self.goods(i)}", body=bytes(self.rom.b[at:at + 8]), links=links + [("sells", "items", x) for x, _price in self.wares(i)],
                            fields={"goods": [Named(x, f"{self.game.item(x)}, {price} gil") for x, price in self.wares(i)], "places": places}))
        return rows

    # ------------------------------------------------------------ places
    def chest_text(self, item) -> str:
        return self.game.line("chests", item)

    def _chests(self) -> Dict[int, list]:
        """Chest -> [(map, x, y)]."""
        out = defaultdict(list)
        for number in range(256):
            for c in self.game.objects(number)["chests"]:
                out[c["number"]].append((number, c["x"], c["y"]))
        return dict(sorted(out.items()))

    def _rows_chests(self):
        rows, places = [], self._chests()
        for i in range(256):
            thing, gil = self.rom.row("chest_things", i)["thing"], self.game.chest_gil(i)
            if gil is None and not thing and i not in places:
                continue
            fight = i & 31 if i >= 0xE0 else None
            if gil is not None:                                 # its byte in the list of things is there, but the program does not read it
                thing = 0
            fields = {"holds": f"{gil} gil" if gil is not None else Named(thing, self.game.item(thing) if thing else "nothing"), "battle": Named(fight, self.name("formations", fight)) if fight is not None else "",
                      "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in places.get(i, ())] or "no square is this chest"}
            rows.append(Row(i, f"{gil} gil" if gil is not None else self.game.item(thing), body=self._body("chests", i), fields=fields, links=[("thing", "items", thing)] * bool(thing) + [("battle", "formations", fight)] * (fight is not None)
                            + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in places.get(i, ()))]))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number in range(256):
            head, (x, y) = self.game.media.header(number), self.game.media.entry(number)
            chance, row, ground = self.game.fights(number)
            fields = {"x": x, "y": y, "song": self.game.song(number), "chance": chance, "encounters": row if chance else "", "ground": ground, "sealed": "yes" if self.game.sealed(number) else "", "people_set": f"{head[0]:02X}", "way_out": head[6],
                      "ground_colours": list(head[1:4]), "people_colours": list(head[4:6]), "squares": list(head[7:16]), "layout": f"{self.rom.layout_of(number):02X}"}
            rows.append(Row(number, self.game.place(number), body=bytes(head), fields=fields, links=[("encounters", "encounters", row)] * bool(chance)))
        return rows

    def engine_view(self, key, row):
        return []
