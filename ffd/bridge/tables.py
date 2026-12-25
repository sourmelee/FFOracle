"""Tables, texts, formations and battle scripts between the phone and Android.

The record tables of ``boot_data.dat`` are one format in two files: counts, Shift-JIS names and bodies are byte for byte alike, only the
sections are numbered differently (:data:`SECTION`). So "converting" them means to choose whose numbers count:

* ``phone``: the phone's record where a dump has one, Android's elsewhere, with the changes that Android made to every record undone;
* ``android``: Android's record, with the phone's picture numbers, since the pictures are the phone's.
"""
from __future__ import annotations

import re
import struct
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from ..mobile import bsc as mobile_bsc
from ..bsc import disasm as android_bsc
from .scripts import Report

#: the phone's section -> Android's (counted from 1)
SECTION = {0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 7: 8, 8: 9, 10: 10, 11: 11, 13: 12, 20: 14}
VALUES = ("phone", "android")
#: per section: texts before the body, size of the body
RECORDS = {1: (2, 54), 2: (2, 24), 3: (2, 25), 4: (2, 54), 5: (2, 126), 6: (0, 9), 8: (1, 64)}
#: bytes of a body that name pictures or palettes of the edition and stay the phone's
LOOKS = {1: range(37, 48), 4: (44, 50), 5: (3, 4, 5), 8: (60, 61, 62, 63)}
MONSTERS, DROP_RATE = 8, 46                   # Android doubled the usual drop rate: 5 -> 10 on 219 of 233 dumped monsters
#: Edward and Jinnai come back with a second record and job; the phone has one place (member 19, job 19) for whoever does in this
#: chapter, Android has members 19 / 20 and jobs 32 / 31
GUEST_PHONE, GUESTS = (19, 19), {19: 32, 20: 31}


# ---------------------------------------------------------------- boot_data
def android_sections(b: bytes) -> Dict[int, bytes]:
    """Android's ``boot_data.dat`` (u32 LE count, places and the end) by the phone's section number."""
    n = struct.unpack_from("<I", b, 0)[0]
    at = struct.unpack_from(f"<{n + 1}I", b, 4)
    return {phone: bytes(b[at[a - 1]:at[a]]) for phone, a in SECTION.items() if a <= n}


def write_android_boot(b: bytes, sections: Mapping[int, bytes]) -> bytes:
    """``b`` with the sections given (phone's numbers) in place of its own."""
    n = struct.unpack_from("<I", b, 0)[0]
    at = struct.unpack_from(f"<{n + 1}I", b, 4)
    parts = [bytes(b[x:y]) for x, y in zip(at, at[1:])]
    for phone, body in sections.items():
        parts[SECTION[phone] - 1] = bytes(body)
    places, p = [], 8 + 4 * n
    for x in parts:
        places.append(p)
        p += len(x)
    return struct.pack(f"<{n + 2}I", n, *places, p) + b"".join(parts)


def read_records(b: bytes, section: int) -> Tuple[List[Optional[Tuple[bytes, bytes]]], bytes]:
    """([(texts, body) or None for an empty place], rest)."""
    texts, size = RECORDS[section]
    n, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(n):
        if section == MONSTERS and b[p] == 0xFF:
            out.append(None)
            p += 1
            continue
        q = p
        for _ in range(texts):
            q += 1 + b[q]
        out.append((bytes(b[p:q]), bytes(b[q:q + size])))
        p = q + size
    if p > len(b):
        raise ValueError(f"section {section}: records end at {p} of {len(b)}")
    return out, bytes(b[p:])


def write_records(rows: Sequence[Optional[Tuple[bytes, bytes]]], rest: bytes = b"") -> bytes:
    return struct.pack(">H", len(rows)) + b"".join(b"\xff" if r is None else r[0] + r[1] for r in rows) + rest


def _look(section: int, body: bytes, donor: bytes) -> bytes:
    out = bytearray(body)
    for k in LOOKS.get(section, ()):
        out[k] = donor[k]
    return bytes(out)


def as_phone_monster(row: Tuple[bytes, bytes]) -> Tuple[bytes, bytes]:
    """Android's monster as the phone writes them: the usual drop rate halved, no number of an Android picture at 60."""
    body = bytearray(row[1])
    if body[DROP_RATE] == 10:
        body[DROP_RATE] = 5
    body[60:62] = b"\0\0"
    return row[0], bytes(body)


