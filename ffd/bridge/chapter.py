"""A phone chapter from Android's data: the nine chapters of Final Fantasy Legends that nobody dumped.

What comes from where, best first:

1. the phone itself: tables, common events, pictures, effects and songs that a dumped chapter has; for the first part of the Finale
   the 28 maps and the sounds that the Gladiators' Hall dump kept; the Japanese dialogue of every chapter, which the Android archive
   still carries (``message.dat``);
2. Android's record, converted (maps, events, formations, battle scripts, monsters, field animations);
3. pictures that were approved for the opposite direction, at half size;
4. a placeholder that is meant to be seen.

:class:`Sources` holds the files, :func:`build` returns the files of a chapter and a :class:`Built` report. ``values`` chooses whose
numbers fill the tables (``ffd.bridge.tables``).
"""
from __future__ import annotations

import re
import struct
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from PIL import Image

from ..effects.archive import AnmRecord
from ..events.layouts import LAYOUTS
from ..mobile import anim as mobile_anim
from ..ports import phone_style
from . import art, effects, ends, maps, packs, tables, twins
from .records import AndroidMap, Event, PhoneMap
from .scripts import NOTHING, Report

#: scenario -> name; the phone's own table (section 0) has 16
LOST = {2: "Dragoon", 6: "Memorist", 7: "Dancer", 8: "Paladin", 9: "Ninja", 10: "Dusk", 11: "Finale 1", 12: "Finale 2", 14: "Ending"}
DUMPED = {0: "Chapter1", 3: "Chapter3", 4: "Chapter4", 5: "Chapter5", 15: "ChapterGladiatorHall"}
#: the dumps from the newest to the oldest version (``ver_debug.txt``; the Prologue has none and older tables)
NEWEST = (15, 4, 5, 3, 0)
#: the save slots in a dump: from 128 bytes into the phone's memory up to the directory
SAVES, SAVES_END = packs.DUMP + 128, packs.DUMP + packs.DIRECTORY
MAP_PACK, CHIP_PACK = 140 * 1024, 120 * 1024                 # the largest packs of the dumps come close to these
COMMON = 10000
#: job sheets 30-39 are in every dump; of 40-49 a chapter of one side has only that side's four: even numbers light, odd ones dark
JOB_SHEETS = {g: set(range(30, 40)) | (set(range(40 + g % 2, 48, 2)) if 2 <= g <= 9 else set(range(40, 50))) for g in range(16)}
MISSING_SONGS = {9, 10, 14, 15, 20}
NO_NAME = "名称未設定"                           # "no name set": Android's text for maps that the phone leaves without
TEXT_SECTION, NAME_SECTION = 4, 11
#: banks of battle effects that actions name, and the plain hit that stands in for the ones that only lost chapters had
DARK_TITLE = 3
ACTION_BANKS, HIT = (1, 4), (4, 0)
#: title effect (bank 7) of the second and third title picture: one layer with a picture of
#: img_etc.dat (number behind the mark) and its rectangle (width before the end mark, 18 high); all alike but for these two
TITLE_BANK, TITLE_SIZE, TITLE_MARK, TITLE_END = 7, 42, b"\x01\x00\x30", b"\x12\x00\x01\x00\x02"
FADING_SIZE = 53                               # the same picture coming up in 20 frames; its number is one higher, the opening shows it
#: Bank 7 is not numbered alike: Android set the titles anew for five languages. The numbers below 71 that mean the same there, the first
#: of the free numbers for the others, the Japanese title pictures, and the maps of dumps whose opening shows titles (light, dark)
SAME_TITLES, OTHER_TITLES = {0, 1, 2, 3, 11, 43, 44, 45}, 160
ANDROID_TITLES = {15, 20, 25, *range(89, 129, 5)}
OPENINGS = ((4, 208), (5, 14))
#: pictures of titles that a dump has but no effect of a dump uses for the chapter: scenario -> entry of img_etc.dat
TITLE_PICTURES = {8: 22, 12: 30}


