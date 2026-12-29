#!/usr/bin/env python3
"""Pictures of the six Pixel Remasters: maps drawn from their squares, figures, monsters, grounds. Page: docs/games/pr-engine.md.

  python3 -B tools/pr_media.py GAME_FOLDER --out DIR --maps 20011 10010       maps as PNG, a file for each floor
  python3 -B tools/pr_media.py GAME_FOLDER --out DIR --pictures mo_ff1_p001   every sprite (or picture, where there is no sprite) of the bundles whose name begins so
  python3 -B tools/pr_media.py GAME_FOLDER --formats                          how the pictures of the game are stored
  python3 -B tools/pr_media.py GAME_FOLDER --check [--every 8]                on every so many-th map: do the squares fit better as drawn than turned over?

One dot of the game is one dot of the PNG. Not drawn: water that moves, far grounds behind the squares, squares that move (their first picture is shown). Standard library only, read-only; keep the output local."""
import argparse, collections, math, os, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_bundle, pr_game, pr_textures  # noqa: E402
from pr_game import LAYERS  # noqa: E402

FORMATS = {1: 'Alpha8', 3: 'RGB24', 4: 'RGBA32', 5: 'ARGB32', **pr_textures.NAMES}
FLIP_X, FLIP_Y, TURN = 0x80000000, 0x40000000, 0x20000000


class Packed(ValueError): """A picture in a form that is not read (crunched)."""


def lines(width, height, form, data):
    """The rows of a picture as the maker sees them, uppermost first, four bytes a dot."""
    if form == 4: raw, n = data, 4 * width
    elif form == 3: raw = bytearray(4 * width * height); raw[0::4], raw[1::4], raw[2::4], raw[3::4] = data[0::3], data[1::3], data[2::3], b'\xff' * (width * height); raw = bytes(raw); n = 4 * width
    elif form in pr_textures.BLOCKS: raw = pr_textures.rgba(form, width, height, data); n = 4 * width
    else: raise Packed('pictures stored as %s are not read' % FORMATS.get(form, form))
    if len(raw) != n * height: raise ValueError('%d bytes for %d by %d' % (len(raw), width, height))
    return [raw[n * y:n * (y + 1)] for y in range(height - 1, -1, -1)]


class Picture:
    """Rows of dots, uppermost first, four bytes a dot."""
    def __init__(self, rows): self.rows = rows; self.width, self.height = len(rows[0]) // 4, len(rows)

    def rgba(self): return b''.join(self.rows)

    def png(self):
        part = lambda n, d: struct.pack('>I', len(d)) + n + d + struct.pack('>I', zlib.crc32(n + d))
        return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', self.width, self.height, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + r for r in self.rows), 6)) + part(b'IEND', b'')


