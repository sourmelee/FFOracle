#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the painted background of a field.

  python3 -B tools/ff8_background.py DISC --check              every field: the picture and the tiles fit, every tile takes its dots from inside the picture
  python3 -B tools/ff8_background.py DISC --out FOLDER [N]      the background of field N (or of all) as PNG, into a folder outside the repository
  python3 -B tools/ff8_background.py DISC --tiles N            the tiles of a field in words

The first file of a field (packed): twelve bytes (the two ends, in memory, of the part that stays after the picture has gone to the video memory, and 12),
24 lists of 256 colours of 15 bits, the picture of 256 rows of 1,664 bytes, the part that stays, four spaces, and in 26 fields a block more (open).
The tiles are part 3 of the second file, 16 bytes each, 7FFFh as x ends them. Evidence: docs/games/ff8-psx-field.md.
"""
import argparse
import collections
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
import ff8_field as F

COLOURS, WIDTH, HEAD = 24 * 256, 1664, 12
PLAIN = HEAD + 2 * COLOURS + WIDTH * 256                                                             # the usual end of the picture: 438,284


def mixed(way, new, old):
    """The console's four ways to mix a dot with what is behind it: half and half, added, taken away, a quarter added."""
    if way == 0: return tuple(o + n >> 1 for n, o in zip(new, old))
    if way == 1: return tuple(min(255, o + n) for n, o in zip(new, old))
    if way == 2: return tuple(max(0, o - n) for n, o in zip(new, old))
    return tuple(min(255, o + (n >> 2)) for n, o in zip(new, old))


