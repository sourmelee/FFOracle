#!/usr/bin/env python3
"""Final Fantasy Dimensions as a game module (``module/1``) for FFSeraph's second core, built from your own files.

    python tools/ffd_module.py --plan
    python tools/ffd_module.py --android PATH --out FOLDER/modules/ffd [--maps start | all | NAME,NAME ...]

PATH is your Android game: ``main.obb``, or a folder with its files (``Android/raw_obb`` or ``proper_obb``). The module is written
under names of its own, never under the names of the game's files:

    FOLDER/module.json  ffseraph-game.txt  tables.ffmd  README.txt
    FOLDER/tables/NAME.json                 the game's records, a field a column
    FOLDER/maps/NAME.json  NAME.map         FOLDER/tilesets/sheet-N-V.png
    FOLDER/figures/NAME.png                 FOLDER/icons/hand.png

**Tables.** The twelve record tables of ``boot_data.dat`` under the names and with the columns of FFSentinel's schema
(``schemas/ffd_android_boot_data.json``: every byte of a record is a field): scenarios, magic, abilities, commands, items, jobs, fusions,
levels, monsters, magic_links, weapon_motions, motions. Magic, abilities, commands, items and jobs have a column ``help``, the game's own
description, which the menu shows. ``characters`` is ``chara_set.dat`` (what each of the 21 begins a new game with,
``GameClass::ReadStartData``); ``figures``, ``outfits`` (who looks how in which job) and ``maps`` say what this tool wrote; ``bag`` and ``starting_bag`` are what the provider
``items`` reads (a new game's bag is not read yet and left empty).

**Maps** are the game's own (``FieldClass::LoadMapInfo``, ``ffd.field.map_header``): the layers with tiles in their order, those up to the
map's overhead threshold under the figures. A tile word of the game (sheet slot * 256 + chip, 0 nothing) is a tile of the format as it is.
**Walls** are worked out square by square on the layer the game begins the map on, by the game's own rule (``CheckMovePass``;
``ffd.field.chips``): the square's flags are its plane's where the layer has one, else its chip's; ``+`` open whatever the sides say
(flag 2), ``#`` blocked (flag 1), else the chip's four pass bits: ``.`` all open, a hex digit the sides that are (1 up, 2 down, 4 left,
8 right). What the format cannot say yet is counted and reported, never guessed: a second level (the flags that lift a figure to another
layer), counters, squares that hurt or hide, layers that wrap (those maps are not written).

**Figures.** A party member's field sheet holds 48 x 48 cells; ``field_anm.dat`` (entry 1) says which cells a walk shows and for how long.
The module's sheets are the game's own, which every other module follows. A member in a job has one more: the walk is their own, the battle
the job's; the table ``outfits`` names it.

Read-only on the inputs. The module is your game: write it outside every repository, such as ``modules/ffd`` beside FFSeraph.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CHECKER = ROOT / "ffd" / "titles" / "ffsentinel" / "tools" / "module_check.py"
SCHEMA = "schemas/ffd_android_boot_data.json"
EDITION = {"game": "ffd", "edition": "android"}
#: the record tables of boot_data.dat, in the schema's order
RECORDS = ("scenarios", "magic", "abilities", "commands", "items", "jobs", "fusions", "levels", "monsters", "magic_links", "weapon_motions", "motions")
#: The tables whose records the game describes in a line or two of ``system_message``, and what FFOracle calls that part of it.
LEFT_BEHIND = ("デバッグ", "枠", "予備")                    # in an item's Japanese name: debug, place, spare
HELP = {"magic": "Magic", "abilities": "PassiveAbility", "commands": "CommandAbility", "items": "Item", "jobs": "Job"}
#: The pointing hand with its shadow on the interface's first sheet (x, y, width, height), as FFSeraph cuts it for the game itself.
HAND = (166, 118, 23, 22)
KINDS = {"u8": "u8", "s8": "i8", "u16be": "u16", "s16be": "i16", "u32be": "u32", "s32be": "i32", "u16be+u8": "u32"}
#: what the module names; every provider is a part of FFSeraph's neutral core (FFSentinel data/module_providers.json)
MODULE = {
    "id": "ffd", "title": "Final Fantasy Dimensions", "version": "1", "saves": 1,
    # the rules are named "dimensions": "ffd" on a card is the name of FFSeraph's own, sealed rules of the game
    "ruleset": {"name": "dimensions", "party": {"active": 5, "reserve": 3, "parties": 3}, "turns": "ffd-atb", "growth": ["ffd-levels"],
                "abilities": ["ffd-jobs", "ffd-abilities", "ffd-magic"], "resources": ["mp", "items", "ffd-use", "ffd-parties"], "equipment": "ffd-equipment",
                "battle": "ffd-battle", "monsters": "ffd-ai",
                "menus": ["items", "magic", "equipment", "abilities", "jobs", "order", "status", "config", "save", "cheats"], "look": "ffseraph"},
    "cheats": {"everything": True, "party": True},
    #: the test room: a house of the first town (group 0, map 501), which is FFSeraph's own walking fixture; the party is the first of PARTIES
    "start": {"group": 0, "map": 501},
}
#: The parties by the game's own numbers (event command 0x71): what each is called here. The third is led in one scene of the story, what somebody remembers; it has no name.
PARTIES = ("Warriors of Light", "Warriors of Darkness", "")
#: The scripts that make both parties what they are when the first chapter has ended, (group, map, event) in the story's order: their commands
#: 0x17, 0x18 and 0x71 say who stands where and in which row (docs/formats/events.md, "Party-table ops").
LINE_UPS = ((0, 400, 8), (0, 1500, 6), (0, 1600, 12), (0, 1700, 2), (0, 2010, 14), (0, 2011, 13), (0, 2011, 2), (0, 2011, 4), (0, 2901, 0))
FACINGS = ("up", "down", "left", "right")                       # the game's own numbers of directions, and the format's
ROWS = ("up", "down", "left", "right")
#: flags of a square (ffd.field.chips F_*) that the format's walls cannot say yet, by what they are counted as
UNSAID = {0x4: "lifts to layer 0", 0x8: "lifts to layer 1", 0x800: "lifts to layer 2", 0x10: "hurts", 0x20: "counter", 0x40: "hides",
          0x100: "wades", 0x200: "closed to people", 0x400: "water"}
ATLAS = (256, 512)                                              # a walking sheet of the game
WALK_ENTRY = 1                                                  # its animations in field_anm.dat
MEMBERS = 8                                                     # who can change jobs: the variants of a job's sheet are their numbers
#: the format's cells (row, column) for the animations of FIGHTS: waits, guards, kneels, strides, arm raised, strikes, is hit, cheers, lies, walks on, chants, chants on
CELLS = ((3, 0), (3, 1), (3, 4), (3, 2), (4, 3), (3, 3), (4, 0), (4, 4), (5, 0), (5, 1), (4, 1), (4, 2))
FIGHTS = (0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)                 # of btlanm_sp.dat: the animations of one picture that look to the left
WALKS = {"up": 5, "down": 6, "left": 7}                         # the walk cycles of that entry


def slug(text, number, taken) -> str:
    """A file name of a module from a name of the game: small letters, digits and hyphens; no name: unnamed-NUMBER."""
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    if not s or not s[0].isalnum():
        s = "unnamed"
    s = f"{s}-{number}"[:60]
    taken.add(s)
    return s


def walls_of(world, layer) -> tuple:
    """(the walls of a map as the format writes them, what was counted): every square of ``layer`` by the game's rule of passing
    (``CheckMovePass``): the flags are the plane's where the layer has one and it says something, else the chip's; flag 2 comes before
    flag 1; else the chip's four pass bits."""
    walls, counted = [], Counter()
    for y in range(world.h):
        line = ""
        for x in range(world.w):
            over, record = world._plane(layer, x, y), world.rec(world._cell(layer, x, y))
            flags, sides = over if over else record[2], record[1] & 15
            sign = "+" if flags & 2 else "#" if flags & 1 else "." if sides == 15 else "%x" % sides
            counted["blocked" if sign == "#" else "open whatever the sides say" if sign == "+" else "free" if sign == "." else "some sides open"] += 1
            for bit, what in UNSAID.items():
                if flags & bit:
                    counted["not said: " + what] += 1
            line += sign
        walls.append(line)
    return walls, counted


