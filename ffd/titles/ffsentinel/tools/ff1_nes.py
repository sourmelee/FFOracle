#!/usr/bin/env python3
"""Final Fantasy, Famicom and NES: texts and tables of the owner's cartridge (Japan Rev 0A and Rev B, USA, or the first half of "Final Fantasy I, II").

  python3 -B tools/ff1_nes.py ROM.nes --check                    # what is read whole, with counts
  python3 -B tools/ff1_nes.py ROM.nes --texts lines 0 9          # texts of a list: lines, names, monsters, attacks, battle, menus, shops
  python3 -B tools/ff1_nes.py ROM.nes --table monsters [--rows 0 9]   # a table in words
  python3 -B tools/ff1_nes.py ROM.nes --shops                    # every shop, inn and clinic
  python3 -B tools/ff1_nes.py ROM.nes --levels 0                 # what each level gives a class (0 to 5)
  python3 -B tools/ff1_nes.py JAPAN.nes --english USA.nes ...    # with the English of the American cartridge beside the Japanese
  python3 -B tools/ff1_nes.py ROM.nes --against OTHER.nes        # rows of tables that differ between two versions

Reads the owner's files and writes nothing. Places, letters and notes are in data/ff1_nes.json; evidence and what is open: docs/games/ff1-nes.md."""
import argparse, json, os, struct, sys, zlib

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff1_nes.json'), encoding='utf-8') as f: BOOK = json.load(f)
BANK = 0x4000                                                 # the mapper (MMC1) switches blocks of this size at 8000; block 0F stays at C000
SIZES = {'u8': 1, 'u16': 2, 'u24': 3}


