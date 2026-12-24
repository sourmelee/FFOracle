"""Data Browser tables of Final Fantasy IV for the WonderSwan Color, from FFSentinel's ``ff4_wsc.json``.

A table here is a table of the schema, or several whose rows belong together (a monster with its speed, elements, drops and
picture; an item with what it does as equipment). Fields keep the schema's names; numbers that name something get its name.
"""
from __future__ import annotations

from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json
from ..rom_common import Named

#: table -> (label, columns)
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "exp", "gil", "attack", "defence", "magic_defence", "weak", "resists", "common", "rarest"]),
    "formations": ("Formations", ["monsters", "background", "flags"]),
    "encounters": ("Encounters", ["formations", "chance"]),
    "items": ("Items", ["kind", "price", "spell", "value", "strength", "agility", "vitality", "wisdom", "will"]),
    "spells": ("Spells", ["mp", "power", "hit", "casting_time", "element", "status", "targets"]),
    "members": ("Members at the start", ["level", "hp", "mp", "strength", "agility", "vitality", "wisdom", "will", "right_hand", "left_hand", "head", "body", "arms"]),
    "levels": ("Levels", ["member", "level", "hp", "mp", "exp", "strength", "agility", "vitality", "wisdom", "will"]),
    "learned": ("Spells known and learnt", ["member", "list", "known", "learnt"]),
    "shops": ("Shops", ["kind", "goods"]),
    "chests": ("Chests", ["holds", "map", "x", "y", "flag"]),
    "map_headers": ("Map headers", ["look", "layout", "floor", "flags", "encounters"]),
}
#: browser table -> tables of the schema whose rows it joins, one behind the other in a record's bytes
SOURCE = {"monsters": ("monsters", "monster_speed", "monster_elements", "monster_drops", "monster_pictures"), "items": ("items", "equipment", "equipment_effects"),
          "spells": ("spells",), "members": ("members",), "map_headers": ("maps",)}
EQUIPMENT = 176                            # items below this have a row of equipment
SIZE = {"u8": 1, "i8": 1, "u16": 2, "u32": 4, "i32": 4, "far": 4}
WORLD_TABLES = (("encounters_overworld", "Overworld"), ("encounters_underworld", "Underworld"), ("encounters_moon", "Moon"))
ITEMS = ("common", "uncommon", "rare", "rarest", "right_hand", "left_hand", "head", "body", "arms")
SPELLS = ("spell",)


class WscTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index = game, game and game.rom, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}
        self.schema = load_json("data/ff4_wsc.json")

    def available(self) -> bool:
        return self.game is not None

    def meaning(self, key, name) -> str:
        for source in SOURCE.get(key, ()):
            table = self.schema["tables"][source]
            if any(f[1] == name for f in table["fields"]):
                return f"table {source} at {table['at']}, rows of {table['size']} bytes"
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            out, start = {}, 0
            for source in SOURCE.get(key, ()):
                table = self.schema["tables"][source]
                for at, name, code in table["fields"]:
                    out.setdefault(name, []).extend(range(start + at, start + at + SIZE[code]))
                start += table["size"]
            self._maps[key] = out
        return self._maps[key]

    def _body(self, table, i) -> bytes:
        t = self.schema["tables"][table]
        at = int(t["at"], 16) + t["size"] * i
        return bytes(self.rom.b[at:at + t["size"]])

    def fields(self, table, i) -> dict:
        """Row ``i`` of a table of the schema with names put to items and spells."""
        out = self.rom.row(table, i)
        for name, value in out.items():
            if name in ITEMS and value not in (0, 0xFF):
                out[name] = Named(value, self.game.item(value))
            elif name in SPELLS and value:
                out[name] = Named(value, self.name("spells", value))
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

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        rom = self.rom
        if key == "monsters":
            return rom.name("monsters", i) if 0 <= i < 224 else ""
        if key == "items":
            return self.game.item(i)
        if key == "spells":
            return rom.name("spells", i) if 0 <= i < 173 else ""
        if key == "formations":
            found = rom.formation(i) if 0 <= i < 512 else None
            if not found:
                return ""
            count = {}
            for _group, monster, _x, _y in found[3]:
                count[monster] = count.get(monster, 0) + 1
            return ", ".join(f"{self.name('monsters', m)} x{n}" for m, n in count.items())
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def _rows_monsters(self):
        rows = []
        for i in range(224):
            fields = {}
            for source in SOURCE["monsters"]:
                fields.update(self.fields(source, i))
            links = [("drop", "items", int(fields[k])) for k in ("common", "uncommon", "rare", "rarest") if isinstance(fields[k], Named)]
            rows.append(Row(i, self.name("monsters", i), body=b"".join(self._body(s, i) for s in SOURCE["monsters"]), fields=fields, links=list(dict.fromkeys(links))))
        return rows

    def _rows_formations(self):
        rows = []
        for i in range(512):
            found = self.rom.formation(i)
            if not found:
                continue
            background, flags, more, monsters, length = found
            at = 0xF0000 + self.rom.u(self.rom.FORMATIONS + 2 * i)
            fields = {"monsters": [Named(m, f"{self.name('monsters', m)} at {x},{y}") for _g, m, x, y in monsters], "background": background, "flags": f"{flags:04X}", "more_flags": f"{more:02X}"}
            fields["at"] = f"{at:06X}, {length} bytes"
            rows.append(Row(i, self.name("formations", i), fields=fields,
                            links=[("monster", "monsters", m) for m in dict.fromkeys(m for _g, m, _x, _y in monsters) if m < 224]))
        return rows

    def _met(self, numbers):
        return [Named(f, self.name("formations", f)) for f in numbers]

    def _rows_encounters(self):
        rows, rom = [], self.rom
        for number in self.game.headers:
            found = rom.encounters(number)
            if found:
                fields = {"formations": self._met(found[:8]), "chance": found[8], "where": self.game.place(number)}
                rows.append(Row(number, f"map {number} {self.game.place(number)}".rstrip(), fields=fields,
                                links=[("map", "map_headers", number), *(("met", "formations", f) for f in dict.fromkeys(found[:8]) if self.rom.formation(f))]))
        base = 2000
        for table, world in WORLD_TABLES:
            for i in range(rom.count(table)):
                numbers = list(rom.row(table, i).values())
                fields = {"formations": self._met(numbers), "where": world}
                if table == "encounters_overworld":
                    fields["chance"] = rom.row("rates_overworld", i)["rate"]
                rows.append(Row(base + i, f"{world}, part {i}", fields=fields,
                                links=[("met", "formations", f) for f in dict.fromkeys(numbers) if self.rom.formation(f)]))
            base += 100
        return rows

    def _rows_items(self):
        rows = []
        for i in range(self.rom.count("items")):
            fields, body = self.fields("items", i), self._body("items", i)
            fields["handler"] = f"{fields['handler']:08X}"
            fields["flags"] = f"{fields['flags']:04X}"
            links = [("casts", "spells", int(fields["spell"]))] if isinstance(fields["spell"], Named) and int(fields["spell"]) < self.rom.count("spells") else []
            if i < EQUIPMENT:
                fields.update(self.fields("equipment", i))
                more = self.fields("equipment_effects", i)
                fields.update(effect_element=more["element"], effect_status=f"{more['status']:08X}", effect_race=more["race"], effect_flags=more["flags"], who=f"{fields['who']:04X}")
                body += self._body("equipment", i) + self._body("equipment_effects", i)
            rows.append(Row(i, self.game.item(i), body=body, fields=fields, links=links))
        return rows

    def _rows_spells(self):
        rows = []
        for i in range(self.rom.count("spells")):
            fields = self.rom.row("spells", i)
            fields["status"] = f"{fields['status']:08X}"
            rows.append(Row(i, self.name("spells", i) or f"spell {i}", body=self._body("spells", i), fields=fields))
        return rows

    def _rows_members(self):
        return [Row(i, f"member {i}", body=self._body("members", i), fields=self.fields("members", i),
                    links=[(k.replace("_", " "), "items", int(v)) for k, v in self.fields("members", i).items() if isinstance(v, Named)]) for i in range(self.rom.count("members"))]

    def _rows_levels(self):
        rows = []
        for member in range(14):
            for level, hp, hp_most, mp, mp_most, exp, *stats in self.rom.levels(member):
                fields = {"member": member, "level": level, "hp": f"{hp} to {hp_most}", "mp": f"{mp} to {mp_most}", "exp": exp,
                          **dict(zip(("strength", "agility", "vitality", "wisdom", "will"), stats))}
                rows.append(Row(100 * member + level, f"member {member}, level {level}", fields=fields, links=[("member", "members", member)]))
        return rows

    def _rows_learned(self):
        rows = []
        for member in range(14):
            for k, (known, learnt) in self.rom.lists(member).items():
                fields = {"member": member, "list": k, "known": [Named(s, self.name("spells", s)) for s in known],
                          "learnt": [f"level {level}: {self.name('spells', s)}" for level, s in learnt]}
                rows.append(Row(4 * member + k, f"member {member}, list {k}", fields=fields,
                                links=[("member", "members", member), *(("spell", "spells", s) for s in dict.fromkeys([*known, *(s for _l, s in learnt)]) if s < 176)]))
        return rows

    def _rows_shops(self):
        rows = []
        for i in range(40):
            kind, goods = self.rom.shop(i)
            named = [Named(x, self.game.item(x)) for x in goods]
            rows.append(Row(i, ", ".join(n.text for n in named[:3]) + (" ..." if len(named) > 3 else ""), fields={"kind": kind, "goods": named},
                            links=[("sells", "items", x) for x in dict.fromkeys(goods) if x < self.rom.count("items")]))
        return rows

    def _rows_chests(self):
        rows = []
        for number in self.game.headers:
            for c in self.game.objects(number)["chests"]:
                fields = {"holds": self.game.chest(c), "map": Named(number, self.game.place(number)), "x": c["x"], "y": c["y"], "flag": c["flag"], "item": c["item"], "value": c["value"],
                          "square_when_open": c["open"], "layer": c["layer"]}
                rows.append(Row(len(rows), self.game.chest(c), fields=fields,
                                links=[("map", "map_headers", number)] + [("item", "items", c["item"])] * (c["item"] < self.rom.count("items"))))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number, head in self.game.headers.items():
            fields = dict(head)
            fields.update(layout=f"{head['layout']:X}", floor=f"{head['floor']:X}", flags=f"{head['flags']:04X}", size="{} x {}".format(*self.game.size(number)))
            rows.append(Row(number, self.game.place(number), body=self._body("maps", number), fields=fields,
                            links=[("encounters", "encounters", number)] * bool(self.rom.encounters(number))))
        return rows

    def engine_view(self, key, row):
        return []
