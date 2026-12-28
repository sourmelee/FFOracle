#!/usr/bin/env python3
"""A field of Final Fantasy VII for PlayStation as one finds it on entering: the picture, the floor, and the people where their first scripts put them.

  python3 -B tools/ff7_scene.py DISC --check                    # the rule of facing against all ways from field to field; every figure named is there
  python3 -B tools/ff7_scene.py DISC --list md1stin             # people: figure, place, facing, shown or hidden
  python3 -B tools/ff7_scene.py DISC md1stin OUT.png [--hidden] [--floor]   # the picture with the people in it (--hidden: also those the script hides; --floor: the floor's edges)

DISC as in ff7_psx.py. Only fixed numbers of the script that runs at once count (`ff7_field.Field.standing`). A figure stands in the first frame of its first motion, its numbers times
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


def people(field):
    """`standing` of the field for those that have a figure and a place: [(person, {figure, at, facing, shown ...})]."""
    return [(who, e) for who, e in sorted(field.standing.items()) if 'figure' in e and 'at' in e]


def scene(game, field, hidden=False, floor=False, with_people=True):
    """(width, height, RGBA, names of who was drawn). ``with_people=False`` leaves the people out (for the floor alone)."""
    base = field.picture(); figs = game.figures(field); view = field.view
    if base is None: return None
    w, h, _rgb, x0, y0 = base; c = D.Canvas(w, h); drawn = []
    for who, e in people(field) if with_people else ():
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
    w, h, rgb, x0, y0 = field.picture(layer=dots)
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


def check(game):
    c = collections.Counter(); bad = []
    for f in fields(game):
        try: figs = game.figures(f); st = f.standing
        except Exception as x: c['fields without figures'] += 1; continue
        c['fields'] += 1
        for who, e in st.items():
            c['people'] += 1; c['with a figure'] += 'figure' in e; c['with a place'] += 'at' in e; c['with a facing'] += 'facing' in e; c['hidden at first'] += e.get('shown') is False
            if 'figure' in e and not 0 <= e['figure'] < len(figs.models): bad.append('%s: person %d names figure %d of %d' % (f.name, who, e['figure'], len(figs.models)))
    n, means = facing_check(game); best = max(means, key=means.get) if means else None; c['ways'] = n
    if best != (1, 3): bad.append('the rule of facing does not fit best: %s' % best)
    return c, bad, means


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('field', nargs='?'); ap.add_argument('out', nargs='?')
    ap.add_argument('--check', action='store_true'); ap.add_argument('--list'); ap.add_argument('--hidden', action='store_true'); ap.add_argument('--floor', action='store_true'); a = ap.parse_args()
    g = M.Game(a.disc)
    if a.check:
        c, bad, means = check(g); print('\n'.join(bad[:20])); print('%s: %s' % ('BAD' if bad else 'ok', dict(c)))
        print('facing, mean cosine for each reading (sense, quarter): %s' % ', '.join('%s %.3f' % (k, v) for k, v in sorted(means.items(), key=lambda kv: -kv[1]))); return 1 if bad else 0
    if a.list:
        f = g.field(int(a.list) if a.list.isdigit() else a.list); figs = g.figures(f)
        for who, e in sorted(f.standing.items()):
            name = figs.models[e['figure']].name if 'figure' in e and 0 <= e['figure'] < len(figs.models) else ''
            print('person %2d  figure %-3s %-8s at %-22s facing %-4s %s' % (who, e.get('figure', '-'), name, e.get('at', '-'), e.get('facing', '-'), {True: 'shown', False: 'hidden', None: ''}[e.get('shown')]))
    if a.field and a.out:
        if os.path.abspath(a.out).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.out) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a place outside it, or local/')
        r = scene(g, g.field(int(a.field) if a.field.isdigit() else a.field), a.hidden, a.floor)
        if r is None: sys.exit('this field has no picture')
        W.png(a.out, r[0], r[1], r[2]); print('%d people drawn: %s' % (len(r[3]), ', '.join(r[3])))


if __name__ == '__main__':
    sys.exit(main())
