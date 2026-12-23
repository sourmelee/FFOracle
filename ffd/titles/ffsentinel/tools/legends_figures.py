#!/usr/bin/env python3
"""Figures of Final Fantasy Legends (i-mode) that the archive of Final Fantasy V for Android still holds.

  python3 -B tools/legends_figures.py FF5.obb --out DIR   the two figures that no dumped chapter has, as found and with the proposed repair

Seven pictures ``fldchrN_0_1`` have one pose each: drawn for the phone, every dot 2 x 2, from place (1, 1) on. Their lower end is cut off. In a cell of the phone,
16 x 24 dots, the last row is the black outline. The five figures that a chapter has too show how much is lost: a picture 48 high keeps 22 of its rows from the top of
the cell on, or 21 when the figure lies two rows lower, and one 64 high keeps 22 (Black Knight, 25). So Cocytus and the woman with blue hair lack the rows 22 and 23.

The proposed repair (MEDIUM for the shape, LOW for the colours): hem and outline of the figures 80 and 181. Of all complete figures their rows 12 to 21 are the nearest to the
woman with blue hair, and on Android, where all are redrawn at twice the size, the lower end of 80, 181 and 207 is the same dot for dot. Tested on the 60 complete figures: where the nearest one is as near as here,
its two rows give 93 to 97 % of the dots right in shape, and 80 to 85 % with the colour. Each dot of the hem takes the colour above it.
Pillow is not needed. Read-only on its inputs; keep the results out of the repository.
"""
import argparse, os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

#: picture of FF5 Android -> (figure number in Legends and Dimensions, what it shows); in no dumped chapter
LOST = {'fldchr68_0_1': (166, 'Cocytus'), 'fldchr96_0_1': (207, 'Woman with blue hair')}
#: the same for figures that a chapter has: checks how the pictures were made
KNOWN = {'fldchr62_0_1': 141, 'fldchr72_0_1': 116, 'fldchr73_0_1': 25, 'fldchr75_0_1': 120, 'fldchr76_0_1': 141}
WIDE, HIGH = 16, 24
OUTLINE = (16, 16, 16, 255)
NOTHING = (0, 0, 0, 0)
#: the rows 22 and 23: '#' outline, 'o' the colour above, '.' nothing
HEM = '..#o#oooooo#o#..', '...#.######.#...'


