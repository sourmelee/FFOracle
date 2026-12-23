"""Final Fantasy V, Android: tables, text, maps, scripts, pictures and music from the loaded files.

Formats and evidence: FFSentinel ``docs/games/ff5-android-*.md``. Nothing here needs Tk.
"""
from __future__ import annotations

import struct
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple

from ...services.scripts import BscLine, EventPacket
from ...services.tables import Row, TableSpec
from ..ffsentinel import load_json
from ..ffsentinel.tools import ff5_bsc, ff5_form, ff5_maps, msd
from ..schema_tables import SchemaDataContext

EDITION = "ff5-android"
SCHEMA = "schemas/ff5_android_boot_data_ad.json"
WORLDS = ("World 1", "World 2", "World 3")
START = ("called", "talk", "bumped into", "touched", "automatic", "parallel", "on entering the area",
         "while in the area", "action in the area", "vehicle")           # record byte 10, ff5_maps.BOOT
SHOP_TYPES = {0: "items", 1: "magic"}
#: section of ``system_message.dat`` -> what it holds
TEXT_SECTIONS = {0: "System messages", 1: "Track titles (not read by the game)", 2: "Help", 3: "Battle messages",
            4: "Character names", 5: "Commands", 6: "Items", 7: "Jobs", 8: "Magic", 9: "Abilities", 10: "Map names",
            11: "Scenario names", 12: "Monsters", 15: "Music player titles", 16: "Speaker names",
            17: "Achievements", 19: "Help (Android TV)"}


@dataclass(frozen=True)
class MapRef:
    bank: int
    pack: int
    map: int
    offset: int
    size: int

    @property
    def key(self) -> Tuple[int, int]:
        return self.bank, self.map


@dataclass(frozen=True)
class ChipSet:
    water: Optional[int]                   # water sheet (mcw) its chips use, or None
    records: bytes                         # 23 bytes per chip


@dataclass
class GameMap:
    ref: MapRef
    info: dict
    encounters: dict
    events: list
    chunk: bytes = field(repr=False)


class Ff5Android:
    """Reads one loaded FF5 Android archive. Parsed parts are kept."""

    def __init__(self, files):
        self.files = files
        self._maps: Dict[Tuple[int, int], GameMap] = {}

    # ------------------------------------------------------------- text
    @cached_property
    def system(self) -> List[dict]:
        return msd.load(self.files["system_message.dat"])

    @cached_property
    def story(self) -> list:
        return msd.load(self.files["msg0.dat"])[0]["data"]

    def text(self, section: int, index: int, lang: str = "en", part: int = 0) -> str:
        """One string of a ``system_message.dat`` section, or an empty string."""
        rows = self.system[section]["data"] or []
        return rows[index][msd.LANGS.index(lang)][part] if 0 <= index < len(rows) else ""

    def story_text(self, index: int, lang: str = "en") -> str:
        return self.story[index][msd.LANGS.index(lang)][0] if 0 <= index < len(self.story) else ""

    def texts(self) -> dict:
        """Label -> function that returns the records: per language a list of texts."""
        out = {"Story text": lambda: self.story,
               "Story text (Android TV)": lambda: msd.load(self.files["msg_tv0.dat"])[0]["data"]}
        for number, label in TEXT_SECTIONS.items():
            out[label] = lambda n=number: self.system[n]["data"]
        return out

    @cached_property
    def tables(self) -> "Ff5DataContext":
        return Ff5DataContext(self)

    # ------------------------------------------------------------- maps
    @cached_property
    def map_refs(self) -> Dict[Tuple[int, int], MapRef]:
        out = {}
        for bank in range(3):
            for entries in ff5_maps.read_mpkh(self.files[f"mpkh{bank}.dat"])["packs"]:
                for e in entries:
                    if e["size"]:
                        ref = MapRef(bank, e["pack"], e["map"], e["offset"], e["size"])
                        out[ref.key] = ref
        return out

    def map(self, bank: int, number: int) -> GameMap:
        key = (bank, number)
        if key not in self._maps:
            ref = self.map_refs[key]
            pack = self.files[f"mpk{bank}_{ref.pack}.dat"]
            chunk = pack[ref.offset:ref.offset + ref.size]
            r = ff5_maps.read_chunk(chunk)
            if r["info_left"] or r["enc_left"] or r["events_left"] or not r["size_ok"]:
                raise ValueError(f"map {bank}/{number} was not read exactly")
            self._maps[key] = GameMap(ref, r["info"], r["enc"], r["events"], chunk)
        return self._maps[key]

    def map_name(self, bank: int, number: int, lang: str = "en") -> str:
        """The place name on one line (some names hold a line break)."""
        return " ".join(self.text(10, self.map(bank, number).info["place_name"], lang).split())

    @cached_property
    def chips(self) -> List[ChipSet]:
        """Chip attributes per chip sheet (``capk2.dat``)."""
        b = self.files["capk2.dat"]
        n = struct.unpack_from("<I", b)[0]
        starts = struct.unpack_from(f"<{n + 1}I", b, 4)
        return [ChipSet(b[a + 2] if b[a + 1] else None, b[a + 5:a + 5 + 23 * struct.unpack_from(">h", b, a + 3)[0]])
                for a in starts[:n]]

    # --------------------------------------------------------- formations
    @cached_property
    def formations(self) -> Dict[int, dict]:
        bank = ff5_form.read(self.files["form.bin"])["data"][0]
        return {i: bank["by_offset"][o] for i, o in enumerate(bank["table"]) if o}


