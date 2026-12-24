"""The phone's containers, read and written without loss.

* scratchpad (``.sp``): 64 bytes of the dump, then the 800,000 bytes of the phone: header, two save slots, at 0x41A4 the directory, files;
* packs: a table of big-endian u32 places (entries and the end), then the entries; an empty entry is one the chapter does not have;
* directories of map and chip packs (``boot_data`` 9 and 12);
* ``boot_data.dat``: 22 places (21 sections and the end), then the sections.
"""
from __future__ import annotations

import io
import struct
import zipfile
import zlib
from collections import OrderedDict
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

#: iterations of zopfli for a scratchpad; 0 = zlib (fast, larger)
EFFORT = 0
DUMP, SIZE, DIRECTORY, SECTIONS = 64, 800_000, 16_804, 21


# ---------------------------------------------------------------- packs
def read_pack(b: bytes) -> List[bytes]:
    n = struct.unpack_from(">I", b, 0)[0] // 4
    at = struct.unpack_from(f">{n}I", b, 0)
    return [bytes(b[x:y]) for x, y in zip(at, at[1:])]


def write_pack(entries: Sequence[bytes]) -> bytes:
    at, places = 4 * (len(entries) + 1), []
    for e in entries:
        places.append(at)
        at += len(e)
    return struct.pack(f">{len(entries) + 1}I", *places, at) + b"".join(entries)


def read_groups(b: bytes, count: int) -> List[bytes]:
    """``bip.dat``, ``bsc.dat``, ``chara_set.dat``, ``snd.dat``: ``count`` places (and maybe the end), then the parts."""
    at = list(struct.unpack_from(f">{count}I", b, 0)) + [len(b)]
    return [bytes(b[x:y]) for x, y in zip(at, at[1:])]


def write_groups(parts: Sequence[bytes], end: bool) -> bytes:
    at, places = 4 * (len(parts) + end), []
    for e in parts:
        places.append(at)
        at += len(e)
    return struct.pack(f">{len(places) + end}I", *places, *([at] if end else [])) + b"".join(parts)


# ---------------------------------------------------------------- directories
def read_directory(b: bytes) -> Tuple[bytes, List[List[Tuple[int, int]]]]:
    """(the 8 bytes before, per pack [(number, size)])."""
    wc, wi, ws, packs = b[4:8]
    num = lambda p, k: int.from_bytes(b[p:p + k], "big")                                       # noqa: E731
    p, out = 8, []
    for _ in range(packs):
        n, p = num(p, wc), p + wc
        rows = []
        for _ in range(n):
            rows.append((num(p, wi), num(p + wi, ws)))
            p += wi + ws
        out.append(rows)
    return bytes(b[:8]), out


def write_directory(packs: Sequence[Sequence[Tuple[int, int]]], head: bytes = bytes([0, 0, 2, 0, 2, 2, 4, 0])) -> bytes:
    """Count and number in 2 bytes, size in 4, as in every dump."""
    out = bytearray(head[:4] + bytes([2, 2, 4, len(packs)]))
    for rows in packs:
        out += struct.pack(">H", len(rows)) + b"".join(struct.pack(">HI", n, s) for n, s in rows)
    return bytes(out)


# ---------------------------------------------------------------- boot_data
def read_boot(b: bytes) -> List[bytes]:
    at = struct.unpack_from(f">{SECTIONS + 1}I", b, 0)
    return [bytes(b[x:y]) for x, y in zip(at, at[1:])]


def write_boot(sections: Sequence[bytes]) -> bytes:
    if len(sections) != SECTIONS:
        raise ValueError(f"{len(sections)} sections, {SECTIONS} expected")
    return write_pack(sections)


# ---------------------------------------------------------------- scratchpad
def _deflate(b: bytes) -> bytes:
    """As small as we can: the developers' tool packed about 4 % better than zlib; zopfli reaches it when it is installed."""
    if EFFORT:
        try:
            import zopfli.zlib
            return zopfli.zlib.compress(b, numiterations=EFFORT)[2:-4]
        except ImportError:
            pass
    c = zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    return c.compress(b) + c.flush()


def _zip(b: bytes) -> bytes:
    """A zip with one member "0", written as in the dumps (sizes and check sum in the local header, no extras)."""
    body, check = _deflate(b), zlib.crc32(b)
    common = struct.pack("<HHHHIIIHH", 0, 8, 0, 0x3F05, check, len(body), len(b), 1, 0)           # flags, deflate, time, date
    local = b"PK\x03\x04" + struct.pack("<H", 20) + common + b"0" + body
    central = b"PK\x01\x02" + struct.pack("<HH", 20, 20) + common + struct.pack("<HHHII", 0, 0, 0, 32, 0) + b"0"
    return local + central + b"PK\x05\x06" + struct.pack("<HHHHIIH", 0, 0, 1, 1, len(central), len(local), 0)


def _unzip(b: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        return z.read(z.namelist()[0])


def read_scratchpad(raw: bytes) -> Tuple[bytes, "OrderedDict[str, bytes]"]:
    """(everything before the directory, {name: bytes}) of a dump."""
    d = raw[DUMP:]
    size, full = struct.unpack_from(">II", d, DIRECTORY)
    p = DIRECTORY + 9
    head = _unzip(d[p:p + size]) if d[DIRECTORY + 8] & 1 else d[p:p + size]
    n, base, files = struct.unpack_from(">H", head, 0)[0], p + size, OrderedDict()
    rows = [struct.unpack_from(">IIIB", head, 2 + 13 * i) for i in range(n)]
    for i, (name, at, length, packed) in enumerate(rows):
        stop, end = struct.unpack_from(">II", head, 2 + 13 * (i + 1))                             # behind the last row: both ends
        end += base
        key = head[name:stop].decode("ascii")
        files[key] = _unzip(d[base + at:end]) if packed & 1 else bytes(d[base + at:base + at + length])
    return bytes(raw[:DUMP + DIRECTORY]), files


def write_scratchpad(before: bytes, files: Mapping[str, bytes], packed_before: Optional[Mapping[str, bytes]] = None) -> Tuple[bytes, int]:
    """(a scratchpad, how many bytes it is over the phone's size). Smaller ones are filled up to 800,064 bytes."""
    names, bodies, at = b"", [], 0
    rows, table = [], 2 + 13 * len(files) + 8
    for name, b in sorted(files.items()):                                                       # the program searches by halves
        z = _zip(b)
        packed = len(z) < len(b)
        body = z if packed else bytes(b)
        rows.append((table + len(names), at, len(b), int(packed)))
        names += name.encode("ascii")
        bodies.append(body)
        at += len(body)
    head = struct.pack(">H", len(files)) + b"".join(struct.pack(">IIIB", *r) for r in rows) + struct.pack(">II", table + len(names), at) + names
    z = _zip(head)
    out = before[:DUMP + DIRECTORY] + struct.pack(">IIB", len(z), len(head), 1) + z + b"".join(bodies)
    over = len(out) - DUMP - SIZE
    return out + bytes(max(0, -over)), max(0, over)
