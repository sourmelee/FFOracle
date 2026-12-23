#!/usr/bin/env python3
"""Read-only reader for the FFVI Android expansion file (signature XBB 01).

  python3 ff6_obb.py census  FILE.obb            count types, verify every checksum available
  python3 ff6_obb.py list    FILE.obb            index, offset, size, name hash, type
  python3 ff6_obb.py extract FILE.obb INDEX OUT  one entry (XOR removed; --gunzip to inflate)

Standard library only. Nothing is written except the OUT file you name.

Container (from the supplied 21701 file):
  0x00  "XBB" 01, u16 LE entry count at +4
  0x20  count * 16 bytes: u32 LE offset, u32 LE size, u32 zero, u32 name hash
  then  count * 8 bytes: u32 hash (sorted), u32 entry index
Obfuscation (HIGH: PNG chunk CRCs and gzip CRC+length of the decoded entries):
  every payload is XORed, 32-bit little endian words, with x0 = 0xE13DE295,
  x(n+1) = 0x012FCF0A * x(n) + 0x00BA53A7 mod 2^32. The multiplier is even, so
  the stream freezes at 0x7BB3F6D1 after 32 words. Each trailing 1-3 byte
  (size % 4) is XORed with the top byte of the state, which advances once per
  tail byte (0x7B once frozen; entries 639 and 963 prove the short case).
The generator was solved from the known first 16 bytes of a PNG. The hash function of the
names came later from the library: tools/ff6_android.py names 4,629 of the 4,881 entries.
"""
import argparse, collections, gzip, struct, sys, zlib

SEED, MUL, ADD, WORDS = 0xE13DE295, 0x012FCF0A, 0x00BA53A7, 64


def prefix():
    out, v = [], SEED
    for _ in range(WORDS):
        out.append(v); v = (v * MUL + ADD) & 0xFFFFFFFF
    return struct.pack('<%dI' % WORDS, *out)


PREFIX = prefix()


def decode(b):
    whole = len(b) & ~3
    k = (PREFIX + PREFIX[-4:] * (max(0, whole - len(PREFIX)) // 4))[:whole]
    x = int.from_bytes(b[:whole], 'little') ^ int.from_bytes(k, 'little')
    tail = bytes(c ^ PREFIX[min(whole + 4 * j, len(PREFIX) - 4) + 3] for j, c in enumerate(b[whole:]))
    return x.to_bytes(whole, 'little') + tail


def index(f):
    f.seek(0); h = f.read(32)
    if h[:4] != b'XBB\x01':
        raise ValueError('not an XBB 01 file')
    n = struct.unpack('<H', h[4:6])[0]
    t = f.read(16 * n)
    return [struct.unpack_from('<IIII', t, 16 * i) for i in range(n)]


def png_ok(q):
    p = 8
    while p + 12 <= len(q):
        n = struct.unpack('>I', q[p:p + 4])[0]
        if p + 12 + n > len(q) or zlib.crc32(q[p + 4:p + 8 + n]) != struct.unpack('>I', q[p + 8 + n:p + 12 + n])[0]:
            return False
        if q[p + 4:p + 8] == b'IEND':
            return True
        p += 12 + n
    return False


def kind(q):
    """(type, verified): True/False for checksummed types, None when the type has none."""
    if q[:8] == b'\x89PNG\r\n\x1a\n':
        return 'PNG', png_ok(q)
    if q[:3] == b'\x1f\x8b\x08':
        try:
            u = gzip.decompress(q)
        except (OSError, EOFError, zlib.error):
            return 'gzip', False
        t, v = kind(u)
        return 'gzip/' + t, v is not False
    for m, name in ((b'AKB ', 'AKB audio'), (b'PVR\x03', 'PVR3 texture'), (b'PKM 10', 'PKM ETC1 texture'),
                    (b'TMB ', 'TMB'), (b'FLBD', 'FLBD layout'), (b'<?xml', 'XML'), (b'BM', 'BMP'),
                    (b'ff6_', 'file name list')):
        if q[:len(m)] == m:
            return name, None
    if q[:4] == b'4\0\0\0' and q[44:48] == b'PVR!':
        return 'PVR2 texture', None
    return 'other', None


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('cmd', choices=['census', 'list', 'extract']); a.add_argument('obb')
    a.add_argument('entry', nargs='?', type=int); a.add_argument('out', nargs='?'); a.add_argument('--gunzip', action='store_true')
    o = a.parse_args()
    with open(o.obb, 'rb') as f:
        e = index(f)

        def get(i):
            f.seek(e[i][0]); return decode(f.read(e[i][1]))
        if o.cmd == 'extract':
            q = get(o.entry); q = gzip.decompress(q) if o.gunzip else q
            open(o.out, 'wb').write(q); print(len(q), kind(q)); return
        c = collections.Counter(); size = collections.Counter(); bad = []
        for i in range(len(e)):
            t, v = kind(get(i)); c[(t, v)] += 1; size[(t, v)] += e[i][1]
            if v is False:
                bad.append(i)
            if o.cmd == 'list':
                print('%5d %10d %9d %08x %s%s' % (i, e[i][0], e[i][1], e[i][3], t, {True: ' ok', False: ' BAD', None: ''}[v]))
        if o.cmd == 'census':
            for (t, v), k in c.most_common():
                print('%5d  %11d bytes  %-26s checksum %s' % (k, size[(t, v)], t, {True: 'ok', False: 'BAD', None: 'n/a'}[v]))
            print('entries', len(e), 'checksum failures', len(bad), bad[:10])
            sys.exit(bool(bad))


if __name__ == '__main__':
    main()
