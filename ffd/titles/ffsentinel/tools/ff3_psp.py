#!/usr/bin/env python3
"""Final Fantasy III for PSP (USA, PSN): the disc read under the names of the DS cartridge, so that its readers work on it.

  python3 tools/ff3_psp.py DISC.chd --check [--ds GAME.nds]    every archive, text, table, script, figure file and ground to its last byte; with the
                                                               cartridge also what is the same and what is not
  python3 tools/ff3_psp.py DISC.chd --files                    folders with how many files and bytes
  python3 tools/ff3_psp.py DISC.chd --texts [E|F|S]            the nine lists of messages and how long they are
  python3 tools/ff3_psp.py DISC.chd --text NUMBER              one message in the three languages
  python3 tools/ff3_psp.py DISC.chd --script MAP [--number N]  a map's scripts as text, as ff3_nds_maps.py writes them
  python3 tools/ff3_psp.py DISC.chd --ds GAME.nds --changed [MAP]   the maps whose scripts differ, by instruction; with a name, line by line

Forms (HIGH, --check):
  .mgz: 'SIZE', u32 bytes when unpacked, a zlib stream. .chain, .chaindata, .pak: the archive of the cartridge (u32 count, 12 zero bytes, places and sizes).
  messages: FILES_E, _F and _S/RESOUCE/msd_resource.chain.mgz, nine 'MSDA' lists as on the cartridge, but the texts are UTF-16, each ended by u16 0,
    and those of all maps stand in one list.
  tables: FILES/BBD, item_parameter.pak, and parts 1 to 4 of battle_resource.chain.mgz.
  worlds: MAP/FIELD/F0n/MODEL/f0n_00 to _03.chain hold 64 squares each; square column * 16 + row: an archive of a model (GMO) and its ground, or one byte
    FFh for a square of open sea.
The program (EBOOT.BIN) is encrypted and is not opened; BOOT.BIN holds zeros only. Read-only on its input.
"""
import argparse
import collections
import difflib
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chd
import ff3_nds as F
import ff3_nds_maps as M

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff3_psp.json')
ROOT = 'PSP_GAME/USRDIR/'
LANGUAGES = {'E': 'English', 'F': 'French', 'S': 'Spanish'}
KEPT = ('MAP/', 'EFFECT/', 'OBJ/', 'MODEL/', 'SOUND/', '2D/', 'ENDING/', 'FONT/', 'MODULE/', 'MOVIE/', 'GALLERY/', 'FAT/')


def mgz(d):
    if d[:4] != b'SIZE': raise ValueError('not packed with SIZE')
    z = zlib.decompressobj()
    out = z.decompress(d[8:])
    if len(out) != struct.unpack_from('<I', d, 4)[0] or not z.eof or any(z.unused_data): raise ValueError('packed file with another size')
    return out


def messages(d):
    """[(number, first byte, second byte, text)] of a list; raises unless header, list and texts tile it. A text that no record names has the number None."""
    if d[:4] != b'MSDA': raise ValueError('not MSDA')
    version, n, zero = struct.unpack_from('<III', d, 4)
    if version != 0x10000 or zero: raise ValueError('other header')
    out, p = [], 16 + 12 * n
    for i in range(n):
        number, a, b, mark, at = struct.unpack_from('<IBBHI', d, 16 + 12 * i)
        if mark != 0xCCCC or at < p or (at - p) % 2: raise ValueError('record %d' % i)
        if any(d[p:at]): out.append((None, 0, 0, d[p:at].decode('utf-16le').strip('\0')))
        e = at
        while d[e:e + 2] != b'\0\0':
            if e >= len(d): raise ValueError('a text without an end')
            e += 2
        out.append((number, a, b, d[at:e].decode('utf-16le')))
        p = e + 2
    if any(d[p:]): raise ValueError('bytes behind the last text')
    return out


