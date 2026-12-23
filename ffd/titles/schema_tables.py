"""Data Browser tables from an FFSentinel schema: names, links, bit names, byte positions, engine
offsets, meanings and citations all come from the schema, so a game needs no parser of its own."""
from __future__ import annotations

from typing import Dict, List, Optional

from ..services.tables import DataContext, Row, TableSpec
from .ffsentinel.tools import boot_schema


class Bits(int):
    """A bit field that prints the names of its set bits; still a number for filters and exports."""

    def __new__(cls, value, names):
        self = super().__new__(cls, value)
        self.names = names
        return self

    def __str__(self):
        width = max(len(self.names), 1)
        on = [self.names[i] if i < width else f"bit {i}" for i in range(int(self).bit_length()) if int(self) >> i & 1]
        return f"{int(self)} ({', '.join(on)})" if on else "0"


class Choice(int):
    """A number that prints what it stands for; still a number for filters and exports."""

    def __new__(cls, value, names):
        self = super().__new__(cls, value)
        self.name = names.get(str(value), "")
        return self

    def __str__(self):
        return f"{int(self)} ({self.name})" if self.name else str(int(self))


def _pick(spec, index):
    """A ``ref`` / ``bits`` entry applies to the whole field or to listed values of it."""
    return spec if isinstance(spec, (str, type(None))) else spec.get(str(index))


