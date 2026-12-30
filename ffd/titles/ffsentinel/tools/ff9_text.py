#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation (USA): the letters, the commands inside a text, and the lists of texts.

  python3 -B tools/ff9_text.py DISC [DISC ...] --check           every text of folder 2 and of the battles is read to its end
  python3 -B tools/ff9_text.py DISC --texts FILE [--from N] [--many N]     the texts of file FILE of folder 2
  python3 -B tools/ff9_text.py DISC --programs                   the texts inside the main program, the menus and the small games
  python3 -B tools/ff9_text.py DISC --codes                      how often each letter and command occurs

Commands begin with F9h; how many bytes follow comes from the main program (8004C8C4 draws, 8004D2C0 goes on letter by letter, 8004E248 reads what stands before the first letter).
Evidence: docs/games/ff9-psx-text.md.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X

LETTERS = {**{i: chr(48 + i) for i in range(10)}, 0x0F: ' ', **{0x10 + i: chr(65 + i) for i in range(26)}, **{0x30 + i: chr(97 + i) for i in range(26)}}
#: the signs, read off the font (kind 0Dh and picture 0 of file 1/10010) | HIGH for those the texts use; A7, A8, 87, 8E are used by none and named by their look
SIGNS = dict(zip(range(0x0A, 0x0F), '+-=*%')); SIGNS.update(zip(range(0x2A, 0x30), '(!?\u201c:.')); SIGNS.update(zip(range(0x4A, 0x50), '),/\u00b7~&'))
SIGNS.update(zip(range(0x50, 0x7E), '\u00c1\u00c0\u00c2\u00c4\u00c9\u00c8\u00ca\u00cb\u00cd\u00cc\u00ce\u00cf\u00d3\u00d2\u00d4\u00d6\u00da\u00d9\u00db\u00dc\u00e1\u00e0\u00e2\u00e4\u00e9\u00e8\u00ea\u00eb\u00ed\u00ec\u00ee\u00ef\u00f3\u00f2\u00f4\u00f6\u00fa\u00f9\u00fb\u00fc\u00c7\u00d1\u00e7\u00f1\u0152\u00df'))
SIGNS.update(zip(range(0x7E, 0x94), '\u2019\u201d_][\u2234\u2235\u266a\u2192\u2261\u00d7\u25c6\u00a7<>\u2190\u21d2\u2191\u25b3\u25a1\u221e\u2665'))
SIGNS.update(zip(range(0xA1, 0xB2), '\u00ab\u00bb\u2193\u2014\u00b0\u2605\u2642\u2640\u263a\u201e\u201a\u2018#\u203b;\u00a1\u00bf'))
LETTERS.update(SIGNS)
WIDE = range(0xFA, 0xFE)                                                                            # the next byte belongs to the same sign
CHARACTERS = 'Zidane', 'Vivi', 'Dagger', 'Steiner', 'Freya', 'Quina', 'Eiko', 'Amarant'
ARGUMENTS = {0x00: 1, 0x01: 1, 0x02: 1, 0x03: 3, 0x06: 2, 0x07: 2, 0x0E: 1, 0x0F: 1, 0x40: 1, 0x41: 1, 0x43: 1, 0x44: 1, 0x49: 1, 0x4A: 1, 0x4B: 1, 0x4F: 2, 0x5F: 6, 0x70: 1}
BUTTONS = {0x30: 'triangle', 0x31: 'circle', 0x32: 'cross', 0x33: 'square'}
COLOURS = {0x20: 'plain', 0x21: 'colour 1', 0x22: 'colour 2', 0x23: 'pink', 0x24: 'blue', 0x25: 'yellow', 0x26: 'red', 0x27: 'green', 0x28: 'dark', 0x29: 'colour 9'}
LAYOUT = {0x02, 0x03, 0x04, 0x07, 0x08, 0x0B, 0x0C, 0x0D, 0x0F, 0x42, 0x43, 0x44, 0x45, 0x46, 0x48, 0x49, 0x4A, 0x4B, 0x4F, *range(0x50, 0x5D), 0x5F}      # where and how a window stands, how fast it is written


def width_list(b, p):
    """The place behind a list of 0Dh: 16 bits (FFFFh ends it), each followed by codes up to FFh that are measured for it."""
    while True:
        v, = struct.unpack_from('<H', b, p); p += 2
        if v == 0xFFFF: return p
        p = b.index(0xFF, p) + 1


