#!/usr/bin/env python3
"""Final Fantasy, MSX2 (1989): pictures, monsters, people, tiles and maps, drawn from the owner's game disk.

  python3 -B tools/ff1_msx_media.py GAME.dsk --check                # what is read whole
  python3 -B tools/ff1_msx_media.py GAME.dsk --picture LAND OUT.ppm # a .PIC file
  python3 -B tools/ff1_msx_media.py GAME.dsk --monsters OUT.ppm     # all 128; --people OUT.ppm likewise
  python3 -B tools/ff1_msx_media.py GAME.dsk --battle OUT.ppm       # members, grounds, weapons and spells
  python3 -B tools/ff1_msx_media.py GAME.dsk --map 0 OUT.ppm        # one of the 61 maps with its people
  python3 -B tools/ff1_msx_media.py GAME.dsk --world OUT.ppm

Writes only the files named. Places: data/ff1_msx.json; evidence: docs/games/ff1-msx.md."""
import argparse, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_msx, ff1_nes_media
from ff1_msx import BOOK, Rom, at

M = ff1_nes_media.M


class Picture:
    """``wide`` by ``high`` dots, one byte each (0 to 15), and the sixteen colours (red, green, blue)."""
    def __init__(self, wide, high, dots, colours): self.wide = wide; self.high = high; self.dots = dots; self.colours = colours

    def rgb(self, back=None): c = [bytes(v) for v in self.colours]; c[0] = bytes(back) if back else c[0]; return self.wide, self.high, b''.join(c[v] for v in self.dots)

    def part(self, x, y, wide, high): return Picture(wide, high, b''.join(self.dots[(y + k) * self.wide + x:(y + k) * self.wide + x + wide] for k in range(high)), self.colours)