class Disc:
    """The files of the disc: `ids` {name: place}, `file(name)` as they stand, `get(name)` unpacked. Names are those of the cartridge where it has the file:
    maps, effects and what lies below KEPT with their folder, tables, shops, areas, faces and the like by their own name alone."""
    code = 'ULUS10566'

    def __init__(self, path):
        with open(DATA, encoding='utf-8') as f: self.data = json.load(f)
        self.chd = chd.Chd(path)
        self.disc = {n: (lba, size) for n, lba, size in chd.iso(self.chd)[1]}
        self.ids, self._parts = {}, {}
        for n in self.disc:
            if not n.startswith(ROOT): continue
            folder, name = n[len(ROOT):].split('/', 1)
            if folder == 'FILES': self.ids[self._called(name)] = n
        for i, part in enumerate(self.data['battle_resource']):
            if part: self.ids[part] = ('battle_resource.chain.mgz', i)
        for i, part in self.data['common_resource'].items(): self.ids[part] = ('common_resource.chain.mgz', int(i))

    @staticmethod
    def _called(name):
        if name.startswith('MAP/FIELD/PARAMETER/'): return 'MAP/FIELD/F%s/%s' % (name[-6:-4] if name.endswith('.pak') else name[-9:-7], name.rpartition('/')[2])
        return name if name.startswith(KEPT) else name.rpartition('/')[2]

    def whole(self, name):
        """A file of the disc by its full name."""
        lba, size = self.disc[name]
        return self.chd.read(lba, size)

    def file(self, name):
        place = self.ids[name]
        if isinstance(place, tuple): return self.part(*place)
        return self.whole(place)

    def part(self, name, i):
        if name not in self._parts: self._parts[name] = F.archive(self.get(name))
        return self._parts[name][i]

    def get(self, name):
        d = self.file(name)
        return mgz(d) if name.endswith('.mgz') else d

    def listed(self):
        """The makers' own list, FAT/project.fat: {name: (first sector, bytes, bytes when unpacked)}."""
        d = self.whole(ROOT + 'FILES/FAT/project.fat')
        mark, count, used, out = d[:8], *struct.unpack_from('<2I', d, 8), {}
        if mark != b'UMD_FAT\0' or any(d[16 + used:]): raise ValueError('not the list of files')
        rows = [struct.unpack_from('<4I', d, 16 + 16 * i) for i in range(count)]

        def walk(i, path):
            name, sector, a, b = rows[i]
            full = path + d[16 + name:d.index(b'\0', 16 + name)].decode('ascii')
            if sector: out[full] = sector, a, b
            else:                                           # a folder: u16 its first row, u16 how many
                for k in range(a >> 16): walk((a & 0xFFFF) + k, full + '/' if i else 'PSP_GAME/')
        walk(0, '')
        return out

    def spoken(self, language, name):
        """A file of a language: spoken('E', 'RESOUCE/msd_resource.chain.mgz'), unpacked."""
        d = self.whole('%sFILES_%s/%s' % (ROOT, language, name))
        return mgz(d) if name.endswith('.mgz') else d


class Game(F.Game):
    """The tables of the cartridge's schema on the disc's files, and the texts of a language."""

    def __init__(self, path, language='E'):
        self.rom = path if isinstance(path, Disc) else Disc(path)
        with open(F.SCHEMA, encoding='utf-8') as f: self.schema = json.load(f)
        self.language, self._texts, self._lists = language, None, {}
        self._parts = {}
        for part in self.schema['archives']['monster.chaindata']: self._parts[part] = self.rom.file(part + '.bbd')
        for name in ('player.chaindata', 'item_parameter.pak'): self._parts.update(zip(self.schema['archives'][name], F.archive(self.rom.file(name))))

    def lists(self, language=None):
        """{name of the list: [(number, a, b, text)]}"""
        language = language or self.language
        if language not in self._lists:
            parts = F.archive(self.rom.spoken(language, 'RESOUCE/msd_resource.chain.mgz'))
            self._lists[language] = {n: messages(d) for n, d in zip(self.rom.data['messages'], parts)}
            if len(parts) != len(self.rom.data['messages']): raise ValueError('%d lists of messages' % len(parts))
        return self._lists[language]

    def message_files(self):
        return []                                           # none by the name of a map: all in one list

    def texts(self, language=None):
        """number -> text of all lists; where two lists share a number the first has it (the same words, --check)."""
        if language or self._texts is None:
            out = {}
            for rows in self.lists(language).values():
                for number, _a, _b, text in rows:
                    if number is not None: out.setdefault(number, text)
            if language: return out
            self._texts = out
        return self._texts


