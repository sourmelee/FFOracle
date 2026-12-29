"""Data Browser tables of a Pixel Remaster: the game's own tables, a row a record, under the makers' names.

What a column means, and how sure that is, comes from FFSentinel's ``data/pr_columns.json`` (evidence: its ``docs/games/pr-tables.md``); a number
that leads to a row, a group, a named value or a text shows what it leads to. No Tk.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ...services.tables import DataContext, Row, TableSpec
from ..ffsentinel import load_json
from ..rom_common import Named
from .older import COLUMN, MEANING

#: tables shown first; the others follow by name
FIRST = ("monster", "monster_party", "monster_set", "item", "weapon", "armor", "ability", "content", "character_status", "job", "command", "condition",
         "product", "product_group", "map", "area")
#: columns shown at first, where the first of a table say little
SHOWN = {"monster": ("lv", "hp", "mp", "exp", "gill", "attack", "defense", "ability_defense", "accuracy_rate", "evasion_rate", "species", "resistance_attribute", "script_id"),
         "monster_party": ("monster1", "monster2", "monster3", "monster4", "monster5", "monster6", "battle_background_asset_id", "battle_bgm_asset_id", "not_escape", "script_name"),
         "map": ("map_name", "map_title", "area_id", "bgm_id", "monster_set_id", "required_steps_min", "required_steps_max", "script_id")}
SURE = {None: "HIGH", "NAME": "LOW: known by its name only", "OPEN": "open"}
#: the special cases that the programs look up outside their tables, shown as one table more
SPECIAL = "special_cases"
SPECIAL_COLUMNS = {"list": "the list, under the makers' name", "what_for": "what the list is for, in our words (MEDIUM; data/pr_special.json)", "case": "the row, with the names its numbers lead to",
                   "asked_by": "the routines of the program that look into the list (HIGH)"}
#: kinds of a column whose number is a row of the table named behind it
THINGS = {1: "item", 2: "weapon", 3: "armor", 4: "ability", 7: "command"}


class Said(str):
    """The key of a text that prints the text beside it; still the key for filters and exports."""

    def __new__(cls, key, text):
        self = super().__new__(cls, key)
        self.text = text
        return self

    def __str__(self):
        return f"{str.__str__(self)} ({self.text})" if self.text else str.__str__(self)


def columns() -> dict:
    return load_json("data/pr_columns.json")


class PixelTables(DataContext):
    ENGINE_NOTE = ""

    def __init__(self, game=None):
        self.game, self.files = game, game and game.files
        self._rows, self._maps, self._emaps, self._index = {}, {}, {}, {}
        known = columns()["tables"]
        names = list(self.files.tables) if game else list(known)
        order = [t for t in FIRST if t in names] + sorted(t for t in names if t not in FIRST)
        self.specs = {t: TableSpec(t, self._label(t, known), self._shown(t)) for t in order}
        if game and self._cases():
            self.specs[SPECIAL] = TableSpec(SPECIAL, f"{SPECIAL}: what the program looks up outside its tables", list(SPECIAL_COLUMNS)[:3])

    @staticmethod
    def _label(table, known) -> str:
        what = known.get(table, {}).get("is", "")
        return f"{table}: {what}" if what and what.replace(" ", "_") != table else table

    def _shown(self, table) -> List[str]:
        if self.files is None:
            return []
        columns = self.files.table(table).columns
        return [c for c in SHOWN.get(table, ()) if c in columns] or [c for c in columns if c not in ("id", "ID", "mes_id_name", "mes_id_description")][:9]

    def available(self) -> bool:
        return self.game is not None

    # ----------------------------------------------------- documentation
    def meaning(self, key, name) -> str:
        if key == SPECIAL:
            return SPECIAL_COLUMNS.get(name, "")
        entry = self.files.column(key, name) if self.files else None
        if name == COLUMN:
            return MEANING
        if entry is None:
            return "the number of the row" if name in ("id", "ID") else ""
        kind = self.files.kind(entry)
        what = columns()["kinds"].get(kind.partition(":")[0] + (":T" if kind.startswith(("row:", "group:")) else ":T.C" if kind.startswith("type:") else ":N" if kind.startswith("list:") else ""), "")
        where = kind.partition(":")[2]
        return " | ".join(x for x in (entry.get("is", ""), SURE.get(entry.get("sure"), "HIGH"), f"{what}{': ' + where if where else ''}" if what else kind, "FFSentinel, data/pr_columns.json") if x)

    def byte_map(self, _key) -> Dict[str, List[int]]:
        return {}

    def unread_bytes(self, _key) -> List[int]:
        return []

    def engine_view(self, _key, _row) -> list:
        return []

    # ----------------------------------------------------------- reading
    def rows(self, key: str) -> List[Row]:
        if key not in self._rows:
            if self.game is None:
                raise FileNotFoundError("no game loaded")
            if key not in self.specs:
                raise KeyError(key)
            rows = self._read(key)
            self._index[key] = {row.id: row for row in reversed(rows)}
            self._rows[key] = rows
        return self._rows[key]

    def row(self, key, rid) -> Optional[Row]:
        self.rows(key)
        return self._index[key].get(rid)

    def name(self, key, i) -> str:
        row = self.row(key, i) if key in self.specs else None
        return row.name if row else ""

    def _cases(self) -> dict:
        """The special cases as the program keeps them; a game without that file has none."""
        try:
            return self.files.special()
        except (KeyError, FileNotFoundError, AttributeError):
            return {}

    def _special(self) -> List[Row]:
        G, plain, words, out = self.files, self.game.reader.plain, load_json("data/pr_special.json")["lists"], []
        for name in sorted(self._cases(), key=lambda k: (words.get(k, {}).get("kind") != "battle", words.get(k, {}).get("kind", ""), k)):
            about = words.get(name, {})
            for cells in G.special_rows(name):
                links = [(k.split(".")[-1].replace("_", " "), t, int(v)) for k, v, _w in cells for end, t in (("ability_id", "ability"), ("monster_id", "monster"), ("party_id", "monster_party"), ("content_id", "content"), ("map_id", "map"))
                         if k.endswith(end) and t in self.specs and int(v) in G.rows(t)]
                case = ", ".join(f"{k.split('.')[-1].replace('_', ' ')} {v}" + (f" ({plain(w)})" if w else "") for k, v, w in cells)
                out.append(Row(len(out) + 1, name.replace("_", " "), "", about.get("words", ""), b"", {"list": name, "what_for": about.get("words", ""), "case": case, "asked_by": ", ".join(about.get("asked_by", ()))}, links))
        return out

    def _read(self, key) -> List[Row]:
        if key == SPECIAL:
            return self._special()
        G, plain = self.files, self.game.reader.plain
        table = G.table(key)
        entries = {c: G.column(key, c) for c in table.columns}
        kinds = {c: G.kind(e) for c, e in entries.items() if e}
        older = self.game.older if self.game.older and self.game.older.knows(key) else None
        out = []
        for i, r in enumerate(table.rows):
            rid = r["id"] if isinstance(r.get("id"), int) else i + 1
            fields, links = {}, []
            for c, v in r.items():
                if c == "id":
                    continue
                kind = kinds.get(c, "")
                if v in (0, None, "") or not kind:
                    fields[c] = "" if v is None else v
                    continue
                words = plain(G.value(key, c, v, "en", r) or "")
                fields[c] = Said(v, words) if isinstance(v, str) else Named(v, words) if isinstance(v, int) and not isinstance(v, bool) else v
                what, _x, to = kind.partition(":")
                if what == "row" and to in self.specs and v in G.rows(to):
                    links.append((c.replace("_", " "), to, v))
                elif what == "content" and THINGS.get(r.get("type_id")) in self.specs and v in G.rows(THINGS[r["type_id"]]):
                    links.append((c.replace("_", " "), THINGS[r["type_id"]], v))
                elif what == "group" and to in self.specs:
                    links += [(f"{c.replace('_', ' ')}: member", to, m["id"]) for m in G.group(to).get(v, ())[:12] if isinstance(m.get("id"), int)]
            if older:
                old = older.row(key, r.get("id"))
                fields[COLUMN] = "" if old is None else old
            out.append(Row(rid, plain(G.title(key, r.get("id"))), plain(G.title(key, r.get("id"), "ja")), G.text(r.get("mes_id_description")).replace("\\n", " "), b"", fields, links))
        return out
