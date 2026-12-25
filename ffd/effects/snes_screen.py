"""The picture chip of the SNES: draws a frame from its registers, picture memory and objects, as a bench keeps them.

``draw(pack(lines), vram, oam)`` gives 224 x 256 x 3 bytes. Each of the 224 ``lines`` is what the chip knew when it drew that line:

    (registers 2100 to 213F, (x of four layers), (y of four layers), (a, b, c, d, cx, cy, x, y of mode 7), (r, g, b of the fixed colour), 512 bytes of colours)

``pack`` puts them into small arrays, about 20 KB for a frame.

Modes 0 to 4 and 7, mosaic, windows, colour math, brightness and objects are drawn; not drawn are the double width of modes 5
and 6, the shift of single tiles in modes 2, 4 and 6, and the second layer of mode 7 (no battle of FF4, FF5 and FF6 uses them).
"""
from __future__ import annotations

from typing import NamedTuple, Optional

import numpy as np

WIDTH, HEIGHT = 256, 224
OBJECTS, BACKDROP = 4, 5
#: bits of a dot, for the four layers of each mode
DEPTH = {0: (2, 2, 2, 2), 1: (4, 4, 2, 0), 2: (4, 4, 0, 0), 3: (8, 4, 0, 0), 4: (8, 2, 0, 0), 5: (4, 2, 0, 0), 6: (4, 0, 0, 0), 7: (8, 0, 0, 0)}
#: the two sizes of objects for each value of register 2101
SIZES = (((8, 8), (16, 16)), ((8, 8), (32, 32)), ((8, 8), (64, 64)), ((16, 16), (32, 32)), ((16, 16), (64, 64)), ((32, 32), (64, 64)),
         ((16, 32), (32, 64)), ((16, 32), (32, 32)))
#: (layer, priority) from the front to the back
_MODE0 = ((4, 3), (0, 1), (1, 1), (4, 2), (0, 0), (1, 0), (4, 1), (2, 1), (3, 1), (4, 0), (2, 0), (3, 0))
_MODE1 = ((4, 3), (0, 1), (1, 1), (4, 2), (0, 0), (1, 0), (4, 1), (2, 1), (4, 0), (2, 0))
_MODE1_THIRD_FIRST = ((2, 1), (4, 3), (0, 1), (1, 1), (4, 2), (0, 0), (1, 0), (4, 1), (4, 0), (2, 0))
_MODE7 = ((4, 3), (4, 2), (4, 1), (0, 0), (4, 0))
_OTHERS = ((4, 3), (0, 1), (4, 2), (1, 1), (4, 1), (0, 0), (4, 0), (1, 0))

_BITS = np.unpackbits(np.arange(256, dtype=np.uint8)[:, None], axis=1)
#: a byte of one plane as eight dots, and the same mirrored
_ROW, _MIRRORED = (np.ascontiguousarray(q).reshape(-1).view(np.uint64) for q in (_BITS, _BITS[:, ::-1]))
_X = np.arange(WIDTH)[None]


class Lines(NamedTuple):
    regs: np.ndarray                       # line, register: bytes
    across: np.ndarray                     # line, layer
    down: np.ndarray
    turn: np.ndarray                       # line, the eight numbers of mode 7
    fixed: np.ndarray                      # line, red green blue of the fixed colour
    table: np.ndarray                      # line: which of the tables of colours
    colours: np.ndarray                    # table, 256 colours


def pack(lines, before: Optional[Lines] = None) -> Lines:
    """The lines of a frame as arrays; what is as in the frame ``before`` is taken from there."""
    tables, number, last = [], bytearray(), None
    for line in lines:
        if line[5] is not last and line[5] != last:
            tables.append(line[5])
        last = line[5]
        number.append(len(tables) - 1)
    part = lambda k: np.array([line[k] for line in lines], np.int64).astype(np.uint16)
    out = Lines(np.frombuffer(b"".join(line[0] for line in lines), np.uint8).reshape(len(lines), -1), part(1), part(2), part(3), part(4).astype(np.uint8),
                np.frombuffer(bytes(number), np.uint8), np.frombuffer(b"".join(tables), "<u2").reshape(-1, 256))
    return out if before is None else Lines(*(old if np.array_equal(old, new) else new for old, new in zip(before, out)))


