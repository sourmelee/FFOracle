#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the files of a disc.

  python3 -B tools/ff9_psx.py DISC --check               every sector of FF9.IMG belongs to one file, every archive is read to its end
  python3 -B tools/ff9_psx.py DISC --list [FOLDER]       the folders, or the files of one
  python3 -B tools/ff9_psx.py DISC --show FOLDER/FILE    what an archive or a field holds
  python3 -B tools/ff9_psx.py DISC FOLDER/FILE[/KIND/NUMBER...] --out FILE

FF9.IMG begins with a head: `FF9 `, a number (6), how many folders, the sector of the first list; then 16 bytes for each folder: its form (2 numbers and first sectors, 3 slots, 4 the end),
how many files, the sector of its list, its first sector. A list of form 2 has for each file its number, a second number and its first sector (8 bytes), and ends with FFFF FFFF and the sector
behind the last file; one of form 3 has 16 bits for each slot, in sectors from the folder's first (FFFFh: not on this disc). Sectors count from the start of FF9.IMG.
An archive begins with DBh, how many groups and two zeros; four bytes for each group: its place, 24 bits from that very word on, and the kind. A group begins with its kind, how many things, two
zeros; their numbers (16 bits each, filled up to four bytes); one place for each and one more for the end, 32 bits each, again from the word itself on.
Evidence: docs/games/ff9-psx.md.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chd as C

FIELDS = 13                                                                                          # the folder of form 3
SECTOR = 2048


class Archive:
    """An archive: `groups` is [(kind, {number: bytes})] in the order of the file, `end` the byte behind the last thing.
    Every place of a thing counts from where it is written; the last number, the end of the group, counts from the first of them (but in one file)."""
    def __init__(self, b, at=0):
        self.b = b; self.at = at; self.groups = []; self.places = []
        if b[at] != 0xDB or b[at + 2] or b[at + 3]: raise ValueError('no archive at %X' % at)
        self.end = at + 4 + 4 * b[at + 1]; found = []
        for g in range(b[at + 1]):
            word = at + 4 + 4 * g; v, = struct.unpack_from('<I', b, word); here = word + (v & 0xFFFFFF); kind, many, zero = struct.unpack_from('<BBH', b, here)
            if kind != v >> 24 or zero: raise ValueError('the group at %X is of kind %02X, its place says %02X' % (here, kind, v >> 24))
            table = here + 4 + (2 * many + 3 & ~3); found.append((here, table, kind, struct.unpack_from('<%dH' % many, b, here + 4), struct.unpack_from('<%dI' % (many + 1), b, table)))
        order = sorted(found); own = any(t + 4 * len(n) + w[-1] == q[0] for (_h, t, _k, n, w), q in zip(order, order[1:]))      # one file (1/1) counts its last number like the others
        for here, table, kind, numbers, words in found:
            many = len(numbers); ends = [table + 4 * i + w for i, w in enumerate(words)]; ends[-1] -= 0 if own else 4 * many
            if ends != sorted(ends) or ends[-1] > len(b) or ends[0] < table + 4 * many + 4: raise ValueError('the places of the group at %X do not follow one another' % here)
            self.groups.append((kind, dict(zip(numbers, (b[p:q] for p, q in zip(ends, ends[1:])))))); self.places.append((here, ends[0], ends[-1], numbers)); self.end = max(self.end, ends[-1])

    def of(self, kind):
        """The things of a kind, {number: bytes}."""
        out = {}
        for k, things in self.groups:
            if k == kind: out.update(things)
        return out


NEEDS = 0x14
Need = collections.namedtuple('Need', 'number kind sector sectors with_number with_kind')                 # a file that may be wanted next, by the group's kind it is of, and the one that belongs to it


def needs(archive):
    """The files an archive says it may want (kind 14h): where each stands on this disc (no such sector: on another disc), and which second file goes with it (a field's texts, a battle's ground, a song's waves)."""
    out = []
    for t in archive.of(NEEDS).values(): zero, many = struct.unpack_from('<HH', t); out += [Need(*struct.unpack_from('<HHIIHH', t, 4 + 16 * i)) for i in range(many)]
    return out


