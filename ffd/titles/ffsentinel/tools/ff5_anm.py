#!/usr/bin/env python3
"""Read FF5 Android animation and effect archives.

Files: field_anm.dat, feanm.dat, sysanm.dat, btlanm_sp.dat (MtxAnmData records), btlefc_sp.dat, feefc.dat (MtxEfcData).
Evidence (libff5lib.so.c): MtxAnmData::SetData 62624, Draw 62676, CalcLoopFrame 62826, CalcFrameIndex 62865;
MtxEfcData::SetData 65088, SetKeyViewParam 65390. The record layouts are FFD's (FFOracle effects.md 1.1, 4.1).

Archive: u32 LE count, count + 1 u32 LE offsets (last = file size). field_anm / feanm / sysanm entries are records;
btlanm_sp / btlefc_sp entries are banks (i32 count, count i32 offsets from the bank start, then records).
Animation record, six i32 section offsets from the record start:
  0 header: i32 animations, i16 sprites, i16 images, images x (i16 group, i16 entry)
  1 sprites 10 B: image, u, v, w, h      2 animations 16 B: keys, first key, loops, first loop (i32)
  3 loops 6 B: start, end, limit         4 keys 8 B: duration i16, parts i16, first part i32
  5 parts 20 B: sprite, x, y, 2 unread, orientation (i16), colour ABGR, rotation f32
Effect record, 24 i32 section offsets (strides in EFC).

Usage:
  python3 -B tools/ff5_anm.py FILE --check
  python3 -B tools/ff5_anm.py FILE --dump ENTRY [RECORD]
"""
import argparse
import json
import os
import struct
import sys

EFC = {1: 16, 2: 10, 3: 6, 4: 6, 6: 24, 8: 16, 9: 16, 10: 20, 12: 24, 13: 4, 14: 12, 15: 12, 16: 8, 17: 12, 18: 16,
       19: 4, 20: 8, 22: 2}


def archive(b, at=0):
    n = struct.unpack_from('<i', b, at)[0]
    return [at + o for o in struct.unpack_from('<%di' % n, b, at + 4)]


def spans(starts, end):
    s = sorted(set(starts))
    nxt = {a: (s[i + 1] if i + 1 < len(s) else end) for i, a in enumerate(s)}
    return [(a, nxt[a]) for a in starts]


def read_anm(b, p, end):
    """Return (record, list of problems)."""
    sec = [p + o for o in struct.unpack_from('<6i', b, p)]
    na, ns, ni = struct.unpack_from('<ihh', b, sec[0])
    imgs = [struct.unpack_from('<hh', b, sec[0] + 8 + 4 * i) for i in range(ni)]
    sprites = [struct.unpack_from('<5h', b, sec[1] + 10 * i) for i in range(ns)]
    anims = [struct.unpack_from('<4i', b, sec[2] + 16 * i) for i in range(na)]
    nl = max([a[3] + a[2] for a in anims if a[2]] or [0])
    nk = max([a[1] + a[0] for a in anims if a[0]] or [0])
    loops = [struct.unpack_from('<3h', b, sec[3] + 6 * i) for i in range(nl)]
    keys = [struct.unpack_from('<hhi', b, sec[4] + 8 * i) for i in range(nk)]
    np = max([k[2] + k[1] for k in keys if k[1]] or [0])
    parts = [struct.unpack_from('<6h4Bf', b, sec[5] + 20 * i) for i in range(np)]
    bad, notes = [], []
    want = [8 + 4 * ni, 10 * ns, 16 * na, 6 * nl, 8 * nk, 20 * np]
    for i in range(6):
        lim = sec[i + 1] if i < 5 else end
        gap = lim - (sec[i] + want[i])
        if i == 3 and gap == -6:
            notes.append('one animation counts a loop that is not stored (the engine reads the first key bytes)')
        elif not 0 <= gap < 4:
            bad.append('section %d leaves %d' % (i, gap))
        elif any(b[sec[i] + want[i]:lim]):
            bad.append('section %d alignment bytes not zero' % i)
    oob = sum(1 for q in parts if not -1 <= q[0] < max(ns, 1))
    if oob:
        notes.append('%d parts name a sprite past the table (Draw skips them)' % oob)
    return {'notes': notes, 'images': imgs, 'sprites': sprites, 'animations': anims, 'loops': loops, 'keys': keys, 'parts': parts}, bad


