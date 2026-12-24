"""A save of the phone as one of Android, and back.

Both programs write the same things in the same order, so nearly every field has its twin (``docs/formats/saves.md``). What differs:

* Android keeps the flags and variables of banks 1, 3 and 4 in six pages, the phone only those of its chapter
  (:func:`ffd.bridge.chapter.flag_page`); the other pages come from the Android save that is written over, or stay empty;
* Android has 24 members and 3 bags and parties, the phone 20 and 2; the guest who comes back is member 19 with job 19 on the phone and
  member 19 or 20 with job 32 or 31 on Android;
* the maps are of different size, so the place is moved (``ffd.bridge.twins``);
* Android's experience for a level is lower from level 16 on: level and progress to the next are kept, the number changes;
* names are Shift-JIS with at most ten bytes on the phone, UTF-8 on Android.

:func:`to_android` and :func:`to_phone` return what could not be carried over.
"""
from __future__ import annotations

import struct
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from ..formats import android_save as A
from ..formats import save_edit as E
from ..mobile import saves as P
from . import packs, tables
from .chapter import COMMON, Sources, flag_page
from .maps import Place
from .twins import place

GUEST = 19


def _levels(section: bytes) -> List[int]:
    n = struct.unpack_from(">H", section, 0)[0]
    return [struct.unpack_from(">i", section, 2 + 9 * k + 5)[0] for k in range(n)]


def move_experience(exp: int, ours: Sequence[int], theirs: Sequence[int]) -> int:
    """The same level and the same share of the way to the next in the other table."""
    level = max([k for k, need in enumerate(ours) if exp >= need], default=0)
    if level >= len(theirs):
        return theirs[-1]
    if exp == ours[level] or level + 1 >= len(ours) or level + 1 >= len(theirs):
        return theirs[level]
    share = (exp - ours[level]) / max(1, ours[level + 1] - ours[level])
    return min(theirs[level + 1] - 1, theirs[level] + round(share * (theirs[level + 1] - theirs[level])))


class World:
    """What the conversion needs to know of a chapter."""

    def __init__(self, s: Sources, scenario: int):
        from ..mobile.tables import parse_chapters
        self.scenario, self.page = scenario, flag_page(s.tables, scenario)
        phone = s.boot[s.order[0]]
        self.limits = parse_chapters(packs.write_boot(phone))[scenario]["detail"]
        self.phone_exp, self.android_exp = _levels(phone[7]), _levels(s.tables[7])
        self.phone_maps, self.android_maps = s.phone_maps(scenario), s.android_maps(scenario)
        self.places: Dict[int, Place] = {}
        self.names = s
        characters = {c[2] for m in self.android_maps.values() for e in m.events for c in e.commands if c and c[0] == 0x18 and len(c) == 8}
        self.guest = 20 if 20 in characters else 19
        self.guest_job = tables.GUESTS[self.guest]

    def place(self, number: int) -> Place:
        if number not in self.places:
            p, a = self.phone_maps.get(number), self.android_maps.get(number)
            if p and a and p.cells[0] and a.layers and a.layers[0].cells:
                self.places[number] = place(p, a)
            elif a and number != COMMON:                                                       # a lost map: the size the builder gives it
                found = self.names.known().twin(a) if a.layers and a.layers[0].cells else None
                self.places[number] = found[5] if found else Place()
            else:
                self.places[number] = Place()
        return self.places[number]

    def way_out(self, row: Sequence[int], sign: int) -> List[int]:
        """Where a dungeon is left (op 0x5E): map, x, y, layer."""
        out = list(row)
        if out[0] >= 0:
            there = self.place(out[0])
            out[1:3] = [min(255, max(0, out[1] + sign * there.dx)), min(255, max(0, out[2] + sign * there.dy))]
        return out


def _bits(hexed: str) -> bytes:
    return bytes.fromhex(hexed)


