#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: a field as one finds it on entering: the picture, and the figures where their first scripts put them.

  python3 -B tools/ff8_scene.py DISC --check              every field: what the first scripts set, and whether each place lies in the triangle it names
  python3 -B tools/ff8_scene.py DISC --list 64            the ways in, and the figures of a field on entering: model, place, triangle, facing, shown or hidden, standing motion
  python3 -B tools/ff8_scene.py DISC --story              the numbers the progress of the story is set to, and the fields that set them
  python3 -B tools/ff8_scene.py DISC 64 --out /tmp/64.png [--hidden] [--ground] [--way 1] [--character 0] [--progress 80] [--any]     the picture with the figures in it (--hidden: also those the script hides)

A figure's first script is run, and its second up to the first command that waits or loops, with the kept numbers of a new game (all zero; `run` takes others). One character of the cast
(--character) is put where a way in arrives (--way); figures that later scripts place, and those whose place hangs on numbers a new game does not have, are left out.
A figure is posed in the first frame of its standing motion (`ff8_figures.Body.pose`), turned about z by 16 steps for each step of its facing and a quarter more (routine 800A1CFC of the
field program), moved to its place and seen through the first view (`ff8_field.Field.see`). Its dots lie a quarter of their distance deep among the tiles of the picture [MEDIUM].
Pictures of the game do not go into the repository. Evidence: docs/games/ff8-psx-field.md.
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
import ff8_field as F
import ff8_figures as G
import ff8_background as B

WORLD = 266                                                                                            # the kept byte that holds the state of the world
MODEL, GROUND, PLACE, MOTIONS, FACE, HIDE, SHOW = 0x2B, 0x1D, 0x1E, 0x2C, 0x52, 0x60, 0x61


def height(triangle, x, y):
    """The height of the walking ground at x, y in a triangle (three corners x, y, z)."""
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = [c[:3] for c in triangle]; d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if not d: return z0
    a = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / d; b = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / d
    return a * z0 + b * z1 + (1 - a - b) * z2


def inside(triangle, x, y, slack=0):
    """Whether x, y lies in the triangle seen from above, or within `slack` of it."""
    (x0, y0), (x1, y1), (x2, y2) = [c[:2] for c in triangle]; d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if not d: return False
    a = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / d; b = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / d; size = max(abs(x1 - x0), abs(x2 - x0), abs(y1 - y0), abs(y2 - y0)) or 1
    return min(a, b, 1 - a - b) >= -slack / size


def standing(field):
    """What the first script of every figure sets with fixed numbers: [{'entity', 'model', 'at' (x, y, z), 'triangle', 'facing', 'shown', 'motion'}] (a key is missing when nothing sets it)."""
    s = field.script; out = []
    if s is None: return out
    C = s.schema['commands']; one = set(s.schema['one_value'])
    for number, (kind, first, count) in enumerate(s.entities):
        if kind != 'figure': continue
        a, b = s.script(first); seg = [F.decode(w) for w in s.words[a:b]]; e = {'entity': number}; stack = []; pc = 0; steps = 0
        while 0 <= pc < len(seg) and steps < 4000:
            o, p = seg[pc]; steps += 1; c = C.get('%03X' % o)
            if c is None or o == 6: break
            if o == 2:                                                               # a jump: forward only, so that a loop ends the reading
                if p <= 0: break
                pc += p; continue
            if o in (7, 0x13): stack.append(p)
            elif o == 1:
                if p in one: v = stack.pop() if stack else None; stack.append(-v if v is not None and p == 5 else None)       # only the minus is worked out
                else: del stack[-2:]; stack.append(None)
            else:
                take = -c['stack'] if c['stack'] < 0 else 0; v = stack[len(stack) - take:] if take and len(stack) >= take else [None] * take; del stack[len(stack) - take:]
                stack += [None] * max(0, c['stack'])
                if o == MODEL: e['model'] = p
                elif o == GROUND and None not in v: e['at'] = (v[0], v[1], None); e['triangle'] = p
                elif o == PLACE and None not in v: e['at'] = tuple(v); e['triangle'] = p
                elif o == FACE and None not in v: e['facing'] = v[0] & 255
                elif o == MOTIONS: e['motion'] = p
                elif o == HIDE: e['shown'] = False
                elif o == SHOW: e['shown'] = True
            pc += 1
        out.append(e)
    return out


