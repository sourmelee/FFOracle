#!/usr/bin/env python3
"""The figures of the fields of Final Fantasy VII for PlayStation: bones, parts, pictures, motions.

  python3 -B tools/ff7_models.py DISC --check                      # every byte of the nine members and of all fields' figures
  python3 -B tools/ff7_models.py DISC --list md1stin               # figures of a field with bones, parts, polygons and motions
  python3 -B tools/ff7_models.py DISC --picture md1stin 2 OUT.png [--motion 0] [--frame 0] [--turn 30] [--size 256]
  python3 -B tools/ff7_models.py DISC --obj md1stin 2 OUT.obj [--motion 0] [--frame 0]

FIELD/NAME.BSX has the figures of a field, FIELD/CLOUD.BCX and eight more those of the members, FIELD/FIELD.TDB the eyes and
mouths. How each number is used was read in FIELD.BIN: 800AC35C loads, 800ACC5C builds polygons, 800AEE24 moves bones, 800B1E40 lights.
Evidence: docs/games/ff7-psx-models.md. Pictures stay with you (clean-room rule).
"""
import argparse, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_field as W
import ff7_psx as F
import psx_3d as D
from ff7_psx import u16, s16, u32

#: last byte of a field's list of figures -> file of the member, in the order of the program
MEMBER_FILES = {1: 'CLOUD', 2: 'EARITH', 3: 'BALLET', 4: 'TIFA', 5: 'RED', 6: 'CID', 7: 'YUFI', 8: 'KETCY', 9: 'VINCENT'}
MEMBERS = {1: 'Cloud', 2: 'Aeris', 3: 'Barret', 4: 'Tifa', 5: 'Red XIII', 6: 'Cid', 7: 'Yuffie', 8: 'Cait Sith', 9: 'Vincent'}
#: the eight counts of a part: (corners, colours, picture, bytes)
KINDS = ((4, 4, True, 0x18), (3, 3, True, 0x14), (4, 1, True, 0xC), (3, 1, True, 0xC), (3, 1, False, 8), (4, 1, False, 8), (3, 3, False, 0x10), (4, 4, False, 0x14))
NORMALS, EYES, MOUTHS = 0x3F520, 0x3FCA4, 0x3FD94         # in FIELD.BIN: 240 directions, 7 eyes and 3 mouths for each face
LIGHT = 4096


class Motion:
    """16 bytes: frames, bones, three counts and places, pointer; then for each bone 8 bytes: which values move, turns, places (800AEE24)."""
    def __init__(self, b, at, bones, shift=0):
        self.frames, self.bones, self.rows_moved, self.at_moved, self.at_still, self.at_turns, p = struct.unpack_from('<6HI', b, at); self.b, self.p = b, (p & 0x7FFFFFFF) - shift
        self.count = bones; self.tracks = [struct.unpack_from('<8B', b, self.p + 4 + 8 * i) for i in range(bones)]

    def bone(self, i, frame):
        """Turns (of 256) and place of a bone in its parent, without its length."""
        flags, rx, ry, rz, tx, ty, tz, _x = self.tracks[i]; b, p, n = self.b, self.p, self.frames; f = frame % max(1, n)
        t = [b[p + self.at_turns + n * v + f] if flags >> k & 1 else v for k, v in enumerate((rx, ry, rz))]
        s = [s16(b, p + self.at_moved + 2 * (n * v + f)) if flags >> 4 + k & 1 else 0 if v == 255 else s16(b, p + self.at_still + 2 * v) for k, v in enumerate((tx, ty, tz))]
        return t, s

    def span(self):
        """(first byte, byte after the last) of its data, as far as the bones ask for it."""
        e = 4 + 8 * self.count
        for fl, *v in self.tracks:
            for k in range(3):
                if fl >> k & 1: e = max(e, self.at_turns + self.frames * (v[k] + 1))
                if fl >> 4 + k & 1: e = max(e, self.at_moved + 2 * self.frames * (v[3 + k] + 1))
                elif v[3 + k] != 255: e = max(e, self.at_still + 2 * v[3 + k] + 2)
        return self.p, self.p + e


