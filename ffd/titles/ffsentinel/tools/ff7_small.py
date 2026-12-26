#!/usr/bin/env python3
"""Small games of Final Fantasy VII for PlayStation: what is in each file, prizes and names of the chocobo races, the maps of the submarine.

  python3 -B tools/ff7_small.py DISC --check
  python3 -B tools/ff7_small.py DISC --files                       # every file of MINI/ with what is in it
  python3 -B tools/ff7_small.py DISC --chocobo                     # prizes of the four classes, names
  python3 -B tools/ff7_small.py DISC --submarine 0                 # a map of the submarine in letters, its first numbers
  python3 -B tools/ff7_small.py DISC --out DIR                     # the pictures (.TIM) of all files as PNG

Evidence: docs/games/ff7-psx-small.md. DIR must stay outside Git. Standard library only.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_field as W
import ff7_psx as F
from ff7_menus import Menus
from ff7_psx import u16, u32

PROGRAMS = {'CHOCOBO': 'chocobo race', 'CONDOR': 'battle at Fort Condor', 'HIGHWAY': 'escape from Midgar on the motorcycle', 'JET': 'shooting coaster', 'SNOBO': 'snowboard down to the great glacier', 'SNOBO2': 'snowboard at the Gold Saucer', 'SUBMAR': 'submarine'}
#: files a program names in its own list (sector, length), and those it asks for by other ways
OWN = {'CHOCOBO': ['CHOCOBO.DAT'], 'CONDOR': ['CONDOR0.LZS', 'CONDOR1.LZS', 'CONDOR2.LZS', 'CONDOR3.LZS', 'CONDOR4.LZS', 'DATA.BIN'], 'HIGHWAY': ['H_TEX.BIN', 'H_KAWAI.BIN', 'H_XBIN.BIN'], 'JET': ['TEXADR.BIN', 'TEX.BIN', 'XBINADR.BIN', 'XBIN2.BIN'], 'SNOBO': ['BGM.LZS', 'TIM.LZS', 'TMD.LZS'], 'SNOBO2': ['BGM2.LZS', 'TIM2.LZS', 'TMD2.LZS'],
       'SUBMAR': ['ASERI2.SND', 'SENSUI.SND', 'SEN003E.TIZ', 'SEN013E.TIZ'] + ['INITDAT%d.BIN' % i for i in range(6)]}
PRIZES = {'C': 0x800B23C0, 'B': 0x800B2380, 'A': 0x800B232C, 'S': 0x800B22D0}; PRIZE_NAMES, RIDERS = 0x800B23EC, 0x800B256C


class Small:
    def __init__(self, g): self.g = g

    def data(self, name): b = self.g.read('MINI/' + name); return F.lzs(b) if name.endswith(('.LZS', '.TIZ')) else b

    def pictures(self, name):
        """[(place, colours, wide, high, dots)]; pictures without colours of their own get grey steps."""
        b = self.data(name); out = []; p = 0
        while p + 20 < len(b):
            if u32(b, p) == 16 and u32(b, p + 4) in (8, 9):
                n, x, y, w, h = struct.unpack_from('<I4H', b, p + 8)
                if n == 12 + 2 * w * h and x < 1024 and y < 512 and p + 8 + n + 12 <= len(b):
                    m, x, y, w2, h2 = struct.unpack_from('<I4H', b, p + 8 + n)
                    if w2 and h2 and x < 1024 and y < 512 and m == 12 + 2 * w2 * h2 and p + 8 + n + m <= len(b): c, wide, high, d = Menus.picture(b[p:p + 8 + n + m]); out.append((p, c, wide, high, d)); p += 8 + n + m; continue
            p += 4
        return out

    def bodies(self, name):
        """Number of objects of the TMD files (head 41h) in a file."""
        b = self.data(name); return [u32(b, p + 8) for p in range(0, len(b) - 40, 4) if u32(b, p) == 0x41 and u32(b, p + 4) in (0, 1) and 0 < u32(b, p + 8) < 1024 and 12 <= u32(b, p + 12) < len(b)] if name.startswith('TMD') else []

    def songs(self, name): b = self.data(name); return [u16(b, p + 4) for p in range(0, len(b) - 16) if b[p:p + 4] == b'AKAO' and b[p + 10] == 0x96]

    def prizes(self):
        """{class: [(prize, only after a mark, points for selling, one of them at most)]}"""
        a, b, _c = self.g.program('MINI/CHOCOBO.BIN'); return {k: [tuple(b[p - a + 4 + 4 * i:p - a + 8 + 4 * i]) for i in range(u32(b, p - a))] for k, p in PRIZES.items()}

    def prize_names(self): a, b, _c = self.g.program('MINI/CHOCOBO.BIN'); p = PRIZE_NAMES - a; return [F.letters(b, p + 16 * i, p + 16 * i + 16)[0] for i in range(24)]

    def riders(self): a, b, _c = self.g.program('MINI/CHOCOBO.BIN'); p = RIDERS - a; return [F.letters(b, p + 8 * i, p + 8 * i + 8)[0] for i in range(43)]

    def submarine(self, i): b = self.data('INITDAT%d.BIN' % i); return [b[64 * y:64 * y + 64].decode('ascii') for y in range(64)], struct.unpack_from('<1536i', b, 4096)


def check(g):
    s = Small(g); ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    here = {n[5:] for n in g.sizes if n.startswith('MINI/')}; named = {n for x in OWN.values() for n in x} | {n + '.BIN' for n in PROGRAMS}; say(not named - here and here - named == {'CDREND.BIN'}, '%d files, each belongs to one of %d programs but CDREND.BIN (a text that ends the disc)' % (len(here), len(PROGRAMS)))
    n = {x: len(s.pictures(x)) for x in sorted(here)}; say(sum(n.values()) == 96, '%d pictures: %s' % (sum(n.values()), ', '.join('%s %d' % e for e in n.items() if e[1]))); say(True, 'bodies: ' + ', '.join('%s %s' % (x, s.bodies(x)) for x in sorted(here) if s.bodies(x)))
    p = s.prizes(); say(all(x[0] < 24 for v in p.values() for x in v), 'prizes: %s; 43 names of riders' % ', '.join('%s %d' % (k, len(v)) for k, v in p.items())); say(all(set(''.join(s.submarine(i)[0])) <= set('0123456789:') for i in range(6)), '6 maps of the submarine, 64 x 64'); return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--files', action='store_true'); ap.add_argument('--chocobo', action='store_true'); ap.add_argument('--submarine', type=int); ap.add_argument('--out'); a = ap.parse_args(); g = W.Game(a.disc); s = Small(g)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.files:
        for k, what in PROGRAMS.items():
            print('%s: %s' % (k + '.BIN', what))
            for n in OWN[k]: print('  %-13s %7d bytes, %7d unpacked; pictures %d, bodies %s, songs %s' % (n, g.sizes['MINI/' + n], len(s.data(n)), len(s.pictures(n)), s.bodies(n) or '-', s.songs(n) or '-'))
    if a.chocobo:
        names = s.prize_names()
        for k, v in s.prizes().items(): print('class %s: %s' % (k, ', '.join('%s (%d GP%s%s)' % (names[x[0]], x[2], ', later' if x[1] else '', ', rare' if x[3] else '') for x in v)))
        print('names: ' + ', '.join(s.riders()))
    if a.submarine is not None: m, v = s.submarine(a.submarine); print('\n'.join(m)); print(v[:40])
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        for n in sorted(x[5:] for x in g.sizes if x.startswith('MINI/')):
            for p, c, w, h, d in s.pictures(n): W.png(os.path.join(a.out, '%s_%06X.png' % (n.replace('.', '_'), p)), w, h, Menus.rgba(c[0], d))


if __name__ == '__main__': main()
