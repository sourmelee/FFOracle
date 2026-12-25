"""Data Browser tables of Final Fantasy for Game Boy Advance, from FFSentinel's ``ff1_gba.json``: those of the PlayStation under the same
names, with what this version adds: magic points, 99 levels, what monsters drop, what equipment raises, and the dungeons of Soul of Chaos."""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property

from ...services.tables import Row
from ..ff1wsc.tables import CHANCES, FIELDS, GROUNDS, INSIDE, OTHER, RIVERS, SEA, SOUTH, WORLD, Ff1WscTables, of_the_famicom as of_wsc
from ..ffsentinel import tool
from ..rom_common import Named
from ..schema_tables import Choice
from ..wsc_common import WscTables
from .data import CHAOS, FIRST, KINDS

OF_CHAOS = 2000                            # rows of the encounters: ten for each floor of Soul of Chaos from here on
NEW_FORMATIONS, OLD_SPELLS, OLD_LEVELS, OLD_MAPS = 256, 90, 49, 124
DEFENDS = {0: "body", 28: "shield or cloak", 42: "head", 58: "hands"}
STATS = ("strength", "stamina", "agility", "intelligence", "hp_percent", "mp_percent")
_OLD = ("critical", "second_list", "vitality", "damage")


class Ff1GbaTables(Ff1WscTables):
    BOOK = "ff1_gba"
    TABLES = {}
    for _key, _spec in Ff1WscTables.TABLES.items():
        TABLES[_key] = {
            "monsters": (_spec[0], [*_spec[1], "agility", "intelligence", "drops"]), "items": (_spec[0], ["kind", "price", "sells_for", "does", "sold_in", "in_chests", "dropped_by", "told"]),
            "weapons": (_spec[0], ["damage", "hit", "critical", "elements", "strong_against", "casts", "raises", "worn_by", "price"]), "armour": (_spec[0], ["part", "absorb", "weight", "resists", "casts", "raises", "worn_by", "price"]),
            "spells": (_spec[0], ["kind", "cost", "chance", "power", "elements", "whom", "price", "learnt_by", "told"]), "classes": (_spec[0], ["hp", "mp", "strength", "agility", "intelligence", "stamina", "luck", "weapons", "spells"]),
            "levels": (_spec[0], ["class", "level", "experience", "rises"]), "map_headers": (_spec[0], ["wide", "high", "song", "rate", "encounters", "ways", "rooms"])}.get(_key, _spec)
    TABLES["dungeons"] = ("Dungeons of Soul of Chaos", ["floors", "fixed", "drawn"])
    TABLES["hoards"] = ("Chests of Soul of Chaos", ["floor", "holds"])
    SOURCE = {"monsters": ("monsters",), "formations": ("formations", ("formations", 128)), "weapons": ("weapons",), "armour": ("armour",), "spells": ("spells",), "acts": ("acts",), "classes": ("start",), "levels": ("growth",),
              "chests": ("chests",), "dungeons": ("dungeons",), "items": ("items",)}
    OWN_BYTES = {
        "formations": {"field": [0], "open_bytes": [3, 7, 11, 15, 19], "no_running": [1], "surprise": [2], "monsters": [4, 8, 12, 16], "numbers": [5, 6, 9, 10, 13, 14, 17, 18], "other_numbers": list(range(20, 40))},
        "acts": {"spell_chance": [0], "act_chance": [1], "spells": list(range(2, 11)), "acts": list(range(11, 16))}, "encounters": {"formations": list(range(16))}, "chests": {"holds": [0, 1, 2, 3]},
        "monsters": {"drops": [28, 29, 30]}, "weapons": {"worn_by": [2, 3]}, "armour": {"worn_by": [2, 3]}, "spells": {"learnt_by": [16, 17]}, "levels": {"rises": [0]}, "classes": {"magic_defence": [12], "equipment": [13, 14]},
        "dungeons": {"floors": [0, 2], "fixed": [0, 1, 4, 5, 6, 7], "drawn": [2, 3], "chests": [8, 9, 10, 11]},
        "map_headers": {"wide": [0, 1, 2, 3], "high": [0, 1, 2, 3], "picture_set": [4, 5, 6, 7], "rooms": [8, 9, 10, 11], "own_name": list(range(12, 24)), "open_bytes": list(range(24, 32))}}
    HIDDEN = frozenset(("formations", "acts", "encounters", "chests", "dungeons"))
    FORMATIONS = (*range(128), *range(NEW_FORMATIONS, 369))
    NAMED = {"monsters": ("monsters", 0), "items": ("items", 0), "weapons": ("items", FIRST["weapons"]), "armour": ("items", FIRST["armour"]), "classes": ("classes", 0)}
    MEANING = {
        **{at: " | ".join(part for part in text.split(" | ") if ":" not in part or part.startswith(("HIGH", "MEDIUM", "LOW"))) for at, text in Ff1WscTables.MEANING.items() if at[1] not in _OLD and at[0] not in ("grounds",)},
        ("monsters", "drops"): "what it leaves and the chance of 100 | HIGH", ("monsters", "agility"): "HIGH", ("monsters", "intelligence"): "HIGH", ("monsters", "weak_more"): "bits that the older versions lack | HIGH, what they stand for is open",
        ("monsters", "resists_more"): "bits that the older versions lack | HIGH, what they stand for is open", ("monsters", "open_17"): "open", ("formations", "open_bytes"): "open", ("formations", "other_numbers"): "the second line-up, 128 further on in the list; formations from 256 on have none | HIGH",
        ("formations", "surprise"): "as on the WonderSwan Color | HIGH", ("encounters", "where"): "a field of the world (32 by 32 squares), a kind of ground, a map, or ten floors of a dungeon of Soul of Chaos | HIGH | 805B534",
        ("encounters", "rate"): "chances of 1024 at the first and at the sixteenth step since the last battle | HIGH | 806682C", ("items", "kind"): "by the list it is in | HIGH", ("items", "price"): "gil | HIGH", ("items", "sells_for"): "gil; this version keeps it for each thing | HIGH",
        ("items", "does"): "the row of the spells that it does in battle | HIGH | 226EA4", ("items", "number"): "its number in another list, for the menu: open", ("items", "dropped_by"): "monsters that leave it", ("items", "whom"): "as with the spells | MEDIUM", ("items", "where"): "bit 0 from the menu, bit 1 in battle | MEDIUM", ("items", "power"): "how much it heals or adds | MEDIUM",
        ("weapons", "critical"): "chance of a critical hit, a field of its own here | HIGH", ("weapons", "raises"): "what it adds to the one who has it | HIGH | 801591C to 8015F08", ("armour", "raises"): "what it adds to the one who wears it | HIGH | 80159B4 to 8015F08",
        ("armour", "part"): "by its number: 1 to 27 body, 28 to 41 shields and cloaks, 42 to 57 head, 58 to 70 hands | HIGH", ("weapons", "order"): "its place in the sorted list | MEDIUM", ("armour", "order"): "its place in the sorted list | MEDIUM", ("items", "picture"): "open", ("items", "order"): "its place in the sorted list | MEDIUM",
        ("weapons", "evade"): "HIGH", ("armour", "evades"): "added to the chance to evade | HIGH", ("spells", "cost"): "magic points | HIGH", ("spells", "price"): "gil in a shop | HIGH", ("spells", "learnt_by"): "a set bit allows it | HIGH",
        ("weapons", "worn_by"): "a set bit allows it | HIGH", ("armour", "worn_by"): "a set bit allows it | HIGH", ("weapons", "price"): "gil | HIGH", ("armour", "price"): "gil | HIGH", ("weapons", "sells_for"): "gil | HIGH", ("armour", "sells_for"): "gil | HIGH",
        ("weapons", "elements"): "come into battle as on the WonderSwan Color | MEDIUM", ("weapons", "strong_against"): "as on the WonderSwan Color | MEDIUM",
        ("classes", "equipment"): "worn at the start | HIGH", ("classes", "magic_defence"): "at the start | HIGH", ("classes", "magic"): "highest level of magic at the start | HIGH", ("classes", "hit_a_level"): "what every level adds to the hit, at most 255 | HIGH | 8072358", ("classes", "defence_a_level"): "the same for the defence against magic | HIGH",
        ("classes", "spells"): "that it may learn | HIGH", ("levels", "class"): "the higher class goes on with the same rows | HIGH", ("levels", "level"): "the level that is reached | HIGH", ("levels", "experience"): "in all | HIGH | 8072358",
        ("levels", "rises"): "what rises for certain; without its bit a value rises once in seven, HP and MP rise little | HIGH | 806A190", ("shops", "kind"): "HIGH", ("shops", "goods"): "HIGH", ("shops", "places"): "maps where it stands; 40 to 43 belong to those who sell in Soul of Chaos, one for each ten floors | HIGH | 805B278",
        ("inns", "price"): "gil a night, or for a life | HIGH | 805DC44", ("chests", "holds"): "a thing or a sum of gil; 0: an event gives what is in it | HIGH", ("map_headers", "song"): "its entry in the cartridge's list of songs | HIGH", ("map_headers", "rate"): "chances of 1024 at the first and at the sixteenth step | HIGH | 806682C",
        ("map_headers", "encounters"): "its rows | HIGH | 805B534", ("map_headers", "rooms"): "0 a world with pictures of 128 colours, 1 it has rooms that are shown when one stands inside, 2 none | HIGH", ("map_headers", "picture_set"): "which set of tiles, squares and colours | HIGH",
        ("map_headers", "ground"): "the picture behind a battle | HIGH | 805B278", ("map_headers", "of_chaos"): "its kind of floor, which chooses the monsters; where one comes in; where chests may stand | HIGH | 8064DD0",
        ("grounds", "picture"): "behind a battle | HIGH | 805B534", ("grounds", "formations"): "which rows of the encounters | HIGH | 805B534", ("grounds", "rate"): "chances of 1024 by steps since the last battle | HIGH | 806682C",
        ("acts", "spell_chance"): "HIGH | 8079C74", ("acts", "act_chance"): "HIGH | 8079CBE", ("dungeons", "floors"): "how many | HIGH | 8064DD0", ("dungeons", "fixed"): "floors that are always the same, with their depth | HIGH | 8064DD0", ("dungeons", "drawn"): "maps for the other floors: each is drawn once, in an order that the lot decides | HIGH | 8064DD0",
        ("dungeons", "chests"): "a list for each floor of what its chests hold | HIGH | 805C834", ("map_headers", "own_name"): "three names, the same for most; floors of Soul of Chaos have none of their own | HIGH", ("map_headers", "open_bytes"): "a list and its length: open",
        ("hoards", "floor"): "its depth, 1 the first | HIGH", ("hoards", "holds"): "what its chests hold, whichever map the floor is; the map has the places for them | HIGH | 805C834", ("hoards", "dungeon"): "HIGH"}
    MEANING.update({(table, name): "open" for table, names in {"spells": ("open_3", "open_5", "open_11")}.items() for name in names})
    MEANING.update({(table, name): "0 in every row" for table, names in {"monsters": ("open_29", "open_30", "open_31"), "weapons": ("open_18", "open_19"), "armour": ("open_16",)}.items() for name in names})

    def _record(self, source, i):
        return WscTables._record(self, source, i)

    def _body(self, key, i):
        if key == "formations" and i >= NEW_FORMATIONS:
            return self._record("formations", i)
        if key == "map_headers":
            head = self.game.book["maps"]
            return bytes(self.rom.b[int(head["at"], 16) + head["size"] * i:][:head["size"]])
        if key == "spells" and i - 1 < self.rom.count("spells_learnt"):
            return self._record("spells", i) + self._record("spells_learnt", i - 1)
        return WscTables._body(self, key, i)

    def formation_of(self, number, _row=None):
        """Up to 255 the older numbers, whose bit 7 names the second line-up; from 256 on the new formations."""
        return (number, False) if number >= NEW_FORMATIONS else super().formation_of(number)

    @staticmethod
    def _line_ups(i):
        return (i,) if i >= NEW_FORMATIONS else (i, i | 0x80)

    def name(self, key, i):
        return self.game.own("classes", i) if key == "classes" else super().name(key, i)

    # ---------------------------------------------------------- battles
    @cached_property
    def _dropped(self):
        """Thing -> monsters that leave it."""
        out = defaultdict(list)
        for i in range(self.rom.count("monsters")):
            thing, _chance = self._drop(i)
            if thing is not None:
                out[thing].append(i)
        return out

    def _drop(self, i):
        """(number of the thing or ``None``, chance)"""
        m = self.rom.row("monsters", i)
        kind = tool("ff1_gba").THERE.get(m["drop_kind"])
        return (self.rom.number(kind, m["drop"]) if m["drop_chance"] and kind and m["drop"] else None), m["drop_chance"]

    def _rows_monsters(self):
        rows = super()._rows_monsters()
        for row in rows:
            thing, chance = self._drop(row.id)
            for name in ("drop_kind", "drop", "drop_chance"):
                del row.fields[name]
            row.fields["drops"] = f"{self.game.item(thing)}, {chance} of 100" if thing is not None else "nothing"
            row.links += [("drops", "items", thing)] * (thing is not None)
        return rows

    def _rows_acts(self):
        rows = super()._rows_acts()
        for row in rows:
            raw = self.rom.row("acts", row.id)
            row.fields.update({f"{kind}_chance": f"{min(raw[kind + '_chance'], lot)} of {lot}" if raw[kind + "_chance"] else "never" for kind, lot in (("spell", 200), ("act", 128))})
        return rows

    def _fixed(self):
        return [self.rom.fixed(n)[0] for n in range(self.game.book["fixed_battles"]["count"])]

    def _rows_formations(self):
        rows = []
        for i in self.FORMATIONS:
            raw, kinds, where = self.rom.row("formations", i), self._kinds(i), self._met[i]
            fields = {"monsters": [Named(m, self.name("monsters", m)) for m in kinds], "numbers": [f"{lo} to {hi}" if lo != hi else str(lo) for _m, lo, hi in self._of(i)], "other_numbers": self._line_up(i, True) if i < NEW_FORMATIONS else "",
                      "surprise": raw["surprise"], "no_running": "yes" if raw["no_running"] & 1 else "", "field": Choice(raw["field"], {str(k): v for k, v in FIELDS.items()}), "open_bytes": [value for name, value in raw.items() if name.startswith("open_")], "met_in": [words for _t, _n, words in where] or "nothing names it"}
            rows.append(Row(i, self._line_up(i) or self._line_up(i, True), body=self._body("formations", i), fields=fields, links=[("monster", "monsters", m) for m in kinds] + [("met", t, n) for t, n, _w in where if t]))
        return rows

    def part(self, number, k, many) -> str:
        """What row ``k`` of the ``many`` that a floor of Soul of Chaos has is for."""
        if number in (149, 210, 211):                       # one floor in three forms
            return "on rivers" if k else "on land"
        return f"floors {10 * k + 1} to {10 * k + 10}" if many > 1 else ""

    @cached_property
    def _encounters(self):
        """[(row, where, chances, eight formations)]: the fields of the world, its rivers and sea, the fields that differ on two kinds of ground, the maps, the floors."""
        W, rom, field = self.game.book["world_battles"], self.rom, lambda i: f"World from {32 * (i & 7)},{32 * (i >> 3)}"
        read = lambda at, i=0: list(rom.b[at + 8 * i:at + 8 * i + 8])
        zones, river = int(W["zones"], 16), int(W["river"], 16)
        out = [(i, field(i), None, read(zones, i)) for i in range(64)]
        out += [(RIVERS, "rivers", self._rate(6), read(river)), (SOUTH, "rivers of the south on the Famicom; nothing reads this row", None, read(river, 1)), (SEA, "the sea", self._rate(12), read(river, 2))]
        for name, at in (("3", river + 24), ("4", zones + 0x418)):
            ground = next(k for k in GROUNDS if self._ground(k)[1] == int(name))
            out += [(OTHER[name] + i, f"{field(i)}, on ground {ground}", self._rate(ground), read(at, i)) for i in range(64) if read(at, i) != read(zones, i)]
        for m in self.game.every_map[1:]:
            rows = rom.battles(m)
            for k, numbers in enumerate(rows):
                label = self.game.map_label(m)
                out.append((INSIDE + m, label, self.game.rate(m), numbers) if m < CHAOS else (OF_CHAOS + 10 * (m - CHAOS) + k, f"{label}, {self.part(m, k, len(rows))}".rstrip(", "), self.game.rate(m), numbers))
        return out

    def _ground(self, kind):
        W = self.game.book["world_battles"]
        at = int(W["kinds"], 16) + W.get("kind_size", 4) * (2 * kind if kind < 3 else kind + 3)
        return self.rom.b[at], self.rom.b[at + 1]

    @staticmethod
    def map_of(row):
        """The map that a row of the encounters belongs to, or ``None``."""
        return CHAOS + (row - OF_CHAOS) // 10 if row >= OF_CHAOS else row - INSIDE if row >= INSIDE else None

    def _rows_encounters(self):
        rows = []
        for i, where, rate, numbers in self._encounters:
            m = self.map_of(i)
            fields = {"formations": [Named(self.formation_of(f)[0], self.met(f)) for f in numbers], "chances": [f"{n} of 64" for n in CHANCES], "rate": self._growing(rate) or ("the program decides" if m is not None else "by the kind of ground"), "where": where}
            rows.append(Row(i, where, body=b"".join(f.to_bytes(2, "little") for f in numbers) if m is not None else bytes(numbers), fields=fields,
                            links=[("met", "formations", f) for f in dict.fromkeys(self.formation_of(n)[0] for n in numbers)] + [("map", "map_headers", m)] * (m is not None)))
        return rows

    # ------------------------------------------------------------ things
    def _raised(self, raw) -> str:
        return ", ".join(f"{name.replace('_percent', ' by').replace('hp', 'most HP').replace('mp', 'most MP')} {'+' if raw[name] < 128 else ''}{raw[name] if raw[name] < 128 else raw[name] - 256}{' of 100' if name.endswith('percent') else ''}" for name in STATS if raw[name])

    @cached_property
    def _found(self):
        """Thing -> chests that hold it."""
        out = defaultdict(list)
        for number in self._chests():
            thing = self.game.holds(self.rom.chest(number))[1]
            if thing is not None:
                out[thing].append(number)
        return out

    @cached_property
    def _sold(self):
        """(table, number) of what is sold -> shops."""
        out = defaultdict(list)
        for s in range(self.game.book["shops"]["count"]):
            for listed in self.rom.shop(s)[1]:
                table, number, _name, _gil = self.game.ware(listed)
                if s not in out[table, number]:
                    out[table, number].append(s)
        return out

    @cached_property
    def _hoarded(self):
        """Thing -> rows of the chests of Soul of Chaos."""
        out = defaultdict(list)
        for row in self.rows("hoards"):
            for _label, table, number in row.links:
                if table == "items":
                    out[number].append(row.id)
        return out

    def _rows_items(self):
        rows = []
        for n in self.game.things:
            kind, i = self.rom.split(n)
            price, sells = self.rom.price(n) or ("", "")
            raw = self.rom.row("items", i) if kind == "items" and i < self.rom.count("items") else {}
            does = self.rom.does(i) if kind == "items" else None
            links = [("weapon", "weapons", i)] * (kind == "weapons") + [("armour", "armour", i)] * (kind == "armour") + [("does", "spells", does)] * bool(does)
            links += [("shop", "shops", s) for s in self._sold["items", n]] + [("chest", "chests", c) for c in self._found[n]] + [("Soul of Chaos", "hoards", h) for h in dict.fromkeys(self._hoarded[n])] + [("left by", "monsters", m) for m in self._dropped[n]]
            fields = {"kind": KINDS[kind], "price": price or "", "sells_for": sells or "", "does": Named(does, self.game.act(does)) if does else "", "sold_in": self._sold["items", n], "in_chests": self._found[n],
                      "dropped_by": [Named(m, self.name("monsters", m)) for m in self._dropped[n]], "told": self.game.own("items_told", n), **{k: raw.get(k, "") for k in ("whom", "where", "power", "number", "order", "picture")}}
            rows.append(Row(n, self.game.item(n), body=self._record(kind, i) if raw else b"", fields=fields, links=links))
        return rows

    def _gear(self, key, first):
        rows = []
        for i in range(1, self.rom.count(key)):
            raw = self.rom.row(key, i)
            fields = {k: v for k, v in raw.items() if k not in (*STATS, "classes")}
            fields.update({"elements": self.bits(raw["elements"], "elements"), "strong_against": self.bits(raw["strong_against"], "kinds")} if key == "weapons" else {"resists": self.bits(raw["resists"], "elements"), "part": DEFENDS[max(k for k in DEFENDS if k <= i)]})
            fields.update(casts=self.cast(raw["casts"]), raises=self._raised(raw), worn_by=self._classes(self.rom.classes_of(key, i)))
            rows.append(self._named(key, i, body=self._body(key, i), fields=fields, links=[("thing", "items", first + i)] + [("casts", "spells", raw["casts"])] * bool(raw["casts"])))
        return rows

    def _rows_weapons(self):
        return self._gear("weapons", FIRST["weapons"])

    def _rows_armour(self):
        return self._gear("armour", FIRST["armour"])

    def _rows_spells(self):
        rows, users, having, book = [], defaultdict(list), self._having(), tool("ff1_nes").BOOK
        for i in range(self.rom.count("acts")):
            spell, act, spells, acts = self.rom.acts(i)
            for s in dict.fromkeys(((*spells,) if spell else ()) + (tuple(a + 65 for a in acts) if act else ())):
                users[s] += [("monsters", m) for m in having[i]]
        for table in ("weapons", "armour"):
            for i in range(1, self.rom.count(table)):
                users[self.rom.row(table, i)["casts"]].append((table, i))
        for i in range(1, self.rom.count("items")):
            if self.rom.does(i) is not None:
                users[self.rom.does(i)].append(("items", FIRST["items"] + i))
        for i in range(1, self.rom.count("spells")):
            raw, learnt = self.rom.row("spells", i), i <= self.rom.count("spells_learnt")
            fields = {**raw, "kind": Choice(raw["kind"], {str(int(k, 16)): v for k, v in book["spell_kinds"].items()}), "elements": self.bits(raw["elements"], "elements"), "whom": Choice(raw["whom"], book["whom"]),
                      "power": self.bits(raw["power"], "states") if raw["kind"] in (3, 8, 18) else self.bits(raw["power"], "elements") if raw["kind"] == 10 else raw["power"], "price": raw["price"] if learnt else "", "cost": raw["cost"] if learnt else "",
                      "level": f"{raw['level']}, {'white' if i < 33 else 'black'}" if learnt else "", "learnt_by": self._classes(self.rom.classes_of("spells_learnt", i - 1)) if learnt else "",
                      "told": self.game.own("spells_told", i) if learnt else "", "used_by": [self.name(t, n) for t, n in users[i]]}
            rows.append(Row(i, self.game.act(i), body=self._body("spells", i), fields=fields, links=[("used by", t, n) for t, n in users[i]] + [("shop", "shops", s) for s in self._sold["spells", i]]))
        return rows

    # ------------------------------------------------------------ classes
    def _rows_classes(self):
        rows, rom = [], self.rom
        for c in range(12):
            raw = rom.row("start", c) if c < 6 else {}
            held = {"weapons": [i for i in range(1, rom.count("weapons")) if c in rom.classes_of("weapons", i)], "armour": [i for i in range(1, rom.count("armour")) if c in rom.classes_of("armour", i)],
                    "spells": [i for i in range(rom.count("spells_learnt")) if c in rom.classes_of("spells_learnt", i)]}
            worn = [n for n in (FIRST["weapons"] + raw["weapon"], FIRST["armour"] + raw["armour"]) if n not in FIRST.values()] if raw else []
            fields = {**{k: raw.get(k, "") for k in ("hp", "mp", "strength", "agility", "intelligence", "stamina", "luck", "hit", "evade")}, "magic_defence": raw.get("defends_magic", ""), "magic": raw.get("magic", ""), "equipment": [self.game.item(n) for n in worn] if raw else "",
                      "hit_a_level": rom.row("hit_gain", c)["value"], "defence_a_level": rom.row("defence_gain", c)["value"], **{k: len(v) for k, v in held.items()}, "told": "" if c < 6 else f"from class {c - 6} by the change of class"}
            links = [("wears", "items", n) for n in worn] + [("weapon", "weapons", i) for i in held["weapons"]] + [("armour", "armour", i) for i in held["armour"]] + [("spell", "spells", i + 1) for i in held["spells"]]
            rows.append(Row(c, self.name("classes", c), body=self._body("classes", c) if raw else b"", fields=fields, links=links))
        return rows

    def _rows_levels(self):
        rows, rises = [], self.game.book["rises"]
        for c in range(6):
            for k, (level, total, bits) in enumerate(self.rom.levels(c)):
                rows.append(Row(99 * c + k, f"{self.name('classes', c)}, level {level}", body=self._body("levels", 99 * c + k), fields={"class": Named(c, self.name("classes", c)), "level": level, "experience": total, "rises": [rises[b] for b in range(8) if bits >> b & 1]}, links=[("class", "classes", c)]))
        return rows

    # ------------------------------------------------------------ places
    def _rows_shops(self):
        doors, rows, book = defaultdict(list), [], self.game.book["shops"]
        for number in self.game.every_map[1:]:
            for t in self.game.objects(number)["triggers"]:
                for s in t.get("shops", ()):
                    if number not in doors[s]:
                        doors[s].append(number)
        for i in range(book["count"]):
            kind, goods = self.rom.shop(i)
            wares = [self.game.ware(x) for x in goods]
            rows.append(Row(i, ", ".join(dict.fromkeys(self.game.area(n) for n in doors[i])) + f": {kind}", fields={"kind": Choice(next(int(k) for k, word in book["kinds"].items() if word == kind), book["kinds"]), "goods": [Named(n, f"{name}, {gil} gil") for _table, n, name, gil in wares], "places": [self.game.map_label(n) for n in doors[i]] or "no map"},
                            links=[("sells", table, n) for table, n, _name, _gil in wares] + [("map", "map_headers", n) for n in doors[i]]))
        return rows

    def _rows_chests(self):
        rows, places = [], self._chests()
        for i in range(self.rom.count("chests")):
            (words, thing), here = self.game.holds(self.rom.chest(i)), places.get(i, ())
            rows.append(Row(i, words, body=self._body("chests", i), fields={"holds": words if thing is None else Named(thing, words), "places": [f"{self.game.map_label(n)} at {x},{y}" for n, x, y in here] or "no map has it"},
                            links=[("thing", "items", thing)] * (thing is not None) + [("map", "map_headers", n) for n in dict.fromkeys(n for n, _x, _y in here)]))
        return rows

    def _rows_dungeons(self):
        rows = []
        for d in range(self.rom.count("dungeons")):
            raw = self.rom.row("dungeons", d)
            fixed, drawn = range(raw["first_fixed"], raw["first_fixed"] + raw["fixed"]), range(raw["first_drawn"], raw["first_drawn"] + raw["drawn"])
            rows.append(Row(d, self.game.own("dungeons", d), body=self._body("dungeons", d), fields={"floors": len(fixed) + len(drawn), "fixed": [f"map {m} at floor {self.rom.depth(m)}" for m in fixed], "drawn": f"maps {drawn[0]} to {drawn[-1]}", "chests": f"on {sum(row.id // 100 == d for row in self.rows('hoards'))} floors"},
                            links=[("fixed floor", "map_headers", m) for m in fixed] + [("drawn floor", "map_headers", m) for m in drawn] + [("chests", "hoards", row.id) for row in self.rows("hoards") if row.id // 100 == d]))
        return rows

    def _rows_hoards(self):
        rows = []
        for d in range(self.rom.count("dungeons")):
            raw, name = self.rom.row("dungeons", d), self.game.own("dungeons", d)
            for floor in range(raw["fixed"] + raw["drawn"]):
                held = [self.game.holds(x) for x in self.rom.hoard(d, floor)]
                if held:
                    rows.append(Row(100 * d + floor + 1, f"{name}, floor {floor + 1}", fields={"dungeon": Named(d, name), "floor": floor + 1, "holds": [words if thing is None else Named(thing, words) for words, thing in held]},
                                    links=[("dungeon", "dungeons", d)] + [("holds", "items", thing) for thing in dict.fromkeys(thing for _words, thing in held) if thing is not None]))
        return rows

    def _rows_map_headers(self):
        rows, met = [], defaultdict(list)
        for i, *_rest in self._encounters:
            met[self.map_of(i)].append(i)
        for number in self.game.every_map:
            found, rate, shape, head = self.game.objects(number), self.game.rate(number), self.rom.layer(number), self.rom.header(number)
            ways = list(dict.fromkeys(e["map"] for e in found["exits"] if "map" in e))
            chests, floor = sorted({c["number"] for c in found["chests"]}), self.rom.floor(number)
            of_chaos = [f"kind of floor {floor['kind']}", *(f"one comes in at {x},{y}" for x, y in floor["ways"]), *(f"a chest may stand at {x},{y}{', in a room' if inside else ''}" for x, y, inside in floor["chests"])] if floor["kind"] is not None else ""
            fields = {"wide": len(shape[0]), "high": len(shape), "picture_set": head["tileset"], "rooms": head["kind"], "song": self.game.song(number), "rate": (self._growing(rate) or "") if number != WORLD else "by the kind of ground", "encounters": met[number] if len(met[number]) > 1 else met[number][0] if met[number] else "",
                      "ground": "by the kind of ground" if number == WORLD else self.rom.row("ground_of_map", number)["ground"] if number < self.rom.count("ground_of_map") else "named by the battle", "ways": [self.game.map_label(n) for n in ways], "chests": chests, "of_chaos": of_chaos, "own_name": self.game.own("plans", number), "open_bytes": f"{head['list_length']} at {head['list']:06X}" if head.get("list") else ""}
            rows.append(Row(number, self.game.place(number), body=self._body("map_headers", number), fields=fields,
                            links=[("encounters", "encounters", i) for i in met[number]] + [("way", "map_headers", n) for n in ways] + [("chest", "chests", c) for c in chests]))
        return rows


def of_the_famicom(game, table: str, n: int):
    """The number that the Famicom edition has for record ``n`` of a table, for Compare; what is new keeps a number of its own."""
    own = ("Advance", n)
    if table == "items":
        return game.there["items"].get(n, (None, own))[1]
    if table in ("weapons", "armour"):
        older = next((int(old) for old, new in game.book["from_wsc"][table].items() if new == n), None)
        return own if older is None else older - {"weapons": 64, "armour": 112}[table]
    if table == "spells":
        return own if n > OLD_SPELLS else of_wsc(game, table, n)
    if table == "levels":
        return OLD_LEVELS * (n // 99) + n % 99 if n % 99 < OLD_LEVELS else own
    old = {"monsters": 128, "formations": NEW_FORMATIONS, "acts": 44, "inns": OLD_MAPS, "encounters": INSIDE + OLD_MAPS, "map": OLD_MAPS, "map_headers": OLD_MAPS, "maps": OLD_MAPS, "shops": 40, "chests": 252}
    if n >= old.get(table, n + 1):
        return own
    if table in ("shops", "chests"):
        return tool("ff1_wsc").places(tool("ff1_wsc").BOOK[table]).get(n, ("WonderSwan Color", n))
    return of_wsc(game, table, n)
