"""Whole maps from one version to the other.

The two records hold the same map (``records.py``): the same sheets and tile numbers, the same events under the same numbers.
Android made many maps wider for its wider screen (159 of the 522 that both have), nearly always by drawing columns at the
sides; everything that names a cell moved with it. A :class:`Place` says where the phone's picture of a map lies in Android's.
It is known for every dumped map, and for a map that was never dumped when another chapter has the map of that number
(``twins.py``). Without one the map keeps Android's size, which the phone program takes as well (at most 255 x 255).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, Tuple

from . import ends, scripts
from .records import ATTR0, FAR, WORLD3D, AndroidMap, Event, Layer, PhoneMap
from .scripts import Report

#: common events whose constants in bank 2 name a place: {event: (variable of the map or None, x, y)}
PLACES_IN_CALLS = {260: (0, 2, 3), 269: (0, 1, 2)}                          # 269 leaves a vehicle there
IMMEDIATE = 10
#: 0x2f FillMapRect: layer on the phone -> on Android (tiles 0, 1, then the attribute codes of layer 0, 1)
FILL_LAYER = {0: 0, 1: 1, 2: 3, 3: 4}
FILL_LAYER_BACK = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3}
#: event record: Android has three bytes more, at 48 to 50 (0 but for 112 of 18,833 events)
EXTRA_AT, EXTRA = 48, 3
#: ways to start (byte 8) of events that run by themselves; they stand in a corner and did not move with the picture
PARKED = (4, 7)


@dataclass(frozen=True)
class Place:
    """The phone's cell (0, 0) is Android's (dx, dy); ``width`` x ``height`` is the size on the phone."""
    dx: int = 0
    dy: int = 0
    width: int = 0
    height: int = 0
    source: str = "Android's size"
    sure: bool = False                                                                            # the pictures or several events agree
    anchors: Tuple[Tuple[int, int, int, int], ...] = ()                                           # (Android's x, y, dx, dy) of doors and events, where a room was widened in its middle

    def at(self, x: int, y: int, back: bool = False) -> Tuple[int, int]:
        """The move of one cell: that of the nearest door or event known in both, else the whole picture's. ``back``: x, y are the phone's."""
        near = min(((max(abs(x - ax + back * dx), abs(y - ay + back * dy)), (dx, dy) != (self.dx, self.dy), dx, dy) for ax, ay, dx, dy in self.anchors), default=None)
        return near[2:] if near and near[0] <= NEAR else (self.dx, self.dy)


NEAR = 6                                                                                          # cells


def another_room(a: AndroidMap, there: Optional[Place]) -> bool:
    """Android built the room anew, more than twice as large: two or more events of it have no cell in the phone's picture."""
    if there is None or 2 * there.width * there.height >= a.width * a.height:
        return False
    out = [e for e in a.events if e.head[4] and e.head[2] + e.head[3] > 8                          # those in the corner wait there on both
           and not (e.head[2] - there.dx < there.width and e.head[2] + e.head[4] - there.dx > 0 and e.head[3] - there.dy < there.height and e.head[3] + e.head[5] - there.dy > 0)]
    return len(out) > 1


class Places(Dict[int, Place]):
    """The places of a chapter's maps. ``other``: (scenario, map) -> the place in another chapter, for the doors of the open world."""

    def __init__(self, rows=(), other: Optional[Callable[[int, int], Optional[Place]]] = None):
        super().__init__(rows)
        self.other = other


def _s16(b, p):
    return int.from_bytes(b[p:p + 2], "big", signed=True)


def _put(c: bytes, p: int, value: int, size: int) -> bytes:
    return c[:p] + value.to_bytes(size, "big", signed=size > 1) + c[p + size:]