class Sources:
    """``dumps``: {scenario: (bytes before the directory, files)}; ``android``: files of the archive; ``approved``: a function
    (family, number, palette) -> picture in Android's size, or None. ``pictures``: accepted pictures in the phone's size."""

    def __init__(self, dumps: Mapping[int, Tuple[bytes, Mapping[str, bytes]]], android: Mapping[str, bytes],
                 approved: Optional[Callable[[str, int, int], Optional[Image.Image]]] = None, recovered: Optional[Mapping[int, Mapping[str, bytes]]] = None,
                 songs: Optional[Mapping[int, bytes]] = None, titles: Optional[Mapping[int, Image.Image]] = None,
                 pictures: Optional[Mapping[Tuple[str, int, int], Image.Image]] = None, missing: str = "stand-in"):
        if missing not in ("stand-in", "placeholder"):
            raise ValueError(f"missing art: {missing}")
        self.missing = missing
        self.world = True                                                                          # keep the ways between chapters that the Finale's world needs
        self._places: Dict[Tuple[int, int], Optional[maps.Place]] = {}
        self._ways: Dict[int, tuple] = {}
        self._added = self._sheet_tiles = None
        self.before = {g: b for g, (b, _f) in dumps.items()}
        self.phone = {g: f for g, (_b, f) in dumps.items()}
        self.android, self.approved, self.recovered = android, approved or (lambda *a: None), dict(recovered or {})
        self.draft = lambda *a: None                                                             # drawings from the phone's art that nobody has approved yet
        self.songs, self.titles = dict(songs or {}), dict(titles or {})
        self._workshop: Optional[effects.Workshop] = None
        self.plain_hits = False                                                                    # battle effects that no dump has: a plain hit, for smaller files
        self.pictures = dict(pictures or {})
        self.order = [g for g in NEWEST if g in self.phone]
        self.boot = {g: packs.read_boot(f["boot_data.dat"]) for g, f in self.phone.items()}
        self.tables = tables.android_sections(android["boot_data.dat"])
        self._known = self._names = self._animations = self._stand_ins = None
        self._written: Dict[bytes, bytes] = {}

    # ---- maps
    def phone_maps(self, scenario: int) -> Dict[int, PhoneMap]:
        files = self.phone.get(scenario) or self.recovered.get(scenario) or {}
        if "boot_data.dat" not in files:
            return {}
        out = {}
        for k, rows in enumerate(packs.read_directory(packs.read_boot(files["boot_data.dat"])[9])[1]):
            at, blob = 0, files.get(f"mpk{k}.dat", b"")
            for number, size in rows:
                if size and at + size <= len(blob):
                    try:
                        out[number] = PhoneMap.read(blob[at:at + size])
                    except (ValueError, IndexError, struct.error):                              # a recovered record with holes
                        pass
                at += size
        return out

    def android_maps(self, scenario: int) -> Dict[int, AndroidMap]:
        out = {}
        for k, rows in enumerate(packs.read_directory(self.android[f"mpkh{scenario}.dat"])[1]):
            at, blob = 0, self.android[f"mpk{scenario}_{k}.dat"]
            for number, size in rows:
                if size:
                    out[number] = AndroidMap.read(blob[at:at + size])
                at += size
        return out

    def place(self, scenario: int, number: int) -> Optional[maps.Place]:
        """Where the phone's cells of a map lie in Android's, for any chapter."""
        key = scenario, number
        if key not in self._places:
            if scenario not in self._ways:
                ours = self.phone_maps(scenario)
                self._ways[scenario] = ours, self.android_maps(scenario) if f"mpkh{scenario}.dat" in self.android else {}
            ours, theirs = self._ways[scenario]
            m, a, got = ours.get(number), theirs.get(number), None
            if a is not None and a.layers and a.layers[0].cells and number != COMMON:
                if m is not None and m.cells[0]:
                    got = twins.place(m, a, "recovered" if scenario in self.recovered else "dump")
                    moved = twins.by_ways(ours, theirs, number) if (m.width, m.height) != (a.width, a.height) else None
                    if moved and any(moved) and not got.sure:                                                   # neither its picture nor its events tell: its doors do
                        got = maps.Place(*moved, m.width, m.height, got.source)
                else:
                    f = self.known().twin(a)
                    got = f[5] if f else None
            self._places[key] = None if a is not None and maps.another_room(a, got) else got
        return self._places[key]

    def known(self) -> twins.Known:
        if self._known is None:
            rows = []
            for g in self.phone:
                theirs = self.android_maps(g)
                rows += [(g, n, p, theirs[n]) for n, p in self.phone_maps(g).items() if n in theirs and n < COMMON]
            self._known = twins.Known(rows)
        return self._known

    # ---- names and texts
    def map_name(self, number: int) -> bytes:
        if self._names is None:
            self._names = [r[0] for r in system_texts(self.android["system_message.dat"], NAME_SECTION)]
            for g in self.order:                                                              # as a dump writes the same name
                for m in self.phone_maps(g).values():
                    self._written.setdefault(m.name.replace(b"\n", b""), m.name)
        if not 0 <= number < len(self._names):
            return b""
        name = wrap_name(self._names[number])
        return self._written.get(name.replace(b"\n", b""), name)

    def messages(self, scenario: int, report: Report) -> List[Tuple[str, str]]:
        old = old_messages(self.android["message.dat"], scenario)
        new = android_messages(self.android[f"msg{scenario}.dat"])
        if len(new) > len(old):
            report["messages that only Android has"] += sum(1 for r in new[len(old):] if r[0])
            old = old + new[len(old):]
        return old

    # ---- packs, merged over the dumps
    def merged(self, name: str, leftovers: bool = True) -> List[bytes]:
        """Entry by entry the newest dump that has it (then the last phone file that Android kept)."""
        out: List[bytes] = []
        files = [self.phone[g][name] for g in self.order if name in self.phone[g]]
        if leftovers and name in self.android:
            files.append(self.android[name])
        for b in files:
            for i, e in enumerate(packs.read_pack(b)):
                while len(out) <= i:
                    out.append(b"")
                out[i] = out[i] or e
        return out

    def common(self, name: str) -> Set[int]:
        """Entries that every dump of the last version has: the program itself uses them."""
        sets = [{i for i, e in enumerate(packs.read_pack(self.phone[g][name])) if e} for g in self.order if g]
        return set.intersection(*sets) if sets else set()

    def merged_banks(self, name: str) -> List[List[bytes]]:
        out: List[List[bytes]] = []
        for g in self.order:
            for k, bank in enumerate(packs.read_pack(self.phone[g][name])):
                while len(out) <= k:
                    out.append([])
                for i, e in enumerate(packs.read_pack(bank) if len(bank) >= 4 else []):
                    while len(out[k]) <= i:
                        out[k].append(b"")
                    out[k][i] = out[k][i] or e
        return out

    def workshop(self) -> effects.Workshop:
        """Android's effects for the phone, made once for all chapters that look into the dumps in the same order."""
        if self._workshop is None:
            self._workshop = effects.Workshop(self.android, self.merged_banks("btlanm.dat"), self.merged_banks("bip.dat"))
        return self._workshop

    def sounds(self, scenario: int) -> List[List[bytes]]:
        out: List[List[bytes]] = [[], [], []]
        files = [self.recovered.get(scenario)] + [self.phone[g] for g in self.order] + [self.recovered[g] for g in self.recovered if g != scenario]
        for f in files:
            if f and "snd.dat" in f:
                for k, bank in enumerate(read_sounds(f["snd.dat"])):
                    for i, e in enumerate(bank):
                        while len(out[k]) <= i:
                            out[k].append(b"")
                        out[k][i] = out[k][i] or e
        for i, e in self.songs.items():
            while len(out[0]) <= i:
                out[0].append(b"")
            out[0][i] = out[0][i] or e
        return out

    def styled(self, kind: str, model: int, palette: int) -> Optional[Image.Image]:
        """A stand-in on Android's canvas in the phone's big pixels and few colours (:mod:`ffd.ports.phone_style`), where ``missing`` is
        ``stand-in``. It is not approved art and is listed as a stand-in."""
        if self.missing != "stand-in":
            return None
        wanted = _android_picture(self, f"{kind}{model}_{palette}")
        if wanted is None:
            return None
        import numpy as np
        read = lambda im: np.asarray(im.convert("RGBA"))                                         # noqa: E731
        others = []
        for k in range(8):
            own = self.approved(kind, model, k) if k != palette else None
            same = _android_picture(self, f"{kind}{model}_{k}") if own is not None else None
            if same is not None:
                others.append((lambda own=own: read(own), lambda same=same: read(same)))
        got = phone_style.one(kind, read(wanted), others)[0]
        return wanted.convert("RGBA") if got is None else Image.fromarray(got)

    def tile_sheets(self) -> Dict[int, Tuple[bytes, bytes]]:
        """{sheet: (picture entry, chip record)} of all dumps."""
        out = {}
        for g in self.order:
            files = self.phone[g]
            chips = read_chips(files["capk.dat"])
            for k, rows in enumerate(packs.read_directory(self.boot[g][12])[1]):
                at = 0
                for number, size in rows:
                    if size:
                        entry = bytes(files[f"cpk{k}.dat"][at:at + size])
                        if number not in out or len(packs.read_pack(entry)) > len(packs.read_pack(out[number][0])):
                            out[number] = entry, chips.get(number, b"")                      # the one with the most palettes
                    at += size
        return out

    def added_tiles(self) -> Dict[int, Set[int]]:
        """{sheet: tiles that Android's artists drew into empty places of the phone's sheet}."""
        if self._added is None:
            self._added, ours, theirs = {}, {}, {}
            for sheet, (entry, _chips) in self.tile_sheets().items():
                android = _android_picture(self, f"mc{sheet}_0")
                if android is None:
                    continue
                ours[sheet] = _tiles(_canvas(_entry_picture(packs.read_pack(entry), 0), (256, 256)))
                theirs[sheet] = _tiles(android.convert("RGBA").resize((256, 256), Image.NEAREST))
                self._added[sheet] = {t for t in range(256) if _drawn(ours[sheet][t]) < 5 and _drawn(theirs[sheet][t]) > 38}
            self._sheet_tiles = ours, theirs
        return self._added

    def stand_ins(self) -> Dict[Tuple[int, int], Optional[int]]:
        """{(sheet, tile): the phone's tile} for tiles that Android's artists drew into empty places of a sheet. Maps of both versions
        tell what stood there before (0 or another sheet: None = nothing); where none does, a sheet with the same arrangement, then the
        tile of the sheet that looks most like it."""
        if self._stand_ins is None:
            empty, ours, theirs = self.added_tiles(), *self._sheet_tiles
            seen: Dict[Tuple[int, int], Counter] = defaultdict(Counter)
            for rows in self.known().maps.values():
                for _chapter, _number, p, a in rows:
                    here = twins.place(p, a)
                    for k in (0, 1):
                        if not p.cells[k] or not a.layers[k].cells:
                            continue
                        for i, v in enumerate(a.layers[k].cells):
                            if v and v < 512 and v & 255 in empty.get(p.tilesets[v >> 8], ()):
                                x, y = i % a.width - here.dx, i // a.width - here.dy
                                if 0 <= x < p.width and 0 <= y < p.height:
                                    u = p.cells[k][y * p.width + x]
                                    seen[p.tilesets[v >> 8], v & 255][u & 255 if u and u >> 8 == v >> 8 else None] += 1
            self._stand_ins = {}
            for sheet, tiles in empty.items():
                for t in tiles:
                    votes = seen.get((sheet, t))
                    if not votes:
                        votes = next((c for (other, tile), c in sorted(seen.items(), key=lambda q: -sum(q[1].values()))
                                      if tile == t and other != sheet and None not in c and _alike(theirs[sheet], theirs[other])), None)
                    if votes:
                        self._stand_ins[sheet, t] = votes.most_common(1)[0][0]
                    else:
                        self._stand_ins[sheet, t] = min((n for n in range(256) if _drawn(ours[sheet][n]) >= 5), key=lambda n: _distance(ours[sheet][n], theirs[sheet][t]), default=None)
        return self._stand_ins

    def animations(self) -> List[Tuple[bytes, Optional[bytes]]]:
        """Section 19 entry by entry with Android's record of the same number."""
        if self._animations is None:
            ours: List[bytes] = []
            for g in self.order:
                for i, e in enumerate(packs.read_pack(self.boot[g][19])):
                    while len(ours) <= i:
                        ours.append(b"")
                    ours[i] = ours[i] or e
            b = self.android["field_anm.dat"]
            n = struct.unpack_from("<I", b, 0)[0]
            at = struct.unpack_from(f"<{n}I", b, 4) + (len(b),)
            theirs = [bytes(b[x:y]) for x, y in zip(at, at[1:])]
            self._animations = [(ours[i] if i < len(ours) else b"", theirs[i] if i < n else None) for i in range(max(len(ours), n))]
        return self._animations


