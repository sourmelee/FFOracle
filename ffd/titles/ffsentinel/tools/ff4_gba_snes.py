#!/usr/bin/env python3
"""Final Fantasy IV: which map of the Super Famicom cartridge is which map of the Advance version, and how far it was moved.

  python3 -B tools/ff4_gba_snes.py ADVANCE.gba SNES.sfc                     # rebuild the pairs and compare them with data/ff4_gba_snes.json
  python3 -B tools/ff4_gba_snes.py ADVANCE.gba SNES.sfc --write             # store them

The two number their maps differently, and the Advance version cuts empty borders off. The pairs start at the entrances of the worlds (moved by
5, -13 squares above and 10, 6 below the ground) and follow the doors: two maps are the same when doors and chests lie alike, and then so are
the maps behind doors at the same place. Maps that only events lead to are found by their chests and doors, or stay without a partner. Standard library only.
"""
import argparse, json, os, sys
from collections import Counter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
DATA = os.path.join(HERE, '..', 'data', 'ff4_gba_snes.json')
MOVED = {0: (0, 5, -13), 1: (1, 10, 6), 2: (2, 0, 0)}                         # world of Advance: world of the cartridge, squares added to its places

#: pairs and shifts that no door proves: found by laying the pictures of the maps on each other (mean colour of a square, least squares), names agree
SEEN = {3: (191, 7, 4), 8: (138, 1, -1), 9: (44, -1, -1), 10: (102, -1, -1), 11: (103, -1, -1), 14: (48, -1, -1), 24: (57, -1, -1), 25: (214, 7, 3), 28: (217,
        7, 3), 31: (13, -1, -1), 32: (14, -1, -1), 34: (236, -1, -1), 37: (105, -1, -1), 48: (224, -1, -1), 50: (225, -1, -1), 51: (226, -1, -1), 54: (16, -1,
        4), 56: (228, -1, -1), 57: (227, -1, -1), 89: (76, -1, -1), 90: (75, -1, -1), 97: (74, 1, 0), 102: (229, -1, -1), 103: (230, -1, -1), 105: (231, -1,
        -1), 110: (23, 0, 0), 123: (31, -1, 1), 125: (32, -1, -1), 126: (69, -1, -1), 127: (70, -1, -1), 129: (233, -1, -1), 130: (234, -1, -1), 131: (235,
        -1, -1), 132: (232, -1, -1), 145: (88, -1, -1), 151: (87, 1, 0), 154: (8, -1, -1), 155: (9, -1, -1), 156: (10, -1, -1), 157: (7, -1, -1), 159: (25,
        -1, -1), 160: (26, -1, -1), 162: (29, -1, 0), 172: (148, 1, 0), 178: (162, 0, 1), 183: (203, -1, -1), 184: (204, -1, -1), 197: (277, 1, 1), 207: (166,
        0, 1), 208: (278, 1, 1), 209: (280, 1, 1), 210: (279, 1, 1), 213: (195, 7, 3), 214: (287, 1, 0), 215: (286, 0, 0), 216: (285, 0, 0), 224: (300, 0, 1),
        225: (302, 2, 9), 237: (298, -1, -1), 238: (299, -1, -1), 240: (271, -1, 0), 249: (260, -1, -1), 250: (306, -1, -1), 258: (344, 1, 1), 268: (342, 0,
        1), 290: (323, -1, -1), 294: (321, -1, -1), 295: (322, -1, -1), 300: (356, 7, 2), 303: (348, 2, 3), 324: (369, 5, 6), 325: (370, 8, 4), 327: (237, -1,
        -1), 329: (239, -1, -1), 331: (247, -1, -1), 335: (244, -1, 1), 337: (213, -1, -1), 338: (352, 1, 3), 339: (353, 4, 1), 340: (303, 0, 1), 343: (357,
        0, 0)}


def pairs():
    """{map of Advance: (map of the cartridge, x, y)}; x and y are added to a place of the Advance version."""
    with open(DATA, encoding='utf-8') as f: return {int(k): tuple(v) for k, v in json.load(f)['maps'].items()}


