#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the figures of a field (its third file): the list at its head.

  python3 -B tools/ff8_figures.py DISC --check          every field: the list reads to its end, the blocks follow one another to the end of the file, every model a script names is there
  python3 -B tools/ff8_figures.py DISC --list 64        the figures of a field
  python3 -B tools/ff8_figures.py DISC --draw 64 --figure p006 --motion 1 --frame 10 --out /tmp/p006.png     a figure in one frame, painted, from four sides (--edges: only the edges)

The file is not packed, but each block in it is (the same packing as the files of the disc). Its first sector is a list; each entry names a block of whole sectors. Two kinds of entry:
  a character of the cast:  place, bytes when unpacked, bytes on the disc, D01000nn (nn the number of the shared body in `module/nn`), 0, name of four letters, a colour, EEEEEEEE
  any other figure:      place, bytes when unpacked, bytes on the disc, the places of its pictures ended by FFFFFFFF (top byte a mark; with A0h it is no place in the block), the place of its body, name, a colour, EEEEEEEE or a small number
Unpacked, a block of the second kind has pictures in the console's TIM form at those places, then a body (`Body`: bones, corners, faces, groups, objects) and its motions (`motions`, `frame`);\na block of the cast has motions only, for a body in `module/` (`Shared`). `Body.pose` puts the corners where a frame of a motion has them. Evidence: docs/games/ff8-psx-field.md.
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

END = 0xEEEEEEEE


class Figures:
    def __init__(self, disc, n, head=False):
        """`head`: only the first sector, which holds the list; the blocks are not there then."""
        name = 'field/%d' % (3 * n + 2); size = disc.files[name][1]; self.number = n; self.b = b = disc.begin(name, 2048) if head else disc.read(name); self.entries = []; self.problems = []; at = 0; self.named = True
        while at + 12 <= len(b):
            place, size, second, kind = struct.unpack_from('<4I', b, at)
            if place == 0: break
            e = {'at': at, 'place': place, 'bytes': size, 'on_disc': second, 'shared': None, 'pictures': [], 'body': None, 'name': '', 'colour': None}; at += 16
            if kind >> 24 == 0xD0: e['shared'] = kind & 0xFFFF; e['cast_word'] = kind; zero = struct.unpack_from('<I', b, at)[0]; at += 4; e['zero'] = zero
            else:                                                                                    # places of its pictures, the top byte a mark (1 and 2 seen; open), ended by FFFFFFFF; then the place of the body
                at -= 4
                while at + 4 <= len(b):
                    v = struct.unpack_from('<I', b, at)[0]; at += 4
                    if v == 0xFFFFFFFF: break
                    e['pictures'].append((v & 0xFFFFFF, v >> 24))
                    if len(e['pictures']) > 16: self.problems.append('entry at %d: no end of its pictures' % e['at']); break
                if self.problems: break
                e['body'] = struct.unpack_from('<I', b, at)[0]; at += 4
            name, colour, end = struct.unpack_from('<4sII', b, at)
            if len(name) == 4 and name[:1].isalpha() and name[1:].isdigit(): e['name'] = name.decode('ascii'); e['colour'] = colour; e['end'] = end; at += 12     # the last word is EEEEEEEE, or a small number in a few (open)
            else: self.named = False                                                                   # the test rooms have entries without name, colour and end
            self.entries.append(e)
        self.list_end = at

    def check(self):
        out = list(self.problems); want = 0x800
        for e in self.entries:
            if e['place'] != want: out.append('entry "%s" begins at %Xh, not at %Xh' % (e['name'], e['place'], want)); break
            want = e['place'] + e['on_disc']
            if e['on_disc'] & 0x7FF: out.append('entry "%s" has %d bytes on the disc' % (e['name'], e['on_disc']))
            if any(p >= e['bytes'] for p, mark in e['pictures'] if not mark & 0x80) or (e['body'] or 0) >= e['bytes']: out.append('entry "%s": a place outside its block' % e['name'])
        if not out and self.entries and want != len(self.b): out.append('the blocks end at %Xh, the file at %Xh' % (want, len(self.b)))
        if any(self.b[self.list_end:0x800]): out.append('bytes after the list are not zero')
        return out

    def unpacked(self, i):
        e = self.entries[i]; return X.lzs(self.b[e['place']:e['place'] + e['on_disc']])


