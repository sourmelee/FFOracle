"""Patches for cartridge files: IPS, BPS and UPS, as translations and other romhacks are passed round.

A patch is laid over a copy of the cartridge in memory; the user's file is never changed. ``read`` takes a patch file or a
.zip that holds one; ``apply`` returns the patched bytes. BPS and UPS name the check sum of the file they were made for
and of the result, and both are checked: a patch for another release is refused with a message that says so. IPS carries
no check, so any file takes it. Dumps of Super Famicom cartridges may begin with 512 bytes of a copier that a patch does
not count: such a patch is tried on the file without them, and the result gets them back. Nothing here needs Tk.
"""
from __future__ import annotations

import zipfile
import zlib
from pathlib import Path
from typing import Optional, Tuple

EXTENSIONS = (".ips", ".bps", ".ups")
MAGIC = {b"PATCH": "IPS", b"BPS1": "BPS", b"UPS1": "UPS"}
COPIER = 0x200


class PatchError(ValueError):
    """The patch cannot be read, or it was made for another file."""


def kind(blob: bytes) -> Optional[str]:
    """"IPS", "BPS" or "UPS" by the first bytes, else ``None``."""
    return next((name for magic, name in MAGIC.items() if blob[:len(magic)] == magic), None)


def is_patch(path) -> bool:
    """Is this a patch file, or a .zip with one inside? Only the name and the first bytes are looked at."""
    path = Path(path)
    try:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                return any(n.lower().endswith(EXTENSIONS) for n in z.namelist())
        if path.suffix.lower() not in EXTENSIONS:
            return False
        with open(path, "rb") as fh:
            return kind(fh.read(5)) is not None
    except (OSError, zipfile.BadZipFile):
        return False


def read(path) -> Tuple[str, bytes]:
    """(name, bytes) of a patch file, or of the one patch inside a .zip."""
    path = Path(path)
    if path.suffix.lower() != ".zip":
        return path.name, path.read_bytes()
    try:
        with zipfile.ZipFile(path) as z:
            inside = sorted(n for n in z.namelist() if n.lower().endswith(EXTENSIONS))
            if len(inside) != 1:
                raise PatchError(f"{path.name} holds {len(inside) or 'no'} patches" + (": unpack the one you want and choose it" if inside else " (.ips, .bps or .ups)"))
            return Path(inside[0]).name, z.read(inside[0])
    except zipfile.BadZipFile as exc:
        raise PatchError(f"{path.name} is not a .zip that can be read") from exc


def describe(blob: bytes) -> str:
    """A few words for the Sources page."""
    name = kind(blob)
    if name in ("BPS", "UPS"):
        return f"{name}, made for a file with check sum {int.from_bytes(blob[-12:-8], 'little'):08x}"
    return f"{name}, without a check of the file it is laid over" if name else "not a patch"


def apply(base: bytes, blob: bytes) -> bytes:
    """The patched copy of ``base``. Raises ``PatchError`` when the patch is broken or was made for another file."""
    name = kind(blob)
    if name is None:
        raise PatchError("not an IPS, BPS or UPS patch")
    if name == "IPS":
        return _ips(base, blob)
    made = _bps if name == "BPS" else _ups
    for head in (b"", base[:COPIER] if len(base) % 0x8000 == COPIER else None):      # as it is, then without the bytes of a copier
        if head is None:
            continue
        try:
            return head + made(base[len(head):], blob)
        except PatchError as exc:
            error = exc
    raise error


# ------------------------------------------------------------------ IPS
def _ips(base: bytes, blob: bytes) -> bytes:
    out, p = bytearray(base), 5
    while True:
        if p + 3 > len(blob):
            raise PatchError("the IPS patch ends without its mark")
        if blob[p:p + 3] == b"EOF":
            p += 3
            break
        at, size = int.from_bytes(blob[p:p + 3], "big"), int.from_bytes(blob[p + 3:p + 5], "big")
        p += 5
        if size:
            data = blob[p:p + size]
            p += size
        else:                                              # one byte, repeated
            size = int.from_bytes(blob[p:p + 2], "big")
            data = blob[p + 2:p + 3] * size
            p += 3
        if len(data) != size:
            raise PatchError("the IPS patch is cut short")
        if at > len(out):
            out += bytes(at - len(out))
        out[at:at + size] = data
    if len(blob) - p == 3:                                 # an addition of some tools: the length to cut the result to
        del out[int.from_bytes(blob[p:p + 3], "big"):]
    return bytes(out)


