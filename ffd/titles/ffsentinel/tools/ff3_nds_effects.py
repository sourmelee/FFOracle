#!/usr/bin/env python3
"""Final Fantasy III for Nintendo DS (USA): the 247 files of effects (.efp), their list (.efi) and the makers' names for every part.

  python3 tools/ff3_nds_effects.py GAME.nds --check                every file to its last byte; the list, the names and the makers' log of sizes agree
  python3 tools/ff3_nds_effects.py GAME.nds --list                 the files with their parts by name
  python3 tools/ff3_nds_effects.py GAME.nds --effect 331           one file whole: what starts when, each part's life, looks, picture, model
  python3 tools/ff3_nds_effects.py GAME.nds --draw DIR [--effect N]    each part's picture and the cells of its film, PNG, not for Git

Forms (HIGH where --check says so; routines at 02022C74 to 0202DA00):
  .efp: 'EFCT', u32 parts, u32 place of the first picture, u16 1000h, u16 number of the file, then the parts' places. A part: 16 bytes that name its class
    (the program holds the same five), u32 its own number, u32, u32 place of its looks, u32 place of its picture or model, then by class.
  Sequence: +20h the place of its paths from there, +24h its length; from +30h orders: 0 wait (u32 frames, 10h bytes), 2 start (u32 file, u32 part, 3 floats
    by which it is moved, +24h its key, +2Ch u16 path, 30h bytes), 5 the end. 'PATH': u32 paths, their places; a path: u32 points, u32 frames, u32 how, u32; the
    points (x, y, z, 1), a turn for every four and one more, then u32 the frame at which each four begin and the last ends. (02026D90, 02027858)
  Particles, three classes: +1Eh from +20h on the frames a particle lives, +22h particles at a time, +24h how many times at most, +5Ch (the third class: +28h) trailing
    copies (020236E0, 02023BAC, 0202A9BC); the rest of the B0h bytes (the third class: 74h) is not named here. Then the name of the picture's own file.
    Looks: u32 cells, u32 sizes, u32 colours, u32 frames, three places; i16 w, h of a cell, i16 w, h of the sheet at +28h; cells (i16 frames, -1 to the end, u16 number) from
    +40h; sizes (u32 frames, w, h in 20.12, 0) and colours (u32 frames, 12 zero bytes, red, green, blue and strength of 31), each list with 16 bytes in front:
    40000000h glides from one to the next, 0 jumps.
    Picture: 'NTPK', 1100h, u32 head, name, +2Ch bytes of dots, +30h of colours, +38h and +3Ch their places, +5Ch form, u8, width and height as 8 << n.
  Model: the maker's own files behind small heads: BMD0, BTX0 and the motions BCA0, BMA0, BTA0, with the name of the model's file at +64h; the part has 124h bytes, the rest zero or not named here.
Read-only on its input.
"""
import argparse
import collections
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds
import nds_textures
from nds_2d import png

CLASSES = {'577e9191f89aa34d899883bdb627fa28': 'particles', 'b8d85f602e99ff41956bf585b01839b0': 'particles 2', '17f929cc0059674e9623d10cbad0ccb5': 'particles 3',
           '90036da3abf07a41a12fbcb9edf51f3e': 'model', 'b81a5163853f5641bcc48a918e5a9df3': 'sequence'}
u32 = lambda d, at: struct.unpack_from('<I', d, at)[0]
text = lambda b: bytes(b).split(b'\0')[0].decode('cp932', 'replace')


class Looks:
    """The film of a particle: cells, sizes, colours; `end` is the first byte behind it."""

    def __init__(self, d, at):
        cells, sizes, colours, self.frames, a, b, c, zero = struct.unpack_from('<8I', d, at)
        self.cell, self.sheet = struct.unpack_from('<2h', d, at + a), struct.unpack_from('<2h', d, at + a + 8)
        self.cells = [struct.unpack_from('<hH', d, at + a + 0x20 + 4 * i) for i in range(cells)]
        self.glide = u32(d, at + b) != 0, u32(d, at + c) != 0
        self.sizes = [struct.unpack_from('<I2i', d, at + b + 16 + 16 * i) for i in range(sizes)]
        self.colours = [(u32(d, at + c + 16 + 32 * i), *struct.unpack_from('<4I', d, at + c + 32 + 32 * i)) for i in range(colours)]
        self.good = (a, zero) == (0x20, 0) and b == a + 0x20 + (4 * cells + 15 & ~15) and c == b + 16 + 16 * sizes
        self.end = at + c + 16 + 32 * colours


