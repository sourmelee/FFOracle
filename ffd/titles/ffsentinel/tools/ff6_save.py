#!/usr/bin/env python3
"""Saves of Final Fantasy VI: SNES, PlayStation, Advance and Android. All hold a copy of the SNES work RAM 7E/1600-1FFF.

  python3 -B tools/ff6_save.py FILE [--slot N] [--rom GAME]      show it; with a game (.sfc or .gba) numbers get names
  python3 -B tools/ff6_save.py --states OBB --check              the 215 saves of the developers inside the Android archive

Containers
  SNES          .srm, 0x2000: slots at 0, 0xA00, 0x1400, each 0xA00 bytes, u16 sum of the first 0x9FE bytes at +0x9FE
  Advance       .sav, 0x8000: slots as on the SNES; added data at 0x2000 + 0x400 n and 0x2C00 + 0x400 n; quick save, 0x2400 bytes, at 0x3800
  PlayStation   block of 0x2000 in a card (or a card of 0x20000): title "FF6 FILE", work RAM at +0x200, exclusive or at +0x1FFF
  Android       0x23F50: "FINAL FANTASY VI     mobile     ", u32 version 0x202, +0x44 number of writes, +0x60 CRC-32; five slots of 0x5210 bytes from 0x70:
                CRC-32 of the 0x5200 bytes from +0x10, work RAM (+0x10), added data 1 (+0xA10) and 2 (+0xE10), +0x1210 names (16 x 27 bytes UTF-8 from +4) and
                settings (from +0x204); quick save at 0x19AC0 (same shape, 0x2400 bytes at +0x10); achievements 0x1FED0, dates 0x23F10 (u64 each)
  quick save    0x2400: work RAM, added data 1 (0xA00) and 2 (0xE00), then the state of the map; u16 sum of the first 0x23FE bytes + 11 at the end
"""
import argparse, gzip, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MOBILE = b'FINAL FANTASY VI     mobile     '
EQUIPMENT = ('right hand', 'left hand', 'head', 'body', 'relic 1', 'relic 2')


class Slot:
    """Work RAM 1600-1FFF by name (HIGH: 215 saves of the Android archive agree, among them the map each one names)."""
    def __init__(self, d, added=(b'', b''), title=''): self.d, self.added, self.title = bytes(d), added, title

    def at(self, a, n=1): return int.from_bytes(self.d[a - 0x1600:a - 0x1600 + n], 'little')

    def cut(self, a, n): return self.d[a - 0x1600:a - 0x1600 + n]

    def bits(self, a, n): return [i for i in range(8 * n) if self.d[a - 0x1600 + (i >> 3)] >> (i & 7) & 1]

    def member(self, k):
        a = 0x1600 + 37 * k; w = lambda o: self.at(a + o, 2); p = self.at(0x1850 + k)
        return {'number': self.at(a), 'picture': self.at(a + 1), 'name': self.cut(a + 2, 6), 'level': self.at(a + 8), 'hp': w(9), 'max_hp': w(11) & 0x3FFF, 'max_hp_bonus': w(11) >> 14, 'mp': w(13), 'max_mp': w(15) & 0x3FFF, 'max_mp_bonus': w(15) >> 14,
                'experience': self.at(a + 17, 3), 'status': (self.at(a + 20), self.at(a + 21)), 'commands': tuple(self.cut(a + 22, 4)), 'vigor': self.at(a + 26), 'speed': self.at(a + 27), 'stamina': self.at(a + 28), 'magic': self.at(a + 29), 'esper': self.at(a + 30),
                'equipment': tuple(self.cut(a + 31, 6)), 'party': p & 7, 'place': p >> 3 & 3, 'back_row': p >> 5 & 1, 'available': p >> 6 & 1, 'leads': p >> 7}

    def magic(self, k): return list(self.cut(0x1A6E + 54 * k, 54)) if k < 12 else []

    def items(self):
        """[(number, count)]. Advance and Android: 288 places in added data 1, numbers at +0x10, at +0x130 the counts (7 bits) and 256 more for the number in bit 7 (GetItemID, GetItemCnt)."""
        q = self.added[0]; L = [(q[16 + i] | (q[0x130 + i] & 128) << 1, q[0x130 + i] & 127) for i in range(288)] if q else [(self.at(0x1869 + i), self.at(0x1969 + i)) for i in range(256)]
        return [(v, c) for v, c in L if v != 255 and c]

    @property
    def espers(self): return [i for i in range(32) if self.added[0][i >> 3] >> (i & 7) & 1] if self.added[0] else self.bits(0x1A69, 4)

    @property
    def fields(self):
        g = self.at; w = g(0x1F64, 2)
        return {'gil': g(0x1860, 3), 'time': '%d:%02d:%02d' % tuple(self.cut(0x1863, 3)), 'steps': g(0x1866, 3), 'espers': self.espers, 'party_in_use': g(0x1CF5 if self.added[0] else 0x1A6D), 'morph_supply': g(0x1CF6), 'bushido': self.bits(0x1CF7, 1), 'blitz': self.bits(0x1D28, 1), 'lores': self.bits(0x1D29, 3),
                'rages': self.bits(0x1D2C, 32), 'dances': self.bits(0x1D4C, 1), 'saves': g(0x1DC7), 'battle_flags': self.bits(0x1DC9, 20), 'formations_met': self.bits(0x1DDD, 64), 'chests': self.bits(0x1E40, 48), 'event_flags': self.bits(0x1E80, 0xE0),
                'world_position': (g(0x1F60), g(0x1F61)), 'airship_position': (g(0x1F62), g(0x1F63)), 'map': w & 0x1FF, 'map_bits': w >> 9, 'position': (g(0x1F66), g(0x1F67)), 'song': g(0x1F80), 'variables': struct.unpack('<27H', self.cut(0x1FC2, 54))}


