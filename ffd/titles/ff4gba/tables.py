"""Data Browser tables of Final Fantasy IV Advance, from FFSentinel's ``ff4_gba.json``."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List, Tuple

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Bits, Choice
from .data import ADDED, WORLDS

SCHOOLS = ("white", "black", "summon", "ninjutsu")
#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "exp", "gil", "attack", "defence", "magic_defence", "weak", "race", "drops"]),
    "formations": ("Formations", ["enemies", "background", "flags", "flags_2"]),
    "encounter_groups": ("Encounters of the maps", ["formations", "rate"]),
    "world_encounters": ("Encounters of the worlds", ["world", "x", "y", "rate", "formations"]),
    "items": ("Items", ["kind", "price", "attack", "hit", "defence", "evasion", "element", "status", "effect"]),
    "spells": ("Spells and actions", ["mp", "power", "hit", "element", "status", "targets", "casting_time", "learned"]),
    "commands": ("Commands", []),
    "characters": ("Members", ["level", "hp", "mp", "strength", "agility", "vitality", "wisdom", "will", "right", "left", "head", "body", "arms"]),
    "learned": ("Spells learned", ["member", "school", "level", "spell"]),
    "levels": ("Levels", ["member", "level", "exp", "hp", "mp", "strength", "agility", "vitality", "wisdom", "will"]),
    "shops": ("Shops", ["kind", "goods", "places"]),
    "chests": ("Chests", ["map", "x", "y", "what", "battle", "flag"]),
    "ruins": ("Floors of the added dungeons", ["dungeon", "floor", "maps"]),
    "map_headers": ("Map headers", ["look", "layout", "floor", "flags", "script", "snes_map"]),
}
#: browser table -> tables of the schema whose rows it joins; a record's bytes are theirs, one behind the other
SOURCE = {"monsters": ("monsters", "monster_drops", "monster_elements"), "items": ("items", "equipment", "equipment_effects"), "characters": ("members",), "map_headers": ("maps",)}
#: field of the schema -> name that the other editions of the game use
RENAMED = {"monsters": {"attack_multiplier": "attack_blows", "defence_multiplier": "defence_blocks", "magic_defence_multiplier": "magic_blocks", "magic_defence_chance": "magic_chance"},
           "items": {"spell": "effect"}, "characters": {"right_hand": "right", "left_hand": "left"}}
#: fields that others are made of
HIDDEN = {"monsters": ("slowest", "fastest", "common", "uncommon", "rare", "rarest"), "items": ("value", "byte_2", "byte_3", "byte_4", "who")}
#: table -> field -> fields of the schema that it is made of
MADE_OF = {"monsters": {"speed": ("slowest", "fastest"), "drops": ("common", "uncommon", "rare", "rarest")},
           "items": {"attack": ("value",), "hit": ("byte_2",), "defence": ("value",), "evasion": ("byte_2",), "magic_defence": ("byte_3",), "magic_evasion": ("byte_4",), "jobs": ("who",)}}
#: what the schema has no words for: (table, field) -> meaning
MEANING = {("monsters", "defence_chance"): "chance to dodge. 0 in every record, as already on WonderSwan Color: no monster can evade | HIGH", ("monsters", "magic_chance"): "chance to dodge a spell. 0 in every record, and the program clears the number of tries too | HIGH | 8F1DC",
           ("monsters", "drops"): "common, uncommon, rare, rarest", ("monsters", "scripts"): "script for its turns, see Script Tools | 106EA4", ("monsters", "answers"): "place in that script where its answer to a hit begins | HIGH | 10731C",
           ("monsters", "speed"): "agility is drawn between these two", ("formations", "enemies"): "each with its place on the screen, in dots | FDEB8", ("formations", "background"): "0: that of the place",
           ("encounter_groups", "formations"): "met 43, 43, 43, 43, 32, 32, 16 and 4 times in 256 | HIGH | E5598", ("encounter_groups", "rate"): "a battle at a step in so many of 256 cases | HIGH",
           ("world_encounters", "x"): "first square of the field, 32 x 32 squares", ("world_encounters", "y"): "first square of the field", ("world_encounters", "rate"): "a battle at a step in so many of 256 cases | HIGH | 4E748",
           ("items", "jobs"): "who may use it", ("items", "price"): "in a shop", ("spells", "learned"): "who learns it, and when | EE6E0", ("learned", "level"): "0: known from the start",
           ("levels", "hp"): "least and most that the level adds", ("levels", "mp"): "least and most that the level adds", ("levels", "exp"): "experience that the level takes in all",
           **{("levels", k): "at this level; from level 71 on what one of eight rows, drawn by chance, adds" for k in ("strength", "agility", "vitality", "wisdom", "will")},
           ("monsters", "byte_24"): "bit 5 of its HP in all rows that the cartridge has too: a slip of the conversion, not used", ("monsters", "boss"): "spells that do not work on bosses fail | HIGH",
           ("shops", "places"): "maps where a script opens it", ("chests", "flag"): "remembers that it is open", ("ruins", "maps"): "maps the floor may get; the program shuffles them when one enters | HIGH | 56860",
           ("map_headers", "script"): "runs on entering", ("map_headers", "snes_map"): "the same map of the Super Famicom cartridge, found by doors, chests and pictures"}


class AdvanceTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index = game, game and game.rom, {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}

    def available(self) -> bool:
        return self.game is not None

    def _sources(self, key) -> Tuple[str, ...]:
        return SOURCE.get(key, (key,) if key in ("spells", "formations") else ())

    def meaning(self, key, name) -> str:
        text = MEANING.get((key, name))
        if text or not self.game:
            return text or ""
        wanted = MADE_OF.get(key, {}).get(name) or (next((k for k, v in RENAMED.get(key, {}).items() if v == name), name),)
        for source in self._sources(key):
            for f in self.rom.tables[source][3]:
                if f[1] == wanted[0]:
                    return f"{f[1].replace('_', ' ')} | table at {self.rom.tables[source][0]:#x}, byte {f[0]}"
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        """Field -> its bytes in the joined record."""
        if self.game is None:
            return {}
        if key not in self._maps:
            own, start = {}, 0
            for source in self._sources(key):
                _at, size, _count, fields = self.rom.tables[source]
                for f in fields:
                    own.setdefault(f[1], []).extend(range(start + f[0], start + f[0] + tool("ff4_gba").SIZE[f[2]]))
                start += size
            new = RENAMED.get(key, {})
            out = {new.get(k, k): v for k, v in own.items() if k not in HIDDEN.get(key, ())}
            out.update({k: sorted(p for part in parts for p in own.get(part, ())) for k, parts in MADE_OF.get(key, {}).items()})
            self._maps[key] = out
        return self._maps[key]

    # ----------------------------------------------------------- reading
    def fields(self, table, i) -> Tuple[dict, list]:
        """(fields, links) of row ``i`` of a table of the schema."""
        rom, out, links = self.rom, {}, []
        for f in rom.tables[table][3]:
            value, kind = rom.row(table, i)[f[1]], f[3] if len(f) > 3 else None
            if kind in rom.d["bits"]:
                names = rom.d["bits"][kind]
                names = names if isinstance(names, list) else [names.get(str(k), f"bit {k}") for k in range(max(map(int, names)) + 1)]
                value = Bits(value, [n or f"bit {k}" for k, n in enumerate(names)])
            elif kind in rom.d["kinds"]:
                words = rom.d["kinds"][kind]
                value = Choice(value, words if isinstance(words, dict) else dict(zip(map(str, range(len(words))), words)))
            elif kind in ("items", "spells", "monsters", "formations"):
                if value and self.name(kind, value):
                    links.append((f[1].replace("_", " "), kind, value))
                value = Named(value, self.name(kind, value))
            out[f[1]] = value
        return out, links

    def _body(self, table, i) -> bytes:
        at, size, count, _fields = self.rom.tables[table]
        return bytes(self.rom.b[at + size * i:at + size * (i + 1)]) if i is not None and i < count else bytes(size)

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
        if key == "formations":
            found = Counter(self.name("monsters", n) for n in self.enemies(i)) if i < self.rom.count(key) else {}
            return ", ".join(f"{n} x{c}" if c > 1 else n for n, c in found.items())
        if key in ("monsters", "items", "spells"):
            return self.rom.name(key, i) or ""
        if key == "commands":
            return self.rom.name(key, i) if i < 43 else ""
        if key == "characters":
            return self.rom.d["bits"]["member"][i] if i < 14 else "Golbez" if i == 14 else ""
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def named(self, key, i) -> Named:
        return Named(i, self.name(key, i))

    def _joined(self, key, i, rows) -> Tuple[bytes, dict, list]:
        """(bytes, fields, links) of the rows ``rows`` of the tables behind ``key``."""
        body, fields, links = b"", {}, []
        for source, k in zip(SOURCE.get(key, (key,)), rows):
            body += self._body(source, k)
            if k is not None:
                more, found = self.fields(source, k)
                fields.update(more)
                links += found
        new = RENAMED.get(key, {})
        return body, {new.get(k, k): v for k, v in fields.items()}, links

    def help(self, kind, i) -> str:
        return " ".join(self.game.words(self.rom.d["text"]["names"][kind] + i).split())

    # ---------------------------------------------------------- battles
    def _rows_monsters(self):
        rows = []
        for i in range(self.rom.count("monsters")):
            body, f, links = self._joined("monsters", i, (i, i, i))
            drops = [f[k] for k in ("common", "uncommon", "rare", "rarest")]
            fields = {**{k: v for k, v in f.items() if k not in HIDDEN["monsters"]}, "speed": (f["slowest"], f["fastest"]), "drops": drops if f["drop_chance"] else [],
                      "scripts": self.rom.row("monster_scripts", i)["script"], "answers": self.rom.row("monster_reactions", i)["place"] if self.rom.row("monster_reactions", i)["script"] else ""}
            links = [("drops", "items", int(n)) for n in dict.fromkeys(drops) if n and f["drop_chance"]]
            rows.append(Row(i, self.name("monsters", i), body=body, fields=fields, links=links))
        return rows

    def enemies(self, formation: int) -> List[int]:
        """Monster numbers of a formation, one for each monster that takes part."""
        return [e[0] for e in self.rom.formation(formation)]

    def _rows_formations(self):
        rows = []
        for i in range(self.rom.count("formations")):
            body, fields, _links = self._joined("formations", i, (i,))
            found = self.rom.formation(i)
            fields = {"enemies": [self.named("monsters", e[0]) for e in found], "places": [(e[1], e[2]) for e in found], "groups": [e[3] for e in found], **fields}
            rows.append(Row(i, self.name("formations", i), body=body, fields=fields, links=[("enemy", "monsters", n) for n in dict.fromkeys(e[0] for e in found)]))
        return rows

    def _met(self, ids) -> dict:
        return {"formations": [self.named("formations", n) for n in ids]}

    @staticmethod
    def _meets(ids) -> list:
        return [("met", "formations", n) for n in dict.fromkeys(ids)]

    def _rows_encounter_groups(self):
        """One record for each map with battles by chance; its number is that of the map."""
        rows = []
        for m in self.game.headers:
            found = self.rom.encounters(m)
            if found and any(found[:8]):
                rows.append(Row(m, self.game.place(m), body=self._bytes_of("encounters", m, 17), fields={**self._met(found[:8]), "rate": found[8]}, links=self._meets(found[:8])))
        return rows

    def _bytes_of(self, field, number, size) -> bytes:
        at = self.rom.row("maps", number)[field] - 0x8000000
        return bytes(self.rom.b[at:at + size])

    def _rows_world_encounters(self):
        rows = []
        for world, (table, dx, dy, columns) in self.rom.AREAS.items():
            for i in range(self.rom.count(table)):
                ids = list(self.rom.row(table, i).values())
                x, y = (32 * (i % columns) + dx) % (32 * columns), (32 * (i // columns) + dy) % (32 * columns)
                rate = self.rom.row("rates_overworld", i)["rate"] if world == 0 else 8
                name = " / ".join(filter(None, dict.fromkeys(self.name("formations", n) for n in ids if n)))
                rows.append(Row(100 * world + i, name, body=self._body(table, i), fields={"world": WORLDS[world], "x": x, "y": y, "rate": rate, **self._met(ids)}, links=self._meets(ids)))
        return rows

    # ------------------------------------------------------------ things
    def _rows_items(self):
        rows = []
        for i in range(self.rom.count("items")):
            own = self.rom.equipment_row(i)
            body, f, links = self._joined("items", i, (i, own, i))
            if own is not None:
                weapon = 0 < f["kind"] < 19
                values = (f["value"], f["byte_2"], f["byte_3"], f["byte_4"])
                f.update(zip(("attack", "hit", "weapon_3", "weapon_4") if weapon else ("defence", "evasion", "magic_defence", "magic_evasion"), values))
                f["jobs"] = f["who"]
            fields = {k: v for k, v in f.items() if k not in HIDDEN["items"]}
            rows.append(Row(i, self.name("items", i), desc=self.help("item_help", i), body=body, fields=fields, links=links))
        return rows

    def _rows_spells(self):
        who, rows = defaultdict(list), []
        for member, _school, level, spell in self.learners():
            who[spell].append(f"{self.name('characters', member)}{f' at {level}' if level else ''}")
        for i in range(self.rom.count("spells")):
            body, fields, links = self._joined("spells", i, (i,))
            rows.append(Row(i, self.name("spells", i), desc=self.help("spell_help", i) if i < 72 else "", body=body, fields={**fields, "learned": who.get(i, [])}, links=links))
        return rows

    def _rows_commands(self):
        return [Row(i, self.name("commands", i)) for i in range(43)]

    # ----------------------------------------------------------- members
    def learners(self):
        """[(member, list, level, spell)]; level 0: known from the start."""
        out = []
        for member in range(14):
            for k, (known, later) in self.rom.lists(member).items():
                out += [(member, k, 0, spell) for spell in known] + [(member, k, level, spell) for level, spell in later]
        return out

    def _rows_learned(self):
        rows = {}
        for member, k, level, spell in self.learners():
            who, name = self.name("characters", member), self.name("spells", spell)
            rows.setdefault(256 * member + spell, Row(256 * member + spell, f"{who}: {name}", body=bytes((level, spell)), fields={"member": who, "school": SCHOOLS[k], "level": level, "spell": Named(spell, name)},
                                                      links=[("spell", "spells", spell), ("member", "characters", member)]))
        return list(rows.values())

    def _rows_characters(self):
        rows = []
        for i in range(self.rom.count("members")):
            body, fields, links = self._joined("characters", i, (i,))
            rows.append(Row(i, self.name("characters", i), body=body, fields=fields, links=links))
        return rows

    def _rows_levels(self):
        rows = []
        for member in range(14):
            who = self.name("characters", member)
            for level, hp, more_hp, mp, more_mp, exp, *stats in self.rom.levels(member):
                title = f"{who}, level {level}"
                rows.append(Row(100 * member + level, title, fields={"member": who, "level": level, "exp": exp, "hp": (hp, more_hp), "mp": (mp, more_mp),
                                                                      **dict(zip(("strength", "agility", "vitality", "wisdom", "will"), stats))}, links=[("member", "characters", member)]))
        return rows

    # ------------------------------------------------------------- world
    def _places(self, op, field):
        """Argument of a script command -> places of the maps that run such a script."""
        out = defaultdict(list)
        for script, maps in self.game.callers.items():
            for _at, code, args in self.rom.script(script)[0]:
                if code == op:
                    out[args[field]] += [p for p in map(self.game.place, maps) if p and p not in out[args[field]]]
        return out

    def _rows_shops(self):
        rows, where, kinds = [], self._places(0x71, "shop"), self.rom.d["kinds"]["shop"]
        for i in range(self.rom.count("shops")):
            kind, goods = self.rom.shop(i)
            at = self.rom.at(self.rom.tables["shops"][0] + 4 * i)
            kind = kinds[kind] if kind < len(kinds) else str(kind)
            rows.append(Row(i, f"{kind}: " + ", ".join(self.name("items", n) for n in goods), body=bytes(self.rom.b[at:at + 2 * len(goods) + 2]),
                            fields={"kind": kind, "goods": [self.named("items", n) for n in goods], "places": where.get(i, [])}, links=[("sells", "items", n) for n in goods]))
        return rows

    def chest_text(self, chest) -> str:
        what = self.name("items", chest["item"]) if "item" in chest else f"{chest['gil']} gil"
        return what + (f", guarded by {self.name('formations', chest['formation'])}" if chest.get("formation") else "")

    def _rows_chests(self):
        rows = []
        for m in self.game.headers:
            for chest in self.game.objects(m)["chests"]:
                item, fight = chest.get("item"), chest.get("formation")
                links = ([("holds", "items", item)] if item is not None else []) + ([("fight", "formations", fight)] if fight else [])
                fields = {"map": m, "x": chest["x"], "y": chest["y"], "what": self.named("items", item) if item is not None else f"{chest['gil']} gil", "battle": self.named("formations", fight) if fight else "", "flag": chest["flag"]}
                rows.append(Row(chest["number"], self.chest_text(chest), self.game.place(m), fields=fields, links=links))
        return rows

    def _rows_ruins(self):
        return [Row(100 * k + floor, f"{name}, floor {floor}", fields={"dungeon": name, "floor": floor, "maps": maps}, links=[("may be", "map_headers", m) for m in maps])
                for k, name in enumerate(ADDED) for floor, maps in self.rom.ruins(k)]

    def _rows_map_headers(self):
        rows, partners = [], self.game.partners
        for m in self.game.headers:
            body, fields, links = self._joined("map_headers", m, (m,))
            fields.update(script=self.game.own_script(m) or "", snes_map=partners[m][0] if m in partners else "")
            fights = self.rom.encounters(m)
            rows.append(Row(m, self.game.place(m), body=body, fields=fields, links=links + ([("encounters", "encounter_groups", m)] if fights and any(fights[:8]) else [])))
        return rows

    def engine_view(self, key, row):
        return []
