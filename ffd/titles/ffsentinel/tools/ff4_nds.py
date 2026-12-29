#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): packs, archives, texts and tables of the cartridge.

  python3 tools/ff4_nds.py GAME.nds --check                every pack, archive, text file and table read to its last byte, and the cross-checks
  python3 tools/ff4_nds.py GAME.nds --packs [PACK]         the 44 packs, how many files they hold; with a name, their files
  python3 tools/ff4_nds.py GAME.nds --texts [FILE.msd]     message files and how many messages; with a name, its messages
  python3 tools/ff4_nds.py GAME.nds --text NUMBER          one message in the three languages, wherever it stands
  python3 tools/ff4_nds.py GAME.nds --tables               tables, rows, bytes a row, evidence
  python3 tools/ff4_nds.py GAME.nds --table NAME [--row N] rows with the fields that are known; the other bytes as they are
  python3 tools/ff4_nds.py GAME.nds --monsters | --things | --parties | --shops | --learn      lists with names
  python3 tools/ff4_nds.py GAME.nds --leftovers            texts of the makers that no player sees

Forms (HIGH unless marked; the places in the programs are named in data/ff4_nds.json and docs/games/ff4-nds.md):
  program and overlays: packed from the back (nds.unpacked).
  pack (.dat, SSAM): 'SSAM', u32 count, count x (u32 place, u32 bytes, 32 letters of name, cut at 31), files; places count from the end of the list and
    lie on multiples of 512, less 8; the letters of the longest names are cut off.
  archive (.chain, .chaindata, .pak): as FF3 for DS (ff3_nds.archive). A table's zero bytes at the very end are cut off, so its last row can be short.
  messages (MSDA): the list of FF3 for DS, the texts in UTF-16 as on FF3's PSP disc (ff3_psp.messages).