def over(below, above, opacity=1):
    """A row of dots laid over another."""
    out = bytearray(below)
    for i in range(0, len(above), 4):
        a = above[i + 3]
        if opacity != 1: a = round(a * opacity)
        if a == 255: out[i:i + 4] = above[i:i + 3] + b'\xff'
        elif a:
            b = out[i + 3]; w = a * 255 + b * (255 - a)
            for k in range(3): out[i + k] = (above[i + k] * a * 255 + out[i + k] * b * (255 - a) + w // 2) // w
            out[i + 3] = (w + 127) // 255
    return bytes(out)


class Sheet:
    """The squares of a floor. **The picture of a map sheet lies with its uppermost line first**, against Unity's custom (lowest first) that every other picture of the
    games follows: ``MapUtility.ParseMapTileGroupData`` takes square row r of n from r/n to (r + 1)/n of the height counted from Unity's below."""
    def __init__(self, G, package, tilesets):
        self.sets = []
        for t in sorted(tilesets, key=lambda t: -t['firstgid']):
            path = G.beside(package, t['image']); b = G.home(path); _n, w, h, form, data = b.picture(b.find(path, 28)); self.sets.append((t, lines(w, h, form, data)[::-1], w // t['tilewidth']))
        self.kept = {}

    def square(self, g):
        if g not in self.kept:
            n = g & 0x1FFFFFFF; t, rows, wide = next(s for s in self.sets if s[0]['firstgid'] <= n); r, c = divmod(n - t['firstgid'], wide); w, h = t['tilewidth'], t['tileheight']; y = r * h; s = [x[4 * w * c:4 * w * (c + 1)] for x in rows[y:y + h]]
            if g & TURN: s = [b''.join(x[4 * i:4 * i + 4] for x in s) for i in range(w)]
            if g & FLIP_X: s = [b''.join(x[i:i + 4] for i in range(4 * w - 4, -1, -4)) for x in s]
            if g & FLIP_Y: s = s[::-1]
            self.kept[g] = s
        return self.kept[g]


def draw(G, package, floor=None, only=LAYERS):
    """A floor as a Picture: its layers of squares from the lowest up, or only some of them. Roofs that a script lifts are layers too (Upper, Ceil); no map code of V reads the mark that hid some in the makers' editor."""
    F = G.floor(package, floor); S = Sheet(G, package, F.sheets); size = F.tile; layers = [(l.squares, l.opacity) for l in F.layers if l.name in only]; clear = [bytes(4 * size)] * size; made = {}; rows = []
    for y in range(F.height):
        line = []
        for x in range(y * F.width, (y + 1) * F.width):
            key = tuple(d[x] for d, _o in layers)
            if key not in made:
                s = clear
                for g, (_d, o) in zip(key, layers):
                    if g: s = [over(a, b, o) for a, b in zip(s, S.square(g))]
                made[key] = s
            line.append(made[key])
        rows += [b''.join(s[k] for s in line) for k in range(size)]
    return Picture(rows)


def seams(G, package, floor):
    """How well squares that meet, one above the other, fit: (seams looked at, mean step across them as drawn, the same with every square turned over). Only squares that differ and are full where they meet count."""
    F = G.floor(package, floor); S = Sheet(G, package, F.sheets); L = [l.squares for l in F.layers if l.name in LAYERS[:4]]
    if not L: return 0, 0, 0
    d = max(L, key=lambda d: sum(map(bool, d))); n = right = over_ = 0; step = lambda u, v: sum(abs(i - j) for i, j in zip(u, v))
    for i in range(F.width * (F.height - 1)):
        a, b = d[i], d[i + F.width]
        if a and b and a != b:
            try: A, B = S.square(a), S.square(b)
            except (StopIteration, IndexError): continue
            if min(A[0][3::4]) and min(A[-1][3::4]) and min(B[0][3::4]) and min(B[-1][3::4]): n += 1; right += step(A[-1], B[0]); over_ += step(A[0], B[-1])
    return n, right, over_


def way_up(G, every=8):
    """(floors better as drawn, floors looked at) on every so many-th map."""
    got = [seams(G, m, f) for m in G.maps[::every] for f in G.floors(m)]; got = [x for x in got if x[0] > 60 and x[1] != x[2]]; return sum(x[1] < x[2] for x in got), len(got)


def inside(s):
    """{row from below: [(first dot, dot behind the last)]} that the outline of a sprite covers: a dot counts when its middle lies in one of the triangles. Figures are packed closer than their rectangles, so a rectangle can hold dots of a neighbour."""
    d = s['m_RD']; V = d['m_VertexData']; step = 4 * sum(c['dimension'] & 15 for c in V['m_Channels'] if c['stream'] == 0); unit = s['m_PixelsToUnits']; R = s['m_Rect']; dx, dy = R['width'] * s['m_Pivot']['x'], R['height'] * s['m_Pivot']['y']
    P = [(x * unit + dx, y * unit + dy) for x, y in (struct.unpack_from('<2f', V['m_DataSize'], step * i) for i in range(V['m_VertexCount']))]; I = struct.unpack('<%dH' % (len(d['m_IndexBuffer']) // 2), d['m_IndexBuffer']); out = collections.defaultdict(list)
    for t in range(0, len(I), 3):
        T = [P[i] for i in I[t:t + 3]]
        for y in range(max(0, math.floor(min(p[1] for p in T))), min(math.ceil(R['height']), math.ceil(max(p[1] for p in T)))):
            X = [a[0] + (y + .5 - a[1]) * (c[0] - a[0]) / (c[1] - a[1]) for a, c in zip(T, T[1:] + T[:1]) if min(a[1], c[1]) <= y + .5 <= max(a[1], c[1]) and a[1] != c[1]]
            if X: out[y].append((max(0, math.ceil(min(X) - .51)), math.floor(max(X) + .51)))
    return out


def pieces(b):
    """{name: (sprite, how it lies in its picture)} of a bundle, read once; some bundles have two of one name: the second is called name~2."""
    if not hasattr(b, 'pieces'):
        out = {}; atlas = {repr(key): v for i, k in b.objects.items() if k == 687078895 for key, v in b.read(i)['m_RenderDataMap']}
        for i, k in b.objects.items():
            if k != 213: continue
            s = b.read(i); name = s['m_Name']; n = 2
            while name in out: name = '%s~%d' % (s['m_Name'], n); n += 1
            out[name] = s, atlas.get(repr(s['m_RenderDataKey'])) or s['m_RD']
        b.pieces = out
    return b.pieces


def sheet(b, i):
    """The dots of a picture of a bundle, row by row; the last four stay with it."""
    if not hasattr(b, 'sheets'): b.sheets = {}
    if i not in b.sheets:
        _n, w, h, form, data = b.picture(i); rows = lines(w, h, form, data)
        if len(b.sheets) > 3: del b.sheets[next(iter(b.sheets))]
        b.sheets[i] = rows
    return b.sheets[i]


def sprites(b, only=None):
    """{name: Picture} of a bundle: its sprites as the game cuts them (or those whose names are in ``only``), out of an atlas where they lie in one; without sprites its pictures. What is stored in a form that is not read is left out."""
    out = {}
    for name, (s, d) in pieces(b).items():
        if only is not None and name not in only: continue
        r, whole, at = d['textureRect'], s['m_Rect'], d['textureRectOffset']
        turned = d['settingsRaw'] >> 2 & 15                                       # 1 mirrored, 2 upside down, 3 both; 4 (a quarter turn) does not occur
        if d['texture']['m_FileID'] or turned > 3: raise ValueError('sprite %s: turned by a quarter, or its picture lies elsewhere' % s['m_Name'])
        try: rows = sheet(b, d['texture']['m_PathID'])
        except Packed: continue
        x, y = math.floor(r['x'] + .01), math.floor(r['y'] + .01); w, h = math.ceil(r['x'] + r['width'] - .01) - x, math.ceil(r['y'] + r['height'] - .01) - y; W, H = round(whole['width']), round(whole['height']); left, low = math.floor(at['x'] + .01), math.floor(at['y'] + .01); cut = [x_[4 * x:4 * (x + w)] for x_ in rows[len(rows) - y - h:len(rows) - y]]; empty = bytes(4 * W)
        if turned & 1: cut = [b''.join(c[i:i + 4] for i in range(4 * w - 4, -1, -4)) for c in cut]
        if turned & 2: cut = cut[::-1]
        rows = [empty] * (H - low - h) + [bytes(4 * left) + c + bytes(4 * (W - left - w)) for c in cut] + [empty] * low
        if d['settingsRaw'] & 3 == 1:                                             # in an atlas, by outline
            keep = inside(s)
            for k, row in enumerate(rows):
                if row == empty: continue
                new = bytearray(4 * W)
                for a, z in keep.get(H - 1 - k, ()): new[4 * a:4 * z] = row[4 * a:4 * z]
                rows[k] = bytes(new)
        out[name] = Picture(rows)
    if not out and not pieces(b):
        for i, k in b.objects.items():
            if k == 28:
                try: rows = sheet(b, i)
                except Packed: continue
                if rows: out[b.read(i)['m_Name']] = Picture(rows)
    return out


def formats(G):
    out = collections.Counter()
    for f in sorted(os.listdir(G.place)):
        if f.endswith('.bundle'):
            b = pr_bundle.Bundle(os.path.join(G.place, f))
            for i, k in b.objects.items():
                if k == 28: out[b.read(i)['m_TextureFormat']] += 1
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('--out'); a.add_argument('--maps', nargs='*'); a.add_argument('--pictures', nargs='*'); a.add_argument('--formats', action='store_true'); a.add_argument('--check', action='store_true'); a.add_argument('--every', type=int, default=8); q = a.parse_args(); G = pr_game.Game(q.game); n = 0
    if q.formats: print(', '.join('%s %d' % (FORMATS.get(k, k), v) for k, v in formats(G).most_common()))
    if q.check: a_, b_ = way_up(G, q.every); print('PASS' if a_ >= .95 * b_ else 'FAIL', 'squares fit better as drawn on %d of %d floors' % (a_, b_)); return a_ < .95 * b_
    if (q.maps or q.pictures) and not q.out: a.error('--out DIR')
    if q.out: os.makedirs(q.out, exist_ok=True)

    def keep(name, p):
        with open(os.path.join(q.out, name + '.png'), 'wb') as f: f.write(p.png())
    for w in q.maps or ():
        m = next(m for m in G.maps if m.lower().endswith(w.lower()))
        for f in G.floors(m): keep('%d_%s' % (G.number, f), draw(G, m, f)); n += 1
    for w in q.pictures or ():
        for f in sorted(os.listdir(G.place)):
            if f.startswith(w.lower()):
                for name, p in sprites(pr_bundle.Bundle(os.path.join(G.place, f))).items(): keep('%s_%s' % (f.split('_assets_all')[0], name), p); n += 1
    if q.out: print(n, 'pictures')
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