def read_efc(b, p, end):
    off = struct.unpack_from('<24i', b, p)
    sec = [p + o for o in off]
    dur, nlay = struct.unpack_from('<2i', b, sec[0])
    bad = []
    if list(off) != sorted(off):
        bad.append('sections out of order')
    size = [(sec[i + 1] if i < 23 else end) - sec[i] for i in range(24)]
    for i, st in EFC.items():
        if size[i] % st >= 4 or (size[i] % st and st % 4 == 0):
            bad.append('section %d: %d bytes, stride %d' % (i, size[i], st))
    layers = [struct.unpack_from('<8h', b, sec[1] + 16 * i) for i in range(nlay)]
    ntr = max([l[5] + l[4] for l in layers if l[4]] or [0])
    tracks = [struct.unpack_from('<5h', b, sec[2] + 10 * i) for i in range(ntr)]
    nk = max([t[2] + t[1] for t in tracks if t[1]] or [0])
    if not 0 <= size[1] - 16 * nlay < 4 or not 0 <= size[2] - 10 * ntr < 4 or not 0 <= size[3] - 6 * nk < 4:
        bad.append('layers/tracks/keys do not fill their sections: %s' % [size[1] - 16 * nlay, size[2] - 10 * ntr, size[3] - 6 * nk])
    var = struct.unpack_from('<i', b, sec[23])[0]
    return {'duration': dur, 'layers': layers, 'tracks': tracks, 'keys': nk, 'variants': var, 'sizes': size}, bad


def file_bytes(source):
    """The bytes of a path, or ``source`` itself when it already is bytes."""
    if isinstance(source, (bytes, bytearray, memoryview)):
        return bytes(source)
    with open(source, 'rb') as f:
        return f.read()


def load(path, name=None):
    """``name`` (the file name) tells animation from effect archives; needed when ``path`` is bytes."""
    b = file_bytes(path)
    name = name or os.path.basename(path)
    rd = read_efc if 'efc' in name else read_anm
    ents = spans(archive(b), len(b))
    out = []
    for a, e in ents:
        if name.startswith('btl') or name.startswith('feefc'):
            recs = spans(archive(b, a), e) if e > a else []
        else:
            recs = [(a, e)]
        out.append([rd(b, x, y) if y > x else ({}, []) for x, y in recs])
    return {'size_ok': struct.unpack_from('<i', b, 4 + 4 * len(ents))[0] == len(b), 'entries': out}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--dump', nargs='+', type=int)
    a = ap.parse_args()
    r = load(a.file)
    if a.dump:
        rec = r['entries'][a.dump[0]][a.dump[1] if len(a.dump) > 1 else 0]
        print(json.dumps(rec[0], indent=0))
        return 0
    probs = [(i, j, p) for i, e in enumerate(r['entries']) for j, x in enumerate(e) for p in x[1]]
    print(os.path.basename(a.file), 'entries', len(r['entries']), 'records', sum(1 for e in r['entries'] for x in e if x[0]),
          'per entry', [len(e) for e in r['entries']][:12], 'size ok', r['size_ok'], 'problems', len(probs))
    for i, e in enumerate(r['entries']):
        for j, x in enumerate(e):
            for n in x[0].get('notes', []):
                print('    retail quirk: entry %d record %d: %s' % (i, j, n))
    for x in probs[:10]:
        print('   ', x)
    return 1 if probs or not r['size_ok'] else 0


if __name__ == '__main__':
    sys.exit(main())
