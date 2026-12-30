#!/usr/bin/env python3
"""Pictures of a game module: a character's sheet as Final Fantasy Dimensions lays its own out (every builder writes its figures with this), and a map's layers as the console's picture chip lays them.

  python3 -B tools/module_pictures.py SHEET.png ...      which cells of a sheet hold a picture
  python3 -B tools/module_pictures.py --cells            the names of the cells
  python3 -B tools/module_pictures.py --example OUT.png  the made-up sheet of docs/modules/example: plain coloured blocks

The sheet is that of Dimensions' members (`fldchr13_0` to `fldchr20_0`): 256 x 512 dots, cells of 48 x 48 every 50 dots from (1, 1), five a row. A figure stands on
the middle of its cell's lower edge. Rows 0 to 2 are the walk (down, up, left; right is left turned over), rows 3 to 5 the battle, looking left. What a cell is for says
the game itself: `field_anm.dat` record 1 for the walk, `btlanm_sp.dat` bank 0 record 0 for the battle, by its animation's number (docs/modules/format.md).
Dimensions leaves the rows 6 to 9 empty; there a builder puts the poses that its game has besides, in that game's own order.

Who does not fit a cell while walking has the same sheet with every measure twice as large (512 x 1024, cells of 96 x 96 every 100 from (2, 2); `times=2`): the figure is as large as before and only
has more room. Pictures are only laid down, never made larger or smaller here: a game drawn for the small screen comes with every dot doubled (`doubled`). Standard library only.
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

WIDE, HIGH, CELL, PITCH, FIRST, ACROSS, MORE = 256, 512, 48, 50, 1, 5, 6
#: the walk as Dimensions shows it: step, stands, other step, stands; steps of the game (30 a second) for each
WALK, TICKS = [1, 0, 2, 0], 4
#: name of a cell: (row, column)
CELLS = {
    'down': (0, 0), 'down step': (0, 1), 'down other step': (0, 2), 'fallen forward': (0, 3), 'waves': (0, 4),
    'up': (1, 0), 'up step': (1, 1), 'up other step': (1, 2), 'waves wide': (1, 4),
    'left': (2, 0), 'left step': (2, 1), 'left other step': (2, 2), 'eyes shut': (2, 3),
    'waits': (3, 0), 'guards': (3, 1), 'strides': (3, 2), 'strikes': (3, 3), 'kneels': (3, 4),
    'is hit': (4, 0), 'chants': (4, 1), 'chants on': (4, 2), 'arm raised': (4, 3), 'cheers': (4, 4),
    'lies': (5, 0), 'walks on': (5, 1)}
#: what a cell shows when the game has no picture of its own for it, the first that is there
INSTEAD = {
    'down step': ('down',), 'up step': ('up',), 'left step': ('left',), 'down other step': ('down step', 'down'), 'up other step': ('up step', 'up'), 'left other step': ('left step', 'left'),
    'guards': ('waits',), 'strides': ('left step',), 'strikes': ('strides', 'guards', 'left step'), 'kneels': ('waits',), 'is hit': ('kneels', 'waits'), 'chants': ('guards', 'waits'), 'chants on': ('chants', 'guards', 'waits'),
    'arm raised': ('cheers', 'strikes', 'waits'), 'cheers': ('arm raised', 'waits'), 'lies': ('kneels', 'waits'), 'walks on': ('strides', 'left other step', 'left step')}


def doubled(rows, colours, mirror=False, clear=0, times=2):
    """(width, height, RGBA) of a picture given as rows of colour numbers, every dot `times` x `times`; the number `clear` is seen through."""
    look = {v: b'\0\0\0\0' if v == clear else bytes(tuple(colours[v])[:3]) + b'\xff' for v in {v for row in rows for v in row}}; out = []
    for row in rows: out += [b''.join(look[v] * times for v in (reversed(row) if mirror else row))] * times
    return len(rows[0]) * times, len(rows) * times, b''.join(out)


def over(under, top):
    """A row of RGBA with another laid over it."""
    if not any(top[3::4]): return under
    out = bytearray(under)
    for k in range(0, len(top), 4):
        a = top[k + 3]
        if a == 255 or a and not under[k + 3]: out[k:k + 4] = top[k:k + 4]
        elif a: out[k:k + 4] = bytes((*((n * a + o * (255 - a) + 127) // 255 for n, o in zip(top[k:k + 3], under[k:k + 3])), under[k + 3]))
    return bytes(out)


def mirrored(picture):
    w, h, d = picture; return w, h, b''.join(d[4 * (y * w + x):4 * (y * w + x) + 4] for y in range(h) for x in range(w - 1, -1, -1))


def cut(picture, x, y, w, h):
    W, _h, d = picture; return w, h, b''.join(d[4 * ((y + k) * W + x):4 * ((y + k) * W + x + w)] for k in range(h))


def empty(picture): return not any(picture[2][3::4])


def seen(picture):
    """(left, top, right, bottom) around what is seen of a picture, or None."""
    w, h, d = picture; a = d[3::4]; rows = [y for y in range(h) if any(a[y * w:(y + 1) * w])]
    if not rows: return None
    cols = [x for x in range(w) if any(a[x::w])]; return cols[0], rows[0], cols[-1] + 1, rows[-1] + 1


def fitted(picture, times=1):
    """(a picture that fits a cell, dots lost at its edge) from one drawn for a cell of another size: the middle of its lower edge stays where it is; what would reach out is moved in as far as
    there is room, and only what is larger than the cell is cut, above or to the side. `times`: 2 for the cells of the double sheet."""
    size = CELL * times; w, h, d = picture; box = seen(picture)
    if not box: return (size, size, bytes(4 * size * size)), 0
    left, top, right, bottom = box; x = w // 2 - size // 2; y = h - size
    x = min(x, left); x = max(x, right - size) if right - left <= size else x
    if top < y: y = max(top, bottom - size)
    out = bytearray(4 * size * size); lost = 0
    for k in range(h):
        for j in range(left, right):
            if d[4 * (k * w + j) + 3]:
                if 0 <= k - y < size and 0 <= j - x < size: at = 4 * ((k - y) * size + j - x); out[at:at + 4] = d[4 * (k * w + j):4 * (k * w + j) + 4]
                else: lost += 1
    return (size, size, bytes(out)), lost


def _laid(out, picture, row, column, what, times=1):
    """Lay a picture into its cell: its middle on the cell's middle, its lower edge on the cell's lower edge. Clear dots may lie outside, seen ones not."""
    size = CELL * times; w, h, d = picture; left, top = times * (FIRST + PITCH * column), times * (FIRST + PITCH * row); x0, y0 = (size - w) // 2, size - h
    for y in range(h):
        line = d[4 * y * w:4 * (y + 1) * w]
        if not any(line[3::4]): continue
        a, b = max(0, -x0), min(w, size - x0)
        if y0 + y < 0 or any(line[4 * k + 3] for k in (*range(a), *range(b, w))): raise ValueError('%s: a picture of %d x %d dots does not fit a cell of %d x %d' % (what, w, h, size, size))
        at = 4 * ((top + y0 + y) * WIDE * times + left + x0 + a); out[at:at + 4 * (b - a)] = line[4 * a:4 * b]


def sheet(poses, more=(), battle=True, times=1):
    """The RGBA of a whole sheet. `poses`: {name of a cell: (width, height, RGBA)}; `down`, `up` and `left` must be there, the rest of the walk is made up from them.
    `more`: further poses for the rows 6 to 9, at most 20. `battle`: also fill the battle's cells that the game has no picture for (people who never fight leave them empty). `times`: 2 for the double sheet."""
    unknown = set(poses) - set(CELLS)
    if unknown: raise ValueError('no such cell: ' + ', '.join(sorted(unknown)))
    out = bytearray(4 * WIDE * HIGH * times * times); have = {k: v for k, v in poses.items() if v is not None and not empty(v)}
    for name in ('down', 'up', 'left'):
        if name not in have: raise ValueError('the figure has no picture for "%s"' % name)
    if battle and 'waits' not in have: have['waits'] = have['left']
    for name, (row, column) in CELLS.items():
        if name not in have and name in INSTEAD and (battle or row < 3): have[name] = next((have[k] for k in INSTEAD[name] if k in have), have['left'])
        if name in have: _laid(out, have[name], row, column, name, times)
    more = [p for p in more if not empty(p)]
    if len(more) > ACROSS * 4: raise ValueError('%d further poses, and the sheet has room for %d' % (len(more), ACROSS * 4))
    for k, p in enumerate(more): _laid(out, p, MORE + k // ACROSS, k % ACROSS, 'further pose %d' % k, times)
    return bytes(out)


def times_of(rgba): return {4 * WIDE * HIGH * k * k: k for k in (1, 2)}[len(rgba)]


def png(rgba):
    import ff4_psp_media
    k = times_of(rgba); return ff4_psp_media.png(WIDE * k, HIGH * k, rgba)


def write(path, rgba):
    with open(path, 'wb') as f: f.write(png(rgba))


def table(names):
    """(columns, rows) of the table `figures` for sheets of these names."""
    return {'name': 'text', 'walk': 'list:u8', 'ticks': 'u8'}, [{'name': n, 'walk': WALK, 'ticks': TICKS} for n in names]


def filled(rgba):
    """{(row, column)} of the cells that hold something."""
    k = times_of(rgba); return {(r, c) for r in range(10) for c in range(ACROSS) if not empty(cut((WIDE * k, HIGH * k, rgba), k * (FIRST + PITCH * c), k * (FIRST + PITCH * r), k * CELL, k * CELL))}


#: the halves of the three planes of a map from back to front: (plane, with priority). The figures come after the first three; plane 3 with priority lies on top of everything
ORDER = (2, 0), (1, 0), (0, 0), (1, 1), (0, 1), (2, 1)


def halves(corners):
    """[the half without priority, the half with] of a square of a plane, each 16 rows of 16 colour numbers or None. `corners`: four times (tile, what its palette adds, turned, upside down, priority)."""
    two = [[bytearray(16) for _ in range(16)] for _ in (0, 1)]
    for q, (g, more, turned, over, first) in enumerate(corners):
        for k, line in enumerate(g[::-1] if over else g): two[first][(q >> 1) * 8 + k][(q & 1) * 8:(q & 1) * 8 + 8] = bytes(z and z + more for z in (line[::-1] if turned else line))
    return [None if not any(map(any, half)) else [bytes(x) for x in half] for half in two]


def planes(w, h, tile, halves, pal, maths, main, sub):
    """(layers of a map as the format writes them, [square]) of a map that the console's picture chip shows in background mode 1, plane 3 with priority in front: every half of a plane is a layer of
    its own, in the chip's order, three under the figures, two over them, plane 3 on top. A square is 32 rows of 32 dots RGBA, every dot of the game doubled.
    `tile`: {plane: a number for each of the w * h squares}; `halves`: {(plane, number): halves()}; `pal`: the colours; `maths`, `main`, `sub`: the registers 2131, 212C and 212D.
    Colour arithmetic: a plane that is mixed with what lies behind it, figures too, stays what it is: half mixing is written as half covering, and plane 3 added on top is a layer of `light`.
    A plane mixed with one before it, or with one that is not shown for itself, is mixed here, square by square."""
    def mix(v, d):
        q = [x - z if maths & 0x80 else x + z for x, z in zip(pal[v], pal[d])]; return bytes(max(0, min(255, x // 2 if maths & 0x40 else x)) for x in q) + b'\xff'
    solid = {v: (bytes(pal[v][:3]) + b'\xff') * 2 if v else bytes(8) for v in range(len(pal))}; through = {v: (bytes(pal[v][:3]) + b'\x80') * 2 if v else bytes(8) for v in range(len(pal))}
    order = [k for k in ORDER if k[0] in tile]; number = {}; squares = []; out = []; mixed = {}

    def lay(where, keys, draw):
        """One layer: `keys` a square's key each, `draw` the 16 rows of 32 doubled dots of a key, or None."""
        known = {}; grid = []
        for key in keys:
            n = known.get(key)
            if n is None:
                rows = draw(key); n = 0
                if rows is not None and any(any(x) for x in rows):
                    whole = b''.join(rows); n = number.get(whole)
                    if n is None: squares.append(rows); n = number[whole] = len(squares)
                known[key] = n
            grid.append(n)
        if any(grid): out.append({'under': where == 'under', **({'top': True} if where in ('top', 'light') else {}), **({'light': True} if where == 'light' else {}), 'tiles': [grid[y * w:y * w + w] for y in range(h)]})

    def mixing(l, half, before, behind, seen_through=None):
        """The rows of a half of plane l whose colour depends on other planes: a dot takes the first of `before`, else the first of `behind`. With `seen_through` it only becomes see-through where
        there is one of them, for the chip does not halve a dot that has nothing to be mixed with."""
        def draw(key):
            own = halves[l, key[0]][half]
            if own is None: return None
            front = [halves[o, t][q] for (o, q), t in zip(before + behind, key[1:])]; rows = []
            for y in range(16):
                line = []
                for x, v in enumerate(own[y]):
                    if not v: line.append(bytes(8)); continue
                    d = next((f[y][x] for f in front if f is not None and f[y][x]), 0)
                    if not d: line.append(solid[v]); continue
                    if seen_through: line.append(seen_through[v]); continue
                    c = mixed.get((v, d))
                    if c is None: c = mixed[v, d] = mix(v, d) * 2
                    line.append(c)
                rows.append(b''.join(line))
            return rows
        return draw
    ground = tuple(pal[0][:3]) != (0, 0, 0); others = [(l, q) for l, q in reversed(order) if sub >> l & 1]
    if ground or maths & 0x20 and others:                                          # where no plane is: the ground's colour, itself mixed on some maps
        def back(key):
            front = [halves[o, t][q] for (o, q), t in zip(others, key)] if maths & 0x20 else []; rows = []
            for y in range(16):
                line = []
                for x in range(16):
                    d = next((f[y][x] for f in front if f is not None and f[y][x]), 0); line.append((mix(0, d) if d else bytes(pal[0][:3]) + b'\xff' if ground else bytes(4)) * 2)
                rows.append(b''.join(line))
            return rows
        lay('under', list(zip(*[tile[l] for l, _q in others])) if maths & 0x20 and others else [()] * (w * h), back)
    for at, (l, q) in enumerate(order):
        if not main >> l & 1: continue
        where = 'under' if q == 0 else 'top' if l == 2 else 'over'
        plain = lambda look: lambda key: None if halves[l, key][q] is None else [b''.join([look[v] for v in row]) for row in halves[l, key][q]]
        if not maths >> l & 1: lay(where, tile[l], plain(solid)); continue
        before = [(o, p) for o, p in reversed(order[at + 1:]) if sub >> o & 1]; after = [(o, p) for o, p in reversed(order[:at]) if sub >> o & 1]
        if sub >> l & 1:                                                           # it meets itself on the other screen: half of it twice is the same
            if not before and maths & 0x40: lay(where, tile[l], plain(solid)); continue
            before = before + [(l, q)]
        if not before and after and sub & 0x10 and not maths & 0x80 and {o for o, _p in order[:at] if o != l and main >> o & 1} == {o for o, _p in after if o != l}:       # the other screen is what lies behind, the figures with it
            if maths & 0x40: lay(where, list(zip(tile[l], *[tile[o] for o, _p in after])), mixing(l, q, after, [], through)); continue
            if where == 'top': lay('light', tile[l], plain(solid)); continue
        lay(where, list(zip(tile[l], *[tile[o] for o, _p in before + after])), mixing(l, q, before, after))
    if not out or not out[0]['under']: out.insert(0, {'under': True, 'tiles': [[0] * w for _ in range(h)]})
    return out, squares


def tilesets(folder, name, squares):
    """The names of the sheets NAME-1, NAME-2 ... written for squares numbered from 1, sixteen a row, 256 a sheet; tile 0 of the first is nothing."""
    import ff4_psp_media
    names = []; clear = [bytes(128)] * 16
    for k in range(len(squares) // 256 + 1):
        mine = [clear if k == 0 and n == 0 else squares[256 * k + n - 1] for n in range(256) if 256 * k + n <= len(squares)]
        mine += [clear] * (-len(mine) % 16); rows = [b''.join(q[y] for q in mine[t:t + 16]) for t in range(0, len(mine), 16) for y in range(16) for _ in (0, 1)]; names.append('%s-%d' % (name, k + 1))
        with open(os.path.join(folder, names[-1] + '.png'), 'wb') as f: f.write(ff4_psp_media.png(512, len(rows), b''.join(rows)))
    return names


def shown(folder, m):
    """(width, height, rows of RGB) of a built map of a module, drawn from its own files as FFSeraph's walker draws it, without a figure, in dots of the game (every other one of the file)."""
    import ffrk_media
    w, h = m['size']; dots = m['dots']; step = dots // 16; sheets = []; made = {}; out = [bytearray(48 * w) for _ in range(16 * h)]
    for name in m['sheets']:
        with open(os.path.join(folder, 'tilesets', name + '.png'), 'rb') as f: q = ffrk_media.read_png(f.read()); sheets.append((q.w, bytes(q.data)))

    def square(key):
        rows = [[(0, 0, 0)] * 16 for _ in range(16)]
        for l, v in zip(m['layers'], key):
            if not v: continue
            W, d = sheets[v >> 8]; x0, y0 = (v & 15) * dots, (v >> 4 & 15) * dots
            for y in range(16):
                at = 4 * ((y0 + y * step) * W + x0); line = rows[y]
                for x in range(16):
                    r, g, b, a = d[at:at + 4]; at += 4 * step
                    if a == 255 and not l.get('light'): line[x] = (r, g, b)
                    elif a: line[x] = tuple(min(255, o + n) for o, n in zip(line[x], (r, g, b))) if l.get('light') else tuple((n * a + o * (255 - a) + 127) // 255 for o, n in zip(line[x], (r, g, b)))
        return [b''.join(bytes(p) for p in line) for line in rows]
    for y in range(h):
        for x, key in enumerate(zip(*[l['tiles'][y] for l in m['layers']])):
            if key not in made: made[key] = square(key)
            for k, line in enumerate(made[key]): out[16 * y + k][48 * x:48 * x + 48] = line
    return 16 * w, 16 * h, out


def alike(rows, other, most=1):
    """The share of dots of two pictures (rows of RGB) that differ by no more than `most` in any colour."""
    same = total = 0
    for a, b in zip(rows, other):
        a, b = bytes(a), bytes(b); n = len(a) // 3; total += n
        same += n if a == b else sum(all(abs(a[k + c] - b[k + c]) <= most for c in (0, 1, 2)) for k in range(0, 3 * n, 3))
    return same / total


def redrawn(folder, picture, every=16):
    """(maps alike, maps tried, the worst share): every `every`th built map of a module drawn from its own files against `picture(number)`, the reader's own picture of it as rows of RGB."""
    import json
    good = tried = 0; worst = 1.0
    with open(os.path.join(folder, 'tables', 'maps.json'), encoding='utf-8') as f: rows = json.load(f)['rows']
    built = [(n, row['map']) for n, row in enumerate(rows) if row['map']]
    for n, name in built[::every]:
        with open(os.path.join(folder, 'maps', name + '.json'), encoding='utf-8') as f: mine = shown(folder, json.load(f))
        share = alike(mine[2], picture(n)); tried += 1; good += share > 0.995; worst = min(worst, share)
    return good, tried, round(worst, 4)


def judged(folder, many=None):
    """What the sheets of the table `figures` of a built module (or its first ``many``: the members) say for themselves: {what: how many}. Who steps to the side has the feet further apart than who stands (the first modules of IV
    and VI stood in their stride and walked by standing still)."""
    import collections, json, ffrk_media
    c = collections.Counter()
    with open(os.path.join(folder, 'tables', 'figures.json'), encoding='utf-8') as f: names = [r['name'] for r in json.load(f)['rows']]
    for name in names[:many]:
        with open(os.path.join(folder, 'figures', name + '.png'), 'rb') as f: q = ffrk_media.read_png(f.read())
        c['sheets'] += 1; c['laid out as Dimensions\''] += (right := (q.w, q.h) in ((WIDE, HIGH), (2 * WIDE, 2 * HIGH)))
        if not right: continue
        t = q.w // WIDE; c.update({'of these with twice the room': 1} if t == 2 else {})
        whole = q.w, q.h, bytes(q.data); there = filled(whole[2]); c['with every cell of walk and battle'] += all(k in there for n, k in CELLS.items() if n in INSTEAD or n in ('down', 'up', 'left', 'waits'))

        def feet(name):
            r, k = CELLS[name]; x, y = t * (FIRST + PITCH * k), t * (FIRST + PITCH * r); box = seen(cut(whole, x, y, t * CELL, t * CELL))
            low = seen(cut(whole, x, y + box[3] - 6, t * CELL, 6)); return low[2] - low[0]
        c['feet further apart in the step to the side'] += max(feet('left step'), feet('left other step')) > feet('left')
    return dict(c)


def example():
    """The sheet of docs/modules/example: a block of one colour a row of cells, the head darker, a light mark on the side it looks to and one at the foot that goes forward."""
    rows = {0: (60, 90, 200), 1: (200, 60, 60), 2: (60, 170, 90), 3: (150, 80, 190), 4: (210, 120, 40), 5: (90, 90, 100)}; poses = {}
    for name, (row, column) in CELLS.items():
        w, h = (40, 16) if name in ('lies', 'fallen forward') else (16, 38); d = bytearray(4 * w * h); r, g, b = rows[row]
        for y in range(h):
            for x in range(w):
                c = (r // 2, g // 2, b // 2) if (y < 12 if h > w else x < 12) else (r, g, b + column)
                if row >= 2 and x < 3 and 4 <= y < 8: c = (240, 240, 240)
                if y >= h - 3 and 0 < column < 3 and row < 3 and (x < 8) == (column == 1): c = (240, 240, 240)
                d[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((*c, 255))
        poses[name] = w, h, bytes(d)
    return sheet(poses)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('sheets', nargs='*'); ap.add_argument('--cells', action='store_true'); ap.add_argument('--example', metavar='OUT'); a = ap.parse_args()
    if a.example: write(a.example, example())
    if a.cells:
        for name, (r, c) in CELLS.items(): print('row %d, column %d: %s' % (r, c, name))
    for path in a.sheets:
        import ffrk_media
        with open(path, 'rb') as f: q = ffrk_media.read_png(f.read()); w, h, rgba = q.w, q.h, bytes(q.data)
        if (w, h) not in ((WIDE, HIGH), (2 * WIDE, 2 * HIGH)): print('%s: %d x %d, not a sheet of a character' % (path, w, h)); continue
        there = filled(rgba); names = {v: k for k, v in CELLS.items()}
        print('%s: %s%s' % (path, ', '.join(names[k] for k in sorted(there) if k in names), '; %d further' % sum(r >= MORE for r, _c in there) if any(r >= MORE for r, _c in there) else ''))


if __name__ == '__main__': main()