def move(commands: List[bytes], here: Place, places: Mapping[int, Place], back: bool, limits: Tuple[int, int], report: Report) -> List[bytes]:
    """The commands with every named cell moved from Android's to the phone's picture (``back``: the other way)."""
    sign = 1 if back else -1
    out, known, scenario = list(commands), {}, None
    moved = set()
    branches: Dict[int, tuple] = {}                                                               # line that a jump leads to -> what was set before the jump

    def cell(i, px, py, size, place, bounds=None):
        c = out[i]
        read = lambda p: _s16(c, p) if size > 1 else c[p]                                       # noqa: E731
        dx, dy = place.at(read(px), read(py), back) if px is not None and py is not None else (place.dx, place.dy)
        for p, d, k in ((px, dx, 0), (py, dy, 1)):
            if p is None or not d:
                continue
            v = read(p)
            n = v + sign * d
            if bounds and not 0 <= n < bounds[k]:
                report.lost(f"{c[0]:#04x}: cell outside the phone's map")
                n = min(max(n, 0), bounds[k] - 1)
            if size == 1:
                n = min(max(n, 0), 255)
            c = _put(c, p, n, size)
        out[i] = c

    def hidden(there, x, y):
        """An arrival in the corner, outside the phone's picture, where an event waits for the player: the corner on both."""
        dx, dy = there.at(x, y)
        return not back and not (0 <= x - dx < there.width and 0 <= y - dy < there.height) and x < there.width and y < there.height

    for i, c in enumerate(commands):
        if i in branches and scenario is None and not known:
            known, scenario = dict(branches[i][0]), branches[i][1]
        if not c:
            continue
        op = c[0]
        if op in ends.TARGET and ends.target(c) > i and (known or scenario is not None):
            branches.setdefault(ends.target(c), (dict(known), scenario))
        if op == 0x20:                                                                       # an actor put at a cell
            cell(i, 5 if c[1] & 2 and not c[2] & 4 else None, 6 if c[1] & 4 and not c[2] & 8 else None, 1, here, limits)
        elif op == 0x2F:
            cell(i, None if c[4] & 2 else 7, None if c[4] & 4 else 9, 2, here)
        elif op == 0x3D and c[3] in (5, 6) and _s16(c, 6) == 1 and c[13] == IMMEDIATE and not c[1] & 0b111110:
            which = _s16(c, 8)                                                               # the player's or an event's x or y
            at = 18
            d = {1: here.dx, 2: here.dy}.get(which, 0)
            if d:
                out[i] = _put(c, at, int.from_bytes(c[at:at + 4], "big", signed=True) + sign * d, 4)
        elif op in (0x41, 0x55, 0x5E) and not c[1] & 0b1101:                                  # a way to a map; 0x5E: where a dungeon is left
            there = places.get(_s16(c, 2))
            if there and _s16(c, 6) >= 0 and not hidden(there, _s16(c, 6), _s16(c, 8)):
                cell(i, 6, 8, 2, there)
        elif op == 0x6B and c[1] == 2:
            for k in range(c[2]):
                known[int.from_bytes(c[3 + 6 * k:5 + 6 * k], "big")] = i, 5 + 6 * k
        elif op == 0x66 and not c[2] & 1:
            rule = PLACES_IN_CALLS.get(_s16(c, 3))
            if rule and all(v in known for v in rule):
                value = lambda v: int.from_bytes(out[known[v][0]][known[v][1]:known[v][1] + 4], "big", signed=True)   # noqa: E731
                other = getattr(places, "other", None)
                there = other(scenario, value(rule[0])) if scenario is not None and other else places.get(value(rule[0]))
                if there and _s16(c, 3) == 269 and scenario is None and not (value(rule[1]) - there.dx < there.width and value(rule[2]) - there.dy < there.height):
                    there = here                                                                   # a flight's map stands for the world it is shown over
                if there and not hidden(there, value(rule[1]), value(rule[2])):
                    for v, d in zip(rule[1:], there.at(value(rule[1]), value(rule[2]), back)):
                        if d and value(v) >= 0 and known[v] not in moved:
                            line, p = known[v]
                            moved.add(known[v])
                            out[line] = _put(out[line], p, value(v) + sign * d, 4)
            known = {}
            scenario = None
        elif op == 0x03 and len(c) == 17 and c[2:7] == b"\0\0\5\0\3":                              # variable 5:3: the next change of the map leads to another chapter
            scenario = int.from_bytes(c[13:17], "big", signed=True)
        elif op == 0x57:
            known, scenario = {}, None
    return out


