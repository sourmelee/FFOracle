#!/usr/bin/env python3
"""Figures and grounds of the battles of Final Fantasy VII for PlayStation.

  python3 -B tools/ff7_battle_models.py DISC --check             # every file of ENEMY1 to ENEMY6, STAGE1 and STAGE2 to the byte
  python3 -B tools/ff7_battle_models.py DISC --list              # bodies: bones, polygons, motions
  python3 -B tools/ff7_battle_models.py DISC --body 19           # one body: sections, motions with frames, settings (a number, or CLOUD ...)
  python3 -B tools/ff7_battle_models.py DISC --picture 19 OUT.png [--motion 0] [--frame 0] [--turn 30] [--weapon 0] [--size 256]
  python3 -B tools/ff7_battle_models.py DISC --stage 1 OUT.png   # a ground from the middle, a little from above
  python3 -B tools/ff7_battle_models.py DISC --obj 19 OUT.obj

Read in BATTLE.X: 800C76C8 (bones), 800D29D4 (polygons), 800D376C (motions), 800B54B8 (settings), 800B5CD4 and 800B5C1C (sections).
Evidence: docs/games/ff7-psx-models.md. Pictures stay with you (clean-room rule).
"""
import argparse, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F
import psx_3d as D
from ff7_psx import u16, s16, u32

#: character -> file
MEMBER_FILES = ('CLOUD', 'BARRETT', 'TIFA', 'EARITH', 'RED13', 'YUFI', 'KETCY', 'VINSENT', 'CID')
#: motions left over from another figure: file, number -> bones
LEFT_OVER = {('ENEMY012', 14): 6, ('ENEMY012', 15): 6}
SIZES = ((3, 16), (4, 20), (3, 20), (4, 24))               # corners and bytes of the four lists of a part


class Part:
    """Length of the corners and the corners (8 bytes each), then four lists: triangles and fours with a picture, triangles and fours with colours."""
    def __init__(self, b, at):
        self.b, self.at = b, at; n = u32(b, at); self.corners = n // 8; q = self.start = at + 4 + n; self.lists = []; self.page = u16(b, q + 2)
        for _corners, size in SIZES: c = s16(b, q); self.lists.append((c, q + 4)); q += 4 + size * c
        self.end = q

    @property
    def count(self): return sum(c for c, _q in self.lists)

    def points(self): return [struct.unpack_from('<3h', self.b, self.at + 4 + 8 * i) for i in range(self.corners)]

    def polygons(self):
        """[(corners, colours, places or None, clut, flags)]; places of corners are counted in bytes."""
        b = self.b
        for kind, ((n, size), (c, q)) in enumerate(zip(SIZES, self.lists)):
            for _ in range(c):
                idx = [x >> 3 for x in struct.unpack_from('<%dH' % n, b, q)]
                if kind < 2:
                    uv = [(b[q + 8], b[q + 9]), (b[q + 12], b[q + 13])] + [(b[q + p], b[q + p + 1]) for p in ((14,) if n == 3 else (14, 16))]; f = u16(b, q + (6 if n == 3 else 18)); yield idx, [(f & 255,) * 3], uv, u16(b, q + 10), f >> 8
                else: yield idx, [tuple(b[q + 8 + 4 * k:q + 11 + 4 * k]) for k in range(n)], None, 0, b[q + 11]
                q += size


class Bits:
    def __init__(self, b): self.b, self.n, self.p = b + b'\0\0\0\0', 8 * len(b), 0

    def __call__(self, k):
        """The next k bits as a number with a sign."""
        p = self.p; self.p = p + k
        if self.p > self.n: raise EOFError('motion runs over its end')
        q = p >> 3; x = int.from_bytes(self.b[q:q + 4], 'big') >> 32 - (p & 7) - k & (1 << k) - 1; return x - (1 << k) if x >> k - 1 else x