def to_android(slot: bytes, world: World, base: Optional[bytes] = None) -> Tuple[bytes, List[str]]:
    """(Android's record of 0x3b5c bytes, what was lost). ``base``: the Android record whose other pages, bag and members stay."""
    d, lost = P.decode_slot(slot), []
    if d is None:
        raise ValueError("no valid phone save")
    fresh = base is None
    r = E.decode_record(base if base else bytes(A.SAVE_SIZE))
    r.pop("checksum_ok")
    r["version"] = A.VERSION
    r["state_1a170"], r["play_ticks_k"] = d["flags"], d["play_time_s"]
    r["gil"][:2] = d["gil"]
    r["story_bank"], r["story_bank_max"] = d["chapter"] & 0xFF, d["chapter2"]
    r["state_1a178"], r["flag_bank5"] = d["chapters_played"], d["chapters_cleared"]
    r["options"] = list(d["f974_978"])
    r["b_42d28"], r["b_35bb8"], r["bag_in_use"], r["party_side"] = d["field_357"], d["field_301"], d["side"], d["f997"]
    if fresh:
        r["parties"] = [[-1] * 8 for _ in range(3)]
    swap = {GUEST: world.guest}
    for s in range(2):
        r["parties"][s] = [swap.get(m, m) for m in d["party"][s]] + [-1] * 3
        bag = r["bags"][s]
        new = {str(i): n for i, n in enumerate(d["bag"][s]) if n}
        bag["order"] = [i for i in bag["order"] if str(i) in new] + [int(i) for i in new if int(i) not in bag["order"]]
        bag["quantities"], bag["magic_learned"], bag["ability_learned"] = new, d["bits256"][s], d["bits128"][s]
    r["entry_bits"] = bytes(v & 0xFF for v in d["f1005"]).hex()
    r["memory"] = [v & 0xFF for v in d["f1049"]]
    r["learned_jobs"] = d["jobs_unlocked"].to_bytes(3, "little").hex()
    for m, ours in enumerate(d["members"]):
        theirs = r["members"][swap.get(m, m)]
        theirs["name"] = ours["name"]
        theirs["job"] = world.guest_job if m == GUEST and ours["job"] == 19 else ours["job"]
        theirs["party_value"] = ours["back_row"]
        theirs["exp"] = move_experience(ours["exp"], world.phone_exp, world.android_exp)
        for a, b in (("hp", "hp"), ("mp", "mp"), ("bonus_hp", "f178"), ("bonus_mp", "f179"), ("status", "status"), ("b_58", "f182")):
            theirs[a] = ours[b]
        theirs["equipment"], theirs["abilities"] = list(ours["equip"]), list(ours["ability_slots"])
        theirs["magic_learned"], theirs["ability_learned"] = ours["f183"], ours["f184"]
        if m < 8:
            low = world.limits["v948"]
            theirs["jp"], theirs["job_ap"] = ours["f196"], [v & 0xFFFF for v in ours["job_points"]]
            theirs["job_levels"] = [0, 0] + list(ours["job_levels"])
            theirs["job_level_caps"] = [low, low] + [v + low for v in ours["f198"]]
    number = d["map_id"]
    here = world.place(number)
    layer, x, y, facing = d["player"]
    r["map_id"], r["field_bytes"] = number, [layer, min(255, x + here.dx), min(255, y + here.dy), facing]
    if number in world.android_maps:
        r["map_name_id"] = world.android_maps[number].name
    else:
        lost.append(f"map {number} does not exist on Android")
    vm = r["event_vm"]
    for bank, words in d["event_flags"].items():
        words = [w & 0xFFFFFFFF for w in words]
        if bank == 2:
            vm["flags"]["2"] = words
        else:
            vm["flags"][str(bank)][world.page] = words
    for bank, words in d["event_vars"].items():
        if bank == 3:
            vm["vars"]["3"] = list(words)
        else:
            vm["vars"][str(bank)][world.page] = list(words)
    vm["timer_flags"], vm["timer_ticks"] = d["field_277"] & 0xFF, d["field_278"] & 0xFFFFFFFF
    r["dungeon_reset"] = world.way_out(d["f1011"], 1)
    r["b_35ba0"] = d["field_298"]
    if fresh:
        r["config"] = {"present": 0, "bgm_volume": 0, "se_volume": 0, "b_1a140": 0, "fix_screen": 0, "b_1a144": 0}
    return bytes(E.encode_record(r, base if base else bytes(A.SAVE_SIZE))), lost