def merge(section: int, phone: Sequence[Sequence], android: Sequence, values: str, wanted=None) -> List:
    """One table. ``phone``: tables of the dumps, the best first. ``wanted``: numbers to keep (monsters; None = all)."""
    n = max([len(android)] + [len(t) for t in phone]) if section == MONSTERS else len(phone[0])
    out = []
    for i in range(n):
        ours = next((t[i] for t in phone if i < len(t) and t[i] is not None), None)
        theirs = android[i] if i < len(android) else None
        if wanted is not None and i not in wanted:
            out.append(None)
        elif section == MONSTERS and theirs is not None and (ours is None or values == "android"):
            row = as_phone_monster(theirs)
            if values == "android":
                row = row[0], _look(section, theirs[1], ours[1] if ours else row[1])
            out.append(row)
        elif values == "android" and theirs is not None and ours is not None:
            out.append((theirs[0], _look(section, theirs[1], ours[1])))
        else:
            out.append(ours if ours is not None else theirs)
    while out and out[-1] is None:
        out.pop()
    return out


# ---------------------------------------------------------------- party
def read_party(b: bytes, android: bool = False) -> Tuple[List[Tuple[bytes, bytes]], bytes, bytes]:
    """([(name, 41 bytes)], what each member knows, bytes of an older table between them) of ``chara_set.dat``."""
    at = struct.unpack_from("<4I", b, 0)[1:] if android else struct.unpack_from(">3I", b, 0)
    n, p, out = struct.unpack_from(">H", b, at[0])[0], at[0] + 2, []
    for _ in range(n):
        q = p + 1 + b[p]
        out.append((bytes(b[p:q]), bytes(b[q:q + 41])))
        p = q + 41
    return out, bytes(b[at[1]:at[2]]), bytes(b[p:at[1]])


def write_party(rows: Sequence[Tuple[bytes, bytes]], knows: bytes, between: bytes = b"", android: bool = False) -> bytes:
    first = struct.pack(">H", len(rows)) + b"".join(a + b for a, b in rows) + between
    head = 16 if android else 12
    at = head, head + len(first), head + len(first) + len(knows)
    return (struct.pack("<4I", 2, *at) if android else struct.pack(">3I", *at)) + first + knows


def read_known(b: bytes) -> Tuple[List[bytes], bytes]:
    """(the lists of ``chara_set.dat``: per member abilities, then magic (u8 count, s16 each); rest)."""
    n, p, out = b[0], 1, []
    for _ in range(n):
        q = p + 1 + 2 * b[p]
        out.append(bytes(b[p:q]))
        p = q
    return out, bytes(b[p:])


# ---------------------------------------------------------------- dialogue
def write_messages(rows: Sequence[Tuple[str, str]], report: Optional[Report] = None) -> bytes:
    """Section 14: u16 count, then text and speaker (u8 length, Shift-JIS)."""
    out = bytearray(struct.pack(">H", len(rows)))
    for i, row in enumerate(rows):
        for text in row:
            b = text.encode("cp932", "replace")
            if len(b) > 255:
                if report is not None:
                    report.lost("a text longer than 255 bytes, cut", i)
                b = text.encode("cp932", "replace")[:255].decode("cp932", "ignore").encode("cp932")
            out += bytes([len(b)]) + b
    return bytes(out)


def write_battle_texts(texts: Sequence[str]) -> bytes:
    """``bem.dat``: u16 count, texts (u8 length, Shift-JIS)."""
    rows = [t.encode("cp932", "replace")[:255] for t in texts]
    return struct.pack(">H", len(rows)) + b"".join(bytes([len(t)]) + t for t in rows)


def read_battle_texts(b: bytes) -> List[bytes]:
    n, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(n):
        out.append(bytes(b[p + 1:p + 1 + b[p]]))
        p += 1 + b[p]
    return out


def final_battle_texts(b: bytes) -> List[str]:
    """The Japanese texts of the ``bem.dat`` that the Android archive kept from the last phone version (15 languages, UTF-8)."""
    n, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(n):
        row = []
        for _ in range(15):
            row.append(b[p + 1:p + 1 + b[p]].decode("utf-8"))
            p += 1 + b[p]
        out.append(row[1])
    if p != len(b):
        raise ValueError(f"bem.dat: {len(b) - p} bytes left")
    return out


