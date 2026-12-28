#!/usr/bin/env python3
"""Textures of the DS maker's 3D files (BTX0, BMD0 with pictures inside), any Nintendo DS cartridge: read, checked, painted.

  python3 tools/nds_textures.py GAME.nds --check                 every texture block tiles; every texture and palette lies in it; how many pair by name
  python3 tools/nds_textures.py GAME.nds --list [--only TEXT]    file, texture, form, size, palette
  python3 tools/nds_textures.py GAME.nds --draw DIR [--only TEXT]    PNGs, not for Git

Forms (HIGH: every block of Final Fantasy III reads to its last byte; the seven pixel forms are those of the console's 3D hardware):
  BTX0/BMD0: mark, FEFFh, version, u32 size, u16 10h, u16 blocks, u32 place of each. TEX0: u32 size, 08h unused, 0Ch u16 bytes / 8 of the dots, 0Eh u16 list of
    textures, 14h u32 place of the dots; the same at 1Ch, 1Eh and 24h for textures of 4 x 4 squares with 28h their second table; 30h u16 bytes / 8 of the
    colours, 34h u32 list of palettes, 38h u32 place of the colours.
  A list: u8 0, u8 count, u16 bytes, u16 8, u16 place of its data; there u16 bytes of a record, u16 place of the names (16 bytes each).
  A texture's record: u32 (bits 0-15 place / 8, 20-22 width 8 << n, 23-25 height, 26-28 form, 29 colour 0 is clear), u32 the size again. A palette's: u16 place / 8.
Read-only on its input.
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nds
from nds_2d import png

FORMS = {1: 'A3I5', 2: '4 colours', 3: '16 colours', 4: '256 colours', 5: '4x4 squares', 6: 'A5I3', 7: 'direct'}
BITS = {1: 8, 2: 2, 3: 4, 4: 8, 5: 2, 6: 8, 7: 16}


def colour(v): return (v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31


def paint(form, w, h, dots, colours, clear=False, second=b''):
    """(w, h, rgba) of the console's seven pixel forms; `colours` is the palette's bytes, `second` the other table of form 5."""
    out = bytearray(4 * w * h)
    pal = [colour(v) for v in struct.unpack('<%dH' % (len(colours) // 2), colours[:len(colours) & ~1])]
    get = lambda i: pal[i] if i < len(pal) else (255, 0, 255)

    def dot(x, y, rgb, a=255): out[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((*rgb, a))
    if form == 5:
        for k in range(w * h // 16):
            bits, more = struct.unpack_from('<I', dots, 4 * k)[0], struct.unpack_from('<H', second, 2 * k)[0]
            base, mode = (more & 0x3FFF) * 2, more >> 14
            c = [get(base), get(base + 1)]
            if mode == 0: c += [get(base + 2), None]
            elif mode == 1: c += [tuple((a + b) // 2 for a, b in zip(*c)), None]
            elif mode == 2: c += [get(base + 2), get(base + 3)]
            else: c += [tuple((5 * a + 3 * b) // 8 for a, b in zip(*c)), tuple((3 * a + 5 * b) // 8 for a, b in zip(*c))]
            for i in range(16):
                v = c[bits >> 2 * i & 3]
                if v is not None: dot(k % (w // 4) * 4 + i % 4, k // (w // 4) * 4 + i // 4, v)
        return w, h, bytes(out)
    for i in range(w * h):
        x, y = i % w, i // w
        if form == 7:
            v = struct.unpack_from('<H', dots, 2 * i)[0]
            if v >> 15: dot(x, y, colour(v))
            continue
        bits = BITS[form]
        v = dots[i * bits // 8] >> i * bits % 8 & (1 << bits) - 1
        if form == 1: a = v >> 5; dot(x, y, get(v & 31), (4 * a + a // 2) * 255 // 31)
        elif form == 6: dot(x, y, get(v & 7), (v >> 3) * 255 // 31)
        elif v or not clear: dot(x, y, get(v))
    return w, h, bytes(out)


def listed(d, at):
    """[(name, record)] of one of the maker's lists, and its length."""
    _zero, count, size, _eight, data = struct.unpack_from('<BBHHH', d, at)
    if not count: return [], size
    unit, names = struct.unpack_from('<HH', d, at + data)
    return [(d[at + data + names + 16 * i:at + data + names + 16 * i + 16].split(b'\0')[0].decode('latin-1'), d[at + data + 4 + unit * i:at + data + 4 + unit * (i + 1)]) for i in range(count)], size


