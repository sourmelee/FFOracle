#!/usr/bin/env python3
"""Final Fantasy V: the three worlds as one walks on them, the ways into them and the way back out of a town, for the module `ff5-advance`.

  python3 -B tools/ff5_worlds.py --gba ROM.gba                 # what each world holds
  python3 -B tools/ff5_worlds.py --gba ROM.gba --at 0,157,150  # what the program makes of a square of a world (0, 1, 2; 3 and 4 are the sea floors)
  python3 -B tools/ff5_worlds.py --gba ROM.gba --out 32        # the squares of a map that lead back to the world
  python3 -B tools/ff5_worlds.py --gba ROM.gba --check [--snes ROM.sfc]

The rules are the program's, read in the Super Famicom version (Japan; addresses C0/...), whose records Advance keeps.
  a tile of a world   three bytes at CF/EA00 + 576 * set + 3 * tile (Advance: 0x13B754, sets in another order), 192 tiles
  who may enter it    first byte: a bit for each kind of thing one sits in, bit 0 for who walks (C0/109D to C0/10C1, masks C0/11B0)
  which way one goes  second byte, low four bits: up 8, right 1, down 4, left 2 of the square one leaves; asked only of who walks and of the first chocobo (C0/1066 to C0/108E)
  third byte          low four bits the ground of a battle (C0/CC21); 20: the lower half of who stands there goes behind the ground (C0/21BB to C0/2242); 40: it is drawn in other colours
  a way in            the list of exits that every map has (CE/36C0): the square one leaves is kept (C0/06C9), and a square of a map whose second byte is 0 leads back to it (C0/026E, C0/548F)
  what a story lays   C0/6ABD: tiles that change with a flag; in a new game none is set
On the sea floors no square has a side to leave by for who walks: they are for the submarine and are no maps of the module.
Standard library only; read-only."""
import argparse, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff5_people

RULES = 0x13B754; SETS = (1, 0, 1, 2, 2)                                            # Advance: the set of each world
WALKED = (0, 1, 2); FLOORS = (3, 4)
#: what the bits of the first byte stand for: the kinds of vehicle as 0ADD holds them (bits 2 to 4), named by what they cross [MEDIUM]: 1 what one crosses on foot, 2 the sea and all but the
#: highest mountains, 3 the sea and no mountain, 4 the sea and the sea floor, 5 the sea, 6 everything
KINDS = ('on foot', 'chocobo', 'dragon', 'black chocobo', 'submarine', 'ship', 'airship')
START = {0: (157, 151), 1: (146, 155), 2: (157, 151)}                               # where a test begins on a world