def summed(d): return sum(d[:0x9FE]) & 0xFFFF == struct.unpack_from('<H', d, 0x9FE)[0]


def quick(d, title='quick save'):
    if len(d) != 0x2400: raise ValueError('a quick save has 0x2400 bytes')
    s = Slot(d[:0xA00], (d[0xA00:0xE00], d[0xE00:0x1200]), title); s.sound = sum(d[:0x23FE]) + 11 & 0xFFFF == struct.unpack_from('<H', d, 0x23FE)[0]; return s


def read(d):
    """(kind, [Slot]); every slot has .sound = its checksum is right. Empty slots are left out."""
    out = []
    def add(b, right, title, added=(b'', b'')):
        if any(b): s = Slot(b, added, title); s.sound = right; out.append(s)
    if d[:32] == MOBILE:
        for n in range(6):
            p = 0x70 + 0x5210 * n if n < 5 else 0x19AC0; q = d[p + 16:p + 0x5210]
            if not any(q): continue
            right = zlib.crc32(q) == struct.unpack_from('<I', d, p)[0]
            if n < 5: add(q[:0xA00], right, 'slot %d' % (n + 1), (q[0xA00:0xE00], q[0xE00:0x1200])); e = q[0x1200:]
            else: s = quick(q[:0x2400]); s.sound = right; out.append(s); e = q[0x2400:]
            out[-1].names = [e[4 + 27 * k:31 + 27 * k].split(b'\0')[0].decode('utf-8', 'replace') for k in range(16)]; c = e[0x204:]
            out[-1].settings = {'auto_battle': c[1], 'window': c[0x1DE], 'music_volume': c[0x1DF], 'effect_volume': c[0x1E0], 'gamepad': c[0x1E1]}
        return 'Android', out
    if d[:2] == b'MC' or d[:2] == b'SC':
        for p in range(0, len(d), 0x2000):
            q = d[p:p + 0x2000]
            if q[:2] == b'SC' and len(q) == 0x2000 and 'FF6 FILE' in q[4:0x44].decode('cp932', 'replace').translate({c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}).replace('\u3000', ' '):
                x = 0
                for v in q[0x200:0x1FFF]: x ^= v
                add(q[0x200:0xC00], x == q[0x1FFF], 'block %d' % (p >> 13))
        return 'PlayStation', out
    if len(d) == 0x2400: return 'quick save', [quick(d)]
    big = len(d) >= 0x8000 and d[0x1F00:0x1F10] == b'FINAL FANTASY VI'
    for n in range(3): b = d[0xA00 * n:0xA00 * n + 0xA00]; add(b if n < 2 or not big else b, summed(b), 'slot %d' % (n + 1), (d[0x2000 + 0x400 * n:0x2400 + 0x400 * n], d[0x2C00 + 0x400 * n:0x3000 + 0x400 * n]) if big else (b'', b''))
    if big and any(d[0x3800:0x5C00]): out.append(quick(d[0x3800:0x5C00]))
    return 'Advance' if big else 'SNES', out


