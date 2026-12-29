"""Data Browser tables of Final Fantasy IX for PlayStation: the tables of the programs from FFSentinel's ``ff9_psx.json``, the monsters and battles, the fields, the game of cards, the world.

A record of the game becomes a row; values are put in words by the schema. What a field means comes from the schema. No Tk.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json, tool


def one_line(text: str) -> str:
    return " ".join(str(text).split())


#: what a row without a name is called
ONE = {"things": "thing", "effects": "effect", "ability_points": "ability", "bonuses": "bonus", "defences": "defence", "levels": "level", "experience": "level", "worn_at_first": "set", "status_sets": "set", "command_lists": "place",
       "command_sets": "set", "trance_sets": "set", "shops": "shop", "synthesis": "recipe", "statuses": "status", "action_helps": "action"}
#: tables that are not records of a program -> (label, columns)
OWN = {"monsters": ("Monsters", ["level", "hp", "mp", "gil", "experience", "leaves", "stolen", "card", "weak", "body"]),
       "battles": ("Battles", ["monsters", "groups", "ability_points", "marks", "ground", "fields"]),
       "fields": ("Fields", ["place", "discs", "texts_list", "songs", "battles_by_chance", "battles_begun", "card_players"]),
       "cards": ("Cards", ["attack", "kind", "guard", "ward", "monsters"]),
       "card_players": ("Card players", ["skill", "hand", "rarest", "fields"]),
       "card_hands": ("Hands of card players", ["often", "seldom"]),
       "collectors": ("Collector's titles", ["from_points"]),
       "world_battles": ("Battles on the world map", ["zone", "ground", "mist", "battles", "used"]),
       "buried": ("Chocobo's finds on the world", ["asks_for", "x", "z", "digs_within", "calls_within", "holds"]),
       "ways_of_travel": ("Ways of travel", ["by", "speed", "stopped_by"])}
KINDS = ("physical", "magic", "flexible", "assault")
#: what the columns of the tables above mean
NOTES = {("monsters", "leaves"): "things left behind: always the first; besides it one of the others, 96, 32 and 1 in 256 | HIGH: 800C12CC, run beside the program", ("monsters", "stolen"): "what a theft brings: the last 1 in 256, the third 16, the second 64, else the first | HIGH: rules of battle, run beside the program",
         ("monsters", "gil"): "gil | HIGH", ("monsters", "card"): "the card it may leave, 32 in 256 | HIGH", ("monsters", "body"): "its body in folder 7 | HIGH",
         ("battles", "groups"): "which monsters stand there, with the chance of each group | HIGH: 800C9600", ("battles", "ground"): "the ground of battle its file asks for | HIGH",
         ("cards", "attack"): "the best it can have; a card found has between half and just below it | HIGH: 800AF3E8 of the game of cards", ("cards", "kind"): "flexible and assault come with luck only | HIGH",
         ("cards", "guard"): "the best against physical cards | HIGH", ("cards", "ward"): "the best against magic cards | HIGH", ("card_players", "skill"): "0 to 3: how often he thinks, 29, 63, 93 or 100 in 100 | HIGH: 800B08CC",
         ("card_players", "rarest"): "the last cards of the hand with their chance for each of his five | HIGH: 800AEBB4", ("card_hands", "often"): "twelve places of 20 in 256 | HIGH", ("card_hands", "seldom"): "12, 2, 1 and 1 in 256 | HIGH",
         ("collectors", "from_points"): "10 a different card, 1 or 2 for a flexible or assault card, 5 a different set of arrows | HIGH: 801F2138 of the menu of cards",
         ("world_battles", "used"): "rows 0 to 253 count; from progress 11090 a match among the first hundred is taken 254 rows further down | HIGH: 800BBBA8 of the world's program",
         ("buried", "holds"): "three things and a last one that may be a card; what one has 99 of is lost | HIGH: the scripts of the world, entry 11", ("buried", "digs_within"): "how near the chocobo must stand, 8,192 a tile | HIGH: entry 5, function 14",
         ("buried", "calls_within"): "how near for it to call | HIGH", ("buried", "asks_for"): "what the chocobo must be able to do, by the menu | HIGH: 801F96F4 of the menu of chocographs",
         ("ways_of_travel", "stopped_by"): "kinds of ground | HIGH: 800CCB70 of the world's program", ("fields", "texts_list"): "a list serves a region of the game | HIGH", ("fields", "battles_by_chance"): "command 3Ch | HIGH"}


class Ff9Tables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.disc = game, game and game.disc
        self._rows, self._maps, self._index = {}, {}, {}
        self.schema = game.kernel.schema if game else load_json("schemas/ff9_psx.json")
        self.kernel_tables = self.schema["tables"]
        self.specs = {k: TableSpec(k, k.replace("_", " ").capitalize(), [f["name"] for f in t["fields"] if f["name"] not in ("name", "help")][:9]) for k, t in self.kernel_tables.items()}
        self.specs.update({k: TableSpec(k, label, columns) for k, (label, columns) in OWN.items()})

    def available(self) -> bool:
        return self.game is not None

    # ------------------------------------------------------------ schema
    def _fields(self, key) -> list:
        if key == "monsters":
            return self.schema["battle"]["monster"]["fields"]
        return self.kernel_tables[key]["fields"] if key in self.kernel_tables else []

    def meaning(self, key, name) -> str:
        if (key, name) in NOTES:
            return NOTES[key, name]
        return next((f.get("note") or name.replace("_", " ") for f in self._fields(key) if f["name"] == name), "")

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            width = tool("ff9_tables").width
            self._maps[key] = {f["name"]: list(range(f["at"], f["at"] + width(f["type"]))) for f in self._fields(key)}
        return self._maps[key]

    def unread_bytes(self, key):
        return sorted(o for name, offs in self.byte_map(key).items() for o in offs if name.startswith(("unknown", "rest")))

    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            if key not in self.specs:
                raise KeyError(key)
            rows = getattr(self, "_rows_" + key)() if key in OWN else self._rows_kernel(key)
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    def name(self, key, i) -> str:
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    # -------------------------------------------------------------- rows
    def _links(self, f, v) -> list:
        """The rows a value leads to: things, abilities, statuses, commands."""
        out, many = [], v if isinstance(v, tuple) else (v,)
        kind = f.get("list") or ("abilities" if f.get("ability") else None)
        for i in many:
            if kind == "things":
                if i == 255 and f["name"] == "sells":
                    break
                if i != 255:
                    out.append((self.game.kernel.thing(i), "things", i))
            elif kind == "abilities":
                if i:
                    table, row = ("support", i - 192) if i >= 192 else ("actions", i)
                    out.append((self.game.kernel.ability(i), table, row))
            elif kind in self.kernel_tables:
                name = self.game.kernel.entry(kind, i)
                if name:
                    out.append((name, kind, i))
        if f.get("set") and v and v < 64:
            out.append(("the statuses", "status_sets", v))
        return out

    def _rows_kernel(self, key):
        kernel, table, out = self.game.kernel, self.kernel_tables[key], []
        for i in range(table["count"]):
            record, fields, links = kernel.row(key, i), {}, []
            for f in table["fields"]:
                if f["name"] in ("name", "help"):
                    continue
                value = kernel.shown(f, record[f["name"]])
                fields[f["name"]] = one_line(value) if isinstance(value, str) else value
                links += self._links(f, record[f["name"]])
            name = record.get("name") or self._named(key, record, i) or kernel.entry(key, i) or f"{ONE.get(key, key)} {i + (key in ('levels', 'experience'))}"
            out.append(Row(i, one_line(name), desc=one_line(record.get("help", "") or ""), fields=fields, links=links))
        return out

    def _named(self, key, record, i) -> str:
        """The names of rows that have none of their own but belong to something with a name."""
        kernel = self.game.kernel
        if key == "ability_points":                                  # 48 rows for each of sixteen sets of members
            return f"{self._set(i // 48)}: {kernel.ability(record['ability']) if record['ability'] else '-'}"
        if key == "synthesis":
            return kernel.thing(record["makes"])
        if key == "statuses":
            names = self.schema["bitsets"]["statuses"]
            return names[i] if i < len(names) and names[i] else ""
        if key == "action_helps":
            return kernel.row("actions", i)["name"]
        if key in ("command_sets", "trance_sets", "worn_at_first"):
            return self._set(i)
        return ""

    def _set(self, i) -> str:
        """A member, or a set of theirs."""
        return self.game.kernel.member(i)

    def _monsters_of(self) -> dict:
        """(battle, which of its kinds) -> number of the monster."""
        if "of" not in self._maps:
            rows = {id(m["record"]): i for i, m in enumerate(self.game.monsters)}
            same = {}
            for i, m in enumerate(self.game.monsters):
                same[self._key(m["record"])] = i
            self._maps["of"] = {(n, k): rows.get(id(r), same.get(self._key(r))) for n, b in self.game.battles.items() for k, r in enumerate(b["monsters"])}
        return self._maps["of"]

    @staticmethod
    def _key(record):
        return (record["name"], *(v for k, v in record.items() if k not in ("texts", "raw", "name")))

    def who(self, battle: int) -> str:
        """The monsters of a battle in words."""
        found = self.game.battles.get(battle)
        return ", ".join(dict.fromkeys(m["name"] for m in found["monsters"])) if found else "on none of the loaded discs"

    def met_in(self, field: int) -> list:
        return tool("ff9_script").FIELDS_OF["chance"].get(str(field), [])

    def _card(self, i):
        return self.game.card_names[i] if i < 100 else "-"

    def _rows_monsters(self):
        kernel, fields_, out = self.game.kernel, {f["name"]: f for f in self._fields("monsters")}, []
        for i, m in enumerate(self.game.monsters):
            r = m["record"]
            fields = {}
            for name in ("level", "hp", "mp", "gil", "experience", "leaves", "stolen", "card", "speed", "strength", "magic", "spirit", "stones", "hit", "defence", "evade", "magic_defence", "magic_evade", "cancels",
                         "absorbs", "half", "weak", "never", "always", "at_first", "blue_magic", "marks", "family", "body", "radius"):
                value = self._card(r[name]) if name == "card" else kernel.shown(fields_[name], r[name])
                fields[name] = one_line(value) if isinstance(value, str) else value
            links = [q for name in ("leaves", "stolen", "blue_magic") for q in self._links(fields_[name], r[name])] + ([(f"{self._card(r['card'])} card", "cards", r["card"])] if r["card"] < 100 else [])
            fights = list(dict.fromkeys(m["battles"]))
            out.append(Row(i, one_line(m["name"]) or f"monster {i}", desc=f"battles {', '.join(map(str, fights))}", fields=fields, links=links + [(f"battle {b}", "battles", b) for b in fights[:12]]))
        return out

    def _rows_battles(self):
        reader, number, index = tool("ff9_battle"), self._monsters_of(), tool("ff9_script").FIELDS_OF
        where = {}
        for kind in ("chance", "sure"):
            for f, battles in index[kind].items():
                for b in battles:
                    where.setdefault(b, []).append(int(f))
        out = []
        for n, b in self.game.battles.items():
            groups, before = [], 0
            for g in b["groups"]:                                    # a draw in a hundred against the weights, one after the other
                there = OrderedDict()
                for p in g["places"][:g["monsters"]]:
                    if p["kind"] < len(b["monsters"]):
                        name = b["monsters"][p["kind"]]["name"]
                        there[name] = there.get(name, 0) + 1
                groups.append(f"{' + '.join(f'{c} {x}' if c > 1 else x for x, c in there.items())} ({max(0, min(100, before + g['weight']) - before)} in 100)")
                before = min(100, before + g["weight"])
            fields = {"monsters": self.who(n), "groups": "; ".join(groups), "ability_points": ", ".join(str(g["ability_points"]) for g in b["groups"]), "marks": self.game.kernel.bits("battle_marks", b["head"]["marks"]) or "-", "ground": reader.ground_of(self.disc, n),
                      "fields": ", ".join(map(str, sorted(set(where.get(n, ()))))) or "-"}
            links = [(m["name"], "monsters", number[n, k]) for k, m in enumerate(b["monsters"])] + [(f"field {f}", "fields", f) for f in sorted(set(where.get(n, ())))[:12] if f in self.game.fields]
            out.append(Row(n, self.who(n) or f"battle {n}", fields=fields, links=links))
        return out

    def _rows_fields(self):
        index, out = tool("ff9_script").FIELDS_OF, []
        turned = lambda kind: {f: sorted(int(n) for n, fields in index[kind].items() if f in fields) for f in {f for fields in index[kind].values() for f in fields}}
        songs, texts, cards = turned("songs"), turned("texts"), turned("cards")
        for n, name in self.game.fields.items():
            chance, sure = index["chance"].get(str(n), []), index["sure"].get(str(n), [])
            fields = {"place": name.partition("/")[0], "discs": ", ".join(map(str, self.disc.on[4][n])), "texts_list": texts.get(n, ["-"])[0], "songs": ", ".join(map(str, songs.get(n, ()))) or "-",
                      "battles_by_chance": ", ".join(map(str, chance)) or "-", "battles_begun": ", ".join(map(str, sure)) or "-", "card_players": ", ".join(map(str, cards.get(n, ()))) or "-"}
            links = [(f"battle {b}", "battles", b) for b in dict.fromkeys(chance + sure) if b in self.game.battles] + [(f"card player {p}", "card_players", p) for p in cards.get(n, ())]
            out.append(Row(n, name or f"field {n}", fields=fields, links=links))
        return out

    # ----------------------------------------------- the game of cards
    def _rows_cards(self):
        left = {}
        for i, m in enumerate(self.game.monsters):
            if m["record"]["card"] < 100:
                left.setdefault(m["record"]["card"], []).append((m["name"], "monsters", i))
        return [Row(i, self.game.card_names[i], fields={"attack": a, "kind": KINDS[k], "guard": g, "ward": w, "monsters": ", ".join(dict.fromkeys(q[0] for q in left.get(i, ()))) or "-"}, links=left.get(i, []))
                for i, (a, k, g, w, _points) in enumerate(self.game.cards.cards)]

    def _shares(self, player) -> list:
        """(card, chance for one place of the hand in percent), the likeliest first."""
        return sorted(((n, c / 2.56) for n, c in self.game.cards.chances(player).items()), key=lambda q: (-q[1], q[0]))

    def _rows_card_players(self):
        where, out = tool("ff9_script").FIELDS_OF["cards"], []
        for i, (hand, skill) in enumerate(self.game.cards.opponents[:128]):
            shares, fields = self._shares(i), where.get(str(i), [])
            rare = [(n, c) for n, c in shares if c < 5] or shares[-1:]
            out.append(Row(i, f"card player {i}", fields={"skill": skill, "hand": hand, "rarest": ", ".join(f"{self._card(n)} {c:.1f} %" for n, c in rare), "fields": ", ".join(map(str, fields)) or "-"},
                           links=[("the hand", "card_hands", hand)] + [(self._card(n), "cards", n) for n, _c in shares] + [(self.game.map_label(f), "fields", f) for f in fields if f in self.game.fields]))
        return out

    def _rows_card_hands(self):
        out = []
        for i, hand in enumerate(self.game.cards.hands):
            often = OrderedDict()
            for n in hand[:12]:
                often[n] = often.get(n, 0) + 1
            out.append(Row(i, f"hand {i}", fields={"often": ", ".join(self._card(n) + (f" x {c}" if c > 1 else "") for n, c in often.items()), "seldom": ", ".join(map(self._card, hand[12:]))},
                           links=[(self._card(n), "cards", n) for n in dict.fromkeys(hand)]))
        return out

    def _rows_collectors(self):
        titles = next(t for n, _what, t in tool("ff9_text").in_programs(self.disc) if n == 54)
        return [Row(i, titles.plain(i), fields={"from_points": n}) for i, n in enumerate(tool("ff9_cards").RANKS)]

    # -------------------------------------------------------- the world
    def _rows_world_battles(self):
        world, out = tool("ff9_world"), []
        rows = self.game._land(self.game._world_states[0][0]).meetings()
        for i, (zone, ground, mist, four, choice) in enumerate(rows):
            shares = [b - a for a, b in zip((0, *world.CHOICES[choice]), (*world.CHOICES[choice], 256))]
            fields = {"zone": zone, "ground": ground, "mist": "yes" if mist else "no", "battles": ", ".join(f"{b} {self.who(b)} ({c} in 256)" for b, c in zip(four, shares)),
                      "used": "from progress 11090" if i >= 254 else "always" if i >= 100 else "before progress 11090"}
            out.append(Row(i, f"zone {zone}, ground {ground}{', mist' if mist else ''}", fields=fields, links=[(f"battle {b}", "battles", b) for b in dict.fromkeys(four) if b in self.game.battles]))
        return out

    def _rows_buried(self):
        out = []
        for i, q in enumerate(self.game.buried):
            fields = {"asks_for": q["needs"], "x": round(q["at"][0] * 8192) if q["at"] else "-", "z": -round(q["at"][1] * 8192) if q["at"] else "-", "digs_within": q["near"] or "-", "calls_within": q["far"] or "-", "holds": q["what"]}
            out.append(Row(i, q["name"], fields=fields, links=[(self.game.thing(n), *((("cards", n - 512)) if n >= 512 else ("things", n))) for n, _many in q["row"]]))
        return out

    def _rows_ways_of_travel(self):
        return [Row(i, name, fields={"by": ("ground", "air", "water", "nothing holds it")[by], "speed": speed, "stopped_by": " ".join(map(str, stops)) or "-"}) for i, (name, by, speed, stops) in enumerate(tool("ff9_world").WAYS)]
