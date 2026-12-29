#!/usr/bin/env python3
"""A field of Final Fantasy VII for PlayStation as one finds it on entering: the picture, the floor, and the people where their first scripts put them.

  python3 -B tools/ff7_scene.py DISC --check                    # the rule of facing against all ways from field to field; every figure named is there
  python3 -B tools/ff7_scene.py DISC --list md1stin [--progress N]            # people: figure, place, facing, shown or hidden; what the field asks about the story
  python3 -B tools/ff7_scene.py DISC md1stin OUT.png [--progress N] [--hidden] [--floor]   # the picture with the people in it (--hidden: also those the script hides; --floor: the floor's edges)

DISC as in ff7_psx.py. The scripts that run at once are followed to the first command that waits (`Moment`), with the saved numbers of a new game and the story's progress at N. A figure stands in the first frame of its first motion, its numbers times
its scale over 4,096 (512 is an eighth), its up (less y) along the field's z, its front (less z) turned to its facing: facing 0 looks along less y, 64 along more x [MEDIUM: 754 ways from
field to field, see `facing_check`]. It is seen through the field's view; its dots lie a quarter of their distance deep among the tiles of layer 2 [MEDIUM].
Pictures stay with you (clean-room rule). Evidence: docs/games/ff7-psx-field.md.
"""
import argparse, collections, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_field as W
import ff7_models as M
import psx_3d as D


def yaw(facing):
    """The way a figure's front points on the floor, as an angle from the x axis toward y, for a facing of 0 to 255."""
    return facing * 2 * math.pi / 256 + 3 * math.pi / 2


def root(at, facing, scale):
    """(matrix, place) that sets a figure's own numbers into the field: x across, less y up, less z ahead."""
    c, s = math.cos(yaw(facing)), math.sin(yaw(facing)); k = scale / 4096
    return (-s * k, 0, -c * k, c * k, 0, -s * k, 0, -k, 0), at


def seen(view, p):
    """(across, down, distance) of a place of the field, counted from the middle of the screen, or None behind the eye."""
    m, t, far = view; v = [m[3 * i] * p[0] + m[3 * i + 1] * p[1] + m[3 * i + 2] * p[2] + t[i] for i in range(3)]
    return (v[0] * far / v[2], v[1] * far / v[2], v[2]) if v[2] > 0 else None


PROGRESS = 0                                                                         # the place of the story's progress among the saved numbers: 16 bits, read as memory 2:0 (391 of 703 fields compare it)
SAVED = 1280
WAITS = {0x02, 0x03, 0x05, 0x06, 0x09, 0x20, 0x21, 0x24, 0x29, 0x40, 0x48, 0x49, 0x67, 0x6C, 0x70, 0xA3, 0xA8, 0xA9, 0xAA, 0xAC, 0xAD, 0xAF, 0xB0, 0xB1, 0xC0, 0xC2, 0xC4, 0xD9, 0xDE, 0xF9, 0xFF, 0x0E, 0x07}   # commands that keep a script from going on in the same moment
STARTED = {0xA8, 0xA9, 0xAD, 0xC0, 0xC2}


def at_progress(n, kept=None):
    """The saved numbers (1,280 bytes, all zero as in a new game or `kept`) with the story's progress at n."""
    b = bytearray(kept or bytes(SAVED)); b[PROGRESS:PROGRESS + 2] = (n & 0xFFFF).to_bytes(2, 'little'); return b


def progress_of(field):
    """(the numbers this field's scripts compare the story's progress with, the numbers they set it to), each sorted."""
    asked = set(); given = set()
    for who in range(len(field.people)):
        for a, b in field.scripts(who).values():
            for _p, c, x in field.steps(a, b):
                if 0x16 <= c <= 0x19 and x[0] == 0x20 and x[1] == PROGRESS: asked.add(int.from_bytes(x[3:5], 'little'))
                elif c == 0x81 and x[0] == 0x20 and x[1] == PROGRESS: given.add(int.from_bytes(x[2:4], 'little'))
    return sorted(asked), sorted(given)


