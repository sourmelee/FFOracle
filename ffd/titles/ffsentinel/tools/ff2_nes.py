#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): the cartridge file, its texts, names and tables.

  python3 -B tools/ff2_nes.py ROM.nes --check                 # what is read whole, with counts
  python3 -B tools/ff2_nes.py ROM.nes --text lines 0 8        # texts of a list by number: lines, more, names, menus, scenes, monsters, attacks, battle
  python3 -B tools/ff2_nes.py ROM.nes --english PROTO.nes --text names 48 60    # with the English of the American prototype beside
  python3 -B tools/ff2_nes.py ROM.nes --table weapons         # a table in words: armour, weapons, uses, spells, monsters, acts, rewards, formations ...
  python3 -B tools/ff2_nes.py ROM.nes --party                 # the three who begin and the six guests
  python3 -B tools/ff2_nes.py ROM.nes --person 01             # the 24 bytes of a kind of person (hex, 00 to BF); in words: tools/ff2_nes_people.py
  python3 -B tools/ff2_nes.py ROM.nes --font OUT.pgm          # the 256 tiles of the letters, 16 in a row

Reads the owner's file and writes nothing but what --font and --world name. Places and the letters are in data/ff2_nes.json;
evidence and what is open: docs/games/ff2-nes.md.
"""
import argparse, json, os, struct, sys, zlib

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff2_nes.json'), encoding='utf-8') as f: BOOK = json.load(f)
BANK = 0x4000                                                 # the mapper (MMC1) switches blocks of this size at 8000; the last one stays at C000
FIRST, LAST = BOOK['with_a_number']                           # codes from FIRST to LAST - 1 are followed by one byte
FONT = 0x24320


class Rom:
    """The program data of the cartridge, of the second half of the cartridge *I, II*, or of the American prototype, which keeps the same tables in English."""
    other = None                                              # a Rom of the prototype: its English is put beside the Japanese

    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        if data[:4] != b'NES\x1a': raise ValueError('not an iNES file')
        self.mapper = data[6] >> 4 | data[7] & 0xF0; self.banks = data[4]; self.battery = bool(data[6] & 2); self.b = data[16:16 + BOOK['size']]
        double = BOOK['collection']; self.collection = len(data) - 16 == double['size']
        if self.collection: self.b = data[16 + double['at']:16 + double['size']]          # Final Fantasy I, II holds this game in its second half
        if len(self.b) != BOOK['size']: raise ValueError('not 256 KiB of program data')
        crc = '%08x' % zlib.crc32(self.b); self.known = crc in (BOOK['prg_crc32'], double['half_crc32']); self.prototype = crc == BOOK['prototype']['prg_crc32']
        book = BOOK['prototype'] if self.prototype else BOOK
        self.letters = {int(k, 16): v for k, v in book['letters'].items()}; self.pictures = {int(k, 16) for k in book['pictures_in_text']}; self.two = {}
        if self.prototype:
            p = book['pairs']; at = int(p['at'], 16); self.two = {int(p['first'], 16) + i: self.b[at + 2 * i:at + 2 * i + 2] for i in range(p['count'])}
        else:
            m = BOOK['marked']; first, low, high = int(m['first'], 16), int(m['letter'], 16), int(m['mark'], 16)
            self.letters[first] = '_'                             # an empty place
            for i in range(1, m['count']):
                letter = self.letters.get(self.b[low + i], ''); mark = self.b[high + i]
                self.letters[first + i] = self.voiced(letter, mark)

    @staticmethod
    def voiced(letter, mark):
        """A letter with the mark of tile C0 (voiced) or C1 (half-voiced) above it."""
        if not letter or mark not in (0xC0, 0xC1): return letter
        return chr(ord(letter) + (1 if mark == 0xC0 else 2))

    @staticmethod
    def place(bank, address): return bank * BANK + address - (0xC000 if bank == 0x0F else 0x8000)

    def table(self, name): t = BOOK['texts'][name]; return int(t['bank'], 16), int(t['at'], 16), t['count']

    def text_at(self, name, i):
        bank, at, count = self.table(name)
        if not 0 <= i < count: raise IndexError('%s %d' % (name, i))
        return self.place(bank, struct.unpack_from('<H', self.b, self.place(bank, at) + 2 * i)[0])

    def end(self, p):
        """The place behind the 0 that ends the text at ``p``."""
        while self.b[p]: p += 2 if FIRST <= self.b[p] < LAST else 1
        return p + 1

    def words(self, raw):
        out = []; i = 0
        while i < len(raw):
            c = raw[i]; i += 1
            if c == 1: out.append('\n')
            elif FIRST <= c < LAST: out.append('<%02X %02X>' % (c, raw[i] if i < len(raw) else 0)); i += 1
            elif c in self.two: out.append(''.join(self.letters.get(x, '<%02X>' % x) for x in self.two[c]))
            else: out.append(self.letters.get(c, '<%02X>' % c))
        return ''.join(out)

    def text(self, name, i): p = self.text_at(name, i); return self.words(self.b[p:self.end(p) - 1])

    def english(self, name, i):
        """The same text in the prototype, or None when none is loaded."""
        return None if self.other is None else self.other.text(name, i)

    def said(self, name, i):
        """A text in one line; with the prototype "Japanese (English)"."""
        own = ' / '.join(self.text(name, i).strip('\u3000').split('\n')); en = self.english(name, i)
        return own if not en or not en.strip() else '%s (%s)' % (own, ' / '.join(x.strip() for x in en.split('\n')))

    def name(self, i): return self.said('names', i)

    def count(self, table): return BOOK['tables'][table]['count']

    def row(self, table, i):
        """Row ``i`` of a table as {field: value}."""
        t = BOOK['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        p = int(t['at'], 16) + t['size'] * i; return {f[0]: self.b[p + k] for k, f in enumerate(t['fields'])}

    def end_of(self, table): t = BOOK['tables'][table]; return int(t['at'], 16) + t['size'] * t['count']

    def named(self, table, i):
        """The name that belongs to row ``i`` of a table, or '' when its rows have none."""
        n = BOOK['tables'][table].get('named')
        return self.said(n[0], int(n[1], 16) + i) if n and (i or table != 'armour') else ''

    def thing(self, table, i): return int(BOOK['tables'][table]['named'][1], 16) + i

    def word(self, i): p = int(BOOK['values']['words']['at'], 16) + 2 * i; return self.b[p] | self.b[p + 1] << 8

    def of_list(self, name, i): return self.b[int(BOOK['values']['lists'][name][0], 16) + i]

    def gil(self, i): p = int(BOOK['values']['gil']['at'], 16) + 2 * i; return self.b[p] | self.b[p + 1] << 8

    def monster(self, i):
        """A monster's numbers as the battle uses them: the halves of its bytes looked up in the lists of sixteen."""
        row = self.row('monsters', i); out = {'acts': None if row['acts'] & 0x80 else row['acts'], 'hp': self.word(row['hp']), 'mp': self.word(row['mp'])}
        for field, (high, low, a, c) in BOOK['values']['two'].items(): out[a] = self.of_list(high, row[field] >> 4); out[c] = self.of_list(low, row[field] & 15)
        out['rank'] = self.row('ranks', i)['rank']; out['rewards'] = self.row('rewards_of', i)['row']; return out

    def price(self, i): p = int(BOOK['values']['prices']['at'], 16) + 2 * i; return self.b[p] | self.b[p + 1] << 8

    def chest(self, i):
        """('gil', sum) or ('thing', number) of chest ``i``. A map whose first byte has bit 7 gives gil, the price list at the chest's own number (0F:EF4C,
        0F:EFAD); exactly the twelve maps with chests D0 to DC have the bit."""
        return ('gil', self.price(i)) if 0xD0 <= i < 0xE0 else ('thing', self.row('chest_things', i)['thing'])

    def airship(self, i):
        """(across, down, price) of the place ``i`` (0 to 3) Cid's airship flies to."""
        p = int(BOOK['values']['airship']['at'], 16) + 4 * i; return self.b[p], self.b[p + 1], self.b[p + 2] | self.b[p + 3] << 8

    def ferry(self): p = int(BOOK['values']['ferry']['at'], 16); return self.b[p] | self.b[p + 1] << 8

    def party(self, i):
        """The three who begin (0 to 2) and the guests (3 to 8, the guests 4 to 9 of the program) as they join: a dict of what their 128 bytes say."""
        V = BOOK['values']['party']; p = int(V['at'], 16) + V['size'] * i; return self.member(self.b[p:p + 0x40], self.b[p + 0x40:p + 0x80])

    def member(self, m, s):
        """A member's 64 bytes and the 64 of what it has learnt, as a dict (the layout of the page)."""
        word = lambda at: m[at] | m[at + 1] << 8; thing = lambda v: self.name(v) if v else ''
        return {'who': m[0] & 15, 'left_handed': bool(m[0] & 0x80), 'states': m[1], 'name': self.words(m[2:8]).strip('\u3000 '), 'hp': word(8), 'most_hp': word(10), 'mp': word(12), 'most_mp': word(14),
                'strength': m[0x10], 'agility': m[0x11], 'stamina': m[0x12], 'intelligence': m[0x13], 'spirit': m[0x14], 'magic_power': m[0x15], 'hits': m[0x16], 'accuracy': m[0x17], 'attack': m[0x18],
                'head': thing(m[0x19]), 'body': thing(m[0x1A]), 'arms': thing(m[0x1B]), 'right': thing(m[0x1C]), 'left': thing(m[0x1D]), 'things': [thing(v) for v in m[0x1E:0x20] if v],
                'spells': [(self.name(v), s[0x10 + 2 * k] + 1) for k, v in enumerate(m[0x30:0x40]) if v], 'weapons': {k: s[2 * k] + 1 for k in range(8) if s[2 * k]},
                'evasion': s[0x30] + 1, 'magic_defence': s[0x32] + 1, 'front_row': bool(s[0x35] & 1), 'there': not s[0x35] & 0x80}

    def person(self, kind):
        """(list of texts, the 24 bytes the program copies for a kind of person, 0E:97CA): numbers of lines. Rows lie close together and a
        kind's routine may read on into the bytes of the next; which bytes are said when is read by tools/ff2_nes_people.py."""
        P = BOOK['people']; at = int(P['at'], 16); bank = at & ~(BANK - 1); p = bank + (self.b[at + 2 * kind] | self.b[at + 2 * kind + 1] << 8) - 0x8000
        return P['lists'][kind >= P['second_from']], self.b[p:p + 24]

    def unpack(self, p, most):
        """(squares, the place behind the end mark) of packed squares from ``p``; stops when more than ``most`` came out."""
        out = bytearray()
        while len(out) <= most:
            v = self.b[p]; p += 1
            if v == 0xFF: break
            if v < 0x80: out.append(v)
            else: out += bytes([v & 0x7F]) * (self.b[p] or 256); p += 1
        return bytes(out), p

    def world_row(self, y): at = int(BOOK['maps']['world']['rows'], 16); return self.unpack(at + (self.b[at + 2 * y] | self.b[at + 2 * y + 1] << 8) - 0x8000, 256)

    def layout(self, n):
        """The 256 blocks of layout ``n`` (as a map names it: bit 7 is the second bank)."""
        bank = int(BOOK['maps']['layouts'][n >> 7]['bank'], 16) * BANK; i = n & 0x7F; return self.unpack(bank + (self.b[bank + 2 * i] | self.b[bank + 2 * i + 1] << 8) - 0x8000, 256)

    def layout_of(self, m): return self.b[int(BOOK['maps']['layout_of']['at'], 16) + m]

    def reward(self, v): return '%d gil' % self.gil(v & 15) if v >= 0xF0 else self.name(v)

    def formation(self, i, other=False):
        """[(monster, fewest, most)] of a formation; ``other`` takes the second row of numbers and turns the order round, as bit 7 of the number does."""
        row = self.row('formations', i); kinds = list(self.row('monster_sets', row['monsters']).values())
        n = list(self.row('numbers', row['numbers_other' if other else 'numbers']).values()); out = [(k, c & 15, c >> 4) for k, c in zip(kinds, n) if c >> 4]
        return out[::-1] if other else out

    @staticmethod
    def bits(v, names): return '+'.join(n or 'bit %d' % i for i, n in enumerate(BOOK['bits'][names]) if v >> i & 1) or '-'

    def shown(self, kind, v):
        if kind == 'hex': return '%02X' % v
        if kind == 'thing': return self.name(v)
        if kind == 'spell': return '-' if v == 0xFF else '%d %s' % (v, self.said('attacks', v - 1))
        if kind == 'use': return '-' if v == 0xFF else 'use %d' % v
        if kind == 'price': return '%d gil' % self.price(v)
        if kind in BOOK['bits']: return self.bits(v, kind)
        return str(v)

    def font(self):
        """256 tiles of 8 by 8 dots, two bits a dot, as rows of 128 dots."""
        rows = [bytearray(128) for _ in range(128)]
        for t in range(256):
            q = self.b[FONT + 16 * t:FONT + 16 * t + 16]
            for y in range(8):
                for x in range(8): rows[8 * (t >> 4) + y][8 * (t & 15) + x] = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
        return rows