class Picture:
    def __init__(self, d, at):
        self.name, self.head = text(d[at + 12:at + 36]), u32(d, at + 8)
        n, m, _zero, p, q = struct.unpack_from('<5I', d, at + 0x2C)
        self.form, self.clear, w, h = d[at + 0x5C:at + 0x60]
        self.size = 8 << w, 8 << h
        self.dots, self.colours, self.end = d[at + p:at + p + n], d[at + q:at + q + m], at + q + m
        self.good = d[at:at + 4] == b'NTPK' and (p, q) == (self.head, self.head + n) and n == self.size[0] * self.size[1] * nds_textures.BITS.get(self.form, 0) // 8

    def paint(self): return nds_textures.paint(self.form, *self.size, self.dots, self.colours, bool(self.clear))


class Part:
    def __init__(self, d, at, end):
        self.at, self.raw = at, d[at:end]
        self.kind, self.number, self.w14 = CLASSES.get(d[at:at + 16].hex()), *struct.unpack_from('<2I', d, at + 16)
        looks, shape = struct.unpack_from('<2I', d, at + 24)
        self.looks_at, self.picture_at = looks, shape
        self.looks = self.picture = None
        self.source, self.orders, self.paths, self.blocks = '', [], [], []
        if self.kind == 'sequence':
            self.length, self.used = u32(d, at + 0x24), None
            stop, p = at + 0x20 + u32(d, at + 0x20), at + 0x30
            while p < stop:
                order = u32(d, p)
                if order == 0: self.orders.append(('wait', u32(d, p + 4))); p += 0x10
                elif order == 2: self.orders.append(('start', *struct.unpack_from('<2I3f', d, p + 4), u32(d, p + 0x24), struct.unpack_from('<H', d, p + 0x2C)[0])); p += 0x30
                elif order == 5: self.orders.append(('end',)); p += 0x10; break
                else: raise ValueError('order %d' % order)
            self.tight = p == stop and d[stop:stop + 4] == b'PATH'
            count = u32(d, stop + 8)
            self.used = stop + 0x10 + 4 * count
            for i in range(count):
                a = stop + u32(d, stop + 0x10 + 4 * i)
                points, frames, how, _more = struct.unpack_from('<4I', d, a)
                b = a + 0x10 + 16 * points
                turns = (points >> 2) + 1
                self.paths.append({'frames': frames, 'how': how, 'points': [struct.unpack_from('<4i', d, a + 16 + 16 * k) for k in range(points)],
                                   'turns': [struct.unpack_from('<4i', d, b + 16 * k) for k in range(turns)], 'starts': list(struct.unpack_from('<%dI' % turns, d, b + 16 * turns))})
                self.used = max(self.used, b + 20 * turns)
        elif self.kind == 'model':
            self.source, self.used = text(d[at + 0x64:at + 0x124]), at + 0x124
        else:
            q = at + 0x20
            self.life, _w20, self.at_a_time, self.times = struct.unpack_from('<4H', d, q + 0x1E)
            size, trail = (0x74, 0x28) if self.kind == 'particles 3' else (0xB0, 0x5C)
            self.trail, = struct.unpack_from('<H', d, q + trail)
            self.source = text(d[at + size:end])
            self.used = at + size + len(self.source.encode('cp932')) + (1 if self.source else 0)
            self.looks = Looks(d, looks)
            self.picture = Picture(d, shape)


class File:
    def __init__(self, d):
        self.raw = d
        mark, count, self.pictures_at, self.w0c, self.number = struct.unpack_from('<4s2I2H', d)
        if mark != b'EFCT': raise ValueError('no effect')
        at = list(struct.unpack_from('<%dI' % count, d, 16))
        inner = sorted({v for p in at for v in struct.unpack_from('<2I', d, p + 24) if v} | {len(d)})
        ends = at[1:] + [inner[0]]
        self.parts = [Part(d, a, e) for a, e in zip(at, ends)]
        self.spans = [(0, 16 + 4 * count)] + [(p.at, p.used) for p in self.parts]
        for p in self.parts:
            if p.kind != 'model':
                if p.looks: self.spans += [(p.looks_at, p.looks.end), (p.picture_at, p.picture.end)]
                continue
            for a in (p.looks_at, p.picture_at):                      # the maker's files behind a head of 10h and one of 30h bytes
                if not a: continue
                head = [v for v in struct.unpack_from('<4I', d, a) if v]
                self.spans.append((a, a + 16))
                for v in head:                                       # NMDP, NCAP, NAMP: +1Ch to +33h the places of the files inside; each says its own size
                    n = a + v
                    inside = [n + w for w in struct.unpack_from('<6I', d, n + 0x1C) if w and re.match(rb'B[A-Z][A-Z]0\xff\xfe', d[n + w:n + w + 6])]
                    if not inside: continue                          # a head without files (FF4 for DS, e646)
                    self.spans.append((n, min(inside)))
                    for q in inside: self.spans.append((q, q + u32(d, q + 8))); p.blocks.append((d[q:q + 4].decode('latin-1'), q, u32(d, q + 8)))
        self.spans = sorted(set(self.spans))

    def left(self):
        """Bytes that no part claims: how many, and how many of them are neither zero nor CCh; None when parts overlap."""
        free = loud = at = 0
        for a, e in self.spans:
            if a < at: return None
            free += a - at; loud += sum(1 for v in self.raw[at:a] if v not in (0, 0xCC)); at = e
        return free + len(self.raw) - at, loud + sum(1 for v in self.raw[at:] if v not in (0, 0xCC))