# ---------------------------------------------------------------- formations
class Formation:
    """``script``, enemies [(monster, x, y, flags)], entries (4 bytes each), ``by_hand``: Android starts with Auto off."""
    __slots__ = ("script", "enemies", "entries", "by_hand")

    def __init__(self, script=0, enemies=(), entries=(), by_hand=0):
        self.script, self.enemies, self.entries, self.by_hand = script, list(enemies), list(entries), by_hand

    @classmethod
    def read(cls, b: bytes, p: int, android: bool) -> "Formation":
        by_hand = b[p] if android else 0
        p += android
        script, n = struct.unpack_from(">hB", b, p)
        p += 3
        enemies = [struct.unpack_from(">hhhB", b, p + 7 * k) for k in range(n)]
        p += 7 * n
        return cls(script, enemies, [bytes(b[p + 1 + 4 * k:p + 5 + 4 * k]) for k in range(b[p])], by_hand)

    def write(self, android: bool) -> bytes:
        return (bytes([self.by_hand]) if android else b"") + struct.pack(">hB", self.script, len(self.enemies)) + b"".join(
            struct.pack(">hhhB", *e) for e in self.enemies) + bytes([len(self.entries)]) + b"".join(self.entries)

    def monsters(self) -> tuple:
        return tuple(e[0] for e in self.enemies)


def read_formations(b: bytes, android: bool = False, bank: int = 0) -> Dict[int, Formation]:
    """A chapter's formations: the phone's file, or one bank of Android's."""
    if android:
        n = struct.unpack_from("<I", b, 0)[0]
        at = struct.unpack_from(f"<{n}I", b, 4) + (len(b),)
        b = b[at[bank]:at[bank + 1]]
        if not b:
            return {}
    first, k, out = len(b), 0, {}
    while 2 * k < first:
        at = struct.unpack_from(">H", b, 2 * k)[0]
        if at:
            first = min(first, at)
            if at < len(b):
                out[k] = Formation.read(b, at, android)
        k += 1
    return out


def replace_bank(b: bytes, bank: int, body: bytes) -> bytes:
    """Android's ``form.bin`` with one bank replaced."""
    n = struct.unpack_from("<I", b, 0)[0]
    at = struct.unpack_from(f"<{n}I", b, 4) + (len(b),)
    parts = [bytes(b[x:y]) for x, y in zip(at, at[1:])]
    parts[bank] = body
    places, p = [], at[0]
    for x in parts:
        places.append(p)
        p += len(x)
    return struct.pack(f"<{n + 1}I", n, *places) + bytes(b[4 + 4 * n:at[0]]) + b"".join(parts)


def write_formations(rows: Mapping[int, Formation], android: bool = False, places: int = 1024) -> bytes:
    """Alike records are stored once, as in the dumps."""
    table, body, known = [0] * places, bytearray(), {}
    for i, f in sorted(rows.items()):
        b = f.write(android)
        if b not in known:
            known[b] = 2 * places + len(body)
            body += b
        table[i] = known[b]
    if body and max(table) > 0xFFFF:
        raise ValueError("form.bin: too many formations")
    return struct.pack(f">{places}H", *table) + bytes(body)


def move_formation(f: Formation, to_android: bool) -> Formation:
    """Places were set anew by hand for the wide picture. The line through the 617 formations with the same enemies in both editions
    gives the phone's place within a few pixels: x = 0.48 x - 8, y = 0.47 y + 39."""
    if to_android:
        at = lambda x, y: (round((x + 8) / 0.48), round((y - 39) / 0.47))                       # noqa: E731
    else:
        at = lambda x, y: (round(0.48 * x - 8), round(0.47 * y + 39))                           # noqa: E731
    return Formation(f.script, [(m, *at(x, y), flags) for m, x, y, flags in f.enemies], f.entries, 0)


# ---------------------------------------------------------------- battle scripts
Script = bytes


def read_battle_scripts(b: bytes) -> List[List[Optional[Script]]]:
    """[[record or None for an unused place] per bank] of either edition's ``bsc.dat``."""
    f = mobile_bsc.parse(b)
    out = []
    for bank in sorted(f.records):
        rows = []
        for i in range(len(f.records[bank])):
            r = f.record(bank, i)
            rows.append(bytes(f.data[r.offset:r.end]) if r is not None and not f.is_empty_slot(bank, i) else None)
        out.append(rows)
    return out