class Worlds:
    WALKED = WALKED

    def __init__(self, r):
        """`r`: tools/ff5_gba_media.py's Advance."""
        self.r = r; self.b = r.b; self._tiles = {}; self._script = None

    @property
    def script(self):
        if self._script is None:
            import ff5_script
            self._script = ff5_script.Script(self.r)
        return self._script

    def rules(self, w):
        """[(first, second, third byte)] of the 192 tiles of a world."""
        a = RULES + 576 * SETS[w]; return [tuple(self.b[a + 3 * t:a + 3 * t + 3]) for t in range(192)]

    def tiles(self, w):
        if w not in self._tiles: self._tiles[w] = b''.join(self.r.world_row(w, y)[0] for y in range(256))
        return self._tiles[w]

    def walls(self, w):
        """(lines of walls, squares closed on some sides, steps that go one way only and are written open both ways)."""
        R = self.rules(w); T = self.tiles(w); free = [R[t][0] & 1 for t in T]; lines = []; sides = one = 0
        for y in range(256):
            line = ''
            for x in range(256):
                i = 256 * y + x
                if not free[i]: line += '#'; continue
                open_ = 0
                for k, (dx, dy, out, back) in enumerate(ff5_people.SIDES):
                    j = (y + dy) % 256 * 256 + (x + dx) % 256
                    if not free[j]: open_ |= 1 << k; continue                            # beyond is a wall, which closes the side itself
                    there, here = bool(R[T[i]][1] & out), bool(R[T[j]][1] & back); open_ |= (there or here) << k; one += there != here
                sides += open_ != 15; line += '.' if open_ == 15 else '%x' % open_
            lines.append(line)
        return lines, sides, one // 2

    # -- ways ---------------------------------------------------------------------------------------
    def exits(self, w, own):
        """The ways from world `w` into maps, in the columns every module shares. Where the square is closed to who walks, something of the story opens it."""
        free = self.rules(w); T = self.tiles(w)
        return [{'map': w, 'x': e['x'], 'y': e['y'], 'wide': 1, 'high': 1, 'to_map': e['map'] if e['map'] in own else -1, 'to_x': e['to_x'], 'to_y': e['to_y'], 'way': 0 if e['map'] in own else 2, 'remembers': 1,
                 'facing_to': ff5_people.FACES[e['way'] & 3], 'there': free[T[256 * e['y'] + e['x']]][0] & 1, 'asked': 0, 'to_number': e['map']} for e in self.script.objects(w)['exits']]

    @staticmethod
    def edges(ground):
        """[(x, y, wide, high)] of the squares of a map that lead back to the world (second byte 0) and on which one can stand: as few pieces as rows that go on below allow."""
        G = [g[1] == 0 and g[0] & 7 != 0 for g in ground]; runs = {}; out = []
        for y in range(64):
            x = 0; now = {}
            while x < 64:
                if not G[64 * y + x]: x += 1; continue
                a = x
                while x < 64 and G[64 * y + x]: x += 1
                k = a, x - a
                if k in runs: runs[k][3] += 1; now[k] = runs[k]
                else: now[k] = [a, y, x - a, 1]; out.append(now[k])
            runs = now
        return [tuple(v) for v in out]

    def back(self, m, ground):
        """The ways of map `m` out to the world: back to the square one came from."""
        return [{'map': m, 'x': x, 'y': y, 'wide': w, 'high': h, 'to_map': -1, 'to_x': 0, 'to_y': 0, 'way': 1, 'remembers': 0, 'facing_to': 4, 'there': 1, 'asked': 0, 'to_number': -1} for x, y, w, h in self.edges(ground)]

    # -- a map of a module --------------------------------------------------------------------------
    def built(self, w, name, folder):
        """World `w` as a map of a module, its tiles on the sheet NAME-1: tile t of the game is t + 1 there, and behind them the lower halves of what hides the legs."""
        import module_pictures
        rows, pal = self.r.world_image(w); T = self.tiles(w); R = self.rules(w); used = sorted(set(T)); at = {}; squares = []; clear = [bytes(128)] * 16
        for i, t in enumerate(T): at.setdefault(t, i)
        paint = [bytes((*c, 255)) * 2 for c in (list(pal) + [(0, 0, 0)] * 256)[:256]]
        def square(t): x, y = at[t] % 256 * 16, at[t] // 256 * 16; return [b''.join(paint[c] for c in rows[y + k][x:x + 16]) for k in range(16)]
        for t in range(192): squares.append(square(t) if t in at else clear)
        legs = {t: 0 for t in used}
        for t in used:
            if R[t][2] & 0x20: squares.append([bytes(128)] * 8 + squares[t][8:]); legs[t] = len(squares)
        lines = [T[256 * y:256 * y + 256] for y in range(256)]; x, y = START[w]
        return {'map': name, 'size': [256, 256], 'dots': 32, 'sheets': module_pictures.tilesets(folder, name, squares), 'layers': [{'under': True, 'round': 'xy', 'tiles': [[t + 1 for t in r] for r in lines]},
                {'under': False, 'round': 'xy', 'tiles': [[legs[t] for t in r] for r in lines]}], 'walls': self.walls(w)[0], 'front': [''.join('1' if legs[t] else '3' for t in r) for r in lines], 'round': 'xy', 'start': {'x': x, 'y': y, 'facing': 'down'}}

    def redrawn(self, w, name, out):
        """(squares alike, squares) of a built world: its ground, from the module's own files, beside the reader's picture."""
        import json, ffrk_media
        with open(os.path.join(out, 'maps', name + '.json'), encoding='utf-8') as f: one = json.load(f)
        pics = []
        for x in one['sheets']:
            with open(os.path.join(out, 'tilesets', x + '.png'), 'rb') as f: q = ffrk_media.read_png(f.read()); pics.append((q.w, bytes(q.data)))
        rows, pal = self.r.world_image(w); seen = {}; good = 0
        for y in range(256):
            for x in range(256):
                t = one['layers'][0]['tiles'][y][x]; k = t, b''.join(bytes(r[16 * x:16 * x + 16]) for r in rows[16 * y:16 * y + 16])
                if k not in seen: W, d = pics[t >> 8]; seen[k] = b''.join(d[4 * (W * ((t >> 4 & 15) * 32 + 2 * v) + (t & 15) * 32 + 2 * u):][:4] for v in range(16) for u in range(16)) == b''.join(bytes((*pal[i], 255)) for i in k[1])
                good += seen[k]
        return good, 65536

    def check(self, snes=None):
        """[(what, right, what was found)]."""
        out = []; walls = {w: self.walls(w)[0] for w in WALKED}; ways = [(w, e['x'], e['y']) for w in WALKED for e in self.script.objects(w)['exits']]; free = [v for v in ways if walls[v[0]][v[2]][v[1]] != '#']
        out.append(('squares of the worlds that lead into a map and are open to who walks; the one that is not is a mountain until the story opens it', len(free) == len(ways) - 1 == 82, (len(free), len(ways))))
        outs = {(e['map'], e['to_x'], e['to_y']) for m in range(5, self.r.MAPS) for e in self.script.objects(m)['exits'] if e['map'] in WALKED}; good = [v for v in outs if walls[v[0]][v[2]][v[1]] != '#']
        out.append(('squares of a world on which an exit of a map puts one', len(good), (len(good), len(outs))))
        out.append(('on the sea floors nobody walks: no square has a side to leave by', not any(self.rules(w)[t][0] & 1 and self.rules(w)[t][1] & 15 for w in FLOORS for t in set(self.tiles(w)) if t < 192), [len(set(self.tiles(w))) for w in FLOORS]))
        if snes:
            own = [bytes(v for t in self.rules(w) for v in t) for w in (0, 1, 3)]; b = snes.b; k = [sum(x != y for x, y in zip(own[i], b[0xFEA00 + 576 * i:0xFEA00 + 576 * i + 576])) for i in range(3)]
            out.append(('bytes of the tiles\' rules that differ from the Japanese cartridge, by its three sets', sum(k) <= 13, k))
        return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--gba', required=True); ap.add_argument('--snes'); ap.add_argument('--at'); ap.add_argument('--out', type=int); ap.add_argument('--check', action='store_true')
    a = ap.parse_args(); import ff5_gba_media
    w = Worlds(ff5_gba_media.Advance(a.gba))
    if a.at:
        m, x, y = map(int, a.at.split(',')); t = w.tiles(m)[256 * y + x]; r = w.rules(m)[t] if t < 192 else (0, 0, 0)
        print('tile %d: %02X %02X %02X; open to: %s; ways out %s; ground of battle %d%s' % (t, *r, ', '.join(k for i, k in enumerate(KINDS) if r[0] >> i & 1) or 'nobody', ''.join(n for n, b in (('up ', 8), ('right ', 1), ('down ', 4), ('left ', 2)) if r[1] & b) or 'none', r[2] & 15, '; hides the legs' if r[2] & 0x20 else '')); return 0
    if a.out is not None:
        for x, y, wide, high in w.edges(ff5_people.Dwellers(w.r).ground(a.out)): print('%2d,%2d  %d x %d' % (x, y, wide, high))
        return 0
    if a.check:
        import ff5_script; bad = 0
        for what, ok, said in w.check(ff5_script.open_rom(a.snes) if a.snes else None): print('%s  %s: %s' % ('ok ' if ok else 'BAD', what, said)); bad += not ok
        return bad
    for m in WALKED: lines, sides, one = w.walls(m); print('world %d: %d squares open, %d of them not on every side, %d ways in' % (m, 65536 - sum(l.count('#') for l in lines), sides, len(w.script.objects(m)['exits'])))
    return 0


if __name__ == '__main__': sys.exit(main())