class Effects:
    def __init__(self, game):
        self.game = game if isinstance(game, ff3_nds.Game) else ff3_nds.Game(game)
        rom = self.rom = self.game.rom
        self.files = {}
        for n in rom.ids:
            if n.startswith('EFFECT/') and n.endswith('.efp'): self.files[n[7:-4]] = File(rom.file(n))
        self.by_number = {f.number: n for n, f in self.files.items()}
        self.list = self._list(rom.file('EFFECT/effect.efi'), lambda d, a: a)
        self.names = self._list(rom.file('EFFECT/debug.efi'), lambda d, a: text(d[a:a + 64]))

    @staticmethod
    def _list(d, make):
        """{file number: [its members' own numbers (0 none), or names]}."""
        out = {}
        for i in range(u32(d, 0)):
            a, n = struct.unpack_from('<2I', d, 16 + 8 * i)
            if n: out[i] = [make(d, v) for v in struct.unpack_from('<%dI' % n, d, a)]
        return out

    def name(self, number, member):
        names = self.names.get(number, ())
        return names[member] if member < len(names) else '?'

    def members(self, number):
        """{member as scripts and sequences count: Part}."""
        own = {p.number: p for p in self.files[self.by_number[number]].parts}
        return {i: own[v] for i, v in enumerate(self.list.get(number, ())) if v in own}

    def log(self):
        """The makers' log: {name: {member: {'S'|'T'|'E': (class, bytes)}}}."""
        out, kind = {}, {'Sprite or Motion': 'S', 'Texture or SkinModel': 'T', 'Emmiter BodyData': 'E'}
        name = next(n for n in self.rom.ids if n.endswith('efpsize.txt'))
        for part in self.rom.file(name).decode('cp932').split('Category No.')[1:]:
            head, rest = part.split('\n', 1)
            at, own = None, out.setdefault(head.split()[1], {})
            for line in map(str.strip, rest.split('\n')):
                at = kind.get(line, at)
                m = re.match(r'member - (\d+)\s+Attribute - (\w+)\s+\w+ - (\d+)', line)
                if m: own.setdefault(int(m[1]), {})[at] = (m[2], int(m[3]))
        return out

    def told(self, number):
        f = self.files[self.by_number[number]]
        out = ['%s: file %d, %d parts' % (self.by_number[number], number, len(f.parts))]
        for i, p in self.members(number).items():
            line = '  %2d %-24s %s' % (i, self.name(number, i), p.kind)
            if p.kind == 'sequence':
                out.append(line + ', %d frames' % p.length)
                at = 0
                for o in p.orders:
                    if o[0] == 'wait': at += o[1]
                    elif o[0] == 'start':
                        path = p.paths[o[7]] if o[7] < len(p.paths) else None
                        out.append('       frame %3d: %s%s%s' % (at, self.name(o[1], o[2]), '' if o[1] == number else ' of file %d' % o[1],
                                                                 ' along %d points in %d frames' % (len(path['points']), path['frames']) if path and len(path['points']) > 1 else ''))
                continue
            if p.kind == 'model': out.append(line + ': %s (%s)' % (p.source, ', '.join(b[0] for b in p.blocks))); continue
            k = p.looks
            out.append(line + ': %d at a time, %d times at most, each %d frames%s; %s, %d x %d, cells of %d x %d, %d in the film of %d frames' % (
                p.at_a_time, p.times, p.life, ', %d behind it' % p.trail if p.trail else '', p.picture.name, *p.picture.size, *k.cell, len(k.cells), k.frames))
        return out

    def check(self):
        lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
        left = {n: f.left() for n, f in self.files.items()}
        free, loud = sum(v[0] for v in left.values() if v), sum(v[1] for v in left.values() if v)
        kinds = collections.Counter(p.kind for f in self.files.values() for p in f.parts)
        ok('%d files, every part of one of five classes, no two parts share a byte' % len(self.files), None not in left.values() and None not in kinds, ', '.join('%s %d' % kv for kv in sorted(kinds.items())))
        ok('what lies between the parts is zero, or the CCh the makers\' compiler fills with', not loud, '%d bytes' % free)
        every = [p for f in self.files.values() for p in f.parts]
        ok('every film and every picture has the lengths its head says', all(p.looks.good and p.picture.good for p in every if p.looks))
        bad = [p.number for p in every if p.looks and (sum(c[0] for c in p.looks.cells) != p.looks.frames or p.looks.sheet != p.picture.size or any((n + 1) * p.looks.cell[0] * p.looks.cell[1] > p.looks.sheet[0] * p.looks.sheet[1] for _f, n in p.looks.cells))]
        ok('the cells last as long as the film and lie on the sheet, and the sheet is the picture', len(bad) == 10, '%d otherwise: eight end with a cell behind the sheet, two are a frame short' % len(bad))
        ok('every sequence ends with its last order at its paths, and starts only parts that are there', all(p.tight for p in every if p.kind == 'sequence') and
           all(o[1] in self.list and o[2] < len(self.list[o[1]]) and self.list[o[1]][o[2]] for p in every if p.kind == 'sequence' for o in p.orders if o[0] == 'start'),
           '%d starts' % sum(1 for p in every if p.kind == 'sequence' for o in p.orders if o[0] == 'start'))
        ok('the list names the parts of each file in their order and nothing else', all([v for v in self.list.get(f.number, ()) if v] == [p.number for p in f.parts] for f in self.files.values()) and set(self.list) == set(self.by_number), '%d files, %d members' % (len(self.list), sum(map(len, self.list.values()))))
        ok('the makers\' names are as many as the members', {k: len(v) for k, v in self.list.items()} == {k: len(v) for k, v in self.names.items()})
        same = other = 0
        for name, members in self.log().items():
            if name not in self.files: continue
            f = self.files[name]
            now = self.members(f.number)
            for i, sizes in members.items():
                p = now.get(i)
                if p is None or p.looks is None or 'S' not in sizes: other += 1; continue
                hit = p.looks.end - p.looks_at == sizes['S'][1] and ('T' not in sizes or p.picture.end - p.picture_at == sizes['T'][1])
                same += hit; other += not hit
        ok('the makers\' log of an earlier day gives the same bytes for films and pictures of most parts', same > other, '%d the same, %d changed since or not particles' % (same, other))
        return lines