Read-only on its input. Field names and their evidence: data/ff4_nds.json.
"""
import argparse
import collections
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds as F
import nds as N

SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_nds.json')
TYPES = dict(F.TYPES, s8='b')
LANGUAGES = {'N': 'English', 'F': 'French', 'S': 'Spanish'}
KINDS = {0: 'item', 2: 'bare hand', 3: 'dagger', 4: 'sword', 7: 'staff', 8: 'rod', 9: 'bow', 10: 'arrows', 12: 'claws', 13: 'hammer', 14: 'axe', 15: 'spear', 16: 'thrown',
         18: 'harp', 19: 'dark sword', 21: 'whip', 23: 'shield', 24: 'helmet', 25: 'body', 27: 'arms', 28: 'rare item', 29: 'holy sword', 30: 'katana'}


def pack(d):
    """{name: bytes} of a pack. The files follow each other with zero bytes between; each starts at a multiple of 512 counted from the front of the pack's
    data less 8. Raises unless list, files and zeros make up the whole."""
    if d[:4] != b'SSAM': raise ValueError('not SSAM')
    n, = struct.unpack_from('<I', d, 4); base = 8 + 40 * n
    out, p = {}, base
    for i in range(n):
        at, size = struct.unpack_from('<2I', d, 8 + 40 * i); name = d[16 + 40 * i:48 + 40 * i].split(b'\0')[0].decode('ascii')
        if base + at < p or base + at + size > len(d) or any(d[p:base + at]): raise ValueError('file %d of the pack' % i)
        if name in out: raise ValueError('%s twice in a pack' % name)
        out[name] = d[base + at:base + at + size]; p = base + at + size
    if any(d[p:]): raise ValueError('bytes behind the last file')
    return out


def messages(d):
    """[(number, first byte, second byte, text)]: as ff3_nds.messages, the texts in UTF-16, each ended by u16 0. A text that no record names has the
    number None; the bytes behind the last text, where there are any that are not zero, are a text of their own too."""
    if d[:4] != b'MSDA': raise ValueError('not MSDA')
    version, n, zero = struct.unpack_from('<III', d, 4)
    if version != 0x10000 or zero: raise ValueError('other header')
    out, p = [], 16 + 12 * n
    text = lambda a, b: d[a:b].decode('utf-16le', 'replace').strip('\0')
    for i in range(n):
        number, a, b, mark, at = struct.unpack_from('<IBBHI', d, 16 + 12 * i)
        if mark != 0xCCCC or at < p or (at - p) % 2: raise ValueError('record %d' % i)
        if any(d[p:at]): out.append((None, 0, 0, text(p, at)))
        e = at
        while d[e:e + 2] != b'\0\0':
            if e >= len(d): raise ValueError('a text without an end')
            e += 2
        out.append((number, a, b, d[at:e].decode('utf-16le'))); p = e + 2
    if any(d[p:]): out.append((None, 0, 0, text(p, p + (len(d) - p) // 2 * 2)))
    return out


def lists(d):
    """The lists of a file of the form BELD: mark, how many lists, how many rows each has, where each begins. They follow each other to the end of the file."""
    n, = struct.unpack_from('<i', d, 4); at = [*struct.unpack_from('<%di' % n, d, 8 + 4 * n), len(d)]
    if d[:4] != b'BELD' or at[0] != 8 + 8 * n or at != sorted(at): raise ValueError('not a file of lists')
    return [d[a:b] for a, b in zip(at, at[1:])]


class Rom(N.Rom):
    """The cartridge with the files of its packs beside its own, under PACK/NAME (CAST_SCRIPT/t01_00.script.lz, N/CAST_EVENT_MSD/...)."""

    def __init__(self, path):
        super().__init__(path)
        self.packs, self.inner = {}, {}
        for name in list(self.ids):
            if not name.endswith('.dat'): continue
            d = super().file(name)
            if d[:4] != b'SSAM': continue
            files = pack(d); self.packs[name[:-4]] = list(files); del self.ids[name]
            for k, v in files.items(): self.inner[name[:-4] + '/' + k] = v
        self.ids.update((name, name) for name in self.inner)                             # so that readers for any cartridge (nds_2d, nds_textures) find them

    def file(self, name):
        return self.inner[name] if name in self.inner else super().file(name)

    def get(self, name):
        """The file unpacked: by its first bytes, as a pack cuts the ends of long names."""
        d = self.file(name)
        cut = name in self.inner and len(name.rsplit('/', 1)[1]) >= 31
        return N.lz10(d)[0] if d[:1] == b'\x10' and (cut or re.search(r'\.(lz|l)?$', name)) else d

    def listed(self, folder=''):
        return sorted(n for n in self.ids if n.startswith(folder))


class Game:
    def __init__(self, path):
        self.rom = path if hasattr(path, 'inner') else Rom(path)
        with open(SCHEMA, encoding='utf-8') as f: self.schema = json.load(f)
        self._parts, self._texts = {}, {}
        for name, parts in self.schema['archives'].items():
            got = F.archive(self.rom.get(name))
            if len(got) != len(parts): raise ValueError('%s has %d parts' % (name, len(got)))
            self._parts.update(zip(parts, got))
        for name, parts in self.schema['lists'].items(): self._parts.update(zip(parts, lists(self.rom.get(name))))

    # texts
    def message_files(self, language='N'):
        return [n for n in self.rom.listed(language + '/') if '.msd' in n]

    def messages(self, name): return messages(self.rom.get(name))

    def texts(self, language='N'):
        """Messages of the lists babil_*.msd: number -> text; the maps' lists use numbers of their own."""
        if language not in self._texts:
            out = self._texts[language] = {}
            for name in self.message_files(language):
                if '/babil_' not in name: continue
                for number, _a, _b, text in self.messages(name):
                    if number is not None: out.setdefault(number, text)
        return self._texts[language]

    @staticmethod
    def plain(text):
        """A text without the private letters that stand for little pictures, and on one line."""
        return re.sub(r'\s+', ' ', re.sub('[\ue000-\uf8ff]', '', text)).replace('%percent%', '%').strip()

    # tables
    def raw(self, name):
        t = self.schema['tables'][name]
        return self.rom.get(t['file']) if 'file' in t else self._parts[name]

    def rows(self, name):
        t, d = self.schema['tables'][name], self.raw(name); whole = t['size'] * t['count']
        if not whole - t['size'] < len(d) <= whole: raise ValueError('%s: %d bytes, not %d x %d' % (name, len(d), t['count'], t['size']))
        d += bytes(whole - len(d))
        return [d[i:i + t['size']] for i in range(0, whole, t['size'])]

    def table(self, name):
        """Rows as dicts of the known fields, plus 'rest': the bytes no field names, as {place: hex}."""
        t = self.schema['tables'][name]
        fields = [(p, struct.Struct('<' + TYPES[k]), f) for p, k, f, *_ in t['fields']]
        words = t.get('text')
        used = bytearray(t['size'])
        for p, s, f in fields:
            if any(used[p:p + s.size]) or p + s.size > t['size']: raise ValueError('%s: field %s' % (name, f))
            used[p:p + s.size] = b'\1' * s.size
        if words: used[words[0]:words[1]] = b'\1' * (words[1] - words[0])
        free = [(m.start(), m.end()) for m in re.finditer(b'\0+', bytes(used))]
        out = []
        for r in self.rows(name):
            row = {f: s.unpack_from(r, p)[0] for p, s, f in fields}
            if words: row[words[2]] = r[words[0]:words[1]].split(b'\0')[0].decode('ascii')
            row['rest'] = {'%02X' % a: r[a:b].hex() for a, b in free}
            out.append(row)
        return out

    def names(self, language='N'):
        """Number of a thing or a spell -> its name."""
        tx, out = self.texts(language), {}
        for part in ('items', 'weapons', 'armour', 'rare_items'):
            for r in self.table(part): out.setdefault(r['number'], self.plain(tx.get(r['name_message'], '')))
        for r in self.table('ability'): out.setdefault(r['number'], self.plain(tx.get(r['name_message'], '')))
        return out

    def monster_names(self, language='N'):
        tx = self.texts(language)
        return {r['number']: self.plain(tx.get(r['name_message'], '')) for r in self.table('monster_parameter')}

    def conditions(self, low, high=0):
        tx, base = self.texts(), self.schema['condition_messages']
        return [self.schema['conditions'].get(str(k)) or tx.get(base + k) or 'condition %d' % k for k in range(64) if (low | high << 32) >> k & 1]

    def elements(self, bits): return [self.schema['elements'].get(str(1 << k), 'element %d' % k) for k in range(16) if bits >> k & 1]

    def kinds(self, bits): return [self.schema['kinds'].get(str(1 << k), 'kind %d' % k) for k in range(16) if bits >> k & 1]

    def parties(self):
        """[(number, [monster, ...], row)]"""
        return [(r['number'], [r['monster_%d' % k] for k in range(1, 7) if r['monster_%d' % k] >= 0], r) for r in self.table('monster_party_table')]

    def shops(self):
        return [(r['title'], [r['thing_%d' % k] for k in range(1, 17) if r['thing_%d' % k]]) for r in self.table('shop')]

    def theater(self):
        """Scene (e09_01) -> its title in the Event Theater."""
        if not hasattr(self, '_theater'):
            titles = {n: t for n, _a, _b, t in self.messages('N/babil_theater.msd')}
            self._theater = {'e%02d_%02d' % (r['event'], r['part']): self.plain(titles.get(r['title_message'], '')) for r in self.table('theater_data')}
        return self._theater

    def learn(self, who): return [(r['level'], r['ability']) for r in self.table('learn_%02d' % who)]

    # checks
    def check(self):
        out, rom = [], self.rom
        ok = lambda text, good: out.append((text, bool(good)))
        ok('cartridge is YF4E (USA)', rom.code == 'YF4E')
        ok('%d packs tile: list, files in order, only zero bytes between and behind; %d files in them' % (len(rom.packs), len(rom.inner)), len(rom.packs) == 44)
        good = bad = 0
        for n in rom.listed():
            if re.search(r'\.lz?$', n) or n.endswith('.'):
                d = rom.file(n)
                try:
                    if d[:1] == b'\x10':
                        x, end = N.lz10(d); good += not any(d[end:])
                    else: bad += 1
                except (ValueError, IndexError): bad += 1
        ok('%d packed files unpack to the size that they state, only zero bytes behind; %d named so are not packed' % (good, bad), good > 6000 and not bad)
        # texts
        files = [n for k in LANGUAGES for n in self.message_files(k)]; count, stray = collections.Counter(), 0
        try:
            for n in files:
                for number, a, b, text in self.messages(n):
                    if number is None: stray += 1
                    else: count[n[0]] += 1
            ok('%d message files tile: %s messages; %d texts that no record names' % (len(files), ', '.join('%d %s' % (count[k], v) for k, v in LANGUAGES.items()), stray), [count[k] for k in 'NFS'] == [15681, 15670, 15671])
        except (ValueError, UnicodeDecodeError) as e:
            ok('message files tile (%s)' % e, False)
        # tables
        for name, t in self.schema['tables'].items():
            try: self.table(name); good = True
            except (ValueError, KeyError, struct.error): good = False
            ok('table %s: %d rows of %d bytes' % (name, t['count'], t['size']), good)
        tx, things, mon = self.texts(), self.names(), self.table('monster_parameter')
        ok('monsters: numbers 0 to 244 in order; 244 have a name', [r['number'] for r in mon] == list(range(245)) and sum(1 for r in mon if self.plain(tx.get(r['name_message'], ''))) == 244)
        have = {n.split('/')[-1].split('.')[0] for n in rom.listed('OBJ/MONSTER/')}
        none = [r['number'] for r in mon if r['model'] < 0]
        ok('monsters: the model named has its file OBJ/MONSTER/m%%03d_00 (Octomammoth in two, m070a and m070b); %d rows have none' % len(none), none == [156, 166, 167, 188, 216, 218, 219, 220, 221, 222, 224] and all('m%03d_00' % r['model'] in have or 'm%03da' % r['model'] in have for r in mon if r['model'] >= 0))
        skins = {n.split('/')[-1].split('.')[0] for n in rom.listed('OBJ/MONSTER/') if '.ntxp' in n}
        ok('monsters: the texture that the model wears is there, for all but Octomammoth, whose two halves have their own', [r['number'] for r in mon if r['model'] >= 0 and 'm%03d_00%s' % (r['model'], '_%02d' % r['skin'] if r['skin'] else '') not in skins] == [r['number'] for r in mon if r['model'] == 70])
        ok('monsters: every thing dropped or stolen exists', all(r[k] == -1 or r[k] in things for r in mon for k in ('drop_1', 'drop_2', 'drop_3', 'drop_4', 'steal')))
        ok('monsters: a chance stands behind every thing and the gauge starts between two numbers in order', all(r['gauge_least'] <= r['gauge_most'] <= 8192 and (r['drop_%d' % k] < 0 or r['drop_%d_chance' % k]) for r in mon for k in (1, 2, 3, 4)))
        for part in ('items', 'weapons', 'armour', 'rare_items'):
            ok('%s: the name is message number, the description number + 10,000' % part, all(r['name_message'] == r['number'] and r['description_message'] == r['number'] + 10000 and r['name_message'] in tx for r in self.table(part) if r['number'] > 0))
        said = lambda word, r: re.search(r'(?<!Magic )' + word + r': (\d+)', re.sub('[\ue000-\uf8ff]', '', tx.get(r['description_message'], '')))
        wear = self.table('weapons') + self.table('armour')
        for field, word in (('attack', 'Attack'), ('defense', 'Defense'), ('magic_defense', 'Magic Defense')):
            w = [(self.names()[r['number']], r[field], int(said(word, r)[1])) for r in wear if said(word, r)]
            odd = ['%s has %d and says %d' % x for x in w if x[1] != x[2]]
            ok('things: %s equals the number that the description names in %d of %d%s' % (field, len(w) - len(odd), len(w), ''.join('; ' + x for x in odd)), len(odd) == {'attack': 1, 'defense': 1, 'magic_defense': 0}[field])   # the empty hand
        flat = lambda r: self.plain(tx.get(r['description_message'], ''))
        w = [(re.search(r'Element: (\w+)', flat(r))[1].lower(), self.elements(r['element'])) for r in self.table('weapons') if 'Element:' in flat(r)]
        ok('weapons: the element equals the one that the description names in %d of %d' % (sum([a] == b for a, b in w), len(w)), w and all([a] == b for a, b in w))
        primary = ['lightning', 'ice', 'fire']
        w = [(re.search(r'Halves: (\w+)', flat(r))[1].lower(), self.elements(r['halves'])) for r in self.table('armour') if 'Halves:' in flat(r)]
        ok('armour: the elements halved equal those that the description names in %d of %d' % (sum((primary if a == 'primary' else [a]) == b for a, b in w), len(w)), w and all((primary if a == 'primary' else [a]) == b for a, b in w))
        w = [(m[1], self.conditions(r['condition'], r['condition_high'])) for r in self.table('weapons') for m in [re.search(r'May inflict (\w+) status', flat(r))] if m]
        same = lambda a, b: [a] == [x.lower() for x in b] or a == 'stone' and b == ['turning to stone']
        ok('weapons: the condition equals the one that the description names in %d of %d (Stoneblade turns to stone slowly)' % (sum(same(a, b) for a, b in w), len(w)), w and all(same(a, b) for a, b in w))
        c = self.table('condition_parameter')
        ok('conditions: row n is number n; the first 25 clear themselves with whatever else they clear; being down clears all but four',
           all(r['number'] == i and (r['clears'] >> i & 1 or i > 24) for i, r in enumerate(c)) and self.conditions(~c[9]['clears'] & 0xFFFFFFFF, ~c[9]['clears_2'] & 0x7F) == ['Toad', 'Mini', 'Pig', 'Reverse'])
        spells = {r['number']: self.conditions(r['condition'], r['condition_high']) for r in self.table('magic_parameter')}
        named = [(n, things[n]) for n in spells if 4000 < n < 4800 and things[n] in {tx.get(self.schema['condition_messages'] + k) for k in range(39)}]
        ok('spells: %d have the name of a condition, and bring it alone' % len(named), len(named) == 19 and all(spells[n] == [x] for n, x in named))
        parties = self.parties()
        ok('parties: every monster exists; %d parties, numbers once each' % len(parties), all(x in {r['number'] for r in mon} for _n, xs, _r in parties for x in xs) and len({n for n, _x, _r in parties}) == 513)
        ok('shops: every thing exists', all(x in things for _t, xs in self.shops() for x in xs))
        ok('learning: every number is a spell or an ability, levels 1 to 99', all(a in things and 1 <= l <= 99 for k in range(15) for l, a in self.learn(k)))
        ok('experience: 99 rows that only grow', all(a['experience'] < b['experience'] for a, b in zip(self.table('exp'), self.table('exp')[1:])))
        ok('growth: the smaller number of HP is never above the larger', all(r['hp_least'] <= r['hp_most'] for k in range(15) for r in self.table('growth_%02d' % k)))
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--packs', nargs='?', const='')
    ap.add_argument('--texts', nargs='?', const='')
    ap.add_argument('--text', type=int)
    ap.add_argument('--tables', action='store_true')
    ap.add_argument('--table')
    ap.add_argument('--row', type=int)
    for k in ('monsters', 'things', 'parties', 'shops', 'learn', 'leftovers'): ap.add_argument('--' + k, action='store_true')
    a = ap.parse_args()
    g = Game(a.rom)
    if a.check:
        bad = 0
        for text, good in g.check(): print('ok  ' if good else 'FAIL', text); bad += not good
        sys.exit(1 if bad else 0)
    if a.packs is not None:
        if a.packs:
            for n in g.rom.packs[a.packs]: print('%8d  %s' % (len(g.rom.file(a.packs + '/' + n)), n))
        else:
            for n, files in sorted(g.rom.packs.items()): print('%-26s %5d files' % (n, len(files)))
    if a.texts is not None:
        if a.texts:
            for number, x, y, text in g.messages(a.texts): print(number, repr(text))
        else:
            for n in g.message_files(): print('%-44s %5d' % (n, sum(1 for m in g.messages(n) if m[0] is not None)))
    if a.text is not None:
        for k in LANGUAGES:
            for n in g.message_files(k):
                for number, x, y, text in g.messages(n):
                    if number == a.text: print(n, repr(text))
    if a.tables:
        for name, t in g.schema['tables'].items(): print('%-22s %4d x %3d  %s' % (name, t['count'], t['size'], t['evidence']))
    if a.table:
        tx = g.texts()
        for i, r in enumerate(g.table(a.table)):
            if a.row is None or i == a.row: print(i, g.plain(tx.get(r.get('name_message'), '')), {k: v for k, v in r.items() if k != 'rest'}, r['rest'])
    things = g.names() if a.things or a.monsters or a.shops or a.learn else None
    if a.monsters:
        names = g.monster_names()
        for r in g.table('monster_parameter'):
            print('%3d %-20s level %2d, HP %6d, attack %3d, defence %3d, gil %5d, experience %6d; %s; weak: %s; absorbs: %s; halves: %s; drops: %s' % (r['number'], names[r['number']], r['level'], r['hp'], r['attack'], r['defense'], r['gil'], r['experience'],
                  ', '.join(g.kinds(r['kind'])) or 'no kind', *[', '.join(g.elements(r[k])) or 'nothing' for k in ('weak', 'absorbs', 'halves')], ', '.join('%s %.1f%%' % (things[r['drop_%d' % k]], r['drop_%d_chance' % k] / 40.96) for k in (1, 2, 3, 4) if r['drop_%d' % k] >= 0) or 'nothing'))
    if a.things:
        tx = g.texts()
        for part in ('items', 'weapons', 'armour', 'rare_items'):
            for r in g.table(part): print('%-10s %5d %-20s %6s  %s' % (part, r['number'], things[r['number']], r.get('price', ''), g.plain(tx.get(r['description_message'], ''))))
    if a.parties:
        names = g.monster_names()
        for n, xs, _r in g.parties(): print(n, ', '.join(names[x] for x in xs))
    if a.shops:
        for title, xs in g.shops(): print('%-24s %s' % (title, ', '.join(things[x] for x in xs)))
    if a.learn:
        for k, who in enumerate(g.schema['characters']): print('%s: %s' % (who, ', '.join('%s %d' % (things[x] or x, l) for l, x in g.learn(k))))
    if a.leftovers:
        for n in g.message_files():
            for number, x, y, text in g.messages(n):
                if number is None or re.search('[\u3040-\u30ff]', text): print(n, number, repr(text[:120]))


if __name__ == '__main__':
    main()
