#!/usr/bin/env python3
"""A Nintendo DS cartridge: header, files by name, the two programs, overlays, and the LZ packing of single files.

  python3 tools/nds.py GAME.nds --check            header sums, every file inside the image, every packed file unpacks to its length
  python3 tools/nds.py GAME.nds --list [PREFIX]    number, place, bytes, name, first bytes
  python3 tools/nds.py GAME.nds --programs         where the ARM9 and ARM7 programs and the overlays load
  python3 tools/nds.py GAME.nds --out FOLDER [PREFIX]   files as they are; `.lz` files also unpacked beside them (name without .lz)

Layout (HIGH, the header's own fields, checked by its two sums): title 0, code 0xC, ARM9 (place, entry, address, bytes) 0x20,
ARM7 0x30, name table 0x40, file table 0x48, ARM9 overlay table 0x50, ARM7 overlay table 0x58, header sum 0x15E over 0 to 0x15D.
A file of the file table is (start, end); the first files are the overlays and have no name. Read-only on its input.
"""
import argparse
import os
import struct
import sys


def crc16(b, c=0xFFFF):
    for x in b:
        c ^= x
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return c


def lz10(b):
    """Type 10h of the console's own unpacker: a word (10h, length in three bytes), then groups of eight, top bit first;
    a set bit is a pair of bytes (length - 3 in four bits, distance - 1 in twelve). Returns (bytes, how many were read)."""
    if not b or b[0] != 0x10: raise ValueError('not packed as type 10h')
    n, p, out = int.from_bytes(b[1:4], 'little'), 4, bytearray()
    while len(out) < n:
        flags = b[p]; p += 1
        for k in range(8):
            if len(out) >= n: break
            if flags & 0x80 >> k:
                v = b[p] << 8 | b[p + 1]; p += 2
                d = (v & 0xFFF) + 1
                if d > len(out): raise ValueError('reaches before the start')
                for _ in range((v >> 12) + 3): out.append(out[-d])
            else:
                out.append(b[p]); p += 1
    return bytes(out[:n]), p


def unpacked(d):
    """A program or an overlay that its makers packed: read and written from the back to the front, so that it unpacks over itself. The last eight
    bytes: how many bytes at the end are packed (three bytes), how many of those are this foot (one), by how much the whole grows (a word). A set bit
    is a pair of bytes read backwards: length - 3 in four bits, distance - 3 in twelve. Returns the bytes; the front that is not packed stays."""
    foot, grows = struct.unpack_from('<2I', d, len(d) - 8); packed, foot = foot & 0xFFFFFF, foot >> 24
    if not grows: return bytes(d)
    if not 8 <= foot <= 11 or not foot <= packed <= len(d): raise ValueError('no foot of a packed program')
    out = bytearray(d) + bytes(grows); p, q, stop = len(d) - foot, len(out), len(d) - packed
    while p > stop:
        p -= 1; flags = out[p]
        for k in range(8):
            if p <= stop: break
            if flags & 0x80 >> k:
                p -= 2; v = out[p + 1] << 8 | out[p]
                far, n = (v & 0xFFF) + 3, (v >> 12) + 3
                if q - 1 + far >= len(out) or q - n < stop: raise ValueError('reaches behind the end')
                for _ in range(n): q -= 1; out[q] = out[q + far]
            else: p -= 1; q -= 1; out[q] = out[p]
        if q < p: raise ValueError('overtakes what is still to be read')
    if q != p: raise ValueError('ends %d bytes early' % (q - p))
    return bytes(out)