def cells(p):
    """The film of a particle as one sheet, cell beside cell in the order they show: (w, h, rgba)."""
    w, h = p.looks.cell
    sw, sh, dots = p.picture.paint()
    across = max(sw // w, 1)
    out, n = bytearray(4 * w * h * len(p.looks.cells)), len(p.looks.cells)
    for k, (_frames, cell) in enumerate(p.looks.cells):
        x0, y0 = cell % across * w, cell // across * h
        for y in range(h):
            if y0 + y < sh and x0 + w <= sw: a = 4 * ((y0 + y) * sw + x0); b = 4 * (y * w * n + k * w); out[b:b + 4 * w] = dots[a:a + 4 * w]
    return w * n, h, bytes(out)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('game')
    p.add_argument('--check', action='store_true')
    p.add_argument('--list', action='store_true')
    p.add_argument('--effect', type=int)
    p.add_argument('--draw')
    a = p.parse_args()
    e = Effects(a.game)
    if a.check:
        lines = e.check()
        for what, yes, note in lines: print('%-4s %s%s' % ('ok' if yes else 'FAIL', what, ' (%s)' % note if note else ''))
        sys.exit(not all(yes for _w, yes, _n in lines))
    if a.list:
        for number, name in sorted(e.by_number.items()): print('%4d %-14s %s' % (number, name, ', '.join(e.name(number, i) for i in e.members(number))))
    if a.effect is not None and not a.draw: print('\n'.join(e.told(a.effect)))
    if a.draw:
        os.makedirs(a.draw, exist_ok=True)
        for number in [a.effect] if a.effect is not None else sorted(e.by_number):
            for i, part in e.members(number).items():
                if part.looks:
                    where = os.path.join(a.draw, '%03d_%02d_%s' % (number, i, re.sub(r'\W+', '_', e.name(number, i))))
                    png(where + '.png', *part.picture.paint()); png(where + '_film.png', *cells(part))


if __name__ == '__main__':
    main()
