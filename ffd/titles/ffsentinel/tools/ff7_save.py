#!/usr/bin/env python3
"""Read saved games of Final Fantasy VII for PlayStation: a memory card, one saved file, or what a new game begins with.

  python3 -B tools/ff7_save.py CARD [--disc DISC]       # every saved game on the card; names need the disc
  python3 -B tools/ff7_save.py --disc DISC --new        # what a new game begins with
  python3 -B tools/ff7_save.py CARD --memory            # the 1,280 bytes that fields keep, those that are not 0
  python3 -B tools/ff7_save.py --selftest

CARD: 131,072 bytes (.mcr, .mcd, .bin), also with the heads of .gme and .vmp, or one file of 8,192 bytes (.mcs, .psv). Layout: schemas/ff7_psx.json,
part "save"; read from SAVEMENU.MNU (801D2408 writes it, 801D1950 makes the sum) and from the routines that use the values.
Read-only.
"""
import argparse, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F
SCHEMA = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'schemas', 'ff7_psx.json'), encoding='utf-8'))['save']
BLOCK = 0x2000


def crc(b):
    """CRC-16 with 1021, begun with FFFF, turned over at the end (801D1950)."""
    c = 0xFFFF
    for x in b:
        c ^= x << 8
        for _ in range(8): c = (c << 1 ^ (0x1021 if c & 0x8000 else 0)) & 0xFFFF
    return ~c & 0xFFFF


class Saved:
    def __init__(self, block, name=''):
        at = int(SCHEMA['at'], 16); self.name, self.b = name, block[at:at + SCHEMA['record']]; self.v = {f['name']: F.Game.number(self.b, f) for f in SCHEMA['fields']}

    @property
    def good(self): return self.v['sum'] == crc(self.b[4:4 + 0x10F0])

    def character(self, i):
        m = SCHEMA['character']; at = int(SCHEMA['characters_at'], 16) + m['record'] * i; r = self.b[at:at + m['record']]; return {f['name']: F.Game.number(r, f) for f in m['fields']}

    @property
    def characters(self): return [self.character(i) for i in range(9)]

    @property
    def items(self): return [(x & 511, x >> 9) for x in self.v['items'] if x != 0xFFFF]

    @property
    def materia(self): return [(x & 255, x >> 8) for x in self.v['materia'] if x != 0xFFFFFFFF]


def card(b):
    """[(name, block)] of the saved games of Final Fantasy VII in a file."""
    for head in (0, 0x40, 0x80, 0xF40, 0x84):
        c = b[head:]
        if c[:2] == b'MC' and len(c) >= 0x20000:
            out = []
            for k in range(1, 16):
                e = c[128 * k:128 * k + 128]
                if e[0] == 0x51 and b'FF7-S' in e[10:30]: out.append((e[10:30].split(b'\0')[0].decode('ascii', 'replace'), c[BLOCK * k:BLOCK * (k + 1)]))
            return out
        if c[:2] == b'SC' and len(c) >= BLOCK: return [('', c[:BLOCK])]
    raise ValueError('neither a memory card nor a saved file')


def new_game(g):
    """A block as a new game would write it: section 3 of the kernel stands from the characters on."""
    b = bytearray(BLOCK); at = 0x200 + int(SCHEMA['characters_at'], 16); k = g.kernel[3]; b[at:at + len(k)] = k; b[0x200:0x202] = struct.pack('<H', crc(b[0x204:0x204 + 0x10F0])); return bytes(b)


def show(s, g=None, memory=False):
    v = s.v; name = lambda kind, i: (g.names(kind)[i] if g and i < len(g.names(kind)) else '#%d' % i); held = lambda x: '%s (%s AP)' % (name('materia', x & 255), 'most' if x >> 8 == 0xFFFFFF else x >> 8)
    print('%s: sum %s; %d:%02d:%02d, %d gil, %s' % (s.name or 'saved game', 'right' if s.good else 'WRONG', v['seconds'] // 3600, v['seconds'] // 60 % 60, v['seconds'] % 60, v['gil'], 'field %d' % v['field'] if v['mode'] != 3 else 'world map'))
    print('  party: ' + ', '.join(F.CHARACTERS[x] for x in v['party'] if x < 11))
    for m in s.characters:
        if m['who'] > 10 or not m['level']: continue
        print('  %-11s "%s" level %d, HP %d/%d, MP %d/%d, experience %d, limit level %d, beaten %d; %s, %s%s' % (F.CHARACTERS[m['who']], F.letters(bytes(m['name']), 0, 12)[0], m['level'], m['hp'], m['hp_max'], m['mp'], m['mp_max'], m['experience'], m['limit_level'], m['kills'],
              name('weapons', m['weapon']), name('armour', m['armour']), ', ' + name('accessories', m['accessory']) if m['accessory'] != 255 else ''))
        x = [held(x) for x in m['weapon_materia'] + m['armour_materia'] if x != 0xFFFFFFFF]
        if x: print('              ' + ', '.join(x))
    if s.items: print('  items: ' + ', '.join('%s x %d' % (name('all_items', i), n) for i, n in s.items))
    if s.materia: print('  Materia: ' + ', '.join(held(i | n << 8) for i, n in s.materia))
    if memory: print('  memory: ' + ' '.join('%d:%d' % (i, x) for i, x in enumerate(v['memory']) if x))


def selftest():
    assert crc(b'123456789') == ~0x29B1 & 0xFFFF
    b = bytearray(BLOCK); b[:2] = b'SC'; b[0x200 + 0xB7C:0x200 + 0xB80] = struct.pack('<I', 1234); b[0x200:0x202] = struct.pack('<H', crc(b[0x204:0x204 + 0x10F0]))
    c = bytearray(0x20000); c[:2] = b'MC'; c[128] = 0x51; c[138:138 + 19] = b'BASCUS-94163FF7-S01'; c[BLOCK:2 * BLOCK] = b; got = card(bytes(c)); assert len(got) == 1
    s = Saved(got[0][1]); assert s.good and s.v['gil'] == 1234; b[0x900] ^= 1; assert not Saved(bytes(b)).good
    f = SCHEMA['fields']; w = lambda x: int(x['type'].split('*')[0][1:]) // 8 * int((x['type'].split('*') + ['1'])[1])
    for p, q in zip(f, f[1:]): assert p['at'] + w(p) <= q['at'], (p['name'], q['name'])
    m = SCHEMA['character']['fields']; assert sum(w(x) for x in m) == 132; print('ok')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('card', nargs='?'); ap.add_argument('--disc'); ap.add_argument('--new', action='store_true')
    ap.add_argument('--memory', action='store_true'); ap.add_argument('--selftest', action='store_true'); a = ap.parse_args()
    if a.selftest: return selftest()
    g = F.Game(a.disc) if a.disc else None
    if a.new: return show(Saved(new_game(g), 'a new game'), g, a.memory)
    found = card(open(a.card, 'rb').read())
    for name, b in found: show(Saved(b, name), g, a.memory)
    if not found: print('no saved game of Final Fantasy VII here')


if __name__ == '__main__': main()