def states(obb):
    """The saves of the developers: files of the archive with 0x2400 bytes and no name of their own, [(file, Slot)]."""
    out = []
    for i, e in enumerate(obb.e):
        if e[2] == 0x2400 or e[1] < 0x2400:
            d = obb.read(i)
            if len(d) == 0x2400 and sum(d[:0x23FE]) + 11 & 0xFFFF == struct.unpack_from('<H', d, 0x23FE)[0]: out.append((i, quick(d, 'file %d' % i)))
    return out


def show(s, game=None):
    f = s.fields; name = lambda kind, i: '%d %s' % (i, game.names(kind)[i]) if game and i < len(game.names(kind)) else str(i)
    place = lambda m: '%d %s' % (m, game.names('maps')[m] if 'maps' in game.d['names'] else game.names('places')[game.map_info(m)['place']]) if game and m < game.MAPS else str(m)
    print('%s: checksum %s, %s gil, time %s, %s steps, map %s at %s' % (s.title, 'right' if getattr(s, 'sound', False) else 'WRONG', f['gil'], f['time'], f['steps'], place(f['map']), f['position']))
    for k in range(16):
        m = s.member(k)
        if m['number'] == 255: continue
        known = getattr(s, 'names', None); print('  %2d %-8s L%-2d HP %d/%d MP %d/%d %s%s | Esper %s | %s | %d spells' % (k, known[k] if known and known[k] else 'number %d' % m['number'], m['level'], m['hp'], m['max_hp'], m['mp'], m['max_mp'], 'party %d' % m['party'] if m['party'] else '-',
              ' back row' if m['back_row'] else '', name('espers', m['esper']) if m['esper'] != 255 else '-', ', '.join(name('items', i) for i in m['equipment'] if i != 255) or '-', sum(v == 255 for v in s.magic(k))))
    print('  items: ' + ', '.join('%s x%d' % (name('items', i), c) for i, c in s.items()))
    print('  Espers %d, Lores %d, Rages %d, formations met %d, chests %d, event flags %d' % tuple(len(f[k]) for k in ('espers', 'lores', 'rages', 'formations_met', 'chests', 'event_flags')))


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('file', nargs='?'); A.add_argument('--slot', type=int); A.add_argument('--rom'); A.add_argument('--states'); A.add_argument('--check', action='store_true'); A.add_argument('--number', type=int); a = A.parse_args(); game = None
    if a.rom:
        with open(a.rom, 'rb') as f: big = len(f.read()) > 0x400000
        if big: from ff6_gba import Advance; game = Advance(a.rom)
        else: from ff6_snes_media import Media; game = Media(a.rom)
    if a.states:
        from ff6_android import Obb
        L = states(Obb(a.states)); print('%d saves with a right checksum' % len(L))
        if a.check:
            n = sum(all(m['hp'] <= 9999 and 1 <= m['level'] <= 99 for m in (s.member(k) for k in range(14)) if m['number'] != 255) for _, s in L); print('%d with possible levels and HP' % n)
        if a.number is not None: show(L[a.number][1], game)
    if a.file:
        with open(a.file, 'rb') as f: d = f.read()
        kind, L = read(gzip.decompress(d) if d[:2] == b'\x1f\x8b' else d); print(kind)
        for i, s in enumerate(L):
            if a.slot is None or a.slot == i + 1: show(s, game)
    return 0


if __name__ == '__main__': sys.exit(main())
