#!/usr/bin/env python3
"""Read-only CHD v5 reader for CD and DVD images (PSP included) and ISO9660 lister (standard library only).

  python3 chd.py info  IMAGE.chd
  python3 chd.py ls    IMAGE.chd
  python3 chd.py cat   IMAGE.chd PATH_IN_ISO OUT_FILE
  python3 chd.py sectors IMAGE.chd LBA COUNT OUT_FILE

Supports hunk types cdlz (LZMA1), cdzl (deflate), uncompressed and self
references. cdfl (FLAC, normally CD audio) and parent images raise
NotImplementedError instead of returning guessed bytes. Only Mode 2 Form 1 user
data (2048 bytes at +24 of a 2352-byte sector) or Mode 1 (+16) is returned;
interleaved Form 2 streams (movies, XA audio) are listed, not decoded.
DVD images (2,048 bytes a sector) may use lzma, zlib, huff and flac; there each
hunk is checked against its CRC-16. For CDs neither that CRC nor the declared SHA-1
is checked: the CRC covers ECC bytes and subcode that this reader does not rebuild,
and a hunk is only checked for its decoded length. Use an official CHD tool to
verify a whole image.
"""
import argparse, binascii, lzma, struct, sys, threading, zlib


class Bits:
    def __init__(self, data):
        self.v = int.from_bytes(data, 'big'); self.n = len(data) * 8; self.d = data; self.p = 0

    def read(self, k):
        if not k:
            return 0
        a = self.p >> 3; end = (self.p + k + 7) >> 3
        chunk = int.from_bytes(self.d[a:end].ljust(end - a, b'\0'), 'big')
        r = (chunk >> ((end << 3) - self.p - k)) & ((1 << k) - 1)
        self.p += k
        return r


def canonical(lens):
    """(length, code) -> symbol; the longest codes come first."""
    top = max(lens); hist = [0] * (top + 1); cur = 0; table = {}
    for x in lens:
        hist[x] += 1
    for L in range(top, 0, -1):
        nxt = (cur + hist[L]) >> 1; hist[L] = cur; cur = nxt
    for s, x in enumerate(lens):
        if x:
            table[x, hist[x]] = s; hist[x] += 1
    return table


def huffman(src, size):
    """Codec huff: a tree for bytes, itself packed with a smaller tree, then one code a byte."""
    b = Bits(src); small = [b.read(3)] + [0] * 23; start = b.read(3) + 1

    def one(table):
        v = 0
        for L in range(1, 17):
            v = v << 1 | b.read(1)
            if (L, v) in table:
                return table[L, v]
        raise ValueError('bad code')
    for i in range(start, 24):
        x = b.read(3)
        if x == 7:
            break
        small[i] = x
    table = canonical(small); lens = []; last = 0
    while len(lens) < 256:
        v = one(table)
        if v:
            last = v - 1; lens.append(last)
        else:
            n = b.read(3) + 2; lens += [last] * (n + (b.read(8) if n == 9 else 0))
    lens = lens[:256]; top = max(lens); wide = [0] * (1 << top)
    for (n, v), x in canonical(lens).items():
        wide[v << top - n:v + 1 << top - n] = [(n, x)] * (1 << top - n)
    out = bytearray(); src = b.d + bytes(8); p = b.p; mask = (1 << top) - 1; have = val = 0; at = p >> 3
    val = src[at]; have = 8 - (p & 7); at += 1; val &= (1 << have) - 1
    for _ in range(size):
        while have < top:
            val = val << 32 | int.from_bytes(src[at:at + 4].ljust(4, b'\0'), 'big'); at += 4; have += 32
        n, x = wide[val >> have - top & mask]; have -= n; val &= (1 << have) - 1; out.append(x)
    return bytes(out)