def to_phone(record: bytes, world: World, base: Optional[bytes] = None) -> Tuple[bytes, List[str]]:
    """(a phone slot of 4,450 bytes, what was lost)."""
    r, lost = E.decode_record(record), []
    if record[A.CHECKSUM] != A.checksum(record) or r["version"] != A.VERSION:
        raise ValueError("no valid Android save")
    if r["story_bank"] != world.scenario:
        raise ValueError(f"the save belongs to scenario {r['story_bank']}")
    d = P.decode_slot(base) if base else P.decode_slot(empty_slot())
    d["flags"], d["play_time_s"] = r["state_1a170"], r["play_ticks_k"]
    most = world.limits["v950"]
    d["gil"] = [min(g, most) for g in r["gil"][:2]]
    if max(r["gil"][:2]) > most:
        lost.append(f"gil above {most:,}")
    if r["gil"][2] or r["bags"][2]["quantities"]:
        lost.append("the third bag")
    d["chapter"], d["chapter2"] = r["story_bank"], r["story_bank_max"]
    d["chapters_played"], d["chapters_cleared"] = r["state_1a178"], r["flag_bank5"]
    d["level_cap"], d["f985"] = world.limits["v946"], world.limits["v949"]
    d["f974_978"] = list(r["options"])
    d["field_357"], d["field_301"], d["side"], d["f997"] = r["b_42d28"], r["b_35bb8"], r["bag_in_use"], r["party_side"]
    if not 0 <= d["side"] < 2:
        d["side"] = 0
    if not 0 <= d["f997"] < 2:
        d["f997"] = 0
    swap = {world.guest: GUEST}
    for s in range(2):
        row = [swap.get(m, m) for m in r["parties"][s] if m >= 0]
        if len(row) > 5 or any(m > 19 for m in row):
            lost.append(f"members past the fifth of party {s + 1}")
        d["party"][s] = ([m for m in row if m <= 19] + [-1] * 5)[:5] if len([m for m in r["parties"][s][:5] if m >= 0]) != len(row) else [
            swap.get(m, m) for m in r["parties"][s][:5]]
        bag = r["bags"][s]
        d["bag"][s] = [bag["quantities"].get(str(i), 0) for i in range(640)]
        d["bits256"][s], d["bits128"][s] = bag["magic_learned"], bag["ability_learned"]
    d["f1005"] = [v - 256 if v > 127 else v for v in _bits(r["entry_bits"])]
    d["f1049"] = [v - 256 if v > 127 else v for v in r["memory"]]
    d["jobs_unlocked"] = int.from_bytes(_bits(r["learned_jobs"]), "little")
    for m in range(20):
        theirs, ours = r["members"][world.guest if m == GUEST else m], d["members"][m]
        name = theirs["name"] if isinstance(theirs["name"], str) else ""
        raw = name.encode("cp932", "ignore")
        if len(raw) > 10 or raw.decode("cp932") != name:
            lost.append(f"part of the name {name}")
        while len(raw) > 10:
            name = name[:-1]
            raw = name.encode("cp932", "ignore")
        ours["name"] = raw.decode("cp932")
        ours["job"] = 19 if m == GUEST and theirs["job"] == world.guest_job else theirs["job"]
        ours["back_row"] = theirs["party_value"] & 1
        ours["exp"] = move_experience(theirs["exp"], world.android_exp, world.phone_exp)
        cap = world.phone_exp[min(world.limits["v946"], len(world.phone_exp)) - 1]
        if ours["exp"] > cap and m < 8:
            lost.append(f"levels of {name} above {world.limits['v946']} (the chapter's highest on the phone)")
        for a, b in (("hp", "hp"), ("mp", "mp"), ("bonus_hp", "f178"), ("bonus_mp", "f179"), ("status", "status"), ("b_58", "f182")):
            ours[b] = theirs[a]
        ours["equip"], ours["ability_slots"] = [v if v < 640 else 0 for v in theirs["equipment"]], list(theirs["abilities"])
        ours["equip_hi_raw"] = sum((v >> 8 & 3) << 2 * k for k, v in enumerate(ours["equip"]))
        ours["f183"], ours["f184"] = theirs["magic_learned"], theirs["ability_learned"]
        if m < 8 and "jp" in theirs:
            low = world.limits["v948"]
            ours["f196"] = theirs["jp"]
            ours["job_levels"] = [min(31, v) for v in theirs["job_levels"][2:]]
            ours["f198"] = [min(31, max(0, v - low)) for v in theirs["job_level_caps"][2:]]
            ours["job_points"] = [v - 65536 if v > 32767 else v for v in theirs["job_ap"]]
    number = r["map_id"]
    here = world.place(number)
    layer, x, y, facing = r["field_bytes"]
    if here.width and not (0 <= x - here.dx < here.width and 0 <= y - here.dy < here.height):
        lost.append("the place: it lies beside the phone's map")
    limit = (here.width or 256) - 1, (here.height or 256) - 1
    d["map_id"], d["player"] = number, [layer, min(max(x - here.dx, 0), limit[0]), min(max(y - here.dy, 0), limit[1]), facing]
    d["map_name"] = world.names.map_name(world.android_maps[number].name).decode("cp932") if number in world.android_maps else ""
    d["pad_after_name"] = ""
    vm = r["event_vm"]
    signed = lambda w: w - (1 << 32) if w >> 31 else w                                             # noqa: E731
    for bank in (1, 2, 3, 4):
        words = vm["flags"]["2"] if bank == 2 else vm["flags"][str(bank)][world.page]
        d["event_flags"][bank] = [signed(w) for w in words]
    for bank in (1, 3, 4):
        d["event_vars"][bank] = list(vm["vars"]["3"] if bank == 3 else vm["vars"][str(bank)][world.page])
    others = [p for p in range(A.PAGES) if p != world.page and any(any(vm["flags"][k][p]) for k in ("1", "3", "4"))]
    if others:
        lost.append("the event flags of other chapters")
    d["field_277"] = vm["timer_flags"] - 256 if vm["timer_flags"] > 127 else vm["timer_flags"]
    d["field_278"] = signed(vm["timer_ticks"])
    d["f1011"] = world.way_out(r["dungeon_reset"], -1)
    d["field_298"] = r["b_35ba0"]
    return P.encode_slot(d), lost


def empty_slot() -> bytes:
    b = bytearray(P.SLOT_SIZE)
    b[0] = P.FORMAT_MARKER
    b[4449] = P.checksum(bytes(b), 0, 4449)
    return bytes(b)


def new_android_file() -> bytes:
    """An empty ``save.bin``: the size and header that ``makeSaveFile`` and ``InitSystemSaveBuffer`` give it."""
    b = bytearray(A.FILE_SIZE)
    b[:4], b[5] = A.HEADER_MAGIC, 3
    return bytes(b)