def codes(b, p, end=None):
    """The codes of a text from p on: (place, code, what follows). It ends with FFh, or with the command that closes the window."""
    end = len(b) if end is None else end
    while p < end:
        c = b[p]; at = p; p += 1
        if c == 0xF9:
            k = b[p]; p += 1
            if k == 0x0D: q = width_list(b, p)
            elif k == 0x48: q = b.index(0xFF, p + 2) + 1
            else: q = p + ARGUMENTS.get(k, 0)
            yield at, 0xF900 | k, bytes(b[p:q]); p = q
            if k in (1, 9): return                                                                 # the window closes by itself, or when a button is pressed
        elif c == 0xF8 and b[p] == 0xFF: yield at, c, b''                                             # one text (in three files) ends with a space that lacks its number
        elif c == 0xF8 or c in WIDE: yield at, c << 8 | b[p] if c in WIDE else c, bytes(b[p:p + 1]); p += 1
        else:
            yield at, c, b''
            if c == 0xFF: return


def words(b, p=0, end=None, plain=False):
    """A text in letters. A name that the game fills in stands in square brackets, a command in braces (F9h left off); `plain` leaves out colours and what places a window."""
    out = []
    for _at, c, more in codes(b, p, end):
        k = c & 255
        if c == 0xFF: break
        if c in LETTERS: out.append(LETTERS[c])
        elif c == 0xF7: out.append('\n')
        elif c == 0xFE: out.append('{page}')
        elif c == 0xF8: out.append('' if plain else '{space %d}' % more[0] if more else '')
        elif c >> 8 != 0xF9: out.append('{%X}' % c)
        elif 0x10 <= k < 0x18: out.append('[%s]' % CHARACTERS[k - 0x10])
        elif 0x18 <= k < 0x1C: out.append('[character %d of the party]' % (k - 0x17))
        elif k == 0x0E: out.append('[item %d]' % more[0])
        elif k == 0x40: out.append('[number %d]' % more[0])
        elif k == 0x06: out.append('[word %d of list %d]' % (more[1], more[0]) if len(more) > 1 else '[word]')
        elif 0x80 <= k < 0x88: out.append('[title %d]' % (k - 0x80))
        elif plain and (k in LAYOUT or 0x20 <= k < 0x2A or k in (0x00, 0x01, 0x09, 0x0A, 0x41, 0x71)): out.append('  ' if k == 0x71 else '')
        elif k in COLOURS: out.append('{%s}' % COLOURS[k])
        else: out.append('{%02X%s}' % (k, ' ' + more.hex(' ').upper() if more else ''))
    return ''.join(out)


class Texts:
    """A list of texts (kind 06): how many (16 bits), zero, then eight bytes for each: its place counted from byte 4, the width (12 bits), the place where the letters begin, the number of lines.
    In a battle (`short`) four bytes: place, then width and in the highest four bits the lines (8004E248 asks which it is)."""
    def __init__(self, b, short=False):
        self.b = b; self.short = short; self.count, self.zero = struct.unpack_from('<2H', b); self.size = 4 if short else 8
        self.rows = [(lambda p, w: (p, w & 0xFFF, p, w >> 12))(*struct.unpack_from('<2H', b, 4 + 4 * i)) for i in range(self.count)] if short else [struct.unpack_from('<4H', b, 4 + 8 * i) for i in range(self.count)]

    def ends(self, i): return self.rows[i + 1][0] + 4 if i + 1 < self.count else len(self.b)

    def __getitem__(self, i): return words(self.b, self.rows[i][0] + 4, self.ends(i))
    def plain(self, i): return words(self.b, self.rows[i][0] + 4, self.ends(i), True)
    def __len__(self): return self.count

    def choices(self, i):
        """The words of a text that is a list for others (`[word 0 of list 0]`): F9h 04h, how many, their places counted from there."""
        p = self.rows[i][0] + 4
        if self.b[p:p + 2] != b'\xF9\x04': raise ValueError('text %d is no list of words' % i)
        many = self.b[p + 2]; at = [p + 3 + v for v in struct.unpack_from('<%dH' % many, self.b, p + 3)]; return [words(self.b, a, e, True).strip() for a, e in zip(at, at[1:] + [self.ends(i)])]

    def problems(self):
        """Texts that do not stand one behind the other, or whose commands do not end where the next one begins."""
        out = []
        if self.zero: out.append('the second number is %d' % self.zero)
        if self.count and self.rows[0][0] != self.size * self.count: out.append('the first text begins at %d, not behind the list' % self.rows[0][0])
        for i in range(self.count):
            p, q = self.rows[i][0] + 4, self.ends(i); got = list(codes(self.b, p, q)) if q > p else []
            if q < p: out.append('text %d ends before it begins' % i); continue
            end = got[-1][0] + 1 + (got[-1][1] >> 8 in (0xF9, 0xFA, 0xFB, 0xFC, 0xFD)) + len(got[-1][2]) if got else p
            if end > q: out.append('the last command of text %d reaches into the next' % i)
            elif q - end > (7 if i + 1 == self.count else 2): out.append('text %d: %d bytes behind its end' % (i, q - end))
            here = self.rows[i][2] + 4                                                              # (in the short form the place itself)
            if not p <= here <= q: out.append('text %d: its letters begin outside it' % i)
        return out


