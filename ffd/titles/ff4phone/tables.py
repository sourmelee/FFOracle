"""Data Browser tables of the phone versions, joined over the loaded dumps.

A record keeps its number in every chapter; a chapter leaves out what it does not need. So a joined table takes each
record from the latest chapter that fills it, and ``dumps`` names the chapters whose record is the same. Bits and words are
those of FFSentinel's ``ff4_phone_fields.json``.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import cached_property
from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json, tool
from ..rom_common import Named
from ..schema_tables import Bits, Choice
from .data import NOTHING, SHOP, WORLDS, PhoneGame, clean

#: table -> (label, columns); the order of the list in the browser
TABLES = {
    "monsters": ("Monsters", ["jp", "level", "hp", "exp", "gil", "attack", "defence", "magic_defence", "weak", "race", "drops"]),
    "formations": ("Formations", ["enemies", "acts", "dumps"]),
    "items": ("Items", ["jp", "kind", "price", "power", "hit_or_evade", "element", "status", "equip", "flags"]),
    "spells": ("Spells and attacks", ["jp", "type", "mp", "power", "hit", "kind", "element", "status", "wait"]),
    "commands": ("Commands", ["jp", "wait", "members", "moon_up", "moon_down"]),
    "characters": ("Members", ["jp", "job", "level", "hp", "mp", "commands", "equipment"]),
    "levels": ("Levels", ["member", "level", "exp", "hp", "mp", "strength", "agility", "vitality", "intellect", "spirit", "spells"]),
    "shops": ("Shops and inns", ["kind", "goods", "places"]),
    "chests": ("Chests", ["map", "x", "y", "what", "battle"]),
    "map_headers": ("Map headers", ["map", "tilesets", "palettes", "song", "battle_song", "background", "encounter_rate", "dumps"]),
    "world_encounters": ("Encounters of the worlds", ["world", "x", "y", "group", "rate"]),
    "world_groups": ("Encounter groups of the worlds", ["formations", "dumps"]),
}
#: browser table -> table of the reader
SOURCE = {"monsters": "monsters", "items": "items", "spells": "spells", "commands": "abilities", "characters": "members"}
SHOPS = {0: "tools", 1: "weapons", 2: "armour", 3: "inn"}
WORLD_SQUARES = ((0, "earth", 8, 32), (64, "under", 4, 32), (80, "luna", 1, 64))           # first square, world, squares in a row, tiles of a square


class PhoneTables(DataContext):
    def __init__(self, game: PhoneGame = None):
        self.game = game
        self._rows: Dict[str, List[Row]] = {}
        self._index: Dict[str, dict] = {}
        self._maps, self._emaps, self._names = {}, {}, {}
        shown = [k for k in TABLES if game is None or not (game.later and k == "world_encounters" and not game.world_numbers)]
        self.specs = {k: TableSpec(k, TABLES[k][0], TABLES[k][1]) for k in shown}
        self.words = game.fields if game else load_json("data/ff4_phone_fields.json")

    def available(self) -> bool:
        return self.game is not None

    # ---------------------------------------------------- documentation
    def meaning(self, key, name):
        notes = self.words["notes"].get(SOURCE.get(key, key), {})
        return notes.get(name) or {"dumps": "the loaded dumps that hold this record as it is shown", "jp": "name in the file"}.get(name, "")

    def byte_map(self, key):
        return {}

    def engine_view(self, key, row):
        return []

    # ---------------------------------------------------------- records
    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no dump loaded")
            rows = getattr(self, "_rows_" + key)() if hasattr(self, "_rows_" + key) else self._joined(key)
            self._index[key] = {row.id: row for row in rows}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid):
        self.rows(key)
        return self._index[key].get(rid)

    @cached_property
    def _bitsets(self) -> dict:
        game = load_json("schemas/ff4_snes.json")["bitsets"]
        return {**{k: [n or f"bit {i}" for i, n in enumerate(names)] for k, names in game.items()},
                **{k: [n or f"bit {i}" for i, n in enumerate(names)] for k, names in self.words["bitsets"].items()}, "members": self.game.members}

    def _raw(self, key) -> Dict[int, tuple]:
        """Number -> (record, labels of the dumps with the same record)."""
        cache = self.__dict__.setdefault("_raws", {})
        if key not in cache:
            P, out = tool("ff4_phone"), {}
            for part in self.game.bases:
                for i, record in enumerate(P.TABLES[SOURCE[key]](part.phone.files)[0]):
                    if record["name"].strip("-") and i not in out:
                        out[i] = record, [part.dump]
                    elif i in out and record == out[i][0]:
                        out[i][1].append(part.dump)
            cache[key] = dict(sorted(out.items()))
        return cache[key]

    def names(self, key, i) -> tuple:
        """(English, Japanese) name of a record; the English one only with the American cartridge."""
        cache = self._names.setdefault(key, {})
        if i not in cache:
            record = self._raw(key).get(i)
            japanese = record[0]["name"].strip() if record else ""
            cache[i] = self._english(key, i, japanese), japanese
        return cache[i]

    def _english(self, key, i, japanese) -> str:
        if key == "characters":
            return self.game.members[i] if i < len(self.game.members) else ""
        if self.game.disc is not None and japanese:        # the PSP disc has every name in English
            name = self.game.disc.english(japanese, {"monsters": "monsters", "items": "items", "spells": "spells", "commands": "abilities_later"}.get(key, ""), i)
            if name:
                return name
        if self.game.usa is None or not japanese:
            return ""
        there = tool("ff4_phone_snes").number_there(SOURCE[key], i, self.game.japan, japanese)
        names = self.game.usa.names(key, plain=True)
        name = names[there] if there is not None and there < len(names) else ""
        return "" if name in ("Dummy", "") else name

    def name(self, key, i) -> str:
        """English name where there is one, else the Japanese."""
        if key == "formations":
            found = Counter(self.name("monsters", n) for n in self.enemies(i))
            return ", ".join(f"{n} x{c}" if c > 1 else n for n, c in found.items() if n)
        if key == "map_headers":
            return self.game.place(i)
        if key in SOURCE:
            english, japanese = self.names(key, i)
            return english or japanese
        row = self.row(key, i)
        return row.name if row else ""

    def named(self, key, i):
        return Named(i, self.name(key, i))

    def _joined(self, key):
        source, rows = SOURCE[key], []
        bits, words = self.words["bits"].get(source, {}), self.words["words"].get(source, {})
        for i, (record, dumps) in self._raw(key).items():
            fields, links = {}, []
            for name, value in record.items():
                if name in ("name", "info", "help"):
                    continue
                if name in bits:
                    value = Bits(value | record.get("equip_high", 0) << 32 if name == "equip" else value, self._bitsets[bits[name]])
                elif name in words:
                    value = Choice(value, words[name])
                fields[name] = value
            fields.pop("equip_high", None)
            self._link(key, fields, links)
            fields["dumps"] = dumps
            english, japanese = self.names(key, i)
            rows.append(Row(i, english or japanese, japanese, clean(record.get("info", record.get("help", ""))), fields=fields, links=links))
        return rows

    def _link(self, key, fields, links):
        """Numbers that name records of other tables."""
        def many(name, table, least=1):
            fields[name] = [self.named(table, n) if n >= least else n for n in fields[name]]
            links.extend(self._links(name.rstrip("s"), table, [n for n in fields[name] if n >= least]))

        def one(name, table):
            if fields[name] > 0:
                fields[name] = self.named(table, fields[name])
                links.extend(self._links(name.replace("_", " "), table, [fields[name]]))
        if key == "monsters":
            many("drops", "items")
        elif key == "items":
            one("battle_spell", "spells")
            one("hit_spell", "spells")
        elif key == "characters":
            many("commands", "commands", 0)
            many("equipment", "items")

    # ---------------------------------------------------------- battles
    def _formations(self) -> Dict[int, tuple]:
        cache = self.__dict__.setdefault("_forms", {})
        if not cache:
            B, found = tool("ff4_phone_battle"), {}
            for part in self.game.bases:
                for i, form in B.formations(part.phone.files["btl/form.bin"])[0].items():
                    if i not in found:
                        found[i] = form, [part.dump]
                    elif form == found[i][0]:
                        found[i][1].append(part.dump)
            cache.update(sorted(found.items()))
        return cache

    def enemies(self, formation: int) -> List[int]:
        return [m[0] for m in self._formations().get(formation, ({"monsters": ()},))[0]["monsters"]]

    def _rows_formations(self):
        rows = []
        for i, (form, dumps) in self._formations().items():
            ids = self.enemies(i)
            rows.append(Row(i, self.name("formations", i), fields={"enemies": [self.named("monsters", n) for n in ids], "places": [m[1:3] for m in form["monsters"]], "states": [m[3] for m in form["monsters"]],
                                                                 "acts": form["acts"], "dumps": dumps}, links=self._links("enemy", "monsters", ids)))
        return rows

    def _groups(self):
        """Encounters of the worlds of each dump."""
        M = tool("ff4_phone_media")
        return [(part, found) for part in self.game.bases if (found := M.world_encounters(part.phone))]

    def _rows_world_groups(self):
        found = {}
        for part, world in self._groups():
            for i, group in world["groups"].items():
                if i not in found:
                    found[i] = group, [part.dump]
                elif group == found[i][0]:
                    found[i][1].append(part.dump)
        rows = []
        for i, (group, dumps) in sorted(found.items()):
            ids = list(dict.fromkeys(n for _w, n, _m in group))
            rows.append(Row(i, " / ".join(filter(None, dict.fromkeys(self.name("formations", n) for n in ids))), fields={
                "formations": [self.named("formations", n) for _w, n, _m in group], "shares": [w for w, _n, _m in group],
                "moon": ["any phase" if m == 4 else f"phase {m}" for _w, _n, m in group], "dumps": dumps}, links=self._links("met", "formations", ids)))
        return rows

    def _rows_world_encounters(self):
        rows, seen = [], set()
        for part, world in self._groups():
            same = bytes(world["squares"]), tuple(world["rates"])
            if same in seen:
                continue
            seen.add(same)
            for first, name, wide, size in WORLD_SQUARES:
                for k in range(first, 81 if name == "luna" else first + (64 if name == "earth" else 16)):
                    x, y, group = (k - first) % wide * size, (k - first) // wide * size, world["squares"][k]
                    rows.append(Row(len(rows), f"{WORLDS[name]} {x},{y}", fields={"world": WORLDS[name], "x": x, "y": y, "group": self.named("world_groups", group) if group else "none", "rate": world["rates"][k], "dumps": [part.dump]},
                                    links=self._links("group", "world_groups", [group])))
        return rows

    # ---------------------------------------------------------- members
    def _rows_commands(self):
        users, rows = defaultdict(list), self._joined("commands")
        for i, (record, _dumps) in self._raw("characters").items():
            for n in record["commands"]:
                users[n].append(i)
        for row in rows:
            row.fields = {"members": [self.name("characters", n) for n in users[row.id]], **row.fields}
            row.links = [("member", "characters", n) for n in users[row.id]]
        return rows

    def _rows_levels(self):
        rows, P = [], tool("ff4_phone")
        kept = {}
        for part in self.game.bases:                       # a chapter has empty tables of members it does not know
            table = defaultdict(list)
            for record in P.levels(part.phone.files)[0]:
                table[record["who"]].append(record)
            for who, records in table.items():
                if who not in kept and any(r["exp"] for r in records):
                    kept[who] = records, part.dump
        for who, (records, dump) in sorted(kept.items()):
            name = self.name("characters", who)
            for r in records:
                spells = [n for n in r["spells"] if n > 0]
                gain = lambda a, b: r[a] if r[a] == r[b] else f"{r[a]} to {r[b]}"
                rows.append(Row(100 * who + r["level"], f"{name}, level {r['level']}", fields={
                    "member": name, "level": r["level"], "exp": r["exp"], "hp": gain("hp_low", "hp_high"), "mp": gain("mp_low", "mp_high"),
                    **{k: r[k] for k in ("strength", "agility", "vitality", "intellect", "spirit")}, "spells": [self.named("spells", n) for n in spells], "dumps": [dump]},
                    links=[("spell", "spells", n) for n in spells] + [("member", "characters", who)]))
        return rows

    # ------------------------------------------------------------- maps
    def goods(self, d) -> tuple:
        """(kind, [item]) of a shop command, or ("inn", [price])."""
        kind, values = SHOPS.get(d[0], f"shop {d[0]}"), [d[k] << 8 | d[k + 1] for k in range(2, 2 + 2 * d[1], 2) if k + 1 < len(d)] if d[0] != 3 else [d[1] << 8 | d[2]]
        return kind, [v for v in values if v != NOTHING]

    def _rows_shops(self):
        """Shops have no numbers: they stand in the commands of the maps. Equal ones are one record."""
        found = {}
        for number in self.game._maps:
            for _e, script in self.game._parsed(number)["events"]:
                for op, d in script:
                    if op == SHOP:
                        found.setdefault((d[0], bytes(d)), []).append(self.game.place(number))
        self._shop_ids = {d: i for i, (_k, d) in enumerate(sorted(found))}
        rows = []
        for i, ((_kind, d), places) in enumerate(sorted(found.items())):
            kind, goods = self.goods(d)
            inn = kind == "inn"
            rows.append(Row(i, f"inn: {goods[0]} gil" if inn and goods else f"{kind}: " + ", ".join(self.name("items", n) for n in goods), body=d, fields={
                "kind": kind, "goods": goods if inn else [self.named("items", n) for n in goods], "places": list(dict.fromkeys(places))}, links=[] if inn else self._links("sells", "items", goods)))
        return rows

    def shop_of(self, d):
        self.rows("shops")
        return self._shop_ids.get(bytes(d))

    def _chest(self, e) -> tuple:
        """(kind: 0 item, 1 gil, 2 nothing; what; formation or None; flag)"""
        chest = tool("ff4_phone_media").chest(e, self.game.later)
        return chest["kind"], chest["what"], chest["battle"], chest["flag"]

    def _links(self, label, table, numbers) -> list:
        """Links to those records that the loaded dumps hold."""
        there = {"formations": self._formations}.get(table, lambda: self._raw(table) if table in SOURCE else {n: 1 for n in numbers if self.row(table, n)})()
        return [(label, table, int(n)) for n in dict.fromkeys(numbers) if n in there]

    def chest_text(self, item) -> str:
        kind, what, fight, _flag = self._chest(item["raw"])
        text = self.name("items", what) if kind == 0 else f"{what} gil" if kind == 1 else "nothing"
        return text + (f", guarded by {self.name('formations', fight)}" if fight is not None else "")

    def _rows_chests(self):
        rows = []
        for number in self.game._maps:
            for item in self.game.objects(number)["chests"]:
                kind, what, fight, flag = self._chest(item["raw"])
                rows.append(Row(item["number"], self.chest_text(item), "", self.game.place(number), body=item["raw"], fields={
                    "map": Named(self.game._maps[number][1], self.game.place(number)), "x": item["x"], "y": item["y"], "what": self.named("items", what) if kind == 0 else f"{what} gil" if kind == 1 else "nothing",
                    "battle": self.named("formations", fight) if fight is not None else "", "flag": flag, "dumps": self.game.sources(number)},
                    links=self._links("holds", "items", [what] if kind == 0 else []) + self._links("fight", "formations", [] if fight is None else [fight])))
        return rows

    def _rows_map_headers(self):
        rows = []
        for number in self.game._maps:
            h = self.game._parsed(number)
            forms = list(dict.fromkeys(n for _s, _m, n in h["encounters"]))
            fields = {"map": self.game._maps[number][1], **{k: v for k, v in h.items() if k not in ("layers", "ground", "events", "end", "name", "encounters")}}
            fields.update(song=Named(h["song"], self.game.song_title(h["song"]).partition(" ")[2]), battle_song=Named(h["battle_song"], self.game.song_title(h["battle_song"]).partition(" ")[2]),
                          encounters=[self.named("formations", n) for n in forms], events=len(h["events"]), dumps=self.game.sources(number))
            rows.append(Row(number, self.game.place(number), clean(h["name"]), body=self.game._maps[number][2][:54], fields=fields, links=self._links("met", "formations", forms)))
        return rows