def _layers(c: bytes, to_android: bool, report: Report) -> bytes:
    if not c or c[0] != 0x2F or c[4] & 1:
        return c
    layer = _s16(c, 5)
    table = FILL_LAYER if to_android else FILL_LAYER_BACK
    if layer not in table:
        report.lost(f"0x2f: layer {layer}")
        return scripts.NOTHING
    if not to_android and layer == 2:
        report.lost("0x2f: third picture layer drawn on the second")
    return _put(c, 5, table[layer], 2)


def _event(e: Event, to_android: bool, here: Place, places, limits, report: Report, twin: Optional[Event] = None) -> Event:
    commands = scripts.convert_all(e.commands, to_android, report) if to_android else list(e.commands)
    commands = [_layers(c, to_android, report) for c in commands]
    commands = move(commands, here, places, to_android, limits, report)
    head = e.head
    if to_android:
        head = head[:EXTRA_AT] + bytes(EXTRA) + head[EXTRA_AT:]
        sign = 1
    else:
        commands = scripts.convert_all(commands, False, report)
        if any(head[EXTRA_AT:EXTRA_AT + EXTRA]):
            report.lost("event record: Android's extra bytes")
        head = head[:EXTRA_AT] + head[EXTRA_AT + EXTRA:]
        sign = -1
    if e.head[4] or e.head[5]:                                                                # a size: the event has a place on the map
        dx, dy = here.at(e.head[2], e.head[3], to_android)
        x, y = e.head[2] + sign * dx, e.head[3] + sign * dy
        w, h = e.head[4], e.head[5]
        if to_android and (e.head[8] in PARKED if twin is None else twin.head[2:4] == e.head[2:4]):
            x, y = e.head[2], e.head[3]
        if not to_android:                                                                    # keep the part that is on the phone's map
            x2, y2 = min(x + w, limits[0]), min(y + h, limits[1])
            x, y = max(x, 0), max(y, 0)
            if x2 <= x or y2 <= y:                                                            # one that nobody walks into, parked in the corner: Android left it there
                x, y = min(e.head[2], limits[0] - 1), min(e.head[3], limits[1] - 1)
            elif dx or dy or (x2 - x, y2 - y) != (w, h):
                w, h = x2 - x, y2 - y
        head = head[:2] + bytes([x & 255, y & 255, w, h]) + head[6:]
    return Event(head, commands)


def _areas(areas, here: Place, sign: int, limits):
    out = []
    for number, rate, x, y, w, h in areas:
        x2, y2 = min(x + w + sign * here.dx, limits[0]), min(y + h + sign * here.dy, limits[1])
        x, y = max(x + sign * here.dx, 0), max(y + sign * here.dy, 0)
        if x2 > x and y2 > y:
            out.append((number, rate, x, y, x2 - x, y2 - y))
    return out


def _rotate(argb: int) -> int:
    """Phone AARRGGBB -> Android RRGGBBAA."""
    return (argb << 8 | argb >> 24) & 0xFFFFFFFF