READ = {0x0A: (1, False), 0x0C: (2, False), 0x0E: (4, False), 0x10: (1, True), 0x11: (2, True), 0x12: (4, True)}
WRITE = {0x0B: 1, 0x0D: 2, 0x0F: 4}
TWO = {0: lambda a, b: a + b, 1: lambda a, b: a - b, 2: lambda a, b: a * b, 3: lambda a, b: int(a / b) if b else None, 4: lambda a, b: int(math.fmod(a, b)) if b else None, 6: lambda a, b: int(a == b),
       7: lambda a, b: int(a > b), 8: lambda a, b: int(a >= b), 9: lambda a, b: int(a < b), 10: lambda a, b: int(a <= b), 11: lambda a, b: int(a != b), 12: lambda a, b: a & b, 13: lambda a, b: a | b,
       14: lambda a, b: a ^ b, 16: lambda a, b: a >> (b & 31), 17: lambda a, b: a << (b & 31)}


def run(field, number, kept=None, limit=3000):
    """What a figure's first script does, and then its second up to the first command that waits or loops, in a game whose kept numbers are `kept` ({place of a byte: value}; a byte
    that is not named is 0, as when a new game begins). Jumps are followed. Returns {'entity', 'model', 'at', 'triangle', 'facing', 'shown', 'motion', 'character', 'particles' ({source: 'on', 'off' or 'here'}), 'guessed'}: a key is
    missing when nothing sets it; 'guessed' counts the jumps that hung on a number this reading does not know (taken as 0)."""
    s = field.script; C = s.schema['commands']; kind, first, count = s.entities[number]; e = {'entity': number, 'guessed': 0}; temps = {}; kept = dict(kept or {})
    for which in range(min(count, 2)):
        a, b = s.script(first + which); seg = [F.decode(w) for w in s.words[a:b]]; stack = []; pc = 0; steps = 0
        while 0 <= pc < len(seg) and steps < limit:
            o, p = seg[pc]; steps += 1; c = C.get('%03X' % o)
            if c is None or o == 6: break
            if o == 2 or o == 3:
                if o == 3:
                    v = stack.pop() if stack else None
                    if v is None: e['guessed'] += 1; v = 0
                    if v: pc += 1; continue
                if p <= 0: return e                                                 # back: a loop, the entering is done
                pc += p; continue
            if o in (7, 0x13): stack.append(p)
            elif o == 8: stack.append(temps.get(p))
            elif o in READ:
                size, signed = READ[o]; v = sum(kept.get(p + i, 0) << 8 * i for i in range(size)); stack.append(v - (1 << 8 * size) if signed and v >> (8 * size - 1) else v)
            elif o == 9: temps[p] = stack.pop() if stack else None
            elif o in WRITE:
                v = stack.pop() if stack else None
                for i in range(WRITE[o] if v is not None else 0): kept[p + i] = v >> 8 * i & 255
            elif o == 1:
                if p in (5, 15): v = stack.pop() if stack else None; stack.append(None if v is None else -v if p == 5 else ~v)
                else:
                    y = stack.pop() if stack else None; x = stack.pop() if stack else None; stack.append(TWO[p](x, y) if x is not None and y is not None and p in TWO else None)
            elif o == 4: return e                                                   # goes on in another script: not followed
            else:
                if which and (o == 0x1C or 'waits' in (c.get('what') or '') or 'wait' in (c.get('name') or '')): return e
                take = -c['stack'] if c['stack'] < 0 else 0; v = stack[len(stack) - take:] if take and len(stack) >= take else [None] * take; del stack[len(stack) - take:]
                stack += [None] * max(0, c['stack'])
                if o == MODEL: e['model'] = p
                elif o == GROUND and None not in v: e['at'] = (v[0], v[1], None); e['triangle'] = p
                elif o == PLACE and None not in v: e['at'] = tuple(v); e['triangle'] = p
                elif o in (FACE, 0x84) and v[0] is not None: e['facing'] = v[0] & 255
                elif o == MOTIONS: e['motion'] = p
                elif o == HIDE: e['shown'] = False
                elif o == SHOW: e['shown'] = True
                elif o == 0x51 and v[0] is not None: e['character'] = v[0]
                elif o in (0x14E, 0x14F, 0x154) and v[0] is not None: e.setdefault('particles', {})[v[0] & 15] = {0x14E: 'on', 0x14F: 'off', 0x154: 'here'}[o]
            pc += 1
    return e


