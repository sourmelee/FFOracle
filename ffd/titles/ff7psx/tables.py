"""Data Browser tables of Final Fantasy VII for PlayStation, from FFSentinel's ``ff7_psx.json``.

A record of the game becomes a row whose bits, links and names are put in words; what a field means and which routine reads it
comes from the schema. A few tables join what lies in several files (who sells an item, where one meets a battle). No Tk.
"""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import tool
from ..schema_tables import Bits, Choice

#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["level", "hp", "mp", "strength", "defence", "magic", "magic_defence", "answers", "attacks", "items", "exp", "ap", "gil"]),
    "battles": ("Battles", ["monsters", "kind", "ground", "met_in", "next_battle", "escape_counter"]),
    "attacks": ("Spells, summons, enemy skills", ["mp", "power", "hit", "elements", "statuses", "damage_rule", "targets", "extra", "special"]),
    "limits": ("Limits", ["character", "level", "power", "hit", "elements", "statuses", "damage_rule", "targets", "extra"]),
    "enemy_attacks": ("Attacks of monsters", ["used_by", "mp", "power", "hit", "elements", "statuses", "damage_rule", "extra"]),
    "commands": ("Commands", ["opens", "targets", "steps"]),
    "items": ("Items", ["price", "sold_in", "power", "elements", "statuses", "damage_rule", "extra", "not_allowed"]),
    "weapons": ("Weapons", ["characters", "attack", "hit", "critical", "slots", "growth", "gains", "elements", "price", "sold_in"]),
    "armour": ("Armour", ["defence", "magic_defence", "evade", "magic_evade", "slots", "growth", "gains", "elements", "price", "sold_in"]),
    "accessories": ("Accessories", ["gains", "special_effect", "elements", "statuses", "characters", "price", "sold_in"]),
    "materia": ("Materia", ["kind", "does", "ap", "changes", "price", "sold_in"]),
    "materia_effects": ("What Materia change in who wears them", ["gains"]),
    "shops": ("Shops", ["kind", "sells", "opened_by"]),
    "found": ("Found and given in the fields", ["field", "person", "count"]),
    "characters": ("Characters", ["level_when_joining", "limits", "kills", "uses", "limit_divisor"]),
    "levels": ("Levels", ["character", "level", "experience", "hp", "mp", "strength", "vitality", "magic", "spirit", "dexterity", "luck"]),
    "fields": ("Fields", ["file", "people", "exits", "songs", "battles"]),
    "world_battles": ("Battles on the world map", ["region", "ground", "rate", "battles", "special", "chocobos"]),
    "world_ways": ("Ways from the world into fields", ["first", "second"]),
    "shows": ("Shows of spells and attacks", ["file", "used_by"]),
    "races": ("Prizes of the chocobo races", ["class", "points", "later", "rare"]),
}
#: browser table -> table of the schema that gives its fields
SCHEMA = {"attacks": "attacks", "limits": "attacks", "enemy_attacks": "attacks", "commands": "commands", "items": "items", "weapons": "weapons", "armour": "armour",
          "accessories": "accessories", "materia": "materia", "materia_effects": "materia_effects", "characters": "growth"}
#: what the schema has no words for
MEANING = {
    ("monsters", "answers"): "what an element or a status does to it | HIGH | 800AE42C, 800AB308", ("monsters", "attacks"): "its attacks, with the motion each has | HIGH",
    ("monsters", "items"): "what it leaves behind or what can be stolen, with the chance in 63rds | HIGH", ("monsters", "met_in"): "battles with it",
    ("battles", "monsters"): "who stands there | HIGH", ("battles", "met_in"): "fields and regions whose lists have it, and fields whose scripts begin it", ("battles", "ground"): "number of the ground and its file | HIGH",
    ("enemy_attacks", "used_by"): "monsters that have it among their attacks", ("commands", "steps"): "numbers of the steps that carry it out | HIGH | 800A1798",
    ("materia", "does"): "what it does, by its kind and numbers | HIGH | 800197B8", ("limits", "character"): "whose growth record names it", ("limits", "level"): "level of the limit and place in it",
    ("shops", "opened_by"): "fields whose scripts open it | HIGH", ("found", "field"): "field whose script gives it | HIGH", ("found", "person"): "person of the script that gives it",
    ("levels", "experience"): "needed in all for the level | HIGH | 800156F8", ("levels", "hp"): "the curve; what a character really gets differs by chance | HIGH | 80015AFC",
    ("world_battles", "battles"): "with chances of 64 | HIGH | 800B7C7C", ("world_battles", "special"): "from behind, from the side, from both sides", ("world_battles", "chocobos"): "only with the Chocobo Lure Materia | HIGH",
    ("shows", "used_by"): "attacks, items and weapons that ask for this program | HIGH | 800D1110", ("races", "points"): "GP when it is not taken | HIGH", ("races", "rare"): "at most one of the three shown | HIGH"}