def to_phone(a: AndroidMap, name: bytes = b"", place: Optional[Place] = None, places: Mapping[int, Place] = {}, twin: Optional[Tuple[PhoneMap, AndroidMap]] = None,
             report: Optional[Report] = None, stand_ins: Mapping[Tuple[int, int], Optional[int]] = {}) -> PhoneMap:
    """The phone's record of an Android map. ``stand_ins``: tiles that only Android's sheets have. ``twin``: the phone's and Android's record of the same map in another chapter; cells that
    Android's two records share are then taken from the phone."""
    report = Report() if report is None else report
    place = place or Place(0, 0, a.width, a.height)
    w, h = place.width or a.width, place.height or a.height
    m = PhoneMap(shows_name=a.shows_name, tilesets=(a.sheets[0][0], a.sheets[1][0]), palettes=(a.sheets[0][1], a.sheets[1][1]), width=w, height=h,
                 map_flags=a.clear_cell & 0xFFFF, colour=(a.colour >> 8 | a.colour << 24) & 0xFFFFFFFF, song=a.song, battle_song=a.battle_song, battle_bg=a.battle_bg,
                 encounters=a.encounters, name=name)
    layer, x, y, facing = a.entry
    dx, dy = place.at(x, y)
    m.entry = layer, min(max(x - dx, 0), 255), min(max(y - dy, 0), 255), facing

    def window(cells, empty):
        if cells is None:
            return None
        return [cells[(j + place.dy) * a.width + i + place.dx] if 0 <= i + place.dx < a.width and 0 <= j + place.dy < a.height else empty for j in range(h) for i in range(w)]
    get = lambda k: a.layers[k] if k < len(a.layers) else Layer()                               # noqa: E731
    flags = 0
    for k in (0, 1):
        source = get(k)
        cells = window(source.cells, 0)
        if k == 1:
            above = window(get(2).cells, 0)
            if above and any(above):                                                          # Android's third picture layer
                cells = cells or [0] * (w * h)
                both = sum(1 for u, v in zip(cells, above) if u and v)
                if both:
                    report.lost("cells with three picture layers", None)
                cells = [u or v for u, v in zip(cells, above)]
        if cells is not None:
            flags |= 1 << k | {8: 3, 0: 0}.get(source.unknown8, 1) << 4 + 2 * k
            m.cells[k] = [c & 0xFFF for c in cells]
        codes = window(source.attributes, 0)
        if codes is not None:
            if any(c > 15 for c in codes):
                report.lost("attribute codes above 15")
                codes = [c if c < 16 else {17: 6, 16: 0}.get(c, 0) for c in codes]
            flags |= ATTR0 << k
            m.attributes[k] = codes
        if source.wrap_x:
            flags |= 1 << 24 + k
        if source.wrap_y:
            flags |= 1 << 26 + k
    if a.overhead:
        flags |= 4
    if a.teleport:
        flags |= 1 << 8
    if a.terrain_background:
        flags |= WORLD3D
    if a.far[0]:
        flags |= FAR
        m.far = a.far[1], a.far[2]
    m.flags = flags
    if m.tilesets[1] == -1 and any(c > 255 for cells in m.cells if cells for c in cells):
        report.lost("cells of a sheet that is not loaded")
        m.cells = [[c if c < 256 else 0 for c in cells] if cells else None for cells in m.cells]
    if twin:
        _borrow(m, a, place, twin)
        _borrow_header(m, a, twin)
    for k in (0, 1):
        for i, c in enumerate(m.cells[k] or ()):
            sheet = m.tilesets[c >> 8] if c and c < 512 else -1
            if (sheet, c & 255) in stand_ins:
                tile = stand_ins[sheet, c & 255]
                m.cells[k][i] = 0 if tile is None else c & 256 | tile
                report["tiles that only Android's sheets have, replaced"] += 1
    limits = w, h
    m.areas = _areas(a.areas, place, -1, limits)
    m.events = [_event(e, False, place, places, limits, report) for e in a.events]
    return m


def _borrow(m: PhoneMap, a: AndroidMap, place: Place, twin: Tuple[PhoneMap, AndroidMap]):
    """Where Android draws the same as in the twin, the phone does too."""
    p, b = twin
    if (p.width, p.height) != (m.width, m.height) or (a.width, a.height) != (b.width, b.height) or p.tilesets != m.tilesets:
        return
    pictures = [(a.layers[k].cells, b.layers[k].cells) for k in range(3)]
    for y in range(m.height):
        for x in range(m.width):
            i, j = y * m.width + x, (y + place.dy) * a.width + x + place.dx
            if not (0 <= x + place.dx < a.width and 0 <= y + place.dy < a.height):
                same = True
            else:
                same = all((s or t) is None or (s and t and s[j] == t[j]) or (not any(s or ()) and not any(t or ())) for s, t in pictures)
            if same:
                for k in (0, 1):
                    if m.cells[k] is not None and p.cells[k] is not None:
                        m.cells[k][i] = p.cells[k][i]