def motion(b, bones):
    """[(place of the root, [turns of each bone])] (800D376C). Head: frames, bytes, lost bits k. The first frame stands in full; after it
    each value says whether it changed: places by 7 or 16 bits, turns by 0 to 6 bits or in full. The stream ends with its last byte."""
    frames, size, k = struct.unpack_from('<HHB', b, 0); q = Bits(b[5:5 + size]); place = [q(16) for _ in range(3)]; turns = [[q(12 - k) << k for _ in range(3)] for _ in range(bones)]; out = [(tuple(place), [tuple(t) for t in turns])]
    while q.p + 7 >> 3 < size:
        for i in range(3): place[i] += q(16) if q(1) else q(7)
        for t in turns:
            for i in range(3):
                if not q(1): continue
                n = q(3) & 7
                if n == 0: t[i] -= 1 << k
                elif n == 7: t[i] += q(12 - k) << k
                else: v = q(n); t[i] += v + (-(1 << n - 1) if v < 0 else 1 << n - 1) << k
        out.append((tuple(place), [tuple(t) for t in turns]))
    if q.p + 7 >> 3 != size or len(out) != frames: raise ValueError('motion: %d frames of %d, %d bytes of %d' % (len(out), frames, q.p + 7 >> 3, size))
    return out


def tim(b, p=0):
    """[(x, y, w, h, place)] of a .TIM: colours and picture; w in numbers of 16 bits."""
    flags = u32(b, p + 4); p += 8; out = []
    for _ in range(1 + (flags >> 3 & 1)): n = u32(b, p); out.append((*struct.unpack_from('<4H', b, p + 4), p + 12)); p += n
    return out, p


def sections(b): n = u32(b, 0); at = [u32(b, 4 + 4 * i) for i in range(n)] + [len(b)]; return [b[at[i]:at[i + 1]] for i in range(n)]


def skeleton(b):
    """[(parent, length, part or None)]: a number, then one bone more than it says (800C76C8)."""
    out = []
    for i in range(u16(b, 0) + 1): parent, length, p = struct.unpack_from('<hhI', b, 4 + 8 * i); out.append((parent, length, Part(b, p & 0x7FFFFFFF) if p else None))
    return out


class Body:
    """A file of ENEMY1 to ENEMY6: bones and parts, settings with 32 scripts, motions, for some a second body (weapon) with motions of its own, a picture."""
    def __init__(self, b, name=''):
        self.name, self.s = name, sections(b); s = self.s; self.bones = skeleton(s[0]); c = self.settings_bytes = s[1]
        self.settings = {'number': u16(c, 0), 'kind': c[2] & 63, 'armed': c[2] >> 7, 'radius': s16(c, 4), 'shadow': struct.unpack_from('<2h', c, 6), 'shadow_at': s16(c, 10), 'heights': struct.unpack_from('<3h', c, 12), 'marks': list(c[0x12:0x22])}
        self.character = len(s) > 100; self.picture_at = next(i for i in range(len(s) - 1, 1, -1) if s[i][:4] == b'\x10\0\0\0' and s[i][4:8] in (b'\x08\0\0\0', b'\x09\0\0\0'))
        self.weapons = [skeleton(x) if len(x) > 11 else [] for x in s[self.picture_at + 1:]]; last = self.picture_at
        if self.settings['armed'] and not self.character: last -= 1; self.weapons = [skeleton(s[last])]
        self.motions = s[2:last]; self.second = 52 if self.character else 16

    def there(self, i): return i < len(self.motions) and len(self.motions[i]) > 8

    def frames(self, i): return motion(self.motions[i], self.bones_of(i)) if self.there(i) else []

    def bones_of(self, i): return LEFT_OVER.get((self.name, i)) or (len(self.weapons[0]) if self.settings['armed'] and self.second <= i < 2 * self.second and self.weapons else len(self.bones))

    def world(self, i, frame, bones=None, turned=None):
        """Matrix and place of each bone (800BACEC): a bone hangs at the end of its parent."""
        bones = bones or self.bones; f = self.frames(i); place, turns = f[frame % len(f)] if f else ((0, 0, 0), [(0, 0, 0)] * len(bones)); root = turned or ((1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0)); out = []
        for k, (parent, _length, _part) in enumerate(bones): out.append(D.joined(root, (D.turn(*turns[k]), place)) if k == 0 else D.joined(out[parent], (D.turn(*turns[k]), (0, 0, bones[parent][1]))))
        return out

    def memory(self):
        m = D.Memory(); b = self.s[self.picture_at]
        for x, y, w, h, at in tim(b)[0]: m.put(x, y, w, h, b, at)
        return m


