"""Data Browser tables of Final Fantasy III for Nintendo DS: the cartridge's own tables, a row a record, under the makers' names.

Places, names, how sure each is and why come from FFSentinel's ``data/ff3_nds.json`` (evidence: its ``docs/games/ff3-nds.md`` and
``ff3-nds-rules.md``). A number that names a row of another table shows what it names; a set of bits shows the names of its bits. No Tk.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Optional

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json
from ..rom_common import Named
from ..schema_tables import Bits, Choice

SCHEMA = "data/ff3_nds.json"
SIZES = {"u8": 1, "u16": 2, "s16": 2, "u32": 4, "s32": 4}
#: tables shown first, under plain names; the others follow by the makers' names
FIRST = {"monster_parameter": "Monsters", "monster_special_attack": "Monsters' special attacks", "items": "Things", "weapons": "Weapons", "armour": "Armour", "magic": "Magic, songs, summons and attacks",
         "key_items": "Key items", "player_job_status_table": "Jobs: growth", "player_initialize_paramter": "Jobs: commands", "player_ability_paramter": "Commands and abilities",
         "monster_party_table": "Battles", "event_monster_party_table": "Battles of the story", "drop_item_table": "Drops, and what can be stolen",
         "geography": "Grounds: what Terrain does", "shops": "Shops", "npc_parameter": "Guests who fight beside the party", "exp": "Experience by level"}
#: columns shown at first
SHOWN = {"monster_parameter": ["level", "hp", "attack", "defense", "magic_defense", "actions", "weak_elements", "special_attack_1", "special_attack_2", "exp", "gil", "drop_table"],
         "weapons": ["attack", "hit", "attack_elements", "state", "state_percent", "strong_against", "price", "jobs"],
         "armour": ["defense", "magic_defense", "elements_withstood", "states_withstood", "price", "jobs"],
         "magic": ["level", "class", "power", "elements", "states", "targets", "reflected", "jobs"],
         "items": ["hp", "states", "spell", "price"], "shops": ["kind", "thing_1", "thing_2", "thing_3", "thing_4", "thing_5", "thing_6"],
         "npc_parameter": ["level", "strength", "vitality", "agility", "intellect", "mind", "weapon_1", "action_1", "action_1_percent", "action_2", "action_2_percent"]}
JOBS = ("Freelancer", "Onion Knight", "Warrior", "Monk", "White Mage", "Black Mage", "Red Mage", "Ranger", "Knight", "Thief", "Scholar", "Geomancer",
        "Dragoon", "Viking", "Dark Knight", "Evoker", "Bard", "Black Belt", "Devout", "Magus", "Summoner", "Sage", "Ninja")
#: bits of elements and of states, as Study and the things that mend a state name them (FFSentinel, ff3-nds-rules.md)
ELEMENTS = ["undead, or mending", "bit 1", "drain", "lightning", "ice", "fire", "water", "earth", "light", "wind", "dark blade"]
STATES = ["paralysis", "sleep", "confusion", "petrification", "toad", "silence", "mini", "blind", "poison", "KO", "near death"]
BITS = {"attack_elements": ELEMENTS, "elements_withstood": ELEMENTS, "weak_elements": ELEMENTS, "elements": ELEMENTS,
        "state": STATES, "states": STATES, "states_withstood": STATES, "jobs": list(JOBS)}
VALUES = {("magic", "class"): {"0": "damage", "1": "mending", "2": "states", "3": "neither"},
          ("magic", "kind"): {"0": "white", "1": "black", "2": "summon", "3": "song", "4": "Terrain", "5": "a monster's"},
          ("armour", "kind"): {"0": "shield", "1": "head", "2": "body", "3": "arms"},
          ("magic", "side"): {"0": "the other side", "2": "one's own side: helps", "3": "one's own side: helps all", "4": "one's own side: takes states away"},
          ("monster_special_attack", "kind"): {"0": "its own attack", "1": "one of a list of spells", "2": "Stare", "3": "its own attack", "4": "Multiply", "5": "Summon"},
          ("shops", "kind"): {"0": "weapons", "1": "armour", "2": "magic", "3": "things"},
          ("weapons", "kind"): {"7": "bow", "8": "arrow", "14": "thrown", "16": "harp"}}
#: the five tables of things, which share one run of numbers
THINGS = ("items", "weapons", "armour", "magic", "key_items")
#: a field whose number is a row of the table named (``None``: one of the things)
LINKS = {"drop_table": "drop_item_table", "spell": "magic", "song": "magic", "special_attack_1": None, "special_attack_2": None,
         "weapon_1": None, "weapon_2": None, "action_1": None, "action_2": None, "action_3": None,
         **{f"command_{k}": "player_ability_paramter" for k in (1, 2, 3, 4)}, "passive_1": "player_ability_paramter", "passive_2": "player_ability_paramter"}
SOURCE = "FFSentinel, data/ff3_nds.json"


def schema() -> dict:
    return load_json(SCHEMA)


class Ff3NdsTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.reader = game, game and game.reader
        self._rows, self._index, self._maps = {}, {}, {}
        self.tables = dict(schema()["tables"])
        names = [t for t in FIRST if t in self.tables or t == "shops"] + sorted(t for t in self.tables if t not in FIRST)
        self.specs = {t: TableSpec(t, self._label(t), self._shown(t), note=self.tables.get(t, {}).get("evidence", "")) for t in names}

    @staticmethod
    def _label(table) -> str:
        return f"{FIRST[table]} ({table})" if table in FIRST and table != "shops" else FIRST.get(table, table)

    def _fields(self, table) -> list:
        if table == "shops":
            return [[0, "u16", "kind", "MEDIUM", "0 weapons, 1 armour, 2 magic, 3 things, by what the rows hold"],
                    *[[2 + 2 * k, "u16", f"thing_{k + 1}", "MEDIUM", "a thing by its number, 0 for none; every number is a known thing"] for k in range(12)]]
        return self.tables[table]["fields"]

    def _shown(self, table) -> List[str]:
        names = [f[2] for f in self._fields(table)]
        return [c for c in SHOWN.get(table, ()) if c in names] or [n for n in names if not n.endswith("_message") and n != "number"][:9]

    def available(self) -> bool:
        return self.game is not None

    # ----------------------------------------------------- documentation
    def meaning(self, key, name) -> str:
        field = next((f for f in self._fields(key) if f[2] == name), None) if key in self.specs else None
        if field is None:
            return ""
        _place, kind, _name, sure, why = field
        return " | ".join(x for x in (why, sure or ("open" if name.startswith("unknown_") else ""), f"{kind} at {field[0]:02X}h", SOURCE) if x)

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            self._maps[key] = {f[2]: list(range(f[0], f[0] + SIZES[f[1]])) for f in self._fields(key)}
        return self._maps[key]

    def unread_bytes(self, key) -> List[int]:
        """Bytes that no field names, and those of fields still called unknown."""
        size = 26 if key == "shops" else self.tables[key]["size"]
        named = {o for name, places in self.byte_map(key).items() if not name.startswith("unknown_") for o in places}
        return [o for o in range(size) if o not in named]

    def engine_view(self, _key, _row) -> list:
        return []

    # ----------------------------------------------------------- reading
    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no cartridge loaded")
            if key not in self.specs:
                raise KeyError(key)
            rows = self._shops() if key == "shops" else self._read(key)
            self._index[key] = {row.id: row for row in reversed(rows)}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid) -> Optional[Row]:
        self.rows(key)
        return self._index[key].get(rid)

    def name(self, key, i) -> str:
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def thing(self, number):
        """(table, name) of a thing by its number, or ``None``."""
        if not hasattr(self, "_things"):
            texts = self.reader.texts()
            self._things = {r["number"]: (t, texts.get(r["name_message"], "")) for t in reversed(THINGS) for r in self.reader.table(t)}
            self._things.update({struct.unpack_from("<h", r, 0)[0]: ("monster_special_attack", "") for r in self.reader.rows("monster_special_attack")
                                 if struct.unpack_from("<h", r, 0)[0] not in self._things})
        return self._things.get(number)

    def _decorate(self, key, name, value, links):
        """The value of a field as it is shown, with a link where it names a row."""
        if name in BITS and value >= 0:
            return Bits(value, BITS[name])
        if (key, name) in VALUES:
            return Choice(value, VALUES[key, name])
        if key in ("player_job_status_table",) or value <= 0:
            return value
        label = name.replace("_", " ")
        if key == "npc_parameter" and name in ("action_1", "action_2", "action_3") and value == 1:
            return Named(value, "a blow")
        if key == "npc_parameter" and name.startswith("line_"):
            return Named(value, " ".join(self.reader.texts().get(value, "").split())[:60])
        if (key, name) in (("npc_parameter", "action_1_all"), ("npc_parameter", "action_2_all"), ("npc_parameter", "action_3_all")):
            return value
        if name in LINKS and LINKS[name]:
            target = self.row(LINKS[name], value) if LINKS[name] != key else None
            if target is not None:
                links.append((label, LINKS[name], value))
                return Named(value, target.name)
            return value
        if name in LINKS or name.startswith(("item_", "thing_")) or (key == "geography" and name.startswith("attack_")) or (key == "set_player_normal_magic" and name == "number"):
            found = self.thing(value)
            if found is not None:
                if found[0] != key:
                    links.append((label, found[0], value))
                return Named(value, found[1])
            return value
        if key == "monster_special_attack" and name.startswith("value_"):
            return value                                    # what it is depends on the kind of the row: see _read
        if name.startswith("monster_") and key.endswith("party_table"):
            names = self.reader.monster_names()
            if value in names:
                links.append((label, "monster_parameter", value))
                return Named(value, names[value])
        return value

    def _read(self, key) -> List[Row]:
        reader, texts = self.reader, self.reader.texts()
        named = {f[2] for f in self._fields(key)}
        by_number = "number" in named and key not in ("player_ability_paramter",)
        out = []
        for i, (raw, r) in enumerate(zip(reader.rows(key), reader.table(key))):
            rid = r["number"] if by_number else i
            if key in THINGS or key == "monster_parameter":
                name, desc = texts.get(r["name_message"], ""), " ".join(texts.get(r.get("description_message"), "").split())
            elif key == "player_ability_paramter":
                name, desc = texts.get(r["command_message"], "") if r["command_message"] else "", ""
            elif len(reader.rows(key)) == len(JOBS) and key.startswith("player_"):
                name, desc = JOBS[i], ""
            elif key == "exp" or key.startswith("mp0"):
                name, desc = f"level {i + 1}", ""
            else:
                name, desc = "", ""
            fields, links = {}, []
            for _place, _kind, field, *_ in self._fields(key):
                if field == "number" and by_number:
                    continue
                fields[field] = self._decorate(key, field, r[field], links)
            for field, there, called in (("effect_part", "effect", self.game.effect_name), ("sound", "sound_bank", self.game.sound_name), ("sound_2", "sound_bank_2", self.game.sound_name)):
                if field in fields and there in r:
                    text = called(r[there], r[field])
                    fields[field] = Named(r[field], text) if text else r[field]
            if key in ("set_player_normal_magic", "monster_effects_info") and self.thing(rid):
                name = self.thing(rid)[1] or self.name("monster_special_attack", rid)
                links.append(("whose", self.thing(rid)[0], rid))
            if key == "npc_parameter":
                name = ", ".join(v.text for v in (fields.get(f"action_{k}") for k in (1, 2, 3)) if isinstance(v, Named) and v.text)
            if key == "monster_special_attack":
                name = (self.thing(rid) or ("", ""))[1] if self.thing(rid) and self.thing(rid)[0] == "magic" else ""
                for field in [f for f in fields if f.startswith("value_")]:
                    value, found = fields[field], self.thing(fields[field])
                    if r["kind"] == 1 and found is not None:
                        fields[field] = Named(value, found[1])
                        links.append((field.replace("_", " "), found[0], value))
                    elif r["kind"] == 5 and value in self.reader.monster_names():
                        fields[field] = Named(value, self.reader.monster_names()[value])
                        links.append((field.replace("_", " "), "monster_parameter", value))
                    elif rid == 6602 and value > 0:
                        fields[field] = Bits(value, ELEMENTS)
                name = name or ", ".join(str(v).partition("(")[2].rstrip(")") for v in fields.values() if isinstance(v, Named) and v.text)
            out.append(Row(rid, name, "", desc, bytes(raw), fields, links))
        if key in ("drop_item_table", "geography", "monster_party_table", "event_monster_party_table"):
            for row in out:                                 # a row without a name is called by what it holds first
                first = next((str(v).partition("(")[2].rstrip(")") for v in row.fields.values() if isinstance(v, Named) and v.text), "")
                row.name = first and f"{first} ..."
        return out

    def _shops(self) -> List[Row]:
        out, n = [], 0
        for file, rows in self.reader.shops().items():
            raw = self.reader.rom.file(file)
            for k, (kind, things) in enumerate(rows):
                body = raw[26 * k:26 * k + 26]
                numbers = struct.unpack_from("<12H", body, 2)
                fields, links = {"kind": Choice(kind, VALUES["shops", "kind"])}, []
                for j, number in enumerate(numbers):
                    fields[f"thing_{j + 1}"] = self._decorate("shops", f"thing_{j + 1}", number, links)
                if things:
                    out.append(Row(n, f"{file[:-4]}, list {k + 1}", "", ", ".join((self.thing(x) or ("", str(x)))[1] for x in things), bytes(body), fields, links))
                n += 1
        return out
