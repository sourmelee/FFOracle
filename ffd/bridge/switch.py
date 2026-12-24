"""Switching a chapter between the two formats and back.

:func:`to_android` writes a dumped (or rebuilt) phone chapter as files of the Android archive; :func:`ffd.bridge.chapter.build` goes the
other way. Each side has details that the other cannot store (Android's drawn columns beside a room, a wait of an odd number of frames,
places set by hand). :class:`Originals` remembers the record that every converted record came from, so that a record nobody changed
in between comes back byte for byte; an edited one is converted by the rules.
"""
from __future__ import annotations

import hashlib
import io
import struct
import zipfile
from typing import Dict, List, Mapping, Optional, Tuple

from . import maps, packs, tables
from .chapter import COMMON, Sources
from .records import AndroidMap, PhoneMap
from .scripts import Report


class Originals:
    """{(kind, SHA-256 of a converted record): the record it was made from}. The file holds game data: keep it with your own files."""

    def __init__(self, rows: Optional[Mapping[Tuple[str, str], bytes]] = None):
        self.rows: Dict[Tuple[str, str], bytes] = dict(rows or {})

    def keep(self, kind: str, converted: bytes, original: bytes):
        self.rows[kind, hashlib.sha256(converted).hexdigest()] = bytes(original)

    def of(self, kind: str, record: bytes) -> Optional[bytes]:
        return self.rows.get((kind, hashlib.sha256(record).hexdigest()))

    def save(self, path):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for (kind, key), b in sorted(self.rows.items()):
                z.writestr(zipfile.ZipInfo(f"{kind}/{key}", (1980, 1, 1, 0, 0, 0)), b, zipfile.ZIP_DEFLATED)

    @classmethod
    def load(cls, path) -> "Originals":
        with zipfile.ZipFile(io.BytesIO(path) if isinstance(path, bytes) else path) as z:
            return cls({tuple(n.split("/", 1)): z.read(n) for n in z.namelist()})


def android_formation(f: tables.Formation, theirs: Optional[tables.Formation]) -> tables.Formation:
    """Where Android has the same monsters in the same formation, they stand as Android put them."""
    new = tables.move_formation(f, True)
    if theirs is not None and theirs.monsters() == f.monsters():
        new.enemies, new.by_hand = theirs.enemies, theirs.by_hand
    return new


