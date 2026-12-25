#!/usr/bin/env python3
"""Read-only reader for decrypted Nintendo 3DS images (.cci / .3ds, .cxi, .cia without encryption); standard library only.

  python3 ctr.py info IMAGE
  python3 ctr.py ls   IMAGE
  python3 ctr.py cat  IMAGE PATH OUT_FILE      (PATH as listed; exefs:/.code gives the program, unpacked)

An image that is still encrypted is refused: nothing here decrypts. Layout (HIGH, from the owner's image): NCSD at 0 with eight partitions
from 120, NCCH with ExeFS at 1A0 and RomFS at 1B0 (units of 512 bytes), RomFS inside an IVFC tree whose third level is the file system.
The program is packed from its end (the BLZ form of the DS) when bit 0 of byte D of the extended header is set.
"""
import argparse, struct, sys, threading

UNIT = 512


def unpack_code(b):
    """The program of a title, unpacked from its end: the last 8 bytes give the packed size, the head's size and how much it grows."""
    pack, grow = struct.unpack_from('<II', b, len(b) - 8)
    head, size = pack >> 24, pack & 0xFFFFFF
    out = bytearray(b) + bytes(grow)
    src, dst, stop = len(b) - head, len(out), len(b) - size
    while src > stop:
        src -= 1; flags = out[src]
        for bit in range(7, -1, -1):
            if src <= stop: break
            if flags >> bit & 1:
                src -= 2; v = out[src] | out[src + 1] << 8
                n, far = (v >> 12) + 3, (v & 0xFFF) + 3
                if dst - n < stop: raise ValueError('the packed program runs over its start')
                for _ in range(n): dst -= 1; out[dst] = out[dst + far]
            else:
                src -= 1; dst -= 1; out[dst] = out[src]
    if dst != src: raise ValueError(f'the program ends at {dst:X} and not at {src:X}')
    return bytes(out)


class Ctr:
    def __init__(self, path):
        self.f = open(path, 'rb'); self.lock = threading.Lock(); self.path = path
        h = self.read(0, 0x200)
        if h[0x100:0x104] == b'NCSD': self.at = struct.unpack_from('<I', h, 0x120)[0] * UNIT
        elif h[0x100:0x104] == b'NCCH': self.at = 0
        elif struct.unpack_from('<I', h)[0] == 0x2020:
            up = lambda n: (n + 63) & ~63
            size = struct.unpack_from('<IIII', h, 8); self.at = sum(up(n) for n in (0x2020, size[0], size[1], size[2]))
        else: raise ValueError('not a 3DS image')
        n = self.header = self.read(self.at, 0x200)
        if n[0x100:0x104] != b'NCCH': raise ValueError('no NCCH where the image says (encrypted, or not a 3DS image)')
        if not n[0x18F] & 4: raise ValueError('this image is still encrypted; a decrypted copy is needed')
        self.product = n[0x150:0x160].rstrip(b'\0').decode('ascii'); self.title = struct.unpack_from('<Q', n, 0x118)[0]
        self.extended = self.read(self.at + 0x200, 0x400) if struct.unpack_from('<I', n, 0x180)[0] else b''
        self.programs = {}; e = self.at + struct.unpack_from('<I', n, 0x1A0)[0] * UNIT; h = self.read(e, 0x200)
        for i in range(8):
            name = h[i * 16:i * 16 + 8].rstrip(b'\0')
            if name: o, s = struct.unpack_from('<II', h, i * 16 + 8); self.programs[name.decode('ascii')] = (e + 0x200 + o, s)
        self.files = {}; r = struct.unpack_from('<I', n, 0x1B0)[0]
        if r: self._files(self.at + r * UNIT)

    def read(self, at, n):
        with self.lock: self.f.seek(at); b = self.f.read(n)
        if len(b) != n: raise ValueError(f'the image ends before {at + n:X}')
        return b

    def close(self): self.f.close()

    def _files(self, at):
        h = self.read(at, 0x60)
        if h[:4] != b'IVFC': raise ValueError('no file system')
        master = struct.unpack_from('<I', h, 8)[0]; bits = struct.unpack_from('<I', h, 0x4C)[0]; block = 1 << bits
        self.base = base = at + (0x60 + master + block - 1) // block * block
        head = struct.unpack('<10I', self.read(base, 40))
        if head[0] != 40: raise ValueError('unknown head of the file system')
        dirs, files, data = self.read(base + head[3], head[4]), self.read(base + head[7], head[8]), base + head[9]
        name = lambda b, o, n: b[o:o + n].decode('utf-16-le')
        todo = [(0, '')]
        while todo:
            o, path = todo.pop()
            _up, _next, child, first, _hash, _n = struct.unpack_from('<6I', dirs, o)
            while first != 0xFFFFFFFF:
                _d, then, start, size, _h, n = struct.unpack_from('<IIQQII', files, first)
                self.files[path + name(files, first + 32, n)] = (data + start, size); first = then
            while child != 0xFFFFFFFF:
                _u, then, _c, _f, _h, n = struct.unpack_from('<6I', dirs, child)
                todo.append((child, path + name(dirs, child + 24, n) + '/')); child = then

    def __getitem__(self, path): return self.read(*self.files[path])

    def code(self):
        b = self.read(*self.programs['.code'])
        return unpack_code(b) if self.extended and self.extended[0xD] & 1 else b

    def segments(self):
        """(name, address, place in the unpacked program, size) of text, read-only data and data."""
        out, at = [], 0
        for name, o in (('text', 0x10), ('rodata', 0x20), ('data', 0x30)):
            address, pages, size = struct.unpack_from('<III', self.extended, o); out.append((name, address, at, size)); at += pages * 4096
        return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('verb', choices=('info', 'ls', 'cat')); p.add_argument('image'); p.add_argument('rest', nargs='*'); a = p.parse_args()
    try: c = Ctr(a.image)
    except ValueError as e: sys.exit(str(e))
    if a.verb == 'info':
        print(c.product, f'{c.title:016X}', len(c.files), 'files', {k: v[1] for k, v in c.programs.items()})
        for name, address, at, size in c.segments(): print(f'{name:7} {address:08X} at {at:X}, {size:X} bytes')
        print('program unpacked:', len(c.code()), 'bytes')
    elif a.verb == 'ls':
        for n in sorted(c.files): print(f'{c.files[n][1]:10} {n}')
    else: open(a.rest[1], 'wb').write(c.code() if a.rest[0] == 'exefs:/.code' else c[a.rest[0]])


if __name__ == '__main__': main()
