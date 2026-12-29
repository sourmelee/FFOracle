#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the bodies of battle: the monsters (bones, corners, faces, motions, pictures; posed and painted) and the grounds they stand on.

  python3 -B tools/ff8_bodies.py DISC --check                              every monster: each part read to its end
  python3 -B tools/ff8_bodies.py DISC --list                               bones, corners, faces, motions and pictures of each
  python3 -B tools/ff8_bodies.py DISC --draw N --out OUT.png [--motion 0] [--frame 0] [--turn 30] [--tilt 10] [--size 320]
  python3 -B tools/ff8_bodies.py DISC --sheet OUT.png [--from 0 --to 40]   many on one sheet
  python3 -B tools/ff8_bodies.py DISC --party OUT.png                      the party in its costumes and every weapon
  python3 -B tools/ff8_bodies.py DISC --ground N --out OUT.png [--eye 3000 -1500 -6000] [--at 0 -600 0]     a ground of battle seen from a place

A monster is one file (`battle/167` to `310`) of eleven parts; here are parts 1, 2, 3 and 11. From the battle program `root/25`, loaded at 80098000:
1  the bones: 16 bytes (how many, a scale, place of the figure, all else open), then 48 bytes a bone: the bone it hangs on (-1 none), its length, room for its turns, scale and matrix (800BC420).
2  the body: how many objects, their places; an object: how many groups; a group: its bone, how many corners, corners of three numbers; then triangles, squares, two counts more (zero), four
   bytes; triangles of 16 bytes, squares of 20 (800BB1B4, 800BB3F8). The last four bytes of the part count the corners of the largest object.
3  the motions: how many, their places; a motion: how many frames, then a stream of bits, the lowest first (800BCA3C): for every frame how the figure's place changes and how each bone's three
   turns change from the frame before; the first frame starts from zero (800BCF6C).
