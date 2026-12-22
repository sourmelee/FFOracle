#!/usr/bin/env python3
"""Read FF5 Android form.bin (battle formations).

Evidence: BattleClass::LoadFormation 97570 (libff5lib.so.c). Layout (HIGH):
  u32 LE bank count (FF5: 1), then count + 1 u32 LE offsets (the last = file size).
  Bank: u16 BE offset table indexed by formation id (0 = no formation), offsets from the bank start.
  Record: u8 flags; s16 (+0xb680); s16 x3 (+0xa82c, +0xa830, +0xa834 = layout kind);
          u8 n; n x (s16 monster, s16 x, s16 y, u8 flags)  (the engine keeps the first 8);
          u8 m; m x (u8 slot 0-3, u8 value, s16 value)    (-> table at +0xb678).
Usage:
  python3 -B tools/ff5_form.py form.bin --check
  python3 -B tools/ff5_form.py form.bin --dump [--limit N]
"""
import argparse
import json
import struct
import sys


def read_record(b, p):
    q = p
    flags = b[q]; q += 1
    a, b1, b2, kind = struct.unpack_from('>4h', b, q); q += 8
    n = b[q]; q += 1
    mons = []
    for _ in range(n):
        mid, x, y = struct.unpack_from('>3h', b, q); f = b[q + 6]; q += 7
        mons.append({'monster': mid, 'x': x, 'y': y, 'flags': f})
    m = b[q]; q += 1
    extra = []
    for _ in range(m):
        slot, v = b[q], b[q + 1]; w = struct.unpack_from('>h', b, q + 2)[0]; q += 4
        extra.append({'slot': slot, 'value': v, 'word': w})
    return {'flags': flags, 'v_b680': a, 'v_a82c': b1, 'v_a830': b2, 'layout': kind, 'monsters': mons, 'party': extra}, q


def file_bytes(source):
    """The bytes of a path, or ``source`` itself when it already is bytes."""
    if isinstance(source, (bytes, bytearray, memoryview)):
        return bytes(source)
    with open(source, 'rb') as f:
        return f.read()


def read(path):
    b = file_bytes(path)
    n = struct.unpack_from('<I', b, 0)[0]
    offs = struct.unpack_from('<%dI' % (n + 1), b, 4)
    banks = []
    for i in range(n):
        st, en = offs[i], offs[i + 1]
        first = next((o for o in (struct.unpack_from('>H', b, st + 2 * k)[0] for k in range(0, 4096)) if o), 0)  # table ends where the first record starts
        cnt = first // 2
        table = list(struct.unpack_from('>%dH' % cnt, b, st))
        starts = sorted(set(o for o in table if o))
        recs, gaps = {}, 0
        for j, o in enumerate(starts):
            r, e = read_record(b, st + o)
            nxt = st + starts[j + 1] if j + 1 < len(starts) else en
            gaps += (nxt - e) != 0
            recs[o] = r
        banks.append({'bank': i, 'ids': cnt, 'records': len(starts), 'gaps': gaps, 'table': table, 'by_offset': recs})
    return {'banks': n, 'size_ok': offs[-1] == len(b), 'data': banks}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file'); ap.add_argument('--check', action='store_true'); ap.add_argument('--dump', action='store_true')
    ap.add_argument('--limit', type=int, default=0)
    a = ap.parse_args()
    f = read(a.file)
    bad = not f['size_ok']
    for bk in f['data']:
        bad += bk['gaps']
        if a.check or not a.dump:
            mons = sum(len(r['monsters']) for r in bk['by_offset'].values())
            print('bank %d: %d formation ids, %d records, %d enemy slots, records not tiling: %d' % (bk['bank'], bk['ids'], bk['records'], mons, bk['gaps']))
        if a.dump:
            for fid, o in enumerate(bk['table']):
                if a.limit and fid >= a.limit:
                    break
                if o:
                    print(json.dumps(dict(id=fid, **bk['by_offset'][o])))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