class Maps(M.Maps):
    def __init__(self, game):
        super().__init__(game if isinstance(game, Game) else Game(game))
        for k, v in self.rom.data['instructions'].items():
            o = dict(zip(('name', 'reads', 'words', 'sure', 'routine', 'note'), v))
            o['words'] = o['words'].split()
            self.ops[int(k)] = o; self.by_name[o['name']] = int(k)
        self._squares = {}

    def text(self, name, number):
        """A message as a script names it: from the list of the maps, else from the others (MEDIUM: the cartridge asks the map's own file first)."""
        if not hasattr(self, '_said'): self._said = {n: t for n, _a, _b, t in reversed(self.game.lists()['maps']) if n is not None}
        return self._said.get(number, self.game.texts().get(number))

    def figures(self, name):
        """As on the cartridge; the shops have scripts here but no file of figures."""
        return super().figures(name) if self.files[name].replace('/SCRIPT/', '/HICH/').replace('.script', '.hich') in self.rom.ids else []

    def squares(self, world):
        """{column * 16 + row: (model, ground)} of a world."""
        if world not in self._squares:
            out = {}
            for q in range(4):
                parts = F.archive(self.rom.file('MAP/FIELD/F%02d/MODEL/f%02d_%02d.chain' % (world, world, q)))
                if len(parts) != 64: raise ValueError('%d squares' % len(parts))
                for i, d in enumerate(parts):
                    if len(d) == 1:
                        if d != b'\xff': raise ValueError('a square of one byte %02X' % d[0])
                        continue
                    model, ground = F.archive(d)
                    out[64 * q + i] = model, ground
            self._squares[world] = out
        return self._squares[world]

    def ground(self, name):
        if self.square(name):
            found = self.squares(int(name[1:3])).get(int(name[4:6], 16))
            return M.Ground(found[1]) if found else None
        path = '%s/COLLISION/%s_col.mcl' % (M.FOLDERS.get(name[0]), name)
        return M.Ground(self.rom.get(path)) if path in self.rom.ids else None


# ---------------------------------------------------------------- the two editions

def steps(maps, name):
    """A map's instructions with jumps left open, so that two editions can be laid side by side."""
    return [(maps.ops[op]['name'], *('>' if i in M.JUMPS.get(op, ()) else v for i, v in enumerate(w))) for _p, op, w in maps.script(name).code]


def changed(ds, psp, name):
    """[(what, before, [instructions of the cartridge], [of the disc])] of a map."""
    a, b = steps(ds, name), steps(psp, name)
    return [] if a == b else [(tag, i, a[i:j], b[k:m]) for tag, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != 'equal']


