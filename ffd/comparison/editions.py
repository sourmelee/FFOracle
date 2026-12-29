"""The loaded editions of a game as ``Side`` objects that the Compare page and ``tools/compare_editions.py`` put next to each other.

A side gives the same five things for every game: data tables, texts, scripts, pictures and maps, each under keys that mean
the same in the other editions of that game. What differs from game to game is in the subclasses here; how two sides are
matched and compared is in ``matching.py``. No Tk.
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from importlib import import_module
from dataclasses import dataclass, fields as dataclass_fields, replace
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple

from .matching import (DIFFERENT, ONLY_A, ONLY_B, RENAMED, SAME, STATES, WORDING, FieldDiff, Line, Pair, RowCompare, align, by_name, by_number,
                       by_text, picture_state, plain_name, plain_text, script_state, without)
from ..services.tables import Row
from ..titles import SAME_FILE, noted
from ..titles.ffsentinel import tool
from ..titles.schema_tables import Bits, Choice

FFD, FF1, FF2, FF3, FF4, FF5, FF6 = "Final Fantasy Dimensions / Legends", "Final Fantasy", "Final Fantasy II", "Final Fantasy III", "Final Fantasy IV", "Final Fantasy V", "Final Fantasy VI"
PARTS = {"tables": "Tables", "texts": "Texts", "scripts": "Events", "battle": "Battle scripts", "pictures": "Pictures", "maps": "Maps"}
PICTURES = {"characters": "Characters", "monsters": "Monsters", "tilesets": "Tilesets", "backgrounds": "Backgrounds", "effects": "Battle effects"}
OF_TILES = ("maps", "tilesets", "backgrounds")                  # pictures with several palettes, one for each tile


@dataclass(frozen=True)
class Shown:
    """A picture or map: ``make()`` draws it."""
    name: str
    make: Callable


class Side:
    """One edition. Keys of tables, fields, maps and pictures are those that all editions of the game share."""
    game = ""
    numbers = ""                           # sides with the same word here number their records, maps and pictures alike
    language = "en"                        # of names in tables and scripts
    languages: Tuple[str, ...] = ("en",)   # of the texts
    has = tuple(PARTS)
    named_tables = ()                      # tables without lasting numbers, always matched by name
    #: other word for ``numbers`` -> tables whose records these editions can still match by ``shared_key``
    lasting: Dict[str, Tuple[str, ...]] = {}

    def __init__(self, key, label):
        self.key, self.label = key, label

    def beside(self, other) -> "Side":
        """This edition as it is laid beside ``other``: itself, or one that says the same in the other's numbers."""
        return self

    # ---------------------------------------------------------- tables
    tables = None                          # DataContext

    def table_list(self) -> Dict[str, str]:
        return {key: spec.label for key, spec in self.tables.specs.items() if self.rows(key)}

    @lru_cache(maxsize=None)
    def rows(self, table) -> dict:
        """Key -> record."""
        try:
            return {self.row_key(table, row): row for row in self.tables.rows(table)}
        except (FileNotFoundError, KeyError):
            return {}

    def row_key(self, table, row):
        return row.id

    def shared_key(self, table, row):
        """What tells a record in the tables of ``lasting``: a number, or a place, that the other edition knows as well."""
        return row.id

    def names(self, table, row) -> Tuple[str, ...]:
        """What a record is called, once per language."""
        return (row.name,)

    def named_by(self, table, row) -> Tuple[str, ...]:
        """Names to match a record by. Records without a name of their own are known by what they hold."""
        if table in ("shops", "encounter_groups") or table == "formations" and row.fields.get("enemies"):
            into, seen = {"shops": None, "formations": "monsters", "encounter_groups": "formations"}[table], []
            ids = row.fields["enemies"] if table == "formations" else [n for _label, _t, n in row.links]
            for t, n in zip([into] * len(ids) if into else [t for _l, t, _n in row.links], ids):
                held = self.rows(t).get(n)
                seen.append(self.named_by(t, held) if held else ("",))
            per = max(map(len, seen), default=0)
            if table == "encounter_groups":
                seen = [x for i, x in enumerate(seen) if x not in seen[:i]]
            return tuple(",".join(x[k] if k < len(x) else "" for x in seen) for k in range(per))
        return self.names(table, row)

    def fields(self, table, row) -> tuple:
        return dict(row.fields), row.links

    def meaning(self, table, name) -> str:
        return self.tables.meaning(table, name) if hasattr(self.tables, "meaning") else ""

    packed: Dict[tuple, Callable] = {}     # (table, field) -> function that takes the value out of a field that holds more

    # ---------------------------------------------------------- others
    text_kinds: Dict[str, str] = {}        # label of texts -> table that ``common`` knows their numbers under

    def texts(self) -> Dict[str, Callable[[], list]]:
        """Label -> function that returns records: per language a list of texts."""
        return {}

    def readable(self, text) -> str:
        """A text for the eye: control codes of lines and pages as line breaks."""
        return text.replace("\r", "")

    def spoken(self, strings) -> str:
        """What a record of texts says, for matching: without who says it where another edition keeps that apart."""
        return " ".join(map(self.readable, strings))

    events = None                          # interface of services.scripts.EventService
    battle = None                          # the same of BscService
    battle_banks: Dict[int, str] = {0: "monsters"}

    def event_maps(self) -> dict:
        """Map key -> (label, group and number for ``events``)."""
        return {(g, n): (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps()}

    def pictures(self, kind) -> Dict[object, Shown]:
        return {}

    def maps(self) -> Dict[object, Shown]:
        return {}

    # ---------------------------------------------------------- scripts as lines
    event_code = ""                        # sides with the same word here have the same event commands ...
    event_operands = ""                    # ... and with the same word here they store the operands alike
    counterparts = False                   # whether ``counterpart`` knows the keys of the editions with other numbers
    shared_code = False                    # whether monster scripts are the same byte code in all editions with ``numbers``

    def name_of(self, table, number) -> str:
        row = self.rows(table).get(number)
        return row.name if row else ""

    def common(self, table, number):
        """The number that the other editions with ``numbers`` use for a record, text (``dialogue``) or script (``event``).
        What only this edition has keeps a number of its own; ``None``: numbers are places and mean nothing elsewhere."""
        return number

    def counterpart(self, part, key):
        """What a script (``scripts``), monster script (``battle``), picture kind or map (``maps``) is called in an edition with other
        numbers; ``None``: not known."""

    def command(self, op):
        """The command number that the other editions use."""
        return op

    def unit(self, text) -> str:
        """A script line with its numbers in the units of the other editions."""
        return text

    def title(self, text) -> str:
        """The title of an event as it is compared."""
        return self.unit(text)

    def event_lines(self, key, tables=None) -> List[Line]:
        """The events of a map. ``tables``: those the other edition has too; a line names records of no others."""
        group, number = self.event_maps()[key][1]
        return self._lines(key, self.events.events(group, number).get("events") or [], tables)

    def _lines(self, key, events, tables) -> List[Line]:
        out = []
        for i, event in enumerate(events):
            title = f"event {i}: {event.get('summary', '')}"
            out.append(Line(title, "event", True, bare=self.title(title), place=(key, i, None)))
            for p in self.events.packets(event["scripts"]):
                bare = without(p.text, [self.name_of(t, n) for _label, t, n in p.links])
                links = [x[1:] for x in p.links if x[1] != "map"]           # maps have the same numbers, and the text gives them
                moved = [(t, self.common(t, n)) for t, n in links]
                for (table, n), (_table, m) in zip(links, moved):
                    if table in ("event", "dialogue") or isinstance(m, int) and m != n:
                        bare = re.sub(rf"\b{n}\b", "@", bare)
                ids = tuple(x for x in moved if x[1] is not None and (tables is None or x[0] in tables or x[0] in ("event", "dialogue")))
                out.append(Line(p.text, self.command(p.op), ids=ids, bare=self.unit(bare), place=(key, i, p.index)))
        return out

    def battle_lines(self, bank, slot) -> List[Line]:
        return [Line(line.text, line.text.strip().split(" ")[0], raw=line.raw if self.shared_code else "", place=(bank, slot, i))
                for i, line in enumerate(self.battle.listing(bank, slot)[1])]


# ------------------------------------------------------------------ cartridges, discs, Final Fantasy VI for Android
class RomSide(Side):
    numbers, shared_code = "rom", True

    def __init__(self, key, label, game, game_name, events, battle):
        super().__init__(key, label)
        self.source, self.game, self.tables = game, game_name, game.tables
        self._events, self._battle = events, battle
        self.languages = getattr(game, "languages", None) or (("ja",) if "Japan" in game.version else ("en",))
        self.language = self.languages[0]

    @cached_property
    def events(self):
        return self._events(self.source)

    @cached_property
    def battle(self):
        return self._battle(self.source)

    def texts(self):
        many = len(self.languages) > 1
        return {label: lambda m=make: [[[t] for t in record] if many else [[record]] for record in m()]
                for label, make in self.source.texts().items()}

    def pictures(self, kind):
        return {p.key: Shown(p.name, p.make) for p in self.source.pictures(kind)}

    def maps(self):
        return {n: Shown(self.source.place(n), lambda n=n: self.source.map_image(n)[0]) for n in self.source.map_numbers}

    def name_of(self, table, number):
        return self.source.place(number) if table == "map" else super().name_of(table, number)

    @lru_cache(maxsize=None)
    def event_maps(self):
        return {n if g == 0 else (g, n): (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps()}


class Ff4Side(RomSide):
    """Japan, Easy Type, USA and the PlayStation number everything alike."""
    event_code = event_operands = "ff4"

    def readable(self, text):
        return re.sub(r"<(?:wait|song) \d+>", "", super().readable(text).replace("<clear>", "\n\n")).strip()

    @lru_cache(maxsize=None)
    def event_maps(self):
        """The maps, then every script by its number."""
        maps = {k: v for k, v in super().event_maps().items() if isinstance(k, int)}
        return {**maps, **{("script", n): (f"script {n}", (None, n)) for n in range(self.source.SCRIPTS)}}

    def event_lines(self, key, tables=None):
        group, number = self.event_maps()[key][1]
        return super().event_lines(key, tables) if group is not None else self._lines(key, [self.events._event(number)], tables)[1:]

    def shared_key(self, table, row):
        return (row.fields["map"], row.fields["x"], row.fields["y"]) if table == "chests" else row.id

    def beside(self, other):
        return Ff4In3dNumbers(self, other) if isinstance(other, Ff4RemakeSide) else self


class Ff4AdvanceSide(RomSide):
    """The Advance version numbers monsters, items, spells and formations like the cartridge and the phones, but not its maps, members and chests.
    The maps are paired by FFSentinel's ``ff4_gba_snes.json``. Its scripts are another language."""
    numbers = "ff4 advance"
    event_code = event_operands = "ff4 advance"
    named_tables = ("encounter_groups", "shops")
    lasting = {"rom": ("monsters", "items", "spells", "formations", "characters", "levels", "learned", "chests", "map_headers", "world_encounters"), "ff4 phone": ("monsters",)}
    counterparts = True
    #: member here -> its row in the cartridge's members, in its lists of growth, and its job; ``None``: the cartridge has no row for the grown Rydia
    MEMBERS = (0, 1, 5, 2, 10, 3, 4, 6, 7, 8, 11, 12, 9, None, 13)
    GROWTH = (0, 1, 5, 2, 13, 3, 4, 6, 7, 8, 17, 18, 10, None)
    LAST_SHARED_MONSTER = 222                  # the row behind it was given to another monster
    WORLDS = {0: 1000, 1: 1001, 2: 1002}

    AREAS = (0, 64, 80)                        # world -> first row of the cartridge's fields of encounters
    LAST_SHARED_SPELL, LAST_SHARED_ITEM = 173, 251
    #: fields that say something else than those of the cartridge with the same name
    OWN = {"monsters": {"scripts": "script", "answers": "script_when_hit"}, "formations": {"places": "dots", "flags": "advance_flags", "flags_2": "advance_flags_2"},
           "items": {"kind": "type", "effect": "spell", "targets": "whom"}, "spells": {"learned": "learned_by"}, "shops": {"places": "opened_in"}, "map_headers": {k: f"advance_{k}" for k in ("layout", "people", "flags", "floor")}}
    #: whom a spell can be aimed at, as bits -> the cartridge's number
    TARGETS = {0x20: 0, 0x05: 1, 0x02: 2, 0x0F: 3, 0x04: 4, 0x85: 5, 0x08: 6, 0x8F: 7}

    def fields(self, table, row):
        """In the units of the cartridge where it has the same."""
        fields, links = super().fields(table, row)
        fields = {self.OWN.get(table, {}).get(k, k): v for k, v in fields.items()}
        if table == "monsters":
            fields["boss"] = int(fields["boss"]) & 1
        elif table == "spells":
            fields.update(not_on_bosses=int(not fields["flags"] >> 7 & 1), one_roll=fields["flags"] >> 4 & 1)
            whom = 5 if fields["targets"] == 5 and not fields["flags"] & 2 else self.TARGETS.get(fields["targets"])       # any one: for a monster that is an enemy
            fields["targets"] = str(fields["targets"]) if whom is None else Choice(whom, self._cartridge["words"]["targets"])
        elif table == "items" and "jobs" in fields:
            names, jobs = self.source.rom.d["bits"]["member"], self._cartridge["bitsets"]["job"]
            fields["flags"] = Bits(sum(0x80 >> k for k in range(3) if fields["flags"] >> k & 1), [""] * 5 + ["far", "throwable", "metal"])
            fields["jobs"] = Bits(sum(1 << jobs.index(n) for i, n in enumerate(names) if fields["jobs"] >> i & 1), jobs)
        elif table == "levels":
            before = self.rows(table).get(row.id - 1)
            fields.update(hp=fields["hp"][0], mp=fields["mp"][0], level=min(fields["level"], 71))
            if before is None:
                fields = {k: v for k, v in fields.items() if k in ("member", "level", "hp", "mp")}
            else:
                fields["exp"] -= before.fields["exp"]
                if row.fields["level"] <= 70:
                    fields.update({k: fields[k] - before.fields[k] for k in ("strength", "agility", "vitality", "wisdom", "will")})
        elif table == "chests" and row.fields["map"] in self.source.partners:
            fields.update(zip(("map", "x", "y"), self.shared_key(table, row)))
        elif table == "world_encounters" and row.id < 200:
            world = self.source.rom.AREAS[row.id // 100]
            fields.update(x=(fields["x"] - world[1]) % (32 * world[3]), y=(fields["y"] - world[2]) % (32 * world[3]))
        return fields, links

    def beside(self, other):
        return Ff4In3dNumbers(self, other) if isinstance(other, Ff4RemakeSide) else self

    @cached_property
    def _cartridge(self) -> dict:
        from ..titles.ffsentinel import load_json
        return load_json("schemas/ff4_snes.json")

    def meaning(self, table, name):
        old = {v: k for k, v in self.OWN.get(table, {}).items()}
        return super().meaning(table, old.get(name, name))

    def shared_key(self, table, row):
        own = ("advance", row.id)
        if table == "monsters":
            return row.id if row.id <= self.LAST_SHARED_MONSTER else own
        if table == "spells":
            return row.id if row.id <= self.LAST_SHARED_SPELL else own
        if table == "items":
            return row.id if row.id <= self.LAST_SHARED_ITEM else own
        if table == "world_encounters":
            return self.AREAS[row.id // 100] + row.id % 100
        if table == "characters":
            return own if self.MEMBERS[row.id] is None else self.MEMBERS[row.id]
        if table == "levels":
            member = self.GROWTH[row.id // 100]
            return own if member is None else 100 * member + row.id % 100
        if table == "learned":
            from ..titles.ff4gba.pictures import JOBS
            return 256 * JOBS[row.id // 256] + row.id % 256
        if table == "map_headers":
            return self.source.partners.get(row.id, (own,))[0]
        if table == "chests":
            there = self.source.partners.get(row.fields["map"])
            return (there[0], row.fields["x"] + there[1], row.fields["y"] + there[2]) if there else own
        return row.id

    def counterpart(self, part, key):
        if part in ("maps", "scripts"):
            return self.WORLDS.get(key) if key in self.WORLDS else self.source.partners[key][0] if key in self.source.partners else None
        if part == "battle":
            return key if key <= self.LAST_SHARED_MONSTER else None
        if part == "monsters":
            return key if key.startswith("monster") and int(key[7:]) <= self.LAST_SHARED_MONSTER else None
        return key if part == "characters" else None

    def battle_lines(self, bank, slot):
        return [Line(line.text, line.text.strip().split(" ")[0], raw=line.raw, place=(bank, slot, i)) for i, line in enumerate(self.battle.listing(bank, slot)[1])]


class PhoneSide(RomSide):
    """Dumps of Final Fantasy IV or The After Years for phones, one or all joined. Both games number monsters, items, spells and commands
    alike. The cartridge has the same numbers for the first 224 monsters and so on, but the readers give it other tables, so it is matched by name."""
    game, numbers = FF4, "ff4 phone"
    event_code = event_operands = "ff4 phone"
    named_tables = ("levels", "shops")
    counterparts = True
    #: fields under the names that the cartridge editions use
    FIELDS = {"monsters": {"attack_count": "attack_blows", "hit": "attack_chance", "absorb": "resists", "immune_status": "immune"},
              "spells": {"wait": "casting_time", "type": "school"}, "levels": {"intellect": "wisdom", "spirit": "will"}}
    #: fields that say where a record is from, not what it is
    DERIVED = ("dumps",)

    def __init__(self, game, label):
        from ..titles.ff4phone.scripts import PhoneAiService, PhoneEventService
        super().__init__(f"{game.key}:{game.view}", label, game, FF4, PhoneEventService, PhoneAiService)
        self.languages, self.language = ("ja",), "en" if game.usa else "ja"

    def names(self, table, row):
        return row.name, row.jp

    def named_by(self, table, row):
        found = super().named_by(table, row)
        japan = self.source.japan
        if japan is None or table not in ("monsters", "items", "spells"):
            return found
        there = tool("ff4_phone_snes").number_there(table, row.id)
        return (*found, japan.names(table, plain=True)[there] if there is not None else "")

    def fields(self, table, row):
        new = self.FIELDS.get(table, {})
        fields, links = super().fields(table, row)
        return {new.get(k, k): v for k, v in fields.items() if k not in self.DERIVED}, links

    def meaning(self, table, name):
        old = {v: k for k, v in self.FIELDS.get(table, {}).items()}
        return super().meaning(table, old.get(name, name))

    def counterpart(self, part, key):
        """The same map or monster of the cartridge (FFSentinel's ``ff4_phone_snes.json``)."""
        pairs = tool("ff4_phone_snes")
        if part in ("maps", "scripts"):
            number = key if isinstance(key, int) else key[1]
            return pairs.partner(number) if isinstance(number, int) and not self.source.later else None
        if part == "battle":
            return pairs.number_there("monsters", key)
        return self._monster_pictures.get(key) if part == "monsters" else None

    @cached_property
    def _monster_pictures(self) -> dict:
        out = {}
        for row in self.tables.rows("monsters"):
            if row.id < 224:
                out.setdefault(self.source.picture_of("monsters", row)[1], f"monster{row.id:03d}")
        return out

    def battle_lines(self, bank, slot):
        return [line for line in super().battle_lines(bank, slot) if line.raw]          # without the heads, which name the dump

    def _key(self, number):
        """Maps that share a number are told apart by their scenario, since the numbers behind them depend on what is loaded."""
        part, own = (self.source.source(number), None) if number in self.source.world_numbers else self.source._maps[number][:2]
        return own if own is not None and number == own else (part.name, own if own is not None else self.source.place(number))

    def row_key(self, table, row):
        return self._key(row.id) if table == "map_headers" else row.id

    def common(self, table, number):
        return self._key(number) if table in ("map", "map_headers") and isinstance(number, int) else number

    def maps(self):
        return {self._key(n): shown for n, shown in super().maps().items()}

    @lru_cache(maxsize=None)
    def event_maps(self):
        return {self._key(n): (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps()}


class Ff6Side(RomSide):
    event_code = event_operands = "ff6"

    def readable(self, text):
        return super().readable(text).replace("<13>", "\n\n").strip()          # the next page

    def common(self, table, number):
        return None if table == "event" else number            # an address

    @lru_cache(maxsize=None)
    def event_maps(self):
        """The maps and what the program starts; ``scripts`` has everything else."""
        return {k: v for k, v in super().event_maps().items() if v[1][0] < 2}

    @cached_property
    def scripts(self) -> Dict[tuple, List[Line]]:
        """Every script by address. The addresses move, so two editions pair them by content."""
        blocks = sorted(n for g, _p, n in self.events.maps() if g == 2)
        return {("script", e["event_id"]): self._lines(("script", e["event_id"]), [e], None)[1:] for n in blocks for e in self.events.events(2, n)["events"]}

    def script_label(self, key):
        return f"CA+{key[1]:05X}"

    def event_lines(self, key, tables=None):
        return self.scripts[key] if key in self.scripts else super().event_lines(key, tables)


ADVANCE_CODES = {"<c28e>": "\n", "<c2b7>": "\n\n", "<c387>": "\u2014", "<c2b3>": "Bartz"}


class Ff5Side(RomSide):
    """SNES, PlayStation and Advance. The Advance has the same scripts in another order and the same commands under other codes."""
    event_code = "ff5"
    packed = {("magic", "mp_cost"): lambda v: int(v) & 0x7F,               # the top bit: Reflect does not stop it
              ("formations", "escape"): lambda v: 0 if int(v) & 0x80 else int(v)}                  # the top bit: no escape
    text_kinds = {"All text": "dialogue", "Dialogue": "dialogue", "Names: jobs": "jobs"}

    def __init__(self, *args):
        super().__init__(*args)
        self.advance = self.source.gba
        self.event_operands = "advance" if self.advance else "snes"

    def readable(self, text):
        if self.advance:
            for code, sign in ADVANCE_CODES.items():
                text = text.replace(code, sign)
            text = re.sub(r"<c2a[5-9ab]>|<c2b0>|<c391>", "", text)                 # colours of a speaker
        return super().readable(text).strip()

    def spoken(self, strings):
        return re.sub(r"^(?:[A-Z][\w'. ]{0,20}: |[^「」]{1,9}「)", "", super().spoken(strings))

    def pictures(self, kind):
        found = super().pictures(kind)
        if self.advance and kind == "monsters":
            new = lambda n: f"monster{self.common('monsters', n):03d}" if n < 256 or 512 <= n < 640 else f"new monster {n}"
            found = {new(int(re.sub(r"\D", "", key))): shown for key, shown in found.items()}
        if self.advance and kind == "characters":                               # new jobs stand before the Mime and the Freelancer
            def shared(key):
                member = re.fullmatch(r"party(\d)_(\d+)", key)
                job = self.common("jobs", int(member[2])) if member else 0
                return key if not member else f"party{member[1]}_{job:02d}" if job >= 0 else f"party{member[1]} new job {-job}"
            found = {shared(key): shown for key, shown in found.items()}
        return found

    @cached_property
    def _scripts(self) -> dict:
        """Own number of a script -> its SNES number."""
        script = self.source.script
        return {script.own_event(i): i for i in range(script.events - 1)} if self.advance else {i: i for i in range(script.events)}

    @cached_property
    def _commands(self) -> dict:
        table = {}
        for op, row in self.source.script.ops.items():
            code = str(row.get("snes") or "")
            table[op] = "actor" if "-" in code else int(code, 16) if code else f"new {op:02x}"
        return table

    def common(self, table, number):
        if self.advance and table == "event":
            return self._scripts.get(number, -number)
        if self.advance and table == "monsters" and number > 255:
            return number - 256 if 512 <= number < 640 else -number        # the bosses; the others are new
        if self.advance and table == "jobs" and number > 19:
            return number - 4 if number in (24, 25) else -number            # Mime and Freelancer; four are new
        if self.advance and table == "dialogue":
            number &= 0x7FFF                                   # the SNES texts begin at 87; three new ones stand before its 2,009th
            return number - 90 if number > 2098 else number - 87
        return number & 0x7FFF if table == "dialogue" else number

    def command(self, op):
        if op == -1:
            return op
        return self._commands.get(op, op) if self.advance else "actor" if 0x80 <= op < 0xA0 else op

    def battle_lines(self, bank, slot):
        out = super().battle_lines(bank, slot)                 # a choice of three actions is code FC on the Advance, FD on the SNES
        return [replace(x, raw="fd" + x.raw[2:]) if self.advance and x.raw.startswith("fc") and "one of" in x.text else x for x in out]

    @lru_cache(maxsize=None)
    def event_maps(self):
        """The maps, then every script by its SNES number."""
        maps = {k: v for k, v in super().event_maps().items() if isinstance(k, int)}
        return {**maps, **{("script", common): (f"script {own}", (None, own)) for own, common in sorted(self._scripts.items(), key=lambda x: x[1])}}

    def event_lines(self, key, tables=None):
        group, number = self.event_maps()[key][1]
        return super().event_lines(key, tables) if group is not None else self._lines(key, [self.events._event(number, "")], tables)[1:]


# ------------------------------------------------------------------ Final Fantasy V for Android
class Ff5AndroidSide(Side):
    """The remake: other numbers than the cartridges, so its records are matched by name. Names of tables and fields are
    those of the cartridge editions where the content is the same (matched over all records with equal names, 2026-12-23)."""
    game, numbers = FF5, "remake"
    event_code = event_operands = "ff5 remake"
    TABLES = {"abilities": "passive_abilities", "levels": "level_table", "command_actions": "command_abilities",
              "weapons": "items", "armour": "items", "consumables": "items"}
    FIELDS = {"monsters": {"attack_multiplier": "multiplier", "immune": "immune_elements", "absorb": "absorbed", "steal": "common_steal",
                           "steal_rare": "rare_steal", "drop": "rare_drop", "drop_always": "drop"}}
    #: fields that mean something else than the cartridges' field of that name
    OWN = {"monsters": ("flags",), "weapons": ("attack_type",), "consumables": ("attack_type", "kind"), "armour": ("flags",), "items": ("kind",),
           "jobs": ("innate",), "formations": ("layout", "flags", "positions"), "shops": ("kind", "title", "count")}
    KINDS = {"weapons": range(1, 16), "armour": range(16, 29), "consumables": (0, 29)}         # item kinds

    def __init__(self, data):
        super().__init__("ff5-android", "Android")
        from ..titles.ff5.data import game_of
        self.data, self.source = data, game_of(data)
        self.tables = self.source.tables
        from ..titles.ff5.data import Ff5BscService, Ff5EventService, msd
        self.languages, self._make = tuple(msd.LANGS), (Ff5EventService, Ff5BscService)

    def table_list(self):
        used = set(self.TABLES.values()) - {"items"}
        labels = {"weapons": "Weapons", "armour": "Armour", "consumables": "Usable items"}
        out = {key: spec.label for key, spec in self.tables.specs.items() if key not in used}
        return {**out, **{key: labels.get(key) or self.tables.specs[own].label for key, own in self.TABLES.items()}}

    @lru_cache(maxsize=None)
    def rows(self, table):
        own, kinds = self.TABLES.get(table, table), self.KINDS.get(table)
        try:
            return {row.id + (table == "levels"): row for row in self.tables.rows(own) if kinds is None or row.fields["kind"] in kinds}
        except (FileNotFoundError, KeyError):
            return {}

    def names(self, table, row):
        return row.name, row.jp

    def fields(self, table, row):
        new = {**self.FIELDS.get(table, {}), **{name: f"{name}_remake" for name in self.OWN.get(table, ())}}
        back = {v: k for k, v in self.TABLES.items() if v != "items"}
        links = [(new.get(label.replace(" ", "_"), label), back.get(t, t), i) for label, t, i in row.links]
        return {new.get(k, k): v for k, v in row.fields.items()}, links

    def meaning(self, table, name):
        old = {v: k for k, v in self.FIELDS.get(table, {}).items()}
        return self.tables.meaning(self.TABLES.get(table, table), old.get(name, name.replace("_remake", "")))

    @cached_property
    def events(self):
        return self._make[0](self.source)

    @cached_property
    def battle(self):
        return self._make[1](self.source)

    def texts(self):
        return self.source.texts()

    def readable(self, text):
        return super().readable(text).replace("(P)", "\n\n")

    def spoken(self, strings):
        return self.readable(strings[0]) if strings else ""

    def pictures(self, kind):
        from ..titles.ff5.pictures import Ff5Pictures
        catalog = Ff5Pictures(self.data)
        return {key: Shown(_first_name(asset.metadata.get("identity")), lambda c=catalog, k=key: c.image(k))
                for key, asset in catalog.build(kind).items()}

    def maps(self):
        from ..titles.ff5.maps import render
        return {key: Shown(self.source.map_name(*key), lambda k=key: render(self.source, self.source.map(*k))[0])
                for key in self.source.map_refs}


def _first_name(identity) -> str:
    """"#5 Goblin / #7 Goblin" -> "Goblin"."""
    return re.sub(r"^#\d+\s*", "", str(identity or "").split(" / ")[0]).strip()


# ------------------------------------------------------------------ Final Fantasy Dimensions / Legends
class _Dimensions(Side):
    game, numbers = FFD, "dimensions"
    event_code = event_operands = "dimensions"
    battle_banks = {0: "monsters", 1: "actions"}
    named_tables = ("shops",)
    scenario = None

    def row_key(self, table, row):
        if table == "maps":
            return row.fields.get("group", self.scenario), row.fields["map"]
        return row.id

    def names(self, table, row):
        return row.name, row.jp

    def unit(self, text):
        return re.sub(r"\b(go to) \d+", r"\1 @", text, flags=re.I)              # a place in the script

    def title(self, text):
        """Without what the event does: its commands follow, and they are compared one by one."""
        return re.sub(r"^(event \d+: [^:]*): .*?(, if (?:(?!, if ).)*)?$", lambda m: m[1] + (m[2] or ""), self.unit(text), flags=re.S)

    #: fields that sum up what else is on the pages, not what is in the record
    DERIVED = {"songs": ("maps",), "jingles": ("maps",), "tilesets": ("maps",), "backgrounds": ("maps",), "shops": ("sites",)}

    def fields(self, table, row):
        fields, links = super().fields(table, row)
        return {k: v for k, v in fields.items() if k not in self.DERIVED.get(table, ())}, links

    def common(self, table, number):
        if table == "maps" and isinstance(number, int):                        # a link gives the row
            return self.row_key(table, self.tables.rows(table)[number])
        return number

    def name_of(self, table, number):
        return super().name_of(table, self.common(table, number))

    def _catalog(self, data, kind, platform):
        from ..services.graphics import GraphicsCatalog
        catalog = GraphicsCatalog(data)
        return catalog, catalog.build(kind, platform)


class DimensionsSide(_Dimensions):
    def battle_lines(self, bank, slot):
        """An effect has one more operand here, 255 where the i-mode has none."""
        return [replace(x, bare=x.text.replace(" p7=255", "")) for x in super().battle_lines(bank, slot)]

    def __init__(self, data):
        super().__init__("ffd-android", "Android (Dimensions)")
        from ..services.names import LANGUAGES
        from ..titles.dimensions.tables import dimensions_tables
        self.data, self.tables, self.languages = data, dimensions_tables(data), LANGUAGES

    @cached_property
    def events(self):
        from ..titles.dimensions.scripts import DimensionsEvents
        return DimensionsEvents(self.tables.assets, self.tables)

    @cached_property
    def battle(self):
        from ..services.scripts import BscService
        return BscService(self.tables.assets, self.tables.records)

    def texts(self):
        from ..titles.dimensions.texts import android_sources
        return android_sources(self.data)

    def pictures(self, kind):
        catalog, found = self._catalog(self.data, kind, "android")
        return {Path(a.metadata["file"]).stem: Shown(_first_name(a.metadata.get("identity")), lambda c=catalog, k=key: c.image(k))
                for key, a in found.items()}

    @lru_cache(maxsize=None)
    def event_maps(self):
        return super().event_maps()

    @cached_property
    def _sheets(self):
        from ..maps.render import android_sheets
        return android_sheets(self.data.obb_files)

    def _draw(self, key):
        from ..maps.android import parse_android_map_engine
        from ..maps.linking import android_preview_map
        from ..maps.render import android_map
        self.events.maps()
        raw = bytes(self.events._maps[key][1])
        head = parse_android_map_engine(raw)
        return android_map(android_preview_map(raw), self._sheets, head["mc_id_slot0"], head["variant_slot0"], head["mc_id_slot1"], head["variant_slot1"])

    def maps(self):
        names = self.tables.names
        return {key: Shown(names.map_name(*key), lambda k=key: self._draw(k)) for key in self.event_maps()}


class LegendsSide(_Dimensions):
    """One i-mode chapter. Its maps get the number of the scenario that the chapter is, when the archive is there to tell."""
    language, languages = "ja", ("ja",)
    #: picture kind -> (pack, name of the same picture on Android); entries and palettes have the same numbers
    STEMS = {"characters": "fldchr{entry}_{palette}", "monsters": "mon{entry}_{palette}", "tilesets": "mc{entry}_{palette}",
             "backgrounds": "btlbg{entry}_{palette}", "effects": "efcimg{bank}_{entry}_{palette}"}

    def __init__(self, data, slot, files, android: Optional[DimensionsSide], whole=True):
        super().__init__(f"ffl-mobile:{slot}", f"i-mode: {slot}")
        from ..services.mobile import MobileAssets
        from ..services.names import imode_names, scenario_of
        from ..titles.dimensions.tables import legends_tables
        self.data, self.slot, self.files, self.android, self._map = data, slot, files, android, None
        self.tables = legends_tables(MobileAssets(files=files), android.tables if android else None)
        self.scenario = scenario_of(imode_names(files), android.tables.names) if android else None
        self._names = imode_names(files)
        if not whole:                      # recovered: of half of its maps only the picture is left
            self.has = ("maps",)

    def unit(self, text):
        """The phone ran half as many frames a second on a screen with half the pixels across. Android made small maps
        larger, which moved everything on them."""
        text = re.sub(r"\b(\d+)(?= (?:frames|pixels)\b)|(?<=\bframes )(\d+)", lambda m: str(2 * int(m[0])), super().unit(text))

        def moved(m):
            dx, dy = self._widened(int(m[2]) if m[2] else self._map)
            return f"{m[1] or ''}{int(m[3]) + dx},{int(m[4]) + dy}"
        return re.sub(r"(\(map (\d+)\) at )?\b(\d+),(\d+)\b", moved, text)

    @lru_cache(maxsize=None)
    def _widened(self, number) -> Tuple[int, int]:
        """How far Android moved the content of a map that it made larger: as far as most of its events."""
        key = self.scenario, number
        both = [side.rows("maps").get(key) for side in (self, self.android)] if self.android else [None]
        if None in both or both[0].fields["size"] == both[1].fields["size"]:
            return 0, 0
        spots = [[tuple(map(int, m.groups())) if (m := re.match(r"(\d+),(\d+)", e["summary"])) else None for e in side.events.events(*at)["events"]]
                 for side, at in ((self, (0, number)), (self.android, key))]
        votes = Counter((x[0] - w[0], x[1] - w[1]) for w, x in zip(*spots) if w and x and w != (0, 0))
        return votes.most_common(1)[0][0] if votes else (0, 0)

    def event_lines(self, key, tables=None):
        self._map = key[1]
        return super().event_lines(key, tables)

    @cached_property
    def events(self):
        from ..titles.dimensions.scripts import LegendsEvents
        return LegendsEvents(self.tables.assets, self.tables, self.android.tables.names if self.android else None)

    @cached_property
    def battle(self):
        from ..services.mobile import MobileBscService
        try:
            return MobileBscService(self.tables.assets, self.tables)
        except FileNotFoundError:
            return None

    @lru_cache(maxsize=None)
    def event_maps(self):
        return {(self.scenario, n): (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps()}

    def texts(self):
        from ..services.names import imode_names
        from ..titles.dimensions.texts import _japanese
        return {"Dialogue": lambda: _japanese((speaker, text) for text, speaker in imode_names(self.files).messages)}

    def pictures(self, kind):
        catalog, found = self._catalog(self.data, kind, "mobile")
        out = {}
        for key, a in found.items():
            if a.source == self.slot:
                m = a.metadata
                stem = self.STEMS[kind].format(entry=m["entry"], palette=m["palette"], bank=str(m.get("pack")).split("#")[-1])
                out[stem] = Shown(_first_name(m.get("identity")), lambda c=catalog, k=key: c.image(k))
        return out

    @cached_property
    def _sheets(self):
        from ..tilesets.parser import MobileTilesetResolver
        return MobileTilesetResolver(self.files)

    def _draw(self, number):
        from ..maps.mobile import parse_mobile_map_chunk
        from ..maps.render import mobile_map
        from ..mobile.tables import parse_pack_directory
        pack, at, size = parse_pack_directory(self.files["boot_data.dat"])[number]
        m = parse_mobile_map_chunk(bytes(self.files[f"mpk{pack}.dat"][at:at + size]))
        sheets = [self._sheets.get(m[f"ts{i}_id"], m[f"pal{i}"]) if m[f"ts{i}_id"] != 255 else None for i in (0, 1)]
        return mobile_map(m, sheets)

    def maps(self):
        return {(self.scenario, n): Shown(m["name"], lambda n=n: self._draw(n)) for n, m in sorted(self._names.maps.items())}


# ------------------------------------------------------------------ Final Fantasy I and II
FIRST_NEW_SCRIPT = 9000                    # scripts of Final Fantasy from here on are new in Dawn of Souls
FIRST_LATER_LINE = 1137                    # lines from here on belong to Labyrinth of Time
FIRST_SUM = 0x6C                           # the first number of the Famicom's names in Final Fantasy that stands for gil


class FamicomSide(RomSide):
    """Final Fantasy I and II for the Famicom, whose numbers the later editions are put into. English that another cartridge lends is
    shown with the names, but only an edition's own words are compared."""
    numbers = "famicom"
    event_code = event_operands = "famicom"

    def __init__(self, key, label, game, game_name, events, battle):
        self.shown = game
        plain = game if game.names is None else game.without_english() if hasattr(game, "without_english") else type(game)(game.key, game.path, None, game.version)
        super().__init__(key, label, plain, game_name, events, battle)

    @lru_cache(maxsize=None)
    def rows(self, table):
        rows = super().rows(table)
        if self.shown is self.source:
            return rows
        full = {row.id: f"{row.jp} ({row.name})" if row.jp else row.name for row in self.shown.tables.rows(table)}
        return {k: replace(row, name=full.get(row.id, row.name)) for k, row in rows.items()}

    def names(self, table, row):
        return (self.name_of(table, self.row_key(table, row)),)

    def name_of(self, table, number):
        return self.source.place(number) if table == "map" else self.source.tables.name(table, number)

    def texts(self):
        return {label: make for label, make in super().texts().items() if label != "All text"}

    def spoken(self, strings):
        """Without signs: the later editions set marks where the Famicom had none, and other brackets round a word to learn."""
        return re.sub(r"[^\w\s]", "", super().spoken(strings))

    def fields(self, table, row):
        """What both editions tell in another way, as numbers of the Famicom."""
        fields, links = super().fields(table, row)
        if self.game == FF1:
            fields, links = self._fields_1(table, row, fields, links)
        elif table in ("acts", "uses"):                        # counted from 1, so that a link to one could be taken for another
            links = []
        elif table == "shops" and row.id >= 0xDC:              # inns, sanctuaries, ferry and airship: the one tells the price, the other has it in a script
            fields.pop("goods")
        for name, others in (("in_chests", "chests"), ("sold_in", "shops"), ("chests", "chests")):
            if isinstance(fields.get(name), list) and all(isinstance(n, int) for n in fields[name]):
                known = ((self.common(others, n), n) for n in fields[name])
                fields[name] = sorted(f"{number[1]} of the {number[0]}" if isinstance(number, tuple) else str(number) for number, n in known)
        return fields, links

    def _fields_1(self, table, row, fields, links):
        if table == "shops":
            fields["kind"], fields["goods"], links = str(fields["kind"]).partition("(")[2].rstrip(")"), self._goods(row.id), []
        elif table == "formations" and "field" in fields:       # the Famicom numbers the kinds of line-up in another order
            fields["field"] = str(fields["field"]).partition("(")[2].rstrip(")").replace("the last enemy", "one large one") or fields["field"]
        elif table in ("weapons", "armour", "spells"):
            fields["learnt_by" if table == "spells" else "worn_by"] = self._allowed(table, row.id)
            if table != "spells":
                fields["casts"], links = self._cast(table, row.id), []
        elif table == "acts":
            for name in ("spells", "acts"):
                fields[name] = [self.common("spells", int(n)) for n in fields[name] or ()]
            links = [link for link in links if link[1] != "spells"]
        elif table == "classes":
            fields.update({k: f"{fields[k]} of them" for k in ("weapons", "armour", "spells")})
        elif table == "chests":
            fields["holds"], links = self._holds(row.id), []
        return fields, links

    #: how lines begin that say the same for every monster of an edition
    RULES = ("the rule", "asleep", "confused", "its attack")

    def battle_lines(self, bank, slot):
        """What a monster does, without the rules that all share. A line that names a spell or act is known by it."""
        found = [line for line in self.battle.listing(bank, slot)[1] if not line.text.strip().startswith(self.RULES)]
        bare = lambda line: line.text.rpartition(", on ")[2] if line.raw and self.game == FF1 else line.text.replace(" if that is not below 0,", ",")
        return [Line(line.text, self._act(int(line.raw, 16)) if line.raw else line.text.split()[0], bare=bare(line), place=(bank, slot, i)) for i, line in enumerate(found)]

    def _act(self, number):
        """The number that editions share for a spell or act of a monster."""
        return self.common("spells", number) if self.game == FF1 else number

    # what both editions of Final Fantasy know under numbers of their own
    def _goods(self, shop) -> list:
        return sorted(self.source.rom.shop(shop)[1])

    def _allowed(self, table, i) -> list:
        rom = self.source.rom
        return sorted(rom.usable(table, i) if table != "spells" else rom.learnable(i) if i < 64 else [])

    def _cast(self, table, i) -> Optional[int]:
        spell = self.source.rom.row(table, i)["casts"]
        return spell - 1 if spell else None

    def _holds(self, chest) -> str:
        n = self.source.rom.row("chests", chest)["thing"]
        return f"{self.source.rom.price(n)} gil" if n >= FIRST_SUM else f"thing {n}"


class WonderSwanSide(FamicomSide):
    """The same games for the WonderSwan Color: most tables keep the Famicom's numbers, things, spells and maps of the first do not. Scripts
    are another language, and there are none on the Famicom."""
    event_code = event_operands = "wonderswan"
    OWN, APART = "WonderSwan Color", "of_origins"
    HERE_ALONE: Dict[str, tuple] = {}
    #: fields in words or with numbers of this version alone, set apart by their names
    HERE = {"formations": ("met_in",), "encounters": ("where", "rate"), "shops": ("places",), "chests": ("places",), "map_headers": ("song", "ground", "ways", "rate"), "spells": ("used_by",), "weapons": ("picture", "colours"), "monsters": ("met_in",)}

    def common(self, table, number):
        if table == "dialogue":
            number = self.line_here(number - self.source.text_place["lines"])
            return None if number is None else self._own(number)
        if table == "event":
            return self._own(self.script_here(number))
        return import_module(type(self.source.tables).__module__).of_the_famicom(self.source, table, number)

    def line_here(self, number):
        """The number that a line of the scripts has on the WonderSwan Color, and the same for a script."""
        return number

    script_here = line_here

    def title(self, text):
        """Who starts an event; its first line follows below."""
        return re.sub(r"^(event \d+: [^:]*).*", r"\1", re.sub(r"\bscript \d+", "script", text), flags=re.S)

    def _lines(self, key, events, tables):
        """The versions with scripts keep the commands under the same codes; what one does is told without places and in the same numbers."""
        return [line if line.head else replace(line, raw=self.events.does.get(line.text, "")) for line in super()._lines(key, events, tables)]

    by_deeds = False                       # whether only what a script does to the story can be compared

    def deed_lines(self, key, tables=None):
        """The lines of a script that do something to the story, known by what they do."""
        return [line if line.head else replace(line, raw=self.events.deeds[line.text]) for line in self.event_lines(key, tables) if line.head or self.events.deeds.get(line.text)]

    def _own(self, key):
        return (self.OWN, key)

    def fields(self, table, row):
        fields, links = super().fields(table, row)
        return {f"{k}_{self.APART}" if k in self.HERE_ALONE.get(table, ()) else f"{k}_here" if k in self.HERE.get(table, ()) else k: v
                for k, v in fields.items() if k != "told"}, links                      # what a thing does is compared with the texts

    def meaning(self, table, name):
        return super().meaning(table, name.removesuffix("_here").removesuffix(f"_{self.APART}"))

    @lru_cache(maxsize=None)
    def event_maps(self):
        """The maps, then every script by its number."""
        maps = {self.common("maps", k): v for k, v in super().event_maps().items() if isinstance(k, int)}
        return {**maps, **{("script", self.script_here(n)): (e["summary"], (None, n)) for n, e in self.events.by_number.items()}}

    def event_lines(self, key, tables=None):
        group, number = self.event_maps()[key][1]
        return super().event_lines(key, tables) if group is not None else self._lines(key, [self.events.by_number[number]], tables)[1:]

    def maps(self):
        return {self.common("maps", n): shown for n, shown in super().maps().items()}

    def pictures(self, kind):
        """Members and monsters are the same on both; the numbers of people, tiles and grounds mean nothing there."""
        return {k if k.startswith(("battle", "monster")) else self._own(k): shown for k, shown in super().pictures(kind).items()}

    def texts(self):
        out = {label: (lambda m=make: [[[text]] for text in m()]) for label, make in self.source.texts(borrowed=False).items() if label != "All text"}
        if self.game == FF1:                                # one list there, several with other numbers here
            back = {n: (name, i) for name, found in self.source.there.items() for i, (listed, n) in found.items() if listed == "names"}
            out["Names: things, spells, classes"] = lambda: [[[self.source.own(*back[n]) if n in back else ""]] for n in range(256)]
            count = self.source.book["texts"]["classes"]["count"]
            if count == 16:                                 # the later classes behind the first ones, as every other version has them; the four without a use last
                out["Names: classes"] = lambda: [[[self.source.own("classes", i)]] for i in (*range(6), *range(8, 14), 6, 7, 14, 15)]
        return out

    def _goods(self, shop):
        kind, goods = self.source.rom.shop(shop)
        return sorted(0xB0 + self.common("spells", x) if kind in (4, 5) else self.common("items", x) for x in goods)

    def _allowed(self, table, i):
        rom = self.source.rom
        return sorted(rom.classes_of(table + "_worn", i) if table != "spells" else rom.classes_of("spells_learnt", i - 1) if i < 65 else [])

    def _cast(self, table, i):
        spell = self.source.rom.row(table, i)["casts"]
        return self.common("spells", spell) if spell else None

    def _holds(self, chest):
        kind, value = self.source.rom.chest(chest)
        return f"{value} gil" if kind == "gil" else f"thing {self.common('items', value)}" if kind == "thing" else "an event gives it"


class PlayStationSide(WonderSwanSide):
    """Final Fantasy Origins, on the data of the WonderSwan Color: beside that version the scripts can be compared too. Those and the lines
    of the second game have numbers of their own."""
    #: fields that say something else than those of the same name on the WonderSwan Color
    HERE_ALONE = {"shops": ("keeper",), "map_headers": ("colours", "rooms"), "party": ("open_bytes",)}

    @cached_property
    def _back(self):
        """(numbers of lines, numbers of scripts) here -> on the WonderSwan Color."""
        if self.game == FF1:
            return None
        disc, scripts = self.source.rom, range(541)
        return tuple({find(i): i for i in numbers if find(i) is not None} for find, numbers in ((disc.wsc_line, range(930)), (disc.wsc_rewritten, [*scripts, *(0x8000 + i for i in range(196))])))

    def line_here(self, number):
        return number if self._back is None else self._back[0].get(number, ("PlayStation", number))

    def script_here(self, number):
        return number if self._back is None else self._back[1].get(number, ("PlayStation", number))


class AdvanceSide(PlayStationSide):
    """Dawn of Souls. The first game counts things anew and has another layout of its script commands, so of its scripts only what they do
    to the story is compared; the second goes on from the numbers of the PlayStation, with one or more added to most lines and scripts."""
    APART, NEW = "of_dawn", "Advance"
    #: numbers of its own and words with places, which this version names in another way
    HERE_ALONE = {"shops": ("keeper", "number", "open_bytes", "places"), "map_headers": ("colours", "layers", "tiles", "picture_set", "kind", "ways", "song"), "party": ("open_bytes",), "formations": ("open_bytes", "met_in"),
                  "levels": ("rises",), "weapons": ("critical",), "monsters": ("met_in",), "encounters": ("where",), "chests": ("places",), "spells": ("used_by",)}

    @property
    def by_deeds(self) -> bool:
        return self.game == FF1

    @cached_property
    def _older(self):
        """(numbers of lines, numbers of scripts) of the second game here -> on the PlayStation."""
        rom, disc = self.source.rom, tool("ff2_psx").BOOK
        return tuple({find(i): i for i in range(count) if find(i) is not None} for find, count in ((rom.psx_line, sum(disc["texts"]["lists"]["lines"][:2])), (rom.psx_script, disc["scripts"]["count"])))

    def line_here(self, number):
        if self.game == FF1:
            return number if number < tool("ff1_psx").BOOK["texts"]["lines"]["count"] else (self.NEW, number)
        older = self._older[0].get(number)
        return (self.NEW, number) if older is None else super().line_here(older)

    def script_here(self, number):
        if self.game == FF1:
            return number if number < FIRST_NEW_SCRIPT else (self.NEW, number)
        older = self._older[1].get(number)
        return (self.NEW, number) if older is None else super().script_here(older)

    WORDS_OF_DAWN = 425                    # messages before this are words of a battle and of the menus
    #: what stands in place of a message that nobody says: the name that a developer gave it
    UNUSED = re.compile(r"\w*_\w*")

    def spoken(self, strings):
        """Messages that are not used count as empty."""
        return super().spoken(["" if self.game == FF2 and isinstance(s, str) and self.UNUSED.fullmatch(s) else s for s in strings])

    @cached_property
    def _lines_of_dawn(self) -> list:
        """All messages of the second game that no older version has and no other list shows, by their numbers in Dawn of Souls."""
        book = tool("ff2_gba").BOOK
        lists = book["texts"]["lists"]
        shown = {n for first, last, add in book["lines_from_psx"] for n in range(first + add, last + add + 1)}
        shown.update(n for name in ("acts", "told", "places") for n in range(lists[name][0], lists[name][0] + lists[name][1]))
        return [n for n in range(self.WORDS_OF_DAWN, book["texts"]["count"]) if n not in shown]

    def texts(self):
        """The things of the first game in the order of the older versions, then what is new."""
        out, game = super().texts(), self.source
        if self.game == FF2:
            out["Lines that are new here"] = lambda: [[[game.own("lines", n)]] for n in self._lines_of_dawn]
        if self.game == FF1:
            older = [game.rom.from_wsc(i) for i in range(152)]
            order = older + [n for n in game.things if n not in older]
            for label, name in (("Names: things", "items"), ("What a thing is", "items_told")):
                out[label] = lambda name=name: [[[game.own(name, n) if n else ""]] for n in order]
        return out

    def pictures(self, kind):
        return {(self.NEW, k[1]) if isinstance(k, tuple) else k: shown for k, shown in super().pictures(kind).items()}

    def _named(self, table, numbers) -> list:
        """Older numbers in order, then the names of what is new."""
        found = [(self.common(table, n), n) for n in numbers]
        return sorted(k for k, _n in found if isinstance(k, int)) + sorted(self.name_of(table, n) for k, n in found if not isinstance(k, int))

    def _goods(self, shop):
        wares = [self.source.ware(x) for x in self.source.rom.shop(shop)[1]]
        return [0xB0 + n if wares[0][0] == "spells" and isinstance(n, int) else n for n in self._named(wares[0][0], [n for _table, n, _name, _gil in wares])] if wares else []

    def _allowed(self, table, i):
        rom = self.source.rom
        return sorted(rom.classes_of(table, i) if table != "spells" else rom.classes_of("spells_learnt", i - 1) if i < 65 else [])

    def _holds(self, chest):
        words, thing = self.source.holds(self.source.rom.chest(chest))
        return "an event gives it" if words.startswith("nothing") else words if thing is None else f"thing {self._named('items', [thing])[0]}"


class PspLineSide(AdvanceSide):
    """Final Fantasy, 20th Anniversary Edition (PSP), the 3DS and the old Android version: Dawn of Souls with Labyrinth of Time. What that version
    has too is put under its numbers; the rest has numbers of this line."""
    LATER = "PSP line"
    #: fields that say something else than on the cartridge: places in sorted lists that grew, bytes of another layout
    OF_THE_LINE = {"weapons": ("order",), "armour": ("order",), "formations": ("open_bytes_of_dawn", "met_in_of_dawn"), "monsters": ("met_in_of_dawn",), "spells": ("used_by_of_dawn", "number"), "map_headers": ("open_bytes", "own_name", "ways_of_dawn"),
                   "items": ("order", "picture")}

    def fields(self, table, row):
        fields, links = super().fields(table, row)
        apart = self.OF_THE_LINE.get(table, ())
        return {f"{k.removesuffix('_of_dawn')}_of_the_line" if k in apart else k: v for k, v in fields.items() if k != "source"}, links

    def meaning(self, table, name):
        return super().meaning(table, name.removesuffix("_of_the_line"))

    def line_here(self, number):
        return (self.LATER, number) if number >= FIRST_LATER_LINE else super().line_here(number)

    def script_here(self, number):
        book = tool("ff1_gba").BOOK["scripts"]
        known = any(first <= number < first + book["counts"][name] for first, _many, _at, name in book["groups"])
        return super().script_here(number) if known else (self.LATER, number)

    def texts(self):
        out, game, reader = super().texts(), self.source, tool("ff1_psp")
        if game.rom.files is None:
            return {}
        dawn = [first + reader.here(kind, i) for kind, first in tool("ff1_gba").FIRST.items() for i in range(1, tool("ff1_gba").BOOK["texts"][kind]["count"])]
        older = [game.rom.from_wsc(i) for i in range(152)]
        order = older + [n for n in dawn if n not in older and n in game.things]
        order += [n for n in game.things if n not in order]
        for label, name in (("Names: things", "items"), ("What a thing is", "items_told")):
            out[label] = lambda name=name: [[[game.own(name, n) if n else ""]] for n in order]
        return out


class PspLine2Side(AdvanceSide):
    """Final Fantasy II, 20th Anniversary Edition (PSP) and the old Android version: Dawn of Souls with the Arcane Labyrinth, for which things, spells, lines and
    scripts moved on by a few places. Everything is put under the numbers of that version first; what it does not have is of this line."""
    LATER = "PSP line"
    #: lists that grew with what is new, and places in the list of files
    OF_THE_LINE = {"uses": ("users",), "rewards": ("monsters",), "encounters": ("where_of_dawn",), "party": ("open_bytes_of_dawn",), "map_headers": ("colours_of_dawn", "layers_of_dawn", "ways_of_dawn")}
    #: fields that name a record by its number: (its kind, what is added where 0 is none, the least number that is no record)
    MOVED = {("items", "in_battle"): ("uses", 0, 0xFF), ("uses", "spell"): ("spells", 1, 0xFF), ("acts", "acts"): ("uses", 1, 0xFFF), ("rewards", "rewards"): ("things", 0, 0xF0),
             ("chests", "holds"): ("things", 0, 0xFF), ("shops", "goods"): ("things", 0, 0xFF)}

    CHANCES = 27                           # the row of acts that is a list of chances

    def fields(self, table, row):
        """Numbers of things, spells and uses as Dawn of Souls has them, which are those of the older versions for all that these have too."""
        fields, links = super().fields(table, row)
        fields.pop("source", None)
        for name, value in fields.items():
            if (table, name) in self.MOVED and not (table == "acts" and row.id == self.CHANCES):
                fields[name] = [self._moved(n, *self.MOVED[table, name]) for n in value] if isinstance(value, list) else self._moved(value, *self.MOVED[table, name])
        if table == "items":                                   # the labyrinth's chests by themselves
            fields["in_chests_of_the_line"] = [n for n in fields["in_chests"] if n.endswith(self.LATER)]
            fields["in_chests"] = [n for n in fields["in_chests"] if not n.endswith(self.LATER)]
        apart = self.OF_THE_LINE.get(table, ())
        return {f"{k.removesuffix('_of_dawn')}_of_the_line" if k in apart else k: v for k, v in fields.items()}, links

    def spoken(self, strings):
        return super().spoken(["" if s == "NOT USED" else s for s in strings])

    def texts(self):
        """Every list in the order of Dawn of Souls, then what is new."""
        out, game, reader, dawn = super().texts(), self.source, tool("ff2_psp"), tool("ff2_gba").BOOK
        if game.rom.files is None:
            return {label: make for label, make in out.items() if make() and any(text for row in make() for texts in row for text in texts)}
        kind, things, spells = game.rom.line_list, dawn["names"]["things"]["count"], game.book["texts"]["spells"]["count"]
        ordered = lambda numbers, count: numbers + [n for n in range(count) if n not in set(numbers)]
        thing = ordered([reader.here("things", i) for i in range(things)], game.book["texts"]["things"]["count"])
        spell = ordered([reader.here("spells", i) for i in range(dawn["texts"]["lists"]["told"][1] - things)], spells)
        show = lambda name, numbers: lambda: [[[game.own(name, n)]] for n in numbers]
        words = [reader.here(kind, i) for i in range(self.WORDS_OF_DAWN)]
        words += [n for n in range(max(words) + 1) if n not in set(words)]
        after = [reader.here(kind, i) for i in self._lines_of_dawn]
        known = {*words, *after, *(reader.here(kind, i) for i in range(dawn["texts"]["count"]))}
        latest = [n for n in game.new_lines if n not in known]
        out.update({"Names: things": show("things", thing), "Names: spells": show("spells", spell), "Lines that are new here": show("lines", after + latest), "Words of a battle and of the menus": show("lines", words),
                    "What a thing, word or spell is": show("told", thing[:things] + [len(thing) + n for n in spell] + thing[things:])})
        return out if game.open else {label: make for label, make in out.items() if label not in ("Names: things", "Names: spells", "Names: monsters", "Names: states")}

    def _act(self, number):
        return self._moved(number, "uses", 1, 0xFFF)

    def battle_lines(self, bank, slot):
        """Acts without a name are called after their numbers, which moved on."""
        there = lambda found: f"new {self._moved(int(found[1]), 'spells', 1, 0xFF)}"
        return [replace(line, bare=re.sub(r"\bnew (\d+)", there, line.bare)) for line in super().battle_lines(bank, slot)]

    def _moved(self, number, kind, add, end):
        if not isinstance(number, int) or not add <= number < end:
            return number
        there = tool("ff2_psp").there(kind, number - add)
        return f"{number} of the PSP line" if there is None else there + add

    def meaning(self, table, name):
        return super().meaning(table, name.removesuffix("_of_the_line"))

    def line_here(self, number):
        there = self.source.rom.dawn_line(number)
        return (self.LATER, number) if there is None else (self.NEW, there) if number not in self._older[0] else super().line_here(number)

    def script_here(self, number):
        there = tool("ff2_psp").there("scripts", number)
        return (self.LATER, number) if there is None else (self.NEW, there) if number not in self._older[1] else super().script_here(number)


class ImodeSide(WonderSwanSide):
    """Final Fantasy I and II for i-mode, made from the WonderSwan Color's data. Their scripts are another language and belong to maps, so they are
    compared among the dumps alone; a line stands beside the line there that says the same."""
    event_code = event_operands = "imode"
    OWN, APART = "i-mode", "of_imode"
    #: numbers and words of its own: places, pictures, songs, and maps drawn to another size
    HERE_ALONE = {"formations": ("met_in",), "encounters": ("where", "rate"), "shops": ("places",), "chests": ("places",), "inns": ("place",), "items": ("kind", "sold_in"), "weapons": ("picture", "colours"), "monsters": ("rows_of_colours",),
                  "uses": ("users",), "party": ("open_bytes",),
                  "map_headers": ("wide", "high", "picture_set", "colours", "song", "ground", "ways", "layout", "squares", "outside")}

    def line_here(self, number):
        there = self.source.there_number("lines", number)
        return ("i-mode", number) if there is None else there

    def script_here(self, number):
        return "i-mode", number

    @lru_cache(maxsize=None)
    def event_maps(self):
        """The maps under the older numbers, with the scripts of each."""
        return {self._own(k): v for k, v in RomSide.event_maps(self).items()}

    def event_lines(self, key, tables=None):
        return RomSide.event_lines(self, key, tables)

    def texts(self):
        """Every list in the order of the WonderSwan Color, what has no partner there behind it."""
        out, game = FamicomSide.texts(self), self.source

        def ordered(name, count):
            there = {}
            for i in range(count):
                there.setdefault(game.there_number(name, i), i)
            last = max((n for n in there if n is not None), default=-1)
            taken = set(there.values()) - {there.get(None)}
            return [there.get(n) for n in range(last + 1)], [i for i in range(count) if i not in taken]

        def show(name, numbers):
            return lambda: [[["" if i is None else game.own(name, i)]] for i in numbers]
        if self.game == FF1:
            for name, label in game.TEXTS.items():
                if name == "places":
                    out[f"{label} (phones)"] = out.pop(label)
                elif name != "classes" and game.there_number(name, 1) is not None:
                    known, new = ordered(name, game.book["texts"][name]["count"])
                    out[label] = show(name, known + new)
        else:
            from ..titles.ff2wsc.data import line_lists
            known, new = ordered("lines", len(game._lines))
            out.pop(game.TEXTS["lines"])
            lists = {label: show("lines", [known[n] if n < len(known) else None for n in numbers]) for label, numbers in line_lists().items()}
            out = {**lists, "Lines that only the phones have": show("lines", new), **out}
        return out

    def pictures(self, kind):
        """Monsters keep their numbers; every other picture is drawn or put together anew."""
        return {k if k.startswith("monster") else self._own(k): shown for k, shown in RomSide.pictures(self, kind).items()}


# ------------------------------------------------------------------ what is loaded
class PixelSide(RomSide):
    """A Pixel Remaster. The Steam and the Android version of a game number their rows, floors and scripts alike and know a text by the same key."""
    numbers = event_code = event_operands = "pixel"
    shared_code = False
    KEY = re.compile(r"^\[([^\],]*)[^\]]*\] ")       # behind the key may stand the number of the old message

    def __init__(self, *args):
        super().__init__(*args)
        self.language = "en"
        self.text_kinds = {label: f"text:{label}" for label in self.source.texts()}

    def names(self, table, row):
        return row.name, row.jp

    def readable(self, text):
        return text.replace("\\n", "\n").replace("\r", "")

    def spoken(self, strings):
        return " ".join(self.KEY.sub("", self.readable(s)) for s in strings)

    @lru_cache(maxsize=None)
    def _keys(self, label) -> list:
        """The key of every record of a list of texts."""
        found = []
        for record in self.source.texts()[label]():
            hit = next((self.KEY.match(t) for t in record if t), None)
            found.append(hit[1] if hit else len(found))
        return found

    def common(self, table, number):
        if isinstance(table, str) and table.startswith("text:"):
            return self._keys(table[5:])[number]
        return number

    @lru_cache(maxsize=None)
    def event_maps(self):
        """Floors by their numbers; the lists of scripts of no floor by their names, which both versions share."""
        return {n if g == 0 else self.events.map_label(g, p, n): (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps()}

    def unit(self, text):
        """A line without its place in the script and without the places it jumps to: both move when a command is added."""
        return re.sub(r"-> \d+", "->", re.sub(r"^\s*\d+  ", "", text))

    @staticmethod
    def _command(text) -> str:
        words = text.split()
        return words[1].rstrip(":") if len(words) > 1 and words[0].isdigit() else "segment"

    def _lines(self, key, events, tables):
        return [line if line.head else replace(line, op=self._command(line.text)) for line in super()._lines(key, events, tables)]

    def battle_lines(self, bank, slot):
        return [Line(line.text, self._command(line.text), bare=self.unit(line.text), place=(bank, slot, i)) for i, line in enumerate(self.battle.listing(bank, slot)[1])]


COUNTED = re.compile(r"\b(L|part_|global_)\d+\b")


@dataclass(frozen=True)
class CountedLine(Line):
    """A line of a script whose places are counted: one more jump or routine before them moves them all."""
    @cached_property
    def said(self):
        return COUNTED.sub(r"\1", self._clean(self.text)).strip()


WORLDS_OF_THE_REMAKE = {"f01": "Floating Continent", "f02": "The flooded world", "f03": "Surface World", "f04": "Under the sea", "d27": "Falgabard's cave"}


class RemakeSide(RomSide):
    """Final Fantasy III in 3D, on Nintendo DS and PSP: one game under one set of numbers. Maps go by the names of their files; a text by its number, in lists
    that both editions can have (the cartridge keeps a file of texts for every map, the disc one list for all)."""
    numbers = event_code = event_operands = "remake"
    shared_code = False
    LISTS = {"battle": "Battle", "item": "Things and magic", "menu": "Menus", "permanent": "Names and words used everywhere", "prologue": "The prologue", "special": "Special", "mognet": "Mognet"}
    WORDS = "What people say on the maps"

    def __init__(self, *args):
        super().__init__(*args)
        self.names_of_maps = self.source.plans.names
        self.text_kinds = {label: f"text:{label}" for label in (*self.LISTS.values(), self.WORDS)}

    def table_list(self):
        return {**super().table_list(), "jobs_by_level": JOBS_BY_LEVEL, **PLACE_TABLES}

    @lru_cache(maxsize=None)
    def rows(self, table):
        if table in PLACE_TABLES:
            new = tool("ff3_editions").New(self.source.plans.reader)
            things, monsters = self.source.reader.names(), self.source.reader.monster_names()
            return place_rows(table, getattr(new, table.partition("_")[0])(), lambda code: new.place(code) or WORLDS_OF_THE_REMAKE.get(code, code), (monsters if table == "battles_by_place" else things).get)
        if table == "jobs_by_level":
            return {row.id: row for row in job_rows(self._jobs())}
        return super().rows(table)

    def _jobs(self):
        reader, pairs = self.source.reader, tool("ff3_editions")
        curves, growth = reader.rows("player_statusup_table"), reader.table("player_job_status_table")
        for number, job in enumerate(pairs.JOBS):
            magic = reader.rows("mp%02d" % growth[number]["magic_uses"]) if growth[number]["magic_uses"] else None
            yield number, job, [([curves[growth[number][f"{stat}_curve"]][level - 1] for stat in pairs.STATS], magic[level - 1] if magic else bytes(8)) for level in pairs.LEVELS]

    @cached_property
    def _texts(self) -> Dict[str, Dict[int, str]]:
        """List -> number -> text. A number that a list names twice has its first text; the cartridge's Japanese leftovers, which nobody sees, are left out."""
        out, reader, japanese = {label: {} for label in self.text_kinds}, self.source.reader, tool("ff3_nds").japanese
        if hasattr(reader, "lists"):
            for name, rows in reader.lists().items():
                label = self.LISTS.get(name, self.WORDS if name == "maps" else None)
                for number, _a, _b, text in rows if label else ():
                    if number is not None:
                        out[label].setdefault(number, text)
            return out
        for file in reader.message_files():
            label = self.LISTS.get(file.removeprefix("eureka_").removesuffix(".msd")) if file.startswith("eureka_") else self.WORDS
            for number, _a, _b, text in tool("ff3_nds").messages(reader.rom.file(file)):
                if number is not None and label and not japanese(text):
                    out[label].setdefault(number, text)
        return out

    def texts(self):
        return {label: lambda t=texts: [[[text]] for text in t.values()] for label, texts in self._texts.items()}

    def common(self, table, number):
        if isinstance(table, str) and table.startswith("text:"):
            return self._numbers(table[5:])[number]
        return self._routines[number] if table == "event" else number

    @lru_cache(maxsize=None)
    def _numbers(self, label) -> list:
        return list(self._texts[label])

    @cached_property
    def _routines(self) -> dict:
        """Number of a routine that all maps share -> the word by which scripts call it; the disc has two more, so the numbers move."""
        labels = self.source.plans.reader.script("global").labels
        places = sorted(labels.values())
        return {places.index(place) + 1: word for word, place in labels.items()}

    @lru_cache(maxsize=None)
    def event_maps(self):
        return {self.names_of_maps[n] if g == 0 else "global": (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps()}

    def maps(self):
        return {self.names_of_maps[n]: shown for n, shown in super().maps().items()}

    def pictures(self, kind):
        """Without the textures: the models of the two editions carry other ones."""
        return {} if kind == "tilesets" else super().pictures(kind)

    def unit(self, text):
        """A line without the names of places in the script: they are counted, so one more jump moves them all."""
        return COUNTED.sub(r"\1", text).strip()

    def _lines(self, key, events, tables):
        return [CountedLine(**{f.name: getattr(line, f.name) for f in dataclass_fields(line)}) for line in super()._lines(key, events, tables)]

    def fields(self, table, row):
        """With the bytes that no field names, so that nothing of a record goes uncompared."""
        fields, links = super().fields(table, row)
        rest = bytes(row.body[o] for o in self.tables.unread_bytes(table) if o < len(row.body)) if row.body else b""
        return {**fields, **({"bytes without a name": rest.hex(" ")} if rest else {})}, links

    def title(self, text):
        return self.unit(re.sub(r"^event \d+: ", "", text))


class Ff3FamicomSide(RomSide):
    """Final Fantasy III for the Famicom beside its 3D remake: only tables, under the keys, numbers and field names of the remake. Which number is which is
    FFSentinel's ``data/ff3_editions.json``; what has no partner keeps its own number, negative. What the two games store in unlike forms is not laid
    side by side: how hard a monster hits, the magic defence, the lists of what monsters leave."""
    numbers = "remake"
    has = ("tables",)
    LABELS = {"monster_parameter": "Monsters", "weapons": "Weapons", "armour": "Armour", "items": "Things", "key_items": "Key items", "magic": "Magic", "exp": "Experience by level"}
    MEANINGS = {"level": "of a spell: 0 to 7", "exp": "for the whole party, before it is divided", "weak_elements": "the seven elements that both games have; the remake adds a bit for the undead",
                "jobs": "who may use it or cast it; the Famicom's first job is laid beside the Onion Knight", "attack": "the Famicom's one byte of strength beside the remake's attack",
                "defense": "the Famicom's one byte of defence beside the remake's defence"}

    @cached_property
    def pairs(self):
        return tool("ff3_editions")

    def table_list(self):
        return {**self.LABELS, "jobs_by_level": JOBS_BY_LEVEL, **PLACE_TABLES}

    @lru_cache(maxsize=None)
    def rows(self, table):
        if table in PLACE_TABLES:
            return place_rows(table, getattr(self.pairs.Old(self.source.rom), table.partition("_")[0])(), self._place, self._thing if table != "battles_by_place" else self._monster)
        return {row.id: row for row in getattr(self, f"_{table}" if table in ("monster_parameter", "exp", "jobs_by_level") else "_things")(table)}

    def _place(self, code):
        maps = self.pairs.PLACES.get(code)
        return {"f01": "Floating continent", "f02": "World below, flooded", "f03": "World below", "f04": "Bottom of the sea"}[code] if maps is None else next(filter(None, map(self.source.area, maps)), code)

    def _thing(self, number):
        old = -number if number < 0 else self.pairs.THING.index(number)
        return self.source.item(old)

    def _monster(self, number):
        return self.source.tables.name("monsters", -number if number < 0 else self.pairs.MONSTER.index(number))

    def _monster_parameter(self, _table):
        for row in self.source.tables.rows("monsters"):
            fields = {k: row.fields[k] for k in ("level", "hp", "gil", "exp")}
            yield Row(self.pairs.partner(self.pairs.MONSTER, row.id), row.name, row.jp, fields={**fields, "weak_elements": Bits(self.pairs.carried(row.fields["weak"]), self._elements)})

    @cached_property
    def _elements(self):
        return [self.pairs.ELEMENTS.get(i, f"bit {i}") for i in range(11)]

    def _things(self, table):
        """The 256 items of the Famicom, each in the table where the remake keeps its partner; one without is a weapon or a thing by its number."""
        old, rom = self.pairs.Old(self.source.rom), self.source.rom
        for i, number in enumerate(self.pairs.THING):
            where = ("weapons" if i < 88 else "armour" if i < 152 else "key_items" if number and 5200 <= number < 5300 else "items" if i < 200 else "magic")
            if where != table or i in (0, 87, 165):                                   # three rows that are no things
                continue
            fields = {} if where == "key_items" else {"price": rom.row("prices", i)["gil"]}
            if where in ("weapons", "armour"):
                own = rom.row("equipment", i)
                fields.update({"attack": own["power"], "hit": own["chance"]} if where == "weapons" else {"defense": own["power"]})
            elif where == "magic":
                fields.update(level=7 - (i - 200) // 7, power=rom.row("spells", i - 200)["power"])
            if where in ("weapons", "armour", "magic"):
                fields["jobs"] = Bits(sum(1 << j for j in old.users(i)), self.pairs.JOBS)
            yield Row(self.pairs.partner(self.pairs.THING, i), self.source.item(i), fields=fields)

    def _exp(self, _table):
        return [Row(row.id + 1, row.name.removeprefix("to "), fields={"total_for_level": row.fields["exp"]}) for row in self.source.tables.rows("levels")]

    def _jobs_by_level(self, _table):
        rules, rom = tool("ff3_nes_rules"), self.source.rom
        return job_rows([(self.pairs.JOB[i], self.source.tables.name("jobs", i), [rules.job_stats(rom, i, level - 1) for level in self.pairs.LEVELS]) for i in range(22)])

    def names(self, table, row):
        return (row.name,)

    def meaning(self, table, name):
        return self.MEANINGS.get(name, "")


class Ff4RemakeSide(RemakeSide):
    """Final Fantasy IV in 3D, on Nintendo DS. The older editions are put into its numbers (``Ff4In3dNumbers``); beside the others only texts can be matched."""
    numbers = event_code = event_operands = "ff4 remake"
    WORDS = "All text"
    LISTS = {"battle": "Battle", "item": "Things and their descriptions", "ability": "Spells and abilities", "menu": "Menus", "common": "Words used everywhere"}

    def table_list(self):
        return {**RomSide.table_list(self), "members_by_level": MEMBERS_BY_LEVEL, "learned_by_level": LEARNED_BY_LEVEL, **PLACE_TABLES}

    @cached_property
    def _new(self):
        return tool("ff4_editions").New(self.source.map_reader)

    @lru_cache(maxsize=None)
    def rows(self, table):
        if table in PLACE_TABLES:
            things, monsters = self.source.reader.names(), self.source.reader.monster_names()
            return place_rows(table, getattr(self._new, table.partition("_")[0])(), self._new.place, (monsters if table == "battles_by_place" else things).get)
        if table == "members_by_level":
            pairs = tool("ff4_editions")
            return member_rows({who: {level: rows[level - 1] for level in pairs.LEVELS} for who, rows in self._new.members().items()}, self.source.tables.members)
        if table == "learned_by_level":
            return learned_rows(self._new.learned(), self.source.tables.members, self.source.reader.names().get)
        return RomSide.rows(self, table)

    @lru_cache(maxsize=None)
    def event_maps(self):
        """The maps' scripts; the scenes inside battles are this game's own."""
        return {self.names_of_maps[n] if g == 0 else "global": (self.events.map_label(g, p, n), (g, n)) for g, p, n in self.events.maps() if g < 2}

    @cached_property
    def _texts(self) -> Dict[str, Dict[int, str]]:
        """List -> number -> text, in English; every map's words together."""
        out = {label: {} for label in self.text_kinds}
        for label, (_file, language, folder) in self.source.text_files.items():
            if language != "english":
                continue
            known = next((name for word, name in self.LISTS.items() if label.startswith(f"babil_{word}:")), None if label.startswith("babil_") else self.WORDS)
            for line in self.source.texts()[label]() if known else ():
                out[known][len(out[known])] = line[0][0]
        return out


class Ff4In3dNumbers(Side):
    """The cartridge of Final Fantasy IV (Super Famicom, PlayStation) or the Advance version beside the 3D remake: only tables, under the keys, numbers and
    field names of the remake. Which number is which is FFSentinel's ``data/ff4_editions.json``; what has no partner keeps its own number, negative. What the
    games store in unlike forms is not laid side by side: the numbers of a blow, the power of a spell, what monsters leave."""
    numbers = "ff4 remake"
    has = ("tables",)
    LABELS = {"monster_parameter": "Monsters", "weapons": "Weapons", "armour": "Armour", "items": "Things", "rare_items": "Key items and keepsakes", "magic_parameter": "Magic: numbers"}
    MEANINGS = {"who": "who may use it: the older game's jobs as members of the remake", "weak": "the elements that both games have; the remake adds some", "kind": "the races of the older game among the kinds of the remake",
                "condition": "what it lays; the older game's sixteen conditions that the remake has", "cost": "MP", "level": "1 in the remake for what a member has when he joins; the older game's 0 is given as 1", "experience": "for the whole party, before it is divided"}

    def __init__(self, own: Side, remake: Ff4RemakeSide):
        """``remake`` lends the names of members, elements, kinds and conditions."""
        super().__init__(own.key, own.label)
        self.own, self.source, self.game, self._words = own, own.source, own.game, remake.source.tables
        self.language, self.languages = own.language, own.languages

    @cached_property
    def pairs(self):
        return tool("ff4_editions")

    @cached_property
    def _old(self):
        """The cartridge's places and growth; ``None`` for the Advance version, which keeps them in other tables."""
        rom = self.source.rom
        return self.pairs.Old(rom) if isinstance(rom, tool("ff4_rom").Rom) else None

    def table_list(self):
        return {**self.LABELS, "learned_by_level": LEARNED_BY_LEVEL, **({"members_by_level": MEMBERS_BY_LEVEL, **PLACE_TABLES} if self._old else {})}

    @lru_cache(maxsize=None)
    def rows(self, table):
        if table in PLACE_TABLES and self._old:
            return place_rows(table, getattr(self._old, table.partition("_")[0])(), self._place, self._monster if table == "battles_by_place" else self._thing)
        if table == "members_by_level" and self._old:
            return member_rows({who: {level: rows[level] for level in self.pairs.LEVELS if level in rows} for who, (_first, rows) in self._old.members().items()}, self._words.members)
        if table == "learned_by_level":
            return self._learned()
        return {row.id: row for row in self._records(table)} if table in self.LABELS else {}

    def _records(self, table):
        pairs, which = self.pairs, {"monster_parameter": "monsters", "magic_parameter": "spells"}.get(table, "items")
        partners = {"monsters": pairs.MONSTER, "spells": pairs.SPELL, "items": pairs.THING}[which]
        for row in self.own.rows(which).values():
            old = self.own.shared_key(which, row)
            number = pairs.partner(partners, old) if isinstance(old, int) else -(2000 + row.id)
            if which == "items" and self._table_of(number, old) != table:
                continue
            fields, _links = self.own.fields(which, row)
            yield Row(number, row.name, row.jp, fields=dict(getattr(self, f"_{which}")(table, fields)))

    def _table_of(self, number, old) -> str:
        if isinstance(old, int) and old < 176:
            return "weapons" if old < 97 else "armour"
        return "rare_items" if number >= 9000 else "items"

    def _bits(self, value, table, names) -> Bits:
        return Bits(self.pairs.carried(int(value), table), names)

    def _monsters(self, _table, f):
        yield from ((new, f[old]) for new, old in (("level", "level"), ("hp", "hp"), ("gil", "gil"), ("experience", "exp")))
        yield "weak", self._bits(f["weak"], self.pairs.ELEMENT, self._words.element_names)
        yield "kind", self._bits(f["race"], self.pairs.KIND, self._words.kind_names)

    def _laid(self, f):
        laid, names = self.pairs.carried(int(f["status"]), self.pairs.CONDITION), self._words.condition_names
        yield "condition", Bits(laid & 0xFFFFFFFF, names[:32])
        yield "condition_high", Bits(laid >> 32, names[32:])

    def _items(self, table, f):
        if table != "rare_items" and "price" in f:
            yield "price", f["price"]
        if table in ("weapons", "armour"):
            yield "who", Bits(sum(1 << who for job, who in self.pairs.JOBS.items() if int(f["jobs"]) >> job & 1), list(self._words.members))
        if table == "weapons" and "attack" in f:
            yield from (("attack", f["attack"]), ("hit", f["hit"]), ("element", self._bits(f["element"], self.pairs.ELEMENT, self._words.element_names)))
            yield from self._laid(f)
        elif table == "armour" and "defence" in f:
            yield from ((new, f[old]) for new, old in (("defense", "defence"), ("evasion", "evasion"), ("magic_defense", "magic_defence"), ("magic_evasion", "magic_evasion")))

    def _spells(self, _table, f):
        yield "cost", f["mp"]
        yield "element", self._bits(f["element"], self.pairs.ELEMENT, self._words.element_names)
        yield from self._laid(f)

    def _learned(self):
        found = {}
        for row in self.own.rows("learned").values():
            job = self.own.shared_key("learned", row) // 256
            if job in self.pairs.JOBS:
                found.setdefault(self.pairs.JOBS[job], {}).setdefault(self.pairs.partner(self.pairs.SPELL, int(row.fields["spell"])), max(row.fields["level"], 1))
        return learned_rows(found, self._words.members, self._spell)

    @cached_property
    def _named(self) -> Dict[str, dict]:
        """Table -> number of the remake -> name here."""
        return {table: {number: row.name for number, row in self.rows(table).items()} for table in self.LABELS}

    def _thing(self, number):
        return next((self._named[t][number] for t in ("weapons", "armour", "items", "rare_items") if number in self._named[t]), "")

    def _monster(self, number):
        return self._named["monster_parameter"].get(number, "")

    def _spell(self, number):
        return self._named["magic_parameter"].get(number, "")

    def _place(self, code):
        world = {"f00": "The world", "f01": "The underworld", "f02": "The moon"}.get(code)
        return world or next(filter(None, map(self.source.place, self.pairs.PLACES[code])), code).strip("()")

    def names(self, table, row):
        return (row.name,)

    def meaning(self, table, name):
        return self.MEANINGS.get(name, "")


#: tables that both forms of Final Fantasy III have by place: a row a kind of thing or monster in a place
PLACE_TABLES = {"boxes_by_place": "Chests and hidden things, by place", "shops_by_place": "What shops sell, by place", "battles_by_place": "Monsters met by chance, by place"}
JOBS_BY_LEVEL = "Jobs at levels 1, 20, 50 and 99"
MEMBERS_BY_LEVEL, LEARNED_BY_LEVEL = "Members at levels 10 to 70", "What members learn, by level"


def place_rows(table, found, place, name) -> dict:
    """{"t03 1103": row}: what lies, is sold or is met in the places of ``found``, {place: numbers, or numbers and gil with how often}."""
    out = {}
    for code in sorted(found):
        for what in sorted(found[code], key=lambda k: (isinstance(k, str), k)):
            key = f"{code} {what}"
            out[key] = Row(key, f"{place(code)}: {what if isinstance(what, str) else name(what)}", fields={"how many": found[code][what]} if isinstance(found[code], dict) else {table.partition("_")[0]: "yes"})
    return out


def job_rows(jobs) -> List[Row]:
    """``jobs``: [(number, name, [(five stats, eight uses of magic) for each of the levels])]"""
    out, pairs = [], tool("ff3_editions")
    for number, name, rows in jobs:
        fields = {}
        for level, (stats, uses) in zip(pairs.LEVELS, rows):
            fields.update({f"{stat} at level {level}": n for stat, n in zip(pairs.STATS, stats)}, **{f"uses of magic at level {level}": " ".join(map(str, uses))})
        out.append(Row(number, name, fields=fields))
    return out


def member_rows(found, names) -> dict:
    """``found``: {member: {level: (five stats, HP)}}"""
    stats = tool("ff4_editions").STATS
    return {who: Row(who, names[who], fields={key: n for level, (five, hp) in levels.items() for key, n in (*((f"{s} at level {level}", n) for s, n in zip(stats, five)), (f"HP at level {level}", hp))})
            for who, levels in found.items()}


def learned_rows(found, names, spell) -> dict:
    """``found``: {member: {spell: level}}"""
    return {f"{who} {n}": Row(f"{who} {n}", f"{names[who]}: {spell(n) or n}", fields={"level": level}) for who, spells in sorted(found.items()) for n, level in sorted(spells.items())}


def sides(data, android: Optional[DimensionsSide] = None) -> List[Side]:
    """A side for every loaded edition. ``android``: the archive that tells which scenario an i-mode chapter of ``data``
    is, when ``data`` has none."""
    out = []
    own = DimensionsSide(data) if getattr(data, "obb_files", None) else None
    if own and own.tables.available():
        out.append(own)
        android = own
    if any((getattr(data, "sp_slots", None) or {}).values()):
        from ..mobile.recovered import LABEL, chapter_slots
        for slot, files in chapter_slots(data).items():
            if files and files.get("boot_data.dat"):
                out.append(LegendsSide(data, slot, files, android, slot != LABEL))
    titles = getattr(data, "titles", None) or {}
    if "ff5-android" in titles:
        out.append(Ff5AndroidSide(data))
    if titles:
        from ..titles.ff4phone import data as phones
        for key, label in phones.LABELS.items():
            game = phones.game_of(data, key, phones.JOINED)
            if game is None:
                continue
            many = len(game.all_dumps) > 1
            out.append(PhoneSide(game, f"{label}, {'all dumps joined' if many else game.version}"))
            out += [PhoneSide(phones.game_of(data, key, view), f"{label}, {view}") for view in game.views[1:]] if many else []
    for name, package, side in ((FF1, "ff1nes", FamicomSide), (FF1, "ff1msx", FamicomSide), (FF1, "ff1wsc", WonderSwanSide), (FF1, "ff1psx", PlayStationSide), (FF1, "ff1gba", AdvanceSide), (FF1, "ff1psp", PspLineSide), (FF2, "ff2nes", FamicomSide), (FF2, "ff2wsc", WonderSwanSide), (FF2, "ff2psx", PlayStationSide), (FF2, "ff2gba", AdvanceSide), (FF2, "ff2psp", PspLine2Side), (FF3, "ff3nes", Ff3FamicomSide), (FF3, "ff3nds", RemakeSide), (FF3, "ff3psp", RemakeSide), (FF4, "ff4rom", Ff4Side), (FF4, "ff4gba", Ff4AdvanceSide), (FF4, "ff4nds", Ff4RemakeSide), (FF5, "ff5rom", Ff5Side), (FF6, "ff6rom", Ff6Side)):
        module, scripts = (import_module(f"ffd.titles.{package}.{part}") for part in ("data", "scripts"))
        services = [getattr(scripts, name) for name in vars(scripts) if name.endswith(("EventService", "AiService")) and vars(scripts)[name].__module__ == scripts.__name__]
        for key, label in module.LABELS.items():
            game = noted(data, key, module.game_of(data, key)) if key in titles or SAME_FILE.get(key) in titles else None
            if game is not None:
                version = game.version.removeprefix("Game Boy Advance, ").removeprefix(f"{label}, ").partition(", with English borrowed")[0].partition(";")[0]
                out.append(side(key, f"{label}, {version}", game, name, *services))
    if any(key.split("-")[-1] in ("pr", "android") and "-pr" in key for key in titles):
        from ..titles import pixel
        from ..titles.pixel.data import game_of as remaster_of
        from ..titles.pixel.scripts import PixelAiService, PixelEventService
        for keys in (pixel.STEAM, pixel.ANDROID):
            for n, key in keys.items():
                game = remaster_of(data, key) if key in titles else None
                if game is not None:
                    out.append(PixelSide(key, game.version, game, pixel.TITLES[n], PixelEventService, PixelAiService))
    if titles:
        from ..titles import imode as phones
        for name, key, package in ((FF1, phones.FF1, "ff1imode"), (FF2, phones.FF2, "ff2imode")):
            module, scripts = (import_module(f"ffd.titles.{package}.{part}") for part in ("data", "scripts"))
            joined = module.game_of(data, key, phones.JOINED)
            services = [getattr(scripts, n) for n in vars(scripts) if n.endswith(("EventService", "AiService")) and vars(scripts)[n].__module__ == scripts.__name__]
            for view in (joined.views if joined else ()):
                label = "all dumps joined" if view == phones.JOINED else view if len(joined.all_dumps) > 1 else joined.all_dumps[0].version
                out.append(ImodeSide(key if view in (phones.JOINED, joined.views[0]) else f"{key}:{view}", f"i-mode, {label}", module.game_of(data, key, view), name, *services))
    return out


# ------------------------------------------------------------------ two sides
#: labels of the same texts in editions that call them differently
SAME_TEXTS = ({"Dialogue", "All text", "Story text"}, {"Names: things, people, words", "Names: things"})


class Comparison:
    """Two sides of one game. Every list is made once; ``check`` fills in the state of a pair."""

    def __init__(self, a: Side, b: Side):
        if a.game != b.game:
            raise ValueError("Two editions of the same game are needed.")
        a, b = a.beside(b), b.beside(a)
        self.a, self.b = a, b
        self.same_numbers = a.numbers == b.numbers
        self.same_language = a.language == b.language
        self._pairs: Dict[tuple, List[Pair]] = {}

    def parts(self) -> List[str]:
        return [p for p in PARTS if p in self.a.has and p in self.b.has and (p != "battle" or self.a.battle and self.b.battle)]

    # ---------------------------------------------------------- tables
    def tables(self) -> Dict[str, str]:
        """Tables that both have, key -> label."""
        left, right = self.a.table_list(), self.b.table_list()
        return {k: label for k, label in left.items() if k in right}

    def single_tables(self) -> List[Tuple[str, str]]:
        """(label, side) of tables that only one edition has."""
        left, right = self.a.table_list(), self.b.table_list()
        return [(v, ONLY_A) for k, v in left.items() if k not in right] + [(v, ONLY_B) for k, v in right.items() if k not in left]

    def by_names(self, table) -> bool:
        return table in (*self.a.named_tables, *self.b.named_tables) or not self.same_numbers and table != "levels" and table not in self.lasting

    @cached_property
    def lasting(self) -> Tuple[str, ...]:
        """Tables that both editions can match by ``shared_key`` though their numbers are not all the same."""
        return () if self.same_numbers else self.a.lasting.get(self.b.numbers) or self.b.lasting.get(self.a.numbers) or ()

    def _held(self, side, table, row) -> str:
        """The numbers of what a record without a name holds, where those last; else nothing."""
        held = {"shops": "items", "encounter_groups": "formations"}.get(table)
        return ",".join(str(n) for _label, t, n in row.links if t == held) if held in self.lasting else ""

    def table(self, key, named: Optional[bool] = None) -> List[Pair]:
        """Records of a table; ``named``: match by name, by default only where numbers do not last."""
        named = self.by_names(key) if named is None else named
        at = ("tables", key, named)
        if at not in self._pairs:
            left, right = self.a.rows(key), self.b.rows(key)
            if not named and key in self.lasting:
                keys = [{side.shared_key(key, r): k for k, r in rows.items()} for side, rows in ((self.a, left), (self.b, right))]
                found = [(keys[0].get(i), keys[1].get(j)) for i, j in by_number(list(keys[0]), list(keys[1]))]
            elif named:
                names = lambda side, r: (self._held(side, key, r),) if self._held(side, key, r) else side.named_by(key, r)
                found = by_name([(k, names(self.a, r)) for k, r in left.items()], [(k, names(self.b, r)) for k, r in right.items()])
            else:
                found = by_number(list(left), list(right), lambda k: self.a.common(key, k), lambda k: self.b.common(key, k))
            self._pairs[at] = [Pair(i, j, left[i].name if i is not None else "", right[j].name if j is not None else "") for i, j in found]
        return self._pairs[at]

    @lru_cache(maxsize=None)
    def _numbers_of(self, table, named) -> dict:
        return {p.a: p.b for p in self.table(table, named) if p.a is not None}

    def fields(self, table, pair, named=None) -> List[FieldDiff]:
        """The fields of a matched pair, or those of the one that is there."""
        row_a = self.a.rows(table).get(pair.a) if pair.a is not None else None
        row_b = self.b.rows(table).get(pair.b) if pair.b is not None else None
        if row_a is None or row_b is None:
            side, row, state = (self.a, row_a, ONLY_A) if row_a is not None else (self.b, row_b, ONLY_B)
            return [FieldDiff(k, v if row_a is not None else None, v if row_a is None else None, state) for k, v in side.fields(table, row)[0].items()]
        compare = RowCompare(self._common, lambda k, t, n: (self.a, self.b)[k].name_of(t, n), self.same_language, self.same_numbers)
        return compare.fields(self._loose(table, self.a, row_a), self._loose(table, self.b, row_b))

    def _common(self, side, table, number):
        if self.same_numbers:
            return (self.a, self.b)[side].common(table, number)
        return number if side else self._numbers_of(table, self.by_names(table)).get(number)

    def _loose(self, table, side, row):
        """Fields and links of a record. Between unlike editions a field that packs more than its value gives the value alone."""
        fields, links = side.fields(table, row)
        if not self.same_numbers:
            fields.update({k: change(fields[k]) for (t, k), change in side.packed.items() if t == table and fields.get(k) is not None})
        return fields, links

    def same_name(self, table, pair) -> bool:
        """Whether both names agree, as far as the languages let us tell."""
        left, right = self.a.names(table, self.a.rows(table)[pair.a]), self.b.names(table, self.b.rows(table)[pair.b])
        both = [(x, y) for x, y in zip(left[1:], right[1:]) if x and y] or ([(left[0], right[0])] if self.same_language and left[0] and right[0] else [])
        return all(plain_name(x) == plain_name(y) for x, y in both)

    def check_row(self, table, pair, named=None) -> Pair:
        """Fills in the state; it stays empty when the records have no field in common."""
        if pair.state:
            return pair
        fields = [f for f in self.fields(table, pair, named) if f.state not in (ONLY_A, ONLY_B)]
        pair.count = sum(f.state == DIFFERENT for f in fields)
        pair.state = "" if not fields else DIFFERENT if pair.count else SAME if self.same_name(table, pair) else RENAMED
        return pair

    # ---------------------------------------------------------- texts
    @cached_property
    def text_labels(self) -> Tuple[dict, dict]:
        return self.a.texts(), self.b.texts()

    def text_partner(self, label) -> Optional[str]:
        """The texts of B that belong to texts of A."""
        theirs = self.text_labels[1]
        plain = lambda s: re.sub(r"^names: ", "", s.lower()).replace("abilities", "passives")
        scenario = re.match(r"(?:Dialogue (\d+):|Dialogue$)", label)
        if scenario and self.a.game == FFD:
            number = scenario[1] or str(self.a.scenario)
            return next((t for t in theirs if t.startswith(f"Dialogue {number}:") or t == "Dialogue" and str(self.b.scenario) == number), None)
        for group in SAME_TEXTS:
            if label in group:
                return next((t for t in theirs if t in group), None)
        return next((t for t in theirs if t == label), None) or next((t for t in theirs if plain(t) == plain(label)), None)

    def default_languages(self) -> Tuple[str, str]:
        a, b = self.a.languages, self.b.languages
        common = next((x for x in ("en", "ja", *a) if x in a and x in b), None)
        return (common, common) if common else (a[0], b[0])

    def _said(self, k, label, language) -> List[Tuple[str, str]]:
        """(text to show, plain text to match) of every record; two empty ones where there is none."""
        side, at = (self.a, self.b)[k], ("said", k, label, language)
        if at not in self._pairs:
            n = side.languages.index(language)
            self._pairs[at] = [(" | ".join(side.readable(s) for s in record[n] if s), plain_text(side.spoken(record[n]))) if n < len(record) else ("", "")
                               for record in self.text_labels[k][label]() or []]
        return self._pairs[at]

    def text(self, label_a, label_b, language_a, language_b, numbered: Optional[bool] = None) -> List[Pair]:
        """Texts next to each other. ``numbered``: by number; by default where the numbers agree better than chance."""
        at = ("texts", label_a, label_b, language_a, language_b, numbered)
        if at in self._pairs:
            return self._pairs[at]
        left, right = self._said(0, label_a, language_a), self._said(1, label_b, language_b)
        if numbered is None:
            numbered = self.numbered(label_a, label_b, language_a, language_b)
        if numbered:
            numbers = (self._text_number(side, label) for side, label in ((self.a, label_a), (self.b, label_b)))
            found = by_number(range(len(left)), range(len(right)), *numbers)
        else:
            found = by_text([plain for _t, plain in left], [plain for _t, plain in right])
        out = []
        for i, j in found:
            i = i if i is not None and left[i][0] else None
            j = j if j is not None and right[j][0] else None
            if i is None and j is None:
                continue
            pair = Pair(i, j, left[i][0] if i is not None else "", right[j][0] if j is not None else "")
            if not pair.state:
                pair.state = SAME if left[i][0] == right[j][0] else WORDING if language_a != language_b or left[i][1] == right[j][1] else DIFFERENT
            out.append(pair)
        self._pairs[at] = out
        return out

    def _text_number(self, side, label):
        kind = side.text_kinds.get(label) if self.same_numbers else None
        return (lambda i: side.common(kind, i)) if kind else (lambda i: i)

    def numbered(self, label_a, label_b, language_a, language_b) -> bool:
        """Whether the numbers of two lists of texts belong together."""
        if self.same_numbers and self.text_partner(label_a) == label_b or language_a != language_b:
            return True
        left, right = self._said(0, label_a, language_a), self._said(1, label_b, language_b)
        left, right = [plain for _t, plain in left], [plain for _t, plain in right]
        by_place = sum(a == b != "" for a, b in zip(left, right))
        return by_place * 1.2 >= sum(i is not None and j is not None for i, j in by_text(left, right))

    # ---------------------------------------------------------- scripts
    def _known(self, part, left, right) -> Optional[list]:
        """Pairs by what one side knows about the other's numbers, or ``None``."""
        if self.same_numbers or self.a.counterparts == self.b.counterparts:
            return None
        flip = self.b.counterparts
        side, own, other = (self.b, right, left) if flip else (self.a, left, right)
        found = {}
        for key in own:
            there = side.counterpart(part, key)
            if there is not None and there in other and there not in found.values():
                found[key] = there
        if not found:
            return None
        back = {v: k for k, v in found.items()}
        pairs = [(key, back.get(key)) for key in left] if flip else [(key, found.get(key)) for key in left]
        used = {j for _i, j in pairs}
        return pairs + [(None, key) for key in right if key not in used]

    def _keyed(self, at, left, right, named=False) -> List[Pair]:
        """Pairs of two dicts key -> name."""
        if at not in self._pairs:
            known = self._known(at[1] if at[0] == "pictures" else at[0], left, right) if named else None
            if known is not None:
                found = known
            elif named:
                found = by_name([(k, (n,)) for k, n in left.items()], [(k, (n,)) for k, n in right.items()])
            else:
                found = by_number(list(left), list(right))
            self._pairs[at] = [Pair(i, j, left[i] if i is not None else "", right[j] if j is not None else "") for i, j in found]
        return self._pairs[at]

    def scripts(self) -> List[Pair]:
        """Maps with their events."""
        left, right = ({k: label for k, (label, _at) in side.event_maps().items()} for side in (self.a, self.b))
        if self.same_numbers:
            pairs = self._keyed(("scripts",), left, right)
            if hasattr(self.a, "scripts") and hasattr(self.b, "scripts") and not any(isinstance(p.a or p.b, tuple) and (p.a or p.b)[0] == "script" for p in pairs):
                sides_ = [list(side.scripts.items()) for side in (self.a, self.b)]
                exact, loose = ([[repr([getattr(x, how) for x in lines]) for _key, lines in found] for found in sides_] for how in ("frame", "kind"))
                for i, j in by_text(*exact, loose):
                    a, b = (found[k][0] if k is not None else None for found, k in zip(sides_, (i, j)))
                    pairs.append(Pair(a, b, self.a.script_label(a) if a else "", self.b.script_label(b) if b else ""))
            return pairs
        tail = lambda found: {k: re.sub(r"^(?:map )?\d+\s*", "", v) for k, v in found.items()}
        return self._keyed(("scripts",), tail(left), tail(right), True)

    def battle(self, bank) -> List[Pair]:
        """Battle scripts of a bank; empty ones are left out."""
        left, right = ({slot: label for slot, label, empty in side.battle.scripts(bank) if not empty} for side in (self.a, self.b))
        if self.same_numbers or self.a.battle_banks.get(bank) != "monsters":
            at, table = ("battle", bank), self.a.battle_banks.get(bank)
            if at not in self._pairs:
                found = by_number(list(left), list(right), lambda k: self.a.common(table, k), lambda k: self.b.common(table, k))
                self._pairs[at] = [Pair(i, j, left.get(i, ""), right.get(j, "")) for i, j in found]
            return self._pairs[at]
        return self._keyed(("battle", bank), left, right, True)

    def lines(self, pair, bank=None) -> tuple:
        """(lines of A, lines of B, rows of ``align``, or ``None`` when the editions have different script languages)."""
        shared, deeds = set(self.tables()), any(getattr(side, "by_deeds", False) for side in (self.a, self.b)) and all(hasattr(side, "deed_lines") for side in (self.a, self.b))

        def read(side, key):
            return [] if key is None else side.battle_lines(bank, key) if bank is not None else (side.deed_lines if deeds else side.event_lines)(key, shared)
        left, right = read(self.a, pair.a), read(self.b, pair.b)
        if bank is None and self.a.event_code != self.b.event_code or bank is not None and not self.same_numbers:
            return left, right, None
        return left, right, align(left, right, bank is None and self.a.event_operands != self.b.event_operands)

    def check_script(self, pair, bank=None) -> Pair:
        if not pair.state:
            rows = self.lines(pair, bank)[2]
            if rows is not None:
                pair.state, pair.count = script_state(rows)
        return pair

    # ---------------------------------------------------------- pictures and maps
    @lru_cache(maxsize=None)
    def shown(self, kind) -> Tuple[dict, dict]:
        """Pictures of a kind, or maps (kind ``maps``), of both sides."""
        return tuple(side.maps() if kind == "maps" else side.pictures(kind) for side in (self.a, self.b))

    def pictures(self, kind) -> List[Pair]:
        left, right = ({k: s.name for k, s in found.items()} for found in self.shown(kind))
        return self._keyed(("pictures", kind), left, right, not self.same_numbers)

    def images(self, kind, pair) -> tuple:
        left, right = self.shown(kind)
        return (left[pair.a].make() if pair.a is not None else None, right[pair.b].make() if pair.b is not None else None)

    def check_picture(self, kind, pair, images=None) -> Pair:
        if not pair.state:
            a, b = images or self.images(kind, pair)
            pair.state, pair.count = picture_state(a, b, kind in OF_TILES) if a is not None and b is not None else (DIFFERENT, 0)
        return pair

    # ---------------------------------------------------------- everything
    def sections(self) -> Iterator[Tuple[str, object, str, Callable[[], List[Pair]], Callable[[Pair], Pair]]]:
        """(part, key, label, function that returns the pairs, function that checks one)."""
        parts = self.parts()
        if "tables" in parts:
            for key, label in self.tables().items():
                yield "tables", key, label, lambda k=key: self.table(k), lambda p, k=key: self.check_row(k, p)
        if "texts" in parts:
            languages = self.default_languages()
            for label in self.text_labels[0]:
                partner = self.text_partner(label)
                if partner:
                    yield "texts", (label, partner), label, lambda x=label, y=partner: self.text(x, y, *languages), lambda p: p
        if "scripts" in parts:
            yield "scripts", None, "Events of the maps", self.scripts, self.check_script
        if "battle" in parts:
            for bank, name in self.a.battle_banks.items():
                if bank in self.b.battle_banks:
                    yield "battle", bank, f"Battle scripts: {name}", lambda n=bank: self.battle(n), lambda p, n=bank: self.check_script(p, n)
        if "pictures" in parts:
            for kind, label in PICTURES.items():
                yield "pictures", kind, label, lambda k=kind: self.pictures(k), lambda p, k=kind: self.check_picture(k, p)
        if "maps" in parts:
            yield "maps", "maps", "Maps as pictures", lambda: self.pictures("maps"), lambda p: self.check_picture("maps", p)


def tally(pairs) -> Dict[str, int]:
    """How many pairs are in each state; "" counts those not compared yet."""
    out = dict.fromkeys((*STATES, ""), 0)
    for pair in pairs:
        out[pair.state] += 1
    return out


def write_differences(comparison, folder, parts=("tables", "texts", "scripts", "battle"), log=print, stopped=lambda: False) -> int:
    """What differs, as CSV and text files in ``folder``; returns the number of files."""
    folder, written, overview = Path(folder), 0, []
    name = lambda text: re.sub(r"[^\w.-]+", "_", str(text)).strip("_")
    for part, key, label, make, check in comparison.sections():
        if part not in parts or stopped():
            continue
        pairs = [check(p) for p in make()]
        overview.append((PARTS[part], label, pairs))
        changed = [p for p in pairs if p.state not in (SAME, WORDING)]
        log(f"{label}: {len(changed)} of {len(pairs)} differ")
        if not changed:
            continue
        path = folder / part / name(label)
        path.parent.mkdir(parents=True, exist_ok=True)
        if part in ("scripts", "battle"):
            with open(path.with_suffix(".txt"), "w", encoding="utf-8") as fh:
                for p in changed:
                    _write_script(fh, comparison, p, key if part == "battle" else None)
        else:
            with open(path.with_suffix(".csv"), "w", encoding="utf-8-sig", newline="") as fh:
                _write_pairs(csv.writer(fh), comparison, part, key, changed)
        written += 1
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "overview.csv", "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["part", "list", "A", "B", *STATES])
        for part, label, pairs in overview:
            count = tally(pairs)
            writer.writerow([part, label, sum(p.a is not None for p in pairs), sum(p.b is not None for p in pairs), *(count[s] for s in STATES)])
    return written + 1


def _write_pairs(writer, comparison, part, key, pairs):
    if part != "tables":
        writer.writerow(["A", "B", "state", "text or name in A", "text or name in B"])
        writer.writerows([p.a, p.b, p.state, p.name_a, p.name_b] for p in pairs)
        return
    writer.writerow(["A", "B", "name in A", "name in B", "field", comparison.a.label, comparison.b.label])
    for p in pairs:
        head = [p.a, p.b, p.name_a, p.name_b]
        if p.state != DIFFERENT:
            writer.writerow([*head, f"({p.state})", "", ""])
        else:
            writer.writerows([*head, f.name, f.a, f.b] for f in comparison.fields(key, p) if f.state == DIFFERENT)


def _write_script(fh, comparison, pair, bank):
    fh.write(f"\n=== {pair.name_a or pair.a} | {pair.name_b or pair.b} ({pair.state})\n")
    if pair.state in (ONLY_A, ONLY_B):
        return
    left, right, rows = comparison.lines(pair, bank)
    if rows is None:
        fh.write("not compared: these editions have different script languages\n")
        return
    head = ""
    for i, j, state in rows:
        if i is not None and left[i].head:
            head = left[i].text
        if state in (DIFFERENT, ONLY_A, ONLY_B):
            if head:
                fh.write(f"@@ {head}\n")
                head = ""
            if i is not None:
                fh.write(f"- {left[i].text}\n")
            if j is not None:
                fh.write(f"+ {right[j].text}\n")