class Disc:
    """One disc: `folders[n]` is {number of a file: (first sector in FF9.IMG, sectors, second number)}."""
    def __init__(self, path):
        self.cd = C.Chd(str(path)); self.listing = C.iso(self.cd)[1]; image = next(f for f in self.listing if f[0] == 'FF9.IMG'); self.start, self.sectors = image[1], image[2] // SECTOR
        self.program_at = next(f for f in self.listing if f[0].startswith('SLUS')); self.number = {'SLUS_012.51': 1, 'SLUS_012.95': 2, 'SLUS_012.96': 3, 'SLUS_012.97': 4}.get(self.program_at[0], 0)
        head = self.raw(0, 1); mark, self.head_number, many, self.lists = struct.unpack_from('<4s3I', head)
        if mark != b'FF9 ': raise ValueError('FF9.IMG begins with %r' % mark)
        self.folders = []; self.forms = []
        for d in range(many):
            form, n, at, first = struct.unpack_from('<4I', head, 16 + 16 * d); self.forms.append((form, n, at, first)); out = {}
            if form == 2:
                t = self.raw(at, (8 * n + 8 + SECTOR - 1) // SECTOR); e = [struct.unpack_from('<2HI', t, 8 * i) for i in range(n + 1)]
                if e[-1][:2] != (0xFFFF, 0xFFFF): raise ValueError('the list of folder %d has no end' % d)
                for (number, second, p), (_n, _s, q) in zip(e, e[1:]): out[number] = p, q - p, second
            elif form == 3:
                t = self.raw(at, (2 * n + 2 + SECTOR - 1) // SECTOR); e = [(i, v) for i, v in enumerate(struct.unpack_from('<%dH' % (n + 1), t)) if v != 0xFFFF]
                for (i, p), (_i, q) in zip(e, e[1:]): out[i] = first + p, q - p, 0
            self.folders.append(out)

    def raw(self, sector, many): return self.cd.read(self.start + sector, many * SECTOR)

    def read(self, folder, number):
        at, many, _second = self.folders[folder][number]; return self.raw(at, many)

    def archive(self, folder, number): return Archive(self.read(folder, number))

    def program(self):
        """The main program as it is loaded at 80010000."""
        return self.cd.read(self.program_at[1], self.program_at[2])[SECTOR:]

    def at(self, sector):
        """(folder, number) of the file that begins at a sector of FF9.IMG."""
        if not hasattr(self, '_at'): self._at = {files[n][0]: (f, n) for f, files in enumerate(self.folders) for n in files}
        return self._at.get(sector)

    def texts_of_fields(self):
        """{field: number of its list of texts in folder 2}, from what all files of the disc say they may want."""
        out = {}
        for folder in (1, 3, 4, 5):
            for n in self.folders[folder]:
                b = self.read(folder, n)
                if b[:1] == b'\xDB': out.update({q.number: q.with_number for q in needs(Archive(b)) if q.kind == 5 and self.at(q.sector) == (4, q.number) and q.with_kind == 6})
        return out

    def cover(self):
        """Sectors of FF9.IMG that no file, list or head holds: [(first, how many)], and sectors that two files hold."""
        owner = {0: 'head'}; twice = 0
        for d, (form, n, at, first) in enumerate(self.forms):
            size = {2: 8 * n + 8, 3: 2 * n + 2}.get(form, 0)
            for s in range(at, at + (size + SECTOR - 1) // SECTOR): twice += s in owner; owner[s] = 'list %d' % d
            for number, (p, many, _s) in self.folders[d].items():
                for s in range(p, p + many): twice += s in owner; owner[s] = d, number
        holes = []
        for s in range(self.sectors):
            if s not in owner:
                if holes and sum(holes[-1]) == s: holes[-1] = holes[-1][0], holes[-1][1] + 1
                else: holes.append((s, 1))
        return holes, twice


GROUP = 0x1B                                                                                         # the kind of an archive inside an archive


class Slow:
    """A file of a disc of which only the sectors that are asked for are read. `things(kinds)`: every thing of some kinds, those of the archives inside it included: [(kind, number, first byte, end)]."""
    def __init__(self, disc, folder, number):
        self.disc = disc.disc_of(folder, number) if hasattr(disc, 'disc_of') else disc; self.first, self.sectors, _second = self.disc.folders[folder][number]; self.kept = {}

    def get(self, at, n):
        first, last = at // SECTOR, min(self.sectors, (at + n - 1) // SECTOR + 1)
        for k in range(first, last):
            if k not in self.kept: self.kept[k] = self.disc.raw(self.first + k, 1)
        return b''.join(self.kept[k] for k in range(first, last))[at % SECTOR:at % SECTOR + n]

    def things(self, kinds, at=0):
        head = self.get(at, 4)
        if head[:1] != b'\xDB' or head[2:] != b'\0\0': return
        for word in range(at + 4, at + 4 + 4 * head[1], 4):
            v, = struct.unpack('<I', self.get(word, 4)); k = v >> 24; here = word + (v & 0xFFFFFF)
            if k not in kinds and k != GROUP: continue
            n = self.get(here, 2)[1]; table = here + 4 + (2 * n + 3 & ~3); numbers = struct.unpack('<%dH' % n, self.get(here + 4, 2 * n)); places = struct.unpack('<%dI' % (n + 1), self.get(table, 4 * n + 4)); p = [table + 4 * i + v for i, v in enumerate(places)]; p[-1] -= 4 * n
            for i in range(n):
                if k in kinds: yield k, numbers[i], p[i], p[i + 1]
                if k == GROUP: yield from self.things(kinds, p[i])


def seek(disc, folder, number, kind, many=2048):
    """The first `many` bytes of the first thing of a kind in a file, without reading the whole file; None where there is none."""
    f = Slow(disc, folder, number); return next((f.get(p, many) for _k, _n, p, _q in f.things((kind,))), None)


class Game:
    """One to four discs as one: a file stands for all discs that have it, read from the first of them; `on[folder][number]` tells which. What asks for places on a disc (`at`, `needs`) still needs a `Disc`."""
    def __init__(self, paths):
        self.discs = {d.number or i + 1: d for i, d in enumerate(p if isinstance(p, Disc) else Disc(p) for p in paths)}; self.on = [{} for _ in range(14)]
        for k, d in sorted(self.discs.items()):
            for f, files in enumerate(d.folders):
                for n in files: self.on[f].setdefault(n, []).append(k)
        self.folders = [{n: self.discs[w[0]].folders[f][n] for n, w in sorted(files.items())} for f, files in enumerate(self.on)]; self.number = min(self.discs)
    def disc_of(self, folder, number): return self.discs[self.on[folder][number][0]]
    def read(self, folder, number): return self.disc_of(folder, number).read(folder, number)
    def archive(self, folder, number): return Archive(self.read(folder, number))
    def program(self): return self.discs[self.number].program()
    def texts_of_fields(self): return {n: t for _k, d in sorted(self.discs.items(), reverse=True) for n, t in d.texts_of_fields().items()}


class Field:
    """A file of folder 13: a head of one sector, then blocks. `blocks`: [(kind, number, bytes)]."""
    def __init__(self, b):
        self.b = b; one, many = struct.unpack_from('<IH', b); at = 6; sector = 1; self.blocks = []
        if one != 1: raise ValueError('a field that begins with %d' % one)
        self.rest = b[at:at + 64]


def nested(b):
    """An archive within a thing, or None."""
    try: return Archive(b) if len(b) > 8 and b[0] == 0xDB and not b[2] and not b[3] else None
    except (ValueError, struct.error, IndexError): return None


def kinds(archive, path=()):
    """Every group of an archive and of those inside: (path of kinds, number, bytes)."""
    for kind, things in archive.groups:
        for number, b in things.items():
            yield path + (kind,), number, b
            inside = nested(b)
            if inside: yield from kinds(inside, path + (kind,))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('path', nargs='?'); a.add_argument('--check', action='store_true')
    a.add_argument('--list', nargs='?', const=-1, type=int); a.add_argument('--show'); a.add_argument('--out'); a = a.parse_args(); d = Disc(a.disc)
    if a.check:
        holes, twice = d.cover(); print('disc %d: %d files in %d folders; %d sectors of %d without a file%s; %d in two files' % (d.number, sum(map(len, d.folders)), len(d.folders), sum(n for _s, n in holes), d.sectors, ' %s' % holes[:6] if holes else '', twice))
        for n, files in enumerate(d.folders):
            c = collections.Counter(); bad = 0; left = collections.Counter(); example = {}
            for number in files:
                b = d.read(n, number)
                if not b or b[0] != 0xDB: c['no archive'] += 1; continue
                try: x = Archive(b)
                except ValueError as e: bad += 1; print('  BAD %d/%d: %s' % (n, number, e)); continue
                rest = b[x.end:]; left['zeros' if not any(rest) else 'not zero'] += 1; left['a sector or more'] += len(rest) >= SECTOR
                for path, _k, t in kinds(x): c['/'.join('%02X' % k for k in path)] += 1
            print('folder %2d: %4d files %s; behind them %s' % (n, len(files), dict(sorted(c.items())), {k: v for k, v in left.items() if v}))
        return
    if a.list is not None:
        for n, files in enumerate(d.folders):
            if a.list in (-1, n): print('folder %d: form %d, %d files, %d sectors' % (n, d.forms[n][0], len(files), sum(f[1] for f in files.values())))
            if a.list == n:
                for number, (p, many, second) in files.items(): print('  %5d %5d at %6d, %4d sectors  %s' % (number, second, p, many, d.raw(p, 1)[:16].hex(' ', 4) if many else ''))
        return
    if a.show:
        n, number = map(int, a.show.split('/')); x = d.archive(n, number)
        for path, k, b in kinds(x): print('%s%02X  %5d  %7d bytes  %s' % ('    ' * (len(path) - 1), path[-1], k, len(b), b[:24].hex(' ', 4)))
        return
    if a.path and a.out:
        p = a.path.split('/'); b = d.read(int(p[0]), int(p[1]))
        for kind, number in zip(p[2::2], p[3::2]): b = Archive(b).of(int(kind, 16))[int(number)]
        open(a.out, 'wb').write(b); print(len(b), 'bytes')


if __name__ == '__main__': main()
