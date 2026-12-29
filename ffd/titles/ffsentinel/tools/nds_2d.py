#!/usr/bin/env python3
"""The Nintendo DS maker's own 2D files: tiles, colours, screens, cells, animations, fonts. For any cartridge that uses them.

  python3 tools/nds_2d.py GAME.nds --check            every file read to its last byte, every reference followed
  python3 tools/nds_2d.py GAME.nds --list             the files by the pictures they make
  python3 tools/nds_2d.py GAME.nds --draw DIR [--only TEXT]    PNGs: screens, cells and loose tiles in their colours (keep them out of Git)

Forms (HIGH: the console maker's, known from its library; checked here on every file of the cartridge):
  every file: magic (backwards), FEFFh, version, size, 10h, number of sections; a section: magic (backwards), size.
  NCGR/NCBR 'CHAR': u16 high, u16 wide in tiles (FFFFh: a run), u32 depth 3 = 16 colours, 4 = 256; u32 mapping of cells;
    u32 1 = dots line by line (NCBR), 0 = tiles; u32 bytes, u32 18h. 'CPOS': the place in the picture it was cut from.
  NCLR 'PLTT': u32 depth, u32, u32 bytes (0 when 'PCMP' lists the sixteens that are there), u32 10h; colours of 15 bits.
  NSCR 'SCRN': u16 wide, u16 high in dots, u16 colours, u16 kind (0 text), u32 bytes; u16 a square: tile, 400h, 800h turned over, sixteen;
    filled up with zero bytes to a bound of four.
  NCER 'CEBK': u16 cells, u16 1 = with bounds; places; cells of objects of 6 bytes. NANR 'ABNK': sequences of frames. 'LABL', 'UEXT'.
  NFTR 'FINF', 'CGLP' glyphs, 'CWDH' widths, 'CMAP' which letter is which glyph.
Read-only on its input.
"""
import argparse
import collections
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nds

SIZES = {(0, 0): (8, 8), (0, 1): (16, 16), (0, 2): (32, 32), (0, 3): (64, 64), (1, 0): (16, 8), (1, 1): (32, 8), (1, 2): (32, 16), (1, 3): (64, 32),
         (2, 0): (8, 16), (2, 1): (8, 32), (2, 2): (16, 32), (2, 3): (32, 64)}          # objects: shape, size
KINDS = {'NCGR': b'RGCN', 'NCBR': b'RGCN', 'NCLR': b'RLCN', 'NSCR': b'RCSN', 'NCER': b'RECN', 'NANR': b'RNAN', 'NFTR': b'RTFN'}


def sections(d, magic=None):
    """[(name, body)] of a file; raises unless they fill it."""
    if magic and d[:4] != magic: raise ValueError('not a %s' % magic[::-1].decode())
    bom, _version, size, head, count = struct.unpack_from('<2HI2H', d, 4)
    if bom != 0xFEFF or size != len(d) or head != 16: raise ValueError('head')
    out, o = [], 16
    for _ in range(count):
        n = struct.unpack_from('<I', d, o + 4)[0]
        if n < 8 or o + n > len(d): raise ValueError('section')
        out.append((d[o:o + 4][::-1].decode(), d[o + 8:o + n])); o += n
    if o != len(d): raise ValueError('bytes behind the sections')
    return out


class Tiles:
    """An .NCGR or .NCBR: dots by tile of 8 x 8 (or line by line: `lines`), as colour numbers."""

    def __init__(self, d):
        s = dict(sections(d, b'RGCN'))
        b = s['CHAR']
        self.high, self.wide, self.depth, self.mapping, self.lines, size, at = struct.unpack_from('<2H5I', b, 0)
        self.run = self.wide == 0xFFFF
        if at != 0x18 or at + size != len(b) or self.depth not in (3, 4): raise ValueError('CHAR')
        raw = b[at:]
        self.dots = raw if self.depth == 4 else bytes(v for x in raw for v in (x & 15, x >> 4))
        self.count = len(self.dots) // 64
        if not self.run and not self.lines and self.wide * self.high != self.count: raise ValueError('CHAR %d x %d, %d tiles' % (self.wide, self.high, self.count))
        self.cut = struct.unpack('<4H', s['CPOS']) if 'CPOS' in s else None

    def tile(self, n):
        return self.dots[64 * n:64 * n + 64]


