"""Data Browser tables of Final Fantasy IV for Nintendo DS: the cartridge's own tables, a row a record.

Places, names, how sure each is and why come from FFSentinel's ``data/ff4_nds.json`` (evidence: its ``docs/games/ff4-nds.md``). A number that names a row of
another table shows what it names; a set of bits shows the names of its bits. No Tk.
"""
from __future__ import annotations

from collections import Counter
from functools import cached_property
from typing import Dict, List

from ...services.tables import Row, TableSpec
from ..ff3nds.tables import SIZES, Ff3NdsTables
from ..ffsentinel import load_json
from ..rom_common import Named
from ..schema_tables import Bits

SCHEMA = "data/ff4_nds.json"
SIZES = {**SIZES, "s8": 1}
#: the four tables of things and that of spells and abilities, which share one run of numbers
THINGS = ("items", "weapons", "armour", "rare_items", "ability")
#: tables shown first, under plain names; growth and learning follow by member, the others by the names FFSentinel gives them
FIRST = {"monster_parameter": "Monsters", "monster_minds": "What monsters do", "monster_plans": "What monsters do: plans", "monster_when": "What monsters do: when a plan or an answer counts",
         "monster_answers": "What monsters do: answers", "items": "Things", "weapons": "Weapons", "armour": "Armour", "rare_items": "Key items and keepsakes",
         "thing_mends": "What things give", "thing_teaches": "What keepsakes teach", "ability": "Spells, abilities and commands", "magic_parameter": "Magic: numbers", "condition_parameter": "Conditions", "battle_twincast": "Twincast, by pair", "battle_recall": "Recall: what comes to mind", "monster_party_table": "Battles", "battle_calls": "Monsters who call others", "battle_help": "Help on the lower screen", "shop": "Shops",
         "growth_by_ability": "Growth after level 70, by command", "exp": "Experience by level", "cast_look": "What a spell starts: effect and sound",
         "monster_effect": "What a monster's ability starts: effect and sound", "music_player": "Music player", "theater_data": "Event Theater"}
SHOWN = {"monster_parameter": ["level", "hp", "attack", "defense", "magic_defense", "weak", "absorbs", "kind", "drop_1", "drop_1_chance", "steal", "gil", "experience"],
         "weapons": ["attack", "hit", "element", "condition", "condition_chance", "hurts", "casts", "price", "who"], "armour": ["defense", "evasion", "magic_defense", "magic_evasion", "halves", "prevents", "price", "who"],
         "magic_parameter": ["cost", "power", "chance", "element", "condition"], "monster_minds": ["plan", *(f"instead_{k}" for k in range(1, 5)), *(f"answers_{k}" for k in range(1, 6))],
         "monster_plans": ["by_chance", *(f"does_{k}" for k in range(1, 7))], "monster_when": ["gives"], "monster_answers": ["does_1", "whom_1", "chance_1", "does_2", "whom_2", "chance_2"], "items": ["gives", "cures", "casts", "element", "wait", "price", "uses"], "rare_items": ["teaches", "uses"], "thing_mends": ["hp", "mp"], "thing_teaches": ["ability", "figure"],
         "battle_twincast": ["spell_1", "cost_1", "spell_2", "cost_2"], "battle_calls": [f"called_{k}" for k in range(1, 6)], "battle_help": ["message_1", "message_2", "message_3"],
         "monster_party_table": [f"monster_{k}" for k in range(1, 7)], "shop": [f"thing_{k}" for k in range(1, 9)]}
ELEMENTS = ("element", "attack_element", "absorbs", "halves", "weak")
KINDS = ("kind", "hurts", "kinds_less")
#: fields that hold the lower half of a set of conditions; the upper half has the name with _high or _2 behind it
CONDITIONS = ("attack_condition", "second_condition", "immune", "condition", "prevents", "clears", "shut_out", "cures")
#: a field whose number is a row of the table named (``None``: a thing or an ability)
LINKS = {"ability": "ability", "casts": "ability", "steal": None, "steal_2": None, **{f"drop_{k}": None for k in range(1, 5)}, "monster": "monster_parameter", "spell": "ability", "spell_1": "ability",
         "spell_2": "ability", "summon": "ability", "command": "ability", "deed": None, "weapon": None}
#: the bits that say where a thing can be used; the first and the last three by what the things are (FFSentinel: MEDIUM)
USES = ["at all", "in battle", "from the menu", "where one can save", "", "on the whole party", "at the monsters", "on one member"] + [""] * 8
GROWTH, LEARN = "growth_", "learn_"
SOURCE = "FFSentinel, data/ff4_nds.json"