def to_android(s: Sources, scenario: int, values: str = "phone", originals: Optional[Originals] = None,
               report: Optional[Report] = None) -> Dict[str, bytes]:
    """The Android files that a phone chapter changes. ``values`` ``phone``: its tables as well; ``android``: maps, texts, formations and
    battle scripts only. Android's common events stay Android's, since they call commands that no phone has."""
    if values not in tables.VALUES:
        raise ValueError(f"values: {values}, expected one of {tables.VALUES}")
    originals, report = originals or Originals(), Report() if report is None else report
    ours, theirs = s.phone_maps(scenario), s.android_maps(scenario)
    from .twins import place
    places = {n: place(p, theirs[n]) for n, p in ours.items() if n in theirs and p.cells[0] and theirs[n].layers and theirs[n].layers[0].cells}
    out: Dict[str, bytes] = {}

    # ---- maps, in Android's packs
    new: Dict[int, bytes] = {}
    for n, p in ours.items():
        if n == COMMON:
            continue
        report.here = (n,)
        raw, twin = p.write(), theirs.get(n)
        kept = originals.of("map", raw)
        if kept is None:
            kept = maps.to_android(p, twin.name if twin else 0, places.get(n), places, twin, report).write()
            originals.keep("map", kept, raw)
        new[n] = kept
    head, directory = packs.read_directory(s.android[f"mpkh{scenario}.dat"])
    rows, known = [], set()
    for k, pack in enumerate(directory):
        at, blob, row, body = 0, s.android[f"mpk{scenario}_{k}.dat"], [], []
        for n, size in pack:
            b = new.get(n, blob[at:at + size])
            at += size
            row.append((n, len(b)))
            body.append(b)
            known.add(n)
        if k == len(directory) - 1:
            for n in sorted(set(new) - known):
                row.append((n, len(new[n])))
                body.append(new[n])
        rows.append(row)
        out[f"mpk{scenario}_{k}.dat"] = b"".join(body)
    out[f"mpkh{scenario}.dat"] = packs.write_directory(rows, head)

    # ---- dialogue: the Japanese column
    files = s.phone[scenario]
    boot = packs.read_boot(files["boot_data.dat"])
    out[f"msg{scenario}.dat"] = replace_japanese(s.android[f"msg{scenario}.dat"], read_messages(boot[14]))

    # ---- formations and battle scripts
    form = tables.read_formations(s.android["form.bin"], True, scenario)
    for i, f in tables.read_formations(files["form.bin"]).items():
        kept = originals.of("formation", f.write(False))
        if kept is None:
            kept = android_formation(f, form.get(i)).write(True)
            originals.keep("formation", kept, f.write(False))
        form[i] = tables.Formation.read(kept, 0, True)
    out["form.bin"] = tables.replace_bank(s.android["form.bin"], scenario, tables.write_formations(form, True))
    banks = tables.read_battle_scripts(s.android["bsc.dat"])
    for k, bank in enumerate(tables.read_battle_scripts(files["bsc.dat"])):
        for i, b in enumerate(bank):
            if b:
                kept = originals.of("script", b)
                if kept is None:
                    kept = tables.convert_battle_script(b, True, report)
                    originals.keep("script", kept, b)
                banks[k][i] = kept
    out["bsc.dat"] = tables.write_battle_scripts(banks, True)

    # ---- tables
    if values == "phone":
        sections = {}
        for k in tables.RECORDS:
            if k == 1 and scenario == 0:                                                       # an older record without 3 bytes
                report.lost("magic table of the Prologue's older version")
                continue
            ours_rows, theirs_rows = tables.read_records(boot[k], k)[0], tables.read_records(s.tables[k], k)[0]
            merged = [(a[0], tables._look(k, a[1], b[1])) if a and b else a or b for a, b in _pairs(ours_rows, theirs_rows)]
            sections[k] = tables.write_records(merged)
        sections[7] = boot[7][:2 + 9 * struct.unpack_from(">H", boot[7], 0)[0]]
        out["boot_data.dat"] = tables.write_android_boot(s.android["boot_data.dat"], sections)
    return out


def _pairs(a: List, b: List):
    n = max(len(a), len(b))
    return zip(a + [None] * (n - len(a)), b + [None] * (n - len(b)))


def read_messages(b: bytes) -> List[Tuple[str, str]]:
    count, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(count):
        row = []
        for _ in range(2):
            row.append(b[p + 1:p + 1 + b[p]].decode("cp932", "replace"))
            p += 1 + b[p]
        out.append((row[0], row[1]))
    return out


def replace_japanese(b: bytes, texts: List[Tuple[str, str]]) -> bytes:
    """``msg{n}.dat`` with text and speaker of its Japanese columns replaced; the other five languages stay."""
    n, p = struct.unpack_from(">H", b, 0)[0], 2
    out = bytearray(struct.pack(">H", max(n, len(texts))))
    for i in range(max(n, len(texts))):
        for column in range(12):
            old = b""
            if i < n:
                k = struct.unpack_from(">H", b, p)[0]
                old, p = bytes(b[p + 2:p + 2 + k]), p + 3 + k
            if column < 2 and i < len(texts):
                old = texts[i][column].encode("utf-8")
            out += struct.pack(">H", len(old)) + old + b"\0"
    return bytes(out) + bytes(b[p:])


def restore(originals: Originals, a: AndroidMap) -> Optional[PhoneMap]:
    """The phone's own record of an Android map that :func:`to_android` made and nobody changed."""
    b = originals.of("map", a.write())
    return PhoneMap.read(b) if b else None