class Rom:
    def __init__(self, path):
        if isinstance(path, str):
            with open(path, 'rb') as f: path = f.read()
        self.b = b = bytes(path)
        self.title = b[0:12].rstrip(b'\0').decode('ascii', 'replace')
        self.code = b[12:16].decode('ascii', 'replace')
        self.maker = b[16:18].decode('ascii', 'replace')
        self.version = b[0x1E]
        #: (place in the image, entry, address in memory, bytes)
        self.arm9 = struct.unpack_from('<4I', b, 0x20)
        self.arm7 = struct.unpack_from('<4I', b, 0x30)
        fnt, fnt_n, fat, fat_n, o9, o9_n, o7, o7_n = struct.unpack_from('<8I', b, 0x40)
        self.files = [struct.unpack_from('<2I', b, fat + 8 * i) for i in range(fat_n // 8)]
        self.names, self.ids = {}, {}

        def walk(folder, path):
            off, first, _ = struct.unpack_from('<IHH', b, fnt + 8 * (folder & 0xFFF))
            p, number = fnt + off, first
            while b[p]:
                n = b[p]; p += 1
                name = b[p:p + (n & 0x7F)].decode('latin1'); p += n & 0x7F
                if n & 0x80:
                    walk(struct.unpack_from('<H', b, p)[0], path + name + '/'); p += 2
                else:
                    self.names[number] = path + name; self.ids[path + name] = number; number += 1
        walk(0xF000, '')
        #: ARM9 overlays: (number, address, bytes, bytes of cleared memory, first and last of its start-up list, file, flags)
        self.overlays = [struct.unpack_from('<8I', b, o9 + 32 * i) for i in range(o9_n // 32)]
        self.overlays7 = [struct.unpack_from('<8I', b, o7 + 32 * i) for i in range(o7_n // 32)]

    def file(self, n):
        """Bytes of a file by number or name."""
        if isinstance(n, str): n = self.ids[n]
        a, e = self.files[n]
        return self.b[a:e]

    def get(self, name):
        """A file by name, unpacked if its name ends in .lz."""
        d = self.file(name)
        return lz10(d)[0] if name.endswith('.lz') and d else d

    def overlay(self, n):
        """The bytes of an ARM9 overlay, unpacked when bit 24 of its flags says that it is packed (the low 24 bits: its packed size)."""
        number, _at, size, _clear, _a, _e, file, flags = self.overlays[n]; d = self.file(file)
        if flags & 1 << 24: d = unpacked(d[:flags & 0xFFFFFF])
        if len(d) != size: raise ValueError('overlay %d has %d bytes, not %d' % (number, len(d), size))
        return d

    def program9(self):
        """The ARM9 program as (address, bytes) parts: the main part and the parts its own list copies elsewhere at start-up.
        The list is found through the word behind the mark DEC00621h that follows the program (HIGH: the entries tile the end of the program)."""
        place, entry, ram, size = self.arm9
        d = self.b[place:place + size]
        tail = self.b[place + size:place + size + 12]
        if struct.unpack_from('<I', tail, 0)[0] != 0xDEC00621: return [(ram, d)], None
        params = struct.unpack_from('<I', tail, 4)[0]
        list_a, list_e, data_a, bss_a, bss_e, packed = struct.unpack_from('<6I', d, params)
        if packed: d = unpacked(d[:packed - ram])
        parts, p = [(ram, d[:data_a - ram])], data_a - ram
        for i in range(list_a - ram, list_e - ram, 12):
            at, n, clear = struct.unpack_from('<3I', d, i)
            parts.append((at, d[p:p + n])); p += n
        return parts, (bss_a, bss_e, p == list_a - ram)

    def check(self):
        b, out = self.b, []
        out.append(('header sum', crc16(b[:0x15E]) == struct.unpack_from('<H', b, 0x15E)[0]))
        out.append(('logo sum', crc16(b[0xC0:0x15C]) == struct.unpack_from('<H', b, 0x15C)[0]))
        out.append(('files inside the image and in order', all(a <= e <= len(b) for a, e in self.files)))
        out.append(('every file after the overlays has a name', sorted(self.names) == list(range(len(self.overlays) + len(self.overlays7), len(self.files)))))
        spans = sorted((a, e) for a, e in self.files if e > a)
        out.append(('no two files share bytes', all(x[1] <= y[0] for x, y in zip(spans, spans[1:]))))
        bad = packed = 0
        for i, name in self.names.items():
            if not name.endswith('.lz'): continue
            d = self.file(i)
            if not d: continue
            packed += 1
            try:
                x, used = lz10(d)
                if len(d) - used > 3 or any(d[used:]): bad += 1
            except (ValueError, IndexError):
                bad += 1
        out.append(('%d .lz files unpack to their length, at most three zero bytes left' % packed, bad == 0))
        parts, more = self.program9()
        out.append(('ARM9 program: start-up list ends where its data ends', bool(more) and more[-1] is True))
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom')
    ap.add_argument('prefix', nargs='?', default='')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--programs', action='store_true')
    ap.add_argument('--out')
    a = ap.parse_args()
    r = Rom(a.rom)
    if a.check:
        bad = 0
        for text, ok in r.check():
            print('ok  ' if ok else 'FAIL', text); bad += not ok
        sys.exit(1 if bad else 0)
    if a.programs:
        print('%s %s maker %s version %d, %d files, %d named' % (r.title, r.code, r.maker, r.version, len(r.files), len(r.names)))
        print('ARM9 place %X entry %X at %X bytes %X' % r.arm9)
        print('ARM7 place %X entry %X at %X bytes %X' % r.arm7)
        parts, more = r.program9()
        for at, d in parts: print('  part at %08X, %X bytes' % (at, len(d)))
        if more: print('  cleared memory %08X to %08X' % more[:2])
        for o in r.overlays: print('overlay %d at %08X, %X bytes + %X cleared, file %d, flags %X' % (o[0], o[1], o[2], o[3], o[6], o[7]))
    if a.list:
        for i, (s, e) in enumerate(r.files):
            name = r.names.get(i, '<overlay>')
            if name.startswith(a.prefix): print('%5d %08X %9d %-40s %s' % (i, s, e - s, name, r.b[s:s + 8].hex()))
    if a.out:
        for i, name in sorted(r.names.items()):
            if not name.startswith(a.prefix): continue
            p = os.path.join(a.out, name)
            os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
            d = r.file(i)
            open(p, 'wb').write(d)
            if name.endswith('.lz') and d: open(p[:-3], 'wb').write(lz10(d)[0])
        for o in r.overlays:
            open(os.path.join(a.out, 'overlay9_%d.bin' % o[0]), 'wb').write(r.overlay(o[0]))
        for k, (at, d) in enumerate(r.program9()[0]):
            open(os.path.join(a.out, 'arm9_%08X.bin' % at), 'wb').write(d)


if __name__ == '__main__':
    main()