def write_battle_scripts(banks: Sequence[Sequence[Optional[Script]]], android: bool = False) -> bytes:
    parts = []
    for rows in banks:
        at, table, body = 4 * len(rows), [], bytearray()
        for r in rows:
            table.append(at + len(body))
            body += r or b""
        parts.append(struct.pack(f">{len(rows)}I", *table) + bytes(body))
    head = 4 * (len(parts) + 1 + android)
    at = [head]
    for x in parts:
        at.append(at[-1] + len(x))
    return struct.pack(f"<{len(at) + 1}I", len(parts), *at) + b"".join(parts) if android else struct.pack(f">{len(at)}I", *at) + b"".join(parts)


def convert_battle_script(b: Script, to_android: bool, report: Optional[Report] = None) -> Script:
    """A record (4 hooks, code) for the other edition: effect 0x1b has one operand byte more on Android, 0xf3 exists only there."""
    reach = mobile_bsc.iter_reachable if to_android else android_bsc.iter_reachable
    hooks = struct.unpack_from(">4h", b, 0)
    starts = [2 * k + h for k, h in enumerate(hooks) if h >= 0] + [8]
    code = reach(b, starts, 8, len(b))
    new, out, p = {}, bytearray(b[:8]), 8
    jumps, before = [], 0
    while p < len(b):
        new[p] = len(out)
        ins = code.get(p)
        if ins is None:                                                                         # bytes that nothing reaches stay as they are
            out.append(b[p])
            p += 1
            continue
        raw = b[p:p + ins.length]
        if ins.op == 0x1B:
            raw = raw + b"\0" if to_android else raw[:7]
        elif ins.op == 0xF3 and not to_android:
            raw = b""
        elif ins.op == 0x35 and before == 0x64 and not to_android:                              # another picture right after an action: a monster that it
            raw = b"\x02\x14" + raw                                                             # struck down still fades, and the phone would divide by zero
        elif ins.op == 0x0C and raw[3] and b[p + 4:p + 5] == b"\x0e" and not to_android:         # a message that stays, and at once the wait for it: Android
            raw = raw[:3] + b"\0"                                                               # gives it the usual time then, the phone waits for ever
        before = before if ins.op == 0x0B else ins.op
        if ins.target is not None:
            back = ins.target - ins.args["rel"] - p                                             # where the s16 stands in the instruction
            jumps.append((len(out) + back, ins.target))
        out += raw
        p += ins.length
    new[len(b)] = len(out)
    for at, target in jumps:
        if target not in new:
            if report is not None:
                report.lost("battle script: a jump into an instruction")
            continue
        struct.pack_into(">h", out, at, new[target] - at)
    for k, h in enumerate(hooks):
        if h >= 0:
            struct.pack_into(">h", out, 2 * k, new[2 * k + h] - 2 * k)
    return bytes(out)


def _script_lines(b: Script, android: bool):
    reach = android_bsc.iter_reachable if android else mobile_bsc.iter_reachable
    hooks = struct.unpack_from(">4h", b, 0)
    return reach(b, [2 * k + h for k, h in enumerate(hooks) if h >= 0] + [8], 8, len(b)).values()


def script_messages(b: Script, android: bool) -> set:
    """Numbers of the battle texts that a record shows."""
    return {i.args["msg"] for i in _script_lines(b, android) if "msg" in i.args}


def name_tags(text: str, names: Mapping[str, int]) -> str:
    """Android's battle texts name people as ``<ソール>`` in a few places. The phone reads ``<`` as the start of a tag and stops at one it
    does not know, so a member becomes ``<cha0>`` (the name the player gave) and any other name stands in wide brackets."""
    known = lambda m: f"<cha{names[m[1]]}>" if m[1] in names else f"\uff1c{m[1]}\uff1e"                       # noqa: E731
    return re.sub(r"<([^<>\n\x00-\x7f]{1,10})>", known, text)


def script_grounds(b: Script) -> set:
    """Backgrounds that a record of the phone's changes to (LOAD_BG)."""
    return {i.args["bg"] for i in _script_lines(b, False) if i.name == "LOAD_BG"}
