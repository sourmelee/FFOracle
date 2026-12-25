"""Where the phone's picture of a map lies in Android's, and which dumped map a lost one looks like.

Every chapter numbers its maps for itself, so a number says nothing; the picture does. 79 of the 1,076 Android maps of the chapters
that were never dumped draw the same place as a map of a dumped chapter (at least six cells in ten, most of them all). There the
known phone map gives the lost one its size and its cells. All others keep the size that Android gave them.
"""
from __future__ import annotations

from typing import Dict, Iterable, Mapping, Optional, Tuple

from .maps import Place
from .records import AndroidMap, PhoneMap

SURE = 0.4                  # share of equal cells below which the offset means nothing
ALIKE = 0.6                 # share of equal cells for two Android maps to be twins


def _rows(cells, width):
    return [cells[i:i + width] for i in range(0, len(cells), width)]


def offset(p: PhoneMap, a: AndroidMap) -> Optional[Tuple[float, int, int]]:
    """(share of equal cells, dx, dy) of the best place of the phone's picture in Android's."""
    if not p.cells[0] or not a.layers or not a.layers[0].cells:
        return None
    pairs = [(_rows(p.cells[0], p.width), _rows(a.layers[0].cells, a.width), False)]
    if p.cells[1] and len(a.layers) > 1 and a.layers[1].cells:
        pairs.append((_rows(p.cells[1], p.width), _rows(a.layers[1].cells, a.width), True))
    total = len(p.cells[0]) + (sum(1 for c in p.cells[1] if c) if len(pairs) > 1 else 0)
    spans = [range(min(0, big - small), max(0, big - small) + 1) for big, small in ((a.width, p.width), (a.height, p.height))]
    best = (-1, 0, 0)
    for dy in spans[1]:
        for dx in spans[0]:
            same, x0, x1 = 0, max(0, -dx), min(p.width, a.width - dx)
            for ours, theirs, drawn in pairs:
                for y in range(max(0, -dy), min(p.height, a.height - dy)):
                    for u, v in zip(ours[y][x0:x1], theirs[y + dy][x0 + dx:x1 + dx]):
                        if u == v and (u or not drawn):
                            same += 1
            if same > best[0]:
                best = same, dx, dy
    return best[0] / total, best[1], best[2]


def _arrivals(m) -> Dict[Tuple[int, int], Tuple[int, int, int]]:
    """{(event, which jump): (map, x, y)} of the map changes in a map's scripts."""
    out = {}
    for e in m.events:
        k = 0
        for c in e.commands:
            if len(c) > 2 and c[0] == 0x6B and c[1] == 2:
                v = {int.from_bytes(c[3 + 6 * i:5 + 6 * i], "big"): int.from_bytes(c[5 + 6 * i:9 + 6 * i], "big", signed=True) for i in range(c[2])}
                if 0 in v:
                    out[e.number, k] = v[0], v.get(2, -1), v.get(3, -1)
                    k += 1
    return out


def by_ways(ours: Mapping[int, PhoneMap], theirs: Mapping[int, AndroidMap], number: int) -> Optional[Tuple[int, int]]:
    """How far a map's cells are moved, from where the same doors of both editions lead to in it; None where they do not agree."""
    found = set()
    for n, m in ours.items():
        if n in theirs:
            b = _arrivals(theirs[n])
            for k, (to, x, y) in _arrivals(m).items():
                if to == number and x >= 0 and b.get(k, (None,))[0] == number:
                    found.add((b[k][1] - x, b[k][2] - y))
    return found.pop() if len(found) == 1 else None


def place(p: PhoneMap, a: AndroidMap, source: str = "dump") -> Place:
    if (p.width, p.height) == (a.width, a.height):
        return Place(0, 0, p.width, p.height, source)
    found = offset(p, a)
    dx, dy = found[1:] if found and found[0] >= SURE else (0, 0)
    return Place(dx, dy, p.width, p.height, source)


def likeness(a: AndroidMap, b: AndroidMap) -> float:
    """Share of cells that two Android maps of one size draw alike."""
    if (a.width, a.height) != (b.width, b.height) or a.sheets[0][0] != b.sheets[0][0] or not a.layers or not b.layers:
        return 0.0
    same = total = 0
    for x, y in zip(a.layers[:3], b.layers[:3]):
        if x.cells is None and y.cells is None:
            continue
        n = a.width * a.height
        u, v = x.cells or [0] * n, y.cells or [0] * n
        total += n
        same += sum(map(int.__eq__, u, v))
    return same / total if total else 0.0


class Known:
    """The dumped phone maps with Android's record of each."""

    def __init__(self, rows: Iterable[Tuple[object, int, PhoneMap, AndroidMap]]):
        self.maps: Dict[tuple, list] = {}
        for chapter, number, p, a in rows:
            if a.layers and a.layers[0].cells:
                self.maps.setdefault((a.width, a.height, a.sheets[0][0]), []).append((chapter, number, p, a))

    def twin(self, a: AndroidMap, without=()) -> Optional[tuple]:
        """(likeness, chapter, map, PhoneMap, AndroidMap, Place) of the dumped map that looks most like ``a``, or None."""
        best = None
        for chapter, number, p, b in self.maps.get((a.width, a.height, a.sheets[0][0]), ()):
            if chapter not in without:
                same = likeness(a, b)
                if same >= ALIKE and (best is None or same > best[0]):
                    best = same, chapter, number, p, b
        return (*best, place(best[3], best[4], f"map {best[2]} of chapter {best[1]}")) if best else None
