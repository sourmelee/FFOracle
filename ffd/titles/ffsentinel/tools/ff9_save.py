#!/usr/bin/env python3
"""Read saved games of Final Fantasy IX for PlayStation: a memory card or one saved file.

  python3 -B tools/ff9_save.py CARD [--disc DISC]          every saved game on the card; names of items, places and cards need the disc
  python3 -B tools/ff9_save.py CARD --memory               the 2,048 bytes that scripts keep, those that are not 0
  python3 -B tools/ff9_save.py --disc DISC --bench [50]    the menu's own routine writes made-up games, this reader reads them

CARD: 131,072 bytes (.mcr, .mcd, .bin), also with the heads of .gme and .vmp, or one file of 8,192 bytes (.mcs, .psv). Layout: docs/games/ff9-psx-saves.md; read from menu 0/57
(801F95E4 writes, 801F9804 reads). Read-only.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_cards as C
import ff9_rules as R
import ff9_text as T

BLOCK, SIZE = 0x2000, 0x1400
NAME = b'BASLUS-01251'
PREVIEW = dict(mark=(0x100, 'I'), disc=(0x104, 'B'), level=(0x105, 'B'), time=(0x12C, 'I'), gil=(0x130, 'I'), marked=(0x174, 'I'), saves=(0x178, 'I'), last=(0x17C, 'B'))
FIELDS = dict(head=(0x180, '2B'), field=(0x1A0, 'h'), world=(0x1A2, 'h'), counter=(0x1A4, 'h'), song=(0x1A6, 'h'), other=(0x1A8, '2h'), memory=(0x1C0, '2048B'), dice=(0x9C0, 'I'), party=(0xEE0, '4B'), word_514=(0xEE4, 'H'), word_516=(0xEE6, 'H'), gil=(0xEE8, 'I'),
              frogs=(0xEEC, 'H'), thefts=(0xEEE, 'H'), dragons=(0xEF0, 'H'), settings=(0xF08, 'I'), buttons=(0xF0C, '16B'), setting=(0xF1C, 'B'), items=(0xF20, '512B'), keys=(0x1120, '64B'), marks=(0x1160, '2I'), won=(0x1178, 'H'), lost=(0x117A, 'H'), drawn=(0x117C, 'H'),
              cards=(0x117E, '630B'), tail=(0x13F4, '2H'), sum=(0x13FE, 'H'))
CHARACTERS, RECORD = 0x9D0, 0x90
DISCS = {1: 1, 2: 2, 4: 3, 8: 4}


def crc(b):
    """CRC-16 with 8408, begun with FFFF (801F973C)."""
    c = 0xFFFF
    for x in b:
        c ^= x
        for _ in range(8): c = c >> 1 ^ (0x8408 if c & 1 else 0)
    return c


class Saved:
    def __init__(self, block, name=''):
        self.b = b = block; self.name = name; get = lambda at, f: (lambda v: v if len(v) > 1 else v[0])(struct.unpack_from('<' + f, b, at))
        self.preview = {n: get(*q) for n, q in PREVIEW.items()}; self.v = {n: get(*q) for n, q in FIELDS.items()}

    @property
    def good(self): return self.v['sum'] == crc(self.b[:0x13FE])

    def character(self, i): return R.Character(self.b[CHARACTERS + RECORD * i:CHARACTERS + RECORD * (i + 1)])
    def called(self, i): return T.words(self.b, CHARACTERS + RECORD * i, CHARACTERS + RECORD * i + 10)

    @property
    def title(self): return self.b[4:0x44].split(b'\0')[0].decode('shift_jis', 'replace')
    @property
    def place(self): return T.words(self.b, 0x110, 0x12C)
    @property
    def leader(self): return T.words(self.b, 0x106, 0x110)
    @property
    def shown(self): return [(T.words(self.b, a + 2, a + 12), self.b[a + 12]) for a in range(0x134, 0x174, 16) if self.b[a]]
    @property
    def progress(self): return struct.unpack_from('<H', self.b, 0x1C0)[0]
    @property
    def items(self): q = self.v['items']; return [(q[i], q[i + 1]) for i in range(0, 512, 2) if q[i + 1]]
    @property
    def keys(self): return [i for i in range(256) if self.v['keys'][i >> 2] >> 2 * (i & 3) & 1]
    @property
    def cards(self): q = self.v['cards']; return [C.Card(*q[i:i + 6]) for i in range(0, 630, 6) if q[i] != 0xFF]


def card(b):
    """[(name, block)] of the saved games of Final Fantasy IX in a file."""
    for head in (0, 0x40, 0x80, 0xF40, 0x84):
        c = b[head:]
        if c[:2] == b'MC' and len(c) >= 0x20000:
            out = []
            for k in range(1, 16):
                e = c[128 * k:128 * k + 128]
                if e[0] == 0x51 and e[10:22].startswith(b'BA') and b'012' in e[10:30]: out.append((e[10:30].split(b'\0')[0].decode('ascii', 'replace'), c[BLOCK * k:BLOCK * (k + 1)]))
            return out
        if c[:2] == b'SC' and len(c) >= SIZE: return [('', c[:BLOCK])]
    raise ValueError('neither a memory card nor a saved file')


def bench(disc, cases, seed=3):
    """The menu writes made-up games into its own buffer; [(what, got, wanted)] where the reader sees something else."""
    from r3000 import Machine
    m = Machine(); m.load(0x80010000, disc.program()); m.load(0x801EDF00, disc.read(0, 57)); m.r[28] = 0x80070514; G, S, name, rng, bad = 0x80140000, 0x80141000, 0x80150000, random.Random(seed), []; w = lambda a, v, n=4: m._put(a, n, v)
    m.hooks.update({0x801F79F4: lambda m: 1, 0x8004AE00: lambda m: 0, 0x8001D898: lambda m: (m.write(m.r[4], bytes([m.r[5] & 255]) * m.r[6]), m.r[4])[1], 0x80015C28: lambda m: (m.write(m.r[4], m.bytes(m.r[5], m.r[6])), m.r[4])[1], 0x80035774: lambda m: name, 0x8002BCC0: lambda m: m.bytes(m.r[4], 64).index(0xFF) + 1})
    for case in range(cases):
        junk = lambda n: bytes(rng.randrange(256) for _ in range(n)); w(0x8006794C, G); m.write(G, junk(0x40)); w(G + 0x1C, S); m.write(S, junk(0x900)); w(S + 0x80C, name); m.write(name, bytes([0x21, 0x31, 0x32, 0xFF])); time = rng.randrange(100 * 216000); party = rng.sample(range(9), rng.randrange(1, 5))
        for i in range(4): w(S + 0x54C + 4 * i, S + 0x3C + RECORD * party[i] if i < len(party) else 0)
        for i in range(9): a = S + 0x3C + RECORD * i; m.write(a, bytes([0x10 + i, 0x31, 0xFF])); w(a + 0x34, i | rng.getrandbits(28) << 4)
        m.write(0x8007AEF0, junk(2048)); m.write(0x80083248, junk(640)); m.hooks[0x80024030] = lambda m: time; w(0x801FB1AB, rng.randrange(15), 1); m.call(0x801F95E4); s = Saved(m.bytes(0x801FCB00, SIZE)); hours, minutes = time // 216000, time // 3600 % 60
        progress, = struct.unpack('<H', m.bytes(0x8007AEF0, 2)); disc_of = 1 if progress < 3900 else 2 if progress < 6990 else 4 if progress < 10995 else 8; wide = lambda t: t.translate({0xFF10 + i: 48 + i for i in range(10)})
        want = dict(good=True, time=time, memory=tuple(m.bytes(0x8007AEF0, 2048)), party=tuple(party + [9] * (4 - len(party))), gil=m._get(S + 0x560, 4), items=tuple(m.bytes(S + 0x574, 512)), keys=tuple(m.bytes(S + 0x774, 64)), cards=tuple(m.bytes(0x8008324E, 630)), disc=disc_of,
                    characters=[m.bytes(S + 0x3C + RECORD * i, RECORD) for i in range(9)], field=struct.unpack('<h', m.bytes(S + 12, 2))[0], clock='%02d:%02d' % (hours, minutes), names=[T.words(bytes([0x10 + p, 0x31])) for p in party], place=T.words(bytes([0x21, 0x31, 0x32])))
        got = dict(good=s.good, time=s.preview['time'], disc=s.preview['disc'], characters=[s.b[CHARACTERS + RECORD * i:CHARACTERS + RECORD * (i + 1)] for i in range(9)], clock=wide(s.title)[11:16].replace('\uff1a', ':'), names=[n for n, _l in s.shown], place=s.place, **{k: s.v[k] for k in ('memory', 'party', 'gil', 'items', 'keys', 'cards', 'field')})
        bad += [(k, got[k], v) for k, v in want.items() if got[k] != v]
    return bad


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('card', nargs='?'); a.add_argument('--disc'); a.add_argument('--memory', action='store_true'); a.add_argument('--bench', type=int, nargs='?', const=50); a = a.parse_args()
    import ff9_psx as X
    disc = X.Disc(a.disc) if a.disc else None
    if a.bench: bad = bench(disc, a.bench); print('%d games written by the menu, %d differences %s' % (a.bench, len(bad), [(k, str(g)[:80], str(v)[:80]) for k, g, v in bad[:4]])); return 1 if bad else 0
    items = titles = None
    if disc:
        import ff9_tables as Q
        t = Q.Tables(disc); items = [r['name'] for r in t.rows('items')]; titles = C.names(disc)
    for name, b in card(open(a.card, 'rb').read()):
        s = Saved(b, name); p = s.preview; print('%s %s: %s, disc %s, %s, %d gil, saved %d times; progress %d, field %d%s' % (name, s.title, s.place, DISCS.get(p['disc'], p['disc']), ', '.join('%s %d' % q for q in s.shown), p['gil'], p['saves'], s.progress, s.v['field'], '' if s.good else '; THE SUM IS WRONG'))
        for i in range(9): m = s.character(i); print('  %-10s level %2d, HP %d of %d, MP %d of %d, experience %d' % (s.called(i), m.level, m.hp, m.hp_max, m.mp, m.mp_max, m.experience))
        print('  items:', ', '.join('%s %d' % (items[i] if items else i, n) for i, n in s.items)); print('  key items:', ' '.join(map(str, s.keys))); print('  cards: %d; games won %d, lost %d, drawn %d; %s' % (len(s.cards), s.v['won'], s.v['lost'], s.v['drawn'], ', '.join(titles[c.number] if titles else str(c.number) for c in s.cards)))
        if a.memory: print('  kept:', ' '.join('%X=%02X' % (i, v) for i, v in enumerate(s.v['memory']) if v))


if __name__ == '__main__': sys.exit(main())