class Body:
    """A body: bones, corners, the eyes that blink, faces, the groups that hang corners on bones and the objects that hold groups and faces. `at`: its place in the unpacked block; `problems` lists what does not fit."""
    def __init__(self, u, at):
        h = struct.unpack_from('<6I4H7I4B', u, at); nb, nv, nt, nf, no, ng = self.counts = h[:6]; self.triangles, self.quads = h[8], h[9]; self.places = p = h[10:17]; self.problems = []
        self.own_bones = h[17:20]; self.last = h[20]                                # three bones the program may turn by itself in place of the motion (a number past the last bone: none), and a byte
        a = 0x40; want = []
        for size in (64 * nb, 8 * nv, nt, 64 * nf, 32 * no, 8 * ng, 0): want.append(a); a += size
        if p != tuple(want) or self.triangles + self.quads != nf or h[6] or h[7]:
            self.problems.append('the parts of the body do not follow one another'); self.bones = self.corners = self.faces = self.groups = self.objects = []; self.motions_at = None; return
        self.bones = []                                                             # (the bone it hangs on counted from 1, or 0; its length along z, often below zero)
        for i in range(nb):
            r = u[at + 0x40 + 64 * i:at + 0x80 + 64 * i]; parent, mirror, zero, length = struct.unpack_from('<HHIh', r); self.bones.append((parent, length))
            if mirror != 64 * parent or zero or any(r[10:]): self.problems.append('bone %d holds more than the bone it hangs on and its length' % i); break
        self.corners = [struct.unpack_from('<3h', u, at + p[1] + 8 * i) for i in range(nv)]
        if any(u[at + p[1] + 8 * i + 6] or u[at + p[1] + 8 * i + 7] for i in range(nv)): self.problems.append('a corner has a fourth number')
        self.texture_part = t = u[at + p[2]:at + p[3]]; self.faces = []; self.eyes = None             # the part about textures is the blinking of the eyes, or empty
        if t:
            wait = struct.unpack_from('<H', t, 10)[0]
            if (len(t) != 12 + 4 * t[5] and not (t[0] == 1 and len(t) > 12 + 4 * t[5])) or t[0] > 1 or t[2] != 8 or (wait and (not wait & 0x8000 or t[0] != 1)): self.problems.append('the part about the eyes is not as known')
            else:                                                                   # a rectangle in a picture and the places of the other looks that are copied over it; the picture is counted from the last one, from 1. `every`: None for blinking (a wait of 1 to 8 by chance, 800A97E4 case 27h), else the fixed wait between looks: a picture that runs
                self.eyes = {'every': wait & 0xFF if wait else None, 'picture from the last': t[1], 'width': t[3], 'height': t[4], 'at': struct.unpack_from('<HH', t, 6), 'others': [struct.unpack_from('<HH', t, 12 + 4 * k) for k in range(t[5])], 'rest': t[12 + 4 * t[5]:]}
                if any(x + t[3] > 128 or y + t[4] > 128 for x, y in [self.eyes['at']] + self.eyes['others']): self.problems.append('the eyes reach outside the picture')
        for i in range(nf):
            f = at + p[3] + 64 * i; code, size, mark = struct.unpack_from('<IIH', u, f); n = {0x25010607: 3, 0x2D010709: 4}.get(code)
            if n is None: self.problems.append('face %d of kind %08X' % (i, code)); break
            if size not in (68, 84) or mark not in (1, 5) or any(u[f + 10:f + 12]) or any(u[f + 52:f + 54]) or any(u[f + 56:f + 64]): self.problems.append('face %d holds more than is known' % i); break
            self.faces.append({'corners': struct.unpack_from('<4H', u, f + 12)[:n], 'second': struct.unpack_from('<4H', u, f + 20)[:n], 'colours': struct.unpack_from('<4I', u, f + 28)[:n],
                               'uv': [(u[f + 44 + 2 * j], u[f + 45 + 2 * j]) for j in range(n)], 'picture': struct.unpack_from('<H', u, f + 54)[0], 'mark': mark})
        self.objects = []                                                           # (first group, groups, first triangle, triangles, first quad, quads)
        for i in range(no):
            o = struct.unpack_from('<16H', u, at + p[4] + 32 * i); self.objects.append((o[0], o[1], o[8], o[9], o[10], o[11]))
            if any(o[2:8]) or any(o[12:]): self.problems.append('object %d holds more than is known' % i); break
        self.groups = [struct.unpack_from('<4H', u, at + p[5] + 8 * i) for i in range(ng)]                 # (first corner, how many, bone counted from 1, 0)
        self.motions_at = at + p[6]
        if any(c >= nv for f in self.faces for c in f['corners']): self.problems.append('a face names a corner that is not there')
        if any(parent > i for i, (parent, _) in enumerate(self.bones)): self.problems.append('a bone hangs on a later bone')
        if sum(o[1] for o in self.objects) != ng or any(o[2] + o[3] > self.triangles or o[4] + o[5] > self.quads for o in self.objects): self.problems.append('the objects do not hold the groups and faces')
        want = 0
        for first, count, bone, zero in self.groups:
            if first != want or not 1 <= bone <= nb or zero: self.problems.append('the groups do not follow one another or name a bone that is not there'); break
            want += count
        else:
            if self.groups and want != nv: self.problems.append('the groups hold %d of %d corners' % (want, nv))

    def pose(self, position, turns, order=(0, 1, 2)):
        """Where every corner stands for one frame of a motion, in the figure's own space: [(x, y, z)]. The figure has a record before its first bone that stands at `position` and is turned a
        quarter about y. A bone starts where the bone it hangs on ends (that bone's length along its own z; the record before the first bone has no length) and turns about x, then y, then z
        (the matrix X * Y * Z, 4,096 steps to a turn) inside that bone's frame. The program then gives the whole figure its facing and the view; those are left out here."""
        M = [_turn(1, 1024)]; T = [tuple(float(v) for v in position)]
        for (parent, length), (ax, ay, az) in zip(self.bones, turns):
            t = (_turn(0, ax), _turn(1, ay), _turn(2, az)); R = _mul(_mul(t[order[0]], t[order[1]]), t[order[2]])            # `order` is there for the check only
            pm, pt = M[parent], T[parent]; L = self.bones[parent - 1][1] if parent else 0
            T.append((pt[0] + pm[0][2] * L, pt[1] + pm[1][2] * L, pt[2] + pm[2][2] * L)); M.append(_mul(pm, R))
        out = [None] * len(self.corners)
        for first, count, bone, _ in self.groups:
            m, t = M[bone], T[bone]
            for v in range(first, first + count):
                x, y, z = self.corners[v]; out[v] = (t[0] + m[0][0] * x + m[0][1] * y + m[0][2] * z, t[1] + m[1][0] * x + m[1][1] * y + m[1][2] * z, t[2] + m[2][0] * x + m[2][1] * y + m[2][2] * z)
        return out

    def seams(self, corners):
        """The summed length of the edges of faces that join corners of two groups: short when the bones are turned the right way."""
        group = {}
        for k, (first, count, _, _) in enumerate(self.groups):
            for v in range(first, first + count): group[v] = k
        return sum(math.dist(corners[a], corners[b]) for f in self.faces for a, b in zip(f['corners'], f['corners'][1:] + f['corners'][:1]) if group[a] != group[b])