KINDS = ("items", "weapons", "armour", "accessories")
FIRST = {"items": 0, "weapons": 128, "armour": 256, "accessories": 288}
SLOTS = {0: "", 1: "o", 2: "(o-", 3: "-o)", 5: "O", 6: "(O-", 7: "-O)"}
NONE = {0xFF, 0xFFFF, 0xFFFFFFFF}


class Ff7Tables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.disc = game, game and game.disc
        self._rows, self._maps, self._emaps, self._index = {}, {}, {}, {}
        self.specs = {k: TableSpec(k, label, columns) for k, (label, columns) in TABLES.items()}
        self.schema = self.disc.schema if game else {"tables": {}, "scene": {}, "words": {}, "bitsets": {}}

    def available(self) -> bool:
        return self.game is not None

    # ------------------------------------------------------------ schema
    def _fields(self, key) -> list:
        if key == "monsters":
            return [{**f, "at": f["at"] - 0x20} for f in self.schema["scene"]["monsters"]["fields"]] if self.game else []
        return self.schema["tables"][SCHEMA[key]]["fields"] if key in SCHEMA and self.game else []

    def meaning(self, key, name) -> str:
        if (key, name) in MEANING:
            return MEANING[key, name]
        for f in self._fields(key):
            if f["name"] == name:
                table = self.schema["tables"].get(SCHEMA.get(key), {})
                return " | ".join(x for x in (f.get("note") or name.replace("_", " "), table.get("read_at")) if x)
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            out = {}
            for f in self._fields(key):
                kind, _x, n = f["type"].partition("*")
                out[f["name"]] = list(range(f["at"], f["at"] + int(kind[1:]) // 8 * int(n or 1)))
            self._maps[key] = out
        return self._maps[key]

    def unread_bytes(self, key):
        return sorted(o for name, offs in self.byte_map(key).items() for o in offs if name.startswith("unread"))

    def _say(self, f, v):
        """A value in the words of the schema."""
        if isinstance(v, list):
            return v
        if f.get("bits"):
            names = self.schema["bitsets"][f["bits"]]
            if f.get("zero"):
                v = ~v & (1 << len(names)) - 1
            elif v in NONE and f["bits"] != "characters":
                return 0
            return Bits(v, [n or f"bit {i}" for i, n in enumerate(names)])
        if f.get("ref") == "extra":
            return v
        return v

    def _record(self, key, record) -> dict:
        out = {f["name"]: self._say(f, record[f["name"]]) for f in self._fields(key)}
        if "extra" in out:
            kind, value = out["extra"], record["extra_value"]
            out["extra"] = "" if kind == 0xFF else Choice(kind, {str(kind): tool("ff7_rules").extra_words(kind, value)})
        words = self.schema["words"]["attribute"]
        if "attributes" in out:
            out["gains"] = ", ".join(f"{words.get(str(a), a)} +{n}" for a, n in zip(out.pop("attributes"), out.pop("gains")) if a != 0xFF and n)
        for name in ("special_effect", "element_effect", "status", "show", "impact_picture"):
            if out.get(name) == 0xFF:
                out[name] = ""
        if "slots" in out:
            out["slots"] = " ".join(filter(None, (SLOTS.get(s, "?") for s in out["slots"])))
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
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    @staticmethod
    def item_table(i) -> tuple:
        """(table, number there) of a number in the one row of all items."""
        key = next(k for k in reversed(KINDS) if i >= FIRST[k])
        return key, i - FIRST[key]

    # ---------------------------------------------------------- fighters
    def _rows_monsters(self):
        disc, game, words, bits = self.disc, self.game, self.schema["words"]["answer"], self.schema["bitsets"]
        met, out = defaultdict(list), []
        for row in self.rows("battles"):
            for m in set(row.fields["numbers"]):
                met[m].append(row.id)
        for i in range(disc.MONSTERS):
            m = disc.monster(i)
            if not m:
                continue
            f, links = {x["name"]: self._say(x, m[x["name"]]) for x in self._fields("monsters")}, []
            what = lambda e: (bits["element"][e] if e < 16 else f"element {e}") if e < 32 else bits["status"][e - 32]
            f["answers"] = ", ".join(f"{what(e)}: {words.get(str(a), a)}" for e, a in zip(f.pop("elements"), m["answers"]) if e != 0xFF)
            used = [a for a in m["attacks"] if a != 0xFFFF]
            f["attacks"] = ", ".join(game.attack(a) or str(a) for a in used)
            f["manipulated"] = ", ".join(game.attack(a) or str(a) for a in m["manipulated"] if a != 0xFFFF)
            f["cameras"] = [c for c in m["cameras"] if c != 0xFFFF]
            f["motions"] = [n for n in m["motions"] if n != 0xFF]
            gets = [(t, c) for t, c in zip(m["items"], f.pop("chances")) if t != 0xFFFF]
            f["items"] = ", ".join(f"{game.item(t)} {'stolen' if c >= 128 else 'left'} {c & 127}/63" for t, c in gets)
            f["morphs_into"] = game.item(m["morphs_into"]) if m["morphs_into"] != 0xFFFF else ""
            f["met_in"] = met.get(i, [])
            links += [("attack", "enemy_attacks" if a > 255 else "attacks", a) for a in used if a < 128 or a > 255]
            links += [("item", *self.item_table(t)) for t, _c in gets] + ([("morphs into", *self.item_table(m["morphs_into"]))] if m["morphs_into"] != 0xFFFF else [])
            links += [("battle", "battles", b) for b in f["met_in"]]
            at = 0x298 + 184 * m["place"]
            out.append(Row(i, m["name"].strip(), body=disc.scenes[m["scene"]][at + 0x20:at + 184], fields=f, links=links))
        return out

    @cached_property
    def _meetings(self) -> Dict[int, list]:
        """Battle -> [(where in words, link)]."""
        out, game = defaultdict(list), self.game
        for number, f in game.fields.items():
            lists = {b for t in f.battles if t["used"] for b, w in (*t["battles"], *t["special"]) if w}
            for b in sorted(lists):
                out[b].append((game.place(number), ("field", "fields", number)))
            for who in range(len(f.people)):
                for start, end in f.scripts(who).values():
                    for _p, c, x in f.steps(start, end):
                        if c == 0x70 and not x[0]:
                            b, where = x[1] | x[2] << 8, f"{game.place(number)}, by script"
                            if all(where != w for w, _l in out[b]):
                                out[b].append((where, ("field", "fields", number)))
        for row in self.rows("world_battles"):
            for b in row.fields["numbers"]:
                out[b].append((row.name, ("world battles", "world_battles", row.id)))
        return out

    def _rows_battles(self):
        disc, game, out = self.disc, self.game, []
        kinds, stages = self.schema["words"]["kinds"], disc.stage_files()
        for n in range(disc.BATTLES):
            b = disc.battle(n)
            if not b["places"]:
                continue
            s, met = b["setup"], self._meetings.get(n, [])
            numbers = [p["monster"] for p in b["places"]]
            f = {"monsters": disc.battle_name(n), "numbers": numbers, "kind": Choice(s["kind"], kinds), "ground": s["stage"], "met_in": ", ".join(dict.fromkeys(w for w, _l in met)),
                 "next_battle": s["next_battle"] if s["next_battle"] != 0xFFFF else "", "escape_counter": s["escape_counter"], "arena_battles": s["arena_battles"], "flags": s["flags"], "first_camera": s["first_camera"],
                 "places": [p["position"] for p in b["places"]], "rows": [p["row"] for p in b["places"]]}
            links = [("monster", "monsters", m) for m in dict.fromkeys(numbers)] + list(dict.fromkeys(link for _w, link in met))
            if s["next_battle"] != 0xFFFF:
                links.append(("next battle", "battles", s["next_battle"]))
            out.append(Row(n, disc.battle_name(n), fields=f, links=links))
        return out

    def _show_link(self, kind, record):
        files = self.game.shows.list(kind)
        name = files[record["show"]] if record["show"] < len(files) else None
        return [("show", "shows", self.game.shows.files.index(name))] if name else []

    def _rows_attacks(self):
        disc, out = self.disc, []
        for i in range(128):
            r = disc.fields("attacks", i)
            kind = "magic" if i < 56 else "summons" if i < 72 else "enemy skills" if i < 96 else "limits"
            out.append(Row(i, self.game.attack(i), desc=disc.texts("magic_help")[i] if i < len(disc.texts("magic_help")) else "", body=disc.row("attacks", i), fields=self._record("attacks", r), links=self._show_link(kind, r)))
        return out

    def _rows_limits(self):
        disc, whose, out = self.disc, {}, []
        for m in range(9):
            for k, n in enumerate(disc.fields("growth", m)["limits"]):
                if n != 0xFF:
                    whose.setdefault(n - 128, (m, f"{k // 3 + 1}, {'first' if k % 3 == 0 else 'second' if k % 3 == 1 else 'third'}"))
        name, at, _n = disc.LIMITS
        for i in range(128):
            r, label = disc.limit(i), self.game.attack(128 + i)
            if not label and i not in whose:
                continue
            m, level = whose.get(i, (None, ""))
            f = {"character": tool("ff7_psx").CHARACTERS[m] if m is not None else "", "level": level, **self._record("attacks", r)}
            help_ = disc.texts("magic_help")
            out.append(Row(i, label, desc=help_[128 + i] if 128 + i < len(help_) else "", body=disc.read(name)[at + 28 * i:at + 28 * i + 28], fields=f,
                           links=([("character", "characters", m)] if m is not None else []) + self._show_link("limits", r)))
        return out

    def _rows_enemy_attacks(self):
        disc, users, out = self.disc, defaultdict(list), []
        for i in range(disc.MONSTERS):
            for a in (disc.monster(i) or {}).get("attacks", ()):
                if i not in users[a]:
                    users[a].append(i)
        for n, (name, r, scenes) in sorted(self.game.enemy_attacks.items()):
            f = {"used_by": ", ".join(self.game.monster(m) for m in users.get(n, ())), **self._record("attacks", r), "groups": scenes}
            out.append(Row(n, name.strip(), fields=f, links=[("monster", "monsters", m) for m in users.get(n, ())] + self._show_link("enemies", r)))
        return out

    def _rows_commands(self):
        disc, steps, out = self.disc, tool("ff7_rules").command_steps(self.disc), []
        for i in range(32):
            f = self._record("commands", disc.fields("commands", i))
            out.append(Row(i, disc.names("commands")[i].strip(), desc=(disc.texts("command_help") + [""] * 32)[i], body=disc.row("commands", i), fields={**f, "steps": list(steps[i][4]), "motion": steps[i][1]}))
        return out

    # ------------------------------------------------------------ items
    @cached_property
    def _sold(self) -> Dict[tuple, list]:
        """(is Materia, number) -> shops."""
        out = defaultdict(list)
        for i in range(tool("ff7_menus").SHOP_COUNT):
            for what in self.game.menus.shop(i)[1]:
                out[what].append(i)
        return out

    @cached_property
    def _given(self) -> Dict[tuple, list]:
        """(is Materia, number) -> rows of ``found``."""
        out = defaultdict(list)
        for row in self.rows("found"):
            out[row.fields["is_materia"], row.fields["number"]].append(row)
        return out

    def _trade(self, materia, n) -> tuple:
        """(fields, links) of what every item has: its price, who sells it, where it is found."""
        shops, found = self._sold.get((materia, n), []), self._given.get((materia, n), [])
        price = self.game.menus.price(materia, n)
        f = {"price": price if price > 2 else "", "sold_in": shops, "found_in": ", ".join(dict.fromkeys(r.fields["field"] for r in found))}
        return f, [("shop", "shops", s) for s in shops] + [("found", "found", r.id) for r in found]

    def _things(self, key, help_name):
        disc, out = self.disc, []
        names, helps = disc.names(key), disc.texts(help_name)
        for i in range(self.schema["tables"][key]["count"]):
            if not names[i].strip():
                continue
            record = disc.fields(key, i)
            f, links = self._trade(False, FIRST[key] + i)
            links += self._show_link("items", record) if key == "items" else []
            out.append(Row(i, names[i].strip(), desc=helps[i] if i < len(helps) else "", body=disc.row(key, i), fields={**self._record(key, record), **f}, links=links))
        return out

    def _rows_items(self):
        return self._things("items", "item_help")

    def _rows_weapons(self):
        return self._things("weapons", "weapon_help")

    def _rows_armour(self):
        return self._things("armour", "armour_help")

    def _rows_accessories(self):
        return self._things("accessories", "accessory_help")

    def _rows_materia(self):
        disc, rules, out = self.disc, tool("ff7_rules"), []
        for i in range(96):
            name = disc.names("materia")[i].strip()
            if not name:
                continue
            r, (kind, does) = disc.fields("materia", i), rules.materia_words(disc, i)
            f, links = self._trade(True, i)
            effect = r["equip_effect"]
            out.append(Row(i, name, desc=disc.texts("materia_help")[i], body=disc.row("materia", i), links=links + ([("changes", "materia_effects", effect)] if effect < 24 else []),
                           fields={**self._record("materia", r), "kind": kind, "does": does, "ap": [100 * a for a in r["ap"] if a != 0xFFFF], "changes": self._changes(effect) if effect < 24 else "", **f}))
        return out

    def _changes(self, i) -> str:
        words = (*self.schema["words"]["attribute"].values(), "HP %", "MP %")
        return ", ".join(f"{w} {n:+}" for w, n in zip(words, self.disc.fields("materia_effects", i)["gains"]) if n)

    def _rows_materia_effects(self):
        return [Row(i, self._changes(i) or "nothing", body=self.disc.row("materia_effects", i), fields={"gains": self.disc.fields("materia_effects", i)["gains"]}) for i in range(24)]

    def _rows_shops(self):
        menus, openers, out = self.game.menus, self.game.menus.openers(), []
        kinds = menus.shop_kinds()
        for i in range(tool("ff7_menus").SHOP_COUNT):
            kind, items = menus.shop(i)
            fields = [self.disc.fields_list().index(f) for f in openers.get(i, {})]
            places = ", ".join(self.game.place(n) for n in fields)
            links = [("sells", "materia", n) if m else ("sells", *self.item_table(n)) for m, n in items] + [("field", "fields", n) for n in fields]
            out.append(Row(i, f"{kinds[kind]}" + (f", {places}" if places else ""), links=links,
                           fields={"kind": kinds[kind], "sells": ", ".join(f"{menus.name(m, n).strip()} {menus.price(m, n)}" for m, n in items), "opened_by": places}))
        return out

    def _rows_found(self):
        """Every command of a field's script that gives an item, a Materia or money with fixed numbers."""
        out, game = [], self.game
        for number, f in game.fields.items():
            for who, person in enumerate(f.people):
                seen = set()
                for start, end in f.scripts(who).values():
                    for p, c, x in f.steps(start, end):
                        if c not in (0x58, 0x5B, 0x39) or x[0] or p in seen or c == 0x5B and x[1]:
                            continue
                        seen.add(p)
                        fields = {"field": game.place(number), "field_number": number, "person": person, "person_number": who, "is_materia": c == 0x5B, "at": f"{p:04X}"}
                        if c == 0x58:
                            n = x[1] | x[2] << 8
                            name, count, link = game.item(n), x[3], [("item", *self.item_table(n))] if n < 320 else []
                        elif c == 0x5B:
                            n = x[2]
                            name, count, link = self.disc.names("materia")[n].strip() if n < 96 else "", 1, [("Materia", "materia", n)] if n < 96 else []
                        else:
                            n = -1
                            name, count, link = "gil", x[1] | x[2] << 8 | x[3] << 16 | x[4] << 24, []
                        out.append(Row(len(out), name, fields={**fields, "number": n, "count": count}, links=link + [("field", "fields", number)]))
        return out

    def found_in(self, number) -> list:
        kept = getattr(self, "_found_by_field", None)
        if kept is None:
            kept = self._found_by_field = defaultdict(list)
            for row in self.rows("found"):
                kept[row.fields["field_number"]].append(row)
        return kept.get(number, [])

    # ----------------------------------------------------------- characters
    def _rows_characters(self):
        disc, out = self.disc, []
        for i in range(9):
            r = disc.fields("growth", i)
            f = {**self._record("characters", r), "limits": ", ".join(self.game.attack(n) for n in r["limits"] if n != 0xFF)}
            out.append(Row(i, tool("ff7_psx").CHARACTERS[i], body=disc.row("growth", i), fields=f, links=[("limit", "limits", n - 128) for n in r["limits"] if n != 0xFF]))
        return out

    def _rows_levels(self):
        rules, out = tool("ff7_rules"), []
        for m in range(9):
            growth = rules.Growth(self.disc, m)
            for level in range(2, 100):
                f = {"character": tool("ff7_psx").CHARACTERS[m], "level": level, "experience": growth.experience(level), **{k: growth.aim(k, level) for k in ("hp", "mp", "strength", "vitality", "magic", "spirit", "dexterity", "luck")}}
                out.append(Row(100 * m + level, f"{f['character']} {level}", fields=f, links=[("character", "characters", m)]))
        return out

    # ------------------------------------------------------------ places
    def _rows_fields(self):
        game, out = self.game, []
        for number, f in game.fields.items():
            ways = list(dict.fromkeys(e["field"] for e in f.gates["exits"] if e["field"] in game.fields))
            fights = list(dict.fromkeys(b for t in f.battles if t["used"] for b, w in (*t["battles"], *t["special"]) if w))
            fields = {"file": f.name, "people": len(f.people), "figures": len(f.models), "texts": len(f.texts), "exits": ", ".join(game.place(w) for w in ways), "songs": game.songs_of(number), "battles": fights}
            out.append(Row(number, game.place(number), fields=fields, links=[("exit", "fields", w) for w in ways] + [("battle", "battles", b) for b in fights]))
        return out

    def _rows_world_battles(self):
        reader, disc, out = tool("ff7_world"), self.disc, []
        table, grounds = reader.battle_table(disc), reader.ground_sets(disc)
        for region, row in enumerate(table):
            for k, (used, rate, fights) in enumerate(row):
                if not used:
                    continue
                ground = reader.GROUND.get(grounds[region][k], str(grounds[region][k]))
                say = lambda part: ", ".join(f"{w}: {b} {disc.battle_name(b)}" for b, w in part if w)
                numbers = list(dict.fromkeys(b for b, w in fights if w))
                out.append(Row(4 * region + k, f"region {region}, {ground}", links=[("battle", "battles", b) for b in numbers],
                               fields={"region": region, "ground": ground, "rate": rate, "battles": say(fights[:6]), "special": say(fights[6:10]), "chocobos": say(fights[10:]), "numbers": numbers}))
        return out

    def _rows_world_ways(self):
        out, game = [], self.game
        for i, ways in enumerate(tool("ff7_world").exits(self.disc)):
            real = [w for w in ways if w[3]]
            if real:
                say = lambda w: f"{game.place(w[3])} at {w[0]},{w[1]}, facing {w[4]}" if w[3] else ""
                out.append(Row(i + 1, game.place(real[0][3]), fields={"first": say(ways[0]), "second": say(ways[1])}, links=[("field", "fields", w[3]) for w in real]))
        return out

    def _rows_shows(self):
        users, out = self.game.shows.users(), []
        table = {"magic": "attacks", "summons": "attacks", "enemy skills": "attacks", "items": "items", "weapons": "weapons", "enemies": "enemy_attacks"}
        for i, name in enumerate(self.game.shows.files):
            mine = users.get(name, [])
            links = [("used by", *(("limits", n - 128) if kind == "limits" and n > 127 else (table.get(kind, "attacks"), n))) for kind, n, _name in mine]
            out.append(Row(i, name.partition("/")[2], fields={"file": name, "used_by": ", ".join(dict.fromkeys(n.strip(' "“”') for _k, _i, n in mine))}, links=links))
        return out

    def _rows_races(self):
        small, out = self.game.small, []
        names = small.prize_names()
        for kind, prizes in small.prizes().items():
            for n, later, points, rare in prizes:
                out.append(Row(len(out), names[n].strip(), fields={"class": kind, "points": points, "later": bool(later), "rare": bool(rare)}))
        return out
