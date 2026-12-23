#!/usr/bin/env python3
"""Read TIM pictures, the picture format of the PlayStation library, single or packed behind one another.

  python3 -B tools/tim.py FILE                        # list: place, colours, size
  python3 -B tools/tim.py FILE --out DIR              # write each as PNG
  python3 -B tools/tim.py FILE --step 0x4C000         # one picture every 0x4C000 bytes; without it the next one follows at --align (2,048)

A TIM is u32 0x10, u32 flags (0-2 = 4, 8, 16 bits a dot, 8 = with colour table), then blocks: u32 length with itself, u16 x, y, width in
16-bit units, height. A colour is 5 bits of red, green and blue from the low end; 0 is transparent. Standard library only.
"""
import argparse, os, struct, sys, zlib


class Tim:
    def __init__(self, b, p=0):
        magic, flags = struct.unpack_from('<2I', b, p); self.depth = flags & 7; q = p + 8
        if magic != 0x10 or flags & ~15 or self.depth > 2: raise ValueError('no TIM')
        self.colours = []
        if flags & 8:
            n, _x, _y, w, h = struct.unpack_from('<I4H', b, q); self.colours = [struct.unpack_from('<%dH' % w, b, q + 12 + 2 * w * k) for k in range(h)]; q += n
        elif self.depth < 2: raise ValueError('no colour table')
        n, self.x, self.y, w, self.height = struct.unpack_from('<I4H', b, q)
        if n != 12 + 2 * w * self.height or q + n > len(b): raise ValueError('picture block of the wrong size')
        self.width = w * (4, 2, 1)[self.depth]; self.data = b[q + 12:q + n]; self.end = q + n

    @staticmethod
    def rgba(c): return (0, 0, 0, 0) if c == 0 else tuple((c >> s & 31) * 255 // 31 for s in (0, 5, 10)) + (255,)

    def rows(self, table=0):
        """Rows of RGBA bytes with colour table ``table``."""
        line = len(self.data) // self.height if self.height else 0; pal = [bytes(self.rgba(c)) for c in self.colours[table]] if self.colours else None
        for y in range(self.height):
            d = self.data[y * line:(y + 1) * line]
            if self.depth == 0: yield b''.join(pal[v & 15] + pal[v >> 4] for v in d)
            elif self.depth == 1: yield b''.join(pal[v] for v in d)
            else: yield b''.join(bytes(self.rgba(c)) for c in struct.unpack('<%dH' % (line // 2), d))

    def png(self, table=0):
        raw = zlib.compress(b''.join(b'\0' + r for r in self.rows(table)), 6); part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
        return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', self.width, self.height, 8, 6, 0, 0, 0)) + part(b'IDAT', raw) + part(b'IEND', b'')


def walk(b, step=0, align=2048):
    """[(place, Tim)] of pictures behind one another; stops at the first place without one."""
    out = []; p = 0
    while p + 20 <= len(b):
        try: t = Tim(b, p)
        except (ValueError, struct.error): break
        out.append((p, t)); p = p + step if step else -(-t.end // align) * align
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('file'); A.add_argument('--out')
    A.add_argument('--step', type=lambda s: int(s, 0), default=0); A.add_argument('--align', type=lambda s: int(s, 0), default=2048); a = A.parse_args()
    with open(a.file, 'rb') as f: b = f.read()
    found = walk(b, a.step, a.align)
    for i, (p, t) in enumerate(found):
        print('%3d  %08X  %d x %d, %d bits, %d colour tables' % (i, p, t.width, t.height, (4, 8, 16)[t.depth], len(t.colours)))
        if a.out:
            os.makedirs(a.out, exist_ok=True)
            with open(os.path.join(a.out, '%03d.png' % i), 'wb') as f: f.write(t.png())
    print('%d pictures, %d of %d bytes read' % (len(found), found[-1][1].end if found else 0, len(b)))
    return 0 if found else 1


if __name__ == '__main__':
    sys.exit(main())