class Obb:
    """The files of a ``main.obb`` in the shape ``AssetSource`` reads."""

    def __init__(self, path):
        from ffd.containers.obb import load_obb_as_dict
        self.obb_path, self.game = str(path), None
        self.obb_files = load_obb_as_dict(str(path), "raw")

    def in_obb(self, name):
        found = self.obb_files.get(name)
        return found if found is not None or not name.endswith(".dat") else self.obb_files.get(name[:-4] + ".png")


def open_source(path):
    """The game's files: an ``.obb`` or a folder of them."""
    from ffd.services.assets import AssetSource
    path = Path(path)
    if path.is_dir():
        return AssetSource(None, str(path))
    if path.is_file():
        return AssetSource(Obb(path), None)
    raise FileNotFoundError(f"{path} is neither main.obb nor a folder of the game's files")


class Game:
    """What the builder reads of the game."""

    def __init__(self, source):
        from ffd.titles import ffsentinel
        from ffd.titles.dimensions.tables import DimensionsTables
        self.source = source
        self.tables = DimensionsTables(source)
        if not self.tables.available():
            raise FileNotFoundError("boot_data.dat is not among these files: this is not Final Fantasy Dimensions for Android")
        self.schema = ffsentinel.load_json(SCHEMA)
        self.names = self.tables.names
        from ffd.text.system_message import SystemMessageLookup
        self.messages = SystemMessageLookup(self.source.get("system_message.msd") or self.source.get("system_message.dat") or b"")

    def need(self, name) -> bytes:
        found = self.source.get(name)
        if found is None and name.endswith(".dat"):
            found = self.source.get(name[:-4] + ".msd")
        if found is None:
            raise FileNotFoundError(f"{name} is not among the game's files")
        return found

    def picture(self, stem):
        """A picture of the game (``stem``.dat or .png) as RGBA, or None. Read anew each time: a whole game's sheets are not kept."""
        from ffd.services.assets import decode_image_bytes
        for name in (stem + ".dat", stem + ".png"):
            raw = self.source.get(name)
            if raw is not None:
                image = decode_image_bytes(raw)
                if image is not None:
                    return image
        return None

    # ------------------------------------------------------------------ tables
    def records(self, name) -> dict:
        """A table of boot_data.dat: ``name`` and ``name_ja`` as the game shows them, then every field of the schema a column."""
        section = next(s for s in self.schema["sections"] if s["name"] == name)
        columns, texts = {"name": "text", "name_ja": "text"}, 2
        if name in HELP:
            columns["help"], texts = "text", 3
        for f in section["fields"]:
            for field in (f["name"] if isinstance(f["name"], list) else [f["name"]]):
                columns[field] = KINDS[f["type"]]
        found = {row.id: row for row in self.tables.rows(name)}
        rows = []
        for number in range(max(found, default=-1) + 1):          # a row's number is its place: a slot without a record stays, empty
            row = found.get(number)
            values = {"name": row.name if row else "", "name_ja": row.jp if row else ""}
            if name in HELP:
                values["help"] = " ".join(self.messages.desc(HELP[name], number).split())
            for field in list(columns)[texts:]:
                values[field] = int(row.fields[field]) if row else 0
            rows.append(values)
        return {"table": name, "source": {**EDITION, "from": f"{name} of boot_data.dat (FFSentinel {SCHEMA}); names" + (" and help" if name in HELP else "") + ": system_message.dat"},
                "columns": columns, "rows": rows}

    def characters(self, figures) -> dict:
        from ffd.characters.parser import parse_chara_set_android, parse_chara_start_learned
        from ffd.constants import CHARA_TABLE
        raw = self.need("chara_set.dat")
        learned = parse_chara_start_learned(raw)
        english = {number: name for number, _ja, name, *_ in CHARA_TABLE}
        rows = []
        for r in parse_chara_set_android(raw):
            abilities, spells = learned[r["id"]] if r["id"] < len(learned) else ([], [])
            right, left, head, body, accessory = (r["equipment"] + [0] * 5)[:5]
            rows.append({"name": english.get(r["id"], ""), "name_ja": r["name"], "job": r["job"], "level": r["level"],
                         **dict(zip(("hp", "mp", "strength", "speed", "vitality", "intellect", "mind"), r["attrs"])), "left_handed": r["hand"],
                         "right_hand": right, "left_hand": left, "head": head, "body": body, "accessory": accessory,
                         "equipment_lock": r["equip_lock"], "slot_abilities": list(r["abilities"]), "learned_abilities": list(abilities),
                         "learned_spells": list(spells), "sheet": r["f186"], "sheet_variant": r["f187"], "unknown_0": r["f173"],
                         "side_mask": r["f174"], "unknown_37": r["f188"], "unknown_38": r["f189"], "unknown_39": r["f190"],
                         "job_system": r["f191"], "figure": figures.get((r["f186"], r["f187"]))})
        columns = {"name": "text", "name_ja": "text", "job": "ref:jobs", "level": "u8", "hp": "u8", "mp": "u8", "strength": "u8", "speed": "u8",
                   "vitality": "u8", "intellect": "u8", "mind": "u8", "left_handed": "u8", "right_hand": "ref:items",
                   "left_hand": "ref:items", "head": "ref:items", "body": "ref:items", "accessory": "ref:items", "equipment_lock": "u8",
                   "slot_abilities": "list:u16", "learned_abilities": "list:u16", "learned_spells": "list:u16", "sheet": "u8",
                   "sheet_variant": "u8", "unknown_0": "u8", "side_mask": "u8", "unknown_37": "u8", "unknown_38": "u8", "unknown_39": "u8",
                   "job_system": "u8", "figure": "ref:figures"}
        return {"table": "characters", "columns": columns, "rows": rows, "source": {
            **EDITION, "from": "chara_set.dat: what each character begins a new game with (GameClass::ReadStartData); hp to mind: what is "
                               "added to what level and job give (docs/formats/job_progression.md, 8.1); side_mask: 1 Light, 2 Dark; job_system, bit 0: "
                               "can change jobs; name: FFOracle's list"}}

    def parties(self) -> dict:
        """Who stands where in each party when the first chapter has ended: the story's own commands, run by the reference (``ffd.field.party_ops``)."""
        from ffd.events.android import parse_android_event_pack
        from ffd.field import party_ops as O
        from ffd.field.hazards import Member
        from ffd.field.vm_vars import FieldMem
        members = {n: Member(hp=1, max_hp=1, mp=0, max_mp=0, status=0) for n in range(24)}
        for m in members.values():
            m.value = 0
        sides, led = [O.PartyState([-1] * O.PARTY_SLOTS, members) for _ in PARTIES], 0
        for group, number, event in LINE_UPS:
            found = [e for e in parse_android_event_pack(self.names.map_records[(group, number)])["events"] if e["event_id"] == event]
            if len(found) != 1:
                raise ValueError(f"map {number} of group {group} has no event {event}: this is another edition of the game")
            for command in found[0]["scripts"]:
                if command[:1] == b"\x71" and command[1] & 1:
                    led = command[2]
                elif command[:1] in (b"\x17", b"\x18"):
                    O.run_party_op(FieldMem(), command, sides[led])
        rows = []
        for name, side in zip(PARTIES, sides):
            there = list(side.slots)
            while there and there[-1] == -1:
                there.pop()
            rows.append({"name": name, "members": there, "back": [int(who != -1 and members[who].value != 0) for who in there]})
        return {"table": "parties", "columns": {"name": "text", "members": "list:i16", "back": "list:u8"}, "rows": rows, "source": {
            **EDITION, "from": "the event commands 0x17, 0x18 and 0x71 of the scripts of the first chapter (" + ", ".join("%d/%d/%d" % at for at in LINE_UPS) + "); the names are FFOracle's"}}

    # ------------------------------------------------------------------ figures
    def walk(self) -> dict:
        """How a walking sheet of the game is cut: {'cells': {facing: [standing, stride, stride] as (x, y, w, h)}, 'foot', 'walk', 'ticks'}."""
        from ffd.animation.parser import parse_field_anm
        entry = parse_field_anm(self.need("field_anm.dat"))[WALK_ENTRY]
        cells, ticks, foot = {}, set(), set()
        for facing, number in WALKS.items():
            keys = entry["sub_anims"][number]["keyframes"]
            order = [k["sprite_idx"] for k in keys]
            if len(order) != 4 or order[1] != order[3] or len(set(order)) != 3:
                raise ValueError(f"the walk {facing} of field_anm.dat is not stride, standing, stride, standing: {order}")
            ticks |= {k["duration"] for k in keys}
            foot |= {(-k["part_x"], -k["part_y"]) for k in keys}
            # the engine reads a frame's first number as x (MtxAnmData::Draw); the parser's keys say it the other way round
            cells[facing] = [(f["y"], f["x"], f["w"], f["h"]) for f in (entry["frames"][i] for i in (order[1], order[0], order[2]))]
        sizes = {c[2:] for row in cells.values() for c in row}
        if len(ticks) != 1 or len(foot) != 1 or len(sizes) != 1:
            raise ValueError("the walks of field_anm.dat do not share one cell, one foot and one pace")
        return {"cells": cells, "cell": sizes.pop(), "foot": foot.pop(), "walk": [1, 0, 2, 0], "ticks": ticks.pop()}

    def figure(self, sheet, variant):
        """The game's own sheet of a character as it is (the format's sheets are laid out like it), or None where the game's picture is not such a sheet."""
        picture = self.picture(f"fldchr{sheet}_{variant}")
        return picture.convert("RGBA") if picture is not None and picture.size == ATLAS else None

    def fights(self, record) -> dict:
        """{animation: (x, y, w, h)}: the first picture of each animation of a record of btlanm_sp.dat's first bank (0: a member's own sheet, 1: the sheet of a job)."""
        from ffd.animation.parser import parse_btl_anm
        entry = next(e for e in parse_btl_anm(self.need("btlanm_sp.dat")) if e["btl_entry"] == 0 and e["btl_sub"] == record)
        return {a["index"]: tuple(a["keyframes"][0]["frame"][k] for k in "xywh") for a in entry["sub_anims"] if a["keyframes"]}

    def in_job(self, own, image, variant, record):
        """The sheet of a member in a job: the walk of the member's own sheet, and in the cells of the battle what the same animation shows of the job's sheet.
        Who has fallen is shown by their own sheet, as the game does it (GetPlayerAppearance: status 128). None without a sheet of the job."""
        picture = self.picture(f"fldchr{image}_{variant}")
        if picture is None:
            return None
        picture, out = picture.convert("RGBA"), own.copy()
        mine, theirs = self.fights(0), self.fights(record)
        for number in (n for n in FIGHTS if n != 9):
            x, y, w, h = mine[number]
            a, b, c, d = theirs[number]
            if (w, h) != (c, d):
                raise ValueError(f"animation {number} of record {record} shows cells of {c} x {d}")
            out.paste(picture.crop((a, b, a + c, b + d)), (x, y))
        return out

    # ------------------------------------------------------------------ maps
    def world(self, chunk):
        """(header, chips) of a map as the game loads it."""
        from ffd.field import chips as C
        from ffd.field import map_header
        info = map_header.load_map_info(chunk, 4)
        wide, high = info["words"][0xdc18], info["words"][0xdc1c]
        layers = [C.Layer(tiles=bool(l["tiles"]), plane1=bool(l["second"]), plane=bool(l["attr"]), wrap_x=bool(l["wrap_x"]),
                          wrap_y=bool(l["wrap_y"]), tile=list(struct.unpack(f"<{wide * high}H", l["tile_data"])) if l["tile_data"] else None,
                          flags_plane=l["attr_data"]) for l in info["layers"]]
        world = C.ChipWorld(wide, high, layers)
        capk = self.need("capk.dat")
        for _name, slot, mc, variant in info["hooks"][:2]:
            if mc >= 0:
                C.load_chip_attribute(world, capk, slot, mc)
                world.slots[slot][0], world.slots[slot][1] = mc, variant
        return info, world

    def sheet_of(self, mc, variant):
        """The file of a sheet as the game picks it (LoadChipImage: the variant, else variant 0)."""
        for v in (variant, 0):
            if self.source.get(f"mc{mc}_{v}.dat") is not None or self.source.get(f"mc{mc}_{v}.png") is not None:
                return mc, v
        return None

    def map_written(self, name, chunk):
        """(a map as the format writes it, {sheet name: (mc, variant)}, what was counted), or (None, None, why) where the format cannot hold it."""
        info, world = self.world(chunk)
        words, wide, high = info["words"], world.w, world.h
        if not (1 <= wide <= 1024 and 1 <= high <= 1024):
            return None, None, "no squares"
        walked = words[0xdc48]
        if not (world._in_layer(walked) and world.layers[walked].tiles):
            return None, None, "the layer it begins on has no tiles"
        if any(l.tiles and (l.wrap_x or l.wrap_y) for l in world.layers):
            return None, None, "a layer wraps"
        place, names, files = {}, [], {}
        for slot in (0, 1):
            found = self.sheet_of(world.slots[slot][0], world.slots[slot][1]) if world.slots[slot][0] >= 0 else None
            if found is None:
                continue
            sheet = "sheet-%d-%d" % found
            if sheet not in names:                               # a map may name one sheet in both of its places
                names.append(sheet)
                files[sheet] = found
            place[slot] = names.index(sheet)
        if not names:
            return None, None, "no sheet of tiles"
        counted, layers = Counter(), []
        for number, layer in enumerate(world.layers):
            if not layer.tiles:
                continue
            tiles = []
            for y in range(high):
                row = []
                for word in layer.tile[y * wide:(y + 1) * wide]:
                    if word and word >> 8 not in place:
                        counted["tiles of a sheet that is not there"] += 1
                    row.append(place[word >> 8] * 256 + (word & 255) if word >> 8 in place else 0)
                tiles.append(row)
            layers.append({"under": number <= words[0xdc2c], "tiles": tiles})
        if not layers[0]["under"]:
            layers[0]["under"] = True
            counted["no layer under the figures: the first taken"] += 1
        walls, said = walls_of(world, walked)
        counted.update(said)
        x, y = words[0xdc4c], words[0xdc50]
        if not (0 <= x < wide and 0 <= y < high and walls[y][x] != "#"):
            free = [(abs(q - x) + abs(r - y), r, q) for r in range(high) for q in range(wide) if walls[r][q] != "#"]
            if not free:
                return None, None, "no square to stand on"
            _far, y, x = min(free)
            counted["start moved to the nearest free square"] += 1
        return ({"map": name, "size": [wide, high], "dots": 32, "sheets": names, "layers": layers, "walls": walls,
                 "start": {"x": x, "y": y, "facing": FACINGS[words[0xdc54] & 3]}}, files, counted)