class Tiles:
    """Picture memory as rows of eight dots, decoded when a depth is asked for the first time."""

    def __init__(self, vram):
        self.bytes, self.words, self._rows = np.frombuffer(vram, np.uint8), np.frombuffer(vram, "<u2"), {}

    def rows(self, depth):
        """(rows, mirrored rows), each [tile x 8 + line] = eight dots in one 64-bit number."""
        if depth not in self._rows:
            planes = self.bytes.reshape(-1, depth // 2, 8, 2)
            out = []
            for table in (_ROW, _MIRRORED):
                total = np.zeros((len(planes), 8), np.uint64)
                for k in range(depth):
                    total |= table[planes[:, k >> 1, :, k & 1]] << np.uint64(k)
                out.append(total.reshape(-1))
            self._rows[depth] = out
        return self._rows[depth]


_last = (None, None)


def _tiles(vram) -> Tiles:
    global _last
    if _last[0] is not vram:
        _last = vram, Tiles(vram)
    return _last[1]


def _layer(tiles, mode, number, depth, regs, across, down, which, index, front):
    """Draw one layer into ``index`` (colour, 0 = clear) and ``front`` (its priority) on the lines ``which``."""
    keys = np.stack([regs[which, 7 + number], regs[which, 0x0B + (number >> 1)] >> 4 * (number & 1) & 15, regs[which, 5] >> 4 + number & 1,
                     np.where(regs[which, 6] >> number & 1, regs[which, 6] >> 4, 0)], 1)
    changes = np.flatnonzero((keys[1:] != keys[:-1]).any(1)) + 1
    for part, key in zip(np.split(which, changes), keys[np.concatenate([[0], changes])]):
        screen, base, large, mosaic = map(int, key)
        y = part + 1
        if mosaic:
            y = y - (y - 1) % (mosaic + 1)
        y, x = (y + down[part, number] & 1023)[:, None], across[part, number] & 1023
        column = (x >> 3)[:, None] + np.arange(33)[None]
        shift = 1 if large else 0
        tx, ty = column >> shift, y >> 3 + shift
        at = ((screen >> 2) << 10) + (ty & 31) * 32 + (tx & 31)
        if screen & 1:
            at = at + ((tx >> 5 & 1) << 10)
        if screen & 2:
            at = at + ((ty >> 5 & 1) << (11 if screen & 1 else 10))
        entry = tiles.words[at & 0x7FFF].astype(np.int32)
        line = np.where(entry & 0x8000, 7 - (y & 7), y & 7)
        tile = entry & 1023
        if large:
            right, low = (column & 1) ^ (entry >> 14 & 1), (y >> 3 & 1) ^ (entry >> 15 & 1)
            tile = tile + right + 16 * low & 1023
        plain, mirrored = tiles.rows(depth)
        at = ((tile + (base << 12) // (depth * 4)) * 8 + line) % len(plain)
        dots = np.where(entry & 0x4000, mirrored[at], plain[at]).view(np.uint8).reshape(len(part), 264)
        colour = (entry >> 10 & 7) << depth if depth < 8 else np.zeros_like(entry)
        if mode == 0:
            colour = colour + 32 * number
        dots = np.where(dots, dots + np.repeat(colour.astype(np.uint8), 8, axis=1), 0).astype(np.uint8)
        first = np.repeat((entry >> 13 & 1).astype(np.uint8), 8, axis=1)
        fine = x & 7
        if mosaic or (fine != fine[0]).any():
            pick = (_X - _X % (mosaic + 1) if mosaic else _X) + fine[:, None]
            dots, first = np.take_along_axis(dots, pick, 1), np.take_along_axis(first, pick, 1)
        else:
            dots, first = dots[:, fine[0]:fine[0] + WIDTH], first[:, fine[0]:fine[0] + WIDTH]
        index[part], front[part] = dots, first


def _turned(tiles, regs, turn, which, index):
    """The one layer of mode 7: turned and stretched."""
    a, b, c, d, cx, cy, x, y = (turn[which, k][:, None] for k in range(8))
    a, b, c, d = ((v ^ 0x8000) - 0x8000 for v in (a, b, c, d))
    cx, cy, x, y = (((v & 0x1FFF) ^ 0x1000) - 0x1000 for v in (cx, cy, x, y))
    mosaic = np.where(regs[which, 6] & 1, regs[which, 6] >> 4, 0)[:, None] + 1
    across, down = _X - _X % mosaic + x - cx, which[:, None] + 1 - which[:, None] % mosaic + y - cy
    px, py = (a * across + b * down >> 8) + cx, (c * across + d * down >> 8) + cy
    out = (px & ~1023 | py & ~1023) != 0
    tile = tiles.words[(py >> 3 & 127) * 128 + (px >> 3 & 127)].astype(np.int32) & 255
    beyond = regs[which, 0x1A][:, None] >> 6
    tile = np.where(out & (beyond == 3), 0, tile)
    dots = tiles.words[tile * 64 + (py & 7) * 8 + (px & 7)] >> 8
    index[which] = np.where(out & (beyond == 2), 0, dots)


def _objects(tiles, regs, oam, index, front):
    select = int(regs[0, 1])
    small, large = SIZES[select >> 5]
    plain, mirrored = tiles.rows(4)
    first, gap = (select & 7) << 13, ((select >> 3 & 3) + 1) << 12
    rows = np.frombuffer(bytes(oam[:512]), np.uint8).reshape(-1, 4).astype(int).tolist()
    high = bytes(oam[512:544])
    for k in range(127, -1, -1):
        x, y, tile, look = rows[k]
        more = high[k >> 2] >> 2 * (k & 3) & 3
        x -= (more & 1) * 256
        wide, tall = large if more >> 1 else small
        if x <= -wide or HEIGHT <= y <= 256 - tall:
            continue
        lines = np.arange(tall)
        ys = y + lines & 255
        seen = ys < HEIGHT
        if not seen.any():
            continue
        lines, ys = lines[seen], ys[seen]
        if look & 0x80:
            lines = tall - 1 - lines
        columns = np.arange(wide // 8)
        table = plain
        if look & 0x40:
            columns, table = columns[::-1], mirrored
        number = ((tile & 15) + columns[None] & 15) + ((tile >> 4) + (lines[:, None] >> 3) & 15) * 16
        at = ((first + (gap if look & 1 else 0)) // 16 + number) % 2048 * 8 + (lines[:, None] & 7)
        dots = np.ascontiguousarray(table[at]).view(np.uint8)
        left, right = max(0, x), min(WIDTH, x + wide)
        dots = dots[:, left - x:right - x]
        there = dots > 0
        if y + tall <= 256 and len(ys) == ys[-1] - ys[0] + 1:
            spot = slice(ys[0], ys[-1] + 1), slice(left, right)
        else:
            spot = np.ix_(ys, np.arange(left, right))
        index[spot] = np.where(there, dots + (128 + 16 * (look >> 1 & 7)), index[spot])
        front[spot] = np.where(there, look >> 4 & 3, front[spot])


def _window(regs, select, logic):
    """Dots inside the windows of a layer: ``select`` has two bits for each window (outside instead, in use), ``logic`` joins them."""
    if not (select & 10).any():
        return None
    sides = np.concatenate([regs[:, 0x26:0x2A], select[:, None], logic[:, None]], 1)
    first = np.concatenate([[True], (sides[1:] != sides[:-1]).any(1)])          # lines of a kind follow each other: one is enough
    a, b, c, d, select, logic = (sides[first, k][:, None] for k in range(6))
    one, two = (_X >= a) & (_X <= b), (_X >= c) & (_X <= d)
    one, two = one ^ (select & 1 > 0), two ^ (select & 4 > 0)
    use_one, use_two = select & 2 > 0, select & 8 > 0
    both = np.where(logic == 0, one | two, np.where(logic == 1, one & two, np.where(logic == 2, one ^ two, ~(one ^ two))))
    return np.where(use_one & use_two, both, use_one & one | use_two & two)[np.cumsum(first) - 1]


def _region(kind, inside):
    """Where the colour window has an effect: 0 nowhere, 1 outside, 2 inside, 3 everywhere; ``None`` = nowhere."""
    if not kind.any():
        return None
    kind = kind[:, None]
    inside = np.zeros((HEIGHT, WIDTH), bool) if inside is None else inside
    return (kind == 3) | (kind == 1) & ~inside | (kind == 2) & inside


def _screen(regs, orders, layers, windows, shown, masked):
    """The layers on top of each other: (colour, layer) of each dot."""
    index, who = np.zeros((HEIGHT, WIDTH), np.uint8), np.full((HEIGHT, WIDTH), BACKDROP, np.uint8)
    for order, lines in orders:
        for layer, priority in reversed(order):
            on = (shown >> layer & 1 > 0) & lines
            if not on.any() or layers[layer] is None:
                continue
            dots, front = layers[layer]
            there = (dots > 0) & on[:, None]
            if order is not _MODE7 or layer == OBJECTS:
                there &= front == priority
            if windows[layer] is not None:
                hidden = masked >> layer & 1 > 0
                if hidden.any():
                    there &= ~(windows[layer] & hidden[:, None])
            np.copyto(index, dots, where=there)
            np.copyto(who, np.uint8(layer), where=there)
    return index, who


def draw(lines: Lines, vram, oam, without=()) -> np.ndarray:
    """The picture as 224 x 256 x 3 bytes. ``without``: layers that are left out (0 to 3 backgrounds, 4 objects)."""
    regs = lines.regs.astype(np.int32)
    tiles = _tiles(vram)
    modes = regs[:, 5] & 7
    kinds = [(mode, np.flatnonzero(modes == mode)) for mode in np.unique(modes).tolist()]
    used = int(np.bitwise_or.reduce(regs[:, 0x2C] | regs[:, 0x2D]))
    across, down = lines.across.astype(np.int32), lines.down.astype(np.int32)
    layers = [None] * 5
    for number in range(4):
        if number in without or not used >> number & 1:
            continue
        index, front = np.zeros((HEIGHT, WIDTH), np.uint8), np.zeros((HEIGHT, WIDTH), np.uint8)
        for mode, which in kinds:
            if mode == 7:
                if number == 0:
                    _turned(tiles, regs, lines.turn.astype(np.int32), which, index)
            elif DEPTH[mode][number]:
                _layer(tiles, mode, number, DEPTH[mode][number], regs, across, down, which, index, front)
        layers[number] = index, front
    if OBJECTS not in without and used & 16:
        layers[OBJECTS] = np.zeros((HEIGHT, WIDTH), np.uint8), np.zeros((HEIGHT, WIDTH), np.uint8)
        _objects(tiles, regs, oam, *layers[OBJECTS])

    orders = []
    for mode, _which in kinds:
        for third in (0, 1) if mode == 1 else (None,):
            order = _MODE0 if mode == 0 else _MODE7 if mode == 7 else _OTHERS if mode != 1 else _MODE1_THIRD_FIRST if third else _MODE1
            on = (modes == mode) if third is None else (modes == mode) & (regs[:, 5] >> 3 & 1 == third)
            if on.any():
                orders.append((order, on))
    part = lambda at, shift, bits=15: regs[:, at] >> shift & bits
    masks = regs[:, 0x2E] | regs[:, 0x2F]
    windows = [None if not (masks >> k & 1).any() else _window(regs, part(0x23 + (k >> 1), 4 * (k & 1)), part(0x2A + (k >> 2), 2 * (k & 3), 3)) for k in range(5)]
    inside = _window(regs, part(0x25, 4), part(0x2B, 2, 3))

    colours = lines.colours.reshape(-1)
    table = (lines.table.astype(np.int32) * 256)[:, None]
    light = np.where(regs[:, 0] & 0x80, 0, regs[:, 0] & 15)
    light = np.where(light, light + 1, 0)

    main, who = _screen(regs, orders, layers, windows, regs[:, 0x2C], regs[:, 0x2E])
    packed = colours[table + main].astype(np.int32)
    math, switch = regs[:, 0x31], regs[:, 0x30]
    black = _region(switch >> 6 & 3, inside)
    if black is not None:
        packed[black] = 0
    use = (math[:, None] >> who & 1 > 0) & ~((who == OBJECTS) & (main < 192))       # objects of the first four palettes take no part
    never = _region(switch >> 4 & 3, inside)
    if never is not None:
        use &= ~never
    if use.any():
        from_screen = switch & 2 > 0
        fixed = lines.fixed.astype(np.int32)
        other = np.broadcast_to((fixed[:, 0] | fixed[:, 1] << 5 | fixed[:, 2] << 10)[:, None], (HEIGHT, WIDTH))
        there = np.zeros((HEIGHT, WIDTH), bool)
        if from_screen.any():
            sub, sub_who = _screen(regs, orders, layers, windows, regs[:, 0x2D], regs[:, 0x2F])
            there = (sub_who != BACKDROP) & from_screen[:, None]
            other = np.where(there, colours[table + sub], other)
        half = (math & 0x40 > 0)[:, None] & (there | ~from_screen[:, None])
        if black is not None:
            half &= ~black
        ys, xs = np.nonzero(use)
        a, b, half, less = packed[ys, xs], other[ys, xs], half[ys, xs], (math & 0x80 > 0)[ys]
        done = 0
        for shift in (0, 5, 10):
            p, q = a >> shift & 31, b >> shift & 31
            value = np.where(less, p - q, p + q)
            done = done | np.clip(np.where(half, value >> 1, value), 0, 31) << shift
        packed[ys, xs] = done
    out = np.empty((HEIGHT, WIDTH, 3), np.uint8)
    level = light[:, None] << 5
    for k, shift in enumerate((0, 5, 10)):
        out[..., k] = _LIGHT[level | packed >> shift & 31]
    return out


#: [brightness 0 to 16][0 to 31] as a byte
_LIGHT = np.array([[(v * k >> 4) * 255 // 31 for v in range(32)] for k in range(17)], np.uint8).reshape(-1)