class Ff5DataContext(SchemaDataContext):
    LABELS = {"passive_abilities": "Abilities", "command_abilities": "Commands", "level_table": "Levels",
              "damage_programs": "Damage programs", "mixing_a": "Mix (Chemist)", "mixing_b": "Combine (Cannoneer)",
              "gaia_terrain": "Gaia by terrain", "dark_arts_learning": "Dark Arts learning",
              "field_chara_anime_types": "Field animation types", "monster_book_a": "Monster book pages",
              "monster_book_b": "Monster book forms", "treasure_boxes": "Treasure box flags"}
    COLUMNS = {
        "magic": ["category", "level", "mp_cost", "price", "power", "hit", "element", "status"],
        "items": ["kind", "price", "attack", "defence", "magic_defence", "evasion", "element", "status_immunity"],
        "monsters": ["level", "hp", "exp", "gil", "attack", "defence", "weak", "steal", "drop"],
        "jobs": ["strength", "agility", "vitality", "magic", "innate", "master_level", "abp"],
        "passive_abilities": ["command", "group_level", "hp_bonus", "mp_bonus", "param_index", "param_value"],
        "command_abilities": ["menu_type", "wait", "target", "action_script", "magic"],
        "encounter_groups": ["pairs"],
    }
    ENGINE_NOTE = ("in-memory record of libff5lib.so, from the schema's loader offsets; "
                   "body = bytes that feed it")

    def __init__(self, game: Ff5Android):
        super().__init__(game.files, load_json(SCHEMA), game.files.get("system_message.dat"))
        self.game = game
        self.specs = {**self.specs, **{s.key: s for s in (
            TableSpec("formations", "Formations (form.bin)", ["enemies", "abp", "escape", "layout", "flags"]),
            TableSpec("shops", "Shops (event op 0x4f)", ["kind", "title", "count", "sites"],
                      note="reads every map; the first load takes a few seconds"),
        )}}

    def _finish(self, key, rows):
        if key == "encounter_groups":
            for row in rows:
                row.links = [(f"weight {w}", "formations", i) for i, w in row.fields["pairs"] if i > 0]
                row.name = " / ".join(dict.fromkeys(filter(None, (
                    f.name if (f := self.row("formations", i)) else "" for _l, _t, i in row.links))))
            return
        if key == "sound_player":
            for row in rows:
                row.name = self.game.text(15, row.fields["title"])
            return
        super()._finish(key, rows)

    def _rows_formations(self) -> List[Row]:
        monsters, rows = self.rows("monsters"), []
        for i, r in self.game.formations.items():
            ids = [m["monster"] for m in r["monsters"]]
            names = [monsters[n].name if 0 <= n < len(monsters) else f"monster {n}" for n in ids]
            counted = ", ".join(n if names.count(n) == 1 else f"{n} x{names.count(n)}" for n in dict.fromkeys(names))
            rows.append(Row(i, counted, fields={
                "enemies": ids, "abp": r["v_a82c"], "escape": r["v_a830"], "layout": r["layout"],
                "event_script": r["v_b680"], "flags": r["flags"],
                "positions": [(m["x"], m["y"]) for m in r["monsters"]],
                "enemy_flags": [m["flags"] for m in r["monsters"]]},
                links=[(f"enemy {k}", "monsters", n) for k, n in enumerate(ids) if n > 0]))
        return rows

    def _rows_shops(self) -> List[Row]:
        shops = {}
        for (bank, number) in self.game.map_refs:
            for ev in self.game.map(bank, number).events:
                for c in ev["commands"]:
                    if c[0] == 0x4F:
                        shops.setdefault(bytes(c), []).append((bank, number, ev["id"]))
        rows = []
        for i, (command, sites) in enumerate(shops.items()):
            _name, args = self.game_command(command)
            kind = SHOP_TYPES.get(args["type"], str(args["type"]))
            table = "magic" if kind == "magic" else "items"
            where = self.game.map_name(*sites[0][:2])
            rows.append(Row(i, f"{kind} shop, {where}" if where else f"{kind} shop", body=command, fields={
                "kind": kind, "title": args["title"], "count": args["count"], "ids": args["items"],
                "sites": " ".join(f"{b}/{m}/e{e}" for b, m, e in sites)},
                links=[("sells", table, n) for n in args["items"] if n > 0]))
        return rows

    @staticmethod
    def game_command(command: bytes):
        return ff5_maps.decode_command(command, opcodes())

    def meaning(self, key, name):
        return {("formations", "abp"): "ABP of the battle | HIGH | BattleScaduleWin 96951",
                ("formations", "escape"): "escape succeeds when CalcBtlRand(100) <= this | HIGH | CheckEscape",
                ("formations", "event_script"): "battle event script in bank 0, 0 = none | HIGH | InitBtl 91073",
                ("formations", "layout"): "enemy layout kind | HIGH for where | SetBtlEnemyParam",
                }.get((key, name)) or super().meaning(key, name)