class Part:
    """32 bytes: shown, bone, corners, places in pictures; eight counts; places of colours, polygons ...; pointer to a flag word and the corners."""
    def __init__(self, b, at, shift=0):
        self.shown, self.bone, self.corners, self.uvs = b[at:at + 4]; self.counts = tuple(b[at + 4:at + 12]); self.zero, self.at_polygons, self.at_uv, self.at_settings, self.at_control, self.packets, p, self.last = struct.unpack_from('<6H2I', b, at + 12)
        self.b, self.p = b, (p & 0x7FFFFFFF) - shift

    def points(self): return [struct.unpack_from('<3h', self.b, self.p + 4 + 8 * i) for i in range(self.corners)]

    def polygons(self):
        """[(corners, [(r, g, b, direction)], places or None, setting, control)]"""
        b = self.b; q = self.p + self.at_polygons; uv, st, ct = self.p + self.at_uv, self.p + self.at_settings, self.p + self.at_control
        for n, (corners, colours, picture, size) in zip(self.counts, KINDS):
            for _ in range(n):
                idx = b[q:q + corners]; col = [tuple(b[q + 4 + 4 * k:q + 8 + 4 * k]) for k in range(colours)]; places = setting = control = None
                if picture:
                    w = b[q + 4 + 4 * colours:q + 4 + 4 * colours + corners]; places = [(b[uv + 2 * k], b[uv + 2 * k + 1]) for k in w]; control = b[ct]; ct += 1; setting = u32(b, st + 4 * (control & 15))
                yield idx, col, places, setting, control
                q += size
        self.end = q, ct

    @property
    def pictured(self): return sum(self.counts[:4])


class Model:
    def __init__(self, bones, parts, motions, face=None, light=None, memory_of=None, name='', scale=512):
        self.bones, self.parts, self.motions, self.face, self.light, self.name, self.scale = bones, parts, motions, face, light, name, scale; self.pictures = memory_of

    def world(self, motion, frame, root=((1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0))):
        """Matrix and place of every bone (800AEE24): a bone hangs at its own length on the third axis of its parent."""
        out = []
        for i, (length, parent, _part) in enumerate(self.bones):
            t, s = self.motions[motion].bone(i, frame) if self.motions else ((0, 0, 0), (0, 0, 0)); own = D.turn(*t, full=256), (s[0], s[1], s[2] + length); out.append(D.joined(root if parent == 255 else out[parent], own))
        return out


def bones(b, at, n): return [struct.unpack_from('<hBB', b, at + 4 * i) for i in range(n)]