PROGRESS = 256                                                                      # the place of the 16 bits among the kept numbers that count the progress of the story


def at_progress(n, kept=None):
    """Kept numbers with the progress of the story set to n."""
    out = dict(kept or {}); out[PROGRESS] = n & 255; out[PROGRESS + 1] = n >> 8 & 255; return out


def progress_of(field):
    """(the numbers this field's scripts compare the progress of the story with, the numbers they set it to), each sorted."""
    asked = set(); given = set()
    if field.script is None: return [], []
    seg = [F.decode(w) for w in field.script.words]
    for i, (o, p) in enumerate(seg):
        if p != PROGRESS: continue
        if o in (0x0C, 0x11) and i + 2 < len(seg) and seg[i + 1][0] == 7 and seg[i + 2][0] == 1 and 6 <= seg[i + 2][1] <= 11: asked.add(seg[i + 1][1])
        if o == 0x0D and i and seg[i - 1][0] == 7: given.add(seg[i - 1][1])
    return sorted(asked), sorted(given)


def story(disc):
    """The numbers the progress of the story is set to on this disc, with the fields that set each: [(number, [field])]."""
    out = collections.defaultdict(list)
    for f in F.fields(disc):
        if f.empty: continue
        for n in progress_of(f)[1]: out[n].append(f.number)
    return sorted(out.items())


def world_states(disc):
    """Where the scripts set the state of the world (the kept byte 266; `ff8_world.STATES`): [(state, field number, the progress of the story set next to it, or None)]. The makers' test rooms
    (numbers below 100) set every state and are left out."""
    names = {v: k for k, v in F.numbers(disc).items()}; out = []
    for f in F.fields(disc):
        number = names.get(f.number)
        if f.empty or f.script is None or number is None or number < 100: continue
        seg = [F.decode(w) for w in f.script.words]; given = [(i, seg[i - 1][1]) for i, (o, p) in enumerate(seg) if o == 0x0D and p == PROGRESS and seg[i - 1][0] == 7]
        for i, (o, p) in enumerate(seg):
            if o == 0x0B and p == WORLD and seg[i - 1][0] == 7:
                a = max([s for s in f.script.starts if s <= i]); z = min([s for s in f.script.starts if s > i] or [len(seg)]); here = [(k > i, abs(k - i), n) for k, n in given if a <= k < z]
                x = seg[i - 1][1], number, min(here)[2] if here else None
                if x not in out: out.append(x)
    return sorted(out, key=lambda x: (x[0], x[1]))


def entering(field, kept=None):
    """`run` for every figure of the field."""
    return [run(field, n, kept) for n, (kind, _, _) in enumerate(field.script.entities) if kind == 'figure'] if field.script is not None else []


def sources(field, kept=None):
    """The sources of particles that burn on entering: {source: None for its own place, or the figure's place (x, y, z)}. Every entity's first two scripts are run (`run`), in their order."""
    out = {}; tris = field.ground()[0] if field.script is not None else []
    for n in range(len(field.script.entities)) if field.script is not None else ():
        e = run(field, n, kept)
        for k, what in e.get('particles', {}).items():
            if what == 'off': out.pop(k, None)
            elif what == 'on': out[k] = None
            elif 'at' in e: x, y, z = e['at']; out[k] = x, y, z if z is not None else height(tris[e['triangle']], x, y) if 0 <= e['triangle'] < len(tris) else 0
    return out