class Rom:
    """The program data of one cartridge; of the double cartridge its first half."""
    other = None                                              # a Rom of the American cartridge: its English is put beside the Japanese

    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        if data[:4] != b'NES\x1a': raise ValueError('not an iNES file')
        self.whole = data[16:]; self.b = self.whole[:BOOK['size']]
        if len(self.b) != BOOK['size']: raise ValueError('not 256 KiB of program data')
        self.known = BOOK['versions'].get('%08x' % zlib.crc32(self.b)); self.latin = self.known['letters'] == 'latin' if self.known else self.american()
        self.letters = {int(k, 16): v for k, v in BOOK['letters']['latin' if self.latin else 'kana'].items()}; self.two = {}
        if self.latin:
            p = BOOK['pairs']; one, two = int(p['one'], 16), int(p['two'], 16)
            self.two = {int(p['first'], 16) + i: bytes((self.b[one + i], self.b[two + i])) for i in range(p['count'])}
        else:
            m = BOOK['marked']; at = int(m['letter'], 16)
            for i in range(m['count']): self.letters[int(m['first'], 16) + i] = chr(ord(self.letters[self.b[at + i]]) + (1 if i < m['voiced'] else 2))

    def american(self):
        """Whether an unknown cartridge, such as a patched one, is built on the American version: the routine for numbers by chance, or the list of the kinds of armour, lies where only that one has it."""
        kinds = [int(p, 16) for p in BOOK['fixed']['armour_kinds']]; lists = [sum(v < 4 for v in self.b[p:p + 40]) for p in kinds]
        return self.b[0x3F228] | self.b[0x3F229] << 8 == 0xFCE7 or lists[1] == 40 > lists[0]

    @staticmethod
    def place(bank, address): return bank * BANK + address - (0xC000 if bank == 0x0F else 0x8000)

    # ---- texts
    def text_at(self, name, i):
        t = BOOK['texts'][name]; bank = int(t['bank'], 16)
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (name, i))
        return self.place(bank, struct.unpack_from('<H', self.b, self.place(bank, int(t['at'], 16)) + 2 * i)[0])

    def end(self, p, numbered=False):
        """The place behind the 0 that ends the text at ``p``. In menus 10 to 13 are followed by a byte, which may be 0; so are 02 and 03."""
        while self.b[p]: p += 2 if numbered and (0x10 <= self.b[p] <= 0x13 or self.b[p] in (2, 3)) else 1
        return p + 1

    def words(self, raw, numbered=False):
        out = []; i = 0
        while i < len(raw):
            c = raw[i]; i += 1
            if numbered and (0x10 <= c <= 0x13 or c in (2, 3)): out.append('<%02X %02X>' % (c, raw[i] if i < len(raw) else 0)); i += 1
            elif c == 1 or c == 5 and self.latin: out.append('\n')
            elif c in self.two: out.append(''.join(self.letters.get(x, '<%02X>' % x) for x in self.two[c]))
            else: out.append(self.letters.get(c, '<%02X>' % c))
        return ''.join(out)

    def text(self, name, i): n = BOOK['texts'][name].get('numbered', False); p = self.text_at(name, i); return self.words(self.b[p:self.end(p, n) - 1], n)

    def said(self, name, i):
        """A text in one line; with the American cartridge beside "Japanese (English)"."""
        own = ' / '.join(x.strip('\u3000 ') for x in self.text(name, i).split('\n')).strip('/ ')
        if self.other is None: return own
        en = ' / '.join(x.strip() for x in self.other.text(name, i).split('\n')).strip('/ '); return '%s (%s)' % (own, en) if en and en != own else own

    def name(self, i): return self.said('names', i)

    def spell(self, i):
        """The name of spell row ``i``: one of the 64, a potion used in battle, or what a monster does."""
        return self.name(0xB0 + i) if i < 0x40 else self.name(0x19 + i - 0x40) if i < 0x42 else self.said('attacks', i - 0x42) if i - 0x42 < BOOK['texts']['attacks']['count'] else ''

    # ---- tables
    def count(self, table): return BOOK['tables'][table]['count']

    def row(self, table, i):
        """Row ``i`` of a table as {field: value}."""
        t = BOOK['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        p = int(t['at'], 16) + t['size'] * i; out = {}
        for f in t['fields']: n = SIZES[f[1]]; out[f[0]] = int.from_bytes(self.b[p:p + n], 'little'); p += n
        return out

    def end_of(self, table): t = BOOK['tables'][table]; return int(t['at'], 16) + t['size'] * t['count']

    def named(self, table, i):
        n = BOOK['tables'][table].get('named')
        return self.said(n[0], int(n[1], 16) + i) if n else self.spell(i) if table == 'spells' else ''

    def acts(self, i):
        """(chance of 128 of a spell, chance of 128 of an act, [spell rows], [spell rows]) of a row of acts."""
        r = self.row('acts', i); return r['spell_chance'], r['act_chance'], [r['spell_%d' % k] for k in range(8) if r['spell_%d' % k] != 0xFF], [r['act_%d' % k] + 0x42 for k in range(4) if r['act_%d' % k] != 0xFF]

    def formation(self, i):
        """[(monster, fewest, most)] of formation ``i``; bit 7 takes the second numbers, which only the first two kinds have (0B:A12A to 0B:A15D)."""
        r = self.row('formations', i & 0x7F); n = [r['other_0'], r['other_1'], 0, 0] if i & 0x80 else [r['number_%d' % k] for k in range(4)]
        return [(r['monster_%d' % k], n[k] >> 4, n[k] & 15) for k in range(4) if n[k]]

    def price(self, i): return self.row('prices', i)['gil']

    def shop(self, i):
        """(kind, goods as numbers of names, price) of shop ``i``: goods for kinds 0 to 3, 6 and 7, a price for a clinic and an inn."""
        V = BOOK['values']['shops']; kind = self.b[self.fixed('shop_kinds') + i] & 7
        at = int(V['at'], 16); p = self.place(14, self.b[at + 2 * i] | self.b[at + 2 * i + 1] << 8)
        if kind in (4, 5): return kind, [], self.b[p] | self.b[p + 1] << 8
        goods = []
        while len(goods) < 5 and self.b[p + len(goods)]: goods.append(self.b[p + len(goods)])
        return kind, goods, None

    def fixed(self, name): return int(BOOK['fixed'][name][self.latin], 16)      # a place that is another one in the American version

    def usable(self, kind, i):
        """Classes (0 to 11) that may put on weapon or armour ``i``: a set bit forbids it."""
        V = BOOK['values']['may_use']; at = int(V[kind], 16) + 2 * i; v = self.b[at] | self.b[at + 1] << 8; m = self.fixed('class_bits')
        return [c for c in range(12) if not v & (self.b[m + 2 * c] | self.b[m + 2 * c + 1] << 8)]

    def learnable(self, spell):
        """Classes that may learn spell ``spell`` (0 to 63)."""
        at = self.fixed('may_learn'); return [c for c in range(12) if not self.b[self.place(14, self.b[at + 2 * c] | self.b[at + 2 * c + 1] << 8) + (spell >> 3)] & 0x80 >> (spell & 7)]

    def levels(self, cls):
        """[(level, experience in all, bits of what rises, levels of magic that gain a charge)] of class ``cls`` (0 to 5)."""
        out = []
        for i in range(49): g = self.row('growth', 49 * cls + i); out.append((i + 2, self.row('experience', i)['total'], g['rises'], g['charges']))
        return out

    # ---- words
    @staticmethod
    def bits(v, names): return '+'.join(n for i, n in enumerate(BOOK['bits'][names]) if v >> i & 1) or '-'

    def shown(self, kind, v):
        if kind == 'hex': return '%02X' % v
        if kind == 'thing': return self.name(v)
        if kind == 'spell': return '-' if not v else self.spell(v - 1)
        return self.bits(v, kind) if kind in BOOK['bits'] else str(v)


def places(rom, name): return [rom.text_at(name, i) for i in range(BOOK['texts'][name]['count'])]


def checks(r):
    out = []; say = lambda what, good, of: out.append((what, good, of)); T = BOOK['tables']
    say('the program data is one of the four known versions', bool(r.known), True)
    for name in ('story', 'lines', 'names', 'monsters', 'attacks', 'battle', 'shops'):
        num = BOOK['texts'][name].get('numbered', False); at = sorted(set(places(r, name))); after = {r.end(p, num) for p in at}
        say('texts of the list "%s" that end where the next one begins (all but the last)' % name, sum(p in after for p in at[1:]) + (r.latin and name == 'battle'), len(at) - 1)
    every = [r.text(n, i) for n in BOOK['texts'] for i in range(BOOK['texts'][n]['count']) if n != 'menus']
    odd = [t for t in every for x in t.split('<')[1:] if x[:2] not in ('02', '03', '10', '11', '12', '13') and x[0] not in 'CDE']; say('texts with a byte that is no letter, known code or small picture', len(odd), 0)
    say('one byte, 0, lies between the experience and the growth of classes', (int(T['growth']['at'], 16) - r.end_of('experience'), r.b[r.end_of('experience')]), (1, 0))
    for a, b in (('spells', 'messages'),): say('table %s ends where %s begins' % (a, b), r.end_of(a), int(T[b]['at'], 16))
    say('formations end where the rates of battles begin', r.end_of('formations'), int(T['rates']['at'], 16)); say('places of battles end where the formations begin', r.end_of('encounters'), int(T['formations']['at'], 16))
    M = [r.row('monsters', i) for i in range(128)]; F = [r.row('formations', i) for i in range(128)]
    say('rows of acts that a monster names, each ended by FF in both lists', {r.row('acts', m['acts'])[e] for m in M if m['acts'] != 0xFF for e in ('end_1', 'end_2')} == {0xFF} and max(m['acts'] for m in M if m['acts'] != 0xFF) < r.count('acts'), True)
    used = {s for m in M if m['acts'] != 0xFF for k in r.acts(m['acts'])[2:] for s in k}; say('spells and acts that monsters use, all within the 92 rows, the acts with a name', all(s < 0x40 or 0x42 <= s < 0x5C for s in used), True)
    say('formations whose numbers go from fewest to most', sum(all(lo <= hi for _m, lo, hi in r.formation(i) + r.formation(i | 0x80)) for i in range(128)), 128)
    say('monsters that some formation fields', len({m for i in range(128) for k in (i, i | 0x80) for m, _l, hi in r.formation(k) if hi}), 128)
    S = [r.shop(i) for i in range(71)]
    good = lambda k, g: all((0x1C <= x < 0x44, 0x44 <= x < 0x6C, 0xB0 <= x < 0xF0 and x - 0xB0 & 4 == 0, 0xB0 <= x < 0xF0 and x - 0xB0 & 4, 0, 0, 0x16 <= x < 0x1C or x == 0x0F, x == 0x0F)[k] for x in g)
    say('shops whose goods are all of their kind (weapons, armour, white, black, things; the caravan has the bottle)', sum(bool(good(k, g)) for k, g, _p in S), 71)
    say('goods of shops that cost nothing', sum(r.price(x) == 0 for _k, g, _p in S for x in g), 0)
    say('chances of the eight formations of a place, of 64', [[r.b[r.fixed('formation_chances') + i] for i in range(64)].count(k) for k in range(8)], [12, 12, 12, 12, 6, 6, 3, 1])
    exp = [r.row('experience', i)['total'] for i in range(49)]; say('experience rises from level to level', exp == sorted(set(exp)), True)
    say('classes whose first row numbers itself', [r.row('classes', i)['class'] for i in range(6)], list(range(6)))
    say('spells with a kind the battle program knows (0 to 18), a target it knows, and the last byte 0', sum(s['kind'] < 0x13 and s['whom'] in (1, 2, 4, 8, 16) and not s['unused'] or not any(s.values()) for s in (r.row('spells', i) for i in range(92))), 92)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--english', metavar='USA.nes'); a.add_argument('--check', action='store_true')
    a.add_argument('--texts', nargs='+', metavar=('LIST', 'FROM')); a.add_argument('--table', choices=[k for k in BOOK['tables'] if k != '_']); a.add_argument('--rows', nargs=2, type=int); a.add_argument('--shops', action='store_true')
    a.add_argument('--levels', type=int); a.add_argument('--against', metavar='OTHER.nes'); a = a.parse_args(); r = Rom(a.rom); bad = 0
    if a.english: r.other = Rom(a.english)
    if a.check:
        for what, good, of in checks(r): bad += good != of; print('%s  %s  %s' % ('ok  ' if good == of else 'open', '%s of %s' % (good, of) if type(of) is int else good if good != of else '', what))
    if a.texts:
        name = a.texts[0]; lo = int(a.texts[1]) if len(a.texts) > 1 else 0; hi = int(a.texts[2]) if len(a.texts) > 2 else lo if len(a.texts) > 1 else BOOK['texts'][name]['count'] - 1
        for i in range(lo, hi + 1): print('%3d %s' % (i, r.said(name, i)))
    if a.table:
        t = BOOK['tables'][a.table]; lo, hi = a.rows or (0, t['count'] - 1); print('# ' + t['note'])
        for i in range(lo, hi + 1): v = r.row(a.table, i); print('%3d %s: %s' % (i, r.named(a.table, i), ', '.join('%s %s' % (f[0], r.shown(f[2], v[f[0]]) if len(f) > 2 else v[f[0]]) for f in t['fields'])))
    if a.shops:
        for i in range(BOOK['values']['shops']['count']): k, g, p = r.shop(i); print('shop %2d %s: %s' % (i, BOOK['shop_kinds'][str(k)], '%d gil' % p if p is not None else ', '.join('%s %d' % (r.name(x), r.price(x)) for x in g) or 'nothing'))
    if a.levels is not None:
        for lv, xp, rises, charges in r.levels(a.levels): print('level %2d  %7d experience  rises: %s  magic: %s' % (lv, xp, r.bits(rises, 'rises'), r.bits(charges, 'charges')))
    if a.against:
        o = Rom(a.against)
        for name in (k for k in BOOK['tables'] if k != '_'):
            d = [i for i in range(r.count(name)) if r.row(name, i) != o.row(name, i)]; print('%-13s %s' % (name, 'the same' if not d else '%d rows differ: %s' % (len(d), '; '.join('%d %s' % (i, {k: (v, o.row(name, i)[k]) for k, v in r.row(name, i).items() if v != o.row(name, i)[k]}) for i in d[:8]))))
        d = [i for i in range(71) if r.shop(i) != o.shop(i)]; print('shops         %s' % (d or 'the same'))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