class Figures:
    """All figures of a field."""
    def __init__(self, game, field):
        self.game, self.field = game, field; self.b = F.lzs(game.read(field.file + '.BSX')); b = self.b; self.at = m = u32(b, 4) & 0x7FFFFFFF; self.count, self.at_pictures, self.at_free = u32(b, m + 4), u32(b, m + 8), u32(b, m + 12)
        self.list = field.models; self.models = [self._model(i) for i in range(self.count)]

    def record(self, i):
        m = self.at + 16 + 48 * i; b = self.b; first = lambda k: b[m + k] - 256 * (b[m + k] > 127)
        return {'at': m, 'scale': u16(b, m + 2), 'place': m + u32(b, m + 4), 'bones': (first(0x12), b[m + 0x17]), 'parts': (first(0x1E), b[m + 0x23]), 'motions': (first(0x2A), b[m + 0x2F]),
                'around': tuple(b[m + 8:m + 11]), 'lights': [(struct.unpack_from('<3h', b, m + 0xC + 12 * k), tuple(b[m + 0x14 + 12 * k:m + 0x17 + 12 * k])) for k in range(3)]}

    def _model(self, i):
        r = self.record(i); e = self.list[i] if i < len(self.list) else (0,) * 8; b, p = self.b, r['place']; base = MEMBER_FILES.get(e[7]); nb, np, nm = r['bones'][1], r['parts'][1], r['motions'][1]
        if base and not nb: own = self.game.member_model(e[7]); bo, pa, mo = list(own.bones), list(own.parts), list(own.motions)
        else: bo, pa, mo = bones(b, p, nb), [Part(b, p + 4 * nb + 32 * k) for k in range(np)], []
        q = p + 4 * nb + 32 * np; mine = [Motion(b, q + 16 * k, len(bo)) for k in range(nm)]
        if nm: mo = mo[:max(0, r['motions'][0])] + mine
        return Model(bo, pa, mo, e[0], (r['around'], r['lights']), self.pictures, MEMBERS.get(e[7], ''), r['scale'])

    def rects(self):
        """[(x, y, w, h, place)] of the pictures (800AD7B8)."""
        b = self.b; t = self.at + self.at_pictures; return [(x, y, w, h, t + at) for w, h, x, y, at in (struct.unpack_from('<4HI', b, t + 8 + 12 * k) for k in range(b[t + 4]))]

    def faces(self):
        """[(kind, place, bytes, number or (x, y, w, h))]: eyes and mouths that this field brings along (800AD858): 0 goes to a place in memory, 1 a picture of FIELD.TDB, 2 colours of a face, 3 straight into the picture memory."""
        b = self.b; t = self.at + self.at_pictures; o = b[t + 5] << 16 | u16(b, t + 6); q = t + o; out = []
        if o:
            for k in range(u32(b, q)):
                kind, at, size = struct.unpack_from('<3I', b, q + 8 + 20 * k); out.append((kind, q + at, size, struct.unpack_from('<4H', b, q + 20 + 20 * k) if kind == 3 else u32(b, q + 20 + 20 * k)))
        return out

    def pictures(self, eyes=1, mouth=1, face=0):
        """Picture memory with the own pictures, and the eyes and mouth of a face as figure 0 has them (800B1C7C)."""
        m = D.Memory()
        for x, y, w, h, at in self.rects(): m.put(x, y, w, h, self.b, at)
        self.game.put_face(m, face, eyes, mouth); return m


class Game(W.Game):
    def member_model(self, k):
        def make():
            b = F.lzs(self.read('FIELD/%s.BCX' % MEMBER_FILES[k])); m = u32(b, 4); nb, np, nm = b[m + 2], b[m + 3], b[m + 4]; off_p, off_m, p = u16(b, m + 0x18), u16(b, m + 0x1A), u32(b, m + 0x1C) & 0x7FFFFFFF
            out = Model(bones(b, p, nb), [Part(b, p + off_p + 32 * i) for i in range(np)], [Motion(b, p + off_m + 16 * i, nb) for i in range(nm)], name=MEMBERS[k]); out.b, out.at = b, m; return out
        return self.kept('member model %d' % k, make)

    @property
    def faces(self):
        """FIELD.TDB: 127 pictures of 32 x 32 dots, 34 lists of 16 colours."""
        def make():
            b = F.lzs(self.read('FIELD/FIELD.TDB')); n, c, at, ac = u16(b, 4), u16(b, 6), u32(b, 8), u32(b, 12); return b, n, c, at, ac
        return self.kept('faces', make)

    def put_face(self, m, face, eyes=1, mouth=1):
        b, n, c, at, ac = self.faces; t = self.program('FIELD/FIELD.BIN')[1]
        if face is None or face > 32: return
        for k in (0, 1): m.put(0x300 + 8 * k, 0x100, 8, 32, b, at + 0x200 * min(n - 1, t[EYES + 7 * face + eyes + (k and 0)]))
        m.put(0x300, 0x1A0, 8, 32, b, at + 0x200 * min(n - 1, t[MOUTHS + 3 * face + mouth])); m.put(0x140, 0x1E0, 16, 1, b, ac + 0x20 * face)

    def directions(self):
        def make(): t = self.program('FIELD/FIELD.BIN')[1]; return [tuple(x / LIGHT for x in struct.unpack_from('<3h', t, NORMALS + 8 * i)) for i in range(240)]
        return self.kept('directions', make)

    def figures(self, field): return self.kept('figures ' + field.name, lambda: Figures(self, field))