def plan() -> str:
    """What the tool makes, in words; needs no game file."""
    from ffd.titles import ffsentinel
    schema, rules = ffsentinel.load_json(SCHEMA), MODULE["ruleset"]
    lines = [f"{MODULE['title']} (module {MODULE['id']}, version {MODULE['version']})", "tables of boot_data.dat, a field a column:"]
    for name in RECORDS:
        section = next(s for s in schema["sections"] if s["name"] == name)
        lines.append(f"  {name}: {sum(len(f['name']) if isinstance(f['name'], list) else 1 for f in section['fields'])} columns, name, name_ja" + (", help" if name in HELP else ""))
    lines += ["  characters: chara_set.dat, what each begins a new game with", "  figures, outfits, maps: what this tool wrote",
              "  bag, starting_bag: the bag of the provider items (a new game's bag is not read yet)",
              "maps: the game's own layers and tiles; walls by the game's rule of passing, square by square",
              "figures: the characters' own sheets as they are, and each of the eight in each job (NAME-JOB: the own walk, the job's battle)",
              f"begins on map {MODULE['start']['map']} of group {MODULE['start']['group']} with the first of {len(PARTIES)} parties, as the story's scripts line it up",
              f"rules: party {rules['party']['active']} in {rules['party']['parties']} parties; " + ", ".join(
                  [rules["turns"], *rules["growth"], *rules["abilities"], *rules["resources"], rules["equipment"], rules["battle"], rules["monsters"]]),
              "menu: " + ", ".join(rules["menus"]) + "; look: " + rules["look"]]
    return "\n".join(lines)