def ways_in(disc, number):
    """Where one arrives in field `number` (which of the disc's fields): [{'from' (a field of the disc), 'at' (x, y), 'triangle', 'facing'}], from the ways out that stand in part 0 of the
    other fields (the ways that scripts add or take are not among them)."""
    mine = {k for k, v in F.numbers(disc).items() if v == number}; out = []
    if not hasattr(disc, 'all_ways'):                                                # every field's ways out, read once for a disc
        disc.all_ways = {}
        for f in F.fields(disc):
            if f.empty: continue
            try: ws = f.ways()
            except Exception: continue
            for w in ws: disc.all_ways.setdefault(w['field'], []).append((f.number, w))
    for number_, w in sorted((x for k in mine for x in disc.all_ways.get(k, ())), key=lambda x: x[0]):
        if not any(o['at'] == tuple(w['arrival'][:2]) for o in out): out.append({'from': number_, 'at': tuple(w['arrival'][:2]), 'triangle': w['arrival'][2], 'facing': w['facing']})
    return out


def placed(field, kept=None, way=None, character=0, anywhere=False):
    """The figures that have a model and a place on entering (`run`), heights taken from the ground where the script gives none. `way` (an entry of `ways_in`) puts the first figure
    that stands for `character` of the cast there, if no script has placed it (a character can have several figures, for its clothes; which one the game takes is not read).
    `anywhere`: a figure without a place also takes one that stands with fixed numbers anywhere in its first script, whatever the script asks before (`standing`)."""
    tris = field.ground()[0]; out = []; came = False; fixed = {e['entity']: e for e in standing(field)} if anywhere else {}
    for e in entering(field, kept):
        if 'model' not in e and 'model' not in fixed.get(e['entity'], {}): continue
        if 'at' not in e and way and e.get('character') == character and not came: e = dict(e, at=(way['at'][0], way['at'][1], None), triangle=way['triangle'], facing=way['facing'], shown=True, by_way=True); came = True
        if 'at' not in e and 'at' in fixed.get(e['entity'], {}): e = dict(fixed[e['entity']], guessed=e['guessed'], anywhere=True)
        if 'at' not in e or 'model' not in e: continue
        x, y, z = e['at']
        if z is None: z = height(tris[e['triangle']], x, y) if 0 <= e['triangle'] < len(tris) else 0
        out.append(dict(e, at=(x, y, z)))
    return out


def figures(disc, number, hidden=False, kept=None, way=0, character=0, anywhere=False):
    """({(x, y): (depth, red, green, blue)}, what was drawn): the figures of a field as `placed` has them, as dots of its picture."""
    f = F.Field(disc, number); g = G.Figures(disc, number); view = f.views()[0]; dots = {}; drawn = []
    ins = ways_in(disc, number) if way is not None else []
    for e in placed(f, kept, ins[way] if way is not None and 0 <= way < len(ins) else None, character, anywhere):
        if not (hidden or e.get('shown', True)) or not 0 <= e['model'] < len(g.entries): continue
        if not g.named: continue                                                      # four test rooms have lists without names; their blocks are not read
        entry = g.entries[e['model']]
        try:
            u = g.unpacked(e['model'])
            if entry['shared'] is None:
                if any(mark & 0x80 for _, mark in entry['pictures']): continue      # its pictures are kept elsewhere
                body = G.Body(u, entry['body']); ms, _ = G.motions(u, body.motions_at); pics = G.pictures_of(u, entry['pictures'])
            else: m = G.Shared(disc, entry['shared']); body = m.body; ms, _ = G.motions(u, 0); pics = G.pictures_of(m.b, m.pictures)
        except (ValueError, struct.error, IndexError, KeyError): continue             # a figure this reader cannot read is left out of the picture
        if not ms or body.problems: continue
        frames, bones, first = ms[e.get('motion', 0) if e.get('motion', 0) < len(ms) else 0]
        if not frames: continue
        position, turns = G.frame(u, first, bones, 0); turn = 2 * math.pi * (16 * e.get('facing', 0) + 1024) / 4096; c = math.cos(turn); s = math.sin(turn); x0, y0, z0 = e['at']
        seen = [f.see(view, (x0 + x * c - y * s, y0 + x * s + y * c, z0 + z)) for x, y, z in body.pose(position, turns)]
        if None in seen: continue
        G.cover(body, [(x, y, d / 4) for x, y, d in seen], pics, dots); drawn.append((entry['name'], e))
    return dots, drawn