class Shared:
    """A body that many fields share, `module/n` (not packed). It begins like the second kind of entry in a field's list: the places of its pictures (top byte a mark) ended by FFFFFFFF, then
    the place of its body. The body is followed by one motion of one frame, the body at rest, and by some 50 bytes that are not read. Five of the 76 files are dummies of 33 bytes."""
    def __init__(self, disc, n):
        self.b = b = disc.read('module/%d' % n); self.dummy = len(b) < 64; self.pictures = []; self.body = None; self.rest = []; self.problems = []
        if self.dummy: return
        i = 0
        while i < 0x100 and struct.unpack_from('<I', b, i)[0] != 0xFFFFFFFF: w = struct.unpack_from('<I', b, i)[0]; self.pictures.append((w & 0xFFFFFF, w >> 24)); i += 4
        if i >= 0x100: self.problems.append('no end of the places of pictures'); return
        self.body_at = struct.unpack_from('<I', b, i + 4)[0]; self.body = Body(b, self.body_at); self.problems += self.body.problems
        if any(b[i + 8:self.pictures[0][0] if self.pictures else self.body_at]): self.problems.append('more in the head than places')
        if [m for _, m in self.pictures] != [16 * k for k in range(len(self.pictures) - 1, -1, -1)]: self.problems.append('marks of the pictures: %s' % [m for _, m in self.pictures])
        if any(b[p:p + 4] != b'\x10\0\0\0' for p, _ in self.pictures): self.problems.append('no picture at a stated place')
        if self.body.motions_at is None: return
        try: self.rest, self.end = motions(b, self.body.motions_at)
        except ValueError as x: self.problems.append(str(x)); return
        if len(self.rest) != 1 or self.rest[0][0] > 1 or (self.rest[0][0] and self.rest[0][1] != len(self.body.bones)): self.problems.append('not one frame of rest: %s' % [m[:2] for m in self.rest])
        if len(b) - self.end >= 2 * 2048: self.problems.append('%d bytes after the frame of rest' % (len(b) - self.end))
        if {f['picture'] for f in self.body.faces} - set(range(len(self.pictures))): self.problems.append('a face names a picture that is not there')


