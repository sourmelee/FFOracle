#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the world map (the list `world/`): its land, and what its own file says happens on it.

  python3 -B tools/ff8_world.py DISC --check                 every part that is read, to its end; the land, the stand-ins and the pictures for each state of the world
  python3 -B tools/ff8_world.py DISC --files                 what the twelve files of the list are, as far as known
  python3 -B tools/ff8_world.py DISC --above OUT.png [--state 1] [--dots 8] [--at 18 7 --size 2 2] [--plain]     the land from above with its pictures, in a state of the world (1: a new game)
  python3 -B tools/ff8_world.py DISC --meet                  the regions of the map and what one meets in each on each kind of ground
  python3 -B tools/ff8_world.py DISC --ways                  where one leaves the world for a field, by the progress of the story
  python3 -B tools/ff8_world.py DISC --scripts 36            the scripts of a part (7 ways, 9 things, 11, 36 events), in words
  python3 -B tools/ff8_world.py DISC --texts 13 | --draws | --things

`world/0` is the land: 835 segments of 9000h bytes, the 768 of the map row by row and 67 further ones that stand in for segments of the map by seven switches (`Land.swap`). `world/1` holds
the same segments, the map column by column. A segment: a number, sixteen places, sixteen blocks (four by four). A block: four counts in bytes (polygons, corners, second numbers, zero),
polygons of 16 bytes, corners of 8 bytes (x, height, z; the fourth number is zero), second numbers of 8 bytes (by their look the directions the faces look in), and four bytes more that
are not read. A polygon: three corners, three second numbers, three places in its picture (two bytes each), and four bytes: the first names the picture and its colours (see
`Pictures.texel`), the second is the kind of ground, the third holds marks (8 a doorway, 20h a road or rail, 40h water), the fourth is open. `world/4` is read by `Own`.
Pictures of the game do not go into the repository. Evidence: docs/games/ff8-psx-world.md.
"""
import argparse
import collections
import colorsys
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X

SEGMENT, SEGMENTS, ACROSS, DOWN, BLOCK = 0x9000, 835, 32, 24, 2048
FILES = {0: 'the land: 835 segments', 1: 'the same 835 segments, those of the map column by column (the program reads from this file when the segments it needs lie in a column)', 2: 'TEXL.OBJ: twenty pictures in the console\'s TIM form, 256 by 256 with sixteen lists of 256 colours (the land seen from near)', 3: 'RAIL.OBJ: not read yet', 4: 'WMSET.OBJ: 48 parts: what one meets where, the ways into fields, scripts, texts, draw points, things and the pictures of the land (`Own`, `Pictures`)',
         5: 'packed; not read yet', 6: 'sound in the AKAO form', 7: 'sound in the AKAO form', 8: 'sound in the AKAO form', 9: 'sound in the AKAO form', 10: 'sound in the AKAO form', 11: 'sound in the AKAO form'}


class Land:
    """One of the two land files. `problems` lists what does not fit."""
    def __init__(self, disc, which=0):
        self.disc = disc; self.which = which; self.b = disc.read('world/%d' % which); self.problems = []; self.kinds = collections.Counter()               # kinds of ground -> polygons, filled by `check`
        if len(self.b) != SEGMENT * SEGMENTS: self.problems.append('%d bytes, not %d segments' % (len(self.b), SEGMENTS))

    def segment(self, i):
        """(its number, the sixteen places of its blocks)"""
        h = struct.unpack_from('<17I', self.b, i * SEGMENT); return h[0], h[1:]

    def block(self, i, k):
        """Block k of segment i: (polygons, corners, second numbers, the four bytes behind them). A polygon: (three corners, three second numbers, three (across, down) in a picture, four bytes)."""
        s = i * SEGMENT; o = s + self.segment(i)[1][k]; b = self.b; n, nc, ns, zero = b[o:o + 4]; p = o + 4
        polygons = [(tuple(b[p + 16 * j:p + 16 * j + 3]), tuple(b[p + 16 * j + 3:p + 16 * j + 6]), tuple((b[p + 16 * j + 6 + 2 * t], b[p + 16 * j + 7 + 2 * t]) for t in range(3)), bytes(b[p + 16 * j + 12:p + 16 * j + 16])) for j in range(n)]
        p += 16 * n; corners = [struct.unpack_from('<4h', b, p + 8 * j) for j in range(nc)]; p += 8 * nc; seconds = [struct.unpack_from('<4h', b, p + 8 * j) for j in range(ns)]; p += 8 * ns
        return polygons, corners, seconds, bytes(b[p:p + 4]), p + 4 - s, zero

    def check(self):
        c = collections.Counter(); bad = list(self.problems)
        for i in range(SEGMENTS if not bad else 0):
            number, places = self.segment(i); c['segments'] += 1; c['segments numbered FFh'] += number == 255
            if list(places) != sorted(places) or places[0] != 0x44: bad.append('segment %d: its places do not rise from 44h' % i); continue
            for k in range(16):
                polygons, corners, seconds, more, end, zero = self.block(i, k); c['blocks'] += 1; c['polygons'] += len(polygons); c['corners'] += len(corners); c['second numbers'] += len(seconds)
                if zero or any(x[3] for x in corners): bad.append('segment %d block %d: a fourth number is set' % (i, k))
                if any(max(p[0]) >= len(corners) or max(p[1]) >= len(seconds) for p in polygons): bad.append('segment %d block %d: a polygon names what is not there' % (i, k))
                if end != (places[k + 1] if k < 15 else end): bad.append('segment %d block %d ends at %Xh, the next begins at %Xh' % (i, k, end, places[k + 1]))
                if k == 15 and any(self.b[i * SEGMENT + end:(i + 1) * SEGMENT]): bad.append('segment %d: bytes after its last block' % i)
                c['blocks whose four bytes more are zero'] += not any(more)
                for p in polygons: self.kinds[p[3][1]] += 1
        return c, bad

    def middles(self, i, mark=None):
        """The middle of each polygon of segment i (a place in the file), in blocks across and down within the segment (0 to 4): [(across, down, block, polygon)]; with `mark`, only
        the polygons whose third byte has that mark (8: doorways)."""
        out = []
        for k in range(16):
            polygons, corners, _s, _m, _e, _z = self.block(i, k)
            for n, (cs, _n, _uv, more) in enumerate(polygons):
                if mark is None or more[2] & mark: out.append((k % 4 + sum(corners[c][0] for c in cs) / 3 / BLOCK, k // 4 - sum(corners[c][2] for c in cs) / 3 / BLOCK, k, n))
        return out

    def swap(self, switches):
        """{segment of the map: the further segment that stands for it} for a word of seven switches, by the two lists of the world map's program (routine 800A568C)."""
        spans, further = swaps(self.disc); out = {}
        for bit, (lo, hi) in enumerate(spans):
            if switches >> bit & 1: out.update({seg: (a, b)[self.which] for seg, a, b in further if lo % ACROSS <= seg % ACROSS <= hi % ACROSS and lo // ACROSS <= seg // ACROSS <= hi // ACROSS})
        return out

    def above(self, dots=8, pictures=None, first=(0, 0), size=(ACROSS, DOWN), switches=0):
        """Segments of the map from above: (width, height, RGBA). `first`: the left upper segment (across, down), `size`: how many across and down. With `pictures` (a `Pictures`) every dot
        takes its colour from the polygon's picture; without, a colour for each kind of ground, lighter where the land is higher. `switches`: which further segments stand in (see `swap`);
        this is for the first land file, whose segments lie row by row."""
        w, h = size[0] * 4 * dots, size[1] * 4 * dots; img = bytearray(4 * w * h); scale = dots / BLOCK; other = self.swap(switches)
        for i in range(ACROSS * DOWN):
            if not (first[0] <= i % ACROSS < first[0] + size[0] and first[1] <= i // ACROSS < first[1] + size[1]): continue
            for k in range(16):
                polygons, corners, _s, _m, _e, _z = self.block(other.get(i, i), k); bx = ((i % ACROSS - first[0]) * 4 + k % 4) * dots; by = ((i // ACROSS - first[1]) * 4 + k // 4) * dots
                for cs, _n, uv, more in polygons:
                    (x0, y0, z0, _), (x1, y1, z1, _), (x2, y2, z2, _) = (corners[c] for c in cs); kind = more[1]; high = min(1.0, max(0.0, -(y0 + y1 + y2) / 3 / 1800))
                    r, g, bl = (30, 60, 140) if kind >= 31 else colorsys.hsv_to_rgb((kind * 0.137) % 1, 0.45, 0.45 + 0.5 * high); r, g, bl = (r, g, bl) if kind >= 31 else (int(255 * r), int(255 * g), int(255 * bl))
                    ax, ay, cx, cy, ex, ey = bx + x0 * scale, by - z0 * scale, bx + x1 * scale, by - z1 * scale, bx + x2 * scale, by - z2 * scale; area = (cx - ax) * (ey - ay) - (ex - ax) * (cy - ay)
                    for y in range(max(0, int(min(ay, cy, ey))), min(h - 1, int(max(ay, cy, ey))) + 1):
                        for x in range(max(0, int(min(ax, cx, ex))), min(w - 1, int(max(ax, cx, ex))) + 1):
                            u = v = 1 / 3
                            if area:
                                px, py = x + 0.5, y + 0.5; u = ((px - ax) * (ey - ay) - (ex - ax) * (py - ay)) / area; v = ((cx - ax) * (py - ay) - (px - ax) * (cy - ay)) / area
                                if u < -0.02 or v < -0.02 or u + v > 1.02: continue
                            if pictures:
                                t = 1 - u - v; c = pictures.texel(more, int(t * uv[0][0] + u * uv[1][0] + v * uv[2][0]), int(t * uv[0][1] + u * uv[1][1] + v * uv[2][1]))
                                if not c: continue
                                r, g, bl = (c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31
                            img[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((r, g, bl, 255))
        return w, h, bytes(img)


class Pictures:
    """The pictures of the land as the program lays them into the console's picture memory (1,024 by 512 dots of 16 bits), from `world/4`: every picture there in the console's TIM form
    with 16 colours says where it and its colours go. `texel` gives the colour of a polygon at a place in its picture by the rule of the program's drawing routine (800ACDC4 of `root/26`)."""
    def __init__(self, disc, switches=0):
        self.b = b = disc.read('world/4'); self.v = [0] * (1024 * 512); self.put = []; n = struct.unpack_from('<I', b)[0] // 4; self.parts = struct.unpack_from('<%dI' % n, b); self.problems = []
        for part in (37, 38) + ((39,) if switches & 1 else ()):                    # the routine 8009CCE8 lays parts 37 and 38; 80099B48 lays part 39 over them when the first switch is on
            base = self.parts[part]; k = 0
            while struct.unpack_from('<I', b, base + 4 * k)[0]:
                p = base + struct.unpack_from('<I', b, base + 4 * k)[0]; k += 1; kind = struct.unpack_from('<2I', b, p)
                if kind[0] != 0x10 or not kind[1] & 8: self.problems.append('part %d: picture %d is not in the form with colours' % (part, k - 1)); continue
                size, cx, cy, cw, ch = struct.unpack_from('<I4H', b, p + 8); q = p + 8 + (size & ~3); x, y, w, h = struct.unpack_from('<4H', b, q + 4)
                if size != 12 + 2 * cw * ch or cx + cw > 1024 or cy + ch > 512 or x + w > 1024 or y + h > 512: self.problems.append('part %d: picture %d does not fit the picture memory' % (part, k - 1)); continue
                self._lay(x, y, w, h, q + 12); self._lay(cx, cy, cw, ch, p + 20); self.put.append((p, (cx, cy, cw, ch), (x, y, w, h)))
        a = self.parts[6]; self.roads = [struct.unpack_from('<2H', b, a + 4 * i) for i in range((self.parts[7] - a) // 4)]          # (picture page, colours) for the polygons marked 20h

    def _lay(self, x, y, w, h, at):
        words = struct.unpack_from('<%dH' % (w * h), self.b, at)
        for j in range(h): self.v[(y + j) * 1024 + x:(y + j) * 1024 + x + w] = words[j * w:(j + 1) * w]

    def texel(self, more, u, v):
        """The colour (15 bits, 0 see-through) of a polygon whose last four bytes are `more`, at u, v of its picture. The first byte says it all for plain land: its two top bits the
        page (64 dots apart at 256 down, 16 colours a dot), the next two a quarter of the page (128 across, 128 down), and the colours stand in row 224 plus its top four bits at 16
        times its low four bits; u and v are halved. A polygon marked 40h in the third byte is water: page at 768, 256 and colours in row 255. One marked 20h takes page and colours
        from a list of pairs in part 6 of `world/4` (roads and rails)."""
        first, _kind, marks, _last = more
        if marks & 0x20:
            if first >= len(self.roads): return 0
            page, colours = self.roads[first]; tx, ty, cx, cy = (page & 15) * 64, (page >> 4 & 1) * 256, (colours & 63) * 16, colours >> 6
        elif marks & 0x40: tx, ty, cx, cy = 768, 256, (first & 63) * 16, 255
        else: tx, ty, cx, cy = (first >> 6) * 64, 256, (first & 15) * 16, 224 + (first >> 4); u = (u >> 1) + (128 if first & 0x10 else 0); v = (v >> 1) + (128 if first & 0x20 else 0)
        return self.v[cy * 1024 + cx + (self.v[(ty + (v & 255)) * 1024 + tx + ((u & 255) >> 2)] >> 4 * (u & 3) & 15)]


SWAPS_AT, STATES = 0x800C59A0 - 0x80098000, {0: 0x11D, 1: 0x10D, 2: 0x101, 3: 0x100, 4: 0x180}       # the word of switches for each state of the world (routine 800BD540); 40h more when bit 8 of the kept byte 264 is set


def swaps(disc):
    """(seven spans of segments, one for each switch; 67 times (segment of the map, the place of its stand-in in the first land file, in the second)), from the world map's program."""
    b = disc.unpacked('root/26'); return [struct.unpack_from('<2h', b, SWAPS_AT + 4 * i) for i in range(7)], [struct.unpack_from('<3h', b, SWAPS_AT + 28 + 6 * i) for i in range(SEGMENTS - ACROSS * DOWN)]


# ---- the world map's own file, `world/4`

WORDS = {0xFF01: 'conditions', 0xFF02: 'progress at least', 0xFF03: 'progress below', 0xFF04: 'then', 0xFF05: 'end', 0xFF06: 'segment', 0xFF07: 'block', 0xFF08: 'leave by way', 0xFF09: 'going',
         0xFF0A: 'if', 0xFF0B: 'do', 0xFF0C: 'or if', 0xFF0D: 'or else', 0xFF0E: 'go on at', 0xFF0F: 'across below', 0xFF10: 'down below', 0xFF11: 'across above', 0xFF12: 'down above',
         0xFF13: 'thing', 0xFF14: 'thing', 0xFF15: 'number of the place', 0xFF16: 'end of the script', 0xFF17: 'near a thing of kind', 0xFF18: 'state of going, first of vehicle', 0xFF19: 'state of going, second of vehicle',
         0xFF1A: 'touching kind', 0xFF1B: 'touching kind, not a kept thing', 0xFF1C: 'facing kind', 0xFF1D: 'facing kind, not a kept thing', 0xFF1E: 'never', 0xFF1F: 'text', 0xFF20: 'key pressed',
         0xFF21: 'came from a doorway', 0xFF22: 'polygon', 0xFF23: 'question', 0xFF24: 'close window', 0xFF25: 'state of going', 0xFF26: 'set the state of going', 0xFF27: 'kept bit', 0xFF28: 'set kept bit',
         0xFF29: 'window answered', 0xFF2A: 'answer', 0xFF2B: 'battle', 0xFF2C: 'window busy', 0xFF2D: 'counter is', 0xFF2E: 'set counter', 0xFF2F: 'chance of 65,536', 0xFF30: 'counter below',
         0xFF31: 'counter above', 0xFF32: 'on a doorway', 0xFF33: 'kind of ground', 0xFF34: 'word at 80082C08', 0xFF35: 'byte at 80082C0F is 4', 0xFF36: 'hold the keys', 0xFF37: 'routine 80021034 of the main program',
         0xFF38: 'moving', 0xFF39: 'long at 80078068'}
CONDITIONS = {0xFF02, 0xFF03, 0xFF06, 0xFF07, 0xFF09, 0xFF0F, 0xFF10, 0xFF11, 0xFF12, 0xFF17, 0xFF18, 0xFF19, 0xFF1A, 0xFF1B, 0xFF1C, 0xFF1D, 0xFF1E, 0xFF20, 0xFF21, 0xFF22, 0xFF25, 0xFF27, 0xFF29, 0xFF2A,
              0xFF2C, 0xFF2D, 0xFF2F, 0xFF30, 0xFF31, 0xFF32, 0xFF33, 0xFF34, 0xFF35, 0xFF38, 0xFF39}           # the words the routine 800AF28C weighs; any other word passes as a condition
GOING = {0x80: 'on foot', 0x81: 'going 0 or 1', 0x82: 'going 8 or 9', 0x83: 'going 16 to 22', 0x84: 'going 32 to 40 or 132', 0x85: 'going 34 to 40'}
SCRIPTS = {7: 'ways into fields', 9: 'things that stand on the world', 11: 'a number for four doorways', 36: 'events'}
CHANCES_AT, DRAW_LISTS_AT, DRAWS_AT, WAY, WAYS = 0x800C4FC8 - 0x80098000, 0x800C5D70 - 0x80098000, 0x8005644B - 0x80010000, 24, 72


def segment_of(x, z):
    """The segment (0 to 767) of a place of the world, as the routine 800A5E40 works it out: the middle of the map is 0, 0."""
    return ((x + 0x60000) % 0x40000 >> 13) + 32 * ((z + 0x48000) % 0x30000 >> 13)


class Own:
    """`world/4` (`WMSET.OBJ`): 48 parts behind a list of their places. `problems` lists what does not fit."""
    def __init__(self, disc):
        self.disc = disc; self.b = b = disc.read('world/4'); n = struct.unpack_from('<I', b)[0] // 4; self.places = list(struct.unpack_from('<%dI' % n, b)); self.problems = []; self._scripts = {}
        if self.places[-1] != 0 or self.places[:-1] != sorted(self.places[:-1]) or self.places[-2] > len(b): self.problems.append('the list of places does not rise to a last zero')
        self.places[-1] = len(b)

    def part(self, k): return self.b[self.places[k]:self.places[k + 1]]

    def plain(self, k, size):
        """A part that is `size` bytes and four more; the four are told when they are not zero."""
        p = self.part(k)
        if len(p) != size + 4: self.problems.append('part %d is %d bytes, not %d and four' % (k, len(p), size))
        elif any(p[size:]): self.problems.append('part %d: the four bytes behind it are %s' % (k, p[size:].hex()))
        return p[:size]

    def regions(self):
        """The region of each of the 768 segments of the map (255: none)."""
        return self.plain(1, 768)

    def grounds(self):
        """[(region, kind of ground, list of battles)]: part 0, a length and records of four bytes."""
        p = self.part(0); size = struct.unpack_from('<I', p)[0]
        if size + 4 != len(p) or size % 4 or any(p[size:]): self.problems.append('part 0: its length says %d of %d bytes' % (size, len(p)))
        return [struct.unpack_from('<BBh', p, 4 + 4 * i) for i in range(size // 4 - 1)]

    def lists(self):
        """[(chance, eight battles)] for the 84 lists (parts 2 and 3)."""
        chance = self.plain(2, 84); battles = self.plain(3, 84 * 16); return [(chance[i], struct.unpack_from('<8H', battles, 16 * i)) for i in range(84)]

    def late(self):
        """Four lists that the routine takes in state 4 of the world (the low five bits of the kept byte 266): the chances (part 4) for lists 81 and up, the battles (part 5) for lists 80 and up."""
        chance = self.plain(4, 4); battles = self.plain(5, 64); return [(chance[i], struct.unpack_from('<8H', battles, 16 * i)) for i in range(4)]

    def chances(self):
        """The chance of each of a list's eight battles, of 256 (eight bytes of the world map's program)."""
        return tuple(self.disc.unpacked('root/26')[CHANCES_AT:CHANCES_AT + 8])

    def table(self, k):
        """The pieces of a part that begins with a list of places ending in zero."""
        p = self.part(k); at = []
        while 4 * len(at) + 4 <= len(p) and struct.unpack_from('<I', p, 4 * len(at))[0]: at.append(struct.unpack_from('<I', p, 4 * len(at))[0])
        if not at or at != sorted(at) or at[0] != 4 * len(at) + 4 or at[-1] > len(p): self.problems.append('part %d: its list of places does not fit' % k); return []
        return [p[a:e] for a, e in zip(at, at[1:] + [len(p)])]

    def texts(self, k=13):
        """The texts of part 13 (what the world map says) or 31 (the names of the ways into fields), in the game's letters."""
        out = []
        for t in self.table(k):
            if 0 not in t: self.problems.append('part %d: a text without an end' % k)
            out.append(t.split(b'\0')[0])
        return out

    def scripts(self, k):
        """The scripts of part 7, 9, 11 or 36: [{'conditions': [(word, number)], 'branches': [([conditions], [commands])], 'at': place}]. A script: FF01, conditions that must all hold, FF04, then
        either commands or branches (FF0A conditions FF0B commands FF05, FF0C the same, FF0D commands FF05), then runs of commands that only FF0E reaches ('runs': {place: commands}), and
        FF16 (part 9 has no FF16)."""
        if k in self._scripts: return self._scripts[k]
        p = self.part(k); at = []; out = self._scripts[k] = []; covered = []
        while struct.unpack_from('<I', p, 4 * len(at))[0]: at.append(struct.unpack_from('<I', p, 4 * len(at))[0])
        if any(p[-4:]) or min(at) != 4 * len(at) + 4: self.problems.append('part %d: its list of places or its last four bytes do not fit' % k)
        for a in at:
            w = []; j = a
            while j + 4 <= len(p) - 4:
                w.append(struct.unpack_from('<2H', p, j)); j += 4
                if w[-1][0] == (0xFF05 if k == 9 else 0xFF16): break
            covered.append((a, j)); s = {'at': a, 'conditions': [], 'branches': [], 'runs': {}}; i = 1; bad = not w or w[0] != (0xFF01, 0)
            while not bad and i < len(w) and w[i][0] != 0xFF04: s['conditions'].append(w[i]); i += 1
            i += 1
            def run(i, stops):
                got = []
                while i < len(w) and w[i][0] not in stops: got.append(w[i]); i += 1
                return got, i
            first = True
            while not bad and i < len(w) and w[i][0] != 0xFF16:
                if w[i][0] in ((0xFF0A,) if first else (0xFF0C, 0xFF0D)) and not s['runs']:
                    conditions = []; other = w[i][0] == 0xFF0D; i += 1
                    if not other:
                        conditions, i = run(i, (0xFF0B, 0xFF05, 0xFF16)); bad = bad or i >= len(w) or w[i][0] != 0xFF0B; i += 1
                    commands, i = run(i, (0xFF05, 0xFF16)); s['branches'].append((conditions, commands)); bad = bad or i >= len(w) or w[i][0] != 0xFF05; i += 1; first = False
                else:
                    place = a + 4 * i; commands, i = run(i, (0xFF05, 0xFF16, 0xFF0A, 0xFF0C, 0xFF0D)); i += i < len(w) and w[i][0] == 0xFF05
                    if first and not s['branches']: s['branches'].append(([], commands))
                    else: s['runs'][place] = commands
                    first = False; bad = bad or not commands
            if k != 9:
                bad = bad or i >= len(w) or w[i] != (0xFF16, 0); i += 1
            if bad or i != len(w): self.problems.append('part %d: the script at %d does not follow the form' % (k, a))
            for word, n in self.words(s):
                if word not in WORDS or word in (0xFF01, 0xFF04, 0xFF05, 0xFF0A, 0xFF0B, 0xFF0C, 0xFF0D, 0xFF16): self.problems.append('part %d: the script at %d holds the word %04Xh' % (k, a, word))
                if word == 0xFF0E and n not in s['runs']: self.problems.append('part %d: the script at %d goes on at %d, which is no run of commands of its own' % (k, a, n))
            out.append(s)
        covered.sort()
        if covered[0][0] != 4 * len(at) + 4 or covered[-1][1] != len(p) - 4 or any(x[1] != y[0] for x, y in zip(covered, covered[1:])): self.problems.append('part %d: its scripts do not fill it one after another' % k)
        return out

    @staticmethod
    def words(s): return s['conditions'] + [x for c, d in s['branches'] for x in c + d] + [x for d in s['runs'].values() for x in d]

    def ways(self):
        """[{'segment', 'progress': (from, below), 'going', 'where': [(word, number)], 'way'}] from part 7: where one leaves the world for a field on a polygon marked 8, by the story's progress,
        how one goes and the place within the segment (0 to 8191 across and down). `way` is a record of `root/3`."""
        out = []
        for s in self.scripts(7):
            head = dict(s['conditions']); other = [x for x in s['conditions'] if x[0] not in (0xFF06, 0xFF02, 0xFF03)]
            for conditions, commands in s['branches']:
                c = dict(conditions); lo = max([n for w, n in s['conditions'] + conditions if w == 0xFF02] or [0]); hi = min([n for w, n in s['conditions'] + conditions if w == 0xFF03] or [0x10000])
                for word, n in commands:
                    if word != 0xFF08: self.problems.append('part 7: a command that is not a way'); continue
                    out.append({'segment': head.get(0xFF06), 'progress': (lo, hi), 'going': c.get(0xFF09, head.get(0xFF09)), 'where': other + [x for x in conditions if x[0] not in (0xFF02, 0xFF03, 0xFF09)], 'way': n})
        return out

    def fields(self):
        """`root/3`, loaded by the main program at 80097940: for each of the 72 ways (place across, place down, triangle, the field's number, the way one faces)."""
        b = self.disc.read('root/3')
        if len(b) != WAY * WAYS: self.problems.append('root/3 is %d bytes' % len(b)); return []
        out = []
        for i in range(WAYS):
            x, y, triangle, field, facing = struct.unpack_from('<3hHB', b, WAY * i)
            if b[WAY * i + 9:WAY * i + 12] != bytes([facing] * 3) or any(b[WAY * i + 12:WAY * i + WAY]): self.problems.append('root/3: way %d has more than a place, a field and four equal bytes' % i)
            out.append((x, y, triangle, field, facing))
        return out

    def things(self):
        """([{'progress': (from, below), 'things': [(kind, place or None)]}], the 64 places): parts 9 and 10. A place: across, height, down (the world's down is its negative), a turn and a number."""
        p = self.plain(10, 1024); places = [struct.unpack_from('<3i2h', p, 16 * i) for i in range(64)]; out = []
        for s in self.scripts(9):
            c = s['conditions']; commands = s['branches'][0][1] if s['branches'] else []
            if [w for w, n in c] != [0xFF02, 0xFF03] or len(s['branches']) != 1 or s['branches'][0][0] or any(w not in (0xFF13, 0xFF14) for w, n in commands): self.problems.append('part 9: the script at %d is not a span of progress and things' % s['at']); continue
            out.append({'progress': (c[0][1], c[1][1]), 'things': [(n & 255, None if n >> 15 else n >> 8) for w, n in commands]})
        return out, places

    def draws(self):
        """The draw points of the world, part 34: five lists of (block, polygon in the block, a fourth byte). Draw point number 128 and up is the place in all five together. Which lists count
        is taken from four bytes of the program for the state of the world: list 0 always."""
        p = self.part(34); h = struct.unpack_from('<11I', p); out = []
        if h[10] != 44 or h[0] != 44 or any(h[2 * i + 1] != h[2 * i + 2] for i in range(4)) or h[9] + 4 != len(p) or any(p[h[9]:]) or any((h[2 * i + 1] - h[2 * i]) % 4 for i in range(5)):
            self.problems.append('part 34: its five spans do not follow each other to its end'); return []
        for i in range(5): out.append([struct.unpack_from('<HBB', p, a) for a in range(h[2 * i], h[2 * i + 1], 4)])
        return out

    def draw_lists(self, state):
        """Which of the five lists of draw points count in a state of the world: up to four bytes of the program at 800C5D70 for each state, ended by FFh (routine 800BCF84)."""
        b = self.disc.unpacked('root/26')[DRAW_LISTS_AT + 4 * state:DRAW_LISTS_AT + 4 * state + 4]; return list(b[:b.index(255)] if 255 in b else b)

    def magic(self):
        """For each of the 256 draw points of the game (128 and up are the world's): (spell, refills, rich), a byte of the main program at 8005644B (read by its routine 80038424)."""
        t = self.disc.program()[DRAWS_AT:DRAWS_AT + 256]; return [(v & 63, bool(v & 64), bool(v & 128)) for v in t]


def check_own(disc):
    """(counts, what does not fit) for the parts of `world/4` that are read."""
    import ff8_battles, ff8_field
    o = Own(disc); c = collections.Counter(); c['parts'] = len(o.places) - 1; land = Land(disc, 0)
    regions = o.regions(); grounds = o.grounds(); lists = o.lists(); late = o.late(); chances = o.chances(); battles = ff8_battles.battles(disc)
    c['segments with a region'] = sum(r != 255 for r in regions); c['regions'] = len(set(regions) - {255}); c['records of region and ground'] = len(grounds); c['lists of battles'] = len(lists)
    if sum(chances) != 256: o.problems.append('the eight chances of the program add up to %d' % sum(chances))
    for region, kind, n in grounds:
        if not 0 <= n < len(lists): o.problems.append('a record names list %d' % n)
        c['records for a region no segment has'] += region not in regions; c['records for ground 27 or 28, where the routine never rolls'] += kind in (27, 28)
    if len(set((r, k) for r, k, n in grounds)) != len(grounds): o.problems.append('a region and ground stand twice')
    for chance, bs in lists + late:
        for x in bs:
            if x >= len(battles) or not battles[x].monsters(): o.problems.append('battle %d of a list is empty or not there' % x)
    c['lists never named'] = len(set(range(len(lists))) - {n for r, k, n in grounds}); c['battles named by the lists'] = len({x for ch, bs in lists + late for x in bs})
    numbers = ff8_field.numbers(disc); ways = o.ways(); stand = land.swap(0x7F); fields = o.fields(); names = o.texts(31)
    for k in SCRIPTS: c['scripts of part %d' % k] = len(o.scripts(k))
    c['ways out of the world in part 7'] = len(ways); c['records of root/3'] = len(fields); c['names of ways'] = sum(bool(t) for t in names)
    if len(names) != WAYS - 1: o.problems.append('part 31 has %d names' % len(names))
    for w in ways:
        if w['segment'] is None or not 0 <= w['segment'] < ACROSS * DOWN: o.problems.append('a way names no segment'); continue
        if w['way'] >= len(fields): o.problems.append('way %d is not in root/3' % w['way']); continue
        c['ways whose field is on this disc'] += fields[w['way']][3] in numbers
        marked = sum(1 for i in (w['segment'], stand.get(w['segment'], w['segment'])) for k in range(16) for p in land.block(i, k)[0] if p[3][2] & 8); c['ways whose segment or its stand-in has a doorway polygon'] += bool(marked)
    c['ways named by part 7'] = len({w['way'] for w in ways}); c['doorway polygons'] = sum(1 for i in range(ACROSS * DOWN) for k in range(16) for p in land.block(i, k)[0] if p[3][2] & 8)
    spans, places = o.things(); c['spans of progress with things'] = len(spans); c['things'] = sum(len(s['things']) for s in spans); c['places of things in use'] = len({p for s in spans for k, p in s['things'] if p})
    if any(a[1] != b[0] for a, b in zip([s['progress'] for s in spans], [s['progress'] for s in spans][1:]) if b[0] < 11000): o.problems.append('part 9: the spans below 11,000 do not follow each other')
    draws = o.draws(); magic = o.magic(); c['draw points'] = sum(len(x) for x in draws); c['draw points always there'] = len(draws[0]) if draws else 0; n = 0
    for group in draws:
        for block, polygon, fourth in group:
            across, down = block % 128, block // 128; i = (down >> 2) * 32 + (across >> 2); k = (down & 3) * 4 + (across & 3)
            if down >= 96 or polygon >= len(land.block(i, k)[0]): o.problems.append('draw point %d names polygon %d of block %d, which is not there' % (128 + n, polygon, block))
            if fourth: c['draw points whose fourth byte is set'] += 1
            if not 1 <= magic[128 + n][0] <= 56: o.problems.append('draw point %d has no spell' % (128 + n))
            n += 1
    for state in STATES:
        if not o.draw_lists(state) or o.draw_lists(state)[0] != 0 or max(o.draw_lists(state)) > 4: o.problems.append('the lists of draw points of state %d are %s' % (state, o.draw_lists(state)))
    c['draw points that count as a new game'] = sum(len(draws[g]) for g in o.draw_lists(1)) if draws else 0
    texts = o.texts(13); c['texts'] = len(texts)
    for s in o.scripts(36):
        for word, n in o.words(s):
            if word in (0xFF1F, 0xFF23) and n >> 8 >= len(texts): o.problems.append('part 36: text %d is not there' % (n >> 8))
            if word == 0xFF08 and n >= len(fields): o.problems.append('part 36: way %d is not in root/3' % n)
            if word == 0xFF2B and (n >= len(battles) or not battles[n].monsters()): o.problems.append('part 36: battle %d is empty or not there' % n)
            c['part 36: ' + WORDS[word]] += word in (0xFF08, 0xFF2B, 0xFF1F, 0xFF23)
    return +c, o.problems


def check(disc):
    """(counts of both land files, what does not fit, kinds of ground of the first file with their numbers of polygons)"""
    out = collections.Counter(); bad = []; kinds = None
    for which in (0, 1):
        land = Land(disc, which); c, b = land.check(); bad += ['world/%d: %s' % (which, x) for x in b]
        for k, v in c.items(): out['%s of file %d' % (k, which)] = v
        if which == 0: kinds = dict(land.kinds)
    pictures = Pictures(disc); land = Land(disc, 0); out['pictures laid into the picture memory'] = len(pictures.put); out['pairs for roads'] = len(pictures.roads)
    for i in range(SEGMENTS):
        for k in range(16):
            for _c, _n, uv, more in land.block(i, k)[0]:
                kind = 'roads' if more[2] & 0x20 else 'water' if more[2] & 0x40 else 'plain land'; out['polygons: ' + kind] += 1
                if kind == 'roads' and more[0] >= len(pictures.roads): out['road polygons beyond the list'] += 1
    a, b = Land(disc, 0).b, Land(disc, 1).b; seg = lambda x, i: x[i * SEGMENT:(i + 1) * SEGMENT]; spans, further = swaps(disc)
    out['segments of the map that the second file holds column by column'] = sum(seg(b, c * DOWN + r) == seg(a, r * ACROSS + c) for r in range(DOWN) for c in range(ACROSS))
    out['further segments that the second file holds at the place the program names'] = sum(seg(a, x) == seg(b, y) for _s, x, y in further)
    if sorted(x for _s, x, _y in further) != list(range(ACROSS * DOWN, SEGMENTS)) or sorted(y for _s, _x, y in further) != list(range(ACROSS * DOWN, SEGMENTS)): bad.append('the program does not name every further segment once')
    if sum(len(land.swap(1 << bit)) for bit in range(7)) != len(further) or len(land.swap(0x7F)) != len(further): bad.append('the seven spans of the program do not cover the further segments once each')
    for state, word in STATES.items():
        p = Pictures(disc, word); other = land.swap(word); bad += ['pictures of state %d: %s' % (state, x) for x in p.problems]
        out['state %d: stand-ins' % state] = len(other); out['state %d: polygons whose middle is see-through' % state] = sum(1 for i in range(ACROSS * DOWN) for k in range(16) for _c, _n, uv, more in land.block(other.get(i, i), k)[0]
                                                                                                         if not p.texel(more, (uv[0][0] + uv[1][0] + uv[2][0]) // 3, (uv[0][1] + uv[1][1] + uv[2][1]) // 3))
    return out, bad, kinds


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--files', action='store_true')
    A.add_argument('--above'); A.add_argument('--state', type=int, default=1, choices=sorted(STATES), help='the state of the world (1 as a new game)'); A.add_argument('--switches', type=lambda x: int(x, 0), help='a word of switches instead of a state'); A.add_argument('--dots', type=int, default=8)
    A.add_argument('--meet', action='store_true'); A.add_argument('--ways', action='store_true'); A.add_argument('--scripts', type=int, choices=sorted(SCRIPTS)); A.add_argument('--texts', type=int, choices=(13, 31)); A.add_argument('--draws', action='store_true'); A.add_argument('--things', action='store_true'); A.add_argument('--plain', action='store_true', help='a colour for each kind of ground, not the pictures')
    A.add_argument('--at', type=int, nargs=2, default=(0, 0), metavar=('ACROSS', 'DOWN'), help='the left upper segment'); A.add_argument('--size', type=int, nargs=2, default=(ACROSS, DOWN), metavar=('ACROSS', 'DOWN'), help='how many segments'); a = A.parse_args(); d = X.Disc(a.disc)
    if a.check:
        c2, bad2 = check_own(d); print('\n'.join(bad2[:20])); print('%s, world/4: %s' % ('BAD' if bad2 else 'ok', dict(c2)))
        c, bad, kinds = check(d); bad = bad + bad2; print('\n'.join(bad[:20])); print('%s: %s' % ('BAD' if bad else 'ok', {k: v for k, v in c.items() if v})); print('kinds of ground (polygons): %s' % dict(sorted(kinds.items()))); return 1 if bad else 0
    if a.files:
        for n in range(12): print('world/%-2d %9d bytes%s  %s' % (n, len(d.read('world/%d' % n)), ', packed' if d.packed('world/%d' % n) else '', FILES[n]))
    if a.meet or a.ways or a.scripts is not None or a.texts is not None or a.draws or a.things:
        import ff8_battles, ff8_field, ff8_monsters, ff8_tables
        o = Own(d); words = d.words
        if a.meet:
            names = dict((i, m.name) for i, m in ff8_monsters.monsters(d)); battles = ff8_battles.battles(d); lists = o.lists(); regions = o.regions(); chances = o.chances()
            say = lambda n: '%d (%s)' % (n, ', '.join(names.get(m['monster'], '?') for m in battles[n].monsters()))
            print('chances of a list\'s eight battles, of 256: %s' % (chances,))
            for row in range(DOWN): print(' '.join('..' if regions[row * ACROSS + c] == 255 else '%2d' % regions[row * ACROSS + c] for c in range(ACROSS)))
            for region, kind, n in o.grounds(): print('region %2d, ground %2d: list %2d, chance %3d%s: %s' % (region, kind, n, lists[n][0], ' (never rolled)' if kind in (27, 28) else '', '; '.join('%s x%d' % (say(x), k) for x, k in collections.Counter(lists[n][1]).items())))
            for i, (chance, bs) in enumerate(o.late()): print('in state 4, for list %d: chance %d (it is read for list %d): %s' % (80 + i, chance, 81 + i, '; '.join('%s x%d' % (say(x), k) for x, k in collections.Counter(bs).items())))
        if a.ways:
            numbers = ff8_field.numbers(d); fields = o.fields(); names = [X.letters(t, words) for t in o.texts(31)] + ['']; on = {v: k for k, v in numbers.items()}
            for w in o.ways():
                x, y, triangle, field, facing = fields[w['way']]
                print('segment %3d (%2d across, %2d down), progress %5d to %5d, going %-3s %-28s way %2d %-28s field %3d%s at %d, %d, triangle %d, facing %d' % (w['segment'], w['segment'] % ACROSS, w['segment'] // ACROSS, w['progress'][0], w['progress'][1],
                      '%Xh' % w['going'] if w['going'] is not None else 'any', ' '.join('%s %d' % (WORDS[c], n) for c, n in w['where'] if c != 0xFF06), w['way'], names[w['way']], field, ' (on this disc as %d)' % numbers[field] if field in numbers else '', x, y, triangle, facing))
        if a.scripts is not None:
            texts = [X.letters(t, words) for t in o.texts(13)]
            def said(c, n): return '%s %s' % (WORDS.get(c, '%04Xh' % c), '%d in window %d: %s' % (n >> 8, n & 255, texts[n >> 8].replace('\n', ' / ')[:60]) if c in (0xFF1F, 0xFF23) else 'kind %d at place %s' % (n & 255, None if n >> 15 else n >> 8) if c in (0xFF13, 0xFF14) else '%d %s %d' % (n & 255, 'to' if c == 0xFF28 else 'is', n >> 8) if c in (0xFF27, 0xFF28) else '%d: %d' % (n & 255, n >> 8) if c in (0xFF2C, 0xFF2D, 0xFF2E, 0xFF30, 0xFF31) else GOING.get(n, '%Xh' % n) if c == 0xFF09 else n)
            for i, s in enumerate(o.scripts(a.scripts)):
                print('script %d at %d, when: %s' % (i, s['at'], '; '.join(said(c, n) for c, n in s['conditions']) or 'always'))
                for conditions, commands in s['branches']: print('    %s: %s' % ('; '.join(said(c, n) for c, n in conditions) or 'do', '; '.join(said(c, n) for c, n in commands)))
                for place, commands in s['runs'].items(): print('    at %d: %s' % (place, '; '.join(said(c, n) for c, n in commands)))
        if a.texts is not None:
            for i, t in enumerate(o.texts(a.texts)): print('%3d %s' % (i, X.letters(t, words).replace('\n', ' / ')))
        if a.draws:
            spells = ff8_tables.Tables(d); magic = o.magic(); n = 128
            for g, group in enumerate(o.draws()):
                for block, polygon, fourth in group:
                    print('draw point %3d, list %d: block %5d (segment %3d), polygon %2d: %s%s%s' % (n, g, block, (block // 128 >> 2) * ACROSS + (block % 128 >> 2), polygon, spells.row('magic', magic[n][0])['name'], ', refills' if magic[n][1] else '', ', rich' if magic[n][2] else '')); n += 1
        if a.things:
            spans, places = o.things()
            for s in spans: print('progress %5d to %5d: %s' % (s['progress'][0], s['progress'][1], ', '.join('kind %d%s' % (k, '' if p is None else ' at place %d (segment %d)' % (p, segment_of(places[p][0], -places[p][2]))) for k, p in s['things'])))
        if o.problems: print('\n'.join(o.problems[:20]))
    if a.above:
        import ff8_background as B
        if os.path.abspath(a.above).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.above) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a place outside it, or local/')
        word = STATES[a.state] if a.switches is None else a.switches
        B.png(a.above, *Land(d, 0).above(a.dots, None if a.plain else Pictures(d, word), tuple(a.at), tuple(a.size), word))


if __name__ == '__main__':
    sys.exit(main())
