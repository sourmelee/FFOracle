#!/usr/bin/env python3
"""Shops, prices, texts and pictures of the menus of Final Fantasy VII for PlayStation.

  python3 -B tools/ff7_menus.py DISC --check
  python3 -B tools/ff7_menus.py DISC --shops                       # what each shop sells, for how much, and who opens it
  python3 -B tools/ff7_menus.py DISC --texts [SHOPMENU]            # texts of the menu programs, with their places
  python3 -B tools/ff7_menus.py DISC --out DIR                     # portraits, letters, window parts as PNG
  python3 -B tools/ff7_menus.py DISC --write "Hello" OUT.png       # a line in the letters of the game

Read in SHOPMENU.MNU (loads at 801D0000) and SCUS_941.63 (80011C1C chooses a menu, 8001D8A4 paints a letter). Evidence: docs/games/ff7-psx-menus.md. DIR must stay outside Git.
"""
import argparse, collections, os, re, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_field as W
import ff7_psx as F
from ff7_battle_models import tim
from ff7_psx import u16, u32
import psx_3d as D

SHOPS, SHOP_COUNT, PRICES, MATERIA_PRICES, SHOP_NAMES, GREETINGS = 0x4714, 80, 0x6854, 0x6E54, 0x42C8, 0x4378
#: where the texts of each program lie (from, to); every text ends with FF, zeros fill its place
TEXTS = {'main': (0x39248, 0x39358), 'SHOPMENU': (0x42C8, 0x46B6), 'SHOPMENU, more': (0x6154, 0x6851), 'EQIPMENU': (0x83F8, 0x8825), 'SAVEMENU': (0x12CFC, 0x1357E), 'FORMMENU': (0x1CFC, 0x2029), 'NAMEMENU': (0x8E6C, 0x8F23), 'CNFGMENU': (0x1AE8, 0x244E), 'ITEMMENU, answers': (0x3260, 0x35B0), 'ITEMMENU': (0x3CD4, 0x3D52),
         'LIMTMENU': (0x2128, 0x230A), 'MGICMENU': (0x2934, 0x2A47), 'STATMENU': (0x196C, 0x1D77)}
#: portraits in the order of the program (80048FE8)
PORTRAITS = ['CLOUD', 'BARRE', 'TIFA', 'EARITH', 'RED', 'YUFI', 'KETC', 'BINS', 'CIDO', 'PCLOUD', 'PCEFI', 'CHOCO', 'KALI']
PORTRAIT_NAMES = ['Cloud', 'Barret', 'Tifa', 'Aerith', 'Red XIII', 'Yuffie', 'Cait Sith', 'Vincent', 'Cid', 'young Cloud', 'Sephiroth', 'chocobo', 'a stand-in that says "now printing"']