def _turn(axis, steps):
    c = math.cos(2 * math.pi * steps / 4096); s = math.sin(2 * math.pi * steps / 4096)
    return (((1, 0, 0), (0, c, -s), (0, s, c)), ((c, 0, s), (0, 1, 0), (-s, 0, c)), ((c, -s, 0), (s, c, 0), (0, 0, 1)))[axis]


def _mul(a, b):
    return tuple(tuple(a[i][0] * b[0][j] + a[i][1] * b[1][j] + a[i][2] * b[2][j] for j in range(3)) for i in range(3))


def frame(u, first, bones, k):
    """Frame k of a motion whose first frame is at `first`: (where the figure stands, [(turn about x, y, z in 4,096ths) for each bone]). Each bone has four bytes: the low eight bits of the
    three turns, then a byte with two more bits for each (x in bits 0-1, y in 2-3, z in 4-5; bits 6-7 are never set); the ten bits count 1,024 to a turn."""
    at = first + k * (6 + 4 * bones); turns = []
    for b in range(bones):
        x, y, z, high = u[at + 6 + 4 * b:at + 10 + 4 * b]; turns.append(((x | (high & 3) << 8) << 2, (y | (high >> 2 & 3) << 8) << 2, (z | (high >> 4 & 3) << 8) << 2))
    return struct.unpack_from('<3h', u, at), turns


def wire(corners, faces, width=240, height=280):
    """The edges of the faces as black lines, three views side by side: x across with z up the picture, y across with z up, and x, y from above: (width, height, RGBA).
    A picture to check a pose by; the faces are not painted."""
    lo = [min(c[k] for c in corners) for k in range(3)]; hi = [max(c[k] for c in corners) for k in range(3)]; mid = [(lo[k] + hi[k]) / 2 for k in range(3)]
    scale = (min(width, height) - 16) / (max(hi[k] - lo[k] for k in range(3)) or 1); img = bytearray(b'\xff' * (4 * 3 * width * height))
    for f in faces:
        for a, b in zip(f['corners'], f['corners'][1:] + f['corners'][:1]):
            for view, (i, j, up) in enumerate(((0, 2, UP), (1, 2, UP), (0, 1, 1))):
                x0 = width / 2 + (corners[a][i] - mid[i]) * scale; y0 = height / 2 - up * (corners[a][j] - mid[j]) * scale; x1 = width / 2 + (corners[b][i] - mid[i]) * scale; y1 = height / 2 - up * (corners[b][j] - mid[j]) * scale
                n = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
                for t in range(n + 1):
                    x = int(x0 + (x1 - x0) * t / n); y = int(y0 + (y1 - y0) * t / n)
                    if 0 <= x < width and 0 <= y < height: o = 4 * (y * 3 * width + view * width + x); img[o:o + 3] = b'\0\0\0'
    return 3 * width, height, bytes(img)