class Colours:
    """An .NCLR: `colours` {number: (r, g, b)}."""

    def __init__(self, d):
        s = dict(sections(d, b'RLCN'))
        b = s['PLTT']
        self.depth, self.extended, size, at = struct.unpack_from('<4I', b, 0)
        if at != 0x10 or size not in (0, len(b) - at) and (len(b) - at) % 2: raise ValueError('PLTT')
        self.said = size
        values = struct.unpack('<%dH' % ((len(b) - at) // 2), b[at:])
        self.lists = None
        if 'PCMP' in s:
            p = s['PCMP']
            n, mark, place = struct.unpack_from('<2HI', p, 0)
            if mark != 0xBEEF or place != 8 or len(p) - 8 - 2 * n not in (0, 2): raise ValueError('PCMP')
            self.lists = struct.unpack_from('<%dH' % n, p, 8)
        self.colours = {}
        for i, v in enumerate(values):
            k = i if self.lists is None else self.lists[i // 16] * 16 + i % 16 if i // 16 < len(self.lists) else None
            if k is not None: self.colours[k] = tuple((c << 3 | c >> 2) for c in (v & 31, v >> 5 & 31, v >> 10 & 31))


class Screen:
    """An .NSCR: `squares` [u16] row by row, `wide` and `high` in tiles."""

    def __init__(self, d):
        (name, b), = sections(d, b'RCSN')
        w, h, self.colours, self.kind, size = struct.unpack_from('<4HI', b, 0)
        if len(b) - 12 - size not in (0, 2) or any(b[12 + size:]) or self.kind or w % 8 or h % 8 or size != w * h // 32: raise ValueError('SCRN')
        self.wide, self.high = w // 8, h // 8
        raw = struct.unpack_from('<%dH' % (size // 2), b, 12)
        if self.wide > 32 or self.high > 32:                   # blocks of 32 x 32, one after the other
            rows = [[0] * self.wide for _ in range(self.high)]
            k = 0
            for by in range(0, self.high, 32):
                for bx in range(0, self.wide, 32):
                    for y in range(by, min(by + 32, self.high)):
                        for x in range(bx, min(bx + 32, self.wide)): rows[y][x] = raw[k]; k += 1
            raw = tuple(v for r in rows for v in r)
        self.squares = raw


class Cells:
    """An .NCER: `cells` [[(x, y, wide, high, tile, flip x, flip y, sixteen or None for 256 colours, order)]], `names` of its LABL."""

    def __init__(self, d):
        s = dict(sections(d, b'RECN'))
        b = s['CEBK']
        n, bounds, at, self.mapping = struct.unpack_from('<2H2I', b, 0)
        step = 16 if bounds & 1 else 8
        if at != 0x18: raise ValueError('CEBK')
        objects = at + step * n
        self.cells, used = [], objects
        for i in range(n):
            count, _attr, place = struct.unpack_from('<2HI', b, at + step * i)
            cell = []
            for k in range(count):
                a, c, e = struct.unpack_from('<3H', b, objects + place + 6 * k)
                shape, size = a >> 14, c >> 14
                w, h = SIZES[shape, size]
                turned = a >> 8 & 1
                if not turned and a >> 9 & 1: continue             # not shown
                x, y = c & 0x1FF, a & 0xFF
                cell.append((x - 512 if x > 255 else x, y - 256 if y > 127 else y, w, h, e & 0x3FF, bool(not turned and c >> 12 & 1), bool(not turned and c >> 13 & 1),
                             None if a >> 13 & 1 else e >> 12, k))
            self.cells.append(cell)
            used = max(used, objects + place + 6 * count)
        if any(b[used:]) or len(b) - used > 3: raise ValueError('bytes behind the cells')
        self.names = labels(s.get('LABL'))

    def box(self, i):
        c = self.cells[i]
        return (min(o[0] for o in c), min(o[1] for o in c), max(o[0] + o[2] for o in c), max(o[1] + o[3] for o in c)) if c else (0, 0, 1, 1)


class Moves:
    """An .NANR: `sequences` [(kind, first frame of the loop, play mode, [(cell, ticks, how: {turn, sx, sy, x, y})])]."""

    def __init__(self, d):
        s = dict(sections(d, b'RNAN'))
        b = s['ABNK']
        n, total, a, f, v = struct.unpack_from('<2H3I', b, 0)
        self.sequences, used = [], v
        for i in range(n):
            count, loop, kind, mode, first = struct.unpack_from('<2H3I', b, a + 16 * i)
            frames = []
            for k in range(count):
                place, ticks, _mark = struct.unpack_from('<I2H', b, f + first + 8 * k)
                o = v + place
                what = kind & 0xFFFF
                how = {}
                if what == 1:
                    turn, sx, sy, x, y = struct.unpack_from('<Hii2h', b, o + 2)
                    how = {'turn': turn * 360 / 65536, 'sx': sx / 4096, 'sy': sy / 4096, 'x': x, 'y': y}; used = max(used, o + 16)
                elif what == 2:
                    x, y = struct.unpack_from('<2h', b, o + 4)
                    how = {'x': x, 'y': y}; used = max(used, o + 8)
                else: used = max(used, o + 2)
                frames.append((struct.unpack_from('<H', b, o)[0], ticks, how))
            self.sequences.append((kind, loop, mode, frames))
        if sum(len(q[3]) for q in self.sequences) != total: raise ValueError('frames')
        if len(b) - used > 3: raise ValueError('bytes behind the frames')
        self.names = labels(s.get('LABL'))


def labels(b):
    """The names of a LABL section: places, then texts; the places say how many there are."""
    if not b: return []
    out, k = [], 0
    while 4 * k + 4 <= len(b):
        p = struct.unpack_from('<I', b, 4 * k)[0]
        if p >= len(b) or (out and p <= out[-1]): break
        out.append(p); k += 1
    base = 4 * k
    while out and base + out[-1] >= len(b): out.pop(); base -= 4
    return [b[base + p:].split(b'\0')[0].decode('ascii', 'replace') for p in out]


class Font:
    """An .NFTR: `glyphs` [(rows of dots 0 to 2^bits - 1, left, width, advance)], `letters` {code: glyph}."""

    def __init__(self, d):
        parts = sections(d, b'RTFN')
        info = next(b for n, b in parts if n == 'FINF')
        self.line, self.other = info[1], struct.unpack_from('<H', info, 2)[0]
        g = next(b for n, b in parts if n == 'CGLP')
        self.wide, self.high, size, self.base, self.most, self.bits, self.turn = struct.unpack_from('<2BHbBBB', g, 0)
        if size != (self.wide * self.high * self.bits + 7) // 8: raise ValueError('CGLP')
        count = (len(g) - 8) // size
        w = next(b for n, b in parts if n == 'CWDH')
        first, last, _next = struct.unpack_from('<2HI', w, 0)
        self.glyphs = []
        for i in range(count):
            bits = int.from_bytes(g[8 + size * i:8 + size * i + size], 'big')
            total = 8 * size
            dots = [bits >> (total - self.bits * (k + 1)) & (1 << self.bits) - 1 for k in range(self.wide * self.high)]
            left, wide, step = struct.unpack_from('<bBb', w, 8 + 3 * (i - first)) if first <= i <= last else (0, self.wide, self.wide)
            self.glyphs.append(([dots[self.wide * y:self.wide * (y + 1)] for y in range(self.high)], left, wide, step))
        self.letters = {}
        for n, b in parts:
            if n != 'CMAP': continue
            lo, hi, how, _z, _next = struct.unpack_from('<4HI', b, 0)
            if how == 0:
                start = struct.unpack_from('<H', b, 12)[0]
                self.letters.update({c: start + c - lo for c in range(lo, hi + 1)})
            elif how == 1:
                for c in range(lo, hi + 1):
                    v = struct.unpack_from('<H', b, 12 + 2 * (c - lo))[0]
                    if v != 0xFFFF: self.letters[c] = v
            else:
                for k in range(struct.unpack_from('<H', b, 12)[0]):
                    c, v = struct.unpack_from('<2H', b, 14 + 4 * k)
                    self.letters[c] = v
        if any(v >= count for v in self.letters.values()): raise ValueError('CMAP')


# ---- painting: (wide, high, rgba bytes)
class Canvas:
    def __init__(self, w, h):
        self.w, self.h, self.b = w, h, bytearray(4 * w * h)

    def dot(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h: self.b[4 * (y * self.w + x):4 * (y * self.w + x) + 4] = bytes((*rgb, 255))

    def done(self):
        return self.w, self.h, bytes(self.b)


def paint_tiles(tiles, colours, sixteen=0, across=None, clear=True):
    """All dots of a picture: as wide as it says, or `across` tiles for a run."""
    pal = colours.colours if colours else {i: (17 * (i % 16),) * 3 for i in range(256)}
    lift = 16 * sixteen if tiles.depth == 3 else 0
    if tiles.lines:
        w = 8 * tiles.wide if not tiles.run else 8 * (across or 4)
        c = Canvas(w, -(-len(tiles.dots) // w))
        for i, v in enumerate(tiles.dots):
            if v or not clear: c.dot(i % w, i // w, pal.get(v + lift, (255, 0, 255)))
        return c.done()
    w = tiles.wide if not tiles.run else across or min(16, tiles.count)
    c = Canvas(8 * w, 8 * -(-tiles.count // w))
    for n in range(tiles.count):
        for i, v in enumerate(tiles.tile(n)):
            if v or not clear: c.dot(8 * (n % w) + i % 8, 8 * (n // w) + i // 8, pal.get(v + lift, (255, 0, 255)))
    return c.done()


def paint_screen(screen, tiles, colours, first=0, clear=False, lost=None):
    """A screen of tiles; `first`: the number the first tile of `tiles` has. `lost`, a list, takes numbers no tile has."""
    c = Canvas(8 * screen.wide, 8 * screen.high)
    for k, v in enumerate(screen.squares):
        n, sixteen = (v & 0x3FF) - first, v >> 12
        if not 0 <= n < tiles.count:
            if lost is not None: lost.append(n + first)
            continue
        lift = 16 * sixteen if tiles.depth == 3 else 0
        x0, y0 = 8 * (k % screen.wide), 8 * (k // screen.wide)
        for i, dot in enumerate(tiles.tile(n)):
            if not dot and clear: continue
            x, y = i % 8, i // 8
            c.dot(x0 + (7 - x if v & 0x400 else x), y0 + (7 - y if v & 0x800 else y), colours.colours.get(dot + lift, (255, 0, 255)))
    return c.done()


def step_of(mapping):
    """Bytes from one tile number to the next: 32 for mapping by squares and for 32 KB, 64, 128, 256 for 64 KB, 128 KB, 256 KB."""
    return 32 << (mapping >> 20 & 3) if mapping & 0x10 else 32


def paint_cell(cells, i, tiles, colours, box=None, lost=None):
    """A cell, its objects from the last to the first; the picture is as large as its box."""
    x0, y0, x1, y1 = box or cells.box(i)
    c = Canvas(max(x1 - x0, 1), max(y1 - y0, 1))
    size = 64 if tiles.depth == 4 else 32
    for x, y, w, h, tile, fx, fy, sixteen, _k in reversed(cells.cells[i]):
        by_square = not tiles.mapping & 0x10 and not tiles.lines
        start = tile * step_of(tiles.mapping) * (2 if size == 32 else 1)                    # in dots
        if by_square and tiles.depth == 4: start = tile * 32
        for py in range(h):
            for px in range(w):
                if tiles.lines: at = start + py * w + px
                elif by_square: at = start + 64 * (py // 8 * (tiles.wide if not tiles.run else 32) + px // 8) + py % 8 * 8 + px % 8
                else: at = start + 64 * (py // 8 * (w // 8) + px // 8) + py % 8 * 8 + px % 8
                if at >= len(tiles.dots):
                    if lost is not None: lost.append((i, tile)); lost = None
                    continue
                v = tiles.dots[at]
                if v: c.dot(x - x0 + (w - 1 - px if fx else px), y - y0 + (h - 1 - py if fy else py), colours.colours.get(v + (16 * (sixteen or 0) if tiles.depth == 3 else 0), (255, 0, 255)))
    return c.done()


def png(path, w, h, rgba):
    chunk = lambda k, b: struct.pack('>I', len(b)) + k + b + struct.pack('>I', zlib.crc32(k + b))
    raw = b''.join(b'\0' + rgba[4 * w * y:4 * w * (y + 1)] for y in range(h))
    with open(path, 'wb') as f: f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>2I5B', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


class Pictures:
    """The 2D files of a cartridge by their common name: {name: {ending: path}}."""

    def __init__(self, rom):
        self.rom = rom if isinstance(rom, nds.Rom) else nds.Rom(rom)
        self.names = collections.defaultdict(dict)
        for n in self.rom.ids:
            base, _, ending = (n[:-3] if n.endswith('.lz') else n).rpartition('.')
            if ending in KINDS: self.names[base][ending] = n
        self._kept = {}

    def read(self, path):
        if path not in self._kept:
            d, ending = self.rom.get(path), (path[:-3] if path.endswith('.lz') else path).rpartition('.')[2]
            self._kept[path] = {'NCGR': Tiles, 'NCBR': Tiles, 'NCLR': Colours, 'NSCR': Screen, 'NCER': Cells, 'NANR': Moves, 'NFTR': Font}[ending](d)
        return self._kept[path]

    def get(self, name, ending):
        path = self.names.get(name, {}).get(ending)
        return self.read(path) if path else None


def check(p):
    lines, seen, bad = [], collections.Counter(), []
    for name, files in p.names.items():
        for ending, path in files.items():
            try: p.read(path); seen[ending] += 1
            except (ValueError, KeyError, struct.error) as e: bad.append((path, repr(e)))
    lines.append(('%s read to their last byte' % ', '.join('%d %s' % (v, k) for k, v in sorted(seen.items())), not bad, str(bad[:4]) if bad else ''))
    drawn, lost = 0, {}
    for name, files in p.names.items():
        screen, tiles, colours = (p.get(name, k) for k in ('NSCR', 'NCGR', 'NCLR'))
        if screen and tiles and colours:
            out = []; paint_screen(screen, tiles, colours, lost=out); drawn += 1
            if out: lost[name] = len(out)
    lines.append(('%d screens with their own tiles and colours; every square is a tile that is there' % drawn, not lost, str(lost) if lost else ''))
    lost, drawn = {}, 0
    for name, files in p.names.items():
        cells, colours = p.get(name, 'NCER'), p.get(name, 'NCLR') or next(iter(p.read(f['NCLR']) for f in p.names.values() if 'NCLR' in f))
        tiles = p.get(name, 'NCBR') or p.get(name, 'NCGR')
        if cells and tiles:
            for i in range(len(cells.cells)):
                out = []; paint_cell(cells, i, tiles, colours, lost=out); drawn += 1
                if out: lost.setdefault(name, []).extend(out)
    lines.append(('%d cells with their own dots; every object lies within them' % drawn, not lost, str({k: len(v) for k, v in lost.items()}) if lost else ''))
    wrong = [n for n, f in p.names.items() if 'NANR' in f and 'NCER' in f and any(c >= len(p.get(n, 'NCER').cells) for q in p.get(n, 'NANR').sequences for c, _t, _h in q[3])]
    lines.append(('%d animations name cells that are there' % sum('NANR' in f for f in p.names.values()), not wrong, str(wrong) if wrong else ''))
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--draw', metavar='DIR')
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    p = Pictures(a.rom)
    if a.check:
        lines = check(p)
        for what, yes, note in lines: print('ok  ' if yes else 'FAIL', what, note and '(%s)' % note)
        sys.exit(0 if all(y for _, y, _ in lines) else 1)
    for name, files in sorted(p.names.items()):
        if a.only not in name: continue
        if a.list:
            t = p.get(name, 'NCGR') or p.get(name, 'NCBR')
            c, m, s = p.get(name, 'NCER'), p.get(name, 'NANR'), p.get(name, 'NSCR')
            print('%-28s %-32s %s' % (name, ' '.join(sorted(files)), ' '.join(x for x in ('%d tiles of %d colours' % (t.count, 16 if t.depth == 3 else 256) if t else '', '%d x %d squares' % (s.wide, s.high) if s else '',
                  '%d cells' % len(c.cells) if c else '', '%d sequences' % len(m.sequences) if m else '') if x)))
        if a.draw:
            os.makedirs(a.draw, exist_ok=True)
            out, colours = name.replace('/', '_'), p.get(name, 'NCLR')
            s, t, c = p.get(name, 'NSCR'), p.get(name, 'NCGR') or p.get(name, 'NCBR'), p.get(name, 'NCER')
            if s and t and colours: png(os.path.join(a.draw, out + '.png'), *paint_screen(s, t, colours))
            elif c and t and colours:
                for i in range(len(c.cells)): png(os.path.join(a.draw, '%s_%02d.png' % (out, i)), *paint_cell(c, i, p.get(name, 'NCBR') or t, colours))
            elif t: png(os.path.join(a.draw, out + '.png'), *paint_tiles(t, colours, clear=False))


if __name__ == '__main__':
    main()
