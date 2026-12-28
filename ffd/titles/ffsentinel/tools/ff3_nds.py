#!/usr/bin/env python3
"""Final Fantasy III for Nintendo DS (USA): archives, texts and tables of the cartridge.

  python3 tools/ff3_nds.py GAME.nds --check                every archive, text file and table read to its last byte, and the cross-checks
  python3 tools/ff3_nds.py GAME.nds --archives             the parts of the three archives and the loose files they equal
  python3 tools/ff3_nds.py GAME.nds --texts [FILE.msd]     message files and how many messages; with a name, its messages
  python3 tools/ff3_nds.py GAME.nds --text NUMBER          one message, wherever it stands
  python3 tools/ff3_nds.py GAME.nds --tables               tables, rows, bytes a row, evidence
  python3 tools/ff3_nds.py GAME.nds --table NAME [--row N] rows with the fields that are known; the other bytes as they are
  python3 tools/ff3_nds.py GAME.nds --shops                what each shop sells
  python3 tools/ff3_nds.py GAME.nds --leftovers            messages still in Japanese, and loose files that the archives repeat

Forms (HIGH unless marked; the places in the programs are named in data/ff3_nds.json and docs/games/ff3-nds.md):
  archive (.pak, .pack, .chaindata): u32 count, 12 zero bytes, count x (place, bytes), parts on 16-byte bounds.
  messages (MSDA): 'MSDA', u32 10000h, u32 count, u32 0, count x (u32 number, u8, u8, u16 CCCCh, u32 place), texts in
    Shift-JIS, each ended by a zero byte; %name% stands for a value put in by the program.
  shop (.shp): rows of 26 bytes: u16 kind (0 weapons, 1 armour, 2 magic, 3 items), 12 x u16 number, 0 for none (MEDIUM).
Read-only on its input. Field names and their evidence: data/ff3_nds.json.
"""
import argparse
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nds as N

SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff3_nds.json')
TYPES = {'u8': 'B', 'u16': 'H', 's16': 'h', 'u32': 'I', 's32': 'i'}
SHOP_KINDS = {0: 'weapons', 1: 'armour', 2: 'magic', 3: 'items'}


def archive(d, between=None):
    """Parts of an archive in order. The parts stand one after the other on 16-byte bounds (128-byte bounds in the two
    .chaindata files). `between`, a list, receives (part before, bytes) wherever those bytes are not all zero."""
    n = struct.unpack_from('<I', d, 0)[0]
    if any(d[4:16]) or 16 + 8 * n > len(d): raise ValueError('not an archive')
    parts = [struct.unpack_from('<II', d, 16 + 8 * i) for i in range(n)]
    p = 16 + 8 * n
    for i, (a, s) in enumerate(parts):
        if a < p or a % 16 or a + s > len(d): raise ValueError('part %d out of order' % i)
        if between is not None and any(d[p:a]): between.append((i - 1, d[p:a]))
        p = a + s
    if any(d[p:]): raise ValueError('bytes behind the last part')
    return [d[a:a + s] for a, s in parts]


def messages(d):
    """Messages of a file as [(number, first byte, second byte, text)]; raises unless header, list and texts tile the file."""
    if d[:4] != b'MSDA': raise ValueError('not MSDA')
    version, n, zero = struct.unpack_from('<III', d, 4)
    if version != 0x10000 or zero: raise ValueError('other header')
    out, p = [], 16 + 12 * n
    for i in range(n):
        number, a, b, mark, at = struct.unpack_from('<IBBHI', d, 16 + 12 * i)
        if mark != 0xCCCC or at < p: raise ValueError('record %d' % i)
        if any(d[p:at]): out.append((None, 0, 0, d[p:at].rstrip(b'\0').decode('cp932', 'replace')))  # a text no record names
        e = d.index(b'\0', at)
        out.append((number, a, b, d[at:e].decode('cp932')))
        p = e + 1
    if any(d[p:]): raise ValueError('bytes behind the last text')
    return out


def japanese(text):
    """Whether a message holds kana or kanji."""
    return any(ord(c) >= 0x3040 for c in text)