def picture(b, at):
    """A picture in the console's TIM form with a list of 256 or 16 colours: (width, height, the RGBA of its pixels row by row; a colour of all zeros is see-through)."""
    kind, size, cx, cy, cw, ch = struct.unpack_from('<4xII4H', b, at); many = {9: 256, 8: 16}.get(kind)
    if many is None or cw * ch < many: raise ValueError('not a picture of 256 or 16 colours at %Xh' % at)
    colours = []
    for c in struct.unpack_from('<%dH' % many, b, at + 20): colours.append(bytes(((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31, 255 if c else 0)))
    q = at + 8 + size; n, x, y, w, h = struct.unpack_from('<I4H', b, q); w *= 2; dots = b[q + 12:q + 12 + w * h]
    if kind == 8: w *= 2; dots = [d for two in dots for d in (two & 15, two >> 4)]
    return w, h, b''.join(colours[i] for i in dots)


def paint(body, corners, pictures, turn=0, width=240, height=300):
    """The faces painted with their pictures, seen from the side with z up the picture, after `turn` steps (4,096 to a turn) about z: (width, height, RGBA). `pictures`: one (width, height,
    RGBA) for each number the faces name. No light is worked out: the program gives every face the same middle brightness too. Nearer faces cover farther ones pixel by pixel."""
    c = math.cos(2 * math.pi * turn / 4096); s = math.sin(2 * math.pi * turn / 4096); P = [(x * s + y * c, z, x * c - y * s) for x, y, z in corners]        # across, up, toward the eye
    lo = [min(p[k] for p in P) for k in range(2)]; hi = [max(p[k] for p in P) for k in range(2)]; scale = min((width - 12) / ((hi[0] - lo[0]) or 1), (height - 12) / ((hi[1] - lo[1]) or 1))
    S = [(width / 2 + (p[0] - (lo[0] + hi[0]) / 2) * scale, height / 2 - (p[1] - (lo[1] + hi[1]) / 2) * scale, p[2]) for p in P]
    img = bytearray(b'\xff' * (4 * width * height)); deep = [-1e30] * (width * height)
    for f in body.faces:
        pw, ph, pix = pictures[f['picture']]; k = f['corners']; uv = f['uv']
        for a, b, d in ((0, 1, 2),) if len(k) == 3 else ((0, 1, 2), (1, 3, 2)):                        # a quad is two triangles: its corners run in a Z
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = S[k[a]], S[k[b]], S[k[d]]; area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(area) < 1e-9: continue
            for y in range(max(0, int(min(y0, y1, y2))), min(height - 1, int(max(y0, y1, y2)) + 1) + 1):
                for x in range(max(0, int(min(x0, x1, x2))), min(width - 1, int(max(x0, x1, x2)) + 1) + 1):
                    px = x + 0.5; py = y + 0.5; w1 = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / area; w2 = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / area; w0 = 1 - w1 - w2
                    if w0 < 0 or w1 < 0 or w2 < 0: continue
                    z = w0 * z0 + w1 * z1 + w2 * z2
                    if z <= deep[y * width + x]: continue
                    tu = min(pw - 1, max(0, int(w0 * uv[a][0] + w1 * uv[b][0] + w2 * uv[d][0] + 0.5))); tv = min(ph - 1, max(0, int(w0 * uv[a][1] + w1 * uv[b][1] + w2 * uv[d][1] + 0.5))); t = 4 * (tv * pw + tu)
                    if pix[t + 3]: deep[y * width + x] = z; img[4 * (y * width + x):4 * (y * width + x) + 4] = pix[t:t + 4]
    return width, height, bytes(img)


def cover(body, seen, pictures, dots):
    """Paints the faces of a posed body into `dots`, {(x, y): (depth, red, green, blue)}, the nearest winning. `seen`: for each corner (across, down, depth) as a view sees it."""
    for f in body.faces:
        pw, ph, pix = pictures[f['picture']]; k = f['corners']; uv = f['uv']
        for a, b, d in ((0, 1, 2),) if len(k) == 3 else ((0, 1, 2), (1, 3, 2)):
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = seen[k[a]], seen[k[b]], seen[k[d]]; area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
            if abs(area) < 1e-9: continue
            for y in range(math.floor(min(y0, y1, y2)), math.floor(max(y0, y1, y2)) + 2):
                for x in range(math.floor(min(x0, x1, x2)), math.floor(max(x0, x1, x2)) + 2):
                    px = x + 0.5; py = y + 0.5; w1 = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / area; w2 = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / area; w0 = 1 - w1 - w2
                    if w0 < 0 or w1 < 0 or w2 < 0: continue
                    z = w0 * z0 + w1 * z1 + w2 * z2; old = dots.get((x, y))
                    if old and old[0] <= z: continue
                    tu = min(pw - 1, max(0, int(w0 * uv[a][0] + w1 * uv[b][0] + w2 * uv[d][0] + 0.5))); tv = min(ph - 1, max(0, int(w0 * uv[a][1] + w1 * uv[b][1] + w2 * uv[d][1] + 0.5))); t = 4 * (tv * pw + tu)
                    if pix[t + 3]: dots[(x, y)] = (z, pix[t], pix[t + 1], pix[t + 2])


def pictures_of(b, places):
    """The pictures a body's faces name by number, from the places of an entry or of a shared body: in the order of the places."""
    return [picture(b, place) for place, mark in places if not mark & 0x80]


def motions(u, at):
    """([(frames, bones, place of the first frame)], the place behind the last). A frame is three numbers of 16 bits and four bytes for each bone (`frame` reads one)."""
    n = struct.unpack_from('<H', u, at)[0]; at += 2; out = []
    for i in range(n):
        if at + 4 > len(u): raise ValueError('motion %d begins outside the block' % i)
        frames, bones = struct.unpack_from('<HH', u, at); at += 4; out.append((frames, bones, at)); at += frames * (6 + 4 * bones)
        if at > len(u): raise ValueError('motion %d ends outside the block' % i)
    return out, at


UP = 1                                                                              # a figure stands on z = 0 with its head toward larger z
ORDERS = ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))