class Textures:
    """One block of pictures: `textures` [(name, form, w, h, place, clear)], `palettes` [(name, place)]."""

    def __init__(self, d, at=0):
        size, count = struct.unpack_from('<I', d, at + 8)[0], struct.unpack_from('<H', d, at + 14)[0]
        self.d, self.end = d, at + size
        places = [at + p for p in struct.unpack_from('<%dI' % count, d, at + 16)]
        self.at = t = next((p for p in places if d[p:p + 4] == b'TEX0'), None)
        self.textures, self.palettes = [], []
        if t is None: return
        self.size = struct.unpack_from('<I', d, t + 4)[0]
        self.dots, self.squares, self.second, self.colours = (t + struct.unpack_from('<I', d, t + o)[0] for o in (0x14, 0x24, 0x28, 0x38))
        self.bytes = {'dots': struct.unpack_from('<H', d, t + 0x0C)[0] * 8, 'squares': struct.unpack_from('<H', d, t + 0x1C)[0] * 8, 'colours': struct.unpack_from('<H', d, t + 0x30)[0] * 8}
        for name, rec in listed(d, t + struct.unpack_from('<H', d, t + 0x0E)[0])[0]:
            v, = struct.unpack_from('<I', rec)
            self.textures.append((name, v >> 26 & 7, 8 << (v >> 20 & 7), 8 << (v >> 23 & 7), (v & 0xFFFF) * 8, bool(v >> 29 & 1)))
        self.palettes = [(name, struct.unpack_from('<H', rec)[0] * 8) for name, rec in listed(d, t + struct.unpack_from('<I', d, t + 0x34)[0])[0]]

    def palette_of(self, name):
        """The palette that belongs to a texture by its name, or by its place when there are as many of both, or the only one."""
        names = [n for n, _ in self.palettes]
        for wanted in (name, name + '_pl', name[:13] + '_pl', name[:12] + '_pl'):
            if wanted in names: return wanted
        with_it = [n for n in names if n.startswith(name[:10])]
        if len(with_it) == 1: return with_it[0]
        if len(names) == 1: return names[0]
        textures = [t[0] for t in self.textures]
        return names[textures.index(name)] if len(names) == len(textures) else None

    def paint(self, name, palette=None):
        _n, form, w, h, place, clear = next(t for t in self.textures if t[0] == name)
        palette = palette or self.palette_of(name)
        at = dict(self.palettes).get(palette)
        colours = self.d[self.colours + at:self.colours + self.bytes['colours']] if at is not None else b''
        n = w * h * BITS[form] // 8
        if form == 5: return paint(5, w, h, self.d[self.squares + place:self.squares + place + n], colours, False, self.d[self.second + place // 2:self.second + place // 2 + n // 2])
        return paint(form, w, h, self.d[self.dots + place:self.dots + place + n], colours, clear)


def blocks(d):
    """Every block of pictures in a file, also inside other files' wrappings."""
    out = []
    for mark in (b'BTX0\xff\xfe', b'BMD0\xff\xfe'):
        at = d.find(mark)
        while at >= 0:
            t = Textures(d, at)
            if t.at is not None: out.append(t)
            at = d.find(mark, at + 1)
    return out


def every(rom, only=''):
    """(file, block) of a cartridge."""
    for n in sorted(rom.ids):
        if only and only not in n: continue
        d = rom.file(n)
        if n.endswith('.lz') and d: d = nds.lz10(d)[0]
        for t in blocks(d): yield n, t


def check(rom):
    files, textures, forms, lost, loose, wrong = set(), 0, {}, [], 0, []
    for n, t in every(rom):
        files.add(n)
        if t.at + t.size > t.end or t.colours + t.bytes['colours'] - t.at > t.size: wrong.append(n)
        for name, form, w, h, place, _clear in t.textures:
            textures += 1
            forms[FORMS.get(form, form)] = forms.get(FORMS.get(form, form), 0) + 1
            if form not in FORMS or place + w * h * BITS[form] // 8 > t.bytes['squares' if form == 5 else 'dots']: lost.append((n, name))
            if form != 7 and t.palette_of(name) is None: loose += 1
    return [('%d textures in %d files lie in their blocks' % (textures, len(files)), not lost and not wrong, lost[:3] or wrong[:3] or ', '.join('%s %d' % kv for kv in sorted(forms.items(), key=str))),
            ('a palette for each by name, place or because there is one', not loose, '%d without' % loose)]


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('game')
    p.add_argument('--check', action='store_true')
    p.add_argument('--list', action='store_true')
    p.add_argument('--only', default='')
    p.add_argument('--draw')
    a = p.parse_args()
    rom = nds.Rom(a.game)
    if a.check:
        lines = check(rom)
        for what, yes, note in lines: print('%-4s %s (%s)' % ('ok' if yes else 'FAIL', what, note))
        sys.exit(not all(yes for _w, yes, _n in lines))
    if a.draw: os.makedirs(a.draw, exist_ok=True)
    for n, t in every(rom, a.only):
        for name, form, w, h, _place, clear in t.textures:
            if a.list: print('%-44s %-16s %-11s %4d x %-4d %s%s' % (n, name, FORMS.get(form, form), w, h, t.palette_of(name), ', colour 0 clear' if clear else ''))
            if a.draw:
                png(os.path.join(a.draw, '%s__%s.png' % (n.replace('/', '_').split('.')[0], name.replace('/', '_'))), *t.paint(name))


if __name__ == '__main__':
    main()
