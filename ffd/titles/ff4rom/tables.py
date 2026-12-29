"""Data Browser tables of Final Fantasy IV for SNES, from FFSentinel's ``ff4_snes.json``."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..rom_common import Named
from ..schema_tables import Bits, Choice
from .data import MAPS, MOON, WORLDS

WEAPONS, GEAR, USED = 97, 176, 224                 # items below: weapons, armour, things with an effect in battle; behind them key items
LOWER = 256                                        # what is added to a formation below the ground and on the Moon
#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "exp", "gil", "attack", "defence", "magic_defence", "weak", "race", "drops"]),
    "formations": ("Formations", ["enemies", "flags", "flags_2", "song", "reward"]),
    "encounter_groups": ("Encounter groups of maps", ["formations", "maps"]),
    "encounter_groups_world": ("Encounter groups of worlds", ["formations", "maps"]),
    "world_encounters": ("Encounters of the worlds", ["world", "x", "y", "group", "rate"]),
    "items": ("Items", ["kind", "price", "attack", "hit", "defence", "evasion", "element", "status", "effect"]),
    "spells": ("Spells and actions", ["school", "mp", "power", "hit", "effect", "element", "status", "targets", "casting_time"]),
    "commands": ("Commands", ["members"]),
    "characters": ("Members", ["job", "level", "hp", "mp", "commands", "right", "left", "head", "body", "arms"]),
    "learned": ("Spells learned", ["member", "school", "level", "spell"]),
    "levels": ("Levels", ["member", "level", "exp", "hp", "mp", "strength", "agility", "vitality", "wisdom", "will"]),
    "shops": ("Shops", ["kind", "goods", "places"]),
    "inns": ("Inns", ["gil", "places"]),
    "chests": ("Chests", ["map", "x", "y", "what", "battle"]),
    "equip_sets": ("Who may use what", ["jobs", "items"]),
    "element_status": ("Elements and statuses", ["element", "status"]),
    "map_headers": ("Map headers", ["place", "tileset", "palette", "battle_background", "song", "layout", "layout_2"]),
}
#: browser table -> tables of the schema that hold its records, where the names differ
SOURCE = {"items": ("weapons", "armour", "item_effects"), "characters": ("members", "member_equipment"), "map_headers": ("maps",), "chests": ("map_triggers",),
          "commands": ("command_names",), "learned": ("spell_lists",), "levels": ("growth",), "monsters": ("monster_records",),
          "world_encounters": ("encounter_group_overworld", "encounter_group_underworld", "encounter_group_moon")}
#: a reference in the schema -> table of the browser
REFERENCES = {"item_names": "items", "spells": "spells", "command_names": "commands", "encounter_groups_world": "encounter_groups_world"}
#: bytes of a monster record: ten that every monster has, then what the tenth announces, here always at the same place
MONSTER = {"level": [0], "boss": [0], "hp": [1, 2], "attack": [3], "attack_blows": [3], "attack_chance": [3], "defence": [4], "defence_blocks": [4], "defence_chance": [4],
           "magic_defence": [5], "magic_blocks": [5], "magic_chance": [5], "speed": [6], "drops": [7], "drop_chance": [7], "scripts": [8], "more": [9],
           "attack_element": [10], "attack_status": [11, 12], "resists": [13], "immune": [14, 15], "weak": [16], "magic_power": [17], "race": [18], "answers": [19]}
#: tables whose bytes the schema does not describe field by field: field -> its bytes
BYTES = {"monsters": MONSTER, "chests": {"x": [0], "y": [1], "what": [3, 4], "battle": [3]}, "learned": {"level": [0], "spell": [1]}, "levels": {}, "commands": {},
         "shops": {"goods": list(range(8))}, "encounter_groups": {"formations": list(range(8))}, "encounter_groups_world": {"formations": list(range(8))}}
#: fields the browser adds: (table, field) -> meaning
ADDED = {("monsters", "level"): "low seven bits; what it can steal and be stolen from, and its nerve, come from it | HIGH | 03/9029",
         ("monsters", "boss"): "top bit of the level: no surprise, and spells marked so fail | HIGH | 03/901E, D115", ("monsters", "hp"): "HIGH | 03/9032",
         ("monsters", "attack_element"): "element of its blow | HIGH | 03/90FF", ("monsters", "immune"): "statuses that never take hold | HIGH | 03/9128",
         ("monsters", "magic_defence"): "taken off each hit of a spell; 255 stops every one | HIGH", ("monsters", "magic_power"): "wisdom and will | HIGH | 03/915A",
         ("monsters", "race"): "what weapons are strong against and armour protects from | HIGH | 03/9171",
         ("monsters", "attack"): "strength of the blow, from the row of the statistics table that byte 3 names | HIGH | 03/9489",
         ("monsters", "attack_blows"): "how many blows | HIGH | 03/C489", ("monsters", "attack_chance"): "chance of each blow to hit, per cent | HIGH | 03/C489",
         ("monsters", "defence"): "taken off each blow | HIGH", ("monsters", "defence_blocks"): "how many blows it can dodge | HIGH",
         ("monsters", "defence_chance"): "chance to dodge. Never used: the loader stores it where the defence goes right after it | HIGH | 03/90C1",
         ("monsters", "magic_blocks"): "how many hits of a spell it can dodge | HIGH",
         ("monsters", "magic_chance"): "chance to dodge a spell. Never used, for the same reason | HIGH | 03/90D9",
         ("monsters", "speed"): "agility is drawn between these two | HIGH | 03/905F", ("monsters", "drops"): "taken 128, 80, 44 and 4 times in 256; the first one is what Steal gets | HIGH | 03/ED35",
         ("monsters", "drop_chance"): "whether it leaves anything | HIGH | 03/ECE8", ("monsters", "exp"): "shared by the living members | HIGH | 03/ECA0",
         ("monsters", "gil"): "HIGH | 03/ECCC", ("monsters", "scripts"): "set of scripts for its turns, see Script Tools | HIGH | 03/9198",
         ("monsters", "answers"): "set of scripts that answer what was done to it | HIGH", ("monsters", "more"): "which bytes follow: 80 element and status of its blow, 40 resistance and immunity, 20 weakness, 10 magic power, 08 race, 04 answers | HIGH | 03/8FCA",
         ("monsters", "resists"): "half damage; with absorbs it is healed, with immune nothing happens | HIGH | 03/E100, 911B", ("monsters", "weak"): "twice the damage, four times with double; whatever is weak to air floats | HIGH | 03/E133, 9137", ("monsters", "attack_status"): "never on bosses or the immune | HIGH",
         ("formations", "enemies"): "up to three kinds; two bits each say how many | HIGH | 03/813B", ("formations", "places"): "x, y of each, in steps of 8 dots | HIGH | 02/8776",
         ("formations", "song"): "bits 2 and 3 of the second flags | HIGH | 03/8219", ("formations", "reward"): "0: no experience, gil or items; 12 formations | HIGH | 03/A05C",
         ("encounter_groups", "formations"): "met 43, 43, 43, 43, 32, 32, 16 and 4 times in 256 | HIGH | 00/8D21", ("encounter_groups", "maps"): "maps that use the group | HIGH | 00/8C93",
         ("encounter_groups_world", "formations"): "met 43, 43, 43, 43, 32, 32, 16 and 4 times in 256 | HIGH | 00/8D21", ("encounter_groups_world", "maps"): "worlds that use the group | HIGH",
         ("world_encounters", "x"): "first tile of the square, 32 x 32 tiles", ("world_encounters", "y"): "first tile of the square",
         ("world_encounters", "rate"): "a battle at a step in so many of 256 cases | HIGH | 00/8BA4",
         ("items", "kind"): "from the picture in front of the name, else from the number", ("items", "price"): "in a shop | HIGH | 01/C4E3",
         ("items", "spell_hits"): "how many hits its spell has when it is used | HIGH | 03/EBE3", ("items", "jobs"): "who may use it | HIGH | 01/C287",
         ("items", "bonus"): "to these statistics; some also lower the others | HIGH | 03/98A0", ("spells", "school"): "from the picture in front of the name", ("spells", "learned"): "who learns it, and when | HIGH | 03/F0B7",
         ("commands", "members"): "HIGH | 03/8B99", ("characters", "commands"): "Change and Parry are added to every list | HIGH | 03/8B99",
         ("learned", "level"): "0: known from the start | HIGH | 03/F108, 15/C246", ("levels", "level"): "the level that is reached; above 70 one of eight rows is drawn, HP, MP and experience stay as at 70 | HIGH | 03/EF20",
         ("levels", "exp"): "what this level takes | HIGH | 03/EF6A", ("levels", "hp"): "and up to an eighth more at random | HIGH | 03/F0CD", ("levels", "mp"): "and up to an eighth more at random | HIGH | 03/F0CD",
         ("shops", "places"): "maps where an event opens it | HIGH", ("inns", "places"): "maps where an event asks for it | HIGH", ("chests", "battle"): "formation fought first | HIGH",
         ("equip_sets", "items"): "items that name the set | HIGH", ("map_headers", "place"): "name the game shows", ("shops", "goods"): "HIGH | 01/C4B0"}
SCHOOLS = ("white", "black", "summon")


class RomTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.rom, self._rows, self._maps, self._emaps, self._index, self._names = game, game and game.rom, {}, {}, {}, {}, {}
        self.schema = self.rom.schema if game else {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}

    def available(self) -> bool:
        return self.game is not None

    def _sources(self, key):
        return SOURCE.get(key, (key,))

    def meaning(self, key, name):
        text = ADDED.get((key, name))
        if text or not self.game:
            return text or ""
        for source in self._sources(key):
            table = self.schema["tables"].get(source, {})
            field = next((f for f in table.get("fields", ()) if f["name"] == name or name in ("element", "status") and f["name"] == "element_status"), None)
            if field is not None:
                return " | ".join(filter(None, (field.get("note") or name.replace("_", " "), f"read at {table['read_at']}", f"table at {self.rom.table(source)[0]:#x}")))
        return ""

    # ----------------------------------------------------------- reading
    def byte_map(self, key) -> Dict[str, List[int]]:
        if self.game is None or key in BYTES:
            return BYTES.get(key, {})
        if key not in self._maps:
            out = self._maps[key] = {}
            for source in self._sources(key)[:3 if key == "items" else 1]:
                for f in self.schema["tables"][source].get("fields", ()):
                    places = list(range(f["at"], f["at"] + int(f["type"][1:]) // 8))
                    for name in {"element_status": ("element", "status"), "who": ("jobs",), "bonus_to": ("bonus",)}.get(f["name"], (f["name"],)):
                        out[name] = sorted({*out.get(name, ()), *places})
            out.update({"formations": {"enemies": [1, 2, 3, 4], "song": [6]}, "map_headers": {"place": [11]}}.get(key, {}))
        return self._maps[key]

    def fields(self, table, i):
        """(fields, links) of record ``i`` as the schema describes them."""
        raw, out, links = self.rom.fields(table, i), {}, []
        for f in self.schema["tables"][table].get("fields", ()):
            name, value, ref = f["name"], raw[f["name"]], f.get("ref")
            if ref == "element_status":
                element, status = self._element_status(value)
                out.update(element=element, status=status)
                if value and value < self.rom.table(ref)[2]:
                    links.append(("element and status", ref, value))
                continue
            if ref == "equip_sets":
                out["jobs"] = self._jobs(value)
                links.append(("who may use it", ref, value))
                continue
            if name == "bonus_to":
                continue
            if name == "bonus":
                value = self._bonus(raw["bonus_to"], value)
            elif f.get("bits"):
                value = Bits(value, self._bit_names(f["bits"]))
            elif f.get("words"):
                value = Choice(value, f["words"] if isinstance(f["words"], dict) else self.schema["words"][f["words"]])
            elif ref in REFERENCES and value != 0xFF:
                known = self.name(REFERENCES[ref], value)
                if known and value:
                    links.append((name.replace("_", " "), REFERENCES[ref], value))
                value = Named(value, known)
            out[name] = value
        return out, links

    def _bit_names(self, kind):
        return [n or f"bit {i}" for i, n in enumerate(self.schema["bitsets"][kind])]

    def _element_status(self, row):
        """The crystal gauntlets name a row behind the table; the game reads there all the same."""
        at = self.rom.table("element_status")[0] + 3 * row
        return Bits(self.rom.b[at], self._bit_names("element")), Bits(self.rom.u(at + 1), self._bit_names("status"))

    def _jobs(self, row):
        return Bits(self.rom.fields("equip_sets", row)["jobs"], self._bit_names("job"))

    def _bonus(self, stats, row):
        change = self.rom.fields("stat_bonus", row)
        names = [n for i, n in enumerate(self.schema["bitsets"]["stats"]) if stats >> i & 1][::-1]
        if not names:
            return 0
        return Named(row, f"+{change['gain']} {', '.join(names)}" + (f", {change['loss']} the others" if change["loss"] else ""))

    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            make = getattr(self, "_rows_" + key, None)
            rows = make() if make else [self._row(key, i) for i in range(self.rom.table(key)[2])]
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    def _row(self, table, i, name=""):
        fields, links = self.fields(table, i)
        return Row(i, name, body=bytes(self.rom.row(table, i)), fields=fields, links=links)

    def name(self, key, i) -> str:
        """Name of a record without building its table."""
        if key == "formations":
            names = self._names.setdefault(key, {})
            if i not in names:
                found = Counter(self.name("monsters", n) for n in self.enemies(i)) if i < self.rom.table(key)[2] else {}
                names[i] = ", ".join(f"{n} x{c}" if c > 1 else n for n, c in found.items())
            return names[i]
        if key in ("shops", "inns", "encounter_groups", "encounter_groups_world", "equip_sets", "element_status"):
            row = self.row(key, i)
            return row.name if row else ""
        if key == "characters":
            return self.rom.member(self.rom.fields("members", i)["id"]) if i < self.rom.table("members")[2] else ""
        if key not in ("monsters", "items", "spells", "commands"):
            return ""
        names = self.rom.names(key)
        return names[i] if i < len(names) else ""

    # ---------------------------------------------------------- battles
    def _rows_monsters(self):
        return [self._monster(i) for i in range(self.rom.table("monster_records")[2])]

    def _monster(self, i):
        rom, m, flags = self.rom, self.rom.monster(i), self._bit_names
        at, _size = rom.monster_bytes(i)
        body, p = bytearray(rom.b[at:at + 10]), at + 10
        for bit, size in ((0x80, 3), (0x40, 3), (0x20, 1), (0x10, 1), (8, 1), (4, 1)):       # what is not stored is shown as zero
            body += rom.b[p:p + size] if body[9] & bit else bytes(size)
            p += size if body[9] & bit else 0
        three = lambda name, blows, chance: {name: m[name][2], blows: m[name][0], chance: m[name][1]}
        drops = [Named(n, self.name("items", n)) for n in m["drops"]] if m["drop_chance"] else []
        fields = {"level": m["level"], "boss": m["boss"], "hp": m["hp"], "exp": m["exp"], "gil": m["gil"], **three("attack", "attack_blows", "attack_chance"),
                  "attack_element": Bits(m["attack_element"], flags("element")), "attack_status": Bits(m["attack_status"], flags("status")),
                  **three("defence", "defence_blocks", "defence_chance"), **three("magic_defence", "magic_blocks", "magic_chance"),
                  "resists": Bits(m["resists"], flags("resistance")), "immune": Bits(m["immune"], flags("status")), "weak": Bits(m["weak"], flags("weakness")),
                  "magic_power": m["magic_power"], "race": Bits(m["race"], flags("race")), "speed": m["speed"],
                  "drop_chance": Choice(m["drop_chance"], {"0": "never", "1": "5 %", "2": "25 %", "3": "always"}), "drops": drops,
                  "scripts": m["scripts"], "answers": "" if m["reactions"] is None else m["reactions"], "more": m["more"] if "more" in m else body[9]}
        return Row(i, m["name"], body=bytes(body), fields=fields, links=[("drops", "items", int(n)) for n in dict.fromkeys(drops) if int(n)])

    def enemies(self, formation: int) -> List[int]:
        """Monster numbers of a formation, one for each monster that takes part."""
        r = self.rom.row("formations", formation)
        return [kind for k, kind in enumerate(r[1:4]) if kind != 0xFF for _ in range(r[4] >> 6 - 2 * k & 3)]

    def _rows_formations(self):
        rows, rom = [], self.rom
        without = {rom.u(0x9FD00 + 2 * k) for k in range(12)}
        for i in range(rom.table("formations")[2]):
            row, ids = self._row("formations", i, self.name("formations", i)), self.enemies(i)
            f = row.fields
            song = f["flags_2"] >> 2 & 3
            row.fields = {"enemies": [Named(n, self.name("monsters", n)) for n in ids], "places": [(p >> 4, p & 15) for p in rom.row("formation_places", f["places"])[:len(ids)]],
                          "flags": f["flags"], "flags_2": f["flags_2"], "song": Named(song, f"song {rom.b[0x9FF0C + song]}" if song < 3 else "the song of the map goes on"),
                          "reward": int(i not in without), "counts": f["counts"], "cursor": f["cursor"]}
            row.links = [("enemy", "monsters", n) for n in dict.fromkeys(ids)]
            rows.append(row)
        return rows

    def banks(self, monster) -> List[bool]:
        """[False]: it uses the scripts of most maps; [True]: those of the last maps on the Moon; both where it lives in both."""
        if "met" not in self._emaps:
            from .scripts import FIGHT, RomEventService
            events, found = RomEventService(self.game), {True: set(), False: set()}
            for number in self.game.map_numbers:
                met = [chest["formation"] for chest in self.game.objects(number)["chests"] if "formation" in chest]
                group = self.game.encounters(number)
                met += [n for _l, _t, n in self.row("encounter_groups", group[0]).links] if group else []
                met += [n for event in events.events(0, number)["events"] for op, _text, links in event["scripts"] if op == FIGHT for _kind, n in links]
                for n in met:
                    found[number in MOON].update(self.enemies(n))
            for row in self.rows("encounter_groups_world"):
                found[False].update(m for _l, _t, n in row.links for m in self.enemies(n))
            self._emaps["met"] = found
        return [moon for moon in (False, True) if monster in self._emaps["met"][moon]] or [False]

    def _groups(self, table, users):
        """Encounter groups; ``users``: group -> [(what uses it, below the ground or on the Moon)]."""
        rows = []
        for i in range(self.rom.table(table)[2]):
            used, body = users.get(i, []), bytes(self.rom.row(table, i))
            ids = [n + (LOWER if used and used[0][1] else 0) for n in body]                  # no group serves both halves
            name = " / ".join(filter(None, dict.fromkeys(self.name("formations", n) for n in ids))) if used else ""
            rows.append(Row(i, name, body=body, fields={"formations": [Named(n, self.name("formations", n)) for n in ids] if used else ids, "maps": [who for who, _low in used]},
                            links=[("met", "formations", n) for n in dict.fromkeys(ids)] if used else []))
        return rows

    def _rows_encounter_groups(self):
        users = defaultdict(list)
        for number in range(MAPS):
            found = self.game.encounters(number)
            if found:
                users[found[0]].append((number, number > 255))
        return self._groups("encounter_groups", users)

    def _rows_encounter_groups_world(self):
        users = defaultdict(list)
        for world, source in enumerate(SOURCE["world_encounters"]):
            for i in range(self.rom.table(source)[2]):
                group = self.rom.row(source, i)[0]
                if (WORLDS[world], world > 0) not in users[group]:
                    users[group].append((WORLDS[world], world > 0))
        return self._groups("encounter_groups_world", users)

    def _rows_world_encounters(self):
        rows = []
        for world, (source, wide) in enumerate(zip(SOURCE["world_encounters"], (8, 4, 2))):
            for i in range(self.rom.table(source)[2]):
                body = bytes(self.rom.row(source, i))
                rate = self.rom.row("encounter_rate_other", world - 1)[0] if world else self.rom.row("encounter_rate_overworld", i)[0]
                x, y = i % wide * 32, i // wide * 32
                rows.append(Row(len(rows), f"{WORLDS[world]} {x},{y}", body=body, fields={"world": WORLDS[world], "x": x, "y": y, "group": Named(body[0], self.name("encounter_groups_world", body[0])), "rate": rate},
                                links=[("group", "encounter_groups_world", body[0])]))
        return rows

    # ------------------------------------------------------------- items
    def kind(self, item: int) -> str:
        """What an item is: the picture in front of its name tells, else its number."""
        at, size, _count = self.rom.table("item_names")
        return self.schema["words"]["icon"].get(str(self.rom.b[at + size * item]), "used in battle" if GEAR <= item < USED else "") if item else ""

    def _rows_items(self):
        rows = []
        for i, name in enumerate(self.rom.names("items")):
            source, n = ("weapons", i) if i < WEAPONS else ("armour", i - WEAPONS) if i < GEAR else ("item_effects", i - GEAR) if i < USED else (None, 0)
            row = self._row(source, n) if source else Row(i, name)
            row.id, row.name = i, name
            row.fields = {"kind": self.kind(i), "price": self.rom.price(i), **row.fields}
            if source == "weapons":
                row.fields["spell_hits"] = self.rom.fields("weapon_spell_power", i)["hits"]
            rows.append(row)
        return rows

    def _rows_equip_sets(self):
        rows, users = [], defaultdict(list)
        for i in range(GEAR):
            users[self.rom.fields(*(("weapons", i) if i < WEAPONS else ("armour", i - WEAPONS)))["who"]].append(i)
        for i in range(self.rom.table("equip_sets")[2]):
            row = self._row("equip_sets", i)
            jobs, named = row.fields["jobs"], self._bit_names("job")
            row.name = ", ".join(n for k, n in enumerate(named) if jobs >> k & 1) or "nobody"
            row.fields["items"] = [Named(n, self.name("items", n)) for n in users[i]]
            rows.append(row)
        return rows

    def _rows_element_status(self):
        rows = [self._row("element_status", i) for i in range(self.rom.table("element_status")[2])]
        for row in rows:
            row.name = ", ".join(self.rom.bits(k, row.fields[k]) for k in ("element", "status") if row.fields[k])
        return rows

    # ------------------------------------------------------------ spells
    def learners(self):
        """[(job, school, level, spell)] of every list of spells that a job learns; level 0: he has it when he joins."""
        out = []
        for job in range(self.rom.table("spell_lists")[2]):
            for school, number in self.rom.fields("spell_lists", job).items():
                if number != 0xFF:
                    out += [(job, school, level, spell) for level, spell in [(0, x) for x in self.rom.starts_with(number)] + self.rom.learned(number)]
        return out

    def _job(self, job):
        return self.schema["bitsets"]["job"][job]

    def _rows_learned(self):
        rows = []
        members = {self.rom.fields("members", i)["job"]: i for i in range(self.rom.table("members")[2])}
        for job, school, level, spell in self.learners():
            name = self.name("spells", spell)
            rows.append(Row(256 * job + spell, f"{self._job(job)}: {name}", body=bytes((level, spell)) if level else b"", fields={"member": self._job(job), "school": school, "level": level, "spell": Named(spell, name)},
                            links=[("spell", "spells", spell)] + ([("member", "characters", members[job])] if job in members else [])))
        return rows

    def _rows_spells(self):
        who, rows = defaultdict(list), []
        at, size, icons = self.rom.table("spell_names")
        for job, _school, level, spell in self.learners():
            who[spell].append(f"{self._job(job)} at {level}" if level else self._job(job))
        for i in range(self.rom.table("spells")[2]):
            row = self._row("spells", i, self.name("spells", i))
            icon = self.schema["words"]["icon"].get(str(self.rom.b[at + size * i]), "") if i < icons else ""
            row.fields = {"school": icon, **row.fields, "learned": who.get(i, [])}
            rows.append(row)
        return rows

    def _rows_commands(self):
        users, rows = defaultdict(list), []
        for i in range(self.rom.table("members")[2]):
            for n in self._commands(i):
                users[n].append(i)
        for i, name in enumerate(self.rom.names("commands")):
            rows.append(Row(i, name, fields={"members": [self.name("characters", n) for n in users[i]]}, links=[("member", "characters", n) for n in users[i]]))
        return rows

    # ----------------------------------------------------------- members
    def _commands(self, member) -> List[int]:
        return [n for n in self.rom.row("member_commands", self.rom.fields("members", member)["id"] - 1) if n < 32]

    def _rows_characters(self):
        rows = []
        for i in range(self.rom.table("members")[2]):
            row = self._row("members", i, self.name("characters", i))
            worn, links = self.fields("member_equipment", self.rom.fields("members", i)["id"] - 1)          # a row for each id
            jobs = self.rom.names("jobs")
            row.fields["job"] = Named(row.fields["job"], jobs[row.fields["job"]] if row.fields["job"] < len(jobs) else "")
            row.fields.update(commands=[Named(n, self.name("commands", n)) for n in self._commands(i)], **worn)
            row.links = links + [("command", "commands", n) for n in self._commands(i)]
            rows.append(row)
        return rows

    def _rows_levels(self):
        rows, seen, rom = [], set(), self.rom
        for member in range(rom.table("growth")[2]):
            place = rom.fields("growth", member)["place"]
            if place in seen:                      # another id of the same person
                continue
            seen.add(place)
            table, later = rom.growth(member)
            who = rom.member(member + 1)
            stats = lambda gains: {k: gains.get(k, 0) for k in rom.GAINS}
            for level, gains, hp, mp, exp in table:
                rows.append(Row(100 * member + level, f"{who}, level {level}", fields={"member": who, "level": level, "exp": exp, "hp": hp, "mp": mp, **stats(gains)}))
            for k, gains in enumerate(later):
                rows.append(Row(100 * member + 71 + k, f"{who}, above level 70, {k + 1} of 8", fields={"member": who, "level": 71, "exp": table[-1][4], "hp": table[-1][2], "mp": table[-1][3], **stats(gains)}))
        return rows

    # ------------------------------------------------------------- world
    def _places(self, op):
        """Operand of an event command -> places of the maps where an event uses it."""
        out = defaultdict(list)
        for script, maps in self.game.callers.items():
            for raw in self.game.script(script):
                if raw[0] == op:
                    out[raw[1]] += [p for p in (self.game.place(n) or f"map {n}" for n in maps) if p not in out[raw[1]]]
        return out

    def _rows_shops(self):
        rows, where, kinds = [], self._places(0xED), self.schema["tables"]["shop_kinds"]["fields"][0]["words"]
        for i in range(self.rom.table("shops")[2]):
            body = bytes(self.rom.row("shops", i))
            goods = [n for n in body if n != 0xFF]
            kind = kinds.get(str(self.rom.row("shop_kinds", i)[0]), "") if i < self.rom.table("shop_kinds")[2] else ""
            rows.append(Row(i, f"{kind or 'not used'}: " + ", ".join(self.name("items", n) for n in goods) if goods else "", body=body,
                            fields={"kind": kind, "goods": [Named(n, self.name("items", n)) for n in goods], "places": where.get(i, [])}, links=[("sells", "items", n) for n in goods]))
        return rows

    def _rows_inns(self):
        where, rows = self._places(0xDC), []
        for i in range(self.rom.table("inns")[2]):
            row = self._row("inns", i, "")
            row.name = f"{row.fields['gil']} gil"
            row.fields["places"] = where.get(i, [])
            rows.append(row)
        return rows

    def chest_text(self, chest) -> str:
        what = self.name("items", chest["item"]) if "item" in chest else f"{chest['gil']} gil"
        return what + (f", guarded by {self.name('formations', chest['formation'])}" if "formation" in chest else "")

    def _rows_chests(self):
        rows = {}
        for number in range(MAPS):
            for chest in self.game.objects(number)["chests"]:
                links = [("holds", "items", chest["item"])] if "item" in chest else []
                links += [("fight", "formations", chest["formation"])] if "formation" in chest else []
                rows[chest["number"]] = Row(chest["number"], self.chest_text(chest), self.game.place(number), body=chest["raw"], links=links,
                                            fields={"map": number, "x": chest["x"], "y": chest["y"], "what": Named(chest["item"], self.name("items", chest["item"])) if "item" in chest else f"{chest['gil']} gil",
                                                    "battle": Named(chest["formation"], self.name("formations", chest["formation"])) if "formation" in chest else ""})
        return [rows[i] for i in sorted(rows)]

    def _rows_map_headers(self):
        rows = []
        for i in range(MAPS):
            row = self._row("maps", i, self.game.place(i))
            row.fields = {"place": row.name, **{k: v for k, v in row.fields.items() if k != "name"}}
            found = self.game.encounters(i)
            row.links = [("encounters", "encounter_groups", found[0])] if found else []
            rows.append(row)
        return rows

    def engine_view(self, key, row):
        return []