def _compare(a, how, b):
    return (a == b, a != b, a > b, a < b, a >= b, a <= b, a & b, a ^ b, a | b, a >> (b & 15) & 1, not a >> (b & 15) & 1)[how] if how < 11 else False


class Moment:
    """What the scripts of a field do in the moment one enters it: every person's script that runs at once, from its start to its first end and on from there up to the first command that waits, or a
    jump back. `kept`: the saved numbers (`at_progress`); `party`: who is in it (Cloud alone as in a new game). Jumps are followed, numbers worked out; chance counts as 0, and what a script
    asks of another person's scripts is not run. `people`: {person: {figure, character, at, facing, shown}} as `Field.standing` has it; `pieces`: {piece of the picture: bits of the states seen};
    `other`: the saved places other than the progress that a jump hung on; `lost`: persons whose script led to something this does not know."""
    def __init__(self, field, kept=None, party=(0,)):
        self.field = field; self.saved = bytearray(kept or bytes(SAVED)); self.here = bytearray(256); self.party = tuple(party); self.people = {}; self.pieces = {}; self.other = set(); self.lost = {}; self.asked = 0
        runs = [field.scripts(who).get(0) for who in range(len(field.people))]; go = {}
        for who, r in enumerate(runs):                                                # first everybody up to the first end, then everybody on from there, as the game does it before one sees the field
            if r and r[1] > r[0]: go[who] = self._run(who, *r)
        for who, p in go.items():
            if p is not None and p < runs[who][1]: self._run(who, p, runs[who][1], runs[who][0])

    def _read(self, bank, at, wide):
        if bank in (5, 6): m, base = self.here, 0
        elif bank in W.BANK: m, base = self.saved, W.BANK[bank]; at_ = base + at; self._hung.add(at_)
        else: return 0
        return m[base + at] | (m[base + at + 1] << 8 if wide and base + at + 1 < len(m) else 0)

    def _write(self, bank, at, v, wide):
        if bank in (5, 6): m, base = self.here, 0
        elif bank in W.BANK: m, base = self.saved, W.BANK[bank]
        else: return
        m[base + at] = v & 255
        if wide and base + at + 1 < len(m): m[base + at + 1] = v >> 8 & 255

    def _run(self, who, p, end, first=None):
        """Runs from p; the place behind the first end, or None when it stopped."""
        f = self.field; code = f.part('script'); commands, _special = W.language(); e = self.people.setdefault(who, {}); steps = 0; floor = first if first is not None else p
        wide_banks = (2, 4, 12, 14, 7, 6)
        while floor <= p < end:
            steps += 1; n = W.step(code, p); c = code[p]; x = code[p + 1:p + n]; self._hung = set()
            if not n or steps > 4000: self.lost[who] = p; return None
            if c == 0: return p + n
            o = commands.get(c) if c not in (0x0F, 0x28) else None; v = []; refs = []
            if o and o.get('operands'):
                nib = [m for b in x[:o.get('banks', 0)] for m in (b >> 4, b & 15)]; at = o.get('banks', 0)
                for k, spec in enumerate(o['operands']):
                    kind = spec.partition(':')[0]; size = W.SIZE[kind]; raw = int.from_bytes(x[at:at + size], 'little'); half = o['from'][k] if 'from' in o else 0; bank = nib[half - 1] if half and half <= len(nib) else 0; refs.append((bank, raw & 255, p + 1 + at + raw))
                    if kind == 'r': v.append(raw)
                    elif kind in ('v1', 'v2', 's2') and bank:
                        w = self._read(bank, raw & 255, bank in wide_banks); v.append((w ^ 0x8000) - 0x8000 if kind == 's2' and bank in wide_banks else w)
                    else: v.append((raw ^ 0x8000) - 0x8000 if kind in ('s', 's2') else raw)
                    at += size
            if c in (0x10, 0x11): p = refs[0][2]; continue
            if c in (0x12, 0x13): return None                                         # back: a loop
            if 0x14 <= c <= 0x19:
                self.other |= self._hung - {PROGRESS, PROGRESS + 1}
                p = p + n if _compare(v[0], v[2], v[1]) else refs[3][2]; continue
            if c in (0xCB, 0xCC): p = p + n if v[0] in self.party else refs[1][2]; self.asked += 1; continue
            if c in (0x30, 0x31, 0x32): p = refs[1][2]; continue                     # no button is held
            if c == 0xA0: e['character'] = v[0]
            elif c == 0xA1: e['figure'] = v[0]
            elif c in (0xA5, 0xA6, 0xA7): e['at'] = (v[0], v[1], v[2] if c != 0xA6 else f.height(v[0], v[1], v[2])); e['triangle'] = v[-1] if c != 0xA7 else None
            elif c == 0xB3: e['facing'] = v[0] & 255
            elif c == 0xA4: e['shown'] = bool(v[0])
            elif c == 0xE0: self.pieces[v[0]] = self.pieces.get(v[0], 0) | 1 << (v[1] & 7)
            elif c == 0xE1: self.pieces[v[0]] = self.pieces.get(v[0], 0) & ~(1 << (v[1] & 7))
            elif c == 0xE4: self.pieces[v[0]] = 0
            elif c == 0xCA: self.party = tuple(m for m in v if m < 9)
            elif c == 0xC8: self.party = self.party + (v[0],) if v[0] not in self.party else self.party
            elif c == 0xC9: self.party = tuple(m for m in self.party if m != v[0])
            elif 0x76 <= c <= 0x9C and c not in (0x7E, 0x7F):
                bank, at_ = refs[0][0], v[0]; wide = bank in wide_banks; old = self._read(bank, at_, wide); a = v[1] if len(v) > 1 else 1
                new = {0x76: min(255, old + a), 0x77: min(32767, old + a), 0x78: max(0, old - a), 0x79: max(0, old - a), 0x7A: min(255, old + 1), 0x7B: min(32767, old + 1), 0x7C: max(0, old - 1), 0x7D: max(0, old - 1), 0x80: a, 0x81: a, 0x82: old | 1 << (a & 15), 0x83: old & ~(1 << (a & 15)),
                       0x84: old ^ 1 << (a & 15), 0x85: old + a, 0x86: old + a, 0x87: old - a, 0x88: old - a, 0x89: old * a, 0x8A: old * a, 0x8B: old // a if a else old, 0x8C: old // a if a else old, 0x8D: old % a if a else old, 0x8E: old % a if a else old, 0x8F: old & a, 0x90: old & a,
                       0x91: old | a, 0x92: old | a, 0x93: old ^ a, 0x94: old ^ a, 0x95: old + 1, 0x96: old + 1, 0x97: old - 1, 0x98: old - 1, 0x99: 0, 0x9A: old & 0xFF00 | a & 255, 0x9B: old & 255 | (a & 255) << 8, 0x9C: (v[1] & 255 | (v[2] & 255) << 8) if len(v) > 2 else old}.get(c, old)
                self._write(bank, at_, new, wide)
            elif c == 0x60: e['leaves'] = v[0]; return None
            elif c in WAITS: e['waits'] = c; return None
            p += n
        if not floor <= p <= end: self.lost[who] = p
        return None