def unpack(raw):
    """(Picture, the place behind its last byte) of a picture file."""
    k = BOOK['pictures']; mode, _zero, _left, _top, wide, high = struct.unpack_from('<2B4H', raw); p = at(k['data']); out = bytearray(); c = raw[at(k['colours']):]
    if mode != 5 or not 0 < wide <= 128 or not 0 < high <= 212: raise ValueError('no picture')
    colours = [tuple((v & 7) * 255 // 7 for v in (c[2 * i] >> 4, c[2 * i + 1], c[2 * i])) for i in range(16)]
    for _ in range(high):
        row = bytearray(); v = raw[p]; p += 1
        while True:
            row.append(v)
            if len(row) == wide: break
            w = raw[p]; p += 1
            if w != v: v = w; continue
            row += bytes([v]) * min(raw[p] - 1, wide - len(row)); p += 1
            if len(row) == wide: break
            v = raw[p]; p += 1
        for v in row: out += bytes((v >> 4, v & 15))
    return Picture(2 * wide, high, bytes(out), colours), p


class Media:
    def __init__(self, rom): self.rom = rom; self.disk = rom.disk; self._seen = {}; self.colours = self.file(BOOK['colours_from']).colours

    def file(self, name):
        if name not in self._seen: self._seen[name] = unpack(self.disk.files[name])[0]
        return self._seen[name]

    def names(self): return [n for n in self.disk.files if n.endswith('.PIC')]

    def monster_at(self, i): k = BOOK['monsters']; first = struct.unpack('<H', self.disk.at(k['first'], 2))[0]; n, many = self.disk.at((k['list'][0], '%X' % (at(k['list'][1]) + 2 * i)), 2); return first + n, many

    def monster(self, i): return unpack(self.disk.sector(*self.monster_at(i)))[0]

    def pose(self, name, n, first=0):
        """A pose of three sprites: 16 by 16 dots, 0 where nothing is drawn."""
        size = BOOK['figures']['size']; b = self.disk.files[name] + bytes(size); q = first + size * n; out = bytearray(256)
        for s in range(3):
            for y in range(16):
                c = b[q + 40 * s + 32 + y // 2]; c = c & 15 if y & 1 else c >> 4
                for x in range(16):
                    if b[q + 40 * s + y + 16 * (x >> 3)] >> 7 - (x & 7) & 1: out[16 * y + x] |= c
        return Picture(16, 16, bytes(out), self.colours)

    def figure(self, look, way=0): return self.pose(BOOK['figures']['people'][0], 4 * look + way)

    def vehicle(self, n): return self.pose(BOOK['figures']['vehicles'][0], n)

    def shown(self, picture, colours, turned=False, more=0):
        """What stands beside a member in battle, by the two numbers of a weapon or spell; ``more``: 1 for the second figure of a spell."""
        k = BOOK['shown']; name, first = k['at']; p = self.pose(name, (picture >> 2 & 31) + more, at(first)); c = self.disk.at(k['colours'], 48)[3 * (colours & 15):][:3]
        dots = bytes(c[v - 1] if 0 < v < 4 else v for v in p.dots); return Picture(16, 16, b''.join(dots[16 * y:16 * y + 16][::-1] for y in range(16)) if turned else dots, p.colours)

    def member(self, c, pose):
        """A class in battle."""
        k = BOOK['members']; x = k['battle_poses'][pose][1]; return self.file(k['battle'][c // 6]).part(120 * (c & 1) + x, 24 * (c % 6 // 2), 24 if pose == 5 else 16, 24)

    def walker(self, c, pose): return self.file(BOOK['members']['map'][c // 6]).part(128 * (c & 1) + 16 * pose, 16 * (c % 6 // 2), 16, 16)

    def ground(self, n): k = BOOK['grounds']; return self.file(k['file']).part(k['wide'] * (n & 7), k['high'] * (n >> 3), k['wide'], k['high'])

    def square(self, sheet, tiles):
        """16 by 16 dots of four tiles of a sheet."""
        s = self.file(sheet); out = [bytearray(16) for _ in range(16)]
        for i, t in enumerate(tiles):
            for y in range(8): p = (8 * (t >> 5) + y) * s.wide + 8 * (t & 31); out[8 * (i >> 1) + y][8 * (i & 1):8 * (i & 1) + 8] = s.dots[p:p + 8]
        return [bytes(r) for r in out]

    def _laid(self, rows, square, sheet):
        S = {v: square(v) for v in {v for r in rows for v in r}}; return Picture(16 * len(rows[0]), 16 * len(rows), b''.join(b''.join(S[v][k] for v in row) for row in rows for k in range(16)), self.file(sheet).colours)

    def world(self): b = self.rom.b; k = M['world']; sheet = BOOK['squares']['world']; return self._laid(ff1_nes_media.World(self.rom).rows(), lambda v: self.square(sheet, [b[at(t) + v] for t in k['tiles']]), sheet)

    def map(self, m, people=True):
        maps = ff1_nes_media.Maps(self.rom); n = maps.tiles(m); sheet = BOOK['squares']['sets'] % n; first = at(M['squares']['tiles']) + 0x200 * n; b = self.rom.b
        p = self._laid([[v & 0x7F for v in r] for r in maps.squares(m)], lambda v: self.square(sheet, [b[first + 0x80 * i + v] & 0x7F for i in range(4)]), sheet); dots = bytearray(p.dots)
        for q in self.rom.rows[m] if people else ():
            f = self.figure(q['look'])
            for y in range(16):
                for x in range(16):
                    if f.dots[16 * y + x]: dots[(16 * q['down'] + y) * p.wide + 16 * q['across'] + x] = f.dots[16 * y + x]
        return Picture(p.wide, p.high, bytes(dots), p.colours)


def sheet(pictures, across, back=(60, 60, 90)):
    """(wide, high, RGB) of pictures in rows, each in a field as large as the largest."""
    pictures = list(pictures); w = max(p.wide for p in pictures) + 2; h = max(p.high for p in pictures) + 2; down = -(-len(pictures) // across); out = bytearray(bytes(back) * (w * across * h * down))
    for i, p in enumerate(pictures):
        _w, _h, rgb = p.rgb(back)
        for y in range(p.high): q = ((i // across * h + y) * w * across + i % across * w) * 3; out[q:q + 3 * p.wide] = rgb[3 * y * p.wide:3 * (y + 1) * p.wide]
    return w * across, h * down, bytes(out)


def checks(r):
    g = Media(r); d = r.disk; out = []; whole = same = 0
    for n in g.names(): p = unpack(d.files[n])[1]; rest = d.files[n][p:]; whole += len(rest) < 512 and (r.latin or not any(rest))
    out.append(('pictures read whole, with nothing but 0 behind them in their last sector', whole, len(g.names()))); good = 0; taken = set()
    for i in range(BOOK['monsters']['count']): first, many = g.monster_at(i); raw = d.sector(first, many); p = unpack(raw)[1]; good += (many - 1) * 512 < p <= many * 512 and not any(raw[p:]); taken.update(range(first, first + many))
    out.append(('monsters read whole, in just as many sectors as the list says', good, 128)); used = {s for a, b in d.sectors.values() for s in range(a, b + 1)}; out.append(('sectors of monsters that a file has too', len(taken & used), 0)); out.append(('sectors of monsters without a gap', max(taken) - min(taken) + 1, len(taken)))
    b, c = d.files['EXTRA.SPR'], d.files['EXTRA2.SPR']; out.append(('colours of the 120 poses that stand in the second file again', sum(b[120 * i + 40 * s + 32:120 * i + 40 * s + 40] == c[24 * i + 8 * s:24 * i + 8 * s + 8] for i in range(120) for s in range(3)), 360))
    out.append(('looks of people, of 30, that some map has: all but 6', len({q['look'] for m in r.rows for q in m} - {6}), 29)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('disk'); add('--check', action='store_true'); add('--picture', nargs=2, metavar=('NAME', 'OUT')); add('--monsters'); add('--people'); add('--battle'); add('--map', nargs=2, metavar=('N', 'OUT')); add('--world'); a = p.parse_args(); r = Rom(a.disk); g = Media(r); bad = 0
    def save(path, got):
        with open(path, 'wb') as f: f.write(b'P6 %d %d 255\n' % got[:2] + got[2])
    if a.check:
        for what, good, of in checks(r): bad += good != of; print('%s  %s of %s  %s' % ('ok  ' if good == of else 'open', good, of, what))
    if a.picture: save(a.picture[1], g.file(a.picture[0].upper() + '.PIC').rgb())
    if a.monsters: save(a.monsters, sheet([g.monster(i) for i in range(128)], 16))
    if a.people: save(a.people, sheet([g.figure(i // 4, i % 4) for i in range(120)] + [g.vehicle(i) for i in range(BOOK['figures']['vehicles'][1])], 16))
    if a.battle:
        T = [(r.row('weapons', i), 0) for i in range(40)] + [(r.row('spells', i), 1) for i in range(64)]
        save(a.battle, sheet([g.member(c, k) for c in range(12) for k in range(7)] + [g.walker(c, k) for c in range(12) for k in range(8)] + [g.ground(i) for i in range(16)] + [g.shown(t['picture'], t['colours'], bool(k), 0) if not spell else g.shown(t['picture'], t['colours'], False, k) for t, spell in T if t['picture'] for k in (0, 1)], 28))
    if a.map: save(a.map[1], g.map(int(a.map[0])).rgb())
    if a.world: save(a.world, g.world().rgb())
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
