#!/usr/bin/env python3
"""Final Fantasy VIII for PlayStation (USA): the files inside the one big image of a disc.

The discs hold a program and `FF8DISCn.IMG`, which has no names inside. Files are found through eight lists of
(sector, bytes), sectors counted from the start of the disc: one in the first sector of the image, and the others
in `root/1` and the programs of field, world and battle. This tool gives every file the name of its list and its number there.

  python3 tools/ff8_psx.py DISC.chd --check            every sector of the image belongs to a file of a list
  python3 tools/ff8_psx.py DISC.chd --list [PREFIX]    names, sectors, sizes, first bytes
  python3 tools/ff8_psx.py DISC.chd --out FOLDER [PREFIX]   files as they are, packed ones unpacked beside them (.x)

Lists read at (file of the root list, place in it once unpacked): screens (change of discs, the names of the opening,
the title; each packed, with x, y, width, height before 16-bit dots) 1, 0x10B8; places 2, 0x286A0, 0x28900; world 26, 0x2CCA4;
battle 25, 0x499B4 (this one is not packed). How many fields a disc has is told by the list itself:
files that follow one another to the end of the list. Behind it, on each disc elsewhere, stand the films (disc 1: 0x2AD14), one
file more (empty on discs 1 and 2) and the sets of waves, the only such run of more than forty files. Read-only on its input.
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chd as C

ROOT = 133
#: name: (file of the root list or None for the first sector, is it packed, place, how many)
LISTS = {
    'root': (None, False, 0, ROOT),
    'screen': (1, True, 0x10B8, 36),
    'module': (2, True, 0x286A0, 76),
    'field': (2, True, 0x28900, None),
    'film': (2, True, None, None),
    'ending': (2, True, None, 1),
    'tones': (2, True, None, 88),
    'world': (26, True, 0x2CCA4, 12),
    'battle': (25, False, 0x499B4, 1118),
}


def lzs(b, p=0, size=None):
    """LZSS as in Final Fantasy VII: length of the packed bytes, then groups of eight; a window of 4096 that begins at FEE.
    Where the length points behind the bytes given, the last group ends there (`Disc.unpacked` gives the whole stream)."""
    if size is None: size = struct.unpack_from('<I', b, p)[0]; p += 4
    end, out = min(p + size, len(b)), bytearray()
    while p < end:
        flags = b[p]; p += 1
        for k in range(8):
            if p >= end: break
            if flags >> k & 1: out.append(b[p]); p += 1; continue
            if p + 1 >= end: p = end; break
            lo, hi = b[p], b[p + 1]; p += 2
            at = len(out) - ((len(out) - 18 - (lo | (hi & 0xF0) << 4)) & 0xFFF or 4096)
            for i in range(at, at + (hi & 15) + 3): out.append(out[i] if i >= 0 else 0)
    return bytes(out)


#: letters of the game's texts | HIGH for letters, digits and the signs met in words that need them (% + - ! . , ( ) '), MEDIUM for the other signs
SIGNS = dict(zip(range(0x2B, 0x45), ['%', '/', ':', '!', '?', '...', '+', '-', '=', '*', '&', '\u300c', '\u300d', '(', ')', '\u00b7', '.', ',', '~', '\u201d', '\u201c', '\u2018', '#', '$', "'", '_']))
#: E8h to FFh stand for two letters each | HIGH: the table in root/0 at 962h, behind its two bounds E8h and FFh
PAIRS = ['in', 'e ', 'ne', 'to', 're', 'HP', 'l ', 'll', 'GF', 'nt', 'il', 'o ', 'ef', 'on', ' w', ' r', 'wi', 'fi', 'EC', 's ', 'ar', 'FE', ' S', 'ag']


def letters(b, words=()):
    """A text of the game up to its end (0). `words`: the list of root/131 for the code 0Eh (word number + 20h). Other codes come out as {XX} or {XX YY}:
    01 a new page (no byte follows), 02 a new line, 03 a name that the game fills in (03 40: the dog's), 06 a colour."""
    out, i = '', 0
    while i < len(b) and b[i]:
        c = b[i]; i += 1
        if c == 0x20: out += ' '
        elif 0x21 <= c <= 0x2A: out += chr(c + 15)
        elif 0x45 <= c <= 0x5E: out += chr(c - 4)
        elif 0x5F <= c <= 0x78: out += chr(c + 2)
        elif c in SIGNS: out += SIGNS[c]
        elif c >= 0xE8: out += PAIRS[c - 0xE8]
        elif c == 2: out += '\n'
        elif c == 1: out += '{page}'
        elif c == 0x0E and i < len(b) and 0 <= b[i] - 0x20 < len(words): out += words[b[i] - 0x20]; i += 1
        elif c < 0x20 and i < len(b): out += '{%02X %02X}' % (c, b[i]); i += 1
        else: out += '{%02X}' % c
    return out


class Disc:
    """The files of one disc: `files` maps a name ('field/12') to (sector, bytes)."""

    def __init__(self, path):
        self.cd = C.Chd(path); listing = C.iso(self.cd)[1]
        self.image = next(f for f in listing if f[0].startswith('FF8DISC')); self.program_at = next(f for f in listing if f[0].startswith('SLUS'))
        self.number = int(self.image[0][7]); self.start, self.end = self.image[1], self.image[1] + self.image[2] // 2048
        self.files, self._kept, self.places = {}, {}, {}          # `places`: where in its file each list stands on this disc
        for name, (source, packed, place, count) in LISTS.items():
            b = self.cd.read(self.start, 2048) if source is None else self.unpacked('root/%d' % source) if packed else self.read('root/%d' % source)
            if name == 'field': count = self._run(b, place); behind = place + 8 * count
            elif name == 'film':
                sets = next(q for q in range(behind, len(b) - 616, 4) if self._run(b, q) > 40); place = next(q for q in range(behind, sets, 4) if (n := self._run(b, q)) > 4 and q + 8 * n == sets - 8); count = (sets - 8 - place) // 8
            elif name == 'ending': place = sets - 8
            elif name == 'tones': place = sets
            self.places[name] = place, count
            for i in range(count): self.files['%s/%d' % (name, i)] = struct.unpack_from('<2I', b, place + 8 * i)

    def _run(self, b, place):
        """How many files of a list follow one another from `place` on: each begins in the sector behind the last of the one before."""
        n = 0; at = None
        while place + 8 * n + 8 <= len(b):
            sector, size = struct.unpack_from('<2I', b, place + 8 * n)
            if not size or not self.start <= sector < self.end or at not in (None, sector): break
            at = sector + (size + 2047) // 2048; n += 1
        return n

    def read(self, name):
        return self.cd.read(*self.files[name])

    def begin(self, name, n):
        """The first n bytes of a file."""
        at, size = self.files[name]; return self.cd.read(at, min(size, n))

    @property
    def words(self):
        """The list of words and places that texts name by number (root/131): a count, places, texts."""
        if 'words' not in self._kept:
            b = self.read('root/131'); n = struct.unpack_from('<H', b)[0]; self._words = [letters(b[p:]) for p in struct.unpack_from('<%dH' % n, b, 2)]; self._kept['words'] = True
        return self._words

    def program(self):
        """The main program as it is loaded at 80010000."""
        return self.cd.read(self.program_at[1], self.program_at[2])[2048:]

    def packed(self, name):
        """Whether a file names its own length first (up to a group more, or a few bytes left to fill the word)."""
        at, size = self.files[name]
        return size > 8 and -8 <= struct.unpack('<I', self.cd.read(at, 4))[0] + 4 - size <= 17

    def unpacked(self, name):
        if name not in self._kept:
            at, size = self.files[name]                         # three packed files state up to 7 bytes more than their list entry: the stream goes on in the same sector
            self._kept[name] = lzs(self.cd.read(at, max(size, min(struct.unpack('<I', self.cd.read(at, 4))[0] + 4, (size + 2047) // 2048 * 2048))))
            while len(self._kept) > 8: self._kept.pop(next(iter(self._kept)))
        return self._kept[name]

    def cover(self):
        """[(sector, sectors)] of the image that no list names, and the sector behind the last file."""
        at, holes = self.start + 1, []
        for a, size in sorted({v for v in self.files.values() if v[1]}):
            if a > at: holes.append((at, a - at))
            at = max(at, a + (size + 2047) // 2048)
        return holes, at


class Game(Disc):
    """The discs at hand as one game: everything but the fields is the same on all four (`compare`), so it is read from the first of them. Fields keep their place on that disc; those that only later
    discs have follow behind, by their numbers. `numbers`: the number the scripts use -> the field here; `on`: the number -> the discs it stands on."""

    def __init__(self, paths):
        discs = sorted((Disc(p) for p in ([paths] if isinstance(paths, (str, os.PathLike)) else paths)), key=lambda d: d.number); first = discs[0]
        self.__dict__.update(first.__dict__); self.discs = {d.number: d for d in discs}; self.files = dict(first.files); self._from = {}; self.on = {}
        import ff8_field
        self.numbers = dict(ff8_field.numbers(first)); count = len([k for k in self.files if k.startswith('field/')]) // 3
        for d in self.discs.values():
            for number, i in sorted(ff8_field.numbers(d).items()):
                self.on.setdefault(number, []).append(d.number)
                if number in self.numbers: continue
                for k in range(3): here, there = 'field/%d' % (3 * count + k), 'field/%d' % (3 * i + k); self.files[here] = d.files[there]; self._from[here] = d, there
                self.numbers[number] = count; count += 1

    def read(self, name): d, there = self._from.get(name, (None, name)); return d.read(there) if d else super().read(name)
    def begin(self, name, n): d, there = self._from.get(name, (None, name)); return d.begin(there, n) if d else super().begin(name, n)
    def packed(self, name): d, there = self._from.get(name, (None, name)); return d.packed(there) if d else super().packed(name)
    def unpacked(self, name): d, there = self._from.get(name, (None, name)); return d.unpacked(there) if d else super().unpacked(name)


def compare(one, two, lists=('root', 'screen', 'module', 'world', 'tones', 'battle')):
    """What differs between two discs in the files both have: {name: (bytes of difference in the length, bytes that differ, the first, the last)}, unpacked."""
    out = {}
    for name in one.files:
        if name.split('/')[0] not in lists or name not in two.files: continue
        a, b = one.read(name), two.read(name)
        if a == b: continue
        if one.packed(name): a, b = one.unpacked(name), two.unpacked(name)
        where = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]; out[name] = len(b) - len(a), len(where), where[0] if where else None, where[-1] if where else None
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('disc'); a.add_argument('prefix', nargs='?', default=''); a.add_argument('--check', action='store_true'); a.add_argument('--list', action='store_true'); a.add_argument('--out'); a.add_argument('--compare', metavar='DISC')
    a = a.parse_args(); d = Disc(a.disc)
    if a.compare:
        for k, v in compare(d, Disc(a.compare)).items(): print('%-12s %+d bytes, %d differ%s' % (k, v[0], v[1], ' from %Xh to %Xh' % v[2:] if v[1] else ''))
        return
    if a.check:
        holes, end = d.cover(); print('disc %d: %d entries, %d files, %d packed; holes %s; last file ends at %d of %d' % (d.number, len(d.files), len({v for v in d.files.values() if v[1]}), sum(map(d.packed, d.files)), holes, end, d.end)); return bool([h for h in holes if h[1]])
    for name, (at, size) in d.files.items():
        if not name.startswith(a.prefix): continue
        if a.list: print('%-12s %7d %9d %s %s' % (name, at, size, 'packed' if d.packed(name) else '      ', d.cd.read(at, 16).hex() if size else ''))
        if a.out and size and size < 1 << 25:
            p = os.path.join(a.out, name); os.makedirs(os.path.dirname(p), exist_ok=True); b = d.read(name); open(p, 'wb').write(b)
            if d.packed(name): open(p + '.x', 'wb').write(lzs(b))
    return 0


if __name__ == '__main__':
    sys.exit(main())