class Places:
    """Doors and chests of both versions by place."""
    def __init__(self, r, s):
        self.r, self.s, self.a, self.b = r, s, {}, {}

    def advance(self, m):
        """{(x, y): ('door', map) or ('chest', item or gil)}"""
        if m not in self.a:
            r = self.r; out = {}
            if r.row('maps', m)['layout']:
                w, _h, _L, F = r.layout(m); doors = {d[0]: d[1] for d in r.doors(m)}; chests = {c['square']: c.get('item', ('gil', c.get('gil'))) for c in r.chests(m)}
                for f in F[:1]:
                    for i, v in enumerate(f):
                        if v in doors: out[i % w, i // w] = 'door', doors[v]
                        elif v in chests: out[i % w, i // w] = 'chest', chests[v]
            self.a[m] = out
        return self.a[m]

    def cartridge(self, j):
        if j not in self.b:
            self.b[j] = {(p['x'], p['y']): ('door', p['map'] if 'map' in p else -1) if p['kind'] == 'door' else ('chest', p.get('item', ('gil', p.get('gil'))))
                         for p in self.s.points(j) if p['kind'] in ('door', 'treasure')}
        return self.b[j]

    def shift(self, m, j):
        """((places alike, of), x, y) for the best way to lay map ``m`` on ``j``."""
        A, B = self.advance(m), self.cartridge(j); votes = Counter()
        for (x, y), (k, v) in A.items():
            for (u, w), (kind, there) in B.items():
                if k == kind and (k == 'door' or v == there): votes[u - x, w - y] += 1 + 3 * (k == 'chest')
        if not votes: return 0, 0, 0, 0
        (dx, dy), n = max(votes.items(), key=lambda t: (t[1], -abs(t[0][0] + 1) - abs(t[0][1] + 1))); return n, len(A), dx, dy


def build(r, s):
    P = Places(r, s); found, waiting, seen = {}, [], {}
    for m, (w, dx, dy) in MOVED.items():
        there = {(p['x'], p['y']): p['map'] for p in s.world_points(w) if p['kind'] == 'door' and 'map' in p}
        for x, y, wide, high, to, *_rest in r.entrances(m):
            for q in ((x + i - dx, y + k - dy) for i in range(wide) for k in range(high)):
                if q in there: waiting.append((to, there[q]))
    votes = Counter()
    while True:
        while waiting:
            for pair in waiting: votes[pair] += 1
            waiting = []
            for m, j in sorted(votes, key=lambda p: (not P.advance(p[0]), -P.shift(*p)[0], -votes[p], p)):
                if m in found or j in {v[0] for v in found.values()}: continue
                n, of, dx, dy = P.shift(m, j)
                if not n and of: continue
                found[m] = j, dx, dy, n, of
                for (x, y), (k, to) in P.advance(m).items():
                    q = P.cartridge(j).get((x + dx, y + dy))
                    if k == 'door' and q and q[0] == 'door' and q[1] >= 0 and to not in found and to not in r.WORLDS: waiting.append((to, q[1]))
        used = {v[0] for v in found.values()}; best = None                      # nothing left behind doors: the pair that agrees in most places
        for m in range(3, 350):
            if m in found or not r.row('maps', m)['layout'] or len(P.advance(m)) < 2: continue
            c = sorted((P.shift(m, j) + (j,) for j in range(384) if j not in used), reverse=True)[:2]
            if c and c[0][0] >= 4 and c[0][0] >= c[1][0] + 2 and (best is None or c[0][0] > best[0]): best = (c[0][0], m, c[0][4])
        if best is None: break
        waiting.append(best[1:])
    for m, (j, dx, dy) in SEEN.items():
        if found.get(m, (j,))[0] == j: found[m] = j, dx, dy, 0, 0
    return found


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('advance'); a.add_argument('snes'); a.add_argument('--write', action='store_true'); a = a.parse_args()
    import ff4_gba, ff4_snes_media
    found = build(ff4_gba.Rom(a.advance), ff4_snes_media.Media(a.snes)); new = {m: v[:3] for m, v in sorted(found.items())}
    print('%d maps with a partner; %d of them by doors and chests' % (len(new), sum(v[3] > 0 for v in found.values())))
    if a.write:
        with open(DATA, 'w', encoding='utf-8', newline='\n') as f:
            f.write('{"about": "Final Fantasy IV: map of the Advance version -> [map of the Super Famicom cartridge, x, y added to a place], made by tools/ff4_gba_snes.py",\n "maps": {%s}}\n'
                    % ', '.join('"%d": [%d, %d, %d]' % (m, *v) for m, v in new.items()))
    else: print('as stored' if new == pairs() else 'NOT as stored')
    return 0


if __name__ == '__main__': sys.exit(main())
