#!/usr/bin/env python3
"""Shows of spells, summons, limits, enemy attacks and items of Final Fantasy VII for PlayStation: which file belongs to what, and its pictures.

  python3 -B tools/ff7_shows.py DISC --check
  python3 -B tools/ff7_shows.py DISC --list                        # every file of MAGIC/ (disc 3: and SNOVA/) and who uses it
  python3 -B tools/ff7_shows.py DISC --out DIR                     # the pictures in the files as PNG

A show is a program of its own (loads at 801B0000) with its bodies and pictures inside; 800D1110 in BATTLE.X chooses it. Evidence: docs/games/ff7-psx-shows.md. DIR must stay outside Git.
"""
import argparse, collections, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_field as W
import ff7_psx as F
import psx_3d as D
from ff7_psx import u16, u32

FILES, FILE_COUNT, MORE, MORE_COUNT = 0x800EEBB8, 318, 0x800E8C90, 29
LAST, LAST_COUNT = 'SNOVA/', 16                              # behind both lists: the show of the last battle (one program, 16 files), which only disc 3 has; the lists are the same on all three
#: kind of an order -> (list of numbers, how many); the number in it is the "show" of an attack, an item, or the weapon's number
LISTS = {'items': (0x800EF5B0, 70), 'magic': (0x800EF63C, 54), 'enemy skills': (0x800EF6A8, 24), 'summons': (0x800EF6D8, 18), 'enemies': (0x800EF6FC, 158), 'limits': (0x800EF838, 80), 'weapons': (0x800EF8D8, 128)}


class Shows:
    def __init__(self, g):
        self.g = g; self.base, self.b, _c = g.program('BATTLE/BATTLE.X')

    def _names(self, at, count):
        """Files of a list of (sector, length), by the sectors of the disc."""
        def make():
            files = self.g.files; where = {l: n for n, (l, _s) in files.at.items()} if hasattr(files, 'at') else {int(a): n.strip() for a, n in (x.split(None, 1) for x in files.read('PLACES.TXT').decode().splitlines())}
            return where
        w = self.g.kept('sectors', make); return [w.get(u32(self.b, at - self.base + 8 * i)) for i in range(count)]

    def _last(self, at, count): return [n for n in self._names(at, count) if n and n.startswith(LAST)]      # on discs 1 and 2 these places of the disc hold parts of films

    @property
    def files(self): return self._names(FILES, FILE_COUNT) + self._last(FILES + 8 * FILE_COUNT, 1)

    @property
    def more(self): return self._names(MORE, MORE_COUNT) + self._last(MORE + 8 * MORE_COUNT, LAST_COUNT)

    def missing(self, kind, show):
        """Whether an order's show is the one of the last battle and this is not disc 3."""
        at, n = LISTS[kind]; return 0 <= show < n and struct.unpack_from('<h', self.b, at - self.base + 2 * show)[0] == FILE_COUNT and len(self.files) == FILE_COUNT

    def list(self, kind):
        at, n = LISTS[kind]; f = self.files; return [f[x] if 0 <= x < len(f) else None for x in struct.unpack_from('<%dh' % n, self.b, at - self.base)]

    def users(self):
        """{file: [(kind, number, name)]}"""
        def make():
            g = self.g; out = collections.defaultdict(list)
            def put(kind, show, what, number, name):
                l = self.list(kind)
                if show < len(l) and l[show]: out[l[show]].append((what, number, name.strip()))
            for i in range(128):
                kind = 'magic' if i < 56 else 'summons' if i < 72 else 'enemy skills' if i < 96 else 'limits'; put(kind, g.fields('attacks', i)['show'], kind, i, g.attack_name(i))
            for i in range(72): put('limits', g.limit(i)['show'], 'limits', 128 + i, g.attack_name(128 + i))
            for i, n in enumerate(g.names('items')):
                if n.strip(): put('items', g.fields('items', i)['show'], 'items', i, n)
            for i, n in enumerate(g.names('weapons')): put('weapons', i, 'weapons', i, n)
            seen = set()
            for s in range(256):
                for n, (name, r) in g.attacks_of(s).items():
                    if n > 127 and (n, name) not in seen: seen.add((n, name)); put('enemies', r['show'], 'enemies', n, name)
            return dict(out)
        return self.g.kept('show users', make)

    def pictures(self, name):
        """[(place, colours [[...]], dots a row, rows, dots)] of the pictures (.TIM) in a file."""
        b = self.g.read(name); b = F.lzs(b) if name.endswith('.LZS') else b; out = []; p = 0
        while p + 20 < len(b):
            if u32(b, p) == 16 and u32(b, p + 4) in (8, 9):
                q = p + 8; n, x, y, w, h = struct.unpack_from('<I4H', b, q)
                if n == 12 + 2 * w * h and x < 1024 and y < 512 and q + n + 12 < len(b):
                    c = struct.unpack_from('<%dH' % (w * h), b, q + 12); q += n; n, x, y, w2, h2 = struct.unpack_from('<I4H', b, q)
                    if n >= 12 and w2 and h2 and q + 12 + 2 * w2 * h2 <= len(b) and x < 1024 and y < 512:
                        d = b[q + 12:q + 12 + 2 * w2 * h2]; wide = u32(b, p + 4) & 1; size = 256 if wide else 16
                        if not wide: d = bytes(v >> s & 15 for v in d for s in (0, 4))
                        out.append((p, [c[i:i + size] for i in range(0, len(c) - size + 1, size)], w2 * (2 if wide else 4), h2, d)); p = q + 12 + 2 * w2 * h2; continue
            p += 4
        return out


def rgba(colours, dots): return b''.join(bytes((*D.rgb(colours[v]), 255 if colours[v] else 0)) for v in dots)


def check(g):
    s = Shows(g); ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    f, m = s.files, s.more; have = {n for n in g.sizes if n.startswith(('MAGIC/', LAST))}; aux = {n for n in m if n}; third = g.disc == 3
    say(len(f) == FILE_COUNT + third and len(m) == MORE_COUNT + LAST_COUNT * third and None not in f and None not in m and set(f) | aux == have,
        '%d shows in the list, %d different files; %d more files that a show reads; together all %d of MAGIC/%s' % (len(f), len(set(f)), len(aux), len(have), ' and SNOVA/' if third else ''))
    u = s.users(); never = [n[6:] for n in sorted(set(f)) if n not in u]; say(True, '%d files belong to an attack, an item or a weapon; not found for: %s' % (len(u), ' '.join(never)))
    n = sum(len(s.pictures(x)) for x in sorted(have)); say(n > 250, '%d pictures' % n); return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--list', action='store_true'); ap.add_argument('--out'); a = ap.parse_args(); g = W.Game(a.disc); s = Shows(g)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.list:
        u = s.users()
        for i, n in enumerate(s.files): print('%3d %-14s %s' % (i, n[6:], '; '.join('%s %d %s' % x for x in u.get(n, [])) or '-'))
        print('read by shows: ' + ' '.join(n[6:] for n in s.more))
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        for n in sorted(x for x in g.sizes if x.startswith(('MAGIC/', LAST))):
            for p, c, w, h, d in s.pictures(n): W.png(os.path.join(a.out, '%s_%05X.png' % (n[6:].replace('.', '_'), p)), w, h, rgba(c[0], d))


if __name__ == '__main__': main()