class SchemaDataContext(DataContext):
    LABELS: Dict[str, str] = {}
    COLUMNS: Dict[str, List[str]] = {}

    def __init__(self, files, schema: dict, messages: Optional[bytes] = None):
        self.files, self.schema = files, schema
        self.boot = files.get(schema["file"]) if files else None
        self._rows, self._maps, self._emaps = {}, {}, {}
        self._names: Dict[str, list] = {}
        self._messages = messages
        self._sections = {s["name"]: s for s in schema["sections"]}
        self.specs = {s["name"]: self._spec(s) for s in schema["sections"] if s["kind"] != "raw"}

    def available(self) -> bool:
        return self.boot is not None

    def _spec(self, sec) -> TableSpec:
        names = [n for f in sec.get("fields", ()) for n in self._field_names(f)]
        return TableSpec(sec["name"], f"{self.LABELS.get(sec['name'], sec['name'].replace('_', ' ').capitalize())}"
                                      f" (section {sec['id']})",
                         self.COLUMNS.get(sec["name"]) or names[:8])

    @staticmethod
    def _field_names(f) -> List[str]:
        return f["name"] if isinstance(f["name"], list) else [f["name"]]

    def localized(self, table: str) -> list:
        """[[name, description] per language] per record, in the schema's language order."""
        if not self._names and self._messages and "names" in self.schema:
            self._names = boot_schema.read_names(self._messages, self.schema["names"])
        return self._names.get(table, [])

    # ------------------------------------------------------------- records
    def _choice(self, name, value):
        entry = self.schema.get("values", {}).get(name) if name else None
        return Choice(value, entry) if entry else value

    def _bits(self, name, value):
        entry = self.schema["bitsets"].get(name) if name else None
        return Bits(value, entry["bits"]) if entry and value >= 0 else value

    def _decode(self, sec, rec):
        """(fields, links) of one record read by ``boot_schema``."""
        fields, links = {}, []
        for f in sec["fields"]:
            key = "rt_" + f["rt"][2:] if f["rt"].startswith("0x") else "b" + f["rt"].lstrip("+")
            raw = rec[key]
            values = list(raw) if isinstance(raw, list) else [raw]
            for i, value in enumerate(values):
                ref = _pick(f.get("ref"), i)
                if ref and value > 0:
                    label = f["name"][i] if isinstance(f["name"], list) else f["name"] + (f" {i}" if len(values) > 1 else "")
                    links.append((label.replace("_", " "), ref, value))
                values[i] = self._choice(f.get("values"), self._bits(_pick(f.get("bits"), i), value))
            if isinstance(f["name"], list):
                fields.update(zip(f["name"], values))
            else:
                fields[f["name"]] = values if len(values) > 1 else values[0]
        return fields, links

    def rows(self, key: str) -> List[Row]:
        if key in self._rows:
            return self._rows[key]
        extra = getattr(self, "_rows_" + key, None)        # tables a game adds from other files
        if extra is not None:
            self._rows[key] = extra()
            return self._rows[key]
        if self.boot is None:
            raise FileNotFoundError(f"{self.schema['file']} not found")
        sec = self._sections[key]
        report = next(r for r in boot_schema.walk(self.boot, self.schema, key)[1] if r["name"] == key)
        if report["errors"]:
            raise ValueError("; ".join(report["errors"]))
        names, langs = self.localized(key), self.schema.get("names", {}).get("languages", ["en", "ja"])
        en, ja = langs.index("en"), langs.index("ja")
        rows = []
        for rec in report["rows"]:
            i = rec["index"]
            if rec.get("empty"):                       # a slot without a record
                continue
            if sec["kind"] == "groups":
                size = 4 * len(rec["pairs"])
                fields, links = {"pairs": rec["pairs"]}, []
            else:
                size = sec["body"]
                fields, links = self._decode(sec, rec)
            loc = names[i] if i < len(names) else None
            own = " ".join(rec.get("name", "").split())
            text = lambda lang, k: loc[lang][k] if loc and k < len(loc[lang]) else ""
            rows.append(Row(i, text(en, 0) or own, text(ja, 0) or own, text(en, 1) or rec.get("description", ""),
                            self.boot[rec["at"]:rec["at"] + size], fields, links))
        self._finish(key, rows)
        self._rows[key] = rows
        return rows

    def _finish(self, key, rows):
        """Give nameless records a name from what they link to."""
        for row in rows:
            if not row.name and row.links:
                _label, table, i = row.links[0]
                target = self.row(table, i) if table != key else None
                row.name = target.name if target else ""

    def row(self, key, rid):
        rows = self.rows(key)
        return rows[rid] if 0 <= rid < len(rows) and rows[rid].id == rid else super().row(key, rid)

    # ------------------------------------------------------- documentation
    def _field(self, key, name):
        """(schema field, index in it or ``None`` for the whole field)."""
        for f in self._sections.get(key, {}).get("fields", ()):
            if f["name"] == name:
                return f, None
            if isinstance(f["name"], list) and name in f["name"]:
                return f, f["name"].index(name)
        return None, None

    @staticmethod
    def _span(f, i) -> List[int]:
        size, count = boot_schema.SIZE[f["type"]], f.get("count", 1)
        step = f.get("step", size)
        return [f["at"] + step * k + b for k in (range(count) if i is None else (i,)) for b in range(size)]

    def byte_map(self, key: str) -> Dict[str, List[int]]:
        if key not in self._maps:
            out = {}
            for f in self._sections.get(key, {}).get("fields", ()):
                for i, name in enumerate(self._field_names(f)):
                    out[name] = self._span(f, i if isinstance(f["name"], list) else None)
            self._maps[key] = out
        return self._maps[key]

    def unread_bytes(self, key: str) -> List[int]:
        """Bytes whose field is documented as unread or unknown."""
        return sorted(o for name, offs in self.byte_map(key).items() for o in offs
                      if name.startswith(("unread_", "unknown_", "unused_")))

    def meaning(self, key: str, name: str) -> str:
        f, i = self._field(key, name)
        if f is None:
            return ""
        text = f.get("meaning") or f.get("note") or ""
        if i is not None and f.get("elements"):
            for span, value in f["elements"].items():
                ends = [int(x) for x in span.split("-")]
                if ends[0] <= i <= ends[-1]:
                    text = value
        return " | ".join(x for x in (text, f.get("confidence"), f.get("cite")) if x)

    def engine_view(self, key: str, row: Row) -> List[tuple]:
        out = []
        for f in self._sections.get(key, {}).get("fields", ()):
            try:
                base = int(f["rt"].lstrip("+"), 0)
            except ValueError:
                continue
            for i, name in enumerate(self._field_names(f)):
                # loaders widen each value to an int; "+n" marks tables copied byte for byte
                step = 4 if f["rt"].startswith("0x") else f.get("step", boot_schema.SIZE[f["type"]])
                out.append((base + step * i, name, row.fields.get(name),
                            self._span(f, i if isinstance(f["name"], list) else None)))
        return sorted(out, key=lambda t: t[0])