_OPCODES: Optional[dict] = None


def opcodes() -> dict:
    """FF5 event opcodes by number."""
    global _OPCODES
    if _OPCODES is None:
        _OPCODES = {x["op"]: x for x in load_json("data/ff5_event_opcodes.json")}
    return _OPCODES


def game_of(data) -> Optional[Ff5Android]:
    """The FF5 Android game loaded in an ``FFData``, shared by every view, or ``None``."""
    files = data.titles.get(EDITION)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = Ff5Android(files)
    return files.game


# ------------------------------------------------------------------ scripts
class Ff5EventService:
    """Field events for Script Tools (the interface of ``services.scripts.EventService``)."""
    #: (opcode, operand) -> table its value indexes
    LINKS = {(0x08, "item"): "items", (0x09, "item"): "items", (0x0D, "ability"): "passive_abilities",
             (0x0E, "magic"): "magic", (0x50, "formation"): "formations", (0x6D, "job"): "jobs"}
    USAGE = ("items", "magic", "passive_abilities", "jobs", "formations", "op")

    def __init__(self, game: Ff5Android):
        self.game, self._index = game, None

    def maps(self):
        return sorted((r.bank, r.pack, r.map) for r in self.game.map_refs.values())

    @staticmethod
    def group_label(bank):
        return WORLDS[bank]

    def map_label(self, bank, pack, number):
        name = self.game.map_name(bank, number)
        return f"map {number}" + (f"  {name}" if name else "")

    def events(self, bank, number):
        out = []
        for ev in self.game.map(bank, number).events:
            rec = ev["record"]
            out.append({"event_id": ev["id"], "type": rec[9], "boot": rec[10], "chara_img": int.from_bytes(rec[0x2D:0x2F], "big"),
                        "chara_var": rec[0x2F], "scripts": ev["commands"],
                        "summary": self.summary(rec, len(ev["commands"]))})
        return {"events": out}

    def summary(self, rec, count) -> str:
        text = f"{START[rec[10]] if rec[10] < len(START) else rec[10]}, at {rec[2]},{rec[3]}"
        if rec[9]:
            text += f", character {int.from_bytes(rec[0x2D:0x2F], 'big')}/{rec[0x2F]}"
        needs = [self.condition(c) for c in ff5_maps.appear(rec)]
        return text + (f", if {' and '.join(needs)}" if needs else "") + f", {count} commands"

    def condition(self, c) -> str:
        if "flag_bank" in c:
            return f"flag {c['flag_bank']}:{c['index']} {'on' if c['set'] else 'off'}"
        if "variable_bank" in c:
            return f"variable {c['variable_bank']}:{c['index']} (comparison {c['compare']}) {c['value']}"
        return ", ".join(f"{k} {v}" for k, v in c.items())

    def packets(self, script):
        out = []
        for i, raw in enumerate(script):
            name, args = ff5_maps.decode_command(raw, opcodes())
            text = f"{name}  " + "  ".join(f"{k}={v}" for k, v in args.items())
            if raw[0] == 0x00 or (raw[0] == 0x3B and args["text"] >= 0):
                said = self.game.story_text(args["text"]).replace("\r", "").replace("\n", " / ")
                text = f'{name} {args["text"]}  "{said}"'
            elif raw[0] == 0x02:
                text += f'  "{self.game.text(10, args["place_name"])}"'
            out.append(EventPacket(i, raw[0], raw, text, self.links(raw, args)))
        return out

    def links(self, raw, args=None):
        op, out = raw[0], []
        if args is None:
            args = ff5_maps.decode_command(raw, opcodes())[1]
        if op == 0x4F:
            table = "magic" if SHOP_TYPES.get(args["type"]) == "magic" else "items"
            return [(f"sells {self._name(table, i)}", table, i) for i in args["items"] if i > 0]
        # a mask bit makes an operand name a variable instead of a record
        if args.get("mask") or (op == 0x50 and args["i1"]):
            return out
        for (code, operand), table in self.LINKS.items():
            if code == op and args[operand] > 0:
                out.append((f"{operand} {self._name(table, args[operand])}", table, args[operand]))
        return out

    def _name(self, table, i):
        row = self.game.tables.row(table, i)
        return f"{i} {row.name}" if row else str(i)

    def usage_index(self):
        if self._index is None:
            index = defaultdict(list)
            for key in self.game.map_refs:
                for ei, ev in enumerate(self.game.map(*key).events):
                    for si, raw in enumerate(ev["commands"]):
                        index[("op", raw[0])].append((*key, ei, si))
                        if raw[0] == 0x4F or any(code == raw[0] for code, _ in self.LINKS):
                            for _label, table, i in self.links(raw):
                                index[(table, i)].append((*key, ei, si))
            self._index = dict(index)
        return self._index