def checks(r):
    out = []; say = lambda *a: out.append(a)
    for name in BOOK['texts']:
        bank, at, count = r.table(name); P = sorted({r.text_at(name, i) for i in range(count)}); inside = all(bank * BANK <= p < (bank + 1) * BANK for p in P)
        say('texts of "%s" whose place lies in bank %02X' % (name, bank), sum(bank * BANK <= r.text_at(name, i) < (bank + 1) * BANK for i in range(count)), count)
        if name != 'names' and inside: say('  that end where another begins', sum(r.end(p) in P for p in P[:-1]) + 1, len(P))
    L = sorted({r.text_at(n, i) for n in ('more', 'names') for i in range(256)}); e = r.text_at('more', 255); gap = r.b[r.end(e):r.text_at('names', 0)]
    say('lines and names of bank 0A, one list of 512, that end where another begins; the empty line 255 is followed by eleven bytes 00 instead',
        sum(r.end(p) in L for p in L[:-1]) + (len(gap) == 11 and not any(gap)), len(L) - 1)
    T = [r.text(n, i) for n in BOOK['texts'] for i in range(r.table(n)[2])]; say('texts in known letters and codes', sum('<' not in t.replace('<1', '').replace('<2', '') or all(x[:1] in '0123456789ABCDEF' for x in t.split('<')[1:]) for t in T), len(T))
    for first, then in (('armour', 'weapons'), ('weapons', 'uses'), ('uses', 'spells'), ('spells', 'monsters')): say('%s ends where %s begins' % (first, then), int(r.end_of(first) == int(BOOK['tables'][then]['at'], 16)), 1)
    V = BOOK['values']; L = [int(v[0], 16) for v in V['lists'].values()]
    say('monsters, the 32 words, seven lists of sixteen and the acts follow one another without a byte between, and the program begins behind the acts with a jump',
        int(r.end_of('monsters') == int(V['words']['at'], 16) and int(V['words']['at'], 16) + 64 == L[0] and all(a + 16 == c for a, c in zip(L, L[1:])) and L[-1] + 16 == int(BOOK['tables']['acts']['at'], 16) and r.b[r.end_of('acts')] == 0x4C), 1)
    say('uses that name one of the 70 spells or none', sum(r.row('uses', i)['spell'] == 0xFF or 1 <= r.row('uses', i)['spell'] <= 70 for i in range(135)), 135)
    say('weapons whose use is a row of uses or none', sum(r.row('weapons', i)['use'] == 0xFF or r.row('weapons', i)['use'] < 135 for i in range(64)), 64)
    say('acts that are the attack or a row of uses', sum(v <= 135 for i in range(58) for v in r.row('acts', i).values()), 58 * 8)
    A = {r.row('monsters', i)['acts'] for i in range(128)}; say('rows of acts that a monster has; the one left over, 27, is the list of chances at %s' % V['recover']['at'], len(A - {0xFF}), 57)
    say('monsters whose HP and MP are among the 32 words', sum(r.row('monsters', i)['hp'] < 32 and r.row('monsters', i)['mp'] < 32 for i in range(128)), 128)
    say('spells of a kind that the program has a routine for (0 to 33)', sum(r.row('spells', i)['kind'] < 34 for i in range(70)), 70)
    say('ranks from 1 to 7 and rows of rewards below 60', sum(1 <= r.row('ranks', i)['rank'] <= 7 and r.row('rewards_of', i)['row'] < 60 for i in range(128)), 128)
    say('rewards that are a sum of gil or a thing with a name', sum(v >= 0xF0 or v < 0xC0 for i in range(60) for v in r.row('rewards', i).values()), 480)
    say('rewards end where the sums of gil begin, and those where the program goes on (05:BA00)', int(r.end_of('rewards') == int(V['gil']['at'], 16) and int(V['gil']['at'], 16) + 32 == 0x17A00), 1)
    for first, then in (('map_chance', 'map_group'), ('map_group', 'world_zones'), ('world_zones', 'groups'), ('groups', 'formations'), ('formations', 'ready_first'), ('ready_first', 'monster_sets'), ('monster_sets', 'numbers'), ('numbers', 'weapon_colours')):
        say('%s ends where %s begins' % (first, then), int(r.end_of(first) == int(BOOK['tables'][then]['at'], 16)), 1)
    say('formations whose monsters and numbers are rows of their lists', sum(f['monsters'] < 64 and f['numbers'] < 122 and f['numbers_other'] < 122 for f in (r.row('formations', i) for i in range(128))), 128)
    say('fields of the world and maps whose group is one of the 116', sum(r.row('world_zones', i)['group'] < 116 for i in range(128)) + sum(r.row('map_group', i)['group'] < 116 for i in range(256)), 384)
    say('wares of the 28 shops that are a thing with a name at one of the prices of the list (C0 to FF)', sum(0x10 <= v < 0xC0 and p >= 0xC0 for i in range(28) for v, p in zip(*[iter(r.row('shops', i).values())] * 2)), 112)
    P = [r.party(i) for i in range(9)]; pv = BOOK['values']['party']
    say('the nine who begin or join lie seam to seam from 00:8F80 to 00:9400, and the six places of guests (00:9C45) name the last six', sum(struct.unpack_from('<H', r.b, 0x1C45 + 2 * i)[0] == 0x9100 + 0x80 * i for i in range(6)) + (int(pv['at'], 16) + 9 * pv['size'] == 0x1400), 7)
    say('of the nine: who they are counts 0 to 8, they have all their hit points but two (guests 7 and 9), and what they wear and hold are things with a name', sum(q['who'] == i for i, q in enumerate(P)) + sum(q['hp'] == q['most_hp'] for q in P) + sum(all('<' not in v or v.count('<') == 1 for v in (q['head'], q['body'], q['arms'])) for q in P), 9 + 7 + 9)
    V = BOOK['values']; say('the airship\'s four places begin where the shops end, and the ferry\'s price follows them', (int(V['airship']['at'], 16) == r.end_of('shops')) + (int(V['ferry']['at'], 16) == r.end_of('shops') + 16), 2)
    say('the airship\'s prices are 100, 200, 300 and 400 gil, the ferry\'s 32', sum(a == b for a, b in zip([r.airship(i)[2] for i in range(4)] + [r.ferry()], [100, 200, 300, 400, 32])), 5)
    lo, hi = int(V['after_ferry']['pairs'], 16), int(V['after_ferry']['end'], 16); wares = {}
    for i in range(28):
        v = list(r.row('shops', i).values())
        for t, c in zip(v[0::2], v[1::2]): wares.setdefault(t, set()).add(c)
    old = [(r.b[i], r.b[i + 1]) for i in range(lo, hi, 2)]
    say('pairs of the unread list after the ferry\'s price that are a thing sold in a shop (83 of the 85 at the same price); the 18 bytes after the list repeat the airship\'s places and the ferry\'s price',
        sum(t in wares for t, _c in old) + (sum(c in wares.get(t, ()) for t, c in old) == 83) + (r.b[hi:hi + 18] == r.b[lo - 19:lo - 1]), 87)
    P = BOOK['people']; at = int(P['at'], 16); places = [r.b[at + 2 * k] | r.b[at + 2 * k + 1] << 8 for k in range(P['count'])]
    say('kinds of person whose row lies between the list of places and the shops, in rising order; the last ends where the shops begin', sum(0x8382 <= a <= c <= 0x860D for a, c in zip(places, places[1:] + [0x860D])), 192)
    say('the shops begin where the word at 0E:8380 says', int(r.b[0x38380] | r.b[0x38381] << 8 == 0x860D), 1)
    W = [r.world_row(y) for y in range(256)]; at = int(BOOK['maps']['world']['rows'], 16); first = lambda y: at + (r.b[at + 2 * y] | r.b[at + 2 * y + 1] << 8) - 0x8000
    say('rows of the world that unpack to 256 squares and end where the next begins', sum(len(q) == 256 and (y == 255 or e == first(y + 1)) for y, (q, e) in enumerate(W)), 256)
    used = sorted({r.layout_of(m) for m in range(256)}); counts = [x['count'] for x in BOOK['maps']['layouts']]
    say('layouts named by the 256 maps that are among the 96 of bank 04 and the 54 of bank 05', sum((n & 0x7F) < counts[n >> 7] for n in used), len(used))
    sizes = {k << 7 | i: len(r.layout(k << 7 | i)[0]) for k in (0, 1) for i in range(counts[k])}
    say('the 150 layouts that unpack to 16 by 16 blocks; the one left over, 0D of map 14, has 210', sum(v == 256 for v in sizes.values()) + (sizes[0x0D] == 210), 150)
    say('weapons whose kind is 0 to 7 and rises with their number', sum(r.row('weapons', i)['kind'] < 8 for i in range(64)) * all(r.row('weapons', i)['kind'] <= r.row('weapons', i + 1)['kind'] for i in range(63)), 64)
    icons = {0x6E: 0, 0x6F: 1, 0x70: 2, 0x71: 3, 0x72: 4, 0x73: 5, 0x74: 6, 0x75: 7}
    if not r.prototype: say('weapons whose kind fits the small picture in front of their name', sum(icons.get(r.b[r.text_at('names', 0x30 + i)]) == r.row('weapons', i)['kind'] for i in range(64)), 64)
    say('armour that raises nothing or one of the numbers 0 to 4', sum(r.row('armour', i)['raises'] in (0xFF, 0, 1, 2, 3, 4) for i in range(41)), 41)
    U = [t for t in T if any(len(x) > 2 and x[2] == '>' and int(x[:2], 16) not in r.pictures and not int(x[:2], 16) < 0x10 for x in t.split('<')[1:])]; say('texts with a tile that is no letter, picture or code', len(U), 0)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true')
    a.add_argument('--party', action='store_true', help='the three who begin and the six guests');
    a.add_argument('--text', nargs=3, metavar=('TABLE', 'FIRST', 'LAST')); a.add_argument('--table', choices=[k for k in BOOK['tables'] if k != '_']); a.add_argument('--english', metavar='PROTOTYPE'); a.add_argument('--person', type=lambda v: int(v, 16), metavar='KIND', help='the row of a kind of person, hex; -1 for all'); a.add_argument('--font', metavar='OUT.pgm'); a.add_argument('--world', metavar='OUT.pgm', help='the world, one dot a square, the number of the square as its grey')
    a = a.parse_args(); r = Rom(a.rom)
    print('mapper %d, %d banks of 16 KiB, %s; %s' % (r.mapper, r.banks, 'battery' if r.battery else 'no battery',
                                                    'the Japanese cartridge' if r.known else 'the American prototype' if r.prototype else 'not a known file'))
    if a.english:
        r.other = Rom(a.english)
        if not r.other.prototype: sys.exit('the file for --english is not the American prototype')
    if a.check:
        for what, read, of in checks(r): print('%s  %d of %d  %s' % ('ok  ' if read == of else 'open', read, of, what))
    if a.text:
        for i in range(int(a.text[1]), int(a.text[2]) + 1): print(i, r.said(a.text[0], i))
    if a.table:
        t = BOOK['tables'][a.table]; print(t['note']); kinds = {f[0]: f[2] if len(f) > 2 else '' for f in t['fields']}
        for i in range(t['count']):
            row = r.row(a.table, i)
            if a.table == 'monsters': words = '  '.join('%s %s' % (k, r.bits(v, 'elements' if k in ('resists', 'weak', 'absorbs') else 'kinds') if k in ('resists', 'weak', 'absorbs', 'kinds') else '%02X' % v if k == 'touch' else v) for k, v in r.monster(i).items())
            elif a.table == 'rewards': words = ', '.join(r.reward(v) for v in row.values())
            elif a.table == 'formations': words = '  '.join('%s %s' % (k, '%02X' % v if kinds[k] else v) for k, v in row.items()) + ' | ' + ', '.join('%d-%d %s' % (lo, hi, r.said('monsters', m)) for m, lo, hi in r.formation(i))
            elif a.table == 'monster_sets': words = ', '.join(r.said('monsters', v) for v in row.values())
            else: words = '  '.join('%s %s' % (k, r.shown(kinds[k], v)) for k, v in row.items())
            print('%3d %-28s %s' % (i, r.named(a.table, i), words))
    if a.party:
        for i in range(9): print(i if i < 3 else 'guest %d' % (i + 1), ' '.join('%s=%s' % kv for kv in r.party(i).items() if kv[1] not in ('', [], {}, False)))
    if a.person is not None:
        for k in range(BOOK['people']['count']) if a.person < 0 else [a.person]: print('%02X  %s' % (k, r.person(k)[1].hex(' ')))
    if a.world:
        rows = [r.world_row(y)[0] for y in range(256)]
        with open(a.world, 'wb') as f: f.write(b'P5\n256 256\n127\n' + b''.join(rows))
    if a.font:
        rows = r.font()
        with open(a.font, 'wb') as f: f.write(b'P5\n128 128\n3\n' + b''.join(bytes(x) for x in rows))
    return 0


if __name__ == '__main__': sys.exit(main())