def _borrow_header(m: PhoneMap, a: AndroidMap, twin: Tuple[PhoneMap, AndroidMap]):
    """What Android writes alike in the two chapters, the phone writes as in the known one."""
    p, b = twin
    for ours, theirs in (("shows_name", "shows_name"), ("colour", "colour"), ("map_flags", "clear_cell"), ("song", "song"), ("battle_song", "battle_song"),
                         ("battle_bg", "battle_bg"), ("encounters", "encounters")):
        if getattr(a, theirs) == getattr(b, theirs):
            setattr(m, ours, getattr(p, ours))
    if a.entry == b.entry and (p.width, p.height) == (m.width, m.height):
        m.entry = p.entry
    walls = 0xF << 24
    if (p.width, p.height) == (m.width, m.height) and [(x.wrap_x, x.wrap_y) for x in a.layers[:2]] == [(x.wrap_x, x.wrap_y) for x in b.layers[:2]]:
        m.flags = m.flags & ~walls | p.flags & walls
    if m.cells[0] is not None and p.cells[0] is not None and m.cells[1] is not None and p.cells[1] is not None:
        m.flags = m.flags & ~0xF4 | p.flags & 0xF4


def to_android(p: PhoneMap, name: int = 0, place: Optional[Place] = None, places: Mapping[int, Place] = {}, twin: Optional[AndroidMap] = None,
               report: Optional[Report] = None) -> AndroidMap:
    """The Android record of a phone map. ``twin``: Android's own record of it, for the columns that the phone does not have."""
    report = Report() if report is None else report
    place = place if twin is not None and place else Place(0, 0, p.width, p.height)
    w, h = (max(twin.width, p.width + place.dx), max(twin.height, p.height + place.dy)) if twin is not None else (p.width, p.height)
    f, moved = p.flags, {e.number: e for e in twin.events} if twin is not None else {}
    a = AndroidMap(version=2, shows_name=p.shows_name, name=name, width=w, height=h, clear_cell=p.map_flags, colour=_rotate(p.colour), song=p.song, battle_song=p.battle_song,
                   battle_bg=p.battle_bg, encounters=p.encounters, entry=(p.entry[0], p.entry[1] + place.dx, p.entry[2] + place.dy, p.entry[3]),
                   sheets=((p.tilesets[0], p.palettes[0]), (p.tilesets[1], p.palettes[1])), far=(1, *p.far) if f & FAR else (0, 0, 0),
                   overhead=f >> 2 & 1, teleport=f >> 8 & 1, terrain_background=f >> 11 & 1)

    def spread(cells, k, attribute=False):
        if cells is None:
            return None
        base = None
        if twin is not None and k < len(twin.layers):
            base = twin.layers[k].attributes if attribute else twin.layers[k].cells
        out = [p.map_flags if k == 0 and not attribute else 0] * (w * h)
        if base:
            for y in range(twin.height):
                out[y * w:y * w + twin.width] = base[y * twin.width:(y + 1) * twin.width]
        for y in range(p.height):
            for x in range(p.width):
                if 0 <= x + place.dx < w and 0 <= y + place.dy < h:
                    out[(y + place.dy) * w + x + place.dx] = cells[y * p.width + x]
        return out
    for k in (0, 1):
        speed = {1: 16, 2: 8, 3: 8}.get(f >> 4 + 2 * k & 3, 0)
        layer = Layer(speed, speed, f >> 24 + k & 1, f >> 26 + k & 1, spread(p.cells[k], k))
        codes = spread(p.attributes[k], k, True)
        layer.attributes = bytes(codes) if codes is not None and layer.cells is not None else None
        layer.flags = int(layer.cells is not None), int(layer.attributes is not None), 0
        a.layers.append(layer)
    a.layers += [Layer(), Layer(16, 16)]
    a.areas = _areas(p.areas, place, 1, (w, h))
    a.events = [_event(e, True, place, places, (w, h), report, moved.get(e.number)) for e in p.events]
    return a