def drawn(part, place):
    pts = [D.placed(place, p) for p in part.points()]
    for idx, col, uv, clut, flags in part.polygons():
        if uv is None: yield D.Polygon([pts[i] for i in idx], col, blend=1 if flags & 2 else None)
        else: yield D.Polygon([pts[i] for i in idx], [tuple(min(255, c) for c in col[0])], uv, part.page & 0x19F, clut, 1 if flags & 2 else None)


def polygons(body, i=0, frame=0, turned=None, weapon=0):
    out = []
    for bones, k in ((body.bones, i), (body.weapons[weapon] if body.weapons and weapon is not None else None, i + body.second)):
        if not bones or k != i and not body.there(k): continue
        for place, (_parent, _length, part) in zip(body.world(k, frame, bones, turned), bones):
            if part: out += drawn(part, place)
    return out


def paint(ps, memory, w, h):
    c = D.Canvas(w, h); pts = [p for q in ps for p in q.at]
    if pts:
        k, x, y = D.fit(pts, w, h)
        for q in ps: q.at = [(k * p[0] + x, k * p[1] + y, p[2]) for p in q.at]
        c.paint(ps, memory)
    return c


class Stage:
    """A file of STAGE1 and STAGE2: a word of settings, one part for the ground and what stands on it each, a picture."""
    def __init__(self, b, name=''): self.name, self.s = name, sections(b); self.parts = [Part(x, 0) for x in self.s[1:-1]]

    def memory(self):
        m = D.Memory(); b = self.s[-1]
        for x, y, w, h, at in tim(b)[0]: m.put(x, y, w, h, b, at)
        return m

    def picture(self, w=480, h=270, turn=30, tilt=12, back=9000):
        """Seen from inside the ground, with depth."""
        view = D.times(D.turn(int(tilt * 4096 / 360), 0, 0), D.turn(0, int(turn * 4096 / 360), 0)); ps = []; f = w * .9
        for part in self.parts:
            for q in drawn(part, (view, (0, 1500, back))):
                if min(p[2] for p in q.at) > 200: q.at = [(w / 2 + f * p[0] / p[2], h * .55 + f * p[1] / p[2], p[2]) for p in q.at]; ps.append(q)
        c = D.Canvas(w, h); c.paint(ps, self.memory()); return c


class Game(F.Game):
    def body_files(self): return [n for n in sorted(self.sizes) if n.startswith('ENEMY') and n.endswith('.LZS') and 'SEFFECT' not in n]

    def body(self, which):
        """A monster by number, or a file by name (CLOUD, HICLOUD ...)."""
        name = 'ENEMY%03d' % int(which) if str(which).isdigit() else str(which).upper(); full = next(n for n in self.body_files() if n.endswith('/%s.LZS' % name)); return self.kept('body ' + name, lambda: Body(F.lzs(self.read(full)), name), last=12)

    def stage_files(self): return [n for n in sorted(self.sizes) if n.startswith('STAGE') and '/STAGE' in n]

    def stage(self, i): return self.kept('stage %d' % i, lambda: Stage(F.lzs(self.read(next(n for n in self.stage_files() if n.endswith('/STAGE%02d.LZS' % i)))), 'STAGE%02d' % i), last=4)