def check(disc, deep=True):
    bad = []; notes = []; n = figures = 0; shared = collections.Counter(); pictures = collections.Counter(); counts = collections.Counter(); unnamed = 0; models = 0
    for f in F.fields(disc):
        try: g = Figures(disc, f.number)
        except (struct.error, KeyError) as e: notes.append('field %d: %s' % (f.number, e)); continue
        if not g.entries: notes.append('field %d %s has no figures' % (f.number, f.name)); continue
        n += 1; figures += len(g.entries); unnamed += not g.named; bad += ['field %d %s: %s' % (f.number, f.name, p) for p in g.check()]
        for i, e in enumerate(g.entries):
            if e['shared'] is not None: shared[e['shared']] += 1
            if deep:
                try: u = g.unpacked(i)
                except struct.error: bad.append('field %d %s: "%s" at %Xh with %d bytes on the disc lies outside the file of %Xh' % (f.number, f.name, e['name'], e['place'], e['on_disc'], len(g.b))); continue
                if len(u) != e['bytes']: bad.append('field %d %s: "%s" unpacks to %d bytes, not %d' % (f.number, f.name, e['name'], len(u), e['bytes'])); continue
                if g.named:
                    body = Body(u, e['body']) if e['shared'] is None else None; bad += ['field %d %s "%s": %s' % (f.number, f.name, e['name'], p) for p in (body.problems if body else [])]
                    if body is None or body.motions_at is not None:
                        try:
                            ms, end = motions(u, body.motions_at if body else 0); counts['motions'] += len(ms); counts['frames'] += sum(m[0] for m in ms); counts['bodies'] += body is not None
                            if body: counts['corners'] += len(body.corners); counts['faces'] += len(body.faces); counts['bones'] += len(body.bones); counts['bodies with eyes that blink'] += body.eyes is not None; counts['looks of eyes'] += 1 + len(body.eyes['others']) if body.eyes else 0
                            if any(u[end:]) or len(u) - end >= 2048: bad.append('field %d %s "%s": %d bytes after its motions' % (f.number, f.name, e['name'], len(u) - end))
                            if body and any(m[1] != len(body.bones) for m in ms): bad.append('field %d %s "%s": a motion for another number of bones' % (f.number, f.name, e['name']))
                            for frames, bones, first in ms:                                               # the two top bits of a bone's fourth byte
                                size = 6 + 4 * bones
                                if any(x & 0xC0 for k in range(frames) for x in u[first + k * size + 9:first + (k + 1) * size:4]): counts['top bits'] += 1
                            if body and not body.problems and ms:                                         # which order of the three turns leaves the shortest seams, on the middle frame of the first three motions
                                total = collections.Counter()
                                for frames, bones, first in ms[:3]:
                                    position, turns = frame(u, first, bones, frames // 2)
                                    for order in ORDERS: total[order] += body.seams(body.pose(position, turns, order))
                                least = min(total.values()); best = [o for o in ORDERS if total[o] <= least + 1e-6]
                                counts['seams: x, y, z alone' if best == [(0, 1, 2)] else 'seams: no order differs' if len(best) == 6 else 'seams: x, y, z with others' if (0, 1, 2) in best else 'seams: another order'] += 1
                        except ValueError as x: bad.append('field %d %s "%s": %s' % (f.number, f.name, e['name'], x))
                if e['shared'] is None:
                    if g.named and not any(mark & 0x80 for _, mark in e['pictures']):                  # every face finds its picture, and its corners lie inside it
                        try:
                            pics = pictures_of(u, e['pictures']); body = Body(u, e['body'])
                            if any(f['picture'] >= len(pics) or any(x >= pics[f['picture']][0] or y >= pics[f['picture']][1] for x, y in f['uv']) for f in body.faces): bad.append('field %d %s "%s": a face reaches outside its picture' % (f.number, f.name, e['name']))
                            counts['pictures of 128 by 128'] += sum(p[:2] == (128, 128) for p in pics); counts['pictures of another size'] += sum(p[:2] != (128, 128) for p in pics)
                        except (ValueError, struct.error) as x: bad.append('field %d %s "%s": %s' % (f.number, f.name, e['name'], x))
                    for p, mark in e['pictures']:
                        pictures[mark] += 1
                        if not mark & 0x80 and (u[p:p + 4] != b'\x10\0\0\0' or u[p + 4] not in (8, 9)): bad.append('field %d %s: "%s" has no picture at %Xh' % (f.number, f.name, e['name'], p))
        if f.script:                                                                                 # command 02B names a model by its place in this list
            used = {F.decode(w)[1] for w in f.script.words if F.decode(w)[0] == 0x2B}; models += len(used)
            if used and max(used) >= len(g.entries): bad.append('field %d %s: a script names model %d of %d' % (f.number, f.name, max(used), len(g.entries)))
    if deep:                                                                                          # the shared bodies, and the cast's motions on them
        bodies = {}
        for k in range(76):
            m = Shared(disc, k); counts['dummies among the shared bodies' if m.dummy else 'shared bodies read'] += 1; bad += ['module/%d: %s' % (k, p) for p in m.problems]
            if not m.dummy and not m.problems:
                bodies[k] = m; counts['shared: rest frames'] += m.rest[0][0]; counts['shared: pictures'] += len(m.pictures); pics = pictures_of(m.b, m.pictures); counts['shared: bodies with eyes that blink'] += m.body.eyes is not None
                if m.body.eyes and not 1 <= m.body.eyes['picture from the last'] <= len(m.pictures): bad.append('module/%d: the eyes are in a picture that is not there' % k)
                if any(p[:2] != (128, 128) for p in pics) or any(x >= 128 or y >= 128 for f in m.body.faces for x, y in f['uv']): bad.append('module/%d: a picture of another size, or a face that reaches outside its picture' % k)
        seen = set()
        for f in F.fields(disc):
            try: g = Figures(disc, f.number)
            except (struct.error, KeyError): continue
            if not g.named: continue
            for i, e in enumerate(g.entries):
                if e['shared'] is None: continue
                if e['shared'] not in bodies: bad.append('field %d %s: "%s" wants the shared body %d, which is not there' % (f.number, f.name, e['name'], e['shared'])); continue
                body = bodies[e['shared']].body; u = g.unpacked(i); ms, _ = motions(u, 0); counts['cast: motions on their shared body'] += len(ms)
                if any(m[1] != len(body.bones) for m in ms): bad.append('field %d %s: "%s" has a motion for another number of bones than the shared body %d' % (f.number, f.name, e['name'], e['shared']))
                elif e['shared'] not in seen and ms:
                    seen.add(e['shared']); total = collections.Counter()
                    for frames, bones, first in ms[:3]:
                        position, turns = frame(u, first, bones, frames // 2)
                        for order in ORDERS: total[order] += body.seams(body.pose(position, turns, order))
                    least = min(total.values()); best = [o for o in ORDERS if total[o] <= least + 1e-6]
                    counts['cast seams: x, y, z alone' if best == [(0, 1, 2)] else 'cast seams: another order or none'] += 1
    return n, figures, shared, unnamed, models, bad, notes, pictures, counts


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--list', type=int)
    A.add_argument('--draw', type=int, metavar='FIELD', help='one figure in one frame, painted and seen from four sides, to a PNG'); A.add_argument('--figure', default=None, help='its name in the list, also of the cast (the first with a body of its own when left out)')
    A.add_argument('--edges', action='store_true', help='only the edges of the faces, from three sides'); A.add_argument('--turn', type=int, default=0, help='steps about z for the first of the four views (4,096 to a turn)'); A.add_argument('--motion', type=int, default=0); A.add_argument('--frame', type=int, default=0); A.add_argument('--out', help='where the PNG goes (outside the repository, or in local/)')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.check:
        n, figures, shared, unnamed, models, bad, notes, pictures, counts = check(d); print('\n'.join(bad[:30] + ['note: ' + x for x in notes[:12]]))
        print('%s: %d fields with figures, %d figures (%d of the cast, %d shared bodies); %d lists without names; the scripts name %d models, all in the lists; %d pictures (by mark: %s); %d notes' % ('BAD' if bad else 'ok', n, figures, sum(shared.values()), len(shared), unnamed, models, sum(pictures.values()), dict(pictures), len(notes))); print('   %s' % dict(counts)); return 1 if bad else 0
    if a.list is not None:
        g = Figures(d, a.list)
        for i, e in enumerate(g.entries): print('%2d %-4s at %6Xh, %6d bytes (%d on the disc)%s' % (i, e['name'], e['place'], e['bytes'], e['on_disc'], ', the shared body %d' % e['shared'] if e['shared'] is not None else ', pictures at %s, body at %Xh' % (', '.join('%Xh' % p for p, _ in e['pictures']), e['body'])))
    if a.draw is not None:
        import ff8_background as B
        if not a.out or os.path.abspath(a.out).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.out) + os.sep: sys.exit('pictures of the game do not go into the repository: choose --out outside it, or in local/')
        g = Figures(d, a.draw); own = [i for i, e in enumerate(g.entries) if (e['shared'] is None or a.figure) and (a.figure is None or e['name'] == a.figure)]
        if not own: sys.exit('no figure of that name in this field')
        e = g.entries[own[0]]; u = g.unpacked(own[0]); body = Body(u, e['body']) if e['shared'] is None else Shared(d, e['shared']).body; ms, _ = motions(u, body.motions_at if e['shared'] is None else 0)
        frames, bones, first = ms[a.motion]; position, turns = frame(u, first, bones, a.frame % frames)
        where = body.pose(position, turns)
        if a.edges: w, h, img = wire(where, body.faces)
        else:
            pics = pictures_of(u, e['pictures']) if e['shared'] is None else pictures_of(Shared(d, e['shared']).b, Shared(d, e['shared']).pictures); views = [paint(body, where, pics, t) for t in (a.turn, a.turn + 1024, a.turn + 2048, a.turn + 3072)]
            w = sum(v[0] for v in views); h = views[0][1]; img = b''.join(v[2][4 * y * v[0]:4 * (y + 1) * v[0]] for y in range(h) for v in views)
        B.png(a.out, w, h, img); print('%s: %d bones, %d corners, %d faces; motion %d of %d, frame %d of %d, stands at %s' % (g.entries[own[0]]['name'], len(body.bones), len(body.corners), len(body.faces), a.motion, len(ms), a.frame % frames, frames, position))


if __name__ == '__main__':
    sys.exit(main())