def native(dots, width, height):
    """The figure in the first 48 x 48 dots of a picture: rows of (r, g, b, a), as the phone had them. ``dots``: RGBA bytes.

    Raises ``ValueError`` when the dots are not 2 x 2."""
    at = lambda x, y: tuple(dots[4 * (y * width + x):4 * (y * width + x) + 4])
    clean = lambda c: c if c[3] else NOTHING
    rows = [[clean(at(1 + 2 * x, 1 + 2 * y)) for x in range(23)] for y in range(min(23 if height == 48 else 24, (height - 1) // 2))]
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            for dx, dy in ((1, 0), (0, 1), (1, 1)):
                px, py = 1 + 2 * x + dx, 1 + 2 * y + dy
                if py < 48 and clean(at(px, py)) != c: raise ValueError('dot %d,%d is not 2 x 2' % (x, y))
    used = [y for y, row in enumerate(rows) if any(c[3] for c in row)]; cols = [x for x in range(23) if any(row[x][3] for row in rows)]
    if not used: raise ValueError('empty')
    return [row[cols[0]:cols[-1] + 1] for row in rows[used[0]:used[-1] + 1]]


def cell(rows):
    """``rows`` in a cell of the phone, from its top on."""
    if len(rows) > HIGH or any(len(r) > WIDE for r in rows): raise ValueError('larger than a cell')
    left = (WIDE - len(rows[0])) // 2; full = [[NOTHING] * left + list(r) + [NOTHING] * (WIDE - left - len(r)) for r in rows]
    return full + [[NOTHING] * WIDE for _ in range(HIGH - len(full))]


def repaired(rows):
    """The cell with the two lost rows as proposed."""
    out = cell(rows)
    if len(rows) != HIGH - len(HEM): raise ValueError('%d rows, not %d' % (len(rows), HIGH - len(HEM)))
    for y, line in enumerate(HEM, len(rows)): out[y] = [OUTLINE if c == '#' else out[y - 1][x] if c == 'o' else NOTHING for x, c in enumerate(line)]
    return out


def rgba(rows): return b''.join(bytes(c) for row in rows for c in row)


# -- files -----------------------------------------------------------------------------------------------------------------------------
def png(rows, scale=1):
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)); rows = [[c for c in r for _ in range(scale)] for r in rows for _ in range(scale)]
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', len(rows[0]), len(rows), 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + rgba([r]) for r in rows), 9)) + part(b'IEND', b'')


def picture(b):
    """(RGBA bytes, width, height) of a file of the archive: a PNG with four channels, or with a palette."""
    icp = struct.unpack_from('<2H', b, 8) if b[:3] == b'ICP' else None; b = b[4:] if b[:3] == b'INP' else b[12:] if icp else b
    if b[:4] != b'\x89PNG': raise ValueError('no PNG: ' + b[:8].hex(' '))
    p, data, palette, alpha = 8, b'', b'', b''
    while p < len(b):
        n = struct.unpack_from('>I', b, p)[0]; kind, d = b[p + 4:p + 8], b[p + 8:p + 8 + n]; p += 12 + n
        if kind == b'IHDR': w, h, depth, colour, _c, _f, laced = struct.unpack('>2I5B', d)
        elif kind == b'PLTE': palette = d
        elif kind == b'tRNS': alpha = d
        elif kind == b'IDAT': data += d
    if colour not in (3, 6) or depth != 8 or laced: raise ValueError('PNG: kind %d, %d bits' % (colour, depth))
    raw, step = zlib.decompress(data), 4 if colour == 6 else 1; z = w * step; line, out = bytearray(z), bytearray()
    for y in range(h):
        how, q = raw[y * (z + 1)], bytearray(raw[y * (z + 1) + 1:(y + 1) * (z + 1)])
        for x in range(z):
            a, up, c = (q[x - step], line[x], line[x - step]) if x >= step else (0, line[x], 0)
            if how == 1: q[x] = q[x] + a & 255
            elif how == 2: q[x] = q[x] + up & 255
            elif how == 3: q[x] = q[x] + (a + up >> 1) & 255
            elif how == 4: e = a + up - c; q[x] = q[x] + min((abs(e - a), 0, a), (abs(e - up), 1, up), (abs(e - c), 2, c))[2] & 255
        line = q; out += q
    if colour == 3: out = b''.join(palette[3 * v:3 * v + 3] + (alpha[v:v + 1] or b'\xff') for v in out)
    if icp:                                                # a second picture in the colours of the first: palette of 256 x RGBA, then a byte a dot
        w, h = icp; s = b''.join(out[k:k + 3] for k in range(0, len(out), 4)); s = b''.join(s[k:k + 3][::-1] for k in range(3, len(s) - 2, 3))[1:]
        out = b''.join(s[4 * v:4 * v + 4] for v in s[1024:1024 + w * h])
    return bytes(out), w, h


def main():
    import onepack
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('archive', help='the .obb of Final Fantasy V, or a folder with its pictures as PNG'); ap.add_argument('--out')
    q = ap.parse_args()
    if os.path.isdir(q.archive):
        files = {}
        for n in (*LOST, *KNOWN):
            path = os.path.join(q.archive, n + '.png')
            if os.path.exists(path):
                with open(path, 'rb') as f: files[n + '.dat'] = f.read()
    else: _head, entries, data = onepack.read(q.archive); files = {e['name']: data[e['start']:e['start'] + e['size']] for e in entries}
    bad = 0
    for n in (*LOST, *KNOWN):
        if n + '.dat' not in files: print('%s: not here' % n); bad += 1; continue
        rows = native(*picture(files[n + '.dat'])); print('%s: figure %d%s, %d x %d dots' % (n, KNOWN.get(n) or LOST[n][0], ' ' + LOST[n][1] if n in LOST else ', also in a chapter', len(rows[0]), len(rows)))
        if q.out:
            os.makedirs(q.out, exist_ok=True)
            for end, r in (('found', cell(rows)), *((('proposed', repaired(rows)),) if n in LOST else ())):
                with open(os.path.join(q.out, '%s_%s.png' % (n, end)), 'wb') as f: f.write(png(r))
    return bad


if __name__ == '__main__': sys.exit(1 if main() else 0)
