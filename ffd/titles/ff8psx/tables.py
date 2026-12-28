"""Data Browser tables of Final Fantasy VIII for PlayStation: the kernel's tables from FFSentinel's ``ff8_psx.json``, the monsters, the battles, the fields.

A record of the game becomes a row; bits are put in words by the schema, lists stay bytes. What a field means comes from the schema. No Tk.
"""
from __future__ import annotations

from typing import Dict, List

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json, tool

#: tables that are not in the kernel -> (label, columns)
OWN = {"monsters": ("Monsters", ["hp_level_1", "hp_level_100", "experience", "ap", "card", "draws", "stage_levels"]),
       "battles": ("Battles", ["monsters", "marks", "scene"]),
       "fields": ("Fields", ["script_number", "figures", "texts", "ways_out", "progress_asked", "progress_set"])}
MARKS = ("no running", "the music goes on", "a countdown", "no experience", "no results screen", "the monsters strike first", "attacked from behind", "nobody strikes first")
STAGES = ("start", "its turn", "when hit", "when it dies", "after a blow")


class Ff8Tables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.disc = game, game and game.disc
        self._rows, self._maps, self._emaps, self._index = {}, {}, {}, {}
        self.schema = game.kernel.schema if game else load_json("schemas/ff8_psx.json")
        self.kernel_tables = self.schema["tables"]
        self.specs = {k: TableSpec(k, k.replace("_", " ").capitalize(), [f["name"] for f in t["fields"] if f["name"] not in ("name", "help")][:9]) for k, t in self.kernel_tables.items()}
        self.specs.update({k: TableSpec(k, label, columns) for k, (label, columns) in OWN.items()})

    def available(self) -> bool:
        return self.game is not None

    # ------------------------------------------------------------ schema
    def _fields(self, key) -> list:
        return self.kernel_tables[key]["fields"] if key in self.kernel_tables else []

    def meaning(self, key, name) -> str:
        for f in self._fields(key):
            if f["name"] == name:
                return " | ".join(x for x in (f.get("note") or name.replace("_", " "), f.get("sure"), self.kernel_tables[key].get("read_at")) if x)
        return ""

    def byte_map(self, key) -> Dict[str, List[int]]:
        if key not in self._maps:
            size = self.game.kernel.size if self.game else (lambda f: 1)
            self._maps[key] = {f["name"]: list(range(f["at"], f["at"] + size(f))) for f in self._fields(key)}
        return self._maps[key]

    def unread_bytes(self, key):
        return sorted(o for name, offs in self.byte_map(key).items() for o in offs if name.startswith("unknown"))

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
    def _rows_kernel(self, key):
        kernel, table, out = self.game.kernel, self.kernel_tables[key], []
        for i in range(table["count"]):
            record, fields = kernel.row(key, i), {}
            for f in table["fields"]:
                v = record[f["name"]]
                if f["name"] in ("name", "help"):
                    continue
                fields[f["name"]] = v.hex(" ") if isinstance(v, bytes) else (kernel.bits(f["bits"], v) or "-") if f.get("bits") else v
            out.append(Row(i + table.get("first", 0), record.get("name") or f"{key} {i}", desc=record.get("help", "") or "", fields=fields))
        return out

    def _magic(self, i) -> str:
        return self.name("magic", i) or f"magic {i}"

    def _rows_monsters(self):
        out = []
        for i, m in self.game.monsters.items():
            draws = ", ".join(dict.fromkeys(self._magic(a) for a, _b in m.draws[0] if a))
            fields = {"hp_level_1": m.hp(1), "hp_level_100": m.hp(100), "experience": m.experience, "ap": m.ap, "card": m.card, "draws": draws or "-",
                      "stage_levels": f"{m.stage_levels[0]}, {m.stage_levels[1]}"}
            out.append(Row(i, m.name or f"monster {i}", fields=fields, links=[(f"battle {b.number}", "battles", b.number) for b in self._battles_of(i)[:12]]))
        return out

    def _battles_of(self, monster) -> list:
        if "of" not in self._emaps:
            found = {}
            for b in self.game.battles:
                for s in b.monsters():
                    found.setdefault(s["monster"], []).append(b)
            self._emaps["of"] = found
        return self._emaps["of"].get(monster, [])

    def _rows_battles(self):
        monsters, out = self.game.monsters, []
        for b in self.game.battles:
            there = b.monsters()
            if not there:
                continue
            names = [monsters[s["monster"]].name if s["monster"] in monsters else f"monster {s['monster']}" for s in there]
            fields = {"monsters": ", ".join(f"{n} (level code {s['level']})" for n, s in zip(names, there)), "marks": ", ".join(MARKS[k] for k in range(8) if b.marks >> k & 1) or "-", "scene": b.scene}
            out.append(Row(b.number, ", ".join(dict.fromkeys(names)), fields=fields, links=[(n, "monsters", s["monster"]) for n, s in zip(names, there) if s["monster"] in monsters]))
        return out

    def _rows_fields(self):
        scene, out = tool("ff8_scene"), []
        for number, f in self.game.fields.items():
            asked, given = scene.progress_of(f)
            fields = {"script_number": self.game.numbers_of.get(number, ""), "figures": sum(1 for kind, _a, _b in f.script.entities if kind == "figure"), "texts": len(f.texts), "ways_out": len(f.ways()),
                      "progress_asked": ", ".join(map(str, asked)) or "-", "progress_set": ", ".join(map(str, given)) or "-"}
            out.append(Row(number, f.name, fields=fields))
        return out
