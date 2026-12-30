#!/usr/bin/env python3
"""People, things and chests on the maps of Final Fantasy V for Android, in the columns every module shares (docs/modules/format.md, "People and chests").

Used by tools/ff5_android_module.py; docs/games/ff5-module.md says how each column is filled. Evidence: libff5lib.so.c.
  who stands where      a record of 70 bytes an event (docs/games/ff5-android-events.md); InitEventDataOfChara 150350: the square is x + byte 3E, y + byte 3F, moved by bytes 6 and 7
  who has a figure      byte 9 is 0 (InitEventData); 1: a place alone
  the picture           byte 2A: the record of field_anm.dat; 2D, 2F: the sheet; 2B: the animation of who stands, in a group of four by the direction of byte 3B
                        (SetCharaAction 148194, kind 1); who treads on the spot (byte 3A is 1) shows that of the table in part 12 of boot_data_ad.dat (kind 3)
  once it is gone       when its conditions no longer hold, it stays where bit 2 of byte 3C is set, and shows the animation of byte 2C: a chest that is open (SetCharaHide)
  walking               byte 3A (GetPassFlagsOfAuto 143130): 2, 3 ahead or by lot; 4, 5 along walls; 6 there and back; 42: only inside the event's rectangle
  how fast              field_constant.dat 36 + byte 3D: steps of the game a square; 41 + byte 40: the rest between two; 49 + byte 39: sixteenths of the pictures' own speed
  turning               bit 0 of byte 3C: looks at who speaks, and back again (144290, 142555)
  over a counter        a square whose floor has the flag 20 (CalcSelectedRange 143917)
Read-only on the inputs; standard library only.
"""
import math, os, struct

import module_people, module_pictures

STEPS = module_people.STEPS
PEOPLE_RECORD, WALKS = 1, 4                                  # the record of field_anm.dat for everybody who walks; its animations 1 to 4 stand, 5 to 12 walk
COUNTER, COUNTER_FLOOR = 0x20, 8                             # in the chip's own floor flags, and as a number of the floor plane
CHESTS = 'sheet-chests'


def word(r, at): return r[at] << 8 | r[at + 1]


class Pictures:
    """The animations of field_anm.dat over the sheets fldchr*.dat, as pictures of 32 dots a square."""
    def __init__(self, path):
        import ff5_anm
        self.path = path; self.records = [e[0][0] if e else {} for e in ff5_anm.load(path('field_anm.dat'))['entries']]; self.sheets = {}; self.known = {}

    def sheet(self, n, v):
        import legends_figures
        if (n, v) not in self.sheets:
            p = self.path('fldchr%d_%d.dat' % (n, v)); self.sheets[n, v] = None
            if os.path.isfile(p):
                with open(p, 'rb') as f: self.sheets[n, v] = legends_figures.picture(f.read())
        return self.sheets[n, v]

    def shown(self, record, ident):
        """[(how long, [part])] of an animation; a part: sprite (u, v, w, h), x, y from the middle of the square, how it is turned (0 to 7), colour (alpha, blue, green, red), degrees."""
        x = self.records[record] if record < len(self.records) else {}
        if not x or ident >= len(x['animations']): return []
        many, first, _loops, _l = x['animations'][ident]; out = []
        for long_, parts, at, in x['keys'][first:first + many]:
            out.append((long_, tuple((x['sprites'][q[0]][1:], q[1], q[2], q[5], tuple(q[6:10]), q[10] % 360) for q in x['parts'][at:at + parts] if 0 <= q[0] < len(x['sprites']))))
        return out

    def drawn(self, sheet, parts, dx, dy):
        """The parts laid over each other: (left, top, width, height, RGBA) of what is seen, from the upper left corner of the square, or None."""
        key = sheet, parts, dx, dy
        if key in self.known: return self.known[key]
        q = self.sheet(*sheet); self.known[key] = None
        if not q or not parts: return None
        laid = []
        for part in parts: X, Y, w, h, d = turned(q, *part); laid.append((16 + dx + X, 16 + dy + Y, w, h, d))
        left, top = (min(p[k] for p in laid) for k in (0, 1)); w, h = (max(p[k] + p[k + 2] for p in laid) - o for k, o in ((0, left), (1, top))); out = bytearray(4 * w * h)
        for x, y, pw, ph, d in laid:
            for j in range(ph):
                line = d[4 * pw * j:4 * pw * (j + 1)]
                if any(line[3::4]): at = 4 * ((y - top + j) * w + x - left); out[at:at + 4 * pw] = over(out[at:at + 4 * pw], line)
        box = module_pictures.seen((w, h, bytes(out)))
        if box: cut = module_pictures.cut((w, h, bytes(out)), box[0], box[1], box[2] - box[0], box[3] - box[1]); self.known[key] = left + box[0], top + box[1], *cut
        return self.known[key]