def check(g):
    bodies = bones = parts = count = frames = moves = weapons = 0; bad = []; gaps = []; spare = []
    def bone_list(name, b, sk):
        nonlocal parts, count
        e = 4 + 8 * len(sk)
        for p in sorted((p for _a, _l, p in sk if p), key=lambda p: p.at):
            while e < p.at:                                # parts that no bone asks for
                q = Part(b, e)
                if min(c for c, _q in q.lists) < 0 or q.end > p.at: break
                spare.append(name); e = q.end
            if p.at != e: gaps.append('%s %d to %d' % (name, e, p.at))
            e = max(e, p.end); parts += 1; count += p.count
        if e != len(b): gaps.append('%s %d to %d' % (name, e, len(b)))
    for n in g.body_files():
        x = Body(F.lzs(g.read(n)), n[7:-4]); bodies += 1; bones += len(x.bones); bone_list(x.name, x.s[0], x.bones)
        for i, w in enumerate(x.weapons):
            if not w: continue
            weapons += 1; bone_list('%s weapon %d' % (x.name, i), x.s[(x.picture_at + 1 if x.character else x.picture_at - 1) + i], w)
        for i, m in enumerate(x.motions):
            if len(m) == 4: continue
            try: f = x.frames(i); moves += 1; frames += len(f)
            except (EOFError, ValueError) as e: bad.append('%s %d: %s' % (x.name, i, e))
        b = x.s[x.picture_at]; _r, e = tim(b)
        if len(b) - e > 3: bad.append('%s picture: %d of %d' % (x.name, e, len(b)))
    print('%s %d bodies, %d bones, %d weapons, %d parts, %d polygons, %d motions with %d frames%s' % ('ok  ' if not bad else 'BAD ', bodies, bones, weapons, parts, count, moves, frames, '' if not bad else ' (%d bad: %s)' % (len(bad), bad[:6])))
    sbad = []; sparts = scount = 0
    for n in g.stage_files():
        b = F.lzs(g.read(n))
        if u32(b, 0) < 3: sbad.append(n); continue
        x = Stage(b, n)
        for k, p in enumerate(x.parts):
            sparts += 1; scount += p.count
            if len(p.b) - p.end not in (0, 1, 2, 3): sbad.append('%s %d: %d of %d' % (n, k, p.end, len(p.b)))
        _r, e = tim(x.s[-1])
        if len(x.s[-1]) - e > 3: sbad.append('%s picture %d of %d' % (n, e, len(x.s[-1])))
    print('%s %d grounds, %d parts, %d polygons%s' % ('ok  ' if not sbad else 'BAD ', len(g.stage_files()), sparts, scount, '' if not sbad else ' (%d: %s)' % (len(sbad), sbad[:6])))
    print('%s %d parts lie in %d files that no bone asks for; other bytes between parts: %s' % ('ok  ' if not gaps else 'BAD ', len(spare), len(set(spare)), ', '.join(gaps[:12]) or 'none')); return not bad and not sbad and not gaps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--list', action='store_true'); ap.add_argument('--body'); ap.add_argument('--picture', nargs=2); ap.add_argument('--stage', nargs=2); ap.add_argument('--obj', nargs=2)
    ap.add_argument('--motion', type=int, default=0); ap.add_argument('--frame', type=int, default=0); ap.add_argument('--turn', type=float, default=30); ap.add_argument('--weapon', type=int, default=0); ap.add_argument('--size', type=int, default=256); a = ap.parse_args(); g = Game(a.disc)
    import ff7_field as W
    if a.check: sys.exit(0 if check(g) else 1)
    if a.list:
        for n in g.body_files():
            x = Body(F.lzs(g.read(n)), n[7:-4]); who = (g.monster(int(x.name[5:])) or {}).get('name', '') if x.name.startswith('ENEMY') else ''
            print('%-9s %-20s %2d bones %4d polygons %2d motions%s' % (x.name, who, len(x.bones), sum(p.count for _a, _b, p in x.bones if p), sum(x.there(i) for i in range(len(x.motions))), ', %d weapons' % len(x.weapons) if x.weapons else ''))
    if a.body:
        x = g.body(a.body); print(x.name, x.settings); print('sections: %d; motions: %s' % (len(x.s), ' '.join('%d:%d' % (i, len(x.frames(i))) for i in range(len(x.motions)) if x.there(i))))
    root = D.turn(0, int(a.turn * 4096 / 360), 0), (0, 0, 0)
    if a.picture: x = g.body(a.picture[0]); c = paint(polygons(x, a.motion, a.frame, root, a.weapon), x.memory(), a.size, a.size); W.png(a.picture[1], c.w, c.h, c.rows())
    if a.stage: c = g.stage(int(a.stage[0])).picture(turn=a.turn); W.png(a.stage[1], c.w, c.h, c.rows())
    if a.obj:
        n = 0; out = []
        for q in polygons(g.body(a.obj[0]), a.motion, a.frame, None, a.weapon):
            out += ['v %.3f %.3f %.3f %.3f %.3f %.3f' % (*p, *(v / 255 for v in q.colours[k % len(q.colours)])) for k, p in enumerate(q.at)] + ['f %d %d %d' % tuple(n + 1 + k for k in t) for t in q.triangles()]; n += len(q.at)
        open(a.obj[1], 'w').write('\n'.join(out) + '\n')


if __name__ == '__main__': main()