def lit(colour, normal, light, turned):
    """Colour under three lights (800B1E40 sets them, 800B2598 reckons)."""
    around, lights = light; n = D.moved(turned, normal); k = [a / 255 for a in around]
    for d, c in lights:
        s = max(0., -0. + sum(x * y / LIGHT for x, y in zip(d, n)))
        for i in range(3): k[i] += s * c[i] / 255
    return tuple(min(255., colour[i] * k[i]) for i in range(3))


def polygons(game, model, motion=0, frame=0, root=((1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0)), light=True):
    """Everything a figure shows, corners in the world, colours lit."""
    pose = model.world(motion, frame) if model.motions else [((1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0))] * len(model.bones); dirs = game.directions(); out = []
    for part in model.parts:
        m = pose[part.bone]; pts = [D.placed(root, D.placed(m, p)) for p in part.points()]
        for idx, col, uv, setting, control in part.polygons():
            c = [lit(x[:3], dirs[x[3] % 240], model.light, m[0]) if light and model.light else x[:3] for x in col]; page = clut = 0; blend = None
            if uv is not None:
                kind = setting & 63; page = setting >> 8 & 31 | (setting >> 6 & 3) << 7; clut = (setting >> 16 & 63) | (setting >> 22 & 511) << 6; blend = control >> 5 & 3 if control & 16 else None
            out.append(D.Polygon([pts[i] for i in idx], c, uv, page, clut, blend))
    return out


def picture(game, figures, i, motion=0, frame=0, angle=30, size=256):
    """RGBA picture of a figure seen from the front, turned by ``angle`` degrees."""
    model = figures.models[i]; root = D.turn(0, int(angle * 4096 / 360), 0), (0, 0, 0); ps = polygons(game, model, motion, frame, root); pts = [p for q in ps for p in q.at]
    if not pts: return D.Canvas(size, size)
    k, x, y = D.fit(pts, size, size); c = D.Canvas(size, size)
    for q in ps: q.at = [(k * p[0] + x, k * p[1] + y, p[2]) for p in q.at]
    c.paint(ps, figures.pictures(face=model.face)); return c


def obj(game, figures, i, motion=0, frame=0):
    lines = ['# figure %d of %s, motion %d, frame %d' % (i, figures.field.name, motion, frame)]; n = 0
    for q in polygons(game, figures.models[i], motion, frame, light=False):
        lines += ['v %.3f %.3f %.3f %.3f %.3f %.3f' % (*p, *(v / 255 for v in q.colours[k % len(q.colours)])) for k, p in enumerate(q.at)]
        lines += ['f %d %d %d' % tuple(n + 1 + k for k in t) for t in q.triangles()]; n += len(q.at)
    return '\n'.join(lines) + '\n'


def spans(model, own):
    """Bytes a figure uses of its file: [(from, to)]; a part's end is the next even place."""
    out = []
    for p in model.parts:
        if p.b is not own: continue
        list(p.polygons()); q, ct = p.end; sets = {c & 15 for *_x, c in p.polygons() if c is not None}
        out += [(p.p, p.p + 4 + 8 * p.corners), (p.p + p.at_polygons, q)]
        if p.pictured: out += [(p.p + p.at_uv, p.p + p.at_uv + 2 * p.uvs), (p.p + p.at_settings, p.p + p.at_settings + 4 * (max(sets) + 1)), (p.p + p.at_control, ct)]
    out += [m.span() for m in model.motions if m.b is own]
    return out


def left(b, used):
    """Bytes nobody uses: [(from, to, all zero)]"""
    p, out = 0, []
    for a, e in sorted(used):
        if a > p: out.append((p, a, not any(b[p:a])))
        p = max(p, e)
    if p < len(b): out.append((p, len(b), not any(b[p:])))
    return out


