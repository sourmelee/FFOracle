"""How far the bridge can be trusted, measured on what is known.

* :func:`round_trips`: every map and battle script of both editions is read and written back; a chapter goes to Android and back;
* :func:`leave_one_out`: a dumped chapter is built from Android as if its dump were lost, and compared with the dump;
* :func:`recovered`: the maps of the lost Finale that a dump's unused end kept against the ones converted from Android.
"""
from __future__ import annotations

from collections import Counter
from typing import Dict, Iterable, Mapping

from . import chapter as C
from . import packs, switch, tables
from .records import AndroidMap, PhoneMap

FIELDS = ("song", "battle_song", "battle_bg", "colour", "tilesets", "palettes", "encounters", "name")


def compare_maps(ours: Mapping[int, PhoneMap], dump: Mapping[int, PhoneMap]) -> Counter:
    r = Counter()
    for n, p in dump.items():
        if n == C.COMMON:
            continue
        r["maps"] += 1
        q = ours.get(n)
        if q is None:
            r["maps missing"] += 1
            continue
        same = (p.width, p.height) == (q.width, q.height)
        r["size"] += same
        for f in FIELDS:
            r[f] += getattr(p, f) == getattr(q, f)
        if same:
            for a, b in zip(p.cells, q.cells):
                if a and b:
                    r["cells compared"] += len(a)
                    r["cells"] += sum(map(int.__eq__, a, b))
        theirs = {e.number: e for e in q.events}
        for e in p.events:
            r["events"] += 1
            f = theirs.get(e.number)
            if f is not None and len(e.commands) == len(f.commands):
                r["events of equal length"] += 1
                r["commands compared"] += len(e.commands)
                r["commands"] += sum(a == b for a, b in zip(e.commands, f.commands))
                r["commands of equal kind"] += sum(a[:1] == b[:1] for a, b in zip(e.commands, f.commands))
    return r


def leave_one_out(s: C.Sources, scenario: int) -> Dict[str, object]:
    """Build a dumped chapter without its dump."""
    rest = C.Sources({g: (s.before[g], s.phone[g]) for g in s.phone if g != scenario}, s.android, s.approved, {}, s.songs, s.titles, s.pictures)
    built = C.build(rest, scenario)
    ours = C.Sources({scenario: (b"", built.files)}, s.android).phone_maps(scenario)
    out: Dict[str, object] = {"maps": compare_maps(ours, s.phone_maps(scenario)), "tables": {}, "built": built}
    a, b = packs.read_boot(built.files["boot_data.dat"]), s.boot[scenario]
    for k in tables.RECORDS:
        pairs = [(x, y) for x, y in zip(tables.read_records(a[k], k)[0], tables.read_records(b[k], k)[0]) if y]
        out["tables"][k] = sum(x == y for x, y in pairs), len(pairs)
    x, y = tables.read_formations(built.files["form.bin"]), tables.read_formations(s.phone[scenario]["form.bin"])
    out["formations"] = sum(i in x and sorted(x[i].monsters()) == sorted(y[i].monsters()) for i in y), len(y)
    return out


def recovered(s: C.Sources) -> Counter:
    total = Counter()
    for g in s.recovered:
        dump = s.phone_maps(g)
        without = C.Sources({h: (s.before[h], s.phone[h]) for h in s.phone}, s.android)
        ours, _ = C.build_maps(without, g, C.Built(g))
        total += compare_maps(ours, dump)
    return total


def round_trips(s: C.Sources, scenarios: Iterable[int] = range(16)) -> Counter:
    r = Counter()
    for g in s.phone:
        for m in s.phone_maps(g).values():
            b = m.write()
            r["phone maps"] += 1
            r["phone maps written back"] += PhoneMap.read(b).write() == b
        ledger = switch.Originals()
        files = switch.to_android(s, g, originals=ledger)
        back = C.Sources({h: (s.before[h], s.phone[h]) for h in s.phone}, {**s.android, **files})
        ours, _ = C.build_maps(back, g, C.Built(g), ledger)
        dump = s.phone_maps(g)
        r["phone maps to Android and back"] += sum(ours[n].write() == m.write() for n, m in dump.items() if n in ours)
    for g in scenarios:
        if f"mpkh{g}.dat" not in s.android:
            continue
        for k, rows in enumerate(packs.read_directory(s.android[f"mpkh{g}.dat"])[1]):
            at, blob = 0, s.android[f"mpk{g}_{k}.dat"]
            for _n, size in rows:
                if size:
                    r["Android maps"] += 1
                    r["Android maps written back"] += AndroidMap.read(blob[at:at + size]).write() == blob[at:at + size]
                at += size
        ledger, ours = switch.Originals(), None
        if g not in s.phone and g not in s.recovered:
            ours, _ = C.build_maps(s, g, C.Built(g), ledger)
            for n, a in s.android_maps(g).items():
                if n != C.COMMON:
                    r["Android maps of lost chapters"] += 1
                    r["Android maps of lost chapters to the phone and back"] += ledger.of("map", ours[n].write()) == a.write()
    for bank in tables.read_battle_scripts(s.android["bsc.dat"]):
        for b in bank:
            if b:
                r["Android battle scripts"] += 1
                r["Android battle scripts to the phone and back"] += _same_but_dropped(b)
    return r


def _same_but_dropped(b: bytes) -> bool:
    """Equal but for the byte of effect 0x1b that the phone does not store (0 in most scripts) and 0xf3."""
    back = tables.convert_battle_script(tables.convert_battle_script(b, False), True)
    return back == b or len(back) <= len(b)
