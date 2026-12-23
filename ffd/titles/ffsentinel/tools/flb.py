#!/usr/bin/env python3
"""FLB, the animation format of Final Fantasy VI for Android ("FLBD0101"): a Flash film turned into plain tables.

  python3 -B tools/flb.py OBB NAME            what a file holds, e.g. Flb/Effect/magic_001_obj.flb.gz
  python3 -B tools/flb.py OBB NAME --out DIR  its images and its frames as PNG

File: "FLBD" "0101", u32 start, u32 5, u32 0, five offsets (from start): images IMCH, shapes SHCH, sprites SPCH, buttons BTCH (always empty), main time line ANCH.
A chunk: name, u32 start (from the chunk), u32 count, u32 offsets. Lengths are in twentieths of a point; a dot of an image is 40 of them.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

UNIT = (1.0, 1.0, 0.0, 0.0, 0, 0)
PLAIN = (256, 256, 256, 256, 0, 0, 0, 0)


def join(p, m):
    """Matrix m inside p (FlbMatrix::Apply). (sx, sy, x to y, y to x, dx, dy)"""
    a, d, b, c, x, y = p; A, D, B, C, X, Y = m
    return a * A + c * B, b * C + d * D, b * A + d * B, a * C + c * D, x + a * X + c * Y, y + b * X + d * Y


def tint(p, m): return tuple(p[i] * m[i] / 256 for i in range(4)) + tuple(p[i] + m[i] for i in range(4, 8))


class Film:
    def __init__(self, d):
        if d[:8] != b'FLBD0101': raise ValueError('not an FLB file')
        self.d = d; at, n = struct.unpack_from('<2I', d, 8); c = [at + v for v in struct.unpack_from('<%dI' % n, d, 20)]; self.images = {}; self.shapes = {}; self.sprites = {}; self.at = c
        for p in self.items(c[0], b'IMCH'): i, w, h = struct.unpack_from('<I2H', d, p + 20); self.images[i] = w, h, p + 28      # 20 bytes that identify the picture, then RGBA
        for p in self.items(c[1], b'SHCH'):
            i, n = struct.unpack_from('<2I', d, p); self.shapes[i] = [self.record(p + 8 + 68 * k) for k in range(n)]
        for p in self.items(c[2], b'SPCH'): self.sprites[struct.unpack_from('<I', d, p)[0]] = Line(self, p + 4)
        self.buttons = len(self.items(c[3], b'BTCH')); self.main = Line(self, c[4]); self.frames = self.main.frames

    def items(self, p, name):
        d = self.d
        if d[p:p + 4] != name: raise ValueError('%s expected at %X' % (name.decode(), p))
        at, n = struct.unpack_from('<2I', d, p + 4); return [p + at + v for v in struct.unpack_from('<%dI' % n, d, p + 12)]

    def record(self, p):
        """(image or None, colour as R, G, B, A, matrix of the image, rectangle x0, y0, x1, y1)"""
        kind, image, argb, _, a, D, b, c, x, y, *v = struct.unpack_from('<2H2I4f2i8i', self.d, p)
        return image if kind else None, (argb >> 16 & 255, argb >> 8 & 255, argb & 255, argb >> 24), (a, D, b, c, x, y), (min(v[0::2]), min(v[1::2]), max(v[0::2]), max(v[1::2]))

    def play(self, count=None):
        """For every frame the list of things to draw, back to front: (record of a shape, matrix, colours, blend, masks). Blend 8 adds light."""
        top = Player(self, self.main)
        for _ in range(count or self.frames): top.step(); out = []; top.draw(out, UNIT, PLAIN, 0, ()); yield out


class Line:
    """A time line (ANCH): matrices, colours, names, "place" and "remove" orders, actions, and the packets that call them up to each show-frame."""
    def __init__(self, film, p):
        d = film.d; q = film.items(p, b'ANCH'); self.frames, self.scenes = struct.unpack_from('<2H', d, q[0]); count = lambda k: struct.unpack_from('<I', d, q[k])[0]
        self.matrices = [struct.unpack_from('<4f2i', d, q[1] + 8 + 28 * i) for i in range(count(1))]; self.colours = [struct.unpack_from('<8h', d, q[2] + 4 + 16 * i) for i in range(count(2))]
        self.names = [d[q[3] + 4 + 132 * i:q[3] + 132 + 132 * i].split(b'\0')[0].decode('ascii', 'replace') for i in range(count(3))]
        self.places = [struct.unpack_from('<7hB', d, q[4] + 4 + 16 * i) for i in range(count(4))]                                # flags as in SWF PlaceObject2/3, character, depth, clip depth, matrix, colour, name, blend
        self.removes = [struct.unpack_from('<h', d, q[5] + 4 + 4 * i)[0] for i in range(count(5))]; self.packets = [struct.unpack_from('<Hh', d, q[7] + 4 + 4 * i) for i in range(count(7))]; self.labels = struct.unpack_from('<%dh' % count(8), d, q[8] + 4)
        self.actions = [struct.unpack_from('<2I', d, q[6] + 4 + 8 * i) for i in range(count(6))]; self.stops = {i for i, v in enumerate(self.actions) if v[0] == 7}      # SWF codes: 6 play, 7 stop
        self.steps = [[]]
        for t, i in self.packets:
            if t == 1: self.steps.append([])
            elif t: self.steps[-1].append((t, i))


class Player:
    def __init__(self, film, line): self.film, self.line, self.at, self.held, self.shown = film, line, 0, False, {}

    def step(self):
        """One frame: 26 and 70 place, 28 removes, 12 acts."""
        L = self.line; fresh = set()
        if L.frames and not self.held:
            if self.at >= L.frames: self.at = 0; self.shown = {}
            for t, i in L.steps[self.at] if self.at < len(L.steps) else ():
                if t in (26, 70):
                    flags, what, depth, clip, m, c, _name, blend = L.places[i]; old = self.shown.get(depth)
                    if flags & 2 and not (old and old[0] == what): k = Player(self.film, self.film.sprites[what]) if what in self.film.sprites else None; now = [what, UNIT, PLAIN, 0, 0, k]; fresh.add(depth)
                    elif old: now = list(old)
                    else: continue
                    if flags & 1 and flags & 2 and old: now[1:5] = old[1:5]
                    if flags & 4: now[1] = L.matrices[m]
                    if flags & 8: now[2] = L.colours[c]
                    if flags & 0x40: now[3] = clip
                    if flags & 0x200: now[4] = blend
                    self.shown[depth] = now
                elif t == 28: self.shown.pop(L.removes[i], None)
                elif t == 12 and i in L.stops: self.held = True
            self.at += 1
        for depth in self.shown:
            if self.shown[depth][5]: self.shown[depth][5].step()

    def draw(self, out, matrix, colour, blend, masks):
        clips = []
        for depth in sorted(self.shown):
            what, m, c, clip, b, k = self.shown[depth]; m = join(matrix, m); c = tint(colour, c); clips = [q for q in clips if depth <= q[0]]
            if clip:
                inner = []
                if k: k.draw(inner, m, c, 0, ())
                else: inner = [(s, m, c, 0, ()) for s in self.film.shapes.get(what, ())]
                clips.append((clip, inner)); continue
            now = masks + tuple(q[1] for q in clips)
            if k: k.draw(out, m, c, b if b > 1 else blend, now)
            else: out += [(s, m, c, b if b > 1 else blend, now) for s in self.film.shapes.get(what, ())]


def corners(rect, m):
    a, d, b, c, x, y = m; return [(a * u + c * v + x, b * u + d * v + y) for u, v in ((rect[0], rect[1]), (rect[2], rect[1]), (rect[2], rect[3]), (rect[0], rect[3]))]


def bounds(frames):
    q = [p for f in frames for s, m, c, b, k in f if c[3] > 0 for p in corners(s[3], m)]
    return (min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)) if q else (0, 0, 40, 40)


def back(m):
    """The inverse of a matrix, None when it has none."""
    a, d, b, c, x, y = m; q = a * d - b * c
    if abs(q) < 1e-9: return None
    return d / q, a / q, -b / q, -c / q, (c * y - d * x) / q, (b * x - a * y) / q


def paint(film, things, box, scale=40, canvas=None):
    """The frame as RGBA rows; box in twentieths, scale of them to a dot. Nearest dot, no smoothing."""
    x0, y0, x1, y1 = box; W = max(1, round((x1 - x0) / scale)); H = max(1, round((y1 - y0) / scale)); out = canvas or [bytearray(4 * W) for _ in range(H)]; d = film.d
    for (image, colour, inner, rect), m, c, blend, masks in things:
        inv = back(m)
        if inv is None or c[3] <= 0 and c[7] <= 0: continue
        covers = [[(back(q[1]), q[0][3]) for q in mask] for mask in masks]
        if image is not None: w, h, at = film.images[image]; tex = back(inner)
        P = corners(rect, m); ya = max(0, int((min(p[1] for p in P) - y0) / scale)); yb = min(H, int((max(p[1] for p in P) - y0) / scale) + 1); xa = max(0, int((min(p[0] for p in P) - x0) / scale)); xb = min(W, int((max(p[0] for p in P) - x0) / scale) + 1)
        a, D, b, e, tx, ty = inv; plain = c == PLAIN
        for y in range(ya, yb):
            row = out[y]; Y = y0 + (y + .5) * scale
            for x in range(xa, xb):
                X = x0 + (x + .5) * scale; u, v = a * X + e * Y + tx, b * X + D * Y + ty
                if not (rect[0] <= u < rect[2] and rect[1] <= v < rect[3]): continue
                if covers and not all(any(i and r[0] <= i[0] * X + i[3] * Y + i[4] < r[2] and r[1] <= i[2] * X + i[1] * Y + i[5] < r[3] for i, r in mask) for mask in covers): continue
                if image is None: q = colour
                else:
                    i, j = int((tex[0] * u + tex[3] * v + tex[4]) % w), int((tex[2] * u + tex[1] * v + tex[5]) % h); p = at + 4 * (w * j + i); q = d[p:p + 4]
                    if not q[3]: continue
                if not plain: q = [min(255, max(0, q[k] * c[k] / 256 + c[4 + k])) for k in range(4)]
                A = q[3] / 255; p = 4 * x
                if blend == 8:
                    for k in range(3): row[p + k] = min(255, int(row[p + k] + q[k] * A))
                    row[p + 3] = max(row[p + 3], int(max(q[:3]) * A))
                else:
                    for k in range(3): row[p + k] = int(row[p + k] * (1 - A) + q[k] * A)
                    row[p + 3] = int(row[p + 3] * (1 - A) + 255 * A)
    return W, H, out


def image(film, i): w, h, p = film.images[i]; return w, h, [film.d[p + 4 * w * y:p + 4 * w * (y + 1)] for y in range(h)]


def main():
    from ff6_android import Obb, png_rgba
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('obb'); A.add_argument('name'); A.add_argument('--out'); A.add_argument('--scale', type=float, default=40); a = A.parse_args(); f = Film(Obb(a.obb).read(a.name))
    print('%d frames, %d images, %d shapes, %d sprites' % (f.frames, len(f.images), len(f.shapes), len(f.sprites)))
    for name, L in [('main', f.main)] + sorted(f.sprites.items()): print('  %-5s %3d frames, %4d orders%s' % (name, L.frames, len(L.packets), ', names ' + ' '.join(L.names) if L.names else ''))
    if a.out:
        os.makedirs(a.out, exist_ok=True); base = os.path.join(a.out, a.name.split('/')[-1].split('.')[0])
        for i in f.images: png_rgba('%s_image%03d.png' % (base, i), *image(f, i))
        F = list(f.play()); box = bounds(F)
        for i, t in enumerate(F): png_rgba('%s_%03d.png' % (base, i), *paint(f, t, box, a.scale))
    return 0


if __name__ == '__main__': sys.exit(main())
