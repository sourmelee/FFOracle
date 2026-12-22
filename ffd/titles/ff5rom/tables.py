"""Data Browser tables of the FF5 console editions, from FFSentinel's ``ff5_snes_gba.json``.

Records are read in the byte order of the SNES edition; Advance keeps the same fields in another
order, so its byte positions come from the schema's ``order``.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..schema_tables import Bits

SHOPS = {0: "magic", 1: "weapons", 2: "armour", 3: "items"}
#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "mp", "exp", "gil", "attack", "defence", "weak", "drop"]),
    "formations": ("Formations", ["enemies", "escape", "abp", "music", "flags"]),
    "encounter_groups": ("Encounter groups", ["formation_1", "formation_2", "formation_3", "formation_4", "maps"]),
    "world_encounters": ("World encounters", ["x", "y", "terrain_0", "terrain_1", "terrain_2", "terrain_3", "rates"]),
    "event_battles": ("Set battles (events, chests)", ["formation", "second"]),
    "items": ("Items", ["kind", "price"]),
    "weapons": ("Weapons", ["attack", "attack_type", "equipment_type", "parameters"]),
    "armour": ("Armour", ["slot", "defence", "evasion", "magic_defence", "magic_evasion", "weight"]),
    "consumables": ("Usable items", ["attack_type", "parameters"]),
    "magic": ("Spells and actions", ["mp_cost", "price", "attack_type", "parameters", "targeting"]),
    "command_actions": ("Commands as actions", ["attack_type", "parameters", "targeting"]),
    "other_actions": ("Animals, Gaia and more", ["attack_type", "parameters", "targeting"]),
    "jobs": ("Jobs", ["strength", "agility", "vitality", "magic", "commands", "abilities"]),
    "abilities": ("Commands and abilities", ["kind"]),
    "shops": ("Shops", ["kind", "goods"]),
    "chests": ("Chests", ["map", "x", "y", "what", "battle"]),
    "levels": ("Levels", ["exp", "hp", "mp"]),
    "element_sets": ("Element sets of armour", ["absorbed", "evaded", "immune", "halved", "weak"]),
    "status_sets": ("Status sets of armour", ["start_1", "start_2", "start_3", "immune_1", "immune_2", "immune_3"]),
    "equip_types": ("Equipment types", ["jobs"]),
    "map_headers": ("Map headers", ["place", "tileset", "palette", "background", "music"]),
}
#: fields the browser adds: (table, field) -> meaning
ADDED = {("monsters", "drop"): "always dropped | HIGH | steal and drop table", ("monsters", "rare_drop"): "dropped 1 time in 16 | HIGH | steal and drop table",
         ("monsters", "common_steal"): "stolen as a rule | HIGH | steal and drop table", ("monsters", "rare_steal"): "stolen 10 times in 256 | HIGH | steal and drop table",
         ("monsters", "control"): "actions the player can choose with Control | HIGH | control table",
         ("world_encounters", "rates"): "encounter rate on each terrain, 3 = none | HIGH | C0/CB9A",
         ("world_encounters", "x"): "first tile of the area, 32 x 32 tiles", ("world_encounters", "y"): "first tile of the area",
         ("encounter_groups", "maps"): "maps that use the group | HIGH", ("formations", "positions"): "tile x, y of each slot | HIGH | C1/07A5",
         ("jobs", "abilities"): "ABP and ability for each level | HIGH", ("jobs", "equipment"): "equipment types the job can wear, bits | HIGH",
         ("jobs", "innate"): "innate ability bits | HIGH", ("jobs", "commands"): "the four command slots | HIGH",
         ("items", "kind"): "which table holds the record", ("items", "price"): "gil in a shop | HIGH",
         ("magic", "price"): "gil in a shop | HIGH", ("shops", "goods"): "HIGH",
         ("chests", "battle"): "number in Set battles fought first | HIGH | C0/0EBC"}


class Named(int):
    """A number that prints its reading; still a number for filters and exports."""

    def __new__(cls, value, text):
        self = super().__new__(cls, value)
        self.text = text
        return self

    def __str__(self):
        return f"{int(self)} ({self.text})" if self.text else str(int(self))


class RomTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self._rows, self._maps, self._emaps, self._index = game, {}, {}, {}, {}
        self.schema = game.rom.schema if game else {}
        known = [k for k in TABLES if game is None or self._has(k)]
        self.specs = {k: TableSpec(k, TABLES[k][0], TABLES[k][1]) for k in known}

    def _has(self, key):
        table = self.schema["tables"].get(key)
        return table is None or not self.game.gba or bool(table.get("gba"))

    def available(self) -> bool:
        return self.game is not None

    def meaning(self, key, name):
        text = ADDED.get((key, name))
        if text or not self.game or key not in self.schema["tables"]:
            return text or ""
        table = self.schema["tables"][key]
        field = next((f for f in table.get("fields", ()) if f["key"] == name), None)
        if field is None:
            return ""
        place = table["gba"]["at"] if self.game.gba else table["snes"]
        return " | ".join(x for x in (field["name"], table.get("confidence"), table.get("evidence"), f"table at {place}") if x)

    # ----------------------------------------------------------- reading
    def _order(self, key) -> list:
        """Position in the stored record of each byte of the SNES record; ``None`` when it is not stored."""
        table = self.schema["tables"][key]
        if not self.game.gba:
            return list(range(table["record"]))
        order = table["gba"]["order"]
        return [order.index(i) if i in order else None for i in range(table["record"])]

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            out, source = {}, {"jobs": "job_stats", "world_encounters": "world_groups"}.get(key, key)
            if source in self.schema["tables"] and self._has(source):
                at = self._order(source)
                for f in self.schema["tables"][source].get("fields", ()):
                    out[f["key"]] = [p for p in at[f["at"]:f["at"] + f["width"]] if p is not None]
            self._maps[key] = out
        return self._maps[key]

    def _raw(self, key, i) -> bytes:
        at, size, _count = self.game.rom.table(key)
        if self.game.gba and i >= 512 and "boss_at" in self.schema["tables"][key]["gba"]:
            at, i = int(self.schema["tables"][key]["gba"]["boss_at"], 16), i - 512
        return bytes(self.game.rom.b[at + i * size:at + (i + 1) * size])

    def fields(self, key, i):
        """(fields, links) of record ``i`` as the schema describes them."""
        record, fields, links = self.game.rom.row(key, i), {}, []
        for f in self.schema["tables"][key]["fields"]:
            count = f.get("count", 1)
            size = f["width"] // count
            values = []
            for k in range(count):
                part = record[f["at"] + k * size:f["at"] + (k + 1) * size]
                value = None if None in part else int.from_bytes(bytes(part), "little")
                if value is None:                          # Advance dropped the byte
                    continue
                ref = f.get("ref")
                if ref and value and value not in (0xFF, 0xFFFF):
                    links.append((f["key"].replace("_", " "), ref, value))
                    if ref in ("items", "abilities", "magic"):
                        value = Named(value, self.name(ref, value))
                if f.get("bits"):
                    value = Bits(value, self.schema["bitsets"][f["bits"]])
                elif f["key"] == "attack_type":
                    kind = value if self.game.gba else value & 0x7F
                    value = Named(value, self.schema["attack_types"].get(f"{kind:02X}", ""))
                elif f["key"] == "mp_cost":
                    value = Named(value, f"cost {value & 127}, cannot be reflected") if value & 128 else value
                values.append(value)
            if values:
                fields[f["key"]] = values if count > 1 else values[0]
        return fields, links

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

    def _row(self, key, i, name=""):
        fields, links = self.fields(key, i)
        return Row(i, name, body=self._raw(key, i), fields=fields, links=links)

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        script = self.game.script
        if key == "abilities":
            return script.ability(i)
        if key == "formations":
            return script.formation(i)
        return script.name({"magic": "spells", "other_actions": "actions", "command_actions": "commands"}.get(key, key), i)

    # ---------------------------------------------------------- monsters
    def _rows_monsters(self):
        rom, rows = self.game.rom, []
        ids = [*range(288), *range(512, 726)] if self.game.gba else range(384)
        extra = [k for k in ("steal_drop", "control") if self._has(k)]
        for i in ids:
            row = self._row("monsters", i, rom.monster_name(i))
            for key in extra:
                fields, links = self.fields(key, i)
                if key == "control":
                    fields, links = {"control": fields["actions"]}, [("control", t, n) for _l, t, n in links]
                row.fields.update(fields)
                row.links += links
            rows.append(row)
        return rows

    def _rows_formations(self):
        script, rows = self.game.script, []
        for i in range(self.game.rom.table("formations")[2]):
            row = self._row("formations", i, script.formation(i))
            ids = script.enemies(i)
            row.fields["enemies"] = ids
            row.links = [("enemy", "monsters", n) for n in dict.fromkeys(ids)]
            if not self.game.gba:
                row.fields["positions"] = [(p >> 4, p & 15) for p in self.game.rom.row("formation_positions", i)]
            rows.append(row)
        return rows

    def _rows_encounter_groups(self):
        users, rows = defaultdict(list), []
        for row in self.rows("world_encounters"):
            for _label, _table, group in row.links:
                if row.fields["world"] not in users[group]:
                    users[group].append(row.fields["world"])
        for number in self.game.map_numbers:
            found = self.game.encounters(number)
            if found and found[0]:
                users[found[0]].append(number)
        for i in range(256):
            row = self._row("encounter_groups", i)
            row.fields["maps"] = users.get(i, [])
            row.name = " / ".join(dict.fromkeys(self.name("formations", n) for _l, _t, n in row.links))
            rows.append(row)
        return rows

    def _rows_world_encounters(self):
        """Areas of 32 x 32 tiles; the last kind of terrain is the sea."""
        rows = []
        for i in range(192):
            fields, links = self.fields("world_groups", i)
            rate = self.game.rom.row("world_rates", i)[0]
            place = {"world": i // 64, "x": i % 8 * 32, "y": i // 8 % 8 * 32}
            rows.append(Row(i, f"World {i // 64 + 1}, {place['x']},{place['y']}", body=self._raw("world_groups", i),
                            fields={**place, **fields, "rates": [rate >> s & 3 for s in (6, 4, 2, 0)]}, links=links))
        return rows

    def _rows_event_battles(self):
        count = self.game.rom.table("event_battles")[2]
        return [self._row("event_battles", i, self.game.script.battle(i)) for i in range(count)]

    # ------------------------------------------------------------- items
    def _price(self, key, i):
        """``digits * 10 ** exponent`` on SNES; Advance stores numbers."""
        rom = self.game.rom
        if self.game.gba:
            table = self.schema["gba_only"][key]
            return rom.u(int(table["at"], 16) + table["record"] * i, 4 if key == "item_prices" else 2)
        exponent, digits = rom.row(key, i)
        return digits * 10 ** (exponent & 7)

    def _rows_items(self):
        parts, rows = (("weapons", 0, 128), ("armour", 128, 96), ("consumables", 224, 32)), []
        for i, name in enumerate(self.game.rom.names("items")):
            part = next(((k, i - first) for k, first, count in parts if first <= i < first + count), None)
            fields = {"kind": part[0] if part else "other"}
            if i < 256:
                fields["price"] = self._price("item_prices", i)
            rows.append(Row(i, name, fields=fields, links=[("record", *part)] if part else []))
        return rows

    def _part(self, key, first):
        return [self._row(key, i, self.name("items", first + i)) for i in range(self.game.rom.table(key)[2])]

    def _rows_weapons(self):
        return self._part("weapons", 0)

    def _rows_armour(self):
        return self._part("armour", 128)

    def _rows_consumables(self):
        return self._part("consumables", 224)

    # ----------------------------------------------------------- actions
    def _rows_magic(self):
        rows = [self._row("magic", i, self.name("magic", i)) for i in range(256)]
        for row in rows[:128]:
            row.fields["price"] = self._price("magic_prices", row.id)
        return rows

    def _rows_other_actions(self):
        count = self.game.rom.table("other_actions")[2]
        return [self._row("other_actions", i, self.name("other_actions", i)) for i in range(count)]

    def _rows_command_actions(self):
        return [self._row("command_actions", i, self.name("command_actions", i))
                for i in range(self.game.rom.table("command_actions")[2])]

    # -------------------------------------------------------------- jobs
    def _rows_jobs(self):
        rom, rows, first = self.game.rom, [], 0
        for i in range(rom.table("job_stats")[2]):
            row = self._row("job_stats", i, self.name("jobs", i))
            commands, links = self.fields("job_commands", i)
            row.fields.update(commands=list(commands.values()), equipment=self.fields("job_equipment", i)[0]["types"],
                              innate=self.fields("job_innate", i)[0]["bits"])
            row.links += [("command", t, n) for _l, t, n in links]
            if i < rom.table("abp_counts")[2]:
                learned = [self.fields("abp_lists", first + k)[0] for k in range(rom.row("abp_counts", i)[0])]
                first += len(learned)
                row.fields["abilities"] = [f"{x['abp']} ABP: {self.name('abilities', x['ability'])}" for x in learned]
                row.links += [(f"level {k}, {x['abp']} ABP", "abilities", x["ability"]) for k, x in enumerate(learned, 1)]
            rows.append(row)
        return rows

    def _rows_abilities(self):
        script = self.game.script
        rows = [Row(i, script.ability(i), fields={"kind": "command"}, links=[("action", "command_actions", i)])
                for i in range(self.game.rom.table("command_actions")[2])]
        passive = len(self.game.rom.names("passives"))
        return rows + [Row(128 + i, script.ability(128 + i), fields={"kind": "passive"}) for i in range(passive)]

    # ------------------------------------------------------------- world
    def _rows_shops(self):
        rows = []
        for i in range(64):
            row = self._row("shops", i)
            kind = SHOPS.get(row.fields["kind"] & 7, "?")
            goods = [n for n in row.fields["goods"] if n]
            table = "magic" if kind == "magic" else "items"
            row.fields.update(kind=Named(row.fields["kind"], kind), goods=[self.name(table, n) or n for n in goods])
            row.name = f"{kind}: " + ", ".join(map(str, row.fields["goods"])) if goods else ""
            row.links = [("sells", table, n) for n in goods]
            rows.append(row)
        return rows

    def _rows_chests(self):
        rows = {}
        for number in self.game.map_numbers:
            for chest in self.game.objects(number)["chests"]:
                if chest["number"] in rows:                # two forms of a map can share their chests
                    rows[chest["number"]].fields["map"].append(number)
                    continue
                links = []
                if chest["what"] == "gil":
                    text = f"{chest['id']} gil"
                else:
                    text = self.name(chest["what"], chest["id"]) or f"{chest['what']} {chest['id']}"
                    links.append(("holds", chest["what"], chest["id"]))
                fields = {"map": [number], "x": chest["x"], "y": chest["y"], "what": text}
                if "battle" in chest:
                    fields["battle"] = chest["battle"]
                    links.append(("fight first", "event_battles", chest["battle"]))
                rows[chest["number"]] = Row(chest["number"], text, self.game.place(number), body=bytes(chest["raw"]), fields=fields, links=links)
        return [rows[i] for i in sorted(rows)]

    def _rows_levels(self):
        rom, rows = self.game.rom, []
        for i in range(99):
            if self.game.gba:
                at = int(self.schema["gba_only"]["level_table"]["at"], 16) + 8 * i
                exp, hp, mp = rom.u(at, 4), rom.u(at + 4), rom.u(at + 6)
            else:
                exp, hp, mp = (int.from_bytes(bytes(rom.row(k, i)), "little") for k in ("exp", "hp", "mp"))
            rows.append(Row(i + 1, f"level {i + 1}", fields={"exp": exp, "hp": hp, "mp": mp}))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number in self.game.map_numbers:
            fields = self.game.header(number)
            rows.append(Row(number, self.game.place(number), body=bytes(self.game.rom.header(number)), fields=fields))
        return rows

    def engine_view(self, key, row):
        return []