def _json_map(m: dict) -> str:
    """A map as written: one row of tiles a line."""
    rows = lambda items: ["    " + json.dumps(r) + ("," if i < len(items) - 1 else "") for i, r in enumerate(items)]
    lines = ['{"map": %s, "size": %s, "dots": %d, "sheets": %s,' % (json.dumps(m["map"]), json.dumps(m["size"]), m["dots"], json.dumps(m["sheets"])), ' "layers": [']
    for n, layer in enumerate(m["layers"]):
        lines += ['  {"under": %s, "tiles": [' % json.dumps(layer["under"])] + rows(layer["tiles"]) + ["  ]}" + ("," if n < len(m["layers"]) - 1 else "")]
    lines += [" ],", ' "walls": ['] + rows(m["walls"]) + [" ],", ' "start": %s}' % json.dumps(m["start"])]
    return "\n".join(lines) + "\n"


def build(source, out: Path, maps="start", log=print) -> dict:
    """Write the module into ``out`` (empty or new, named as the module) and have it checked and packed. Returns what was counted."""
    game, out = Game(source), Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty; a module is built into a folder of its own")
    if out.name != MODULE["id"]:
        raise ValueError(f"the folder must bear the module's id: {out.parent / MODULE['id']}")
    for part in ("maps", "tilesets", "figures", "tables"):
        (out / part).mkdir(parents=True, exist_ok=True)
    counted = Counter()
    # --- maps: every map gets a row; those asked for are written
    taken, rows, records = set(), [], game.names.map_records
    start_key = (MODULE["start"]["group"], MODULE["start"]["map"])
    names = {key: slug(info.name, key[0] * 100000 + key[1], taken) for key, info in sorted(game.names.maps.items())}
    if start_key not in names:
        raise LookupError(f"the game has no map {start_key[1]} in group {start_key[0]}")
    wanted = {start_key} if maps == "start" else set(names) if maps == "all" else {k for k, n in names.items() if n in set(maps.split(","))} | {start_key}
    written, sheets = {}, {}
    for key in sorted(names):
        info, name, file = game.names.maps[key], names[key], ""
        if key in wanted:
            try:
                made, files, said = game.map_written(name, records[key])
            except (IndexError, struct.error, KeyError) as error:
                made, files, said = None, None, f"not read ({type(error).__name__})"
            if made is None:
                counted[f"maps not written: {said}"] += 1
                if key == start_key:
                    raise ValueError(f"the map the module begins on cannot be written: {said}")
            else:
                (out / "maps" / f"{name}.json").write_text(_json_map(made), encoding="utf-8", newline="\n")
                sheets.update(files)
                counted.update(said)
                counted["maps"] += 1
                counted["squares"] += made["size"][0] * made["size"][1]
                written[key], file = made, name
        rows.append({"number": key[0] * 100000 + key[1], "group": key[0], "id": key[1], "name": info.name, "map": file, "width": info.width,
                     "height": info.height, "song": info.bgm, "battle_song": info.battle_bgm, "encounters": info.encounter_ratio,
                     "battle_background": info.battle_bg, "battle_background_variant": info.battle_bg_variant})
    for sheet, (mc, variant) in sorted(sheets.items()):
        picture = game.picture(f"mc{mc}_{variant}")
        if picture is None or picture.width != 512 or picture.height % 32:
            raise ValueError(f"mc{mc}_{variant} is not a sheet of 16 tiles a row")
        picture.save(out / "tilesets" / f"{sheet}.png")
    counted["tilesets"] = len(sheets)
    made = {"maps": {"table": "maps", "source": {**EDITION, "from": "the map packs mpk*.dat; number: group * 100000 + id; name: the place the game shows; map: the file in maps/, empty where none was written"},
                     "columns": {"number": "u32", "group": "u8", "id": "u16", "name": "text", "map": "text", "width": "u16", "height": "u16", "song": "u8",
                                 "battle_song": "u8", "encounters": "u8", "battle_background": "u8", "battle_background_variant": "u8"}, "rows": rows}}
    # --- who walks
    walk, figures, figure_rows, outfits, raw = game.walk(), {}, [], [], game.need("chara_set.dat")
    from ffd.characters.parser import parse_chara_set_android
    from ffd.constants import CHARA_TABLE
    english, taken = {number: name for number, _ja, name, *_ in CHARA_TABLE}, set()
    jobs = game.records("jobs")["rows"]
    if [game.fights(0)[k][:2] for k in FIGHTS] != [(1 + 50 * c, 1 + 50 * r) for r, c in CELLS]:
        raise ValueError("btlanm_sp.dat does not show the cells of a member's sheet the format names")
    if {f: [c[:2] for c in cells] for f, cells in walk["cells"].items()} != {f: [(1 + 50 * c, 1 + 50 * r) for c in range(3)] for f, r in (("up", 1), ("down", 0), ("left", 2))} or walk["foot"] != (24, 48):
        raise ValueError("field_anm.dat does not walk by the cells the format names")
    for r in parse_chara_set_android(raw):
        key = (r["f186"], r["f187"])
        if key in figures:
            continue
        picture = game.figure(*key)
        if picture is None:
            counted["characters without a walking sheet"] += 1
            continue
        name = re.sub(r"[^a-z0-9]+", "-", english.get(r["id"], "").lower()).strip("-") or f"unnamed-{key[0]}-{key[1]}"
        if name in taken:
            name = f"{name}-{key[0]}-{key[1]}"
        taken.add(name)
        picture.save(out / "figures" / f"{name}.png")
        figures[key] = len(figure_rows)
        figure_rows.append({"name": name, "walk": walk["walk"], "ticks": walk["ticks"]})
        for number, job in enumerate(jobs):                                 # a member in a job; the figure of the picture is the job's, its colours are the member's
            called = re.sub(r"[^a-z0-9]+", "-", job["name"].lower()).strip("-")
            dressed = game.in_job(picture, job["model"], r["id"], job["model_kind"]) if job["model"] and r["id"] < MEMBERS else None
            if dressed is not None:
                dressed.save(out / "figures" / f"{name}-{called}.png")
                counted["members in a job"] += 1
                outfits.append({"character": r["id"], "job": number, "figure": f"{name}-{called}"})
    made["figures"] = {"table": "figures", "source": {**EDITION, "from": "the characters' own sheets fldchrN_V as they are; walk: field_anm.dat, entry 1"},
                       "columns": {"name": "text", "walk": "list:u8", "ticks": "u8"}, "rows": figure_rows}
    own = len(figure_rows)
    for row in outfits:                                                     # their rows come after the characters' own
        figure_rows.append({"name": row["figure"], "walk": walk["walk"], "ticks": walk["ticks"]})
        row["figure"] = len(figure_rows) - 1
    made["outfits"] = {"table": "outfits", "source": {**EDITION, "from": "who looks how in which job: the sheet of the job's record (model, model_kind) in the member's colours; without a row a member keeps their own"},
                       "columns": {"character": "ref:characters", "job": "ref:jobs", "figure": "ref:figures"}, "rows": outfits}
    made["characters"] = game.characters(figures)
    made["parties"] = game.parties()
    party = made["parties"]["rows"][0]["members"]
    for name in RECORDS:
        made[name] = game.records(name)
    # Item 0 is "nothing" and is written "-" in the game's own lists: no item, so it has no name here and no bag holds it.
    if made["items"]["rows"] and made["items"]["rows"][0]["name"] == "-":
        made["items"]["rows"][0].update(name="", name_ja="")
    # What its makers left behind and the game never gives: the names say so (for debugging, a reserved place, a spare one).
    for r in made["items"]["rows"]:
        r["unused"] = int(any(word in r["name_ja"] for word in LEFT_BEHIND))
    made["items"]["columns"]["unused"] = "u8"
    # --- the hand of the menu, the game's own in every look
    sheet = game.picture("sysimg0_0")
    if sheet is not None and sheet.width >= HAND[0] + HAND[2] and sheet.height >= HAND[1] + HAND[3]:
        (out / "icons").mkdir(parents=True, exist_ok=True)
        sheet.crop((HAND[0], HAND[1], HAND[0] + HAND[2], HAND[1] + HAND[3])).save(out / "icons" / "hand.png")
        counted["the hand"] = 1
    # the bag (provider items): every number of the table items has a place. What a new game puts into it is not read here yet.
    made["bag"] = {"table": "bag", "source": {**EDITION, "from": "the bag holds the numbers of the table items; 99 of one, from play (the routine is not read here)"},
                   "columns": {"table": "text", "first": "u16", "many": "u16", "most": "u8"},
                   "rows": [{"table": "items", "first": 0, "many": len(made["items"]["rows"]), "most": 99}]}
    made["starting_bag"] = {"table": "starting_bag", "source": {**EDITION, "from": "not read yet: a new game's bag is left empty"},
                            "columns": {"slot": "u16", "number": "u16", "count": "u8"}, "rows": []}
    for name, table in made.items():
        (out / "tables" / f"{name}.json").write_text(json.dumps(table, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    counted["tables"], counted["rows"], counted["figures"] = len(made), sum(len(t["rows"]) for t in made.values()), own
    who = made["characters"]["rows"]
    for row in party:
        if row >= len(who) or who[row]["figure"] is None:
            raise ValueError(f"character {row}, with whom the module begins, has no walking sheet")
    manifest = {"format": "module/1", "id": MODULE["id"], "title": MODULE["title"], "author": "", "version": MODULE["version"], "saves": MODULE["saves"],
                "local": True, "sources": [dict(EDITION)], "ruleset": MODULE["ruleset"], "cheats": MODULE["cheats"],
                "tables": {name: f"tables/{name}.json" for name in made}, "start": {"party": party, "map": names[start_key]}}
    (out / "module.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "README.txt").write_text("Final Fantasy Dimensions as a game module of FFSeraph, built from your own copy of the Android game.\n"
                                    "It is your game: keep it on your machine and give it to nobody.\n", encoding="utf-8", newline="\n")
    done = subprocess.run([sys.executable, "-B", str(CHECKER), str(out), "--pack-maps", "--pack", str(out / "tables.ffmd"), "--card", str(out / "ffseraph-game.txt")],
                          capture_output=True, text=True)
    log((done.stdout + done.stderr).strip())
    if done.returncode:
        raise RuntimeError("the checker refuses the module")
    return dict(counted)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--plan", action="store_true", help="print what the tool makes; needs no game file")
    p.add_argument("--android", type=Path, help="your Android game: main.obb or a folder of its files (raw_obb, proper_obb)")
    p.add_argument("--out", type=Path, help="the folder to write the module into, outside every repository (modules/ffd beside FFSeraph)")
    p.add_argument("--maps", default="start", help="start (the map the module begins on; the default), all, or names of maps with commas between")
    a = p.parse_args(argv)
    if a.plan:
        print(plan())
        return 0
    if not a.android or not a.out:
        p.error("--android and --out are needed (or --plan)")
    counted = build(open_source(a.android), a.out, a.maps)
    for what, n in sorted(counted.items()):
        print(f"  {what}: {n}")
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