class Game:
    def __init__(self, path):
        self.rom = path if hasattr(path, 'ids') else N.Rom(path)                   # a cartridge, or another edition's files under the same names
        with open(SCHEMA, encoding='utf-8') as f: self.schema = json.load(f)
        self._parts, self._texts = {}, None
        for name, parts in self.schema['archives'].items():
            for part, d in zip(parts, archive(self.rom.file(name))): self._parts[part] = d
        self.archive_sizes = {name: len(archive(self.rom.file(name))) for name in self.schema['archives']}

    # texts
    def message_files(self):
        return sorted(n for n in self.rom.ids if n.endswith('.msd'))

    def texts(self):
        """Every numbered message of the permanent files (eureka_*.msd): number -> text. Map files reuse numbers of their own."""
        if self._texts is None:
            self._texts = {}
            for name in self.message_files():
                if not name.startswith('eureka_'): continue
                for number, a, b, text in messages(self.rom.file(name)):
                    if number is not None: self._texts.setdefault(number, text)
        return self._texts

    # tables
    def raw(self, name):
        t = self.schema['tables'][name]
        return self.rom.file(t['file']) if 'file' in t else self._parts[name]

    def rows(self, name):
        t, d = self.schema['tables'][name], self.raw(name)
        if len(d) != t['size'] * t['count']: raise ValueError('%s: %d bytes, not %d x %d' % (name, len(d), t['count'], t['size']))
        return [d[i:i + t['size']] for i in range(0, len(d), t['size'])]

    def table(self, name):
        """Rows as dicts of the known fields, plus 'rest': the bytes no field names, as {place: hex}."""
        t = self.schema['tables'][name]
        out = []
        for r in self.rows(name):
            row, used = {}, bytearray(len(r))
            for place, kind, field, *_ in t['fields']:
                row[field] = struct.unpack_from('<' + TYPES[kind], r, place)[0]
                n = struct.calcsize(TYPES[kind])
                if any(used[place:place + n]): raise ValueError('%s: fields share byte %d' % (name, place))
                used[place:place + n] = b'\1' * n
            rest, i = {}, 0
            while i < len(r):
                if used[i]: i += 1; continue
                j = i
                while j < len(r) and not used[j]: j += 1
                rest['%02X' % i] = r[i:j].hex()
                i = j
            row['rest'] = rest
            out.append(row)
        return out

    def names(self):
        """Number of a thing -> its name: items, weapons, armour, magic, key items by their own numbers."""
        tx, out = self.texts(), {}
        for part in ('items', 'weapons', 'armour', 'magic', 'key_items'):
            for r in self.table(part): out.setdefault(r['number'], tx.get(r['name_message'], '?'))
        return out

    def monster_names(self):
        tx = self.texts()
        return {r['number']: tx.get(r['name_message'], '?') for r in self.table('monster_parameter')}

    def shops(self):
        out = {}
        for name in sorted(self.rom.ids):
            if not name.endswith('.shp') or name == 'shop_parameter.shp': continue
            d = self.rom.file(name)
            if len(d) % 26: raise ValueError(name)
            out[name] = [(struct.unpack_from('<H', d, i)[0], [x for x in struct.unpack_from('<12H', d, i + 2) if x]) for i in range(0, len(d), 26)]
        return out

    # checks
    def check(self):
        out, rom = [], self.rom
        ok = lambda text, good: out.append((text, bool(good)))
        ok('cartridge is AFFE (USA)', rom.code == 'AFFE')
        # archives against the loose files
        same = total = 0
        for name, parts in self.schema['archives'].items():
            for part in parts:
                loose = part + '.bbd'
                if loose in rom.ids:
                    total += 1; same += rom.file(loose) == self._parts[part]
        ok('%d parts of monster.chaindata and player.chaindata equal the loose .bbd file of their name' % total, same == total == 21)
        others = [n for n in rom.ids if n.endswith(('.pak', '.pack', '.chaindata'))]
        good, odd = 0, []
        for n in others:
            try: archive(rom.file(n), odd); good += 1
            except (ValueError, struct.error): pass
        ok('%d archives (.pak, .pack, .chaindata) tile: list, parts in order on 16-byte bounds, only zero bytes behind the last' % len(others), good == len(others) == 348)
        ok('between two parts lie zero bytes only, but for four bytes behind part 0 of %d map archives' % len(odd), len(odd) == 147 and all(i == 0 and len(x) == 4 for i, x in odd))
        # texts
        files = self.message_files(); count = stray = 0; flags = {}
        try:
            for n in files:
                for number, a, b, text in messages(rom.file(n)):
                    if number is None: stray += 1
                    else: count += 1; flags[(a, b)] = flags.get((a, b), 0) + 1
            ok('%d message files tile: %d messages, %d texts that no record names' % (len(files), count, stray), count == 6950)
        except (ValueError, UnicodeDecodeError) as e:
            ok('message files tile (%s)' % e, False)
        ok('second byte of a message record is always 1, the first 1, 2 or 4', set(flags) <= {(1, 1), (2, 1), (4, 1)})
        jp = [(n, number) for n in files for number, a, b, text in messages(rom.file(n)) if number is not None and japanese(text)]
        ok('%d messages in %d files are still in Japanese, %d of them numbered 30,000,000 and up' % (len(jp), len({n for n, _ in jp}), sum(1 for _, x in jp if x >= 30000000)), len(jp) == 1197)
        # tables
        for name, t in self.schema['tables'].items():
            try: self.table(name); good = True
            except (ValueError, KeyError, struct.error) as e: good = False
            ok('table %s: %d rows of %d bytes' % (name, t['count'], t['size']), good)
        tx = self.texts()
        mon = self.table('monster_parameter')
        ok('monsters: 255 names, messages 1001 to 1255 each once', sorted(r['name_message'] for r in mon) == list(range(1001, 1256)))
        ok('monsters: numbers 0 to 254 each once', sorted(r['number'] for r in mon) == list(range(255)))
        drops = {r['number'] for r in self.table('drop_item_table')}
        ok('monsters: every drop table named exists', all(r['drop_table'] < 0 or r['drop_table'] in drops for r in mon))
        things = self.names()
        special = [struct.unpack_from('<h', r, 0)[0] for r in self.rows('monster_special_attack')]
        ok('monster_special_attack: numbers 6601 to 6660 in order', special == list(range(6601, 6661)))
        ok('monsters: every special attack named is a spell of the magic part or a row of monster_special_attack', all(r[k] == 0 or r[k] in things or r[k] in special for r in mon for k in ('special_attack_1', 'special_attack_2')))
        ok('monster_effects_info: every number is a row of monster_special_attack', all(struct.unpack_from('<h', r, 0)[0] in special for r in self.rows('monster_effects_info')))
        ok('drop tables: every thing is a known number or FFFFh', all(v in things or v == -1 for r in self.table('drop_item_table') for k, v in r.items() if k.startswith('item_')))
        for part in ('items', 'weapons', 'armour', 'magic', 'key_items'):
            rows = self.table(part)
            ok('%s: every name and description is a message of eureka_item.msd' % part, all(r['name_message'] in tx and r['description_message'] in tx for r in rows))
        num = lambda word, r: re.match(word + r': (\d+)', tx.get(r['description_message'], ''))
        w = [(r['attack'], int(num('Attack', r).group(1))) for r in self.table('weapons') if num('Attack', r)]
        ok('weapons: the field attack equals the number of the description in %d of %d' % (sum(a == b for a, b in w), len(w)), w and all(a == b for a, b in w))
        w = [(r['defense'], int(num('Defense', r).group(1))) for r in self.table('armour') if num('Defense', r)]
        ok('armour: the field defense equals the number of the description in %d of %d' % (sum(a == b for a, b in w), len(w)), w and all(a == b for a, b in w))
        pr = [(r['price'], r['sale']) for part in ('items', 'weapons', 'armour', 'magic') for r in self.table(part) if r['price'] or r['sale']]
        half = sum(1 for p, s in pr if s == (p + 1) // 2)
        ok('things: sale is half the price, rounded up, in %d rows; the other %d have sale 1' % (half, len(pr) - half), all(s == (p + 1) // 2 or s == 1 for p, s in pr) and half == 252)
        mons = {r['number'] for r in mon}
        for name in ('monster_party_table', 'event_monster_party_table'):
            rows = self.table(name)
            ok('%s: every monster exists, the least count is never above the number drawn below' % name,
               all((r['monster_%d' % k] < 0 or r['monster_%d' % k] in mons) and r['least_%d' % k] <= r['count_below_%d' % k] for r in rows for k in (1, 2, 3, 4)))
        ok('geography: every attack named is a row of the magic part', all(r['attack_%d' % k] in things or r['attack_%d' % k] == -1 for r in self.table('geography') for k in range(1, 11)))
        ok('geography: the weights of every row sum to 100', all(sum(r['weight_%d' % k] for k in range(1, 11) if r['attack_%d' % k] > 0) == 100 for r in self.table('geography')))
        ok('abilities: every command message is a message', all(r['command_message'] in tx or r['command_message'] == 0 for r in self.table('player_ability_paramter')))
        try:
            shops = self.shops()
            ok('%d shop files (all but shop_parameter.shp): every kind is 0 to 3, every number a known thing' % len(shops), all(k in SHOP_KINDS and all(x in things for x in xs) for rows in shops.values() for k, xs in rows))
        except ValueError as e:
            ok('shop files (%s)' % e, False)
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--archives', action='store_true')
    ap.add_argument('--texts', nargs='?', const='')
    ap.add_argument('--text', type=int)
    ap.add_argument('--tables', action='store_true')
    ap.add_argument('--table')
    ap.add_argument('--row', type=int)
    ap.add_argument('--shops', action='store_true')
    ap.add_argument('--leftovers', action='store_true')
    a = ap.parse_args()
    g = Game(a.rom)
    if a.check:
        bad = 0
        for text, good in g.check():
            print('ok  ' if good else 'FAIL', text); bad += not good
        sys.exit(1 if bad else 0)
    if a.archives:
        for name, parts in g.schema['archives'].items():
            print(name, len(g.rom.file(name)), 'bytes')
            for i, part in enumerate(parts):
                loose = part + '.bbd'
                same = 'equal to the loose ' + loose if loose in g.rom.ids and g.rom.file(loose) == g._parts[part] else ''
                print('  %2d %-30s %6d bytes  %s' % (i, part, len(g._parts[part]), same))
    if a.texts is not None:
        if a.texts:
            for number, x, y, text in messages(g.rom.file(a.texts)): print(number, x, repr(text))
        else:
            for n in g.message_files(): print('%-24s %5d' % (n, sum(1 for m in messages(g.rom.file(n)) if m[0] is not None)))
    if a.text is not None:
        for n in g.message_files():
            for number, x, y, text in messages(g.rom.file(n)):
                if number == a.text: print(n, repr(text))
    if a.tables:
        for name, t in g.schema['tables'].items(): print('%-30s %4d x %3d  %s' % (name, t['count'], t['size'], t['evidence']))
    if a.table:
        tx, t = g.texts(), g.schema['tables'][a.table]
        for i, r in enumerate(g.table(a.table)):
            if a.row is not None and i != a.row: continue
            name = tx.get(r.get('name_message'), '')
            print(i, name, {k: v for k, v in r.items() if k != 'rest'}, r['rest'])
    if a.shops:
        things = g.names()
        for name, rows in g.shops().items():
            for kind, xs in rows:
                if xs: print('%-22s %-8s %s' % (name, SHOP_KINDS.get(kind, kind), ', '.join(things.get(x, str(x)) for x in xs)))
    if a.leftovers:
        for n in g.message_files():
            for number, x, y, text in messages(g.rom.file(n)):
                if number is None: print(n, 'no record:', repr(text[:60]))
                elif japanese(text): print(n, number, repr(text[:60]))
        for name in sorted(g.rom.ids):
            if name.endswith('.bbd') and name[:-4] in g._parts: print(name, 'is also a part of an archive', '(equal)' if g.rom.file(name) == g._parts[name[:-4]] else '(DIFFERENT)')


if __name__ == '__main__':
    main()
