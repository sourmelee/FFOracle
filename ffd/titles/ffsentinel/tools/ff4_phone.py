#!/usr/bin/env python3
"""Final Fantasy IV and The After Years for Japanese phones: files and databases.

  python3 -B tools/ff4_phone.py FILE [FILE ...] --files          every file of an archive
  python3 -B tools/ff4_phone.py FILE --table monsters [--row N]  records with field names
  python3 -B tools/ff4_phone.py FILE --names items
  python3 -B tools/ff4_phone.py FILE --check                     every table must end where its file ends; three files of The After Years
                                                                 still have the last bytes of a longer version behind it
  python3 -B tools/ff4_phone.py FILE --extract DIR               all files (keep them out of the repository)

FILE: a dumped scratchpad of the i-mode version (.sp), the program of the S!-appli version (.jar, which holds the
whole game in 42 archives named dXYYSB5), or one of those archives.

Archive, big-endian: u32 checksum, u32 0, u32 size, u32 place of the directory, u32 its packed size, then the files.
S!-appli: every block is u32 unpacked size + zlib. i-mode: every block is a zip with one entry "0"; the scratchpad
holds two archives, the chapter at 25,600 and the scenario at 722,048 (after 64 bytes that the dump adds).
Directory, little-endian: u32 count, then per file u32 name place, name length, block, packed size, place in the
block, size. Names are sorted; one block holds many small files.

Fields are named after the classes of the S!-appli program, which kept its names (docs/games/ff4-phone.md).
Read-only, standard library only. Prints your own files; keep the output out of the repository (clean-room rule).
"""
import argparse, os, re, struct, sys, zipfile, zlib

PACKS = (25600, 722048)


def _inflate(b, at, size, plain):
    if plain:
        d = zlib.decompress(b[at + 4:at + size])
        if len(d) != struct.unpack_from('>I', b, at)[0]: raise ValueError('block at %#x: wrong size' % at)
        return d
    if b[at:at + 4] != b'PK\3\4': raise ValueError('no zip at %#x' % at)
    n, x = struct.unpack_from('<HH', b, at + 26); z = zlib.decompressobj(-15); d = z.decompress(b[at + 30 + n + x:at + size])
    if not z.eof: raise ValueError('block at %#x is cut' % at)
    return d


def archive(b):
    """{name: bytes} of one archive, None when there is none."""
    if len(b) < 20: return None
    _sum, _zero, size, at, packed = struct.unpack_from('>5I', b)
    if not size or size > len(b) or not 20 <= at < size or at + packed > size: return None
    plain = b[at:at + 2] != b'PK'; t = _inflate(b, at, packed, plain); out, blocks = {}, {}
    for i in range(struct.unpack_from('<I', t)[0]):
        name, length, block, n, place, m = struct.unpack_from('<6I', t, 4 + 24 * i)
        if block not in blocks: blocks[block] = _inflate(b, block, n, plain)
        d = blocks[block][place:place + m]
        if len(d) != m: raise ValueError('file %d reaches past its block' % i)
        out[t[name:name + length].decode('cp932')] = d
    return out


def open_file(path):
    """[(name of the archive, {file: bytes})]"""
    with open(path, 'rb') as f: raw = f.read()
    if raw[:2] == b'PK':
        z = zipfile.ZipFile(path); names = sorted(n for n in z.namelist() if re.fullmatch(r'd\d+SB5', n))
        return [(n[1:-3], archive(z.read(n))) for n in names]
    if raw[4:16] == b'\xff' * 12:
        d = raw[64:]; packs = [(n, archive(d[p:])) for n, p in zip(('chapter', 'scenario'), PACKS)]
        return [(n, a) for n, a in packs if a]
    a = archive(raw)
    if a is None: raise ValueError('%s: no archive of Final Fantasy IV for phones' % os.path.basename(path))
    return [(os.path.basename(path), a)]


class Reader:
    def __init__(self, b): self.b, self.p = b, 0

    def _get(self, f, n): v = struct.unpack_from('<' + f, self.b, self.p)[0]; self.p += n; return v

    def u8(self): return self._get('B', 1)
    def i8(self): return self._get('b', 1)
    def i16(self): return self._get('h', 2)
    def u16(self): return self._get('H', 2)
    def i32(self): return self._get('i', 4)
    def u32(self): return self._get('I', 4)

    def text(self):
        n = self.u8(); t = self.b[self.p:self.p + n]; self.p += n; return t.decode('cp932')

    def row(self, fields):
        """fields: words like ``u8:level``; ``u8.4:a,u8>>4:b`` are bit fields of one value, written ``u8:a/4,b/4``."""
        out = {}
        for f in fields.split():
            kind, names = f.split(':')
            if '/' in names:
                v = getattr(self, kind)(); s = 0
                for part in names.split(','):
                    k, w = part.split('/'); out[k] = v >> s & (1 << int(w)) - 1; s += int(w)
            else:
                k, _, n = names.partition('*'); out[k] = [getattr(self, kind)() for _ in range(int(n))] if n else getattr(self, kind)()
        return out


MONSTER = ('text:name u8:level i32:hp i32:exp i32:gil u8:attack_count u8:attack u8:hit u8:defence u8:magic_defence u8:speed_min u8:speed_max u8:magic_power u8:flags '
           'u8:race u8:absorb u8:weak u16:attack_status u16:immune_status u8:drop_chance i16:drops*4 i16:picture u8:palette i16:right i16:left')