def flac(src, size):
    """Codec flac: a byte for the order of bytes, then bare frames of two channels with 16 bits."""
    b = Bits(src[1:]); out = [[], []]

    def signed(k):
        v = b.read(k); return v - (1 << k) if k and v >> k - 1 else v

    def residual(n, order):
        width = 4 + b.read(2); parts = 1 << b.read(4); found = []
        for part in range(parts):
            k = b.read(width); count = n // parts - (order if part == 0 else 0)
            if k == (1 << width) - 1:
                k = b.read(5); found += [signed(k) for _ in range(count)]; continue
            for _ in range(count):
                q = 0
                while not b.read(1):
                    q += 1
                v = q << k | b.read(k); found.append(v >> 1 ^ -(v & 1))
        return found

    def channel(n, bits):
        b.read(1); kind = b.read(6); waste = 0
        if b.read(1):
            waste = 1
            while not b.read(1):
                waste += 1
        bits -= waste
        if kind == 0:
            x = [signed(bits)] * n
        elif kind == 1:
            x = [signed(bits) for _ in range(n)]
        elif 8 <= kind <= 12 or kind >= 32:
            order = kind - 8 if kind < 32 else kind - 31; x = [signed(bits) for _ in range(order)]; shift = 0
            if kind < 32:
                c = ((), (1,), (2, -1), (3, -3, 1), (4, -6, 4, -1))[order]
            else:
                q = b.read(4) + 1; shift = signed(5); c = [signed(q) for _ in range(order)]
            for r in residual(n, order):
                x.append(r + (sum(k * x[-1 - i] for i, k in enumerate(c)) >> shift))
        else:
            raise ValueError('bad flac subframe')
        return [v << waste for v in x]
    while 4 * len(out[0]) < size:
        if b.read(15) != 0x7FFC:
            raise ValueError('bad flac frame')
        b.read(1); block = b.read(4); rate = b.read(4); kind = b.read(4); b.read(4); lead = b.read(8)
        while lead & 0x40 and lead & 0x80:
            b.read(8); lead = (lead << 1 & 0x7F) | 0x80
        n = b.read(8) + 1 if block == 6 else b.read(16) + 1 if block == 7 else 192 if block == 1 else 576 << block - 2 if block < 6 else 256 << block - 8
        b.read({12: 8, 13: 16, 14: 16}.get(rate, 0) + 8)
        x, y = channel(n, 17 if kind == 9 else 16), channel(n, 17 if kind in (8, 10) else 16)
        if kind == 8:
            y = [p - q for p, q in zip(x, y)]
        elif kind == 9:
            x = [p + q for p, q in zip(x, y)]
        elif kind == 10:
            m = [p << 1 | q & 1 for p, q in zip(x, y)]; x, y = [p + q >> 1 for p, q in zip(m, y)], [p - q >> 1 for p, q in zip(m, y)]
        b.p = b.p + 7 & ~7; b.read(16); out[0] += x; out[1] += y
    return struct.pack(('<' if src[:1] == b'L' else '>') + '%dh' % (size // 2), *[v for pair in zip(*out) for v in pair])


class Chd:
    def __init__(self, path):
        self.f = open(path, 'rb'); self.lock = threading.Lock()              # an application may read from several threads
        try:
            self._open()
        except Exception:
            self.f.close()
            raise

    def close(self):
        self.f.close()

    def _open(self):
        h = self.f.read(124)
        if h[:8] != b'MComprHD' or struct.unpack('>I', h[12:16])[0] != 5:
            raise ValueError('not a CHD v5 file')
        self.codecs = [h[16 + 4 * i:20 + 4 * i] for i in range(4)]
        self.logical, self.mapoff, self.metaoff = struct.unpack('>QQQ', h[32:56])
        self.hunk, self.unit = struct.unpack('>II', h[56:64])
        if h[104:124] != bytes(20):
            raise NotImplementedError('parent CHD required')
        self.count = (self.logical + self.hunk - 1) // self.hunk
        self.dvd = self.unit == 2048; self.frames = self.hunk // (2048 if self.dvd else 2448)
        self._map(); self.cache = {}

    def _map(self):
        self.f.seek(self.mapoff); m = self.f.read(16)
        nbytes = struct.unpack('>I', m[:4])[0]; first = int.from_bytes(m[4:10], 'big')
        lb, sb, pb = m[12], m[13], m[14]
        b = Bits(self.f.read(nbytes))
        lens = []
        while len(lens) < 16:
            x = b.read(4)
            if x != 1:
                lens.append(x); continue
            x = b.read(4)
            if x == 1:
                lens.append(1)
            else:
                lens += [x] * (b.read(4) + 3)
        hist = [0] * 34
        for x in lens:
            hist[x] += 1
        cur = 0
        for L in range(32, 0, -1):
            nxt = (cur + hist[L]) >> 1; hist[L] = cur; cur = nxt
        table = {}
        for s, x in enumerate(lens):
            if x:
                table[(x, hist[x])] = s; hist[x] += 1

        def dec():
            v = 0
            for L in range(1, 9):
                v = (v << 1) | b.read(1)
                if (L, v) in table:
                    return table[(L, v)]
            raise ValueError('bad map code')
        types = []; rep = 0; last = 0
        for _ in range(self.count):
            if rep:
                rep -= 1
            else:
                v = dec()
                if v == 7:
                    rep = 2 + dec()
                elif v == 8:
                    rep = 18 + (dec() << 4); rep += dec()
                else:
                    last = v
            types.append(last)
        off = first; ls = 0; self.map = []
        for t in types:
            if t < 4:
                n = b.read(lb); crc = b.read(16); self.map.append((t, off, n, crc)); off += n
            elif t == 4:
                crc = b.read(16); self.map.append((4, off, self.hunk, crc)); off += self.hunk
            elif t == 5:
                ls = b.read(sb); self.map.append((5, ls, 0, 0))
            elif t in (9, 10):
                ls += t == 10; self.map.append((5, ls, 0, 0))
            else:
                raise NotImplementedError('parent hunk')

    def hunk_data(self, i):
        """Return frames*2352 bytes of sector data (subcode dropped)."""
        kept = self.cache.get(i)
        if kept is not None:
            return kept
        t, off, n, _ = self.map[i]
        if t == 5:
            return self.hunk_data(off)
        with self.lock: self.f.seek(off); src = self.f.read(n)
        if self.dvd:
            out = self._plain(i, src, t)
            if len(self.cache) > 256:
                self.cache.clear()
            self.cache[i] = out; return out
        want = self.frames * 2352
        if t == 4:
            out = b''.join(src[k * 2448:k * 2448 + 2352] for k in range(self.frames))
        else:
            ecc = (self.frames + 7) // 8; cl = 2 if self.hunk < 65536 else 3
            size = int.from_bytes(src[ecc:ecc + cl], 'big')
            base = src[ecc + cl:ecc + cl + size]; codec = self.codecs[t]
            if codec == b'cdlz':
                d = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[
                    {'id': lzma.FILTER_LZMA1, 'lc': 3, 'lp': 0, 'pb': 2, 'dict_size': 1 << 26}])
                out = d.decompress(base, want)
            elif codec == b'cdzl':
                out = zlib.decompressobj(-15).decompress(base, want)
            else:
                raise NotImplementedError('hunk %d uses %s' % (i, codec.decode()))
        if len(out) != want:
            raise ValueError('hunk %d decoded to %d bytes' % (i, len(out)))
        if len(self.cache) > 64:
            self.cache.clear()
        self.cache[i] = out
        return out

    def _plain(self, i, src, t):
        codec = self.codecs[t] if t < 4 else b''; size = self.hunk
        if codec == b'lzma':
            src = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{'id': lzma.FILTER_LZMA1, 'lc': 3, 'lp': 0, 'pb': 2, 'dict_size': 1 << 26}]).decompress(src, size)
        elif codec == b'zlib':
            src = zlib.decompressobj(-15).decompress(src, size)
        elif codec == b'huff':
            src = huffman(src, size)
        elif codec == b'flac':
            src = flac(src, size)
        elif codec:
            raise NotImplementedError('hunk %d uses %s' % (i, codec.decode()))
        if len(src) != size or binascii.crc_hqx(src, 0xFFFF) != self.map[i][3]:
            raise ValueError('hunk %d has another checksum' % i)
        return src

    def sector(self, lba):
        i, k = divmod(lba, self.frames)
        s = self.hunk_data(i)[k * 2352:(k + 1) * 2352]
        return s

    def user(self, lba):
        if self.dvd:
            i, k = divmod(lba, self.frames); return self.hunk_data(i)[k * 2048:(k + 1) * 2048]
        s = self.sector(lba); at = 24 if s[15] in (0, 2) else 16
        return s[at:at + 2048]

    def read(self, lba, size):
        out = bytearray(); n = (size + 2047) // 2048
        for k in range(n):
            out += self.user(lba + k)
        return bytes(out[:size])