11 the pictures in the console's TIM form, each with the place where it goes in the picture memory; the faces name pages and colours by those places.
The height counts downward. Pictures of the game do not go into the repository.
"""
import argparse, collections, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X

FIRST, LAST = 167, 310
PLACE_BITS, TURN_BITS = (3, 6, 9, 16), (3, 6, 8, 12)                                    # the widths a number of two bits chooses from (800E3F14 and 800E3F18 of the battle program)


class Bits:
    def __init__(self, b, at): self.b, self.n = b, 8 * at
    def take(self, many):
        """800BC818: the next `many` bits, the lowest first, as a number with a sign."""
        at, off = self.n >> 3, self.n & 7; v = int.from_bytes(self.b[at:at + 4], 'little') >> off & (1 << many) - 1; self.n += many; return v - (1 << many) if many and v >> many - 1 else v
    def place(self): k = self.take(2) & 3; return self.take(PLACE_BITS[k])               # 800BC88C
    def turn(self):                                                                     # 800BC908
        if not self.take(1): return 0
        k = self.take(2) & 3; return self.take(TURN_BITS[k])
    def scale(self): return self.take(16) + 1024 if self.take(1) else 1024               # 800BC9C8


def _turn(axis, steps):
    c, s = math.cos(math.pi * steps / 2048), math.sin(math.pi * steps / 2048)
    return ((1, 0, 0), (0, c, -s), (0, s, c)) if axis == 0 else ((c, 0, s), (0, 1, 0), (-s, 0, c)) if axis == 1 else ((c, -s, 0), (s, c, 0), (0, 0, 1))


def _mul(a, b): return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


class Body:
    def __init__(self, b, bones, body, motions=None, pictures=None):
        """`b`: the file; the others are (place, end) of the parts."""
        self.b = b; self.problems = []; self.bones = []; self.objects = []; self.motions = []; self.pictures = []; self.leftovers = 0; self.kept = {}
        self._bones(*bones); self._body(*body)
        if motions: self._motions(*motions)
        if pictures: self._pictures(*pictures)

    def _bones(self, a, e):
        many, self.mark, self.scale = struct.unpack_from('<BBh', self.b, a); self.head = self.b[a:a + 16]
        if a + 16 + 48 * many != e: self.problems.append('the bones do not fill their part: %d of %d bytes' % (16 + 48 * many, e - a)); return
        for i in range(many):
            parent, length = struct.unpack_from('<2h', self.b, a + 16 + 48 * i); self.bones.append((parent, length))
            if not -1 <= parent < i or (parent == -1) != (i == 0): self.problems.append('bone %d hangs on %d' % (i, parent))
            if any(self.b[a + 20 + 48 * i:a + 64 + 48 * i]):                                    # leftovers of the makers' memory, only from the 67th bone on; the program writes over them
                self.leftovers += 1
                if i < 66: self.problems.append('bone %d has more than the bone it hangs on and a length' % i)

    def _body(self, a, e):
        many = struct.unpack_from('<I', self.b, a)[0]; at = struct.unpack_from('<%dI' % many, self.b, a + 4); self.corner_count = struct.unpack_from('<I', self.b, e - 4)[0]; end = a + 4 + 4 * many
        for o in at:
            q = a + o
            if q != end: self.problems.append('an object does not begin where the last ended (%d of %d)' % (q - a, end - a))
            groups = []; n = struct.unpack_from('<H', self.b, q)[0]; q += 2; corners = []
            for _ in range(n):
                bone, k = struct.unpack_from('<2H', self.b, q); q += 4; groups.append((bone, k)); corners += [(bone, struct.unpack_from('<3h', self.b, q + 6 * i)) for i in range(k)]; q += 6 * k
                if bone >= len(self.bones): self.problems.append('corners on bone %d, which is not there' % bone)
            q = a + ((q - a + 3) & ~3); triangles, squares, more, more2 = struct.unpack_from('<4H', self.b, q); rest = self.b[q + 8:q + 12]; q += 12; faces = []
            if any(rest): self.problems.append('four bytes behind the counts: %s' % rest.hex())
            for i in range(triangles):
                x, y, z, w, u0, colours, u1, page = struct.unpack_from('<8H', self.b, q); q += 16; faces.append(((x & 0xFFF, y, z), [(v & 255, v >> 8) for v in (u0, u1, w)], colours, page, x >> 12, None))
            for i in range(squares):
                x, y, z, w, u0, colours, u1, page, u2, u3 = struct.unpack_from('<10H', self.b, q); q += 20; faces.append(((x & 0xFFF, y, z, w), [(v & 255, v >> 8) for v in (u0, u1, u2, u3)], colours, page, x >> 12, None))
            for i in range(more):                                                       # triangles and squares with a light of their own: red, green, blue (128: as the picture is) and the console's word (2: see-through)
                x, y, z, w, u0, colours, u1, page, *light = struct.unpack_from('<8H4B', self.b, q); q += 20; faces.append(((x, y, z), [(v & 255, v >> 8) for v in (u0, u1, w)], colours, page, 8, tuple(light)))
            for i in range(more2):
                x, y, z, w, u0, colours, u1, page, u2, u3, *light = struct.unpack_from('<10H4B', self.b, q); q += 24; faces.append(((x, y, z, w), [(v & 255, v >> 8) for v in (u0, u1, u2, u3)], colours, page, 8, tuple(light)))
            if any(c >= len(corners) for f in faces for c in f[0]): self.problems.append('a face names a corner that is not there')
            self.objects.append({'groups': groups, 'corners': corners, 'faces': faces, 'triangles': triangles}); end = q
        if end + 4 != e: self.problems.append('the body ends at %d of %d' % (end - a, e - a))
        if self.objects and max(len(o['corners']) for o in self.objects) != self.corner_count: self.problems.append('the part does not end with the corners of its largest object')

    def _motions(self, a, e):
        many = struct.unpack_from('<I', self.b, a)[0]; at = struct.unpack_from('<%dI' % many, self.b, a + 4)
        self.motions = [(self.b[a + o], a + o + 1) for o in at]; self.motions_end = e; self.motion_ends = [a + o for o in at[1:]] + [e]

    def frames(self, k):
        """Every frame of a motion: [(place, [turns of each bone], [scales or None])]; and how many bits the stream took."""
        many, at = self.motions[k]; s = Bits(self.b, at); place = [0, 0, 0]; turns = [[0, 0, 0] for _ in self.bones]; out = []
        for _ in range(many):
            for i in range(3): place[i] += s.place()
            scaled = s.take(1) & 1; scales = []
            for t in turns:
                for i in range(3): t[i] += s.turn()
                if scaled: scales.append(tuple(s.scale() for _i in range(3)))
            out.append((tuple(place), [tuple(t) for t in turns], scales or None))
        return out, s.n - 8 * at

    def _pictures(self, a, e):
        many = struct.unpack_from('<I', self.b, a)[0]; at = struct.unpack_from('<%dI' % (many + 1), self.b, a + 4); self.v = {}
        for o in at[:-1]:
            t = a + o; magic, flag, size, cx, cy, cw, ch = struct.unpack_from('<3I4H', self.b, t); i = t + 8 + size; size2, x, y, w, h = struct.unpack_from('<I4H', self.b, i)
            if magic != 0x10 or flag not in (8, 9) or size != 12 + 2 * cw * ch or size2 != 12 + 2 * w * h: self.problems.append('a picture is not in the known form'); continue
            self.pictures.append(((cx, cy, cw, ch), (x, y, w, h)))
            for p, (px, py, pw, ph) in ((t + 20, (cx, cy, cw, ch)), (i + 12, (x, y, w, h))):
                for j in range(ph): self.v.update({(py + j) * 1024 + px + n: v for n, v in enumerate(struct.unpack_from('<%dH' % pw, self.b, p + 2 * pw * j))})
        if at and a + at[-1] != e: self.problems.append('the pictures end at %d of %d' % (at[-1], e - a))

    def texel(self, colours, page, u, v):
        tx, ty, cx, cy = (page & 15) * 64, (page >> 4 & 1) * 256, (colours & 63) * 16, colours >> 6; eight = page >> 7 & 3 == 1; word = self.v.get((ty + v) * 1024 + tx + (u >> 1 if eight else u >> 2))
        return None if word is None else self.v.get(cy * 1024 + cx + (word >> 8 * (u & 1) & 255 if eight else word >> 4 * (u & 3) & 15))

    def outside(self): return sum(any(self.texel(c, p, u, v) is None for u, v in uv) for o in self.objects for _k, uv, c, p, _m, _l in o['faces'])

    def pose(self, frame=None, order=(1, 0, 2)):
        """Where every corner stands: [[(x, y, z)] for each object], by the routine 800BC420: a bone starts at the end of the one it hangs on (its length along its own z) and turns by Y times X times Z,
        4,096 steps to a turn; the first is scaled by the scale over 4,096 and stands at the place times the scale over 256."""
        place, turns, scales = frame or ((0, 0, 0), [(0, 0, 0)] * len(self.bones), None); f = self.scale / 4096; M = []; T = []; S = []
        for i, ((parent, length), t) in enumerate(zip(self.bones, turns)):
            R = _mul(_mul(_turn(order[0], t[order[0]]), _turn(order[1], t[order[1]])), _turn(order[2], t[order[2]])); own = scales[i] if scales else (1024,) * 3
            if parent < 0: M.append(tuple(tuple(v * f for v in row) for row in R)); T.append(tuple(p * self.scale / 256 for p in place)); S.append([v / 1024 for v in own]); continue
            m, at, s, L = M[parent], T[parent], S[parent], self.bones[parent][1]; s2 = [s[k] * own[k] / 1024 for k in range(3)]
            T.append(tuple(at[r] + m[r][2] * s[2] * L for r in range(3))); M.append(_mul(m, R)); S.append(s2)
        out = []
        for o in self.objects:
            q = []
            for bone, (x, y, z) in o['corners']:
                m, t, s = M[bone], T[bone], S[bone]; x, y, z = x * s[0], y * s[1], z * s[2]; q.append(tuple(t[r] + m[r][0] * x + m[r][1] * y + m[r][2] * z for r in range(3)))
            out.append(q)
        return out

    def seams(self, posed):
        """The summed length of the edges that join corners of two bones: short when the bones are turned the right way."""
        return sum(math.dist(p[a], p[b]) for o, p in zip(self.objects, posed) for f in o['faces'] for a, b in zip(f[0], f[0][1:] + f[0][:1]) if o['corners'][a][0] != o['corners'][b][0])

    def cover(self, faces, seen, w, h, near, img, through, deep=False):
        """Paints faces into `img` (`near`: the depth of every dot). `seen`: across, down, depth of every corner, None behind the eye; with `deep` the depth is 1 over the distance and the places in
        the picture follow the distance as an eye sees it. First the solid faces, then (`through`) the see-through ones, by the console's four ways: half and half, added, taken away, a quarter added."""
        for cs, uv, colours, page, _mark, light in faces:
            clear = light[3] & 2 if light else page >> 9
            if bool(clear) != bool(through) or any(seen[c] is None for c in cs): continue
            kept = self.kept.setdefault((colours, page), {}); way = page >> 5 & 3
            for i, j, l in ((0, 1, 2),) if len(cs) == 3 else ((0, 1, 2), (1, 3, 2)):
                (ax, ay, az), (bx, by, bz), (cx, cy, cz) = seen[cs[i]], seen[cs[j]], seen[cs[l]]; area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                if abs(area) < 1e-9: continue
                y0, y1, x0, x1 = max(0, int(min(ay, by, cy))), min(h, int(max(ay, by, cy)) + 2), max(0, int(min(ax, bx, cx))), min(w, int(max(ax, bx, cx)) + 2)
                for y in range(y0, y1):
                    for x in range(x0, x1):
                        q = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / area; r = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / area; p = 1 - q - r
                        if p < 0 or q < 0 or r < 0: continue
                        z = p * az + q * bz + r * cz; n = y * w + x
                        if deep:
                            p, q, r = p * az / z, q * bz / z, r * cz / z; z = -z
                        if z >= near[n]: continue
                        t = int(p * uv[i][0] + q * uv[j][0] + r * uv[l][0] + .5), int(p * uv[i][1] + q * uv[j][1] + r * uv[l][1] + .5)
                        if t not in kept: kept[t] = self.texel(colours, page, *t)
                        c = kept[t]
                        if not c: continue
                        rgb = [(c >> g & 31) * 255 // 31 for g in (0, 5, 10)]
                        if light: rgb = [min(255, v * k >> 7) for v, k in zip(rgb, light)]
                        if through and c & 0x8000 and img[4 * n + 3]:
                            old = img[4 * n:4 * n + 3]; rgb = [(m + v) // 2 if way == 0 else min(255, m + v) if way == 1 else max(0, m - v) if way == 2 else min(255, m + v // 4) for m, v in zip(old, rgb)]
                        else: near[n] = z
                        img[4 * n:4 * n + 4] = bytes(rgb) + b'\xff'

    def paint(self, frame=None, turn=30, tilt=10, size=320, hidden=()):
        """(width, height, picture): turned about its height by `turn` degrees, seen from `tilt` degrees above. See-through faces are mixed with what is behind (`cover`)."""
        a, b = math.radians(turn), math.radians(tilt); posed = self.pose(frame); seen = []
        for k, p in enumerate(posed):
            row = []
            for x, y, z in p: across, deep = x * math.cos(a) + z * math.sin(a), z * math.cos(a) - x * math.sin(a); row.append((across, y * math.cos(b) - deep * math.sin(b), deep * math.cos(b) + y * math.sin(b)))
            seen.append(row)
        every = [p for k, row in enumerate(seen) if k not in hidden for p in row]
        if not every: return 1, 1, bytes(4)
        x0, x1, y0, y1 = min(p[0] for p in every), max(p[0] for p in every), min(p[1] for p in every), max(p[1] for p in every); f = (size - 8) / max(x1 - x0, y1 - y0, 1e-6); w, h = int((x1 - x0) * f) + 8, int((y1 - y0) * f) + 8
        near = [1e30] * (w * h); img = bytearray(4 * w * h); rows = [(o['faces'], [((x - x0) * f + 4, (y - y0) * f + 4, d) for x, y, d in seen[k]]) for k, o in enumerate(self.objects) if k not in hidden]
        for through in (0, 1):
            for faces, s in rows: self.cover(faces, s, w, h, near, img, through)
        return w, h, bytes(img)


def monster(disc, n):
    """The body of monster n (0 to 143), or None for the stand-in."""
    b = disc.read('battle/%d' % (FIRST + n))
    if struct.unpack_from('<I', b)[0] != 11: return None
    at = struct.unpack_from('<12I', b, 4); return Body(b, (at[0], at[1]), (at[1], at[2]), (at[2], at[3]), (at[10], at[11]))


CHARACTERS = 311, 360                                                                    # the party's bodies and weapons; 320 is empty
WHO = {311: 'Squall', 312: 'Squall in uniform', 321: 'Zell', 322: 'Zell in uniform', 327: 'Irvine', 332: 'Quistis', 337: 'Rinoa', 343: 'Selphie', 344: 'Selphie in uniform', 349: 'Seifer', 351: 'Edea', 352: 'Laguna', 353: 'Laguna in uniform',
       355: 'Kiros', 356: 'Kiros in uniform', 358: 'Ward', 359: 'Ward in uniform'}                 # named by what one sees when they are drawn, and in the order of the program's lists (`files_of`)


BODIES_AT, WEAPONS_AT = 0x800E3E24, 0x800E3E50


def files_of(disc):
    """{character 0 to 10: (his bodies, his weapons)} as files of `battle/`, by the two lists of the program (the loaders 800B9BF8 and 800B9F34 of bodies, 800BA2D0 and 800BA640 of weapons, look them up by character and costume, by character and the step of the
    weapon (byte 6 of its row in the kernel), and read the file after the number they find). Edea has no weapon of her own."""
    b = disc.read('root/25'); word = lambda at, form: struct.unpack_from(form, b, at - 0x80098000); bodies = word(BODIES_AT, '<11I'); weapons = word(WEAPONS_AT, '<11I'); starts = sorted(x for x in bodies + weapons if x) + [BODIES_AT]; out = {}
    for m, pair in enumerate(zip(bodies, weapons)):
        both = []
        for at in pair:
            end = starts[starts.index(at) + 1] if at else at; both.append(list(dict.fromkeys(v + 1 for v in word(at, '<%dh' % ((end - at) // 2)) if v)) if at else [])
        out[m] = tuple(both)
    return out


def character(disc, n):
    """('body' or 'weapon' or 'hands', Body or None) of file `battle/n`, 311 to 360. A body has seven parts (bones, body, motions, two small ones, pictures, one more), a weapon eight (bones, body, motions, two
    small ones, a sound, pictures, one more); five weapons (323 to 326, 357) are worn on the hands and have no body of their own (five parts). 351 is a body with a weapon's parts too (ten)."""
    b = disc.read('battle/%d' % n)
    if len(b) < 8: return None, None
    many = struct.unpack_from('<I', b)[0]; at = struct.unpack_from('<%dI' % (many + 1), b, 4); picture = {7: 5, 8: 6, 10: 8}.get(many)
    if picture is None: return 'hands', None
    return 'weapon' if many == 8 else 'body', Body(b, (at[0], at[1]), (at[1], at[2]), (at[2], at[3]), (at[picture], at[picture + 1]))


GROUND_BASE, GROUNDS = 0x8013E000, 163


class Ground:
    """A ground of battle: `battle/1` to `163`, packed: a program of 1,400 bytes loaded at 8013E000 (the same in all but for the places it names), its settings, the ways of the camera, and a list of six
    parts, whose place stands in the program's first instructions. Parts 1 to 4 are groups, each with bones, body and motions as a monster has (a group can be missing: its place is that of the
    next); the fourth stands where the camera is and turns slowly about its height (the sky). Part 6 is one picture in the console's TIM form; part 5 is empty where its place is that of part 6."""
    def __init__(self, disc, n):
        self.n = n; self.b = u = disc.unpacked('battle/%d' % n); self.problems = []; self.groups = [None] * 4; low = None
        high = {}
        for a in range(0, 0x1000, 4):                                                  # the first place the program makes (lui, addiu) that is the head of a list of six parts
            w = struct.unpack_from('<I', u, a)[0]
            if w >> 26 == 15: high[w >> 16 & 31] = (w & 0xFFFF) << 16
            elif w >> 26 == 9 and w >> 21 & 31 in high:
                at = high[w >> 21 & 31] + ((w & 0xFFFF) ^ 0x8000) - 0x8000 - GROUND_BASE
                if 0 < at < len(u) - 32 and at % 4 == 0 and struct.unpack_from('<2I', u, at) == (6, 32): low = at + GROUND_BASE; break
        if low is None: self.problems.append('the program does not name its list'); return
        self.at = a = low - GROUND_BASE; many = struct.unpack_from('<I', u, a)[0]
        if many != 6: self.problems.append('the list holds %d parts' % many); return
        self.places = p = struct.unpack_from('<7I', u, a + 4); self.end = a + p[6]
        if list(p) != sorted(p) or a + p[6] != len(u): self.problems.append('the parts end at %d of %d' % (a + p[6], len(u)))
        for k in range(4):
            if p[k] == p[k + 1]: continue
            q = a + p[k]; head = struct.unpack_from('<5I', u, q)
            if head[0] != 3 or head[4] != p[k + 1] - p[k]: self.problems.append('group %d: its list says %s' % (k, head))
            g = Body(u, (q + head[1], q + head[2]), (q + head[2], q + head[3]), (q + head[3], q + head[4])); self.groups[k] = g; self.problems += ['group %d: %s' % (k, x) for x in g.problems]
        self.extra = p[5] - p[4]; t = a + p[5]; self.v = {}; magic, flag, size, cx, cy, cw, ch = struct.unpack_from('<3I4H', u, t); i = t + 8 + size; size2, x, y, w, h = struct.unpack_from('<I4H', u, i); self.picture = (cx, cy, cw, ch), (x, y, w, h)
        if magic != 0x10 or size != 12 + 2 * cw * ch or size2 != 12 + 2 * w * h or not 0 <= len(u) - i - size2 < 4: self.problems.append('the picture does not fill the last part')
        for at, (px, py, pw, ph) in ((t + 20, (cx, cy, cw, ch)), (i + 12, (x, y, w, h))):
            for j in range(ph): self.v.update({(py + j) * 1024 + px + m: v for m, v in enumerate(struct.unpack_from('<%dH' % pw, u, at + 2 * pw * j))})
        for g in self.groups:
            if g: g.v = self.v


    def view(self, eye=(3000, -1500, -6000), at=(0, -600, 0), size=(480, 336), zoom=1.1, sky=0):
        """(width, height, picture) as seen from `eye` toward `at` (across, height counted downward, deep). The fourth group goes with the eye and is turned by `sky` steps, as the program does it. The place of the eye here is a choice of this tool: the ways of the camera are not read."""
        w, h = size; f = [b - a for a, b in zip(eye, at)]; long = math.sqrt(sum(v * v for v in f)) or 1; f = [v / long for v in f]; flat = math.hypot(f[0], f[2]) or 1e-9; right = (f[2] / flat, 0, -f[0] / flat)
        down = (f[1] * right[2] - f[2] * right[1], f[2] * right[0] - f[0] * right[2], f[0] * right[1] - f[1] * right[0]); down = down if down[1] > 0 else tuple(-v for v in down); img = bytearray(4 * w * h); jobs = []; turn = _turn(1, sky)
        for k in (3, 0, 1, 2):
            g = self.groups[k]
            if not g: continue
            for o, corners in zip(g.objects, g.pose(g.frames(0)[0][0] if g.motions else None)):
                seen = []
                for c in corners:
                    if k == 3: p = [sum(turn[r][m] * c[m] for m in range(3)) for r in range(3)]
                    else: p = [a - b for a, b in zip(c, eye)]
                    d = sum(a * b for a, b in zip(p, f)); seen.append((w / 2 + sum(a * b for a, b in zip(p, right)) * zoom * w / 2 / d, h / 2 + sum(a * b for a, b in zip(p, down)) * zoom * w / 2 / d, 1 / d) if d > 16 else None)
                jobs.append((k, g, o['faces'], seen))
        for sky_first in (True, False):                                                 # everything stands before the sky
            near = [1e30] * (w * h)
            for through in (0, 1):
                for k, g, faces, seen in jobs:
                    if (k == 3) == sky_first: g.cover(faces, seen, w, h, near, img, through, True)
        return w, h, bytes(img)


def grounds(disc):
    return [(n, Ground(disc, n)) for n in range(1, GROUNDS + 1)]


def check(disc):
    """(counts, what does not fit) for every monster."""
    c = collections.Counter(); bad = []; best = collections.Counter(); left = collections.Counter()
    for n in range(LAST - FIRST + 1):
        m = monster(disc, n)
        if m is None: c['stand-ins'] += 1; continue
        bad += ['monster %d: %s' % (n, p) for p in m.problems]; c['monsters'] += 1; c['bones'] += len(m.bones); c['bones with leftovers'] += m.leftovers; c['objects'] += len(m.objects); c['corners'] += sum(len(o['corners']) for o in m.objects); c['faces'] += sum(len(o['faces']) for o in m.objects); c['pictures'] += len(m.pictures)
        c['faces outside the pictures'] += m.outside(); c['motions'] += len(m.motions); first = None
        for k in range(len(m.motions)):
            got, bits = m.frames(k); c['frames'] += len(got); end = m.motions[k][1] + (bits + 7) // 8; c['frames with scales'] += sum(f[2] is not None for f in got); room = m.motion_ends[k] - end; left[room] += 1
            if not 0 <= room < 5 or any(m.b[end:m.motion_ends[k]]): bad.append('monster %d: motion %d leaves %d bytes' % (n, k, room))
            first = first or (got[0] if got else None)
        if first and len(m.bones) > 1:
            sums = {o: m.seams(m.pose(first, o)) for o in ((1, 0, 2), (0, 1, 2), (0, 2, 1), (1, 2, 0), (2, 0, 1), (2, 1, 0))}; low = min(sums.values()); win = [o for o, v in sums.items() if v <= low * 1.000001]
            best['no difference' if len(win) == 6 else 'Y X Z alone' if win == [(1, 0, 2)] else 'Y X Z with others' if (1, 0, 2) in win else 'another'] += 1
    c.update({'order of turns, ' + k: v for k, v in best.items()}); c.update({'motions with %d bytes behind' % k: v for k, v in left.items()}); return c, bad


def check_members(disc):
    """(counts, what does not fit) for the party's bodies and weapons."""
    c = collections.Counter(); bad = []; owner = None
    for n in range(CHARACTERS[0], CHARACTERS[1] + 1):
        kind, m = character(disc, n); c['files of kind ' + str(kind)] += 1
        if m is None: continue
        bad += ['file %d: %s' % (n, p) for p in m.problems]; c['bones'] += len(m.bones); c['corners'] += sum(len(o['corners']) for o in m.objects); c['faces'] += sum(len(o['faces']) for o in m.objects); c['faces outside the pictures'] += m.outside(); c['motions'] += len(m.motions)
        if kind == 'body': owner = len(m.motions); bad += [] if n in WHO else ['file %d: a body without a name' % n]
        elif len(m.motions) != owner: bad.append('file %d: a weapon with %d motions behind a body with %d' % (n, len(m.motions), owner))
        for k in range(len(m.motions)):
            got, bits = m.frames(k); c['frames'] += len(got); room = m.motion_ends[k] - m.motions[k][1] - (bits + 7) // 8
            if not 0 <= room < 5 or any(m.b[m.motion_ends[k] - room:m.motion_ends[k]]): bad.append('file %d: motion %d leaves %d bytes' % (n, k, room))
    return c, bad


def check_grounds(disc):
    """(counts, what does not fit) for the 163 grounds."""
    c = collections.Counter(); bad = []
    for n, g in grounds(disc):
        bad += ['ground %d: %s' % (n, p) for p in g.problems]; c['grounds'] += 1; c['with a fifth part'] += getattr(g, 'extra', 0) > 0
        for x in g.groups:
            if not x: continue
            c['groups'] += 1; c['objects'] += len(x.objects); c['corners'] += sum(len(o['corners']) for o in x.objects); c['faces'] += sum(len(o['faces']) for o in x.objects); c['faces with a light'] += sum(f[5] is not None for o in x.objects for f in o['faces'])
            c['faces outside the picture'] += x.outside(); c['groups that move'] += any(m[0] > 1 for m in x.motions)
            for k in range(len(x.motions)):
                end = x.motions[k][1] + (x.frames(k)[1] + 7) // 8; room = x.motion_ends[k] - end
                if not 0 <= room < 5 or any(x.b[end:x.motion_ends[k]]): bad.append('ground %d: a motion leaves %d bytes' % (n, room))
    return c, bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--list', action='store_true'); A.add_argument('--draw', type=int); A.add_argument('--out')
    A.add_argument('--motion', type=int, default=0); A.add_argument('--frame', type=int, default=0); A.add_argument('--turn', type=float, default=30); A.add_argument('--tilt', type=float, default=10); A.add_argument('--size', type=int, default=320); A.add_argument('--sheet'); A.add_argument('--party', help='a sheet of the party and its weapons'); A.add_argument('--ground', type=int); A.add_argument('--eye', type=float, nargs=3, default=(3000, -1500, -6000)); A.add_argument('--at', type=float, nargs=3, default=(0, -600, 0))
    A.add_argument('--from', type=int, default=0, dest='first'); A.add_argument('--to', type=int, default=143); a = A.parse_args(); d = X.Disc(a.disc)
    import ff8_background as B, ff8_monsters
    names = dict((i, m.name) for i, m in ff8_monsters.monsters(d)) if a.list or a.sheet else {}
    if a.check:
        wrong = 0
        for name, (c, bad) in (('monsters', check(d)), ('party', check_members(d)), ('grounds', check_grounds(d))): print('\n'.join(bad[:20] + ['%s, %s: %s' % ('BAD' if bad else 'ok', name, dict(c))])); wrong += len(bad)
        return bool(wrong)
    if a.list:
        for n in range(LAST - FIRST + 1):
            m = monster(d, n)
            if m: print('%3d %-24s %2d bones, %4d corners, %4d faces in %d objects, %2d motions (%s frames), %d pictures' % (n, names.get(n, '?'), len(m.bones), sum(len(o['corners']) for o in m.objects), sum(len(o['faces']) for o in m.objects), len(m.objects), len(m.motions), ' '.join(str(x[0]) for x in m.motions), len(m.pictures)))
    if a.ground is not None: B.png(a.out, *Ground(d, a.ground).view(tuple(a.eye), tuple(a.at)))
    if a.draw is not None: m = monster(d, a.draw); B.png(a.out, *m.paint(m.frames(a.motion)[0][a.frame], a.turn, a.tilt, a.size))
    if a.party:
        a.sheet, a.first, a.to = a.party, *CHARACTERS; a.turn += 180
    if a.sheet:
        take = (lambda n: character(d, n)[1]) if a.party else (lambda n: monster(d, n)); some = [n for n in range(a.first, a.to + 1) if take(n)]; size = 180; across = 8; rows = (len(some) + across - 1) // across; sheet = bytearray(b'\x38\x30\x30\xff' * (across * size * rows * size))
        for i, n in enumerate(some):
            m = take(n); w, h, img = m.paint((m.frames(0)[0] or [None])[0], a.turn, a.tilt, size)
            for y in range(h):
                for x in range(w):
                    q = 4 * (y * w + x)
                    if img[q + 3]: p = 4 * ((i // across * size + y) * across * size + i % across * size + x); sheet[p:p + 4] = img[q:q + 4]
        B.png(a.sheet, across * size, rows * size, bytes(sheet)); print(', '.join('%d %s' % (n, WHO.get(n, 'weapon') if a.party else names.get(n)) for n in some))


if __name__ == '__main__': sys.exit(main())