def check(game, ds=None):
    lines = []
    ok = lambda what, yes, note='': lines.append((what, bool(yes), note))
    rom, maps = game.rom, Maps(game)

    def tiles(names, read):
        for n in names:
            try: read(n)
            except (ValueError, struct.error, KeyError, UnicodeDecodeError, zlib.error) as e: return '%s: %s' % (n, e)
        return None
    packed = [n for n in rom.disc if n.endswith('.mgz')]
    why = tiles(packed, lambda n: mgz(rom.whole(n)))
    ok('%d packed files give the size they name, nothing is left' % len(packed), why is None and len(packed) == 88, why or '')
    odd = []
    archives = [n for n in rom.disc if n.endswith(('.chain', '.chaindata', '.pak', '.chain.mgz'))]
    why = tiles(archives, lambda n: F.archive(mgz(rom.whole(n)) if n.endswith('.mgz') else rom.whole(n), odd))
    ok('%d archives tile: list, parts in order, only zero bytes behind the last' % len(archives), why is None and len(archives) == 658, why or '')
    ok('between two parts lie zero bytes only, but for four bytes behind part 0 of %d map archives and fifteen in %d of the worlds\'' % tuple(sum(len(x) == n for _i, x in odd) for n in (4, 15)),
       [(i, len(x)) for i, x in odd].count((0, 4)) == 147 and [(i, len(x)) for i, x in odd].count((0, 15)) == len(odd) - 147 == 9)
    listed = rom.listed()
    ok('the makers\' list names %d files, each where it lies, with its size and, for the packed ones, the size it unpacks to' % len(listed),
       all(rom.disc.get(n) == v[:2] for n, v in listed.items()) and all(v[2] == (struct.unpack_from('<I', rom.whole(n), 4)[0] if n.endswith('.mgz') else v[1]) for n, v in listed.items()))
    ok('BOOT.BIN holds zeros only and EBOOT.BIN is encrypted', not any(rom.whole('PSP_GAME/SYSDIR/BOOT.BIN')) and rom.whole('PSP_GAME/SYSDIR/EBOOT.BIN')[:4] == b'~PSP')
    try:
        lists = {k: game.lists(k) for k in LANGUAGES}
        ok('three languages of nine lists tile: %s messages' % ', '.join('%d' % sum(r[0] is not None for x in lists[k].values() for r in x) for k in LANGUAGES), True)
        menu = collections.Counter(r[0] for r in lists['E']['menu'] if r[0] is not None)
        ok('the English list of the menus names %d of its %d numbers twice' % (sum(v == 2 for v in menu.values()), len(menu)), max(menu.values()) == 2)
        clash = {(k, r[0]) for k in LANGUAGES for x in lists[k].values() for r in x if r[0] is not None and game.texts(k)[r[0]] != r[3]}
        ok('%d numbers have more than one text in a language (two lists, or that one list twice)' % len(clash), len(clash) == 56)
        e, f, s = (set(game.texts(k)) for k in 'EFS')
        ok('the languages have the same numbers but for %d' % len((e | f | s) - (e & f & s)), len((e | f | s) - (e & f & s)) < 80)
    except (ValueError, UnicodeDecodeError) as e:
        ok('texts (%s)' % e, False)
    why = tiles(game.schema['tables'], game.table)
    ok('%d tables of the cartridge\'s schema read to their last byte' % len(game.schema['tables']), why is None, why or '')
    names = maps.names()
    why = tiles(names + ['global'], maps.script)
    ok('%d scripts and the shared ones read to their last byte with %d instructions of the disc\'s own' % (len(names), len(rom.data['instructions'])), why is None and len(names) == 354, why or '')
    if why: return lines
    whole = names + ['global']
    ok('every jump, label and stage of a script lands on an instruction',
       all(w[i] in maps.script(n).places for n in whole for _p, op, w in maps.script(n).code for i in M.JUMPS.get(op, ()))
       and all(p in maps.script(n).places for n in whole for p in maps.script(n).labels.values())
       and all(at == -1 or at in maps.script(n).places for n in names for x in maps.script(n).entries for at in x[1:]))
    calls = [(n, w[M.CALLS[op]], w[M.CALLS[op] + 1] & 0xFFFFFFFF) for n in whole for _p, op, w in maps.script(n).code if op in M.CALLS]
    lost = [(n, k, '%08X' % h) for n, k, h in calls if h not in maps.script('global' if k == 2 else n).labels]
    ok('every call finds its label', not lost, '%d calls %s' % (len(calls), lost[:4] or ''))
    said = [(n, w[1] if op == 100 else w[0]) for n in whole for _p, op, w in maps.script(n).code if op in (100, 221)]
    quiet = sorted({(n, m) for n, m in said if maps.text(n, m) is None})
    ok('the scripts name %d messages; %d uses name one that is not there' % (len(set(m for _n, m in said)), len(quiet)), len(quiet) == 1154)
    why = tiles(names, maps.figures)
    ok('%d files of figures read to their last byte; shops and three maps have none' % sum(bool(maps.figures(n)) for n in names), why is None, why or '')
    loose = [n for n in names if n[0] in 'dt' and maps.parameters(n)]
    ok('parameters of %d maps and of four worlds' % len(loose), all(len(maps.worlds(w)) == maps.world(w)[0] * maps.world(w)[1] for w in range(1, 5)))
    grounds = [n for n in rom.ids if n.endswith('.mcl')]
    why = tiles(grounds, lambda n: M.Ground(rom.file(n)))
    ok('%d grounds of maps tile' % len(grounds), why is None and len(grounds) == 329, why or '')
    squares = [(w, i) for w in range(1, 5) for i in maps.squares(w)]
    why = tiles(squares, lambda x: M.Ground(maps.squares(x[0])[x[1]][1]))
    ok('%d squares of the worlds have a model and a ground that tiles; the others one byte' % len(squares), why is None and all(maps.squares(w)[i][0][:12] == b'OMG.00.1PSP\0' for w, i in squares), why or '')
    if ds is None: return lines
    # beside the cartridge
    old = M.Maps(ds)
    same = [t for t in game.schema['tables'] if old.game.raw(t) == game.raw(t)]
    rows = {t: [i for i, (a, b) in enumerate(zip(old.game.rows(t), game.rows(t))) if a != b] for t in game.schema['tables'] if t not in same}
    ok('%d of %d tables are the cartridge\'s byte for byte; in the others %s' % (len(same), len(game.schema['tables']), ', '.join('%d row%s of %s' % (len(v), 's' * (len(v) > 1), k) for k, v in rows.items())),
       rows == {'monster_offset': [204, 217], 'set_player_normal_attack': [22]})
    shops = [n for n in rom.ids if n.endswith(('.shp', '.rmg', '.area')) or n == 'locate_of_smith.dat']
    ok('%d files of shops, rare battles, parchment maps and the smith are the same' % len(shops), all(old.rom.file(n) == rom.file(n) for n in shops))
    both = [n for n in names if n in old.files]
    equal = [n for n in both if old.script(n).code == maps.script(n).code]
    ok('%d of %d scripts are the same instruction for instruction' % (len(equal), len(both)), len(equal) == 214 and len(both) == 354)
    lost = [old.text(n, m) for n, m in quiet]
    ok('of the %d messages that are missing the cartridge has %d in Japanese and %d that are only dots' % (len(lost), sum(F.japanese(t) for t in lost), sum('…' in t and not F.japanese(t) for t in lost)),
       all(F.japanese(t) or '…' in t for t in lost))
    ok('the marks of the story, the smith and the places on the parchment maps are the same', old.stages() == maps.stages() and old.smith() == maps.smith() and
       {k: v[1:] for k, v in old.spots().items()} == {k: v[1:] for k, v in maps.spots().items()})
    asks = lambda m: collections.Counter((n, m.ops[op]['name'], *w[:2]) for n in both for p, op, w in m.script(n).code if op in M.SETS | M.CLEARS | M.ASKS and p in m.reached(n))
    a, b = asks(old), asks(maps)
    ok('no question about a flag and no setting of one is gone; %d are new, %d of them of bank 10' % (sum((b - a).values()), sum(v for k, v in (b - a).items() if k[2] == 10)), not a - b)
    battles = lambda m: collections.Counter((m.ops[op]['name'], *w) for n in both for _p, op, w in m.script(n).code if m.ops[op]['name'] in ('battle', 'give', 'chest'))
    a, b = battles(old), battles(maps)
    ok('the boxes, gifts and battles of the scripts are the same but for %d' % sum(((a - b) + (b - a)).values()), sum(((a - b) + (b - a)).values()) < 12, str(list((a - b).items())[:4] + list((b - a).items())[:4]))
    parameters = [n for n in both if n[0] in 'dt' and old.parameters(n)]
    other = [n for n in parameters if old.parameters(n) != maps.parameters(n)]
    ok('parameters of %d maps are the same but for %s' % (len(parameters), ', '.join(other)), len(other) <= 3)
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc')
    ap.add_argument('--ds', help='the DS cartridge, to compare')
    for name in ('check', 'files'): ap.add_argument('--' + name, action='store_true')
    ap.add_argument('--texts', nargs='?', const='E', choices=sorted(LANGUAGES))
    ap.add_argument('--text', type=int)
    ap.add_argument('--script')
    ap.add_argument('--number', type=int)
    ap.add_argument('--changed', nargs='?', const='')
    a = ap.parse_args()
    game = Game(a.disc)
    if a.files:
        count, size = collections.Counter(), collections.Counter()
        for n, (_lba, s) in game.rom.disc.items(): count[n.rpartition('/')[0]] += 1; size[n.rpartition('/')[0]] += s
        for n in sorted(count): print('%5d %11d  %s' % (count[n], size[n], n or '.'))
    if a.texts:
        for n, rows in game.lists(a.texts).items(): print('%-10s %5d messages, %d texts that no record names' % (n, sum(r[0] is not None for r in rows), sum(r[0] is None for r in rows)))
    if a.text is not None:
        for k, name in LANGUAGES.items(): print('%s: %s' % (name, game.texts(k).get(a.text)))
    if a.script: print('\n'.join(Maps(game).listing(a.script, a.number)))
    if a.changed is not None:
        if not a.ds: ap.error('--changed needs --ds')
        old, new = M.Maps(a.ds), Maps(game)
        for name in ([a.changed] if a.changed else [n for n in new.names() if n in old.files]):
            found = changed(old, new, name)
            if not found: continue
            if a.changed:
                for tag, at, x, y in found:
                    print('%s at %d' % (tag, at)); [print('  - ' + ' '.join(map(str, s))) for s in x]; [print('  + ' + ' '.join(map(str, s))) for s in y]
            else:
                gone, more = collections.Counter(s[0] for f in found for s in f[2]), collections.Counter(s[0] for f in found for s in f[3])
                print('%-14s -%d +%d  %s' % (name, sum(gone.values()), sum(more.values()), ', '.join('%s %+d' % (k, more[k] - gone[k]) if more[k] != gone[k] else '%s changed' % k for k in sorted(gone | more))))
    if a.check:
        lines = check(game, a.ds)
        for what, yes, note in lines: print('%s %s%s' % ('ok ' if yes else 'BAD', what, ' (%s)' % note if note else ''))
        sys.exit(0 if all(y for _w, y, _n in lines) else 1)


if __name__ == '__main__':
    main()
