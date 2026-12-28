"""Data Browser tables of Final Fantasy III for the Famicom, from FFSentinel's ``ff3_nes.json``.

A table here is a table of the schema with names put to its numbers, or several of them joined (a monster with its
experience, gil and points; a job with its numbers in battle and its four commands). What a field means and where the
program reads it is the note of its table in the schema.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Bits
from .data import GROUPS, INNS, SHOPS, SIGNS, WORLDS

#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "exp", "gil", "job_points", "attack", "defence", "magic_defence", "weak", "resists", "specials", "drops"]),
    "formations": ("Formations", ["monsters", "numbers", "boss", "no_running"]),
    "encounters": ("Encounters", ["formations", "where"]),
    "items": ("Items and spells by name", ["kind", "price", "element", "chance", "power", "status", "users", "in_battle"]),
    "spells": ("What spells, monsters and things do", ["element", "chance", "power", "status", "kind", "aim", "users"]),
    "jobs": ("Jobs", ["level", "strength", "agility", "vitality", "intellect", "spirit", "commands", "critical_chance", "critical_bonus"]),
    "levels": ("Levels", ["exp"]),
    "growth": ("What a level adds", ["job", "level", "stats", "mp"]),
    "shops": ("Shops and inns", ["kind", "goods", "price", "places"]),
    "chests": ("Chests", ["holds", "gil", "battle", "places"]),
    "map_headers": ("Map headers", ["tiles", "x", "y", "song", "rate", "encounters", "ground"]),
    "sets": ("Sets of blows and defence", ["times", "chance", "power"]),
    "special_lists": ("Lists of specials", ["spells"]),
    "drops": ("Rows of what monsters leave", ["items"]),
}
#: browser table -> tables of the schema whose rows it joins; a record's bytes are theirs, one behind the other
SOURCE = {"monsters": ("monsters",), "formations": ("formations",), "encounters": ("encounters",), "items": ("equipment",), "spells": ("spells",),
          "jobs": ("jobs", "job_battle", "job_commands"), "levels": ("levels",), "growth": ("growth",), "map_headers": (), "sets": ("sets",),
          "special_lists": ("special_lists",), "drops": ("drops",)}
#: records that no table of the schema describes: field -> its bytes
OWN_BYTES = {"chests": {"holds": [0]},
             "map_headers": {"tiles": [0], "x": [0], "y": [1], "flags": [1], "name": [2], "outside": [3], "byte_4": [4], "colours": [5, 6, 7, 8, 9], "song": [10],
                             "comes_out": [11], "list_0": [12, 13], "list_1": [14], "list_2": [15]}}
SIZE = {"u8": 1, "u16": 2, "u24": 3, "u24be": 3}
KINDS = ((0x46, "weapon"), (0x4A, "harp"), (0x4F, "bow"), (0x57, "arrow"), (0x58, "no armour"), (0x98, "armour"), (0xC8, "thing"), (0x100, "spell"))
#: what the schema has no words for: (table, field) -> meaning
MEANING = {("monsters", "exp"): "experience, from its row of exp_rows | HIGH | 21C80, 21D80", ("monsters", "gil"): "gil | HIGH | 61C58",
           ("monsters", "job_points"): "points toward the job level that it gives | HIGH | 732AE",
           ("monsters", "attack"): "its set: how often it strikes, chance of 100, strength | HIGH", ("monsters", "defence"): "its set: how often it evades, chance of 100, defence | HIGH",
           ("monsters", "magic_defence"): "its set: how often it evades a spell, chance of 100, magic defence | HIGH",
           ("monsters", "specials"): "the eight specials it chooses from when a number from 0 to 100 is below special_chance | HIGH | 31:A732",
           ("monsters", "picture"): "size (0 to 6) and number of its picture | HIGH | 5CB00",
           ("formations", "numbers"): "least and most of each kind | HIGH | 2F:A0C8", ("formations", "boss"): "bit 6 of the second byte: a boss battle | HIGH",
           ("formations", "no_running"): "bit 7 of the second byte: the party cannot run | HIGH",
           ("encounters", "formations"): "drawn with 12, 12, 12, 12, 6, 6, 3 and 1 chances of 64; below the floating continent 256 is added | HIGH | 3D:BD78",
           ("encounters", "where"): "the maps and parts of the worlds that name this row",
           ("items", "price"): "gil in a shop, and in a chest of gil; one sells for half | HIGH | 21E00, 3F:F5D4", ("items", "in_battle"): "what using it in battle does: a row of the spells table, and how many hits | HIGH | 31:A65E",
           ("items", "kind"): "by its number: 00 to 45 weapons, 46 to 49 harps, 4A to 4E bows, 4F to 56 arrows, 58 to 97 armour, 98 to C7 things, C8 to FF spells | HIGH | 31:AA16",
           ("jobs", "commands"): "the four commands of its battle menu | HIGH | 69B21", ("growth", "stats"): "a bit for each number that the level raises | HIGH",
           ("shops", "price"): "an inn: a night costs this times 5 times the members who are neither dead nor stone | HIGH | 3C:8E27",
           ("shops", "places"): "maps where this person stands", ("chests", "places"): "maps where one can stand beside it",
           ("chests", "holds"): "an item, 20 at once of arrows | HIGH | 3F:F5C4, 3F:F565",
           ("chests", "gil"): "on a map whose flags have bit 20 a chest that is seen holds gil in place of the item: its price | HIGH | 3A:930B, 3F:F5D4",
           ("chests", "battle"): "a chest that is seen and numbered E0 or higher in its group starts this formation once it is emptied | HIGH | 3F:F598",
           ("map_headers", "flags"): "bit 5: chests hold gil; bits 6 and 7: tiles that move | HIGH for bit 5 | 3A:930B",
           ("map_headers", "rate"): "a battle at a step in so many of 256 cases | HIGH | 73E00", ("map_headers", "encounters"): "its row of the encounters | HIGH | 5D2F0",
           ("map_headers", "ground"): "the ground behind a battle; with bit 5 the party must stay tiny | HIGH | 73C00"}


class Ff3Tables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index = game, game and game.rom, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}
        self.book = tool("ff3_nes").BOOK

    def available(self) -> bool:
        return self.game is not None

    # ----------------------------------------------------------- schema
    def meaning(self, key, name) -> str:
        text = MEANING.get((key, name))
        if text:
            return text
        for source in SOURCE.get(key, ()):
            table = self.book["tables"][source]
            if any(f[0] == name for f in table["fields"]):
                return f"{table.get('note', name.replace('_', ' '))} | table {source} at {table['at']}"
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        """Field -> its bytes in the joined record."""
        if key not in self._maps:
            out, start = dict(OWN_BYTES.get(key, {})), 0
            for source in SOURCE.get(key, ()):
                table, at = self.book["tables"][source], start
                for f in table["fields"]:
                    size = SIZE.get(f[1]) or int(f[1][:-2])
                    out.setdefault(f[0], []).extend(range(at, at + size))
                    at += size
                start += table["size"]
            self._maps[key] = out
        return self._maps[key]

    def _body(self, table, i) -> bytes:
        t = self.book["tables"][table]
        at = int(t["at"], 16) + t["size"] * i
        return bytes(self.rom.b[at:at + t["size"]])

    def fields(self, table, i) -> dict:
        """Row ``i`` of a table of the schema with names put to its numbers."""
        rom, out = self.rom, {}
        for f in self.book["tables"][table]["fields"]:
            value, kind = rom.row(table, i)[f[0]], f[2] if len(f) > 2 else ""
            if kind in ("elements", "status", "jobs"):
                value = Bits(value, self.book[kind])
            elif kind == "sets":
                value = Named(value, "{times} times, {chance} of 100, {power}".format(**rom.row("sets", value)))
            elif kind == "item":
                value = [Named(x, self.game.item(x)) for x in value]
            elif kind == "one_item":
                value = Named(value, self.game.item(value))
            elif kind == "spells":
                value = [Named(x & 0x7F, self.name("spells", x & 0x7F) + (", at all" if x & 0x80 else "")) for x in value]
            elif kind == "monster":
                value = [Named(x, self.name("monsters", x)) for x in value if x != 0xFF]
            elif kind == "special_lists":
                value = Named(value, ", ".join(dict.fromkeys(self.name("spells", x & 0x7F) for x in rom.row("special_lists", value)["spells"])))
            elif kind == "hex":
                value = f"{value:02X}"
            out[f[0]] = value
        return out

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
        """(name on the cartridge, English of a translation or "") of a record."""
        lists = self.book["lists"]
        if key == "monsters" and i < 231:
            return self.game.pair(lists["monsters"][0] + i)
        if key == "items" and i < 256:
            return self.game.pair(lists["items"][0] + i)
        if key == "jobs" and i < 22:
            return self.game.pair(lists["jobs"][0] + i)
        if key == "spells":
            at = lists["items"][0] + 200 + i if i < 56 else lists["attacks"][0] + i - 56 if i - 56 < lists["attacks"][1] - lists["attacks"][0] else None
            return self.game.pair(at) if at is not None else ("", "")
        return "", ""

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        if key == "formations":
            return self._formation(i)[0] if i < 512 else ""
        if key in ("monsters", "items", "jobs", "spells"):
            own, english = self.pair(key, i)
            return f"{own} ({english})" if english else own
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def _named(self, key, i, **more) -> Row:
        own, english = self.pair(key, i)
        return Row(i, english or own, jp=own if english else "", **more)

    # ---------------------------------------------------------- battles
    def _rows_monsters(self):
        rows, rom = [], self.rom
        for i in range(rom.count("monsters")):
            fields = self.fields("monsters", i)
            raw = rom.row("monsters", i)
            fields.update(intellect=6 * (raw["magic"] & 15), spirit=6 * (raw["magic"] >> 4), exp=rom.row("exp", rom.row("exp_rows", i)["row"])["exp"] if rom.row("exp_rows", i)["row"] < rom.count("exp") else "",
                          gil=rom.row("gil", i)["gil"], job_points=rom.row("capacity", i)["points"], picture="size {}, number {}".format(*self.game.media.monster_kind(i)),
                          drops=Named(raw["drops"] & 31, ", ".join(dict.fromkeys(self.game.item(x) for x in rom.row("drops", raw["drops"] & 31)["items"]))))
            links = [("drops", "drops", raw["drops"] & 31), ("specials", "special_lists", raw["specials"]), *(("set", "sets", raw[k]) for k in ("attack", "defence", "magic_defence"))]
            rows.append(self._named("monsters", i, body=self._body("monsters", i), fields=fields, links=links))
        return rows

    def _formation(self, i):
        """(name, monsters, their numbers) of a formation."""
        rom = self.rom
        row = rom.row("formations", i)
        kinds = [m for m in rom.row("groups", row["group"])["monsters"]]
        each = rom.row("numbers", row["numbers"] & 0x3F)["of_each"]
        found = [(m, n >> 4, n & 15) for m, n in zip(kinds, each) if m != 0xFF and n & 15]
        words = [f"{self.name('monsters', m)} x{lo}" + (f" to {hi}" if hi != lo else "") for m, lo, hi in found]
        return ", ".join(words), found, row

    def _rows_formations(self):
        rows = []
        for i in range(512):
            name, found, row = self._formation(i)
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m, _lo, _hi in found], "numbers": [f"{lo} to {hi}" for _m, lo, hi in found],
                      "group": row["group"], "row_of_numbers": row["numbers"] & 0x3F, "boss": "yes" if row["numbers"] & 0x40 else "", "no_running": "yes" if row["numbers"] & 0x80 else "",
                      "where": GROUPS[i >> 8]}
            rows.append(Row(i, name, body=self._body("formations", i), fields=fields, links=[("monster", "monsters", m) for m, _lo, _hi in found]))
        return rows

    def _users(self):
        """Row of ``encounters`` -> [(group of its formations, who names it)]."""
        rom, out = self.rom, defaultdict(list)
        for number in self.game.headers:
            rate, row, _ground = self.game.fights(number)
            if rate:
                out[row].append((number >> 8, self.game.area(number) or f"map {number}"))
        for table, group, world in (("world_regions", 0, 512), ("lower_regions", 1, 514), ("other_regions", 1, 514)):
            for i in range(rom.count(table)):
                out[rom.row(table, i)["encounters"]].append((group, f"{WORLDS[world][2]}, {table.replace('_', ' ')} {i}"))
        return out

    def _rows_encounters(self):
        rows, users = [], self._users()
        for i in range(self.rom.count("encounters")):
            groups = sorted({g for g, _who in users.get(i, ())}) or [0]
            numbers = self.rom.row("encounters", i)["formations"]
            where = list(dict.fromkeys(who for _g, who in users.get(i, ())))
            fields = {"formations": [Named(256 * g + f, self.name("formations", 256 * g + f)) for g in groups for f in numbers], "where": where or "nothing names it",
                      "counted_from": " and ".join(str(256 * g) for g in groups)}
            rows.append(Row(i, ", ".join(where[:3]) + (f" and {len(where) - 3} more" if len(where) > 3 else ""), body=self._body("encounters", i), fields=fields,
                            links=[("met", "formations", int(f)) for f in dict.fromkeys(fields["formations"])]))
        return rows

    # ------------------------------------------------------------ things
    def _rows_items(self):
        rows, rom, rules = [], self.rom, tool("ff3_nes_rules")
        for i in range(256):
            kind = next(word for below, word in KINDS if i < below)
            fields, body, links = {"kind": kind, "price": rom.row("prices", i)["gil"]}, b"", []
            if i < rom.count("equipment"):
                fields.update(self.fields("equipment", i))
                body = self._body("equipment", i)
                row = fields["users"] & 0x7F
                fields["users"] = Named(fields["users"], ", ".join(self.book["jobs"][k] for k in range(22) if rom.row("users", row)["jobs"] >> k & 1) if row < rom.count("users") else "")
            does = rules.thing(rom, i) if i < 0xC8 else None
            if does:
                fields["in_battle"] = Named(does[0], self.name("spells", does[0]) + (f", {does[1]} hits" if does[1] else ""))
                links.append(("in battle", "spells", does[0]))
            if i >= 200:
                links.append(("what it does", "spells", i - 200))
            rows.append(self._named("items", i, body=body, fields=fields, links=links))
        return rows

    def _rows_spells(self):
        rows, rom, kinds = [], self.rom, tool("ff3_nes_rules").KINDS
        for i in range(rom.count("spells")):
            fields = self.fields("spells", i)
            fields["kind"] = Named(fields["kind"], kinds.get(fields["kind"], ""))
            row = fields["users"] & 0x7F
            fields["users"] = Named(fields["users"], ", ".join(self.book["jobs"][k] for k in range(22) if rom.row("users", row)["jobs"] >> k & 1) if row < rom.count("users") else "")
            own, english = self.pair("spells", i)
            rows.append(Row(i, english or own or f"what thing {i - 88 + 0x98:02X} does" if i >= 88 else english or own, jp=own if english else "", body=self._body("spells", i), fields=fields))
        return rows

    def _rows_sets(self):
        return [Row(i, "{times} times, {chance} of 100, {power}".format(**self.rom.row("sets", i)), body=self._body("sets", i), fields=self.rom.row("sets", i)) for i in range(self.rom.count("sets"))]

    def _rows_special_lists(self):
        rows = []
        for i in range(self.rom.count("special_lists")):
            fields = self.fields("special_lists", i)
            rows.append(Row(i, ", ".join(dict.fromkeys(v.text for v in fields["spells"])), body=self._body("special_lists", i), fields=fields,
                            links=[("special", "spells", int(v)) for v in dict.fromkeys(fields["spells"])]))
        return rows

    def _rows_drops(self):
        rows = []
        for i in range(self.rom.count("drops")):
            fields = self.fields("drops", i)
            rows.append(Row(i, ", ".join(dict.fromkeys(v.text for v in fields["items"])), body=self._body("drops", i), fields=fields,
                            links=[("item", "items", int(v)) for v in dict.fromkeys(fields["items"])]))
        return rows

    # -------------------------------------------------------------- jobs
    def _rows_jobs(self):
        rows, rules = [], tool("ff3_nes_rules")
        for i in range(22):
            fields = {**self.fields("jobs", i), **self.fields("job_battle", i)}
            fields["commands"] = [name for name, _counts in rules.job_commands(self.rom, i)]
            rows.append(self._named("jobs", i, body=b"".join(self._body(t, i) for t in SOURCE["jobs"]), fields=fields))
        return rows

    def _rows_levels(self):
        return [Row(i, f"to level {i + 2}", body=self._body("levels", i), fields=self.rom.row("levels", i)) for i in range(self.rom.count("levels"))]

    def _rows_growth(self):
        rows, stats = [], ["strength", "agility", "vitality", "intellect", "spirit"]
        for i in range(self.rom.count("growth")):
            job, level = divmod(i, 98)
            raw = self.rom.row("growth", i)
            fields = {"job": Named(job, self.name("jobs", job)), "level": level + 2, "stats": Bits(raw["stats"], ["bit 0", "bit 1", "bit 2", *reversed(stats)]), "mp": Bits(raw["mp"], [f"level {k + 1} of magic" for k in range(8)])}
            rows.append(Row(i, f"{self.name('jobs', job)}, to level {level + 2}", body=self._body("growth", i), fields=fields, links=[("job", "jobs", job)]))
        return rows

    # ------------------------------------------------------------ places
    def _stands(self):
        """(group, who) -> maps where that person stands."""
        out = defaultdict(list)
        for number in self.game.headers:
            for p in self.game.objects(number)["people"]:
                if number not in out[number >> 8, p["who"]]:
                    out[number >> 8, p["who"]].append(number)
        return out

    def _rows_shops(self):
        rows, stands, scripts = [], self._stands(), self.game.scripts
        for group in (0, 1):
            for who in (*INNS, *SHOPS):
                places = [f"{n} {self.game.place(n)}".rstrip() for n in stands.get((group, who), ())]
                links = [("map", "map_headers", n) for n in stands.get((group, who), ())]
                if who in INNS:
                    at = scripts._place(int(scripts.k["people"][group], 16), who)
                    if at is not None:
                        price = self.rom.b[at]
                        rows.append(Row(256 * group + who, f"inn, {5 * price} gil a member", fields={"kind": "inn", "price": price, "places": places}, links=links))
                    continue
                shop = scripts.shop(group, who)
                if shop:
                    goods = [Named(x, self.game.item(x)) for x in shop[1]]
                    rows.append(Row(256 * group + who, f"{SIGNS[shop[0]]}: {', '.join(g.text for g in goods[:3])}" + (" ..." if len(goods) > 3 else ""),
                                    fields={"kind": SIGNS[shop[0]], "goods": goods, "places": places}, links=links + [("sells", "items", int(g)) for g in goods]))
        return rows

    def chest_text(self, item) -> str:
        return self.game.line("chests", item)

    def _rows_chests(self):
        """One row a number; its places are the maps on which one can stand beside it, or all that name it when a scene must open the way."""
        near, named = defaultdict(list), defaultdict(list)
        for number in self.game.headers:
            for c in self.game.objects(number)["chests"]:
                named[c["number"]].append((number, c))
                if number in self.game.rooms.get((self.game.media.layout_number(number >> 8, number & 0xFF), c["x"], c["y"]), ()):
                    near[c["number"]].append((number, c))
        rows = []
        for i in range(512):
            what, stands = self.game.media.chest(i >> 8, i & 0xFF), near.get(i) or named.get(i) or []
            if not stands and not what:
                continue
            where = [f"{n} {self.game.place(n)} at {c['x']},{c['y']}".replace("  ", " ") + (", hidden" if c["what"] == "hidden" else "") for n, c in stands]
            held = self.game.held(stands[0][1]) if stands else self.game.item(what)
            fields = {"holds": Named(what, self.game.item(what)), "places": where or "no square holds it"}
            if stands and stands[0][1]["kind"] == "gil":
                fields["gil"] = stands[0][1]["value"]
            if stands and stands[0][1]["battle"] is not None:
                fields["battle"] = Named(stands[0][1]["battle"], held.partition(", then battle ")[2])
            rows.append(Row(i, held, body=bytes([what]), fields=fields,
                            links=[("item", "items", what)] + ([("battle", "formations", int(fields["battle"]))] if "battle" in fields else []) + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _c in stands)]))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number, head in self.game.headers.items():
            rate, row, ground = self.game.fights(number)
            fields = {k: head[k] for k in ("tiles", "x", "y", "flags", "name", "outside", "byte_4", "colours", "song", "comes_out", "list_0", "list_1", "list_2")}
            fields.update(rate=rate, encounters=row if rate else "", ground=ground)
            rows.append(Row(number, self.game.place(number), body=bytes(head["raw"]), fields=fields, links=[("encounters", "encounters", row)] * bool(rate)))
        return rows

    def engine_view(self, key, row):
        return []