def people(moment):
    """The people of a `Moment` that have a figure and a place: [(person, {figure, at, facing, shown ...})]."""
    return [(who, e) for who, e in sorted(moment.people.items()) if 'figure' in e and 'at' in e]


def scene(game, field, hidden=False, floor=False, with_people=True, moment=None):
    """(width, height, RGBA, names of who was drawn) of a field in a `Moment` (a new game if none is given): its people and the pieces of the picture its scripts show then.
    ``with_people=False`` leaves the people out (for the floor alone)."""
    moment = moment or Moment(field); base = field.picture(pieces=moment.pieces); figs = game.figures(field); view = field.view
    if base is None: return None
    w, h, _rgb, x0, y0 = base; c = D.Canvas(w, h); drawn = []
    for who, e in people(moment) if with_people else ():
        if not (hidden or e.get('shown', True)) or not 0 <= e['figure'] < len(figs.models): continue
        model = figs.models[e['figure']]
        if not model.parts: continue
        ps = M.polygons(game, model, 0, 0, root(e['at'], e.get('facing', 0), model.scale)); ok = True
        for q in ps:
            at = [seen(view, p) for p in q.at]
            if None in at: ok = False; break
            q.at = [(x - x0, y - y0, d / 4) for x, y, d in at]
        if not ok: continue
        c.paint(ps, figs.pictures(face=model.face)); drawn.append('%d %s' % (who, model.name or 'figure %d' % e['figure']))
    dots = [(c.deep[i], i % w + x0, i // w + y0, d[0], d[1], d[2]) for i, d in enumerate(c.dots) if d[3]]
    w, h, rgb, x0, y0 = field.picture(layer=dots, pieces=moment.pieces)
    if floor:
        rgb = bytearray(rgb)
        for corners, _near in field.floor:
            q = [seen(view, k) for k in corners]
            if None in q: continue
            for (ax, ay, _a), (bx, by, _b) in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
                n = int(max(abs(bx - ax), abs(by - ay))) + 1
                for i in range(n + 1 if n < 4000 else 0):
                    x = int(ax + (bx - ax) * i / n) - x0; y = int(ay + (by - ay) * i / n) - y0
                    if 0 <= x < w and 0 <= y < h: rgb[4 * (y * w + x):4 * (y * w + x) + 4] = b'\0\xff\0\xff'
        rgb = bytes(rgb)
    return w, h, rgb, drawn


def fields(game):
    for i in range(W.FIELDS):
        try:
            f = game.field(i)
            if len(f.part('gates')) < 740: continue                                # a stand-in
        except Exception: continue
        yield f


def facing_check(game):
    """Who comes into a field through a way stands near the way back and looks away from it. For every way whose place of arrival lies 5 to 400 from the middle of the nearest way out of the
    field it leads to: the cosine between that direction and the front, for the eight ways a facing could be read (turning either way, starting at each quarter). (ways, {(sense, quarter): mean})."""
    gates = {}
    for f in fields(game): gates[f.number] = f.gates
    total = collections.Counter(); n = 0
    for a in gates.values():
        for e in a['exits']:
            b = gates.get(e['field'])
            if not b or not b['exits']: continue
            px, py = e['arrive']; near = min((math.hypot(px - (x['from'][0] + x['to'][0]) / 2, py - (x['from'][1] + x['to'][1]) / 2), (x['from'][0] + x['to'][0]) / 2, (x['from'][1] + x['to'][1]) / 2) for x in b['exits'])
            if not 5 <= near[0] <= 400: continue
            away = math.atan2(py - near[2], px - near[1]); n += 1
            for sense in (1, -1):
                for quarter in range(4): total[(sense, quarter)] += math.cos(sense * e['facing'] * 2 * math.pi / 256 + quarter * math.pi / 2 - away)
    return n, {k: v / n for k, v in total.items()} if n else {}


def inside(corners, x, y):
    (ax, ay, _a), (bx, by, _b), (cx, cy, _c) = corners; s = (bx - ax) * (y - ay) - (by - ay) * (x - ax), (cx - bx) * (y - by) - (cy - by) * (x - bx), (ax - cx) * (y - cy) - (ay - cy) * (x - cx)
    return all(v >= 0 for v in s) or all(v <= 0 for v in s)


def check(game):
    c = collections.Counter(); bad = []; numbers = set()
    for f in fields(game):
        try: figs = game.figures(f); st = f.standing
        except Exception as x: c['fields without figures'] += 1; continue
        c['fields'] += 1
        for who, e in st.items():
            c['people'] += 1; c['with a figure'] += 'figure' in e
            if 'figure' in e and not 0 <= e['figure'] < len(figs.models): bad.append('%s: person %d names figure %d of %d' % (f.name, who, e['figure'], len(figs.models)))
        asked, given = progress_of(f); c['fields that ask for the progress'] += bool(asked); c['fields that set it'] += bool(given); numbers |= set(asked); placed = set(); looks = set(); named = set(); there = collections.defaultdict(int)
        for layer in f.layers():
            for t in layer: there[t[7] & 127] |= t[8]
        for n in [0] + [a for a in asked if a]:
            m = Moment(f, at_progress(n)); c['moments'] += 1; bad += ['%s: a script of person %d leads to %Xh, which is not known' % (f.name, w, p) for w, p in m.lost.items()]
            looks.add((tuple((w, e.get('at'), e.get('facing'), e.get('shown')) for w, e in people(m)), tuple(sorted(m.pieces.items()))))
            if n == 0:
                c['as a new game: with a place'] += len(people(m)); c['as a new game: hidden'] += sum(e.get('shown') is False for e in m.people.values()); c['fields that hang on other saved numbers'] += bool(m.other); c['fields that ask who is in the party'] += bool(m.asked)
                c['pieces of pictures switched'] += len(m.pieces); c['pieces of pictures switched that the picture has'] += sum(not v or bool(there[p] & v) for p, v in m.pieces.items())
            for w, e in m.people.items():
                if 'at' in e and 'figure' in e: named.add(w)
                if 'at' in e and e.get('triangle') is not None and (w, e['at'][:2], e['triangle']) not in placed:
                    placed.add((w, e['at'][:2], e['triangle'])); c['places with a triangle'] += 1; k = e['triangle']; c['places inside the triangle they name'] += k < len(f.floor) and inside(f.floor[k][0], *e['at'][:2])
        c['people with a place at some moment'] += len(named); c['fields that look different at different moments'] += len(looks) > 1
    c['numbers of the progress compared'] = len(numbers); n, means = facing_check(game); best = max(means, key=means.get) if means else None; c['ways'] = n
    if best != (1, 3): bad.append('the rule of facing does not fit best: %s' % best)
    return c, bad, means


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('field', nargs='?'); ap.add_argument('out', nargs='?')
    ap.add_argument('--check', action='store_true'); ap.add_argument('--list'); ap.add_argument('--hidden', action='store_true'); ap.add_argument('--floor', action='store_true'); ap.add_argument('--progress', type=int, default=0, help='the progress of the story, 0 (a new game) to 1999'); a = ap.parse_args()
    g = M.Game(a.disc)
    if a.check:
        c, bad, means = check(g); print('\n'.join(bad[:20])); print('%s: %s' % ('BAD' if bad else 'ok', dict(c)))
        print('facing, mean cosine for each reading (sense, quarter): %s' % ', '.join('%s %.3f' % (k, v) for k, v in sorted(means.items(), key=lambda kv: -kv[1]))); return 1 if bad else 0
    if a.list:
        f = g.field(int(a.list) if a.list.isdigit() else a.list); figs = g.figures(f); m = Moment(f, at_progress(a.progress)); asked, given = progress_of(f)
        print('the story\'s progress is compared with %s; set to %s; other saved places asked: %s' % (asked or 'nothing', given or 'nothing', sorted(m.other) or 'none'))
        for who, e in sorted(m.people.items()):
            if not e: continue
            name = figs.models[e['figure']].name if 'figure' in e and 0 <= e['figure'] < len(figs.models) else ''
            print('person %2d %-8s figure %-3s %-8s at %-22s facing %-4s %s' % (who, f.people[who], e.get('figure', '-'), name, e.get('at', '-'), e.get('facing', '-'), {True: 'shown', False: 'hidden', None: ''}[e.get('shown')]))
        print('pieces of the picture: %s' % (', '.join('%d: %s' % (p, bin(v)[2:]) for p, v in sorted(m.pieces.items())) or 'none switched'))
    if a.field and a.out:
        if os.path.abspath(a.out).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.out) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a place outside it, or local/')
        f = g.field(int(a.field) if a.field.isdigit() else a.field); r = scene(g, f, a.hidden, a.floor, moment=Moment(f, at_progress(a.progress)))
        if r is None: sys.exit('this field has no picture')
        W.png(a.out, r[0], r[1], r[2]); print('%d people drawn: %s' % (len(r[3]), ', '.join(r[3])))


if __name__ == '__main__':
    sys.exit(main())