def turned(sheet, cut, x, y, how, colour, degrees):
    """(left, top, width, height, RGBA) of a part as the program lays it (MtxAnmData::Draw 62676, MtxGraphics3D::DrawImageEx): bit 0 of `how` turns it from left to right, bit 1 upside down, with 4 to 7 it lies on its side;
    then it is turned round its upper left corner."""
    rgba, W, H = sheet; u, v, w, h = cut; alpha, blue, green, red = colour; wide = max(0, min(w, W - u)); rows = []
    for j in range(h):
        p = 4 * ((v + j) * W + u); line = rgba[p:p + 4 * wide] + bytes(4 * (w - wide)) if v + j < H else bytes(4 * w)
        if colour != (255,) * 4 and any(line[3::4]): line = b''.join(bytes((line[k] * red // 255, line[k + 1] * green // 255, line[k + 2] * blue // 255, line[k + 3] * alpha // 255)) for k in range(0, 4 * w, 4))
        rows.append([line[k:k + 4] for k in range(0, 4 * w, 4)])
    if how & 4: rows = [list(q) for q in zip(*rows)]; w, h = h, w; across, down = how >> 1 & 1, not how & 1             # 4: from the bottom up; 5: along both edges; 6: both ways round; 7: from the right
    else: across, down = how & 1, how >> 1 & 1
    if across: rows = [q[::-1] for q in rows]
    if down: rows = rows[::-1]
    if not degrees: return x, y, w, h, b''.join(map(b''.join, rows))
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees)); corners = [(i * c - j * s, i * s + j * c) for i in (0, w) for j in (0, h)]
    left, top = (math.floor(min(q[k] for q in corners) + 1e-6) for k in (0, 1)); right, bottom = (math.ceil(max(q[k] for q in corners) - 1e-6) for k in (0, 1)); out = bytearray()
    for j in range(top, bottom):
        for i in range(left, right): a, b = i + .5, j + .5; m, n = math.floor(a * c + b * s), math.floor(b * c - a * s); out += rows[n][m] if 0 <= m < w and 0 <= n < h else bytes(4)
    return x + left, y + top, right - left, bottom - top, bytes(out)


def over(under, line):
    """A row of RGBA with another over it; where nothing lies below, the other as it is."""
    if not any(under[3::4]): return line
    out = bytearray(under)
    for d in range(0, len(line), 4):
        o, b = line[d + 3], under[d + 3]
        if o == 255 or o and not b: out[d:d + 4] = line[d:d + 4]
        elif o: t = o + b * (255 - o) // 255; out[d:d + 4] = bytes((*((n * o + g * (t - o)) // t for n, g in zip(line[d:d + 3], under[d:d + 3])), t))
    return bytes(out)


def cell(picture, x0, y0, size):
    """(size, size, RGBA): the part of a drawn picture that lies in the cell whose corner is x0, y0 from the corner of the square."""
    out = bytearray(4 * size * size)
    if picture:
        left, top, w, h, d = picture; a, z = max(0, x0 - left), min(w, x0 + size - left)
        for y in range(max(0, y0 - top), min(h, y0 + size - top)):
            if a < z: at = 4 * ((top + y - y0) * size + left + a - x0); out[at:at + 4 * (z - a)] = d[4 * (y * w + a):4 * (y * w + z)]
    return size, size, bytes(out)


class Dwellers:
    """Fills the tables people, talk, chests and figures of the module from the events of a map."""
    def __init__(self, a, figures):
        import ff5_maps
        self.a = a; self.pictures = Pictures(a.path); self.figures = figures; self.rows = {}; self.make = {}; self.talk = module_people.Talk(); self.opcodes = ff5_maps.opcode_table(); self.chests = []; self.whole = {}; self.parted = set()
        with open(a.path('field_constant.dat'), 'rb') as f: self.constant = f.read()
        with open(a.path('boot_data_ad.dat'), 'rb') as f: b = f.read(); at = struct.unpack_from('<I', b, 0x30)[0]; self.ways = [b[at + 2 + 9 * k:at + 11 + 9 * k] for k in range(b[at + 1])]      # nothing, the first animation of who stands, walks, treads, one more; then what each direction adds
        self.messages = None

    # ---- what they say
    def page(self, n):
        import msd
        if self.messages is None:
            with open(self.a.path('msg0.dat'), 'rb') as f: self.messages = msd.read_table(f.read(), 0, 2)[0]
        if not 0 <= n < len(self.messages): return []
        text, speaker = self.messages[n][1][:2]; speaker = self.named(speaker).strip(); return [(speaker, ' '.join(part.split())) for part in self.named(text).split('(P)') if part.strip()]      # (P): the window begins anew

    def named(self, t): return t.replace('<cha0>', self.a.people[0].capitalize())

    def said(self, commands):
        """The pages an event says in a new game: its commands with every flag and variable 0, up to a scene, a question or its end. It ends too where it asks for what is not read here."""
        import ff5_maps
        D = [ff5_maps.decode_command(raw, self.opcodes) for raw in commands]; out = []; p = 0; own = {}
        for _ in range(300):
            if p >= len(D): break
            name, v = D[p]; p += 1
            if name == 'MESSAGE': out += self.page(v['text'])
            elif name == 'GOTO': p = v['block']
            elif name == 'FLAG' and not v.get('mask'): own[v['bank'], v['flag']] = v['control']
            elif name == 'IF':
                left, right = (self.value(v, side, own) for side in ('left', 'right'))
                if left is None or right is None or v['mask']: break
                if not {0: left == right, 1: left != right, 2: left > right, 3: left < right, 4: left >= right, 5: left <= right}.get(v['compare'], False): p = v['else_block']
            elif name in ('EXIT', 'YES_NO', 'CALL', 'SHOP', 'FADE', 'MAP_CHANGE', 'SCRIPT_CHARA_MOVE', 'CHARA_POSITION_CHANGE', 'CHARA_VISIBLE_CHANGE', 'LOOK_CHARA_CHANGE', 'ITEM_ADD', 'BATTLE', 'MAP_WRITE'): break
            elif name == 'CHARA_ACTION' and any(c < 0x0B for c in v.get('commands', ())): break     # 0 to A: somebody walks
        return out

    @staticmethod
    def value(v, side, own):
        target = v[side + '_target']
        if target == 1: return own.get((v[side + '_p2'], v[side + '_k']), 0)
        if target == 3: return 0
        if target in (2, 10): return v[side + '_i']
        return None

    # ---- their figures
    def figure(self, name, walk, ticks, make):
        if len(walk) > 1 and ticks != module_pictures.TICKS: name += '-every-%d' % ticks          # every row of the table has a name and a sheet of its own
        if name not in self.rows: self.rows[name] = len(self.figures); self.figures.append({'name': name, 'walk': list(walk), 'ticks': ticks if len(walk) > 1 else module_pictures.TICKS}); self.make[name] = make
        return self.rows[name]

    def ticks(self, r, long_): return max(1, min(255, round(16 * long_ / (self.constant[0x49 + min(r[0x39], 4)] or 16))))

    def animation(self, r, gone=False):
        """The number of the animation an event shows while nothing happens; `gone`: when its conditions do not hold."""
        if gone: return r[0x2C]
        way = self.ways[min(r[0x41], len(self.ways) - 1)]; more = way[5 + (r[0x3B] & 3)]
        return way[3] + more if r[0x3A] == 1 else r[0x2B] - max(r[0x2B] - 1, 0) % 4 + more

    def seen(self, r, gone=False):
        """([(figure, squares to the right, squares down)], facing, shows a walk, can turn) of an event; more than one figure where a picture is larger than the largest cell."""
        record, ident, sheet, variant = r[0x2A], self.animation(r, gone), word(r, 0x2D), r[0x2F]; name = 'unnamed-%d-%d' % (sheet, variant); dx, dy = (q - 256 * (q > 127) for q in r[6:8]); nobody = [], 1, 0, 0
        if not ident or not self.pictures.sheet(sheet, variant): return nobody
        if record == PEOPLE_RECORD and 1 <= ident <= 2 * WALKS + WALKS:
            if name not in self.whole: who = self.a.person('fldchr%d_%d.dat' % (sheet, variant)); self.whole[name] = (name, lambda: who) if who else (name + '-walk', lambda: self.large(sheet, variant))
            name, make = self.whole[name]; return [(self.figure(name, module_pictures.WALK, self.ticks(r, 4), make), 0, 0)], (ident - 1) % 4, int(ident > WALKS), 1
        looks = []; order = []
        for long_, parts in self.pictures.shown(record, ident):
            picture = self.pictures.drawn((sheet, variant), parts, dx, dy)
            if picture not in looks: looks.append(picture)
            order.append((looks.index(picture), max(1, long_)))
        boxes = [(q[0], q[1], q[0] + q[2], q[1] + q[3]) for q in looks if q]
        if not boxes: return nobody
        if len(looks) > module_pictures.ACROSS: looks = [looks[k * len(looks) // 5] for k in range(5)]; order = [(k, max(1, sum(t for _q, t in order) // 5)) for k in range(5)]       # more than a row of the sheet holds: five of them
        left, top = (min(b[k] for b in boxes) for k in (0, 1)); right, bottom = (max(b[k] for b in boxes) for k in (2, 3)); unit = min(t for _k, t in order); walk = [k for k, t in order for _ in range(min(8, round(t / unit)))]
        if len(set(walk)) == 1: walk = walk[:1]
        full = '%s-%d-%d%s' % (name, record, ident, '' if (dx, dy) == (0, 0) else '-%d-%d' % (r[6], r[7])); ticks = self.ticks(r, unit)
        for times in (1, 2):                                                                        # the middle of the cell's lower edge is that of the square's
            size = 48 * times; side = (size - 32) // 2; a = max(0, -(-(right - 32 - side) // 32)) or min(0, (left + side) // 32); b = -(-(bottom - 32) // 32)
            if left >= 32 * a - side and right <= 32 * a + 32 + side and top >= 32 * b + 32 - size: places = [(a, b, '')]; break
        else:
            places = [(a, b, '-part-%d-%d' % (i, j)) for i, a in enumerate(range(left // 32 + 1, -(-right // 32) + 1, 3)) for j, b in enumerate(range(top // 32 + 2, -(-bottom // 32) + 2, 3))]; self.parted.add(full)
        out = []
        for a, b, part in places:
            cells = [cell(p, 32 * a - side, 32 * b + 32 - size, size) for p in looks]
            if not all(map(module_pictures.empty, cells)): out.append((self.figure(full + part, walk, ticks, lambda cells=cells, times=times: self.laid(cells, times)), a, b))
        return out, 1, int(len(walk) > 1), 0

    @staticmethod
    def laid(pictures, times):
        cells = 'down', 'down step', 'down other step', 'fallen forward', 'waves'; one = next(p for p in pictures if not module_pictures.empty(p))
        return module_pictures.sheet({**{c: one for c in ('down', 'up', 'left')}, **{c: p for c, p in zip(cells, pictures) if not module_pictures.empty(p)}}, battle=False, times=times)

    def large(self, sheet, variant):
        """The double sheet of somebody who walks and does not fit the cells of 48 dots."""
        poses = {}
        for name, ident, key in (('up', 1, 0), ('down', 2, 0), ('left', 3, 0), ('up step', 5, 0), ('up other step', 5, 2), ('down step', 6, 0), ('down other step', 6, 2), ('left step', 7, 0), ('left other step', 7, 2)):
            q = cell(self.pictures.drawn((sheet, variant), self.pictures.shown(PEOPLE_RECORD, ident)[key][1], 0, 10), -32, -64, 96)       # their feet stand on the square's lower edge, as everybody's in a module
            if not module_pictures.empty(q): poses[name] = q
        one = next(iter(poses.values()), None)
        return module_pictures.sheet({**{way: one for way in ('up', 'down', 'left')}, **poses}, battle=False, times=2) if one else None

    # ---- the rows
    def rows_of(self, m, info, layers, floors, events):
        """(people, chests) of a map, m being its row in the table maps."""
        a = self.a; people, chests = [], []
        if not layers: return people, chests
        w, h = info['width'], info['height']; walls, _c, _h, walk = a.walls(info, layers, floors); plane = floors.get(walk); L = layers[walk]; mc = [s['mc'] for s in info['chip_slots']]; chips = a.chips()
        open_ = lambda x, y: 0 <= x < w and 0 <= y < h and walls[y][x] == '.'

        def counter(x, y):
            if not (0 <= x < w and 0 <= y < h): return False
            if plane and plane[y * w + x]: return plane[y * w + x] == COUNTER_FLOOR
            v = L[y * w + x]; q = chips.get(mc[v & 255] if v & 255 < len(mc) else -1, []); return v >> 8 < len(q) and bool(q[v >> 8][0] & COUNTER)
        for e in events:
            r = e['record']; sheet = 0 if r[9] else word(r, 0x2D); there = int(a.there(r)); chest = self.chest(e, r); x, y = (r[2], r[3]) if r[9] else (r[2] + r[0x3E], r[3] + r[0x3F]); gone = bool(sheet and not there and r[0x3C] & 4)
            if chest:
                closed = self.closed(r) if sheet else 0; opened = self.closed(r, True) if closed and r[0x3C] & 4 else 0
                chests.append({'map': m, 'x': x, 'y': y, 'mark': word(r, 0x0D), 'number': -1 if chest['gil'] else chest['holds'], 'count': max(1, chest['count']), 'gil': chest['gil'], 'solid': r[8] & 1, 'closed': closed, 'opened': opened, 'there': int(there and not chest['special']),
                               'event': e['id'], 'battle': chest['battle']})
                if closed or not sheet: continue
            says = self.said(e['commands']) if r[0x0A] in (1, 8) and not chest and not gone else []
            if not sheet:                                                         # a place that answers, or is closed as long as the event is there
                stops = lambda i, j: int(bool(r[9] and r[8] & 1 and r[0x30] == walk and open_(i, j)))
                for i in range(max(1, r[4]) if max(1, r[4]) * max(1, r[5]) <= 12 else 0):
                    for j in range(max(1, r[5])):
                        if not says and not stops(x + i, y + j): continue
                        people.append(self.row(m, x + i, y + j, None, there, says, e, r, turns=0, solid=stops(x + i, y + j), over=int(any(counter(x + i + s, y + j + t) and open_(x + i + 2 * s, y + j + 2 * t) for s, t in STEPS))))
                continue
            if self.waits(r, x, y, w, h, layers, open_, not e['commands'] and not r[0x0A]): there = 0
            figures, facing, treads, turns = self.seen(r, gone); there |= int(gone); area = {}; keeps = []; moves = int(2 <= r[0x3A] <= 6 and open_(x, y) and not gone)
            if moves and (r[0x3A] == 2 or r[0x42]): area = {'area_x': r[2], 'area_y': r[3], 'area_wide': max(1, r[4]), 'area_high': max(1, r[5])}
            if moves and r[0x3A] == 6:                                            # there and back: the line they stand in, as far as it is open
                d = STEPS[r[0x3B] & 3]
                for sign in (1, -1):
                    i, j = x, y
                    while open_(i, j): keeps.append(j * w + i); i, j = i + sign * d[0], j + sign * d[1]
                keeps = sorted(set(keeps))
            solid = r[8] & 1 if r[0x30] == walk else 0; c = self.constant; over = int(any(counter(x + i, y + j) and open_(x + 2 * i, y + 2 * j) for i, j in STEPS)); here = next((f for f in figures if f[1:] == (0, 0)), None)
            for figure, right, down in figures:                                   # what is drawn from another square than the one it stands on stops nobody and does not answer there
                if (figure, right, down) != here: people.append(self.row(m, x + right, y + down, figure, there, [], e, r, turns=0, solid=0, treads=treads))
            if here or solid or says:
                people.append(self.row(m, x, y, here and here[0], there, says, e, r, facing=facing, treads=treads, turns=int(turns and r[0x3C] & 1), solid=solid, moves=moves, pause=max(1, c[0x41 + min(r[0x40], 4)]), pace=max(1, c[0x36 + min(r[0x3D], 7)]),
                                       keeps=keeps, over=over, **area))
        return people, chests

    @staticmethod
    def waits(r, x, y, w, h, layers, open_, idle):
        """Whether somebody or something waits in a corner of the map for a scene, out of sight: where the map shows only what its corner shows; who is `idle` (nothing begins its script, or it has none) also in the first two rows, and a person at an edge or where one cannot stand."""
        if not (0 <= x < w and 0 <= y < h): return True
        look = lambda v: v if v >> 8 else 0; corner = all(look(t[y * w + x]) == look(t[0]) for t in layers.values()) and x < 16 and y < (2 if r[0x0A] == 1 else 8)       # chip 0 of a sheet shows nothing
        return corner or idle and (y < 2 and x < 16 or r[0x2A] == PEOPLE_RECORD and (y < 2 or x in (0, w - 1) or not open_(x, y)))

    def row(self, m, x, y, figure, there, says, e, r, **more):
        given = {**module_people.PEOPLE_ALLOWED, 'keeps': [], **more}
        return {'map': m, 'x': x, 'y': y, 'figure': figure, **{k: given[k] for k in module_people.PEOPLE_ALLOWED}, 'there': there, 'says': self.talk.of(says), 'event': e['id'], 'layer': r[0x30], 'sheet_number': word(r, 0x2D), 'variant': r[0x2F], 'record': r[0x2A],
                'group': r[0x2B], 'animation': r[0x2C], 'start': r[0x0A], 'blocks': r[8] & 1, 'movement': r[0x3A]}

    def chest(self, e, r):
        """What a chest holds, or None for another event: the variables of bank 2 before the common event 259 (docs/games/ff5-module.md); `special`: it teaches a spell."""
        import ff5_maps
        last = None
        for raw in e['commands']:
            name, v = ff5_maps.decode_command(raw, self.opcodes)
            if name == 'VARIABLE_SET_LIST' and v['bank'] == 2: last = dict(map(tuple, v['pairs']))
            elif name == 'CALL' and v['event'] == 259 and last is not None and r[0x0B] and r[0x0C] == 3:
                g = lambda k: last.get(k, 0); return {'holds': g(8), 'count': g(9), 'gil': g(10), 'battle': g(0) if g(14) == 1 else -1, 'special': g(12) == 89}
        return None

    def closed(self, r, gone=False):
        """The number from 1 of the picture of a closed chest (`gone`: an open one), when it is one picture of 32 x 32 dots that lies on its square; else 0."""
        keys = self.pictures.shown(r[0x2A], self.animation(r, gone)); parts = keys[0][1] if len(keys) == 1 else ()
        if len(parts) != 1 or parts[0][0][2:] != (32, 32) or parts[0][1:4] != (-16, -16, 0) or r[6] or r[7]: return 0
        key = word(r, 0x2D), r[0x2F], parts[0][0]
        if key not in self.chests: self.chests.append(key)
        return self.chests.index(key) + 1

    def chest_sheet(self):
        """(width, height, RGBA) of the sheet of chests, closed and open, sixteen a row; tile 0 is nothing."""
        high = 32 * (len(self.chests) // 16 + 1); out = bytearray(4 * 512 * high)
        for k, (sheet, variant, (u, v, _w, _h)) in enumerate(self.chests, 1):
            rgba, W, _H = self.pictures.sheet(sheet, variant)
            for y in range(32): at = 4 * ((k // 16 * 32 + y) * 512 + k % 16 * 32); out[at:at + 128] = rgba[4 * ((v + y) * W + u):4 * ((v + y) * W + u) + 128]
        return 512, high, bytes(out)
