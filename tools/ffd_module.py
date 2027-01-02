#!/usr/bin/env python3
"""Final Fantasy Dimensions as a game module (``module/1``) for FFSeraph's second core, built from your own files.

    python tools/ffd_module.py --plan
    python tools/ffd_module.py --android PATH --out FOLDER/modules/ffd [--maps start | all | NAME,NAME ...] [--no-music]

PATH is your Android game: ``main.obb``, or a folder with its files (``Android/raw_obb`` or ``proper_obb``). The module is written
under names of its own, never under the names of the game's files:

    FOLDER/module.json  ffseraph-game.txt  tables.ffmd  README.txt
    FOLDER/tables/NAME.json                 the game's records, a field a column
    FOLDER/maps/NAME.json  NAME.map         FOLDER/tilesets/sheet-N-V.png
    FOLDER/figures/NAME.png                 FOLDER/icons/hand.png
    FOLDER/backdrops/NAME.png               FOLDER/music/NAME.ogg

**Combat.** When bsc.dat is present, monster_scripts and formation_scripts carry the supported
bank-0 decisions. Missing rows identify unsupported scripts. The source files stay local.

**Tables.** The twelve record tables of ``boot_data.dat`` under the names and with the columns of FFSentinel's schema
(``schemas/ffd_android_boot_data.json``: every byte of a record is a field): scenarios, magic, abilities, commands, items, jobs, fusions,
levels, monsters, magic_links, weapon_motions, motions. Magic, abilities, commands, items and jobs have a column ``help``, the game's own
description, which the menu shows. ``characters`` is ``chara_set.dat`` (what each of the 21 begins a new game with,
``GameClass::ReadStartData``); ``figures``, ``outfits`` (who looks how in which job) and ``maps`` say what this tool wrote; ``bag`` and ``starting_bag`` are what the provider
``items`` reads (a new game's bag is not read yet and left empty).

**Maps** are the game's own (``FieldClass::LoadMapInfo``, ``ffd.field.map_header``): the layers with tiles in their order, those up to the
map's overhead threshold under the figures. A tile word of the game (sheet slot * 256 + chip, 0 nothing) is a tile of the format as it is.
**Walls** are worked out square by square by the game's own rule (``CheckMovePass``; ``ffd.field.chips``): the square's flags are its plane's
where the layer has one, else its chip's; ``+`` open whatever the sides say (flag 2), ``#`` blocked (flag 1), else the chip's four pass bits:
``.`` all open, a hex digit the sides that are (1 up, 2 down, 4 left, 8 right). Where one can come to stand on more layers than one (a way arrives
there, or a square lifts to it) each is a level of the map with walls of its own. Layers that wrap make a map one walks round; the picture behind
it, tiles that move, layers with a pace of their own and who stands before which layer are written as the game has them. What the format cannot
say yet is counted and reported, never guessed: squares that hurt or hide or let one wade, a sky in the distance.

**What stands there** (``tools/ffd_module_events.py``): the tables ``exits``, ``people``, ``talk`` and ``chests`` in the columns every module shares, from
the maps' own events as a new game of their chapter finds them. **Songs**: the game's own Ogg files and their chiptune versions with the samples
that come round (``songs``); the column ``song`` of ``maps`` names them.

**Figures.** A party member's field sheet holds 48 x 48 cells; ``field_anm.dat`` (entry 1) says which cells a walk shows and for how long.
The module's sheets are the game's own, which every other module follows; people have theirs as well, and things the pictures of their
animation. A member in a job has one more: the walk is their own, the battle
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
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.path.append(str(ROOT / "ffd" / "titles" / "ffsentinel" / "tools"))

import ffd_module_events as E                                   # noqa: E402
import ffd_module_story as S                                    # noqa: E402
import ffd_module_combat as combat                              # noqa: E402

JINGLES = 200          # of the table `songs`: this and more are the jingles of bank 1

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
UNSAID = {0x10: "hurts", 0x40: "hides",
          0x100: "wades", 0x400: "water"}
AROUND = ("", "x", "y", "xy")                                  # how a map or a layer goes round, as the format writes it
CHESTS = "sheet-chests"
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
        self.source, self.backdrops = source, {}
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
        elif found is None and name.endswith((".msd", ".bin")):
            found = self.source.get(name[:-4] + ".dat")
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
    def shops(self) -> dict:
        from ffd.events.android import parse_android_event_pack
        records, words = self.names.map_records, self.names.messages
        scripts = ((group, number, code) for (group, number), chunk in sorted(records.items()) if group != 1 for e in parse_android_event_pack(chunk)["events"] for code in e["scripts"])
        return S.shops(scripts, lambda group, title: " ".join(words(group)[title][2].split()) if 0 <= title < len(words(group)) else "",
                       lambda group, number: getattr(self.names.maps.get((group, number)), "name", "") or "", EDITION)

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

    def walkers(self, out, counted) -> tuple:
        """(rows of the table figures, {(sheet, variant): row}, rows of outfits): the characters' own sheets, then each of the eight in each job; the pictures are written."""
        from ffd.characters.parser import parse_chara_set_android
        from ffd.constants import CHARA_TABLE
        walk, figures, rows, outfits = self.walk(), {}, [], []
        english, taken = {number: name for number, _ja, name, *_ in CHARA_TABLE}, set()
        jobs = self.records("jobs")["rows"]
        if [self.fights(0)[k][:2] for k in FIGHTS] != [(1 + 50 * c, 1 + 50 * r) for r, c in CELLS]:
            raise ValueError("btlanm_sp.dat does not show the cells of a member's sheet the format names")
        if {f: [c[:2] for c in cells] for f, cells in walk["cells"].items()} != {f: [(1 + 50 * c, 1 + 50 * r) for c in range(3)] for f, r in (("up", 1), ("down", 0), ("left", 2))} or walk["foot"] != (24, 48):
            raise ValueError("field_anm.dat does not walk by the cells the format names")
        for r in parse_chara_set_android(self.need("chara_set.dat")):
            key = (r["f186"], r["f187"])
            if key in figures:
                continue
            picture = self.figure(*key)
            if picture is None:
                counted["characters without a walking sheet"] += 1
                continue
            name = re.sub(r"[^a-z0-9]+", "-", english.get(r["id"], "").lower()).strip("-") or f"unnamed-{key[0]}-{key[1]}"
            if name in taken:
                name = f"{name}-{key[0]}-{key[1]}"
            taken.add(name)
            picture.save(out / "figures" / f"{name}.png")
            figures[key] = len(rows)
            rows.append({"name": name, "walk": walk["walk"], "ticks": walk["ticks"]})
            for number, job in enumerate(jobs):                             # a member in a job; the figure of the picture is the job's, its colours are the member's
                called = re.sub(r"[^a-z0-9]+", "-", job["name"].lower()).strip("-")
                dressed = self.in_job(picture, job["model"], r["id"], job["model_kind"]) if job["model"] and r["id"] < MEMBERS else None
                if dressed is not None:
                    dressed.save(out / "figures" / f"{name}-{called}.png")
                    counted["members in a job"] += 1
                    outfits.append({"character": r["id"], "job": number, "figure": f"{name}-{called}"})
        for row in outfits:                                                 # their rows come after the characters' own
            rows.append({"name": row["figure"], "walk": walk["walk"], "ticks": walk["ticks"]})
            row["figure"] = len(rows) - 1
        return rows, figures, outfits

    # ------------------------------------------------------------------ what stands on the maps, what is heard there
    @staticmethod
    def events_tables(people, talk, chests, exits) -> dict:
        import module_people as P
        events = "the events of the maps (mpk*.dat) as a new game of their chapter finds them (tools/ffd_module_events.py), in the columns every module shares"
        own = {"event": "u16"}
        return {
            "people": {"table": "people", "source": {**EDITION, "from": events + "; then the game's own: event, layer, sheet_number and variant (fldchrS_V), record, group and animation (field_anm.dat), start (1: when spoken "
                                                                        "to), blocks, movement; inn: what a night costs with whoever offers one"},
                       "columns": {**P.PEOPLE_COLUMNS, **own, "layer": "u8", "sheet_number": "u16", "variant": "u8", "record": "u8", "group": "u8", "animation": "u8", "start": "u8", "blocks": "u8",
                                   "movement": "u8", "inn": "u16"}, "rows": people},
            "talk": {"table": "talk", "source": {**EDITION, "from": "msg*.msd and system_message in English: what people and places say in a new game, up to the first command that begins a scene"},
                     "columns": P.TALK_COLUMNS, "rows": talk},
            "chests": {"table": "chests", "source": {**EDITION, "from": "events that call the common event 0x103; mark: their flag of bank 3 (512 for each block of chapters); closed, opened: the picture of the event and the "
                                                                        "one it leaves behind (0: none); battle: the formation that jumps out, or -1; locked: it opens only for a Thief in the party, or on another day of the story"},
                       "columns": {**{k: v for k, v in P.CHEST_COLUMNS.items() if k != "stone"}, **own, "battle": "i32", "locked": "u8"}, "rows": chests},
            "exits": {"table": "exits", "source": {**EDITION, "from": "events that call the common event 0x104: to_map is a row of maps (-1: none is there), to_number the map's number; start: how the event begins (1 asked for, 6 "
                                                                      "stepped on, 7 stood on, 8 asked for on it); sound; dark: the picture goes dark; scene: 0 it leads there at once, 1 only once a scene or a condition of "
                                                                      "the story is past, 2 a scene goes there (never there)"},
                      "columns": {"map": "ref:maps", "event": "u16", "x": "i16", "y": "i16", "wide": "u16", "high": "u16", "layer": "u8", "start": "u8", "to_number": "u32", "to_map": "i32", "to_layer": "u8", "to_x": "i16",
                                  "to_y": "i16", "way": "u8", "facing_to": "u8", "sound": "i16", "dark": "u8", "scene": "u8", "level": "i8", "to_level": "u8", "there": "u8", "asked": "u8"}, "rows": exits}}

    def songs(self, out, counted) -> dict:
        """The table songs; the files go into music/ unless ``out`` is None. A song's file is an Ogg behind a head of 16 bytes ("mtxs", its length, the
        first and the last sample of what comes round); files that were taken out of the archive without that head come round as a whole."""
        import module_songs
        repeats, rows, taken = self.names.loops(0), [], set()
        for number in range(1, 100):
            row = {}
            for bank, own in (("snd0", ("file", "loop_first", "loop_last")), ("sndc0", ("file_old", "old_first", "old_last"))):
                raw = next((b for b in (self.source.get(f"{bank}_{number}{end}") for end in (".dat", ".ogg")) if b is not None), None)
                if raw is None:
                    continue
                first, last = struct.unpack_from("<2I", raw, 8) if raw[:4] == b"mtxs" else (-1, -1)
                ogg = raw[16:] if raw[:4] == b"mtxs" else raw
                if ogg[:4] != b"OggS":
                    counted["songs that are no Ogg"] += 1
                    continue
                name = slug(self.names.sound(0, number), number, taken) + ("-chiptune" if bank == "sndc0" else "")
                frames = module_songs.ogg_head(ogg)[2]
                if first == -1:
                    counted["songs without their loop: they come round as a whole"] += 1
                last = min(last, frames - 1)                     # some name an end behind the last sample
                if number not in repeats:
                    first = last = -1
                if out is not None:
                    (out / "music").mkdir(exist_ok=True)
                    (out / "music" / f"{name}.ogg").write_bytes(ogg)
                    counted["songs written"] += 1
                row.update(zip(own, (name + ".ogg" if out is not None else "", first, last)))
            if row:
                rows.append({"name": self.names.sound(0, number), "file": "", "file_old": "", "loop_first": -1, "loop_last": -1, "old_first": -1, "old_last": -1, **row, "number": number, "repeats": int(number in repeats)})
        for number in range(1, 32):                              # the jingles of the story: bank 1, played once
            ogg = self.source.get(f"snd1_{number}.ogg")
            if ogg is None or ogg[:4] != b"OggS":
                continue
            name = slug(self.names.sound(1, number), JINGLES + number, taken)
            if out is not None:
                (out / "music").mkdir(exist_ok=True)
                (out / "music" / f"{name}.ogg").write_bytes(ogg)
                counted["songs written"] += 1
            rows.append({"name": self.names.sound(1, number), "file": name + ".ogg" if out is not None else "", "file_old": "", "loop_first": -1, "loop_last": -1, "old_first": -1, "old_last": -1,
                         "number": JINGLES + number, "repeats": 0})
        return {"table": "songs", "source": {**EDITION, "from": "snd0_N: an Ogg behind a head with the first and the last sample of what comes round; file_old: sndc0_N, the same songs as chiptunes; repeats: bgm_loop.dat; "
                                                                "name: the developers' list (dbgmes.dat) in English; a number over 200: a jingle, snd1_N, for the story alone"},
                "columns": {"number": "u8", "name": "text", "file": "text", "loop_first": "i32", "loop_last": "i32", "repeats": "u8", "file_old": "text", "old_first": "i32", "old_last": "i32"}, "rows": rows}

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

    def map_written(self, name, land, chests=()):
        """(a map as the format writes it, {sheet name: (mc, variant)}, what was counted), or (None, None, why) where the format cannot hold it.
        ``chests``: the rows of the table that lie on it and are seen closed; their pictures become tiles of one sheet more."""
        world, words, bytes_ = land.world, land.info["words"], land.info["bytes"]
        wide, high, walked = world.w, world.h, land.walked
        if not (1 <= wide <= 1024 and 1 <= high <= 1024):
            return None, None, "no squares"
        if not land.drawn(walked):
            return None, None, "the layer it begins on has no tiles"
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
        counted, layers, drawn = Counter(), [], []
        tile_of = lambda word: place[word >> 8] * 256 + (word & 255) if word >> 8 in place else 0       # noqa: E731
        for number, layer in enumerate(world.layers):
            if not layer.tiles:
                continue
            counted["tiles of a sheet that is not there"] += sum(n for word, n in Counter(layer.tile).items() if word and word >> 8 not in place)
            known = {word: tile_of(word) for word in set(layer.tile)}
            tiles = [[known[word] for word in layer.tile[y * wide:(y + 1) * wide]] for y in range(high)]
            one = {"under": number <= land.over, "tiles": tiles}
            around, pace = AROUND[bool(layer.wrap_x) + 2 * bool(layer.wrap_y)], [land.info["layers"][number]["w8"], land.info["layers"][number]["wc"]]
            if around:
                one["round"] = around
            if pace != [16, 16]:
                one["pace"] = pace
                counted["layers with a pace of their own"] += 1
            layers.append(one)
            drawn.append(number)
        if not layers[0]["under"]:
            layers[0]["under"] = True
            counted["no layer under the figures: the first taken"] += 1
        # --- the levels one stands on: walls, who lies before the layers over the figures, where one comes to another level
        levels = [n for n in land.levels if n in land.walls]
        fronts = self.fronts(land, levels, layers, drawn, counted)
        written = []
        for n in levels:
            flags, signs = land.of(n)
            for sign, many in Counter(signs).items():
                counted["blocked" if sign == "#" else "open whatever the sides say" if sign == "+" else "free" if sign == "." else "some sides open"] += many
            for f, many in Counter(flags).items():
                for bit, what in UNSAID.items():
                    if f & bit:
                        counted["not said: " + what] += many
            level = {"walls": land.walls[n]}
            around = AROUND[bool(world.layers[n].wrap_x) + 2 * bool(world.layers[n].wrap_y)]
            if around != AROUND[bool(world.layers[walked].wrap_x) + 2 * bool(world.layers[walked].wrap_y)]:
                level["round"] = around
                counted["levels that go round otherwise than their map"] += 1
            if any(c != "." for row in fronts[n] for c in row):
                level["front"] = fronts[n]
            if len(levels) > 1:
                rows = []
                for y in range(high):
                    to = [land.lift(n, x, y) for x in range(wide)]
                    rows.append("".join("." if t is None or t not in levels else str(levels.index(t)) for t in to))
                counted["squares that lead to another level"] += sum(c != "." for row in rows for c in row)
                if any(c != "." for row in rows for c in row):
                    level["lifts"] = rows
            written.append(level)
        counted["maps with more than one level"] += len(levels) > 1
        walls = written[0]["walls"]
        x, y = words[0xDC4C], words[0xDC50]
        if not (0 <= x < wide and 0 <= y < high and walls[y][x] != "#"):
            free = [(abs(q - x) + abs(r - y), r, q) for r in range(high) for q in range(wide) if walls[r][q] != "#"]
            if not free:
                walls = written[0]["walls"] = ["." * wide for _ in range(high)]     # nobody walks there: the map is shown by a scene
                free = [(0, min(max(y, 0), high - 1), min(max(x, 0), wide - 1))]
                counted["maps where nobody can stand: open"] += 1
            _far, y, x = min(free)
            counted["start moved to the nearest free square"] += 1
        if chests:
            for c in chests:
                c["closed"] += 256 * len(names)
                c["opened"] += 256 * len(names) if c["opened"] else 0
            names.append(CHESTS)
        around = AROUND[bool(world.layers[walked].wrap_x) + 2 * bool(world.layers[walked].wrap_y)]
        beyond = tile_of(words[0xDC20])
        # --- tiles that move (GetCurrentChipAnime): the records of the tiles this map shows
        constant, moving = self.need("field_constant.dat"), {}
        for word in {word for layer in world.layers if layer.tiles for word in layer.tile} | {words[0xDC20]}:
            record = world.rec(word) if word and word >> 8 in place else None
            if record and record[3] and record[4] < 2 and record[5] > 1 and (word & 255) + record[5] <= 256:
                moving[tile_of(word)] = [tile_of(word), record[5], constant[0x91 + record[6]], record[4]]
        counted["maps with tiles that move"] += bool(moving)
        behind, colour = {}, words.get(0xDC24, 0)
        red, green, blue = ((colour >> shift & 255) * (colour & 255) // 255 for shift in (24, 16, 8))
        if red or green or blue:
            behind["colour"] = [red, green, blue]
        if words.get(0xDB4C) is not None and bytes_.get(0xDB48):
            behind.update(self.behind(words[0xDB4C], words[0xDB50], [words[0xDB54], words[0xDB58]]))
            counted["maps with a picture behind them"] += 1
        elif bytes_.get(0xDAF8):
            counted["not said: a sky in the distance"] += 1
        out = {"map": name, "size": [wide, high], "dots": 32, "sheets": names, **({"round": around} if around else {}), **({} if bytes_.get(0xDC30) else {"view": "free"}),
               **({"beyond": beyond} if beyond else {}), **({"behind": behind} if behind else {}),
               **({"moving": [moving[tile] for tile in sorted(moving)]} if moving else {}), "layers": layers, **written[0], **({"levels": written[1:]} if len(written) > 1 else {}),
               "start": {"x": x, "y": y, "facing": FACINGS[words[0xDC54] & 3]}}
        counted["maps one walks round"] += bool(around)
        return out, files, counted

    def behind(self, entry, variant, drift) -> dict:
        """What a map says of the picture behind it (``LoadBGLayerAnime``): the pictures of a record of feanm.dat over feimgN_VARIANT, laid out as the game lays them.
        The pictures themselves wait in ``backdrops``."""
        import ff5_android_people as V
        import ff5_anm
        name = f"behind-{entry}-{variant}"
        if name not in self.backdrops:
            record = ff5_anm.load(self.need("feanm.dat"), "field_anm.dat")["entries"][entry][0][0]
            sheets = [self.picture(f"feimg{image[1]}_{variant}").convert("RGBA") for image in record["images"]]
            many, first, _loops, _last = record["animations"][0]
            keys = record["keys"][first:first + many]
            laid = [[V.turned((sheets[record["sprites"][p[0]][0]].tobytes(), *sheets[record["sprites"][p[0]][0]].size), record["sprites"][p[0]][1:], p[1], p[2], p[5], tuple(p[6:10]), p[10] % 360)
                     for p in record["parts"][at:at + parts]] for _long, parts, at in keys]
            wide, high = max(p[0] + p[2] for one in laid for p in one), max(p[1] + p[3] for one in laid for p in one)
            if any(p[0] < 0 or p[1] < 0 for one in laid for p in one) or len({k[0] for k in keys}) != 1:
                raise ValueError(f"record {entry} of feanm.dat is not laid from its corner, or its pictures are not seen equally long")
            out = bytearray(4 * wide * high * many)
            for k, one in enumerate(laid):
                for x, y, w, h, rgba in one:
                    for j in range(h):
                        at = 4 * (((k * high) + y + j) * wide + x)
                        out[at:at + 4 * w] = V.over(bytes(out[at:at + 4 * w]), rgba[4 * w * j:4 * w * (j + 1)])
            self.backdrops[name] = wide, high * many, bytes(out), {"picture": name, **({"pictures": many, "ticks": keys[0][0]} if many > 1 else {})}
        return {**self.backdrops[name][3], **({"drift": drift} if drift != [0, 0] else {})}

    @staticmethod
    def fronts(land, levels, layers, drawn, counted) -> dict:
        """{level: rows of who lies in front there}; marks the layers no such figure reaches as ``top``. A figure on a square with the flag 0x80 is drawn
        after the overhead layer 1, one with 0x1000 after the layers 1 and 2 (``SortIndexOfChara``); the format has one kind of figure in front."""
        wide, high = land.world.w, land.world.h
        over = [k for k, n in enumerate(drawn) if not layers[k]["under"]]
        cover = lambda number, x, y: any(land.world.layers[number].tile[r * wide + x] & 255 for r in (y, y - 1) if r >= 0)     # noqa: E731
        votes, squares = Counter(), {}
        for n in levels:
            flags, signs = land.of(n)
            for at, f in enumerate(flags):
                if f & (E.OVER_1 | E.OVER_2) and signs[at] != "#":
                    x, y = at % wide, at // wide
                    hidden = tuple(k for k in over if drawn[k] > (2 if f & E.OVER_2 else 1) and cover(drawn[k], x, y))         # the layers that still lie over them
                    passed = tuple(k for k in over if drawn[k] <= (2 if f & E.OVER_2 else 1) and cover(drawn[k], x, y))
                    if passed:
                        squares[n, x, y] = passed, hidden
                        votes[min(hidden, default=None)] += 1 if hidden else 0
        # the layers from `first` on lie on top of everybody, the ones before let these figures be in front
        first = min((k for k in votes if k is not None and votes[k]), default=None)
        if first is not None and sum(any(k >= first for k in passed) for passed, _h in squares.values()) > sum(votes.values()):
            first = None
        if first is not None:
            for k in range(first, len(layers)):
                layers[k]["top"] = True
        rows = {n: [["."] * wide for _ in range(high)] for n in levels}
        for (n, x, y), (passed, hidden) in squares.items():
            if first is None and hidden or first is not None and any(k >= first for k in passed):
                counted["who stands there lies between two layers over the figures: not said"] += 1
                if first is None:
                    continue
            rows[n][y][x] = "3"
            counted["squares where one lies in front"] += 1
        return {n: ["".join(row) for row in rows[n]] for n in levels}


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
              "maps: the game's own layers and tiles; walls by the game's rule of passing, square by square, on every layer one can come to stand on",
              "exits, people, talk, chests: from the maps' own events, as a new game of their chapter finds them",
              "songs: the game's own files, and the same songs as chiptunes",
              "figures: the characters' own sheets as they are, and each of the eight in each job (NAME-JOB: the own walk, the job's battle); people and things",
              f"begins on map {MODULE['start']['map']} of group {MODULE['start']['group']} with the first of {len(PARTIES)} parties, as the story's scripts line it up",
              f"rules: party {rules['party']['active']} in {rules['party']['parties']} parties; " + ", ".join(
                  [rules["turns"], *rules["growth"], *rules["abilities"], *rules["resources"], rules["equipment"], rules["battle"], rules["monsters"]]),
              "menu: " + ", ".join(rules["menus"]) + "; look: " + rules["look"]]
    return "\n".join(lines)