PROGRAMS = {                                                                                             # lists of texts inside programs (the short form): file of folder 0 (None: the main program): (where it is loaded, what it is, places of its lists)
    None: (0x80010000, 'main program', (0x80010DC4, 0x800110A0, 0x8006FD60)), 10: (0x800A7000, 'fields', (0x800A717C, 0x800A7860)), 11: (0x800A7000, 'battle', (0x800A83AC, 0x800F6CB4, 0x800F6FB8, 0x800F71E4)), 12: (0x800A7000, 'world', (0x800A8678,)),
    13: (0x800A7000, 'game of cards', (0x800B3668,)), 21: (0x800A7000, 'blackjack', (0x800A70EC,)), 50: (0x801EDF00, 'chocographs', (0x801EDF84,)), 51: (0x801EDF00, 'abilities and equipment', (0x801EDF04, 0x801EE648)), 52: (0x801EDF00, 'settings', (0x801EDF38,)),
    54: (0x801EDF00, 'cards', (0x801EDF18,)), 55: (0x801EDF00, 'items', (0x801EDF04,)), 56: (0x801EDF00, 'status', (0x801EE2A0,)), 57: (0x801EDF00, 'saving', (0x801EDF1C,)), 58: (0x801EDF00, 'naming', (0x801EDF18,)), 59: (0x801EDF00, 'party', (0x801EDF04,)),
    60: (0x801EDF00, 'shop', (0x801F3C9C, 0x801F3E98, 0x801F3F08, 0x801F3F88)), 101: (0x801EDF00, 'spoils', (0x801EDF04,))}


def in_programs(disc):
    """The lists of texts inside programs: (file of folder 0 or None, what the program is, `Texts`)."""
    for n, (base, what, places) in PROGRAMS.items():
        b = disc.program() if n is None else disc.read(0, n)
        for a in places: yield n, what, Texts(b[a - base:], True)


def cards(disc): return [t.plain(i) for t in (Texts(disc.program()[0x8006FD60 - 0x80010000:], True),) for i in range(100)]


def lists_of(disc):
    """Every list of texts of a disc: (folder, file, bytes): the fields' in folder 2, the battles' in their own files."""
    for folder in (2, 5):
        for f in disc.folders[folder]:
            for b in disc.archive(folder, f).of(6).values(): yield folder, f, b


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc', nargs='+'); a.add_argument('--check', action='store_true'); a.add_argument('--codes', action='store_true')
    a.add_argument('--texts', type=int); a.add_argument('--programs', action='store_true'); a.add_argument('--from', dest='first', type=int, default=0); a.add_argument('--many', type=int, default=30); a = a.parse_args(); discs = [X.Disc(p) for p in a.disc]
    if a.texts is not None:
        for n, b in discs[0].archive(2, a.texts).of(6).items():
            t = Texts(b); print('list %d: %d texts' % (n, len(t)))
            for i in range(a.first, min(t.count, a.first + a.many)): print(i, t.rows[i][1:], repr(t[i]))
        return
    if a.programs:
        for n, what, t in in_programs(discs[0]):
            print('%s, %s: %d texts' % ('main' if n is None else '0/%d' % n, what, len(t)))
            for i in range(len(t)): print('  %3d %r' % (i, words(t.b, t.rows[i][0] + 4, None, True)))
        return
    seen = set(); c = collections.Counter(); where = {}; n = 0; bad = []; lasts = collections.Counter()
    for d in discs:
        for folder, f, b in lists_of(d):
            if (folder, f) in seen: continue
            seen.add((folder, f)); t = Texts(b, folder == 5); n += len(t); bad += ['%d/%d: %s' % (folder, f, x) for x in t.problems()]
            for i in range(len(t)):
                k = None
                for _at, k, _more in codes(b, t.rows[i][0] + 4, t.ends(i)): c[k] += 1; where.setdefault(k, (folder, f, i))
                lasts['%X' % k if k is not None else 'empty'] += 1
    if a.codes:
        for k, m in sorted(c.items()): print('%5X %7d %s' % (k, m, LETTERS.get(k, 'first in %d/%d, %d' % where[k])))
    if a.check: print('\n'.join(bad[:30] + ['%s: %d lists with %d texts, %d signs; last code %s' % ('BAD' if bad else 'ok', len(seen), n, sum(c.values()), dict(lasts.most_common()))])); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