# ---------------------------------------------------------------- tiles
def _tiles(im: Image.Image) -> List[bytes]:
    return [im.crop((t % 16 * 16, t // 16 * 16, t % 16 * 16 + 16, t // 16 * 16 + 16)).tobytes() for t in range(256)]


def _drawn(tile: bytes) -> int:
    """Dots that are neither transparent nor black."""
    return sum(1 for i in range(0, 1024, 4) if tile[i + 3] > 128 and max(tile[i:i + 3]) > 8)


def _distance(a: bytes, b: bytes) -> int:
    return sum(sum(abs(a[i + k] - b[i + k]) for k in range(3)) + 3 * abs(a[i + 3] - b[i + 3]) for i in range(0, 1024, 4))


def _alike(a: Sequence[bytes], b: Sequence[bytes]) -> bool:
    """Two sheets with the same arrangement in other colours: the same tiles have holes, and the same number of colours."""
    alpha = lambda t: bytes(255 * (t[i] > 128) for i in range(3, 1024, 4))                         # noqa: E731
    return sum(alpha(x) == alpha(y) for x, y in zip(a, b)) >= 230


# ---------------------------------------------------------------- small readers
def system_texts(b: bytes, section: int) -> List[List[str]]:
    """A section (counted from 1) of ``system_message.dat``: per record six languages (u16 length, UTF-8, 0)."""
    at = struct.unpack_from("<I", b, 4 * section)[0]
    n, p, out = struct.unpack_from(">H", b, at)[0], at + 2, []
    for _ in range(n):
        row = []
        for _ in range(6):
            k = struct.unpack_from(">H", b, p)[0]
            row.append(b[p + 2:p + 2 + k].decode("utf-8"))
            p += 3 + k
        out.append(row)
    return out


def old_messages(b: bytes, scenario: int) -> List[Tuple[str, str]]:
    n = struct.unpack_from("<I", b, 0)[0]
    at = struct.unpack_from(f"<{n}I", b, 4) + (len(b),)
    b = b[at[scenario]:at[scenario + 1]]
    count, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(count):
        row = []
        for _ in range(2):
            row.append(b[p + 1:p + 1 + b[p]].decode("cp932", "replace"))
            p += 1 + b[p]
        out.append((row[0], row[1]))
    return out


def android_messages(b: bytes) -> List[Tuple[str, str]]:
    """The Japanese text and speaker of ``msg{n}.dat`` (12 texts per message)."""
    n, p, out = struct.unpack_from(">H", b, 0)[0], 2, []
    for _ in range(n):
        row = []
        for _ in range(12):
            k = struct.unpack_from(">H", b, p)[0]
            row.append(b[p + 2:p + 2 + k])
            p += 3 + k
        out.append((row[0].decode("utf-8"), row[1].decode("utf-8")))
    return out


def _kind(c: str) -> int:
    return 0 if "\u3040" <= c <= "\u309f" else 1 if "\u30a0" <= c <= "\u30ff" else 2 if "\u4e00" <= c <= "\u9fff" else 3


def wrap_name(text: str) -> bytes:
    """A map's name as the phone stores it: at most seven full-width letters a line. The developers broke a line behind the first
    space (not before a mere floor number that still fits), else behind の or where the script changes."""
    if text == NO_NAME:
        return b""
    rows = []
    for row in text.replace("\\n", "\n").split("\n"):
        first = row.find("\u3000") + 1
        floor = first and all(c in "０１２３４５６７８９ＢＦ" for c in row[first:])
        if 1 < first <= 8 and len(row) >= 6 and not (floor and len(row) <= 7):
            rows.append(row[:first])
            row = row[first:]
        while len(row.encode("cp932", "replace")) > 14:
            places = range(min(7, len(row) - 1), 1, -1)
            k = next((k for k in places if row[k - 1] == "\u306e"), 0) or next((k for k in places if row[k - 1] == "\u3000"), 0) or next(
                (k for k in places if _kind(row[k - 1]) != _kind(row[k]) and _kind(row[k - 1]) != 3), 0) or 7
            rows.append(row[:k])
            row = row[k:]
        rows.append(row)
    return "\n".join(rows).encode("cp932", "replace")


def read_sounds(b: bytes) -> List[List[bytes]]:
    out = []
    for bank in packs.read_groups(b, 4)[:3]:
        n = struct.unpack_from(">H", bank, 0)[0]
        at = struct.unpack_from(f">{n + 1}I", bank, 2)
        out.append([bytes(bank[x:y]) for x, y in zip(at, at[1:])])
    return out


def write_sounds(banks: Sequence[Sequence[bytes]]) -> bytes:
    parts = []
    for bank in banks:
        at, places = 2 + 4 * (len(bank) + 1), []
        for e in bank:
            places.append(at)
            at += len(e)
        parts.append(struct.pack(f">H{len(bank) + 1}I", len(bank), *places, at) + b"".join(bank))
    return packs.write_groups(parts, True)


def read_chips(b: bytes, android: bool = False) -> Dict[int, bytes]:
    """``capk.dat``: a table of places, per sheet u16 count, 7 bytes per tile and 2 bytes. Android: little-endian, after a count."""
    out, k, first = {}, 0, len(b)
    while 4 * (k + android) + 4 <= first:
        at = struct.unpack_from("<I" if android else ">I", b, 4 * (k + android))[0]
        if at and at < len(b):
            first = min(first, at)
            n = struct.unpack_from(">H", b, at)[0]
            if at + 4 + 7 * n <= len(b):
                out[k] = bytes(b[at:at + 4 + 7 * n])
        k += 1
    return out


def write_chips(rows: Mapping[int, bytes], count: int) -> bytes:
    out, table, at = b"", [], 4 * count
    for k in range(count):
        table.append(at)
        out += rows.get(k, b"")
        at += len(rows.get(k, b""))
    return struct.pack(f">{count}I", *table) + out


# ---------------------------------------------------------------- scripts
#: what variables of bank 5 hold that no phone has: 4 the language (0 = Japanese), the others belong to Android's episode menu
CONSTANT_BANK, PAGE_REGISTER, PAGED, IMMEDIATE = 5, 2, (1, 3, 4), (9, 10)
COMPARE = {0: int.__eq__, 1: int.__ne__, 2: int.__gt__, 3: int.__lt__, 4: int.__ge__, 5: int.__le__, 8: int.__ne__}


#: The card game of map 9999 (Dancer) clears its thirteen counters, variables 3:11 to 3:23, but asks for ``2:[2:26] < 23`` where ``2:26 < 23`` is
#: meant, and so writes up to 3:26. Android has room there; the phone's bank 3 ends at 23 and its program would stop.
SLIP = bytes.fromhex("3d0401030000000200 00001a040a00000000000000170003")
SLIP_MENDED = SLIP[:1] + b"\0" + SLIP[2:]


def flag_page(sections: Mapping[int, bytes], scenario: int) -> int:
    """Which of the six pages of flag and variable banks 1, 3 and 4 a scenario uses on Android: 0 Dawn, 1 the chapters of light, 2 of
    darkness, 3 Dusk, 4 the Finale and what follows (the u8 behind the scenario's flags, ``LoadStoryGameData`` -> FieldClass+0xe470)."""
    from ..mobile.tables import parse_chapters
    rows = [sections.get(k, b"") for k in range(packs.SECTIONS)]
    return parse_chapters(packs.write_boot(rows))[scenario]["v936"]


def _title_numbers(sections: Mapping[int, bytes], scenario: int) -> List[int]:
    """The three title effects of a chapter; the first is 1 on a white ground, 3 (``DARK_TITLE``) on a dark one."""
    from ..mobile.tables import parse_chapters
    detail = parse_chapters(packs.write_boot([sections.get(k, b"") for k in range(packs.SECTIONS)]))[scenario]["detail"]
    return [detail[f"v940[{k}]"] for k in range(3)]


NO_SHIPS = bytes.fromhex("0400000000040001")                      # flag 0:4 = 1


def fold(commands: List[bytes], report: Report, page: int = -1, closed: bool = False, keep: Iterable[int] = ()) -> List[bytes]:
    """Conditions on variables that only Android's program sets, decided once: true = go on, false = jump. ``closed``: so is flag 5:10,
    which opens the world of the Finale in earlier chapters; no script of the three dumps asks for it. Android's scripts also turn
    to the flags of other chapters (variable 5:2 = page); a phone has only its own chapter's, so there everything is still 0 and what
    is written goes nowhere. ``keep``: lines that stay (:func:`ends.doors`)."""
    out, now = [], page
    s16 = lambda b, p: int.from_bytes(b[p:p + 2], "big", signed=True)                             # noqa: E731
    s32 = lambda b, p: int.from_bytes(b[p:p + 4], "big", signed=True)                             # noqa: E731
    for i, c in enumerate(commands):
        if i in keep:
            out.append(c)
            continue
        elsewhere = now != page
        if c and c[0] == 3 and len(c) == 17 and c[4] == CONSTANT_BANK:
            if s16(c, 5) == PAGE_REGISTER and not c[2]:
                now = page if s32(c, 13) in (255, page) else s32(c, 13)
            if s16(c, 5) >= 2:                                                                    # the phone has only 5:0 and 5:1
                c = NOTHING
        elif c.startswith(SLIP):
            c = SLIP_MENDED + c[len(SLIP):]
            report["a slip of Android's scripts mended, the phone would stop there"] += 1
        elif elsewhere and c and (c[0] == 3 and len(c) == 17 and c[4] in PAGED or c[0] == 4 and len(c) >= 4 and c[3] in PAGED):
            report["flags of other chapters, not on a phone"] += 1
            c = NOTHING
        elif c and c[0] == 0x3D and len(c) == 26 and not c[1]:
            left, right = c[3:12], c[13:22]
            unknown = left[0] == 3 and s16(left, 3) == CONSTANT_BANK or elsewhere and left[0] in (1, 3) and s16(left, 3) in PAGED \
                or closed and left[0] == 1 and s16(left, 3) == CONSTANT_BANK and s32(left, 5) == ends.OPEN_WORLD
            operator = s16(c, 22)
            constant = s32(right, 5) if right[0] in IMMEDIATE else int(s32(right, 5) != 0) if right[0] == 2 else None
            if unknown and constant is not None and operator in COMPARE:
                report["conditions on Android's own variables, decided"] += 1
                c = NOTHING if COMPARE[operator](0, constant) else b"\x3f" + c[24:26]
        out.append(c)
    return out


def _renumber(commands: List[bytes], change: Mapping[str, Mapping[int, int]]) -> List[bytes]:
    out = []
    for c in commands:
        layout = LAYOUTS.get(c[0]) if c else None
        for v in layout.variants if layout else ():
            if len(c) != v.length:
                continue
            for f in v.fields:
                table = change.get(f.reference)
                if table and f.offset + f.size <= len(c):
                    old = int.from_bytes(c[f.offset:f.offset + f.size], "big")
                    if old in table:
                        c = c[:f.offset] + table[old].to_bytes(f.size, "big") + c[f.offset + f.size:]
        out.append(c)
    return out


def _uses(events) -> Dict[str, Set[int]]:
    """Characters, jobs, songs and effects that commands name."""
    out: Dict[str, Set[int]] = defaultdict(set)
    for e in events:
        for c in e.commands:
            layout = LAYOUTS.get(c[0]) if c else None
            for v in layout.variants if layout else ():
                if len(c) == v.length:
                    for f in v.fields:
                        if f.reference and f.offset + f.size <= len(c):
                            out[f.reference].add(int.from_bytes(c[f.offset:f.offset + f.size], "big", signed=f.signed))
    return out


# ---------------------------------------------------------------- the chapter
@dataclass
class Built:
    scenario: int
    files: "OrderedDict[str, bytes]" = field(default_factory=OrderedDict)
    report: Report = field(default_factory=Report)
    maps: Dict[int, str] = field(default_factory=dict)             # map -> where its size and cells come from
    placeholders: Dict[str, List] = field(default_factory=lambda: defaultdict(list))
    stand_ins: Dict[str, List] = field(default_factory=lambda: defaultdict(list))         # Android's picture in the phone's style, not yet approved
    approved: Dict[str, List] = field(default_factory=lambda: defaultdict(list))
    missing: Dict[str, List] = field(default_factory=lambda: defaultdict(list))
    end: Optional[int] = None                                      # the map that saves at the end of the chapter


def _chunks(rows: Sequence[Tuple[int, bytes]], limit: int) -> List[List[Tuple[int, bytes]]]:
    out, size = [[]], 0
    for number, b in rows:
        if out[-1] and size + len(b) > limit:
            out.append([])
            size = 0
        out[-1].append((number, b))
        size += len(b)
    return out


def _shows(c: bytes) -> int:
    """The number of the title effect that a command starts, or -1."""
    return c[2] if c and c[0] == 0x25 and len(c) > 3 and c[1] == TITLE_BANK else -1


def _title_effects(s: Sources, m: PhoneMap, theirs: AndroidMap, scenario: int, report: Report):
    """Titles as on the phone: the opening of a chapter shows the logo, the part and the name of the chapter, as the openings of the dumps
    do; pictures for other languages go; what else Android numbers anew gets a number that no phone effect has."""
    for e in m.events:
        for i, c in enumerate(e.commands):
            before = e.commands[i - 1] if i else b""
            if _shows(c) >= 0 and before[:1] == b"\x3f" and int.from_bytes(before[1:3], "big") > i:
                e.commands[i] = NOTHING                                                   # jumped over: another language
                report["title pictures of other languages"] += 1
    if any(_shows(c) in ANDROID_TITLES for e in theirs.events for c in e.commands):
        ids = _title_numbers(dict(enumerate(s.boot[s.order[0]])), scenario)
        chapter, number = OPENINGS[ids[0] == DARK_TITLE]
        model = s.phone_maps(chapter).get(number) if chapter in s.boot else None                  # that dump may be left out
        like = _title_numbers(dict(enumerate(s.boot[chapter])), chapter) if model else ()
        body = next((e.commands for e in model.events if any(_shows(c) == like[1] + 1 for c in e.commands)), None) if model else None
        for e in m.events if body else ():
            start = next((i for i in range(len(e.commands) - 1) if e.commands[i][:1] == b"\x2a" and e.commands[i + 1] == b"\x32\x14"), None)
            stop = max((i for i, c in enumerate(e.commands) if c == b"\x32\x0f"), default=-1)
            if start is None or stop < start:
                continue
            first = next(i for i, c in enumerate(body) if c == b"\x32\x1e")
            last = max(i for i, c in enumerate(body) if c == b"\x32\x0f")
            shown = {like[0]: ids[0], like[1] + 1: ids[1] + 1, like[2] + 1: ids[2] + 1}
            new = [c[:2] + bytes([shown[_shows(c)]]) + c[3:] if _shows(c) in shown else c for c in body[first:last + 1]]
            if not ids[2]:                                                                            # one title only: out after it
                turn = next(i for i, c in enumerate(new) if c[:1] == b"\x26")
                back = max(i for i, c in enumerate(new) if c[:1] == b"\x2a")
                new = new[:turn - 1] + new[back:]
            if len(new) > stop + 1 - start:
                e.commands[start:stop + 1] = new
            else:                                                                                  # jumps name lines, so the others keep theirs
                e.commands[start:stop + 1] = new + [NOTHING] * (stop + 1 - start - len(new))
            report["openings shown as on the phone"] += 1
            for other in m.events:
                other.commands = [NOTHING if _shows(c) in ANDROID_TITLES else c for c in other.commands]
    for e in m.events:
        for i, c in enumerate(e.commands):
            n = _shows(c)
            if n == 5 and not scenario:                                                               # the prologue
                e.commands[i] = c[:2] + b"\x08" + c[3:]
            elif n >= 0 and n not in SAME_TITLES and n < 71 and n not in _phone_titles(s, scenario):
                e.commands[i] = c[:2] + bytes([n + OTHER_TITLES]) + c[3:]


def _phone_titles(s: Sources, scenario: int) -> Set[int]:
    ids = _title_numbers(dict(enumerate(s.boot[s.order[0]])), scenario)
    return {i + k for i in ids if i for k in (0, 1)} | {18, 33, 34}


def _no_ships(m: PhoneMap, report: Report):
    """A scene that turns on the look of the world map (0x64, bit 2048) in a hall also wakes the common event of the ships (267), for
    which events 1 to 5 are ships. In the last hall five people stand there: the confirm key put the player aboard one of them, for good.
    The event is told what it finds out for itself on every other map: no ships here (flag 0:4)."""
    if m.flags & maps.WORLD3D:                                                                     # a flight shown on a world map: the same loop asks events
        for number in sorted({1, 2, 3, 4, 5} - {e.number for e in m.events}):                          # 1 to 5 whether they are there, and the phone stops at a missing number
            report["ships that a scene on a world map does not have, as events that never appear"] += 1
            m.events.append(Event(number.to_bytes(2, "big") + b"\xff\xff\x01\x01\x01\x01\0" + b"\x01\0\0\0\x01" + b"\x01\0\0\0\0" + bytes(41), []))
    if m.flags & maps.WORLD3D or any(e.number in range(1, 6) and e.head[8] == 8 for e in m.events):
        return
    for e in m.events:
        if any(len(c) == 5 and c[0] == 0x64 and c[2] & 16 and int.from_bytes(c[3:5], "big") & 2048 for c in e.commands):
            report["scenes in the look of the world map without its ships"] += 1
            k = 0
            while k < len(e.commands):                                                             # after each scene that it calls: the common events clear the flag when a map begins
                if e.commands[k][:1] == b"\x66":
                    e.commands = ends.insert(e.commands, k + 1, [NO_SHIPS])
                    k += 1
                k += 1


def build_maps(s: Sources, scenario: int, built: Built, ledger=None, without=()) -> Tuple[Dict[int, PhoneMap], Dict[int, AndroidMap]]:
    theirs = {n: a for n, a in s.android_maps(scenario).items() if n != COMMON}
    kept = s.phone_maps(scenario) if scenario in s.recovered or scenario in s.phone else {}
    found = {n: s.known().twin(a, without) if a.layers and a.layers[0].cells else None for n, a in theirs.items()}
    for n, f in found.items():
        if f and (maps.another_room(theirs[n], f[5]) or n in kept and s.place(scenario, n) is None):
            found[n] = None
            built.report["rooms that Android built anew, in its size"] += 1
    places = maps.Places({n: f[5] for n, f in found.items() if f}, s.place)
    places.update({n: p for n, p in ((n, s.place(scenario, n)) for n in kept) if p})
    if scenario in s.phone:
        # For the open world of the Finale the scripts must be Android's throughout: it mended what a second visit would start again (the
        # tree of Bard asks flag 1:65, the phone 1:66) and moved some arrivals. Without that world the dump's records stay.
        kept_maps = kept
        kept = {} if s.world else {n: m for n, m in kept.items() if n in theirs}
    out, page = {}, flag_page(s.tables, scenario)
    raws = {n: a.write() for n, a in theirs.items()} if ledger is not None else {}
    ways = ends.ways(theirs, scenario)
    last = ends.leave_out(theirs, scenario, built.report, s.world)
    for n, a in theirs.items():
        report = built.report
        report.here = (n,)
        raw = raws.get(n, b"")
        first = ledger.of("map", raw) if ledger is not None else None
        if n in kept or first:
            out[n] = PhoneMap.read(first) if first else kept[n]
            built.maps[n] = "the phone's record, " + ("kept" if first or scenario in s.phone else "recovered")
            continue
        for e in a.events:
            doors = ends.doors(e.commands, scenario) if s.world else ()
            if doors:
                report["ways between the chapters of the open world"] += 1
            e.commands = fold(e.commands, report, page, scenario <= ends.DUSK and not s.world, doors)
        f = found[n]
        out[n] = maps.to_phone(a, s.map_name(a.name), places.get(n), places, (f[3], f[4]) if f else None, report,
                               s.stand_ins() if s.missing != "stand-in" else {})
        if scenario in s.phone and n in kept_maps and (same := twins.keep_arrivals(out[n], a, kept_maps[n], lambda k: s.place(scenario, k))):
            report["arrivals that Android left as on the phone"] += same
        if last and n == last.map:
            light = None if _title_numbers(s.tables, scenario)[0] == DARK_TITLE else s.phone_maps(ends.LIGHT_CHAPTER).get(ends.LIGHT_CARD)
            built.end = ends.close(out, theirs, s.phone_maps(ends.CARD_CHAPTER), scenario, last, ways, report, light)
            for k in set(out) - set(theirs):
                built.maps[k] = "made after Ranger's"
        _title_effects(s, out[n], a, scenario, report)
        _no_ships(out[n], report)
        maps.two_sides(out[n], scenario, report)
        for number in maps.order_figures(out[n]):
            report.lost("a figure past the 31 that the phone shows on a map", (n, number))
        maps.without_ghosts(out[n], report)
        built.maps[n] = f[5].source if f else "Android's"
        if ledger is not None:
            ledger.keep("map", out[n].write(), raw)
    donor = s.phone_maps(scenario) if scenario in s.phone else {}
    for n, m in donor.items():
        if n not in theirs and n != COMMON:
            out[n], built.maps[n] = m, "the phone's record, kept"
    out[COMMON] = donor[COMMON] if COMMON in donor else s.phone_maps(s.order[0])[COMMON]
    if s.world and scenario <= ends.DUSK:
        out[COMMON] = ends.teleport_home(out[COMMON])
    built.maps[COMMON] = "the phone's record (common events)"
    return out, theirs


def build(s: Sources, scenario: int, values: str = "phone", log: Callable[[str], None] = lambda t: None, ledger=None) -> Built:
    """The files of a chapter in the phone's format. ``ledger``: an :class:`ffd.bridge.switch.Originals` that gives back records that
    came from the phone and remembers Android's."""
    if values not in tables.VALUES:
        raise ValueError(f"values: {values}, expected one of {tables.VALUES}")
    built = Built(scenario)
    order = sorted((g for g in NEWEST if g in s.phone), key=lambda g: g != scenario)                   # a dumped chapter: its own files first
    if order != s.order:
        s.order, s._animations, s._stand_ins, s._added, s._sheet_tiles, s._workshop = order, None, None, None, None, None
    report, boot = built.report, list(s.boot[s.order[0]])
    ours, theirs = build_maps(s, scenario, built, ledger)
    log(f"{len(ours)} maps")

    # ---- the guest who comes back: member 19 and job 19 on the phone
    uses = _uses(e for n, m in theirs.items() for e in m.events)
    guest = 20 if 20 in uses["character"] else 19
    guest_job = 19 if 19 in uses["job"] else tables.GUESTS[guest]
    change = {"character": {20: 19} if guest == 20 else {}, "job": {j: 19 for j in (31, 32)}}
    for n, m in ours.items():
        if n != COMMON:
            for e in m.events:
                e.commands = _renumber(e.commands, change)

    # ---- formations and monsters
    theirs_form = tables.read_formations(s.android["form.bin"], True, scenario)
    known = {}
    for g in s.order:
        for i, f in tables.read_formations(s.phone[g]["form.bin"]).items():
            known.setdefault(tuple(sorted(f.monsters())), f)
    forms = {}
    for i, f in theirs_form.items():
        first = ledger.of("formation", f.write(True)) if ledger is not None else None
        if first:
            forms[i] = tables.Formation.read(first, 0, False)
            continue
        same = known.get(tuple(sorted(f.monsters()))) if f.enemies else None
        new = tables.move_formation(f, False)
        if same:
            new.enemies = same.enemies
            report["formations placed as on the phone"] += 1
        else:
            report["formations placed by the rule"] += 1
        new.entries = [bytes([19]) + e[1:] if guest == 20 and e[0] == 20 else e for e in new.entries]
        forms[i] = new
        if ledger is not None:
            ledger.keep("formation", new.write(False), f.write(True))
    built.files["form.bin"] = tables.write_formations(forms)
    wanted = {m for f in forms.values() for m, *_ in f.enemies}                # a dump's table has these and no others
    scripts, texts = _battle_scripts(s, values, wanted, {f.script for f in forms.values()}, report, ledger)

    # ---- tables
    rows = {k: [tables.read_records(s.boot[g][k], k)[0] for g in s.order if not (k == 1 and g == 0)] for k in tables.RECORDS}
    android = {k: tables.read_records(s.tables[k], k)[0] for k in tables.RECORDS}
    for k in tables.RECORDS:
        table = tables.merge(k, rows[k], android[k], values, wanted if k == tables.MONSTERS else None)
        if k == 5:
            table[19] = android[5][guest_job]
        boot[k] = tables.write_records(table)
        if k == tables.MONSTERS:
            monsters = {i: r[1] for i, r in enumerate(table) if r}
    if values == "android":
        for k in (0, 7, 10, 11, 13, 20):
            boot[k] = s.tables[k] if k != 7 else s.tables[k][:2 + 9 * struct.unpack_from(">H", s.tables[k], 0)[0]]
    boot[14] = tables.write_messages(s.messages(scenario, report), report)
    built.files["bsc.dat"], built.files["bem.dat"] = tables.write_battle_scripts(scripts), texts
    party, knows, _between = tables.read_party(s.phone[s.order[0]]["chara_set.dat"])
    theirs_party, theirs_knows, _z = tables.read_party(s.android["chara_set.dat"], True)
    if values == "android":
        party = [(a, b[:35] + p[1][35:38] + b[38:]) for (a, b), p in zip(theirs_party, party)]
    name, body = theirs_party[guest]
    party[19] = name, body[:2] + bytes([19]) + body[3:]
    ours_known, their_known = tables.read_known(knows)[0], tables.read_known(theirs_knows)[0]
    lists = (their_known if values == "android" else ours_known)[:38] + their_known[2 * guest:2 * guest + 2]
    built.files["chara_set.dat"] = tables.write_party(party, bytes([len(lists)]) + b"".join(lists))

    # ---- field pictures
    fighters = _fighters(monsters, scripts[0])
    _field_pictures(s, built, ours, theirs, party, boot, fighters)
    _monster_pictures(s, built, fighters)
    _tile_sheets(s, built, ours, boot)
    _packs(s, built, ours, scenario, boot)

    # ---- maps
    chunks = _chunks([(n, m.write()) for n, m in sorted(ours.items())], MAP_PACK)
    boot[9] = packs.write_directory([[(n, len(b)) for n, b in c] for c in chunks])
    for k, c in enumerate(chunks):
        built.files[f"mpk{k}.dat"] = b"".join(b for _n, b in c)
    built.files["boot_data.dat"] = packs.write_boot(boot)
    built.files["ver.txt"] = s.phone[s.order[0]]["ver.txt"]
    if "ver_debug.txt" in s.phone[s.order[0]]:
        built.files["ver_debug.txt"] = s.phone[s.order[0]]["ver_debug.txt"]
    built.files = OrderedDict(sorted(built.files.items()))
    return built


def scratchpad(s: Sources, built: Built) -> Tuple[bytes, int]:
    """(the ``.sp``, bytes over the phone's 800,000): the header of the newest dump with this chapter's number at bytes 8 and 9."""
    before = bytearray(s.before[s.order[0]])
    before[packs.DUMP + 8:packs.DUMP + 10] = bytes([built.scenario] * 2)
    before[packs.DUMP + 21:packs.DUMP + 23] = b"\0\0"                                          # place in the list of chapters, as the shop gave it
    before[SAVES:SAVES_END] = bytes(SAVES_END - SAVES)
    return packs.write_scratchpad(bytes(before), built.files)


def _battle_scripts(s: Sources, values: str, monsters: Set[int], events: Set[int], report: Report, ledger=None):
    banks = {g: tables.read_battle_scripts(s.phone[g]["bsc.dat"]) for g in s.order}
    theirs = tables.read_battle_scripts(s.android["bsc.dat"])
    out: List[List[Optional[bytes]]] = [[None] * len(theirs[0]), [None] * len(theirs[1])]
    for k in (0, 1):
        for i, b in enumerate(theirs[k]):
            if k == 0 and i not in monsters and i not in events:
                continue
            ours = next((banks[g][k][i] for g in s.order if banks[g][k][i]), None)
            first = ledger.of("script", b) if ledger is not None and b else None
            if first:
                out[k][i] = first
                continue
            if values == "phone" and ours:
                out[k][i] = ours
                report["battle scripts of the phone"] += 1
            elif b:
                out[k][i] = tables.convert_battle_script(b, False, report)
                report["battle scripts converted"] += 1
                if ledger is not None:
                    ledger.keep("script", out[k][i], b)
            elif ours:
                out[k][i] = ours
    used = set().union(*(tables.script_messages(b, False) for bank in out for b in bank if b)) or {0}
    final = tables.final_battle_texts(s.android["bem.dat"])
    later = [r[0] for r in system_texts(s.android["system_message.dat"], TEXT_SECTION)]
    old = [tables.read_battle_texts(s.phone[g]["bem.dat"]) for g in s.order]
    party = tables.read_party(s.phone[s.order[0]]["chara_set.dat"])[0]
    names = {n[1:1 + n[0]].decode("cp932"): i for i, (n, _b) in reversed(list(enumerate(party)))}
    texts = []
    for i in range(max(used) + 1):
        ours = next((t[i].decode("cp932") for t in old if i < len(t) and t[i] and "予約" not in t[i].decode("cp932") and "予備" not in t[i].decode("cp932")), "")
        text = ours or (final[i] if i < len(final) else "") or (later[i] if i < len(later) else "")
        texts.append(tables.name_tags(text, names) if i in used or ours else "")
    return out, tables.write_battle_texts(texts)


def _variants(s: Sources, family: str, number: int) -> List[Image.Image]:
    out = []
    while True:
        im = s.approved(family, number, len(out))
        if im is None or (out and im.size != out[0].size):
            return out
        out.append(im)


def _fighters(monsters: Mapping[int, bytes], scripts: Sequence[Optional[bytes]]) -> Dict[int, Tuple[int, int]]:
    """Picture of a monster -> (last palette, record that moves it): of the table, and of scripts that change it in the fight. From 512 on it is a character's sheet."""
    out: Dict[int, Tuple[int, int]] = {}
    for i, body in monsters.items():
        looks = [(struct.unpack_from(">h", body, 56)[0], body[58])]
        for ins in tables._script_lines(scripts[i], False) if i < len(scripts) and scripts[i] else ():
            if ins.name == "ENEMY_MODEL":
                looks.append((ins.args["model"], ins.args["variant"]))
        for model, palette in looks:
            if model >= 0:
                out[model] = max(out.get(model, (0, 0))[0], palette), max(body[59] - 1, 0)
    return out


def _field_pictures(s: Sources, built: Built, ours, theirs, party, boot, fighters: Mapping[int, Tuple[int, int]]):
    sheets, common = s.merged("chpk.dat"), s.common("chpk.dat")
    wanted = set(common) | set(JOB_SHEETS[built.scenario]) | {r[1][35] for r in party}
    wanted |= {i for i in _animation_pictures(s)[1] if i < len(sheets) and sheets[i]}
    drawn: Dict[int, Counter] = defaultdict(Counter)                     # sheet -> records that draw it
    palettes: Dict[int, int] = defaultdict(int)
    records: Set[int] = set()
    for n, m in ours.items():
        for e in m.events:
            number = e.head[0x2B] << 8 | e.head[0x2C] if n != COMMON else 0
            if number:
                wanted.add(number)
                records.add(e.head[0x28])
                drawn[number][e.head[0x28]] += 1
                palettes[number] = max(palettes[number], e.head[0x2D])
            for c in e.commands:
                if c and c[0] == 0x5A and len(c) == 9 and c[1] == 0 and c[2] & 2:
                    wanted.add(c[6])
                    palettes[c[6]] = max(palettes[c[6]], c[7])
                    if c[2] & 1:
                        drawn[c[6]][c[5]] += 1
                        records.add(c[5])
    for model, (last, record) in fighters.items():
        if model >= 512:
            wanted.add(model - 512)
            palettes[model - 512] = max(palettes[model - 512], last)
            drawn[model - 512][record] += 1
            records.add(record)
    animations, layouts = [], {}
    for i, (mine, android) in enumerate(s.animations()):
        record = AnmRecord.parse(android) if android else None
        if mine:
            animations.append(mine)
            layouts[i] = mobile_anim.parse_anim(mine), art.matching_cuts(mobile_anim.parse_anim(mine), record) if record else None
        elif record and i in records:
            new, cuts, size = art.android_record(record)
            animations.append(art.write_anim(new))
            layouts[i] = new, (cuts, size)
            built.report["field animations converted"] += 1
        else:
            animations.append(b"")
    while animations and not animations[-1]:
        animations.pop()
    boot[19] = packs.write_pack([e or animations[0] for e in animations])              # nothing tests for an empty place
    out = [b""] * (max(wanted) + 1)
    for number in sorted(wanted):
        last = palettes[number]
        parts = packs.read_pack(sheets[number]) if number < len(sheets) and sheets[number] else []
        if len(parts) > last:
            out[number] = sheets[number]
            continue
        record = drawn[number].most_common(1)[0][0] if drawn[number] else 1
        layout, cuts = layouts.get(record, (None, None))
        sprites = [x[:4] for x in layout.sprites] if layout and layout.sprites else [(0, 0, 16, 24)]
        size = max(x + w for x, _y, w, _h in sprites), max(y + h for _x, y, _w, h in sprites)
        pictures = [_entry_picture(parts, k) for k in range(len(parts))]
        missing = []
        for k in range(len(parts), last + 1):
            accepted, recipe = s.pictures.get(("fldchr", number, k)), s.approved("fldchr", number, k) if cuts else None
            if accepted is not None:
                pictures.append(accepted)
                built.approved["characters, accepted sheets"].append((number, k))
            elif recipe is not None:
                pictures.append(art.cut_sheet(recipe, *cuts)[0])
                built.approved["characters, recipes"].append((number, k))
            elif cuts and (styled := s.styled("fldchr", number, k)) is not None:
                pictures.append(art.cut_sheet(styled, *cuts)[0])
                built.stand_ins["characters"].append((number, k))
            else:
                missing.append(len(pictures))
                pictures.append(None)
        known = next((p for p in pictures if p is not None), None)
        for k in missing:                                                                      # Android has no such colours either: the first ones
            pictures[k] = known if known is not None else art.placeholder_sheet(sprites, size, number, k)
            (built.placeholders if known is None else built.stand_ins)["characters" if known is None else "characters, in their first colours"].append((number, k))
        size = max([size[0]] + [p.width for p in pictures]), max([size[1]] + [p.height for p in pictures])
        out[number] = art.write_entry([_canvas(p, size) for p in pictures])
    built.files["chpk.dat"] = packs.write_pack(out)


def _animation_pictures(s: Sources) -> Tuple[Set[int], Set[int]]:
    """Pictures that battle animations draw: (entries of ene.dat, entries of chpk.dat; the numbers from 512 on)."""
    ids = {i for bank in s.merged_banks("btlanm.dat") for e in bank if e for i in mobile_anim.parse_anim(e).images if i >= 0}
    return {i for i in ids if i < 512}, {i - 512 for i in ids if i >= 512}


def _monster_pictures(s: Sources, built: Built, fighters: Mapping[int, Tuple[int, int]]):
    have = s.merged("ene.dat")
    drawn = {i for i in _animation_pictures(s)[0] if i < len(have) and have[i]}
    wanted: Dict[int, int] = {i: 0 for i in s.common("ene.dat") | drawn}
    for model, (palette, _record) in fighters.items():
        if model < 512:
            wanted[model] = max(wanted.get(model, 0), palette)
    out = [b""] * (max(wanted) + 1)
    for model, last in sorted(wanted.items()):
        entry = have[model] if model < len(have) else b""
        parts = packs.read_pack(entry) if entry else []
        if len(parts) > last:
            out[model] = entry
            continue
        pictures = [_entry_picture(parts, k) for k in range(len(parts))]
        for k in range(len(parts), last + 1):
            im = s.approved("mon", model, k)
            draft = s.draft("mon", model, k) if im is None and s.missing == "stand-in" else None
            small = art.pad(art.half(im or draft)[0]) if im or draft else None
            if small is not None and pictures and small.size != pictures[0].size:
                small = _fit(small, pictures[0].size)
            if small is None and (styled := s.styled("mon", model, k)) is not None:
                small = art.pad(art.half(styled)[0])
                if pictures and small.size != pictures[0].size:
                    small = _fit(small, pictures[0].size)
                built.stand_ins["monsters"].append((model, k))
            elif small is None:
                size = pictures[0].size if pictures else _android_size(s, model, k)
                small = pictures[0] if pictures else art.placeholder_figure(*size, model, k)
                (built.stand_ins if pictures else built.placeholders)["monsters, in their first colours" if pictures else "monsters"].append((model, k))
            elif draft:
                built.stand_ins["monsters, drafts from the phone's art"].append((model, k))
            else:
                built.approved["monsters"].append((model, k))
            pictures.append(small)
        try:
            out[model] = art.write_entry(pictures)
        except ValueError:
            out[model] = art.write_entry([_fit(p, art.pad(pictures[0]).size) for p in pictures])
    built.files["ene.dat"] = packs.write_pack(out)


def _entry_picture(parts: Sequence[bytes], palette: int) -> Image.Image:
    from ..mobile.images import entry_image
    return entry_image(packs.write_pack([packs.write_pack(parts)]), 0, palette).convert("RGBA")


def _fit(im: Image.Image, size) -> Image.Image:
    """Onto a canvas of ``size``, feet on the ground, in the middle."""
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(im, ((size[0] - im.width) // 2, size[1] - im.height))
    return out


def _canvas(im: Image.Image, size) -> Image.Image:
    if im.size == size:
        return im
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste(im, (0, 0))
    return out


def _android_size(s: Sources, model: int, palette: int) -> Tuple[int, int]:
    for name in (f"mon{model}_{palette}.dat", f"mon{model}_0.dat"):
        b = s.android.get(name)
        if b and b[:3] == b"ICP":
            w, h = struct.unpack_from("<2h", b, 4)
            return max(8, min(240, w // 2)), max(8, min(176, h // 2))
        if b and b"IHDR" in b[:32]:
            p = b.index(b"IHDR") + 4
            w, h = struct.unpack_from(">2I", b, p)
            return max(8, min(240, w // 2)), max(8, min(176, h // 2))
    return 48, 48


def _android_picture(s: Sources, stem: str) -> Optional[Image.Image]:
    from ..ports.android import decode_container
    b = s.android.get(stem + ".dat")
    return decode_container(b) if b else None


def _sheet_palette(s: Sources, sheet: int, first: Image.Image, k: int) -> Optional[Image.Image]:
    """The phone's own sheet in colours that only Android has: each of its colours moves as Android's two sheets differ."""
    import numpy as np
    same, wanted = _android_picture(s, f"mc{sheet}_0"), _android_picture(s, f"mc{sheet}_{k}")
    if s.missing != "stand-in" or same is None or wanted is None:
        return None
    read = lambda im: np.asarray(im.convert("RGBA"))                                             # noqa: E731
    got = phone_style.recoloured(read(first).repeat(2, 0).repeat(2, 1), read(same), read(wanted), True)
    return None if got is None else Image.fromarray(got[::2, ::2])


def _own_sheet(s: Sources, sheet: int, last: int) -> Optional[List[Image.Image]]:
    """A sheet that no dump has, from Android's: of each 2 x 2 dots the same one in every palette."""
    import numpy as np
    out, at = [], None
    for k in range(last + 1):
        im = _android_picture(s, f"mc{sheet}_{k}")
        if s.missing != "stand-in" or im is None:
            return out or None
        blocks = phone_style.blocks(np.asarray(im.convert("RGBA")))
        at = phone_style.middle(blocks) if at is None else at
        dots = np.take_along_axis(blocks, at[..., None, None], 2)[:, :, 0].astype(np.uint8)
        dots[..., 3] = np.where(dots[..., 3] > 127, 255, 0)
        out.append(Image.fromarray(dots))
    return out


def _tile_sheets(s: Sources, built: Built, ours, boot):
    have, theirs = s.tile_sheets(), read_chips(s.android["capk.dat"], True)
    added = s.added_tiles() if s.missing == "stand-in" else {}
    wanted: Dict[int, int] = {}
    drawn: Dict[int, Set[int]] = defaultdict(set)                                                  # places that Android's artists filled and a map uses
    for m in ours.values():
        for sheet, palette in zip(m.tilesets, m.palettes):
            if sheet >= 0:
                wanted[sheet] = max(wanted.get(sheet, 0), palette)
        for cells in m.cells:
            for v in set(cells or ()):
                if 0 < v < 512 and v & 255 in added.get(m.tilesets[v >> 8], ()):
                    drawn[m.tilesets[v >> 8]].add(v & 255)
    rows, chips = [], {}
    for sheet, last in sorted(wanted.items()):
        entry, own = have.get(sheet, (b"", b""))
        chip = theirs.get(sheet) or own                                                            # each dump has the records of its own time; Android's are the last
        if entry:
            parts = packs.read_pack(entry)
            pictures = [_entry_picture(parts, k) for k in range(len(parts))]
            for k in range(len(parts), last + 1):
                im, styled = s.approved("mc", sheet, k), None
                if im is None:
                    styled = _sheet_palette(s, sheet, pictures[0], k)
                    pictures.append(styled or pictures[0])
                    built.stand_ins["tile sheet palettes" if styled else "tile sheets, in their first colours"].append((sheet, k))
                else:
                    pictures.append(art.half(im)[0])
                    built.approved["tile sheet palettes"].append((sheet, k))
            if drawn[sheet]:
                mine = _own_sheet(s, sheet, len(pictures) - 1) or []
                for k, picture in enumerate(pictures):
                    picture = pictures[k] = _canvas(picture, (256, 256)).copy()
                    for t in drawn[sheet]:
                        box = t % 16 * 16, t // 16 * 16, t % 16 * 16 + 16, t // 16 * 16 + 16
                        picture.paste(mine[min(k, len(mine) - 1)].crop(box), box)
                built.stand_ins["tiles added on Android"] += [(sheet, t) for t in sorted(drawn[sheet])]
            if len(pictures) > len(parts) or drawn[sheet]:
                entry = art.write_entry(pictures)
        else:
            approved = _variants(s, "mc", sheet)
            mine = None if approved else _own_sheet(s, sheet, last)
            if approved:
                entry = art.write_entry([art.half(p)[0] for p in approved[:last + 1]])
                built.approved["tile sheets"].append(sheet)
            elif mine:
                entry = art.write_entry(mine)
                built.stand_ins["tile sheets"].append(sheet)
            else:
                picture = _android_picture(s, f"mc{sheet}_0")
                walls = [_wall(chip, i) for i in range((len(chip) - 4) // 7)] if chip else []
                entry = art.write_entry([art.placeholder_tiles(picture or Image.new("RGBA", (512, 512), (0, 0, 0, 255)), walls, sheet)])
                built.placeholders["tile sheets"].append(sheet)
        rows.append((sheet, entry))
        chips[sheet] = chip
    size = struct.unpack_from(">I", s.phone[s.order[0]]["capk.dat"], 0)[0] // 4
    built.files["capk.dat"] = write_chips(chips, max(size, max(chips) + 2))
    chunks = _chunks(rows, CHIP_PACK)
    boot[12] = packs.write_directory([[(n, len(b)) for n, b in c] for c in chunks])
    for k, c in enumerate(chunks):
        built.files[f"cpk{k}.dat"] = b"".join(b for _n, b in c)


def _wall(chip: bytes, i: int) -> int:
    """1 when nobody can leave or enter the tile (bits 0-3 of the first word: one per direction that is open)."""
    return int(chip[2 + 7 * i + 3] & 15 == 0)


def _ground(s: Sources, built: Built, number: int, entry: bytes, last: int) -> bytes:
    """A battle background with the palettes up to ``last``: from the dump that has the most, else its first one in the light of Android's painting."""
    import numpy as np
    for g in s.order:
        rows = packs.read_pack(s.phone[g]["bg.dat"])
        if number < len(rows) and rows[number] and len(packs.read_pack(rows[number])) > len(packs.read_pack(entry)):
            entry = rows[number]
    parts = packs.read_pack(entry)
    if len(parts) > last:
        return entry
    pictures = [_entry_picture(parts, k) for k in range(len(parts))]
    mean = lambda im: np.asarray(im.convert("RGB")).reshape(-1, 3).mean(0) + 4                   # noqa: E731
    for k in range(len(parts), last + 1):
        same, wanted = _android_picture(s, f"btlbg{number}_0"), _android_picture(s, f"btlbg{number}_{k}")
        if same is None or wanted is None:
            break
        a = np.asarray(pictures[0].convert("RGBA")).astype(float).copy()
        a[..., :3] = (a[..., :3] * mean(wanted) / mean(same)).clip(0, 255)
        pictures.append(Image.fromarray(np.rint(a).astype(np.uint8)))
        built.stand_ins["battle background palettes"].append((number, k))
    return art.write_entry(pictures) if len(pictures) > len(parts) else entry


def _packs(s: Sources, built: Built, ours, scenario: int, boot):
    # backgrounds
    used = set(s.common("bg.dat"))
    songs = set()
    for chip in read_chips(built.files["capk.dat"]).values():                                 # a tile names the background of a battle on it
        used |= {struct.unpack_from(">I", chip, 2 + 7 * i)[0] >> 18 & 63 for i in range((len(chip) - 4) // 7)}
    light: Dict[int, int] = defaultdict(int)                                                  # background -> last palette that a map asks for
    for m in ours.values():
        used |= set(m.battle_bg[:2])
        for i, p in zip(m.battle_bg[:2], m.battle_bg[2:4]):
            light[i] = max(light[i], p if m.areas else 0)
        songs |= {m.song, m.battle_song}
        for e in m.events:
            for c in e.commands:
                if c and c[0] == 0x50 and len(c) >= 22:
                    used.add(struct.unpack_from(">h", c, 5)[0])
                    songs.add(struct.unpack_from(">h", c, 14)[0])
    songs |= _uses(e for m in ours.values() for e in m.events)["bgm"]
    for bank in tables.read_battle_scripts(built.files["bsc.dat"]):
        for b in bank:
            used |= tables.script_grounds(b) if b else set()
    for name in ("bg.dat", "bganm.dat"):
        rows = s.merged(name)
        if name == "bg.dat":
            for i, last in light.items():
                if 0 <= i < len(rows) and rows[i]:
                    rows[i] = _ground(s, built, i, rows[i], last)
        for i in sorted(used):
            if i >= 0 and (i >= len(rows) or not rows[i]) and i < 100 and name == "bg.dat":
                built.missing["battle backgrounds"].append(i)
        built.files[name] = packs.write_pack([e if i in used else b"" for i, e in enumerate(rows)])
    built.files["feimg.dat"] = s.phone[s.order[0]]["feimg.dat"]
    # sounds
    banks = s.sounds(scenario)
    common = set.intersection(*[{i for i, e in enumerate(read_sounds(s.phone[g]["snd.dat"])[0]) if e} for g in s.order if g])
    keep = {i for i in songs | common if 0 < i < 100}
    built.missing["songs"] += sorted(i for i in keep if i >= len(banks[0]) or not banks[0][i])
    banks[0] = [e if i in keep or not i else b"" for i, e in enumerate(banks[0])]
    built.files["snd.dat"] = write_sounds(banks)
    # effects and the pictures of the title
    shop = s.workshop()
    effects, pictures = [list(b) for b in s.merged_banks("btlefc.dat")], s.merged("img_etc.dat")
    wanted = {(k, i, i) for k in range(TITLE_BANK - 1) for i in range(shop.records.entry_count(k))}                # what actions and battles name
    for m in ours.values():
        for e in m.events:
            for c in e.commands:
                if c and c[0] == 0x25 and len(c) > 3:
                    n = c[2] - OTHER_TITLES if c[1] == TITLE_BANK and c[2] >= OTHER_TITLES else c[2]
                    if c[1] != TITLE_BANK or n not in SAME_TITLES and (n >= 71 or c[2] >= OTHER_TITLES):
                        wanted.add((c[1], c[2], n))
    own = []
    for k, i, source in sorted(wanted):                                                       # an effect that is missing would stop the program
        while len(effects[k]) <= i:
            effects[k].append(b"")
        if effects[k][i]:
            continue
        made = shop.effect(k, source) if s.missing == "stand-in" and (k > 5 or not s.plain_hits) else None
        effects[k][i] = made or effects[HIT[0]][HIT[1]]
        (built.stand_ins if made else built.placeholders)["effects"].append((k, source))
        if made:
            own.append(made)
    animations, drawings = shop.needed(own)
    built.files["btlanm.dat"] = packs.write_pack([packs.write_pack(b) for b in animations])
    built.files["bip.dat"] = packs.write_pack([packs.write_pack(b) for b in drawings])
    _title(s, built, boot, scenario, effects, pictures)
    built.files["btlefc.dat"] = packs.write_pack([packs.write_pack(b) for b in effects])


def _title(s: Sources, built: Built, boot, scenario: int, effects, pictures):
    ids = _title_numbers(dict(enumerate(boot)), scenario)
    fading = next((e for e in effects[TITLE_BANK] if len(e) == FADING_SIZE and e.count(TITLE_MARK[1:]) == 1), None)
    bank = effects[TITLE_BANK]
    dark = ids[0] == DARK_TITLE
    for k, number in enumerate(ids):
        while len(bank) <= number + 1:
            bank.append(b"")
        if k and not number:
            continue
        if bank[number]:                                                                          # Dancer: a dump has the effect and not its picture
            e = bank[number]
            entry = e[e.index(TITLE_MARK) + 3] if len(e) == TITLE_SIZE and TITLE_MARK in e else None
            if entry is not None and not (entry < len(pictures) and pictures[entry]):
                pictures.extend([b""] * (entry + 1 - len(pictures)))
                pictures[entry] = art.write_entry([s.titles.get(scenario) or art.placeholder_figure(72, 18, scenario)])
                (built.stand_ins if scenario in s.titles else built.placeholders)["title"].append(scenario)
            continue
        like = next((e for e in bank if len(e) == TITLE_SIZE and TITLE_MARK in e and TITLE_END in e), None)
        if like is None:
            built.missing["title"].append(number)
            continue
        entry = TITLE_PICTURES.get(scenario)
        if entry is None or not pictures[entry]:
            picture = s.titles.get(scenario) or art.placeholder_figure(72, 18, scenario)
            entry = next(i for i in range(len(pictures) + 1) if i == len(pictures) or (i > 34 and not pictures[i]))
            if entry == len(pictures):
                pictures.append(b"")
            pictures[entry] = art.write_entry([picture])
            (built.stand_ins if scenario in s.titles else built.placeholders)["title"].append(scenario)
            width = picture.width
        else:
            width = _entry_picture(packs.read_pack(pictures[entry]), 0).getbbox()[2]
        at, size = like.index(TITLE_MARK) + 3, like.index(TITLE_END)
        new = bytearray(like)
        new[at], new[size - 1] = entry, width
        bank[number] = bytes(new)
        if fading is not None and not bank[number + 1]:
            coming = bytearray(fading)
            coming[fading.index(TITLE_MARK[1:]) + 2] = entry
            for at in (39, 46):                                                                        # width and height in both key frames
                coming[at:at + 2] = bytes([width, 18])
            bank[number + 1] = bytes(coming)
    ref = re.compile(rb"\x30(.)\x01\x00", re.S)
    keep = {int(dark), *ends.CARD_PICTURES}                                     # the logo on the light or on the dark ground
    for number in ids + [4, 11, 44, 45]:
        if number < len(bank):
            keep |= {m.group(1)[0] for m in ref.finditer(bank[number])}
    built.files["img_etc.dat"] = packs.write_pack([e if i in keep else b"" for i, e in enumerate(pictures)])
