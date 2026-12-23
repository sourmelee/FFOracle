"""Data Browser tables of Final Fantasy VI, from FFSentinel's ``ff6_snes.json``."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..rom_common import Named
from ..schema_tables import Bits
from .data import AdvanceGame

ITEM_KINDS = ("tool", "weapon", "armour", "shield", "hat", "relic", "usable item", "?")
SHOP_KINDS = {1: "weapons", 2: "armour", 3: "items", 4: "relics", 5: "vendor"}
#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "mp", "exp", "gil", "attack", "defense", "mdefense", "weak", "drop"]),
    "formations": ("Formations", ["enemies", "magic_points", "starts", "flags_1", "flags_2"]),
    "encounter_groups": ("Encounter groups", ["common_1", "common_2", "common_3", "rare", "maps"]),
    "world_encounters": ("World encounters", ["x", "y", "terrain", "group", "rate"]),
    "event_battles": ("Set battles (events, chests)", ["first", "second"]),
    "items": ("Items", ["kind", "price", "power", "teach", "element", "special"]),
    "magic": ("Spells and actions", ["mp", "power", "hit", "element", "targets", "special"]),
    "commands": ("Commands", ["flags", "targets"]),
    "characters": ("Characters", ["hp", "mp", "commands", "vigor", "speed", "stamina", "magic", "equipment"]),
    "espers": ("Espers", ["teaches", "bonus"]),
    "summons": ("Summons", ["mp", "power", "hit", "element", "targets", "special"]),
    "natural_magic": ("Spells learned by level", ["character", "level", "spell"]),
    "rage": ("Rages", ["actions"]),
    "dances": ("Dances", ["steps", "background"]),
    "shops": ("Shops", ["kind", "goods"]),
    "chests": ("Chests", ["map", "x", "y", "what", "flag"]),
    "colosseum": ("Colosseum", ["monster", "prize", "hidden"]),
    "metamorph": ("Items of Ragnarok", ["items"]),
    "levels": ("Levels", ["exp", "hp", "mp"]),
    "character_ai": ("Characters with a script", ["flags"]),
    "formation_swaps": ("Formations replaced once", ["from", "to"]),
    "map_headers": ("Map headers", ["place", "tilesets", "palette", "battle_background", "song"]),
}
#: browser table -> table of the schema that holds its record, where the names differ
SOURCE = {"world_encounters": "world_groups", "chests": "treasures", "levels": "experience", "natural_magic": "natural_magic_1", "summons": "magic"}
#: a table of its own on the Advance and Android; elsewhere the summons are spells 54-80
ADVANCE_ONLY = "summons"
#: fields the browser adds: (table, field) -> meaning
ADDED = {("monsters", "drop"): "dropped 7 times in 8 | HIGH | steal and drop table", ("monsters", "drop_rare"): "dropped 1 time in 8 | HIGH | steal and drop table",
         ("monsters", "steal"): "stolen 7 times in 8 | HIGH | C2/398E", ("monsters", "steal_rare"): "stolen 1 time in 8 | HIGH | C2/398E",
         ("monsters", "control"): "actions the player can choose with Control | HIGH | CF/3D00",
         ("monsters", "sketch"): "the common action 3 times in 4, else the rare one | HIGH | CF/4300",
         ("formations", "enemies"): "monsters; the ninth bit of a number comes from byte 14 | HIGH | C2/2EDC",
         ("formations", "magic_points"): "for each spell being learned | HIGH | C2/5D84",
         ("formations", "places"): "x, y in steps of 8 dots | HIGH | C1/0E7C", ("formations", "there"): "monsters present from the start | HIGH",
         ("encounter_groups", "maps"): "maps and worlds that use the group | HIGH",
         ("world_encounters", "x"): "first tile of the square, 32 x 32 tiles", ("world_encounters", "y"): "first tile of the square",
         ("world_encounters", "terrain"): "0-3, from the battle background of the tile: 0 for 0, 4, 6 and 7; 1 for 1 and 3; 2 for 2; 3 for 5 | HIGH | C0/C1C9", ("world_encounters", "rate"): "0-2, 3 = no battles | HIGH | C0/C11B",
         ("items", "kind"): "bits 0-2 of the first byte", ("espers", "teaches"): "spell and rate | HIGH", ("espers", "bonus"): "at a level up | HIGH | C2/6136",
         ("characters", "commands"): "HIGH", ("dances", "background"): "battle background the dance brings | HIGH",
         ("levels", "exp"): "to the next level | HIGH | C0/A17B", ("levels", "hp"): "gained on reaching the next level | HIGH", ("levels", "mp"): "gained on reaching the next level | HIGH"}
NOTHING = 0xFF


class RomTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self._rows, self._maps, self._emaps, self._index, self._names = game, {}, {}, {}, {}, {}
        self.schema = game.rom.schema if game else {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()
                      if k != ADVANCE_ONLY or game is None or self._summons}

    @property
    def _summons(self) -> bool:
        return isinstance(self.game, AdvanceGame)

    def available(self) -> bool:
        return self.game is not None

    def _spec(self, key) -> dict:
        return self.schema["tables"].get(SOURCE.get(key, key), {})

    def meaning(self, key, name):
        text = ADDED.get((key, name))
        if text or not self.game:
            return text or ""
        table = self._spec(key)
        field = next((f for f in table.get("fields", ()) if f["key"] == name), None)
        if field is None:
            return ""
        return " | ".join(x for x in (field["name"], table.get("confidence"), table.get("evidence"),
                                      f"table at {self.game.rom.where('summons' if key == ADVANCE_ONLY else SOURCE.get(key, key))}") if x)

    # ----------------------------------------------------------- reading
    def byte_map(self, key) -> Dict[str, List[int]]:
        return {f["key"]: list(range(f["at"], f["at"] + f["width"])) for f in self._spec(key).get("fields", ())} if self.game else {}

    def _raw(self, table, i) -> bytes:
        at, size, _count = self.game.rom.table(table)
        return bytes(self.game.rom.b[at + i * size:at + (i + 1) * size])

    def fields(self, table, i):
        """(fields, links) of record ``i`` as the schema describes them."""
        record, fields, links = self._raw(table, i), {}, []
        for f in self.schema["tables"]["magic" if table == ADVANCE_ONLY else table].get("fields", ()):
            count = f.get("count", 1)
            size, values = f["width"] // count, []
            for k in range(count):
                value = int.from_bytes(record[f["at"] + k * size:f["at"] + (k + 1) * size], "little")
                ref = f.get("ref")
                if ref:
                    number = value & int(str(f["mask"]), 0) if f.get("mask") else value
                    if value not in (NOTHING, 0xFFFF) and self._holds(ref, number):
                        links.append((f["key"].replace("_", " "), ref, number))
                        value = Named(value, self.name(ref, number))
                elif f.get("bits"):
                    value = Bits(value, [n or f"bit {b}" for b, n in enumerate(self.schema["bitsets"][f["bits"]])])
                values.append(value)
            fields[f["key"]] = values if count > 1 else values[0]
        return fields, links

    def _holds(self, key, number) -> bool:
        return number < self.count(key) and bool(self.name(key, number) or key in ("formations", "encounter_groups"))

    def count(self, key) -> int:
        """Records of a table; the Advance has more of many."""
        return self.game.rom.table(key if key == ADVANCE_ONLY else SOURCE.get(key, key))[2]

    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            make = getattr(self, "_rows_" + key, None)
            rows = make() if make else [self._row(key, i) for i in range(self.game.rom.table(key)[2])]
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    def _row(self, key, i, name=None):
        fields, links = self.fields(key, i)
        return Row(i, self.name(key, i) if name is None else name, body=self._raw(key, i), fields=fields, links=links)

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        if key not in self._names:
            kinds = {"monsters": "monsters", "items": "items", "magic": "magic", "commands": "commands", "characters": "characters",
                     "espers": "espers", "summons": "espers", "dances": "dances", "rage": "monsters", "colosseum": "items"}
            self._names[key] = self.game.rom.names(kinds[key]) if key in kinds else {}
        names = self._names[key]
        if key == "formations":
            if i not in names:
                found = Counter(self.name("monsters", n) for n in self.enemies(i)) if i < self.count(key) else {}
                names[i] = ", ".join(f"{n} x{c}" if c > 1 else n for n, c in found.items())
            return names[i]
        if key == "event_battles":
            return self.name("formations", self.fields(key, i)[0]["first"] & 0x7FFF)
        if key == "shops":
            row = self.row(key, i)
            return row.name if row else ""
        return names[i] if isinstance(names, list) and i < len(names) else ""

    def enemies(self, formation: int) -> List[int]:
        """Monster numbers of a formation; 511 marks an empty place."""
        r = self._raw("formations", formation)
        numbers = [r[2 + k] | (r[14] >> k & 1) << 8 for k in range(6)]
        return [n for n in numbers if n < self.count("monsters") and self.name("monsters", n)]

    # ---------------------------------------------------------- battles
    def _rows_monsters(self):
        rows = []
        for i in range(self.count("monsters")):
            row = self._row("monsters", i)
            for table in ("steal_drop", "control", "sketch"):
                fields, links = self.fields(table, i)
                if table == "steal_drop":
                    row.fields.update(fields)
                else:
                    row.fields[table] = fields.get("actions") or [fields["common"], fields["rare"]]
                    links = [(table, t, n) for _l, t, n in links]
                row.links += links
            rows.append(row)
        return rows

    def _rows_formations(self):
        rows = []
        for i in range(self.count("formations")):
            row, ids = self._row("formations", i), self.enemies(i)
            flags, links = self.fields("formation_flags", i)
            r = row.body
            row.fields = {"enemies": ids, "there": [k + 1 for k in range(6) if r[1] >> k & 1], "places": [(p >> 4, p & 15) for p in r[8:14]],
                          "magic_points": self._raw("magic_points", i)[0] if i < 512 else 0, **row.fields, **flags}
            row.links = [("enemy", "monsters", n) for n in dict.fromkeys(ids)] + (links if flags["flags_1"] or flags["npc"] else [])
            rows.append(row)
        return rows

    def _rows_encounter_groups(self):
        users, rows = defaultdict(list), []
        for i in range(512):
            group = self._raw("world_groups", i)[0]
            if f"world {i // 256}" not in users[group]:
                users[group].append(f"world {i // 256}")
        for number in self.game.map_numbers:
            found = self.game.encounters(number)
            if found:
                users[found[0]].append(number)
        for i in range(256):
            row = self._row("encounter_groups", i)
            row.fields["maps"] = users.get(i, [])
            row.name = "the Veldt: met formations" if i == 255 else " / ".join(filter(None, dict.fromkeys(self.name("formations", n) for _l, _t, n in row.links)))
            rows.append(row)
        return rows

    def _rows_world_encounters(self):
        rows = []
        for i in range(512):
            fields, links = self.fields("world_groups", i)
            x, y, terrain = i // 4 % 8 * 32, i // 32 % 8 * 32, i % 4
            rate = self._raw("world_rates", i // 4)[0] >> 2 * (3 - terrain) & 3      # highest bits first (C0/C1C1)
            rows.append(Row(i, f"{'Ruin' if i > 255 else 'Balance'}, {x},{y}, terrain {terrain}", body=self._raw("world_groups", i),
                            fields={"x": x, "y": y, "terrain": terrain, **fields, "rate": rate}, links=links))
        return rows

    # ------------------------------------------------------------- items
    def _rows_items(self):
        rows = []
        for i in range(self.count("items")):
            row = self._row("items", i)
            row.fields = {"kind": Named(row.fields["type"] & 7, ITEM_KINDS[row.fields["type"] & 7]), **row.fields}
            row.desc = " ".join(self.game.rom.text("item_info", i).split())
            rows.append(row)
        return rows

    def _rows_espers(self):
        rows = []
        for i in range(self.count("espers")):
            row = self._row("espers", i)
            f = row.fields
            row.fields = {"teaches": [f"{f[f'spell_{k}'].text} x{f[f'rate_{k}']}" for k in range(1, 6) if isinstance(f[f"spell_{k}"], Named)],
                          "bonus": Named(f["bonus"], " ".join(self.game.rom.text("esper_bonus", f["bonus"]).split())) if f["bonus"] < 17 else f["bonus"]}
            row.desc = " ".join(self.game.rom.text("esper_info", i).split())
            row.links.append(("attack", "summons", i) if self._summons else ("attack", "magic", 54 + i))
            rows.append(row)
        return rows

    def _rows_dances(self):
        rows = [self._row("dances", i) for i in range(8)]
        for row in rows:
            row.fields["background"] = self._raw("dance_background", row.id)[0]
        return rows

    def _rows_natural_magic(self):
        rows = []
        for n, (table, who) in enumerate((("natural_magic_1", 0), ("natural_magic_2", 6))):
            for i in range(16):
                fields, links = self.fields(table, i)
                if fields["level"]:
                    name = self.name("characters", who)
                    rows.append(Row(16 * n + i, f"{name}: {self.name('magic', fields['spell'])}", body=self._raw(table, i),
                                    fields={"character": Named(who, name), **fields}, links=links + [("character", "characters", who)]))
        return rows

    # ------------------------------------------------------------- world
    def _rows_shops(self):
        rows = []
        for i in range(128):
            row = self._row("shops", i, "")
            goods = [n for _l, _t, n in row.links]
            kind = SHOP_KINDS.get(row.fields["kind"] & 7, "?")
            row.fields.update(kind=Named(row.fields["kind"], kind))
            row.name = f"{kind}: " + ", ".join(self.name("items", n) for n in goods) if goods else ""
            rows.append(row)
        return rows

    def _rows_chests(self):
        rows = {}
        for number in self.game.map_numbers:
            for chest in self.game.objects(number)["chests"]:
                kind, value = chest["kind"], chest["value"]
                links = {"item": [("holds", "items", value)], "battle": [("fight", "event_battles", value)]}.get(kind, [])
                text = f"fight: {self.name('event_battles', value)}" if kind == "battle" else chest["words"]
                rows[chest["number"]] = Row(chest["number"], text, self.game.place(number), body=self._raw("treasures", chest["number"]),
                                            fields={"map": number, "x": chest["x"], "y": chest["y"], "what": text, "flag": chest["flag"]}, links=links)
        return [rows[i] for i in sorted(rows)]

    def _rows_levels(self):
        exp, hp, mp = ([self._raw(k, i) for i in range(98)] for k in ("experience", "hp_growth", "mp_growth"))
        return [Row(i + 1, f"level {i + 1}", body=exp[i], fields={"exp": int.from_bytes(exp[i], "little") * 8, "hp": hp[i][0], "mp": mp[i][0]})
                for i in range(98)]

    def _rows_map_headers(self):
        return [Row(n, self.game.place(n), body=bytes(self._raw("map_headers", n)), fields=self.game.header(n)) for n in self.game.map_numbers]

    def engine_view(self, key, row):
        return []