def _json_map(m: dict) -> str:
    """A map as written: one row of tiles, or of signs, a line."""
    lined = lambda items: "[\n" + ",\n".join("  " + json.dumps(r) for r in items) + "]"       # noqa: E731
    part = lambda d: "{" + ", ".join(json.dumps(k) + ": " + (lined(v) if k in ("tiles", "walls", "front", "lifts") else json.dumps(v)) for k, v in d.items()) + "}"      # noqa: E731
    entries = []
    for k, v in m.items():
        text = "[\n " + ",\n ".join(map(part, v)) + "]" if k in ("layers", "levels") else lined(v) if k in ("walls", "front", "lifts") else json.dumps(v)
        entries.append(json.dumps(k) + ": " + text)
    return "{" + ",\n ".join(entries) + "}\n"


def write_rgba(path, wide, high, rgba):
    from PIL import Image
    Image.frombytes("RGBA", (wide, high), bytes(rgba)).save(path)


def build(source, out: Path, maps="start", log=print, music=True) -> dict:
    """Write the module into ``out`` (empty or new, named as the module) and have it checked and packed. Returns what was counted."""
    game, out = Game(source), Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty; a module is built into a folder of its own")
    if out.name != MODULE["id"]:
        raise ValueError(f"the folder must bear the module's id: {out.parent / MODULE['id']}")
    for part in ("maps", "tilesets", "figures", "tables"):
        (out / part).mkdir(parents=True, exist_ok=True)
    counted = Counter()
    # --- who walks: the characters' own sheets, and each of the eight in each job
    figure_rows, figures, outfits = game.walkers(out, counted)
    own = len(figure_rows) - len(outfits)
    # --- maps: every map gets a row; those asked for are written
    taken, rows, records = set(), [], game.names.map_records
    start_key = (MODULE["start"]["group"], MODULE["start"]["map"])
    names = {key: slug(info.name, key[0] * 100000 + key[1], taken) for key, info in sorted(game.names.maps.items()) if key[1] != E.COMMON}
    if start_key not in names:
        raise LookupError(f"the game has no map {start_key[1]} in group {start_key[0]}")
    wanted = {start_key} if maps == "start" else set(names) if maps == "all" else {k for k, n in names.items() if n in set(maps.split(","))} | {start_key}
    row_of = {key: i for i, key in enumerate(sorted(names))}
    parties = game.parties()
    story = E.Story(game, [who for who in parties["rows"][0]["members"] if who >= 0])
    lands = {}
    for key in sorted(wanted):
        land = E.Land(story, key, records[key])
        if land.world.w > 0 and land.world.h > 0:
            lands[key] = land
        else:
            counted["maps not written: no squares"] += 1
    # --- the ways, first where they lead: a map has as many levels as one comes to stand on
    exits, arrivals = [], {}
    for land in lands.values():
        land.reach(())
    for key, land in lands.items():
        found = E.ways_on(row_of[key], land, {number: row_of[key[0], number] for group, number in names if group == key[0]}, counted)
        exits += [(key, e) for e in found]
        for e in found:
            if e["there"]:
                arrivals.setdefault((key[0], e["to_number"] % 100000), set()).add(e["to_layer"])
    for key, land in lands.items():
        land.reach({n for n in arrivals.get(key, ()) if land.drawn(n)})
    for key, e in exits:
        level, to = lands[key].level(e["layer"]), lands.get((key[0], e["to_number"] % 100000))
        e["level"], e["there"] = level or 0, int(e["there"] and level is not None)
        e["to_level"] = (to.level(e["to_layer"]) or 0) if to else 0
        counted["ways that are there"] += e["there"]
    exits = [e for _key, e in exits]
    # --- who and what stands there
    dwellers, people, chests, on = E.Dwellers(game, story, figure_rows, figures), [], [], {}
    for key, land in lands.items():
        here, boxes = dwellers.rows_on(row_of[key], land)
        people += here
        chests += boxes
        on[key] = [c for c in boxes if c["closed"]]
    counted.update(dwellers.counted)
    counted.update({"messages " + what: n for what, n in story.said_not.items()})
    sheets = {}
    for key in sorted(names):
        info, name, file = game.names.maps[key], names[key], ""
        if key in lands:
            made, files, said = game.map_written(name, lands[key], on[key])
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
                file = name
        rows.append({"number": key[0] * 100000 + key[1], "group": key[0], "id": key[1], "name": info.name, "title": info.name, "map": file, "width": info.width,
                     "height": info.height, "song": info.bgm if info.bgm != 255 else -1, "battle_song": info.battle_bgm if info.battle_bgm != 255 else -1, "encounters": info.encounter_ratio,
                     "battle_background": info.battle_bg, "battle_background_variant": info.battle_bg_variant})
    for name, (wide, high, rgba, _said) in game.backdrops.items():
        (out / "backdrops").mkdir(exist_ok=True)
        write_rgba(out / "backdrops" / f"{name}.png", wide, high, rgba)
    if dwellers.chests:
        wide, high, rgba = dwellers.chest_sheet()
        write_rgba(out / "tilesets" / f"{CHESTS}.png", wide, high, rgba)
        counted["pictures of chests"] = len(dwellers.chests)
    for name, make in dwellers.make.items():
        import module_pictures
        rgba = make()
        if rgba is None:
            raise ValueError(f"the figure {name} has no picture")
        module_pictures.write(str(out / "figures" / f"{name}.png"), rgba)
    counted["figures of people and things"] = len(dwellers.make)
    for sheet, (mc, variant) in sorted(sheets.items()):
        picture = game.picture(f"mc{mc}_{variant}")
        if picture is None or picture.width != 512 or picture.height % 32:
            raise ValueError(f"mc{mc}_{variant} is not a sheet of 16 tiles a row")
        picture.save(out / "tilesets" / f"{sheet}.png")
    counted["tilesets"] = len(sheets)
    made = {"maps": {"table": "maps", "source": {**EDITION, "from": "the map packs mpk*.dat; number: group * 100000 + id; name, title: the place the game shows; song: 0 is silence, -1 says nothing; map: the file in maps/, empty where none was written"},
                     "columns": {"number": "u32", "group": "u8", "id": "u16", "name": "text", "title": "text", "map": "text", "width": "u16", "height": "u16", "song": "i16",
                                 "battle_song": "i16", "encounters": "u8", "battle_background": "u8", "battle_background_variant": "u8"}, "rows": rows}}
    made["figures"] = {"table": "figures", "source": {**EDITION, "from": "the characters' own sheets fldchrN_V as they are, and each of the eight in a job; then people (unnamed-SHEET-VARIANT: their own sheets) and "
                                                      "things (unnamed-SHEET-VARIANT-RECORD-ANIMATION: the pictures of an animation of field_anm.dat)"},
                       "columns": {"name": "text", "walk": "list:u8", "ticks": "u8"}, "rows": figure_rows}
    made["outfits"] = {"table": "outfits", "source": {**EDITION, "from": "who looks how in which job: the sheet of the job's record (model, model_kind) in the member's colours; without a row a member keeps their own"},
                       "columns": {"character": "ref:characters", "job": "ref:jobs", "figure": "ref:figures"}, "rows": outfits}
    made.update(game.events_tables(people, dwellers.talk.rows(), chests, exits))
    made["songs"] = game.songs(out if music else None, counted)
    made["story"], counted["files of the story"] = S.files(game, out, EDITION)
    made["shops"] = game.shops()
    counted["shops"] = len(made["shops"]["rows"])
    made["characters"] = game.characters(figures)
    made["parties"] = parties
    party = made["parties"]["rows"][0]["members"]
    for name in RECORDS:
        made[name] = game.records(name)
    if game.source.get("bsc.dat") is not None:
        bsc = combat.parse_bsc(game.need("bsc.dat"))
        for name, formation in (("monster_scripts", False), ("formation_scripts", True)):
            made[name] = combat.scripts(bsc, len(made["monsters"]["rows"]), EDITION, formation)
        counted["monster scripts"] = len(made["monster_scripts"]["rows"])
        counted["formation scripts"] = len(made["formation_scripts"]["rows"])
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
    p.add_argument("--no-music", action="store_true", help="leave the songs' files out: the maps are silent")
    p.add_argument("--maps", default="start", help="start (the map the module begins on; the default), all, or names of maps with commas between")
    a = p.parse_args(argv)
    if a.plan:
        print(plan())
        return 0
    if not a.android or not a.out:
        p.error("--android and --out are needed (or --plan)")
    counted = build(open_source(a.android), a.out, a.maps, music=not a.no_music)
    for what, n in sorted(counted.items()):
        print(f"  {what}: {n}")
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