class Menus:
    def __init__(self, g): self.g = g

    def program(self, name): return self.g.main if name == 'main' else self.g.read('MENU/%s.MNU' % name)

    def texts(self, name):
        """[(place, text)]"""
        a, e = TEXTS[name]; b = self.program(name.split(',')[0]); out = []; p = a
        while p < e:
            if b[p] in (0, 0xFF): p += 1; continue
            t, q = F.letters(b, p, e); out.append((p, t)); p = q
        return out

    def shop_kinds(self): return [t for _p, t in self.texts('SHOPMENU')][:9]

    def shop(self, i):
        """(kind, [(is Materia, number)])"""
        b = self.program('SHOPMENU'); p = SHOPS + 84 * i; k, n = struct.unpack_from('<2H', b, p); return k, [(bool(t), x) for t, x in struct.iter_unpack('<2I', b[p + 4:p + 4 + 8 * n])]

    def price(self, materia, i): return u32(self.program('SHOPMENU'), (MATERIA_PRICES if materia else PRICES) + 4 * i)

    def name(self, materia, i):
        """Items count through: 0 items, 128 weapons, 256 armour, 288 accessories."""
        g = self.g
        if materia: return g.names('materia')[i]
        for first, kind in ((288, 'accessories'), (256, 'armour'), (128, 'weapons'), (0, 'items')):
            if i >= first: n = g.names(kind); return n[i - first] if i - first < len(n) else '%s %d' % (kind, i - first)

    def openers(self):
        """{shop: {field: name of the place}} by every script of the fields; needs a game of ff7_field."""
        def make():
            out = collections.defaultdict(dict); g = self.g
            for i, n in enumerate(g.fields_list()):
                f = g.field(i)
                if not f or not f.there: continue
                for who in range(len(f.people)):
                    for a, b in f.scripts(who).values():
                        for _p, c, x in f.steps(a, b):
                            if c == 0x49 and x[1] == 8 and not x[0]: out[x[2]][n] = f.shown_name
            return dict(out)
        return self.g.kept('shops opened', make)

    # -- pictures ---------------------------------------------------------------------------------
    @property
    def window(self):
        """The three parts of INIT/WINDOW.BIN: window and marks, letters, widths."""
        def make():
            b = self.g.read('INIT/WINDOW.BIN'); p = 0; out = []
            while p + 6 < len(b) and u16(b, p): n = u16(b, p); out.append(zlib.decompress(b[p + 6:p + 6 + n], 31)); p += 6 + n
            return out
        return self.g.kept('window', make)

    @staticmethod
    def picture(b):
        """(colours [[...]], wide, high, dots) of a .TIM; the length of a letter sheet is too small by half in its head."""
        flags = u32(b, 4); p = 8; n = u32(b, p); _x, _y, w, h = struct.unpack_from('<4H', b, p + 4); c = struct.unpack_from('<%dH' % (w * h), b, p + 12); p += n; _x, _y, w, h = struct.unpack_from('<4H', b, p + 4); d = b[p + 12:p + 12 + 2 * w * h]; size = 256 if flags & 7 else 16
        if not flags & 7: d = bytes(v >> s & 15 for v in d for s in (0, 4))
        return [c[i:i + size] for i in range(0, len(c), size)], w * (2 if flags & 7 else 4), h, d

    @staticmethod
    def rgba(colours, dots): return b''.join(bytes((*D.rgb(colours[v]), 255 if colours[v] else 0)) for v in dots)

    def portrait(self, i): c, w, h, d = self.picture(self.g.read('MENU/%s.TIM' % PORTRAITS[i])); return w, h, self.rgba(c[0], d)

    def letter(self, code):
        """(space before it, its width, 12 x 12 dots)"""
        _c, w, _h, d = self.picture(self.window[1]); v = self.window[2][code]; x, y = code % 21 * 12, code // 21 * 12; return v >> 5, v & 31, [d[(y + j) * w + x:(y + j) * w + x + 12] for j in range(12)]

    def write(self, codes, colour=7):
        c = self.picture(self.window[1])[0][colour]; wide = sum(a + b for a, b, _d in map(self.letter, codes)) + 12; out = bytearray(4 * wide * 12); x = 0
        for k in codes:
            a, b, rows = self.letter(k); x += a
            for j, r in enumerate(rows):
                for i, v in enumerate(r):
                    if v: out[4 * (j * wide + x + i):4 * (j * wide + x + i) + 4] = bytes((*D.rgb(c[v]), 255))
            x += b
        return wide, 12, bytes(out)


def check(g):
    m = Menus(g); ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    shops = [m.shop(i) for i in range(SHOP_COUNT)]; say(all(k < 9 and 1 <= len(x) <= 10 and all(n < (96 if mt else 320) and m.price(mt, n) > 1 for mt, n in x) for k, x in shops), '%d shops with %d things, each has a price' % (len(shops), sum(len(x) for _k, x in shops)))
    o = m.openers(); say(all(k < SHOP_COUNT or k > 200 for k in o), '%d shops are opened by scripts of the fields; never: %s' % (len(o), ', '.join(str(i) for i in range(SHOP_COUNT) if i not in o)))
    t = {n: m.texts(n) for n in TEXTS}; say(all(not re.search(r'\{[0-9A-F]{2}\}', x) for n in t for _p, x in t[n]), '%d texts in %d places: %s' % (sum(map(len, t.values())), len(t), ', '.join('%s %d' % (n, len(x)) for n, x in t.items())))
    say(all(len(m.portrait(i)[2]) == 4 * 48 * 48 for i in range(13)) and len(m.window) == 3 and len(m.window[2]) == 1302, '13 portraits; window parts, letters and six tables of 217 widths'); return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--shops', action='store_true'); ap.add_argument('--texts', nargs='?', const=''); ap.add_argument('--out'); ap.add_argument('--write', nargs=2); a = ap.parse_args(); g = W.Game(a.disc); m = Menus(g)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.shops:
        kinds, o = m.shop_kinds(), m.openers()
        for i in range(SHOP_COUNT): k, x = m.shop(i); print('%2d %-16s %s\n     %s' % (i, kinds[k], ', '.join('%s (%s)' % e if e[1] else e[0] for e in o.get(i, {}).items()) or 'nobody', '; '.join('%s %d' % (m.name(*e).strip(), m.price(*e)) for e in x)))
    if a.texts is not None:
        for n in TEXTS:
            if n.startswith(a.texts): print('== ' + n); print('\n'.join('%5X  %s' % e for e in m.texts(n)))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        for i in range(13): W.png(os.path.join(a.out, 'portrait_%02d.png' % i), *m.portrait(i))
        for n, part in (('window', 0), ('letters', 1)):
            c, w, h, d = m.picture(m.window[part])
            for i, x in enumerate(c): W.png(os.path.join(a.out, '%s_%02d.png' % (n, i)), w, h, m.rgba(x, d))
    if a.write: W.png(a.write[1], *m.write([ord(x) - 32 for x in a.write[0]]))


if __name__ == '__main__': main()
