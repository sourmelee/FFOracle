"""Maps and sounds of an i-mode chapter that nobody dumped, read from what a shorter chapter left in the scratchpad.

The phone kept one chapter at a time in the same 800,000 bytes. The dump of Gladiators' Hall still holds the end of
"Finale: Part 1" (scenario 11): its last map pack and its sound file whole, and half of the map pack before them, whose
open bytes follow from the Android maps (``ffsentinel/tools/dimensions_lost.py``; needs the ``.obb``). The maps are shown
with the tile sheets of a loaded chapter that has tile sets 17 and 23 (chapters 1, 4 and 5)."""
from __future__ import annotations

import struct
from collections import OrderedDict
from typing import Dict, Iterator, Optional, Tuple

LABEL = "Finale 1 (recovered)"
FIGURES = "Recovered from FF5 Android"
TILESETS = {17, 23}
SECTIONS = 21
EMPTY_DIRECTORY = bytes([0, 0, 0, 0, 1, 1, 1, 0])


def _directory(records: Dict[int, bytes]) -> bytes:
    """boot_data section 9 for one pack that holds ``records`` in order."""
    rows = b"".join(struct.pack(">HI", number, len(b)) for number, b in records.items())
    return bytes([0, 0, 0, 0, 2, 2, 4, 1]) + struct.pack(">H", len(records)) + rows


def _with_sections(boot: Optional[bytes], new: Dict[int, bytes]) -> bytes:
    """A ``boot_data.dat`` with some sections replaced (all others from ``boot``, or empty)."""
    parts = []
    for i in range(SECTIONS):
        if i in new:
            parts.append(new[i])
        elif boot:
            a, e = struct.unpack_from(">2I", boot, 4 * i)
            parts.append(boot[a:e])
        else:
            parts.append(EMPTY_DIRECTORY if i == 12 else b"")
    offset, head = 4 * (SECTIONS + 1), []
    for part in parts:
        head.append(offset)
        offset += len(part)
    return struct.pack(f">{SECTIONS + 1}I", *head, offset) + b"".join(parts)


def _donor(slots) -> Optional[dict]:
    """A loaded chapter whose tile sheets the recovered maps use."""
    from .tables import parse_pack_directory
    for files in slots.values():
        if files and "boot_data.dat" in files:
            try:
                if TILESETS <= set(parse_pack_directory(files["boot_data.dat"], "chip_packs")):
                    return files
            except (ValueError, IndexError, struct.error):
                continue
    return None


def recover(path, obb_files=None, slots=()) -> Optional[OrderedDict]:
    """The files of the recovered chapter that the scratchpad at ``path`` holds, or ``None``."""
    from ..titles.ffsentinel import tool
    lost, dimensions = tool("dimensions_lost"), tool("dimensions")
    try:
        chapter = dimensions.Chapter(path)
        if len(chapter.left_over()) < 2:
            return None
        android = None
        if obb_files and "mpkh11.dat" in obb_files:
            android = dimensions.Android(files={n: b for n, b in obb_files.items() if n.startswith("mpk")})
        found = lost.Recovery(chapter, android)
        maps = found.maps()
    except (OSError, ValueError, KeyError, IndexError, StopIteration, struct.error):
        return None
    donor = _donor(dict(slots)) or {}
    files = OrderedDict((n, b) for n, b in donor.items() if n.startswith("cpk") or n == "capk.dat")
    files["boot_data.dat"] = _with_sections(donor.get("boot_data.dat"), {9: _directory(maps)})
    files["mpk0.dat"] = b"".join(maps.values())
    files["snd.dat"] = found.sounds
    return files


def chapter_slots(data) -> OrderedDict:
    """The loaded chapters of ``data`` and what could be recovered from them. Maps and Music use this; the tables of a
    recovered chapter are lost, so the Data Browser does not."""
    slots = OrderedDict(getattr(data, "sp_slots", None) or {})
    paths = getattr(data, "sp_paths", None) or {}
    obb = getattr(data, "obb_files", None)
    key = (tuple((s, str(paths.get(s)), id(f)) for s, f in slots.items() if f), id(obb) if obb else None)
    cached = getattr(data, "_recovered_chapters", None)
    if cached is None or cached[0] != key:
        found = None
        for slot, files in slots.items():
            if files and paths.get(slot) and "Gladiator" in str(slot) + str(paths[slot]):
                found = recover(paths[slot], obb, slots) or found
        cached = (key, found)
        try:
            data._recovered_chapters = cached
        except AttributeError:
            pass
    if cached[1]:
        slots[LABEL] = cached[1]
    return slots


def figures(data) -> Iterator[Tuple[str, str, bool, object, bytes]]:
    """Figures of Legends that no dumped chapter has, from the loaded archive of Final Fantasy V for Android.

    Yields (picture file, name, repaired, function that gives the image, bytes of the file): each as it was found, its last two rows of dots cut off,
    then with these rows as FFOracle proposes them. ``ffsentinel/tools/legends_figures.py`` says how far the proposal is supported."""
    from PIL import Image
    from ..titles.ffsentinel import tool
    files = (getattr(data, "titles", None) or {}).get("ff5-android")
    reader = tool("legends_figures")

    def draw(stem, repaired):
        source = files.image(stem)
        rows = reader.native(source.tobytes(), *source.size)
        rows = reader.repaired(rows) if repaired else reader.cell(rows)
        return Image.frombytes("RGBA", (reader.WIDE, reader.HIGH), reader.rgba(rows))

    for stem, (_number, name) in reader.LOST.items():
        raw = files.get(stem + ".dat") or files.get(stem + ".png") if files else None
        for repaired in (False, True) if raw else ():
            yield stem, name, repaired, (lambda s=stem, r=repaired: draw(s, r)), raw