ITEM = ('text:name text:info u8:kind i32:price u16:flags u8:field_effect u16:battle_spell/9,use_hit/7 u8:battle_target u8:element u16:status u8:race u8:power u8:hit_or_evade '
        'i8:magic_defence i8:magic_evade i8:strength i8:agility i8:vitality i8:intellect i8:spirit u16:hit_spell/9,hit_spell_chance/7 u8:extra/3,extra_chance/5 '
        'u8:weapon_picture/4,weapon_colour/4 u8:throw_picture/3,throw_colour/5 u8:hit_effect/4,hit_colour/4 u8:sound u32:equip')
SPELL = ('text:name text:help u8:type/4,wait/4 u8:mp u8:hit u8:flags u8:kind/4,hit_kind/4 u8:param_2/4,param_3/4 u8:power u8:power_2 u8:special/5,status_kind/3 u8:element u16:status '
         'i16:special_value u8:target i16:effects*4 u8:hit_palette u8:sound u8:fade/5,fade_kind/3 u8:fade_time u8:flash/5,flash_kind/3 u8:flash_2 u8:flash_3 i16:effect_flags')
LEVEL = 'i8:hp_low i8:hp_high i8:mp_low i8:mp_high i32:exp i8:strength i8:agility i8:vitality i8:intellect i8:spirit i16:spells*2'
MEMBER = ('text:name i8:job i8:commands*5 i8:magic*3 i8:hand i8:level i8:level_cap i16:hp i16:mp i16:equipment*5 u8:face u8:face_palette u8:figure u8:figure_palette '
          'u8:frog_palette u8:flags i8:downloads*2')


ABILITY = 'text:name text:help i8:wait i8:pose u16:status u32:weapons u32:target i8:start i8:action i8:moon_up i8:moon_up_share i8:moon_down i8:moon_down_share'


def _counted(b, fields):
    r = Reader(b); n = r.i16(); return [r.row(fields) for _ in range(n)], r


def monsters(a): return _counted(a['ene/monster.dat'], MONSTER)
def after_years(a):
    """The After Years has 40 members where Final Fantasy IV has 15; the level file tells."""
    return len(packed(a['fld/level.dat'])[0]) == 40


def items(a): return _counted(a['item.dat'], ITEM + (' u8:equip_high' if after_years(a) else ''))
def spells(a): return _counted(a['magic.dat'], SPELL)


def abilities(a): return _counted(a['abirity.dat'], ABILITY)


def packed(b, big=False):
    """The parts of a pack file: u16 groups, u16 parts of each group, then places (one more than parts)."""
    e = '>' if big else '<'; g = struct.unpack_from(e + 'H', b)[0]; sizes = struct.unpack_from('%s%dH' % (e, g), b, 2); n = sum(sizes)
    at = struct.unpack_from('%s%dI' % (e, n + 1), b, 2 + 2 * g); out, k = [], 0
    for s in sizes: out.append([b[at[k + i]:at[k + i + 1]] for i in range(s)]); k += s
    return out


def levels(a):
    out = []; r = None
    for who, b in enumerate(packed(a['fld/level.dat'])[0]):
        r = Reader(b); out += [{'who': who, 'level': i + 1, **r.row(LEVEL)} for i in range(99)]
        if r.p != len(b): raise ValueError('level table of member %d' % who)
    return out, r


def members(a):
    r = Reader(a['start.dat']); r.u8(); r.text(); return [r.row(MEMBER.replace('magic*3', 'magic*2') if after_years(a) else MEMBER) for _ in range(40 if after_years(a) else 15)], r


TABLES = {'monsters': monsters, 'items': items, 'spells': spells, 'levels': levels, 'members': members, 'abilities': abilities}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='+'); ap.add_argument('--files', dest='listing', action='store_true'); ap.add_argument('--table', choices=TABLES); ap.add_argument('--row', type=int)
    ap.add_argument('--names', choices=[t for t in TABLES if t != 'levels']); ap.add_argument('--check', action='store_true'); ap.add_argument('--extract')
    q = ap.parse_args(); bad = 0
    for path in q.files:
        for name, a in open_file(path):
            if q.listing: print('== %s, %s: %d files' % (os.path.basename(path), name, len(a))); [print('%8d %s' % (len(v), k)) for k, v in a.items()]
            if q.extract:
                for k, v in a.items():
                    if '..' in k.split('/') or k.startswith('/'): raise ValueError('file name ' + k)
                    p = os.path.join(q.extract, name, *k.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, 'wb') as f: f.write(v)
            if q.table and name in ('000', 'chapter'):
                for i, row in enumerate(TABLES[q.table](a)[0]):
                    if q.row in (None, i): print(i, ' '.join('%s=%s' % kv for kv in row.items()))
            if q.names and name in ('000', 'chapter'):
                for i, row in enumerate(TABLES[q.names](a)[0]): print(i, row['name'])
            if q.check:
                for t, f in TABLES.items():
                    if name not in ('000', 'chapter'): continue
                    try:
                        rows, r = f(a); left = r.b[r.p:]; ok = not left or r.b[r.p - len(left):r.p] == left or t == 'members' and len(left) == 6
                        print('%s %-9s %4d rows%s' % ('ok  ' if ok else 'FAIL', t, len(rows), ', then %d bytes: %s' % (len(left), left.hex(' ')) if left else '')); bad += not ok
                    except Exception as e: print('FAIL', t, repr(e)); bad += 1
                print('ok   %s, %s: %d files' % (os.path.basename(path), name, len(a)))
    return bad


if __name__ == '__main__':
    try: sys.exit(1 if main() else 0)
    except BrokenPipeError: sys.exit(0)