#: figures that the phone's program has places for on a map: 32 with the player (class_10.field_327 has 32 rows; the rest is passed over in
#: the order of the file). Android has more, and five maps of the lost chapters use them.
FIGURES = 31
#: commands whose operands are values, texts or jumps, not figures
_NO_FIGURE = {0x00, 0x01, 0x03, 0x04, 0x05, 0x32, 0x36, 0x3B, 0x3D, 0x3F, 0x4F, 0x6B}


def _figures_named(c: bytes) -> List[int]:
    """Events that a command moves, places, dresses or hangs an effect on, where it names them itself."""
    op = c[0] if c else 0
    if op == 0x68 and len(c) > 4 and not c[3] & 4:
        return [c[1]]
    if op == 0x20 and len(c) > 3 and not c[2] & 1:
        return [c[3]]
    if op == 0x5A and len(c) > 5 and not c[3] & 1:
        return [c[4]] + ([c[5]] if c[1] == 3 and not c[3] & 2 else [])
    if op == 0x25 and len(c) > 14:
        return [c[at + 1] for at in (6, 10) if c[at] == 0]
    return []


PLAYER = 125


def without_ghosts(m: PhoneMap, report: Report):
    """Android's scripts sometimes move an event that has no figure, and Android passes over it. The phone's program stops there
    (class_10: the figure is null), so these commands go."""
    figures = {e.number & 255 for e in m.events if e.head[7] == 0} | {PLAYER}
    for e in m.events:
        for i, c in enumerate(e.commands):
            if e.head[7] and c[:1] == b"\x6b" and e.commands[i + 1:i + 2] and e.commands[i + 1][:4] == b"\x66\x01\x00\x01":
                at = c.find(b"\0\x06\0\0\0\x01", 3)
                if at > 0 and not (at - 3) % 6:                                                       # a way that opens its own picture first
                    e.commands[i] = c[:at + 5] + b"\0" + c[at + 6:]
                    report["doors without a figure, not opened"] += 1
                continue
            if any(k not in figures for k in _figures_named(c)):
                e.commands[i] = scripts.NOTHING
                report["commands for an event without a figure taken out"] += 1


def order_figures(m: PhoneMap) -> List[int]:
    """Where a map has more figures than the phone shows, the ones that do nothing and that no command names go to the end, those
    without a picture first of all; the program looks events up by their number. Those that are still too many go: the phone's program
    stops when an event has no figure (``class_10.method_447``). The numbers of the figures left out."""
    figures = [e for e in m.events if e.head[7] == 0]
    if len(figures) <= FIGURES:
        return []
    named = {b for e in m.events for c in e.commands if c and c[0] not in _NO_FIGURE for b in c[1:]}

    def rank(e):
        if e.head[7] != 0 or e.commands or e.number in named:
            return 0
        return 1 if e.head[0x2B] << 8 | e.head[0x2C] else 2
    m.events.sort(key=rank)
    left = [e for e in m.events if e.head[7] == 0][FIGURES:]
    for e in left:
        if e.commands:                                                                                # its script may still be called
            e.head = e.head[:7] + b"\x01" + e.head[8:]
        else:
            m.events.remove(e)
    return [e.number for e in left]


def two_sides(m: PhoneMap, scenario: int, report: Report):
    """Android keeps a third party and a third bag for scenes with others (op 0x71). The phone has two of each and stops at a third: the
    other side's take their place, which a chapter of one side leaves empty and the end of the Finale no longer needs."""
    other = 0 if scenario in (3, 5, 7, 9) else 1
    for e in m.events:
        for i, c in enumerate(e.commands):
            if c and c[0] == 0x71 and len(c) == 4 and (c[1] & 1 and c[2] > 1 or c[1] & 2 and c[3] > 1):
                e.commands[i] = bytes([0x71, c[1], other if c[2] > 1 else c[2], other if c[3] > 1 else c[3]])
                report["a third party or bag, the other side's on a phone"] += 1
