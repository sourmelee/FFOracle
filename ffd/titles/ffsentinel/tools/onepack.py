#!/usr/bin/env python3
"""Read Square Enix "OnePack" OBB archives (FF5 Android, FFD Android).

Layout (HIGH; MtxFileManager::CreateFileTable_ModeOnePack; FFOracle docs/formats):
  bytes 0-3   plain, ignored by the engine
  bytes 4-    XOR 0x14
  after XOR:  [4] ignored u32, [8] chunk count n, [12] n+1 chunk offsets (u32 LE)
  bytes past the last chunk: FF5 has 16 (raw, not read by the table code; unknown), FFD none
  chunk 0 = file table: 'FFDL', version, info_size, info_size + string bytes,
            file count, then 24-byte records
            (name offset, stored size, size, chunk, offset in chunk, high word),
            then names (u8 length + bytes + 0).

Read-only. Usage:
  python3 -B tools/onepack.py OBB --list
  python3 -B tools/onepack.py OBB --extract OUTDIR [--skip-media] [--skip-ext .x,.y] [--only NAME ...]
Names are given as stored (FF5 stores almost everything as .dat; see media_kind for the content).
  python3 -B tools/onepack.py OBB --summary
"""
import argparse
import os
import struct
import sys


def _xor(b):
    """Undo the XOR 0x14 layer on bytes 4.. (bytes 0-3 stay)."""
    return b[:4] + b[4:].translate(bytes(x ^ 0x14 for x in range(256)))


def read(path):
    """Return (header dict, list of entries, decrypted bytes). Raises ValueError on a bad layout."""
    with open(path, 'rb') as fh:
        raw = fh.read()
    b = _xor(raw)
    n = struct.unpack_from('<I', b, 8)[0]
    if not 0 < n < 1 << 16:
        raise ValueError('chunk count %d out of range' % n)
    offs = struct.unpack_from('<%dI' % (n + 1), b, 12)
    if offs[-1] > len(b):
        raise ValueError('last chunk offset %d past file size %d' % (offs[-1], len(b)))
    trailer = raw[offs[-1]:]  # FF5: 16 bytes the file table never reaches (unknown)
    fat = offs[0]
    magic, ver, info, strend, count = struct.unpack_from('<4sIIII', b, fat)
    if magic != b'FFDL' or info != 20 + 24 * count:
        raise ValueError('bad file table: %r info=%d count=%d' % (magic, info, count))
    out = []
    sb = fat + info
    for i in range(count):
        no, cs, us, ch, do, hi = struct.unpack_from('<6I', b, fat + 20 + 24 * i)
        ln = b[sb + no]
        name = b[sb + no + 1: sb + no + 1 + ln].decode('ascii')
        if b[sb + no + 1 + ln] != 0:
            raise ValueError('name %d not terminated' % i)
        start = offs[ch] + do
        if not (1 <= ch <= n and start + us <= offs[ch + 1] and cs == us and hi == 0):
            raise ValueError('entry %d (%s) outside its chunk or compressed' % (i, name))
        out.append({'name': name, 'size': us, 'chunk': ch, 'start': start})
    head = {'chunks': n, 'version': ver, 'files': count, 'strings_end': strend, 'table_at': fat,
            'trailer': trailer.hex()}
    return head, out, b


def media_kind(head):
    """Name the media wrapper a payload starts with, or None. Stored names are mostly .dat whatever the content."""
    if head[:8] == b'\x89PNG\r\n\x1a\n':
        return 'png'
    if head[:4] == b'OggS':
        return 'ogg'
    if head[:3] in (b'INP', b'ICP') and head[3] in (0, 1, 2):
        return head[:3].decode().lower()  # flag 2 appears in FF5 only (btlbg, mcw); FFD uses 0/1
    if head[:4] == b'mtxs':
        return 'mtxs'
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('obb')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--summary', action='store_true')
    ap.add_argument('--extract', metavar='OUTDIR')
    ap.add_argument('--skip-ext', default='', help='comma list of extensions not to write, e.g. .png,.ogg')
    ap.add_argument('--only', nargs='*', help='write only these names')
    ap.add_argument('--skip-media', action='store_true', help='do not write PNG, Ogg, INP or mtxs payloads')
    a = ap.parse_args()
    head, ents, b = read(a.obb)
    if a.list:
        for e in ents:
            print('%-40s %10d chunk %3d @ %d' % (e['name'], e['size'], e['chunk'], e['start']))
    if a.summary or not (a.list or a.extract):
        used = sum(e['size'] for e in ents)
        print(head, 'payload bytes', used)
    if a.extract:
        skip = tuple(x for x in a.skip_ext.split(',') if x)
        os.makedirs(a.extract, exist_ok=True)
        w = 0
        for e in ents:
            if (a.only and e['name'] not in a.only) or (skip and e['name'].endswith(skip)):
                continue
            if a.skip_media and media_kind(b[e['start']:e['start'] + 16]):
                continue
            p = os.path.join(a.extract, e['name'])
            os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
            with open(p, 'wb') as f:
                f.write(b[e['start']:e['start'] + e['size']])
            w += 1
        print('wrote', w, 'files to', a.extract)


if __name__ == '__main__':
    sys.exit(main())