# ----------------------------------------------------------- BPS and UPS
def _number(blob: bytes, p: int) -> Tuple[int, int]:
    """(a number of varying length as both formats write it, the place behind it)"""
    value, shift = 0, 1
    while True:
        if p >= len(blob):
            raise PatchError("the patch is cut short")
        x = blob[p]
        p += 1
        value += (x & 0x7F) * shift
        if x & 0x80:
            return value, p
        shift <<= 7
        value += shift


def _sums(base: bytes, blob: bytes, name: str) -> Tuple[int, int]:
    """(check sum of the file the patch was made for, of the result); raises when the patch itself is damaged."""
    if len(blob) < 16:
        raise PatchError(f"the {name} patch is cut short")
    source, target, own = (int.from_bytes(blob[-12 + 4 * i:len(blob) - 8 + 4 * i], "little") for i in range(3))
    if zlib.crc32(blob[:-4]) != own:
        raise PatchError(f"the {name} patch is damaged: its own check sum does not fit")
    return source, target


def _bps(base: bytes, blob: bytes) -> bytes:
    source_sum, target_sum = _sums(base, blob, "BPS")
    source_size, p = _number(blob, 4)
    target_size, p = _number(blob, p)
    meta, p = _number(blob, p)
    p += meta
    if source_size != len(base) or zlib.crc32(base) != source_sum:
        raise PatchError(f"this BPS patch was made for another file: one of {source_size:,} bytes with check sum {source_sum:08x}; yours has {len(base):,} bytes and {zlib.crc32(base):08x}")
    out, source_at, target_at, end = bytearray(), 0, 0, len(blob) - 12
    while p < end:
        data, p = _number(blob, p)
        action, length = data & 3, (data >> 2) + 1
        if action == 0:                                    # the same bytes of the file
            out += base[len(out):len(out) + length]
        elif action == 1:                                  # bytes of the patch
            out += blob[p:p + length]
            p += length
        else:
            data, p = _number(blob, p)
            step = -(data >> 1) if data & 1 else data >> 1
            if action == 2:                                # bytes from another place of the file
                source_at += step
                out += base[source_at:source_at + length]
                source_at += length
            else:                                          # bytes of the result so far, which may reach into what is being written
                target_at += step
                if target_at < 0 or target_at >= len(out):
                    raise PatchError("the BPS patch copies from outside the result")
                for _ in range(length):
                    out.append(out[target_at])
                    target_at += 1
    if len(out) != target_size or zlib.crc32(out) != target_sum:
        raise PatchError("the BPS patch did not give the file it names: it is damaged")
    return bytes(out)


def _ups(base: bytes, blob: bytes) -> bytes:
    source_sum, target_sum = _sums(base, blob, "UPS")
    source_size, p = _number(blob, 4)
    target_size, p = _number(blob, p)
    if source_size != len(base) or zlib.crc32(base) != source_sum:
        raise PatchError(f"this UPS patch was made for another file: one of {source_size:,} bytes with check sum {source_sum:08x}; yours has {len(base):,} bytes and {zlib.crc32(base):08x}")
    out, at, end = bytearray(base[:target_size].ljust(target_size, b"\0")), 0, len(blob) - 12
    while p < end:
        skip, p = _number(blob, p)
        at += skip
        while p < end and blob[p]:
            if at < target_size:
                out[at] ^= blob[p]
            at += 1
            p += 1
        at += 1
        p += 1
    if zlib.crc32(out) != target_sum:
        raise PatchError("the UPS patch did not give the file it names: it is damaged")
    return bytes(out)