def check(g):
    ok = True; total = [0] * 6; gaps = []; bad = []
    def one(name, b, used, model=None):
        for a, e, zero in left(b, used):
            if e - a >= 4 or e & 3 and e != len(b): gaps.append((name, a, e, zero))   # up to 3 bytes before a multiple of 4 are whatever lay there
    for k in MEMBER_FILES:
        m = g.member_model(k); one(MEMBER_FILES[k], m.b, spans(m, m.b) + [(0, 8), (m.at, len(m.b))])
        for p in m.parts:
            if len(list(p.polygons())) != sum(p.counts) or p.p + p.at_polygons != p.p + 4 + 8 * p.corners: bad.append((MEMBER_FILES[k], p.p))
    for number, name in enumerate(g.fields_list()):
        f = g.field(name)
        if not f.there: continue
        s = g.figures(f); b = s.b; used = [(0, 8), (s.at, s.at + 16 + 48 * s.count)]; total[0] += 1
        if s.count != len(f.models): bad.append((name, 'figures %d, list %d' % (s.count, len(f.models))))
        for i, m in enumerate(s.models):
            r = s.record(i); used += [(r['place'], r['place'] + 4 * r['bones'][1] + 32 * r['parts'][1] + 16 * r['motions'][1])] + spans(m, b); total[1] += 1; total[2] += r['parts'][1]; total[3] += r['motions'][1]
            e = f.models[i] if i < len(f.models) else None
            if e and (len(m.bones), len(m.parts), len(m.motions)) != tuple(e[1:4]): bad.append((name, i, (len(m.bones), len(m.parts), len(m.motions)), e))
            for p in m.parts:
                if p.b is b:
                    total[4] += sum(p.counts)
                    if p.at_polygons != 4 + 8 * p.corners or p.bone >= len(m.bones): bad.append((name, i, 'part'))
        t = s.at + s.at_pictures; own = [(a, a + 2 * w * h) for _x, _y, w, h, a in s.rects()]; used += [(t, t + 8 + 12 * max(1, b[t + 4]))] + own; faces = s.faces(); total[5] += len(faces)
        if faces: q = t + (b[t + 5] << 16 | u16(b, t + 6)); used += [(q, q + 8 + 20 * len(faces))] + [(a, a + n) for _k, a, n, _x in faces]
        if own and max(e for _a, e in own) != t + u32(b, t): bad.append((name, 'pictures'))
        one(name, b, used)
        g._kept.pop('figures ' + f.name, None) if hasattr(g, '_kept') else None
    print('%d fields, %d figures, %d own parts, %d own motions, %d polygons, %d faces of their own' % tuple(total))
    print('%s counts agree with the lists of the fields%s' % ('ok  ' if not bad else 'BAD ', '' if not bad else ': %d do not: %s' % (len(bad), bad[:6])))
    print('%s bytes no figure asks for: %s' % ('ok  ' if len(gaps) <= 5 else 'BAD ', ', '.join('%s %d to %d' % x[:3] for x in gaps[:12]))); return not bad and len(gaps) <= 5


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--list'); ap.add_argument('--picture', nargs=3); ap.add_argument('--obj', nargs=3)
    ap.add_argument('--motion', type=int, default=0); ap.add_argument('--frame', type=int, default=0); ap.add_argument('--turn', type=float, default=30); ap.add_argument('--size', type=int, default=256); a = ap.parse_args(); g = Game(a.disc)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.list:
        s = g.figures(g.field(a.list))
        for i, m in enumerate(s.models): print('%2d %-10s face %3d  %2d bones %2d parts %4d polygons  motions: %s' % (i, m.name, m.face, len(m.bones), len(m.parts), sum(sum(p.counts) for p in m.parts), ' '.join('%d' % x.frames for x in m.motions)))
    if a.picture:
        c = picture(g, g.figures(g.field(a.picture[0])), int(a.picture[1]), a.motion, a.frame, a.turn, a.size); W.png(a.picture[2], c.w, c.h, c.rows())
    if a.obj: open(a.obj[2], 'w').write(obj(g, g.figures(g.field(a.obj[0])), int(a.obj[1]), a.motion, a.frame))


if __name__ == '__main__': main()