class Ff5BscService:
    """Battle scripts for Script Tools: listings only, no reference interpreter for FF5 yet."""

    def __init__(self, game: Ff5Android):
        self.game = game
        self.banks = ff5_bsc.read(game.files["bsc.dat"])["banks"]
        self._by_start = [{r["start"]: r for r in b["records"]} for b in self.banks]

    def _record(self, bank, slot):
        """(record, is the slot itself empty)."""
        b = self.banks[bank]
        origin = b["records"][0]["start"] - min(b["table"])
        rec = self._by_start[bank].get(origin + b["table"][slot])
        return rec, slot + 1 < len(b["table"]) and b["table"][slot + 1] == b["table"][slot]

    def scripts(self, bank):
        tables, users = self.game.tables, defaultdict(list)
        if bank == 1:
            for r in tables.rows("magic"):
                users[r.fields["action_script"]].append(r.name)
            for r in tables.rows("command_abilities"):
                users[r.fields["action_script"] - 1].append(r.name)
        out = []
        for slot in range(self.banks[bank]["slots"]):
            rec, empty = self._record(bank, slot)
            if rec is None:
                continue
            if bank == 0:
                row = tables.row("monsters", slot)
                label = row.name if row else ""
            else:
                label = "; ".join(users[slot][:3]) if slot else ""
            out.append((slot, label, empty))
        return out

    def listing(self, bank, slot):
        rec, _empty = self._record(bank, slot)
        if rec is None:
            return None, []
        labels = {at: name for name, at in rec["entry"].items()}
        labels.setdefault(rec["start"] + 8, "main")
        targets = {a[1] for ins in rec["ins"].values() for a in ins[2] if isinstance(a, tuple)}
        raw, lines = self.game.files["bsc.dat"], []
        for at, (_op, name, args, end) in rec["ins"].items():
            target = next((a[1] for a in args if isinstance(a, tuple)), None)
            label = labels.get(at) or (f"L_{at - rec['start']:x}" if at in targets else "")
            lines.append(BscLine(at, raw[at:end].hex(), f"{name} {self._args(name, args, rec)}".strip(), label, target))
        return SimpleNamespace(**rec), lines

    def _args(self, name, args, rec):
        out = []
        for a in args:
            if isinstance(a, tuple):
                out.append(f"-> L_{a[1] - rec['start']:x}")
            elif isinstance(a, dict):
                out.append(f"[target {a['target']}, weight {a['weight']}: {self._action(a['type'], a['id'])}]")
            else:
                out.append(str(a))
        if name == "MSG" and args:
            out.append(f'"{self.game.text(3, args[0])}"')
        elif name == "ACTION":
            out = [self._action(*args)]
        elif name == "ENEMY_CHANGE":
            out.append(self._name("monsters", args[0]))
        elif name == "ATK_CAST":
            out.append(self._name("magic", args[-1]))
        return " ".join(out)

    def _name(self, table, i):
        row = self.game.tables.row(table, i)
        return f'"{row.name}"' if row and row.name else ""

    def _action(self, kind, i):
        table = {0: "command_abilities", 1: "magic", 2: "items"}.get(kind)
        if kind == 3:
            return "nothing"
        return f"type {kind} id {i}" + (f" {self._name(table, i)}" if table else "")

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: FF5 has no reference interpreter yet")


# -------------------------------------------------------------------- music
def tracks(game: Ff5Android) -> List[dict]:
    """Every sound file as ``{file, bank, id, title, data, loop}``; ``data`` is plain Ogg Vorbis."""
    titles = {}
    for row in game.tables.rows("sound_player"):
        f = row.fields
        titles.setdefault((0, f["bgm"]) if f["bgm"] > 0 else (1, f["jingle"]), row.name)
    out = []
    for name, raw in game.files.items():
        if not name.startswith("snd"):
            continue
        bank, number = map(int, name[3:].split(".")[0].split("_"))
        loop = struct.unpack_from("<3I", raw, 4) if raw[:4] == b"mtxs" else None
        out.append({"file": name, "bank": bank, "id": number, "title": titles.get((bank, number), ""),
                    "data": raw[16:] if loop else raw, "loop": loop})
    return sorted(out, key=lambda t: (t["bank"], t["id"]))