def iso(chd):
    pvd = chd.user(16)
    if pvd[1:6] != b'CD001':
        raise ValueError('no ISO9660 volume at sector 16')
    root = pvd[156:190]

    def walk(rec, prefix):
        lba = struct.unpack('<I', rec[2:6])[0]; size = struct.unpack('<I', rec[10:14])[0]
        data = chd.read(lba, size); p = 0
        while p < len(data):
            n = data[p]
            if not n:
                p = (p // 2048 + 1) * 2048; continue
            r = data[p:p + n]; p += n
            name = r[33:33 + r[32]]
            if name in (b'\0', b'\1'):
                continue
            nm = name.decode('ascii', 'replace').split(';')[0]
            if r[25] & 2:
                yield from walk(r, prefix + nm + '/')
            else:
                yield prefix + nm, struct.unpack('<I', r[2:6])[0], struct.unpack('<I', r[10:14])[0]
    return pvd[40:72].decode('ascii', 'replace').strip(), list(walk(root, ''))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('cmd', choices=['info', 'ls', 'cat', 'sectors']); a.add_argument('image'); a.add_argument('rest', nargs='*')
    o = a.parse_args(); c = Chd(o.image)
    if o.cmd == 'info':
        from collections import Counter
        n = Counter(c.codecs[t].decode() if t < 4 else {4: 'none', 5: 'self'}[t] for t, *_ in c.map)
        print(c.count, 'hunks', dict(n))
    elif o.cmd == 'ls':
        vol, files = iso(c); print('#', vol, len(files))
        for n, l, s in files:
            print('%8d %10d %s' % (l, s, n))
    elif o.cmd == 'cat':
        for n, l, s in iso(c)[1]:
            if n == o.rest[0]:
                open(o.rest[1], 'wb').write(c.read(l, s)); print(n, l, s); return
        sys.exit('not found')
    else:
        open(o.rest[2], 'wb').write(c.read(int(o.rest[0]), int(o.rest[1]) * 2048))


if __name__ == '__main__':
    main()