def scene(disc, number, hidden=False, ground=False, kept=None, way=0, character=0, anywhere=False, more=()):
    """(width, height, RGBA, what was drawn): the picture of a field with its figures as `placed` has them. `more`: further dots (`ff8_particles.Show.dots`). `way`: which of `ways_in` the character of the cast comes by (None: left out)."""
    f = F.Field(disc, number); bg = B.Background(disc, number); view = f.views()[0]; dots, drawn = figures(disc, number, hidden, kept, way, character, anywhere)
    w, h, rgba, left, top = bg.image(layer=[(d, x, y, r, g_, b) for (x, y), (d, r, g_, b) in dots.items()] + list(more))
    if ground:
        rgba = bytearray(rgba)
        for t in f.ground()[0]:
            q = [f.see(view, k[:3]) for k in t]
            if None in q: continue
            for (ax, ay, _), (bx, by, _) in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])):
                n = int(max(abs(bx - ax), abs(by - ay))) + 1
                for i in range(n + 1 if n < 4000 else 0):
                    x = int(ax + (bx - ax) * i / n) - left; y = int(ay + (by - ay) * i / n) - top
                    if 0 <= x < w and 0 <= y < h: rgba[4 * (y * w + x):4 * (y * w + x) + 4] = b'\0\xff\0\xff'
        rgba = bytes(rgba)
    return w, h, rgba, drawn


def facing_check(disc):
    """Who comes into a field stands near a way out of it and looks away from that way. For every command that goes to a field with fixed numbers (029, 02A), where the place of arrival lies
    5 to 400 from the middle of the nearest way out of that field: the cosine between that direction and the front, for the eight ways a facing could be read (turning either way,
    starting at each quarter). Returns (how many, {(sense, quarter): mean}). The front of a posed figure is its less x; with the turn of 800A1CFC that is reading (1, 3):
    facing 0 looks along less y, 64 along more x."""
    which = F.numbers(disc); lines = {}; total = collections.Counter(); n = 0
    for f in F.fields(disc):
        if f.empty or f.script is None: continue
        try: lines[f.number] = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in (w['line'] for w in f.ways())]
        except Exception: lines[f.number] = []
    for f in F.fields(disc):
        if f.empty or f.script is None: continue
        s = f.script; C = s.schema['commands']; one = set(s.schema['one_value']); stack = []
        for w in s.words:
            o, p = F.decode(w); c = C.get('%03X' % o)
            if c is None or o in (5, 6): stack = []; continue
            if o in (7, 0x13): stack.append(p); continue
            if o == 1:
                if p in one: v = stack.pop() if stack else None; stack.append(-v if v is not None and p == 5 else None)
                else: del stack[-2:]; stack.append(None)
                continue
            take = -c['stack'] if c['stack'] < 0 else 0; v = stack[len(stack) - take:] if take and len(stack) >= take else [None] * take; del stack[len(stack) - take:]; stack += [None] * max(0, c['stack'])
            if o in (0x29, 0x2A) and None not in v:
                mids = lines.get(which.get(v[0], -1)) or []; x, y, facing = v[1], v[2], v[-1]
                if not mids or not 0 <= facing < 256: continue
                near = min((math.hypot(x - mx, y - my), mx, my) for mx, my in mids)
                if not 5 <= near[0] <= 400: continue
                away = math.atan2(y - near[2], x - near[1]); n += 1
                for sense in (1, -1):
                    for quarter in range(4): total[(sense, quarter)] += math.cos(sense * facing * 2 * math.pi / 256 + quarter * math.pi / 2 - away)
    return n, {k: v / n for k, v in total.items()} if n else {}