class Background:
    def __init__(self, disc, n):
        self.number = n; name = 'field/%d' % (3 * n); self.field = F.Field(disc, n)
        if not disc.packed(name) or self.field.empty: raise ValueError('field %d has no picture of this form' % n)
        self.b = b = disc.unpacked(name); first, last, self.page = struct.unpack_from('<3I', b)                                             # `page`: where the sheet of particles goes in the video memory (12; 9 to 11 in ten fields of discs 2 to 4)
        if first != 0x8014C00C or self.page > 15: raise ValueError('field %d: head %08X %08X %d' % (n, first, last, self.page))
        self.stays = last - first                                                                    # bytes of the part that stays in memory
        self.last = b[PLAIN + self.stays:]                                                           # four spaces, or the sheet of the field's particles (ff8_particles.py)
        self.colours = struct.unpack_from('<%dH' % COLOURS, b, HEAD); self.dots = HEAD + 2 * COLOURS
        m = self.field.parts[3]; self.tiles = []; self.after = b''
        for i in range(len(m) // 16):
            t = struct.unpack_from('<hhHHHBBBBBB', m, 16 * i)
            if t[0] == 0x7FFF: self.after = m[16 * i + 2:]; break
            # x, y, depth, the console's word for the page (bits 0-3 page, 4 the lower half, 5-6 how it is mixed, 7-8 the depth of colour), its word for the colours (bits 6-14 the row), u, v, three bytes, group, state
            self.tiles.append({'x': t[0], 'y': t[1], 'z': t[2], 'page': t[3] & 15, 'mix': t[3] >> 5 & 3, 'depth': t[3] >> 7 & 3, 'page_word': t[3], 'colours': (t[4] >> 6) - 232, 'colour_word': t[4], 'u': t[5], 'v': t[6], 'b12': t[7], 'b13': t[8], 'group': t[9], 'state': t[10]})
        else: self.after = None

    def problems(self):
        out = []; self.outside = 0                                                                   # `outside`: tiles that take their dots from beyond the picture (22 of field 250 of disc 3, the farthest of all; not drawn)
        if self.after is None: out.append('no end of the tiles')
        elif any(self.after): out.append('%d bytes after the end of the tiles are not zero' % len(self.after))
        if self.last != b'    ' and (len(self.last) < 0x204 or len(self.last) - 0x204 != 128 * (256 - self.last[0])): out.append('%d bytes after the part that stays' % len(self.last))
        for t in self.tiles:
            if t['page_word'] >= 0x200 or t['depth'] == 3: out.append('tile with page word %04X' % t['page_word']); break
            if not t['page_word'] & 0x10: continue                                                  # 38 tiles on disc 1 name a page of the upper half of the video memory: not this picture
            if t['depth'] < 2 and not 0 <= t['colours'] < 24: out.append('tile with colour word %04X' % t['colour_word']); break
            if t['page'] * 128 + (t['u'] + 16) * (1, 2, 4)[t['depth']] // 2 > WIDTH or t['v'] + 16 > 256: self.outside += 1; continue                # another page of the video memory than this picture
        return out

    def stack(self, x, y, states=()):
        """What lies on one dot of the picture, from the farthest to the nearest: [(depth, mix, (red, green, blue))]; kept, so that a moving layer costs only the dots it touches."""
        kept = self.__dict__.setdefault('_stacks', {}).setdefault(states, {}); at = kept.get((x, y))
        if at is not None: return at
        if None not in kept:
            cells = kept[None] = {}; now = dict(states)
            for t in sorted((t for t in self.tiles if t['group'] == 255 or t['state'] == now.get(t['group'], 0)), key=lambda t: -t['z']):
                if not t['page_word'] & 0x10 or t['page'] * 128 + (t['u'] + 16) * (1, 2, 4)[t['depth']] // 2 > WIDTH: continue
                for cell in {(t['x'] + i >> 4, t['y'] + j >> 4) for i in (0, 15) for j in (0, 15)}: cells.setdefault(cell, []).append(t)
        at = kept[x, y] = []; b = self.b
        for t in kept[None].get((x >> 4, y >> 4), ()):
            i, j = x - t['x'], y - t['y']
            if not (0 <= i < 16 and 0 <= j < 16): continue
            first = 256 * t['colours'] + 16 * (t['colour_word'] & 0x3F); u = t['u'] + i; p = self.dots + t['page'] * 128 + WIDTH * (t['v'] + j); d = t['depth']
            c = self.colours[first + b[p + u]] if d == 1 else self.colours[first + (b[p + u // 2] >> 4 * (u & 1) & 15)] if d == 0 else b[p + 2 * u] | b[p + 2 * u + 1] << 8
            if c: at.append((t['z'], t['b13'], ((c & 31) * 33 >> 2, (c >> 5 & 31) * 33 >> 2, (c >> 10 & 31) * 33 >> 2)))
        return at

    def touched(self, moving, still=None, states=None):
        """{(x, y): (red, green, blue)}: the dots of the picture that `moving` touches, as `image` would paint them with these dots in its layer; x and y from the middle. `still`: {(x, y): dots of the
        layer that stay as they are} (the figures)."""
        states = tuple(sorted((states or {}).items())); found = {}; out = {}
        for d in moving: found.setdefault(d[1:3], []).append(d)
        for (x, y), ds in found.items():
            tiles = self.stack(x, y, states); ds = sorted(ds + (still or {}).get((x, y), []), reverse=True); c = None; k = 0
            for z, m, rgb in tiles + [(-1 << 30, 9, None)]:
                while k < len(ds) and ds[k][0] >= z: q = ds[k]; k += 1; c = mixed(q[6], q[3:6], c or (0, 0, 0)) if len(q) > 6 and q[6] < 4 else tuple(q[3:6])
                if rgb: c = mixed(m, rgb, c) if m < 4 and c else rgb
            out[x, y] = c
        return out

    def image(self, states=None, layer=None):
        """(width, height, RGBA bytes, left, top): the tiles drawn from the farthest to the nearest. Tiles of a group with a state are drawn only in state `states.get(group, 0)`.
        `layer`: dots of figures as (depth, x, y, red, green, blue), x and y counted from the middle like the tiles; each is drawn when its turn comes, before the tiles that are nearer. A seventh number
        0 to 3 mixes the dot with what is behind it (particles)."""
        states = states or {}; ts = [t for t in self.tiles if t['group'] == 255 or t['state'] == states.get(t['group'], 0)]
        if not ts: return 0, 0, b'', 0, 0
        x0 = min(t['x'] for t in ts); y0 = min(t['y'] for t in ts); w = max(t['x'] for t in ts) + 16 - x0; h = max(t['y'] for t in ts) + 16 - y0; out = bytearray(4 * w * h); b = self.b
        dots = sorted(layer or (), reverse=True); done = [0]

        def figures(nearer_than):
            while done[0] < len(dots) and dots[done[0]][0] >= nearer_than:
                _, x, y, r, g_, bl = dots[done[0]][:6]; m = dots[done[0]][6] if len(dots[done[0]]) > 6 else 4; done[0] += 1
                if not (x0 <= x < x0 + w and y0 <= y < y0 + h): continue
                o = 4 * ((y - y0) * w + x - x0); out[o:o + 4] = bytes(mixed(m, (r, g_, bl), out[o:o + 3]) if m < 4 else (r, g_, bl)) + b'\xff'
        for t in sorted(ts, key=lambda t: -t['z']):
            figures(t['z'])
            if not t['page_word'] & 0x10 or t['page'] * 128 + (t['u'] + 16) * (1, 2, 4)[t['depth']] // 2 > WIDTH: continue
            first = 256 * t['colours'] + 16 * (t['colour_word'] & 0x3F); pal = self.colours[first:first + 256]; d = t['depth']; src = self.dots + t['page'] * 128 + WIDTH * t['v']
            for row in range(16):
                at = 4 * ((t['y'] - y0 + row) * w + t['x'] - x0); p = src + WIDTH * row
                for k in range(16):
                    u = t['u'] + k
                    c = pal[b[p + u]] if d == 1 else pal[b[p + u // 2] >> 4 * (u & 1) & 15] if d == 0 else b[p + 2 * u] | b[p + 2 * u + 1] << 8
                    if not c: continue
                    r, g_, bl = (c & 31) * 33 >> 2, (c >> 5 & 31) * 33 >> 2, (c >> 10 & 31) * 33 >> 2; o = at + 4 * k; m = t['b13']
                    if m < 4 and out[o + 3]: r, g_, bl = mixed(m, (r, g_, bl), out[o:o + 3])            # mixed with what is behind it
                    out[o:o + 4] = bytes((r, g_, bl, 255))
        figures(-1 << 30)
        return w, h, bytes(out), x0, y0


def png(path, w, h, rgba):
    rows = b''.join(b'\0' + rgba[4 * w * y:4 * w * (y + 1)] for y in range(h)); chunk = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))


def check(disc):
    bad = []; notes = []; n = tiles = 0; sizes = collections.Counter()
    for i in range(len([k for k in disc.files if k.startswith('field/')]) // 3):
        try: g = Background(disc, i)
        except ValueError as e: notes.append(str(e)); continue
        n += 1; tiles += len(g.tiles); sizes[len(g.last)] += 1; bad += ['field %d %s: %s' % (i, g.field.name, p) for p in g.problems()]
    return n, tiles, sizes, bad, notes


def views_check(disc):
    """The views of all fields (part 1 of the second file) against the walking ground and the picture: (counts, what does not fit). A view is right when the ground it shows lies in the picture."""
    c = collections.Counter(); bad = []
    for f in F.fields(disc):
        if f.empty: continue
        vs = f.views(); c['views'] += len(vs); c['fields with a view'] += bool(vs); c['fields with two views'] += len(vs) == 2
        if len(f.parts[1]) not in (40, 80): bad.append('field %d %s: part 1 has %d bytes' % (f.number, f.name, len(f.parts[1])))
        for v in vs:
            m = v['matrix']
            if v['repeat'] != m[2][2]: bad.append('field %d %s: the number at 18 does not repeat the ninth' % (f.number, f.name))
            if any(abs(sum(a * a for a in r) ** .5 - 4096) >= 40 for r in m) or any(abs(sum(a * b for a, b in zip(m[i], m[j]))) / 4096 >= 40 for i, j in ((0, 1), (0, 2), (1, 2))): bad.append('field %d %s: the matrix of a view is no turning' % (f.number, f.name))
            c['last: zero' if v['last'] == 0 else 'last: the zoom' if v['last'] == v['zoom'] else 'last: other'] += 1; c['views with a shift'] += v['shift'] != (0, 0)
        try: tris = f.ground()[0]; ts = [t for t in Background(disc, f.number).tiles if t['page_word'] & 0x10]
        except (ValueError, KeyError, struct.error): continue
        if not vs or not tris or not ts: continue
        x0 = min(t['x'] for t in ts); x1 = max(t['x'] for t in ts) + 16; y0 = min(t['y'] for t in ts); y1 = max(t['y'] for t in ts) + 16; best = 0
        for v in vs:
            seen = [F.Field.see(v, k[:3]) for t in tris for k in t]; best = max(best, sum(1 for q in seen if q and x0 <= q[0] <= x1 and y0 <= q[1] <= y1) / len(seen))
        c['fields compared'] += 1; c['ground in the picture: more than half of its corners' if best >= 0.5 else 'ground in the picture: some corners' if best > 0 else 'ground in the picture: none'] += 1
    return c, bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('number', nargs='?', type=int); A.add_argument('--check', action='store_true'); A.add_argument('--out'); A.add_argument('--tiles', type=int); A.add_argument('--ground', action='store_true', help='with --out: the edges of the walking ground drawn over the picture, as the first view sees them'); A.add_argument('--views', action='store_true', help='check the views of all fields')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.check:
        n, tiles, sizes, bad, notes = check(d); print('\n'.join(bad[:30] + ['note: ' + x for x in notes])); print('%s: %d backgrounds, %d tiles; bytes after the part that stays: %s' % ('BAD' if bad else 'ok', n, tiles, dict(sizes))); return 1 if bad else 0
    if a.views:
        c, bad = views_check(d); print('\n'.join(bad[:30])); print('%s: %s' % ('BAD' if bad else 'ok', dict(c))); return 1 if bad else 0
    if a.tiles is not None:
        g = Background(d, a.tiles); print('field %d "%s": %d tiles, %d bytes stay in memory, %d after them' % (g.number, g.field.name, len(g.tiles), g.stays, len(g.last)))
        for t in g.tiles: print('  at (%4d, %4d) depth %4d  from page %2d (%3d, %3d) colours %2d  mix %d  group %3d state %d  %d %d' % (t['x'], t['y'], t['z'], t['page'], t['u'], t['v'], t['colours'], t['mix'], t['group'], t['state'], t['b12'], t['b13']))
    if a.out:
        if os.path.abspath(a.out).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.out) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a folder outside it, or local/')
        os.makedirs(a.out, exist_ok=True)
        for i in ([a.number] if a.number is not None else range(len(d.files))):
            try: g = Background(d, i)
            except (ValueError, KeyError): continue
            w, h, rgba, x0, y0 = g.image()
            if w and a.ground and g.field.views():
                rgba = bytearray(rgba); v = g.field.views()[0]
                for t in g.field.ground()[0]:
                    q = [F.Field.see(v, k[:3]) for k in t]
                    if None in q: continue
                    for (ax, ay, _), (bx, by, _) in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
                        n = int(max(abs(bx - ax), abs(by - ay))) + 1
                        for s in range(n + 1 if n < 4000 else 0):
                            x = int(ax + (bx - ax) * s / n) - x0; y = int(ay + (by - ay) * s / n) - y0
                            if 0 <= x < w and 0 <= y < h: rgba[4 * (y * w + x):4 * (y * w + x) + 4] = b'\0\xff\0\xff'
                rgba = bytes(rgba)
            if w: png(os.path.join(a.out, '%03d_%s.png' % (i, g.field.name)), w, h, rgba)


if __name__ == '__main__':
    sys.exit(main())