def schema() -> dict:
    return load_json(SCHEMA)


def _by_member(table) -> bool:
    return table.startswith((GROWTH, LEARN)) and table[-2:].isdigit()


class Ff4NdsTables(Ff3NdsTables):
    def __init__(self, game=None):
        self.game, self.reader = game, game and game.reader
        self._rows, self._index, self._maps = {}, {}, {}
        found = schema()
        self.tables, self.members = dict(found["tables"]), found["characters"]
        self.element_names, self.kind_names = ([found[name].get(str(1 << k), f"bit {k}") for k in range(16)] for name in ("elements", "kinds"))
        order = list(FIRST)
        order[order.index("growth_by_ability"):order.index("growth_by_ability")] = [t for t in self.tables if _by_member(t)]
        names = order + sorted(t for t in self.tables if t not in order)
        self.specs = {t: TableSpec(t, self._label(t), self._shown(t), note=self.tables[t].get("evidence", "")) for t in names}

    def _label(self, table) -> str:
        if _by_member(table):
            return f"{'Growth' if table.startswith(GROWTH) else 'What is learned'}: {self.members[int(table[-2:])]}"
        return f"{FIRST[table]} ({table})" if table in FIRST else table

    def _fields(self, table) -> list:
        return self.tables[table]["fields"]

    def _shown(self, table) -> List[str]:
        names = [f[2] for f in self._fields(table)]
        return [c for c in SHOWN.get(table, ()) if c in names] or [n for n in names if not n.endswith("_message") and n != "number"][:9]

    def meaning(self, key, name) -> str:
        return super().meaning(key, name).replace("FFSentinel, data/ff3_nds.json", SOURCE)

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            self._maps[key] = {f[2]: list(range(f[0], f[0] + SIZES[f[1]])) for f in self._fields(key)}
        return self._maps[key]

    def unread_bytes(self, key) -> List[int]:
        text = self.tables[key].get("text")
        return [o for o in super().unread_bytes(key) if not (text and text[0] <= o < text[1])]

    # ----------------------------------------------------------- reading
    @property
    def condition_names(self) -> List[str]:
        if not hasattr(self, "_conditions"):
            self._conditions = [self.reader.conditions(1 << k & 0xFFFFFFFF, 1 << k >> 32)[0] for k in range(64)]
        return self._conditions

    def thing(self, number):
        """(table, name) of a thing, a spell or an ability by its number, or ``None``."""
        if not hasattr(self, "_things"):
            names = self.reader.names()
            self._things = {r["number"]: (t, names.get(r["number"], "")) for t in reversed(THINGS) for r in self.reader.table(t)}
        return self._things.get(number)

    def _decorate(self, key, name, value, links):
        if name in ELEMENTS:
            return Bits(value, self.element_names)
        if name in KINDS and (name != "kind" or key == "monster_parameter"):
            return Bits(value, self.kind_names)
        if name == "who":
            return Bits(value, list(self.members))
        for low in CONDITIONS:
            if name == low:
                return Bits(value, self.condition_names[:32])
            if name in (f"{low}_high", f"{low}_2"):
                return Bits(value, self.condition_names[32:])
        if key in ("monster_minds", "monster_when", "monster_plans", "monster_answers") and name != "monster":
            return self._of_a_mind(key, name, value, links)
        label, monster = name.replace("_", " "), name == "monster" or name.startswith("called_") or name.startswith("monster_") and key == "monster_party_table"
        if name == "uses":
            return Bits(value, USES)
        if name in ("gives", "teaches"):
            links.extend([(label, f"thing_{'mends' if name == 'gives' else name}", value)] if value else [])
            return Named(value, self.given[value]) if value in self.given else value
        if name == "message" or name.startswith("message_"):
            said = self.reader.plain(self.reader.texts().get(value, ""))
            return Named(value, said) if said else value
        if name.startswith("member"):
            return Named(value, self.members[value])
        if monster:
            if value >= 0 and value in self.reader.monster_names():
                links.append((label, "monster_parameter", value))
                return Named(value, self.reader.monster_names()[value])
            return value
        if name == "song" and value >= 0:
            return Named(value, self.game._titles.get(value, "")) if self.game._titles.get(value) else value
        if value <= 0:
            return value
        if name in LINKS or name.startswith("thing_") or name.startswith("ability_"):
            found = self.thing(value)
            if found is None:
                return value
            links.append((label, found[0], value))
            return Named(value, found[1])
        return value

    @cached_property
    def given(self) -> Dict[int, str]:
        """Row of the two tables of what things do -> it in words."""
        amount = lambda r: " and ".join(f"{r[k]:,} {k.upper()}" for k in ("hp", "mp") if r[k]) or "nothing"
        return {**{r["number"]: amount(r) for r in self.reader.table("thing_mends")}, **{r["number"]: (self.thing(r["ability"]) or ("", ""))[1] for r in self.reader.table("thing_teaches")}}

    @cached_property
    def _of_plans(self) -> set:
        """The questions that decide about a plan; the others are asked for an answer."""
        used = {w for _plan, instead, _answers in self.game.rules.minds.minds.values() for w in instead}
        return used | {r["number"] for r in self.reader.table("monster_when") if r["number"] < 10000}

    def _of_a_mind(self, key, name, value, links):
        """A number of the four tables that say what monsters do: what it names, or what it asks."""
        minds, label = self.game.rules.minds, name.replace("_", " ")
        if name.startswith("whom_"):
            return Named(value, minds.whom(value)) if value else value
        if name.startswith("does_"):
            found = self.thing(value) if value > 0 else None
            if found:
                links.append((label, found[0], value))
            return Named(value, minds.deed_name(value)) if value >= 0 else value
        if name in ("asks", "asks_high"):
            return Named(value, minds.asked(value << (32 if name == "asks_high" else 0))) if value else value
        there = "monster_plans" if name == "plan" else "monster_when" if name.startswith(("instead_", "answers_")) else "" if name != "gives" else None
        if there == "" or value < 0:
            return value
        if there is None:
            there = "monster_plans" if self._reading in self._of_plans else "monster_answers"
        links.append((label, there, value))
        if there == "monster_when":
            return Named(value, minds.asked(minds.when[value][1]))
        return Named(value, minds.plan_text(value)) if there == "monster_plans" else value

    def _read(self, key) -> List[Row]:
        reader, texts, monsters = self.reader, self.reader.texts(), self.reader.monster_names()
        table, fields_of = reader.table(key), self._fields(key)
        own = "number" if any(f[2] == "number" for f in fields_of) else "monster" if key.startswith("monster_") and any(f[2] == "monster" for f in fields_of) else "ability" if key == "growth_by_ability" else ""
        by_number = bool(own) and max(Counter(r[own] for r in table).values()) == 1
        out = []
        for i, (raw, r) in enumerate(zip(reader.rows(key), table)):
            rid, name, desc = r[own] if by_number else i, "", " ".join(reader.plain(texts.get(r.get("description_message"), "")).split())
            fields, links = {}, []
            self._reading = rid
            for _place, _kind, field, *_ in fields_of:
                if field == own and by_number and own == "number":
                    continue
                fields[field] = self._decorate(key, field, r[field], links)
            for field, there, called in (("show", "effect", self.game.effect_name), ("sound", "sound_bank", self.game.sound_name)):
                if field in fields and r.get(there):
                    text = called(r[there], r[field])
                    fields[field] = Named(r[field], text) if text else r[field]
            if key == "monster_parameter":
                name = monsters.get(rid, "")
            elif key == "condition_parameter":
                name = self.condition_names[rid]
            elif key in THINGS or key in ("magic_parameter", "cast_look", "monster_effect"):
                name = (self.thing(rid) or ("", ""))[1]
                if key not in THINGS and self.thing(rid):
                    links.append(("whose", self.thing(rid)[0], rid))
            elif key in ("thing_mends", "thing_teaches"):
                name = self.given[rid]
            elif key == "battle_twincast":
                name = f"{self.members[r['member_1']]} and {self.members[r['member_2']]}"
            elif key == "battle_recall":
                name = (self.thing(r["spell"]) or ("", "nothing"))[1]
            elif key == "battle_calls":
                name = monsters.get(r["monster"], "")
            elif own == "monster":
                name = monsters.get(r["monster"], "")
            elif key == "monster_plans":
                name = self.game.rules.minds.plan_text(rid)
            elif key == "monster_when":
                name = self.game.rules.minds.asked(r["asks"] | r["asks_high"] << 32)
            elif key == "exp" or key.startswith(GROWTH) and _by_member(key):
                name = f"level {i + 1}"
            elif "ability" in fields:
                name = getattr(fields["ability"], "text", "")
            elif key == "monster_party_table":
                name = self.game.plans.reader.battle(rid) or ""
            elif key == "shop":
                name = r["title"]
            elif key == "music_player":
                name = texts.get(r["title_message"], "")
            elif key == "theater_data":
                name = reader.theater().get(f"e{r['event']:02d}_{r['part']:02d}", "")
            out.append(Row(rid, name, "", desc, bytes(raw), fields, links))
        return out
