"""Map records of both versions, read and written without loss.

``PhoneMap`` is the i-mode record (``class_10.method_190``), ``AndroidMap`` the Android one (``FieldClass::LoadMapInfo``);
layouts: ``ffd/mobile/maps.py`` and ``ffd/field/map_header.py``. ``read`` followed by ``write`` gives the same bytes for every
map of the dumps and of the Android archive (``tools/bridge.py check``). Events keep their record bytes and commands as they are.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

TILES0, TILES1, WORLD3D, ATTR0, ATTR1, FAR = 1, 2, 1 << 11, 1 << 16, 1 << 17, 1 << 20


@dataclass
class Event:
    head: bytes                                                  # 60 bytes on the phone, 63 on Android
    commands: List[bytes]

    @property
    def number(self) -> int:
        return self.head[0] << 8 | self.head[1]


def _events(b: bytes, p: int, size: int) -> Tuple[List[Event], int]:
    count, p, out = b[p], p + 1, []
    for _ in range(count):
        head = bytes(b[p:p + size])
        n, p = struct.unpack_from(">H", b, p + size)[0], p + size + 2
        commands = []
        for _ in range(n):
            commands.append(bytes(b[p + 1:p + 1 + b[p]]))
            p += 1 + b[p]
        out.append(Event(head, commands))
    return out, p


def _write_events(events: List[Event], size: int) -> bytes:
    if len(events) > 255:
        raise ValueError(f"{len(events)} events in a map, 255 is the most")
    out = bytearray([len(events)])
    for e in events:
        if len(e.head) != size:
            raise ValueError(f"event record of {len(e.head)} bytes, {size} expected")
        out += e.head + struct.pack(">H", len(e.commands))
        for c in e.commands:
            if len(c) > 255:
                raise ValueError(f"command {c[0]:#04x} of {len(c)} bytes, 255 is the most")
            out += bytes([len(c)]) + c
    return bytes(out)


@dataclass
class PhoneMap:
    shows_name: int = 0
    tilesets: Tuple[int, int] = (-1, -1)
    palettes: Tuple[int, int] = (0, 0)
    width: int = 1
    height: int = 1
    map_flags: int = 0                                           # u16
    colour: int = 0xFF000000
    song: int = 0
    battle_song: int = 0
    battle_bg: Tuple[int, int, int, int] = (0, 0, 0, 0)          # background, on water, their variants
    encounters: int = 0
    entry: Tuple[int, int, int, int] = (0, 0, 0, 0)              # layer, x, y, direction
    far: Tuple[int, int] = (0, 0)
    flags: int = 0                                               # TILES0 ...
    name: bytes = b""                                            # Shift-JIS
    cells: List[Optional[List[int]]] = field(default_factory=lambda: [None, None])
    attributes: List[Optional[List[int]]] = field(default_factory=lambda: [None, None])   # one 4-bit code per cell
    spare: List[Optional[bytes]] = field(default_factory=lambda: [None, None])            # the codes of the row's unused cells
    areas: List[Tuple[int, ...]] = field(default_factory=list)   # formation set, rate, x, y, w, h
    events: List[Event] = field(default_factory=list)

    HEAD = ">iBbbBBBBHIBB4BB4B2BI"

    @classmethod
    def read(cls, b: bytes) -> "PhoneMap":
        v = struct.unpack_from(cls.HEAD, b, 0)
        m = cls(v[1], (v[2], v[3]), (v[4], v[5]), v[6], v[7], v[8], v[9], v[10], v[11], tuple(v[12:16]), v[16], tuple(v[17:21]), tuple(v[21:23]), v[23])
        m.name = bytes(b[35:35 + b[34]])
        p, n = 35 + b[34], m.width * m.height
        sheets = sum(t != -1 for t in m.tilesets)
        if m.flags & 3 == 3:
            c = [int.from_bytes(b[p + 3 * i:p + 3 * i + 3], "big") for i in range(n)]
            m.cells, p = [[x & 4095 for x in c], [x >> 12 for x in c]], p + 3 * n
        elif m.flags & 3:
            c = list(b[p:p + n]) if sheets == 1 else list(struct.unpack_from(f">{n}H", b, p)) if sheets == 2 else [0] * n
            m.cells, p = [c, None] if m.flags & 1 else [None, c], p + sheets * n
        for k in range(2):
            if m.flags & ATTR0 << k:
                row = m.width // 2 + 1
                raw, p = b[p:p + row * m.height], p + row * m.height
                codes = [raw[y * row + x // 2] >> (x % 2 * 4) & 15 for y in range(m.height) for x in range(2 * row)]
                m.attributes[k] = [codes[y * 2 * row + x] for y in range(m.height) for x in range(m.width)]
                m.spare[k] = bytes(codes[y * 2 * row + x] for y in range(m.height) for x in range(m.width, 2 * row))
        n, p = b[p], p + 1
        m.areas = [struct.unpack_from(">h5B", b, p + 7 * i) for i in range(n)]
        p += 7 * n
        if p != v[0] + 4:
            raise ValueError(f"map ends at {p}, its events begin at {v[0] + 4}")
        m.events, p = _events(b, p, 60)
        if p != len(b):
            raise ValueError(f"map ends at {p} of {len(b)}")
        return m

    def write(self) -> bytes:
        w, h = self.width, self.height
        if not (0 < w < 256 and 0 < h < 256):
            raise ValueError(f"a phone map has at most 255 x 255 cells, not {w} x {h}")
        sheets, body = sum(t != -1 for t in self.tilesets), bytearray(bytes([len(self.name)]) + self.name)
        a, b = self.cells
        if self.flags & 3 == 3:
            for x, y in zip(a, b):
                body += (x | y << 12).to_bytes(3, "big")
        elif self.flags & 3 and sheets:
            c = a if self.flags & 1 else b
            body += bytes(c) if sheets == 1 else struct.pack(f">{len(c)}H", *c)
        for k in range(2):
            if self.flags & ATTR0 << k:
                row, codes = 2 * (w // 2 + 1), self.attributes[k]
                spare = self.spare[k] or bytes((row - w) * h)
                for y in range(h):
                    line = codes[y * w:(y + 1) * w] + list(spare[y * (row - w):(y + 1) * (row - w)])
                    body += bytes(line[i] | line[i + 1] << 4 for i in range(0, row, 2))
        body += bytes([len(self.areas)]) + b"".join(struct.pack(">h5B", *x) for x in self.areas)
        head = struct.pack(self.HEAD, 34 + len(body) - 4, self.shows_name, *self.tilesets, *self.palettes, w, h, self.map_flags, self.colour, self.song, self.battle_song,
                           *self.battle_bg, self.encounters, *self.entry, *self.far, self.flags)
        return head + bytes(body) + _write_events(self.events, 60)


@dataclass
class Layer:
    unknown8: int = 0
    unknown_c: int = 0
    wrap_x: int = 0
    wrap_y: int = 0
    cells: Optional[List[int]] = None                            # slot << 8 | tile (stored low byte first, all else is big-endian)
    second: Optional[bytes] = None
    attributes: Optional[bytes] = None
    flags: Tuple[int, int, int] = (0, 0, 0)                      # tiles, attributes, second plane as stored


@dataclass
class AndroidMap:
    version: int = 0
    shows_name: int = 0
    name: int = 0                                                # number in system_message.dat
    width: int = 1
    height: int = 1
    clear_cell: int = 0
    colour: int = 0xFF000000
    song: int = 0
    battle_song: int = 0
    battle_bg: Tuple[int, int, int, int] = (0, 0, 0, 0)
    encounters: int = 0
    layers: List[Layer] = field(default_factory=list)
    entry: Tuple[int, int, int, int] = (0, 0, 0, 0)
    sheets: Tuple[Tuple[int, int], Tuple[int, int]] = ((-1, 0), (-1, 0))
    far: Tuple[int, int, int] = (0, 0, 0)                        # present, template, palette
    layer_animation: Tuple[int, ...] = (0, 0, 0, 0, 0)
    overhead: int = 0
    teleport: int = 0
    terrain_background: int = 0
    clamps_camera: int = 0
    areas: List[Tuple[int, ...]] = field(default_factory=list)
    events: List[Event] = field(default_factory=list)

    HEAD = ">BBhhhhI8B"

    @classmethod
    def read(cls, b: bytes) -> "AndroidMap":
        events = struct.unpack_from(">i", b, 0)[0] + 4
        v = struct.unpack_from(cls.HEAD, b, 4)
        m = cls(*v[:9], tuple(v[9:13]), v[13])
        p = 4 + struct.calcsize(cls.HEAD)
        heads, p, n = [tuple(b[p + 7 * i:p + 7 * i + 7]) for i in range(v[14])], p + 7 * v[14], m.width * m.height
        for tiles, attributes, second, x8, xc, wx, wy in heads:
            layer = Layer(x8, xc, wx, wy, flags=(tiles, attributes, second))
            if tiles:
                layer.cells, p = list(struct.unpack_from(f"<{n}H", b, p)), p + 2 * n
                if second:
                    layer.second, p = bytes(b[p:p + n]), p + n
                if attributes:
                    layer.attributes, p = bytes(b[p:p + n]), p + n
            m.layers.append(layer)
        m.entry, p = struct.unpack_from(">BhhB", b, p), p + 6
        m.sheets, p = (struct.unpack_from(">bB", b, p), struct.unpack_from(">bB", b, p + 2)), p + 4
        m.far, p = tuple(b[p:p + 3]), p + 3
        m.layer_animation, p = struct.unpack_from(">BBBhh", b, p), p + 7
        m.overhead, m.teleport, m.terrain_background, m.clamps_camera = b[p:p + 4]
        n, p = b[p + 4], p + 5
        m.areas = [struct.unpack_from(">h5B", b, p + 7 * i) for i in range(n)]
        p += 7 * n
        if p != events:
            raise ValueError(f"map ends at {p}, its events begin at {events}")
        m.events, p = _events(b, p, 63)
        if p != len(b):
            raise ValueError(f"map ends at {p} of {len(b)}")
        return m

    def write(self) -> bytes:
        out = bytearray(struct.pack(self.HEAD, self.version, self.shows_name, self.name, self.width, self.height, self.clear_cell, self.colour, self.song, self.battle_song,
                                    *self.battle_bg, self.encounters, len(self.layers)))
        for x in self.layers:
            out += bytes([*x.flags, x.unknown8, x.unknown_c, x.wrap_x, x.wrap_y])
        for x in self.layers:
            if x.flags[0]:
                out += struct.pack(f"<{len(x.cells)}H", *x.cells) + (x.second or b"") + (x.attributes or b"")
        out += struct.pack(">BhhB", *self.entry) + b"".join(struct.pack(">bB", *s) for s in self.sheets) + bytes(self.far)
        out += struct.pack(">BBBhh", *self.layer_animation) + bytes([self.overhead, self.teleport, self.terrain_background, self.clamps_camera])
        out += bytes([len(self.areas)]) + b"".join(struct.pack(">h5B", *x) for x in self.areas)
        return struct.pack(">i", len(out)) + bytes(out) + _write_events(self.events, 63)