def check(disc):
    """Counts over all fields, and what does not fit: every model named is in the field's list; every place names a triangle that is there."""
    c = collections.Counter(); bad = []
    for f in F.fields(disc):
        if f.empty or f.script is None: continue
        try: tris = f.ground()[0]; g = G.Figures(disc, f.number)
        except (ValueError, KeyError): continue
        c['fields'] += 1
        for e in standing(f):
            c['figures'] += 1; c['with a model'] += 'model' in e; c['with a facing'] += 'facing' in e; c['hidden by their first script'] += e.get('shown') is False
            if 'model' in e and not 0 <= e['model'] < len(g.entries): bad.append('field %d %s: entity %d names model %d of %d' % (f.number, f.name, e['entity'], e['model'], len(g.entries)))
            if 'at' not in e: continue
            c['with a place'] += 1; c['place with a model'] += 'model' in e; x, y, z = e['at']
            if not 0 <= e['triangle'] < len(tris): c['place: no such triangle'] += 1; continue
            c['place: in its triangle' if inside(tris[e['triangle']], x, y, 2) else 'place: within 64 of its triangle' if inside(tris[e['triangle']], x, y, 64) else 'place: outside its triangle'] += 1
            if z is not None: c['height given: within 16 of the ground' if abs(z - height(tris[e['triangle']], x, y)) <= 16 else 'height given: off the ground'] += 1
    n, means = facing_check(disc); c['goings to a field that were compared'] = n
    if not means or max(means, key=means.get) != (1, 3): bad.append('the rule of facing does not fit best')
    which = F.numbers(disc); lines = {}; ways = []; total = collections.Counter()
    for f in F.fields(disc):                                                           # on entering a new game, and the facing of the ways in part 0
        if f.empty: continue
        try: lines[f.number] = f.ways(); tris = f.ground()[0]
        except Exception: continue
        ways += lines[f.number]
        if f.script is None: continue
        for e in entering(f):
            c['entering: jumps guessed'] += e['guessed']; c['entering: characters of the cast without a place'] += 'character' in e and 'at' not in e
            if 'at' not in e: continue
            c['entering: with a place'] += 1; x, y, z = e['at']
            if 0 <= e['triangle'] < len(tris): c['entering: in its triangle'] += inside(tris[e['triangle']], x, y, 2)
    for w in ways:
        c['ways out'] += 1; c['ways out whose four facing bytes differ'] += len(set(w['facings'])) > 1
        there = lines.get(which.get(w['field'], -1))
        if not there: continue
        x, y = w['arrival'][:2]; near = min((math.hypot(x - (a[0] + b[0]) / 2, y - (a[1] + b[1]) / 2), (a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in (v['line'] for v in there))
        if not 5 <= near[0] <= 400: continue
        away = math.atan2(y - near[2], x - near[1]); c['ways compared'] += 1
        for sense in (1, -1):
            for quarter in range(4): total[(sense, quarter)] += math.cos(sense * w['facing'] * 2 * math.pi / 256 + quarter * math.pi / 2 - away)
    asked = set(); given = set(); fullest = 0; every = set()                           # the progress of the story
    for f in F.fields(disc):
        if f.empty or f.script is None: continue
        a, g_ = progress_of(f); c['fields that compare the progress'] += bool(a); c['fields that set the progress'] += bool(g_); asked |= set(a); given |= set(g_)
        try: tris = f.ground()[0]
        except Exception: continue
        most = 0
        for n in sorted({0} | set(a) | {x - 1 for x in a if x > 0}):
            es = [e for e in entering(f, at_progress(n)) if 'at' in e]; most = max(most, len(es))
            for e in es:
                every.add((f.number, e['entity'])); c['at any progress: places'] += 1; c['at any progress: in its triangle'] += 0 <= e['triangle'] < len(tris) and inside(tris[e['triangle']], e['at'][0], e['at'][1], 2)
        fullest += most
    c['numbers the progress is compared with'] = len(asked); c['numbers the progress is set to'] = len(given); c['greatest progress set'] = max(given); c['placed at the fullest progress of each field'] = fullest; c['figures placed at some progress'] = len(every)
    c['ways: mean cosine in thousandths'] = round(1000 * total[(1, 3)] / max(1, c['ways compared'])); c['ways: the next reading in thousandths'] = round(1000 * max(v for k, v in total.items() if k != (1, 3)) / max(1, c['ways compared'])) if total else 0
    return c, bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('number', nargs='?', type=int); A.add_argument('--check', action='store_true')
    A.add_argument('--list', type=int); A.add_argument('--out'); A.add_argument('--hidden', action='store_true'); A.add_argument('--ground', action='store_true')
    A.add_argument('--way', type=int, default=0, help='which way in the character of the cast comes by (see --list; -1: left out)'); A.add_argument('--character', type=int, default=0, help='which character of the cast comes in (0 the first)')
    A.add_argument('--progress', type=int, help='the progress of the story (the 16 bits at 256 of the kept numbers; a new game has 0; --list names the numbers a field asks about)'); A.add_argument('--story', action='store_true', help='the numbers the progress is set to, and where')
    A.add_argument('--any', action='store_true', help='also figures whose first script names a fixed place under some condition')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.check:
        c, bad = check(d); print('\n'.join(bad[:30])); print('%s: %s' % ('BAD' if bad else 'ok', dict(c))); return 1 if bad else 0
    if a.story:
        for s, n, p in world_states(d): print('the world is in state %d from field %d on%s' % (s, n, '' if p is None else ', progress %d' % p))
        names = {f.number: f.name for f in F.fields(d) if not f.empty}
        for n, where in story(d): print('%5d  %s' % (n, ', '.join('%d %s' % (k, names[k]) for k in where)))
    if a.list is not None:
        f = F.Field(d, a.list); g = G.Figures(d, a.list)
        asked, given = progress_of(f); print('progress of the story: compared with %s; set to %s' % (asked or 'nothing', given or 'nothing'))
        for k, w in enumerate(ways_in(d, a.list)): print('way in %d: from field %d to %s on triangle %d, facing %d' % (k, w['from'], w['at'], w['triangle'], w['facing']))
        for e in entering(f, at_progress(a.progress) if a.progress is not None else None):
            name = g.entries[e['model']]['name'] if 'model' in e and 0 <= e['model'] < len(g.entries) else '-'
            print('entity %3d  model %-4s %-4s  at %-22s triangle %-5s facing %-4s %-7s standing motion %-3s%s%s' % (e['entity'], e.get('model', '-'), name, e.get('at', '-'), e.get('triangle', '-'), e.get('facing', '-'), {True: 'shown', False: 'hidden', None: ''}[e.get('shown')], e.get('motion', '-'), '  character %d of the cast' % e['character'] if 'character' in e else '', '  (%d jumps guessed)' % e['guessed'] if e['guessed'] else ''))
    if a.out and a.number is not None:
        if os.path.abspath(a.out).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.out) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a place outside it, or local/')
        w, h, rgba, drawn = scene(d, a.number, a.hidden, a.ground, at_progress(a.progress) if a.progress is not None else None, a.way if a.way >= 0 else None, a.character, a.any); B.png(a.out, w, h, rgba); print('%d figures drawn: %s' % (len(drawn), ', '.join(n for n, _ in drawn)))


if __name__ == '__main__':
    sys.exit(main())
