#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the world map (the list `world/`): its land, and what its own file says happens on it.

  python3 -B tools/ff8_world.py DISC --check                 every part that is read, to its end; the land, the stand-ins and the pictures for each state of the world
  python3 -B tools/ff8_world.py DISC --files                 what the twelve files of the list are, as far as known
  python3 -B tools/ff8_world.py DISC --above OUT.png [--state 1] [--dots 8] [--at 18 7 --size 2 2] [--plain]     the land from above with its pictures, in a state of the world (1: a new game)
  python3 -B tools/ff8_world.py DISC --meet                  the regions of the map and what one meets in each on each kind of ground
  python3 -B tools/ff8_world.py DISC --ways                  where one leaves the world for a field, by the progress of the story
  python3 -B tools/ff8_world.py DISC --scripts 36            the scripts of a part (7 ways, 9 things, 11, 36 events), in words
  python3 -B tools/ff8_world.py DISC --texts 13 | --draws | --things
  python3 -B tools/ff8_world.py DISC --bodies OUT.png        the figures and things of the world, vehicles too, on one sheet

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
         5: 'seven figures with bones: those who walk the world, the airship, two chocobos (`Walkers`); packed; its name is not in the program', 6: 'sound in the AKAO form', 7: 'sound in the AKAO form', 8: 'sound in the AKAO form', 9: 'sound in the AKAO form', 10: 'sound in the AKAO form', 11: 'sound in the AKAO form'}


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
         0xFF13: 'object', 0xFF14: 'object', 0xFF15: 'number of the place', 0xFF16: 'end of the script', 0xFF17: 'near an object of kind', 0xFF18: 'state of going, first of vehicle', 0xFF19: 'state of going, second of vehicle',
         0xFF1A: 'touching kind', 0xFF1B: 'touching kind, not a kept object', 0xFF1C: 'facing kind', 0xFF1D: 'facing kind, not a kept object', 0xFF1E: 'never', 0xFF1F: 'text', 0xFF20: 'key pressed',
         0xFF21: 'came from a doorway', 0xFF22: 'polygon', 0xFF23: 'question', 0xFF24: 'close window', 0xFF25: 'state of going', 0xFF26: 'set the state of going', 0xFF27: 'kept bit', 0xFF28: 'set kept bit',
         0xFF29: 'window answered', 0xFF2A: 'answer', 0xFF2B: 'battle', 0xFF2C: 'window busy', 0xFF2D: 'counter is', 0xFF2E: 'set counter', 0xFF2F: 'chance of 65,536', 0xFF30: 'counter below',
         0xFF31: 'counter above', 0xFF32: 'on a doorway', 0xFF33: 'kind of ground', 0xFF34: 'word at 80082C08', 0xFF35: 'byte at 80082C0F is 4', 0xFF36: 'hold the keys', 0xFF37: 'routine 80021034 of the main program',
         0xFF38: 'moving', 0xFF39: 'long at 80078068'}
CONDITIONS = {0xFF02, 0xFF03, 0xFF06, 0xFF07, 0xFF09, 0xFF0F, 0xFF10, 0xFF11, 0xFF12, 0xFF17, 0xFF18, 0xFF19, 0xFF1A, 0xFF1B, 0xFF1C, 0xFF1D, 0xFF1E, 0xFF20, 0xFF21, 0xFF22, 0xFF25, 0xFF27, 0xFF29, 0xFF2A,
              0xFF2C, 0xFF2D, 0xFF2F, 0xFF30, 0xFF31, 0xFF32, 0xFF33, 0xFF34, 0xFF35, 0xFF38, 0xFF39}           # the words the routine 800AF28C weighs; any other word passes as a condition
GOING = {0x20: 'in the car 4Ah', 0x21: 'in the car 49h', **{0x22 + i: 'in the car %Xh' % (0x51 + i) for i in range(7)}, 0x30: 'in the Garden', 0x31: 'on the chocobo', 0x32: 'in the airship', 0x41: 'in the ship 4Dh', 0x42: 'in the ship 4Eh',
         0x80: 'on foot', 0x81: 'on foot as 0 or 1', 0x82: 'going 8 or 9', 0x83: 'going 10h to 16h, on a train', 0x84: 'in any car', 0x85: 'in a car 51h to 57h'}      # single ways, then groups; the names from the bodies drawn (`Thing`, `Walkers`)
KINDS = {0: 'Squall', 1: 'airship', 2: 'chocobo', 3: 'small chocobo', 4: 'Squall in uniform', 5: 'Zell', 6: 'Selphie', 0x40: 'Garden, blue', 0x41: 'ring of light of the blue Garden', 0x42: 'engine, blue', 0x43: 'coach, blue', 0x44: 'engine, green',
         0x45: 'coach, green', 0x46: 'engine, old', 0x47: 'coach, old', 0x48: 'goods wagon', 0x49: 'car, yellow', 0x4A: 'car, tan', 0x4B: 'armoured car', 0x4C: 'three blades of a windmill', 0x4D: 'ship in bare test colours', 0x4E: 'ship, blue',
         0x4F: 'Garden, red', 0x50: 'ring of the red Garden', 0x51: 'car, green', 0x52: 'car, brown', 0x53: 'car, blue', 0x54: 'van, green', 0x55: 'car, red', 0x56: 'tracked car, orange', 0x57: 'low car, blue', 0x58: 'white ship',
         0x59: 'tower, dark', 0x5A: 'tower, dark, with see-through faces', 0x5B: 'column of light', 0x5C: 'gate', 0x5D: 'ring of blue flames', 0x5E: 'cactus', 0x5F: 'barrier of stone and beams', 0x60: 'wide ring of blue flames'}   # by what one sees when they are drawn
SCRIPTS = {7: 'ways into fields', 9: 'objects that stand on the world', 11: 'a number for four doorways', 36: 'events'}
CHANCES_AT, DRAW_LISTS_AT, DRAWS_AT, WAY, WAYS = 0x800C4FC8 - 0x80098000, 0x800C5D70 - 0x80098000, 0x8005644B - 0x80010000, 24, 72


GROUNDS = {**{k: 'woods' for k in range(6)}, 6: 'grass', 7: 'open land', 8: 'desert', 9: 'snow', 10: 'beach', 12: 'red land', 14: 'bare land', 15: 'grass', 16: 'bare land', 17: 'snow', 18: 'grass', 23: 'grass', 24: 'grass', 25: 'bare land', 27: 'road',
           28: 'rails', 29: 'mountains', 31: 'shallows', 32: 'shallows', 33: 'shallows', 34: 'sea'}       # by the marks of who may go there, what the program does on them and the mean colour of their pictures
MARKS = {'on foot': 0x80, 'car': 0x40, 'Garden': 0x20, 'chocobo': 0x10}                    # the fourth of a polygon's last bytes: who may go there; 4, 2 and 1: where one may get out of a car, of the Garden, off the chocobo


def _of(going): return 'on foot' if going < 10 or going == 0x80 else 'car' if 0x20 <= going <= 0x28 or going == 0x84 else {0x30: 'Garden', 0x31: 'chocobo'}.get(going)


def may_go(more, going):
    """Whether a way of going may enter a polygon (its last four bytes), by the routine 800A45D8: a mark of the fourth byte for each; any other way (the airship) goes anywhere."""
    who = _of(going); return bool(more[3] & MARKS[who]) if who else True


def may_get_out(more, going):
    """Whether one may get out on a polygon, by the routine 800A4670: marks 4, 2 and 1 of the fourth byte for cars, the Garden and the chocobo, 80h of the third for the airship (32h)."""
    who = _of(going); return bool(more[2] & 0x80) if going == 0x32 else bool(more[3] & {'car': 4, 'Garden': 2, 'chocobo': 1}[who]) if who in ('car', 'Garden', 'chocobo') else True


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

    def starts(self, k):
        """The list of places a part begins with, up to its zero."""
        p = self.part(k); at = []
        while struct.unpack_from('<I', p, 4 * len(at))[0]: at.append(struct.unpack_from('<I', p, 4 * len(at))[0])
        return at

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

    def say(self, word, n, texts=(), cut=60):
        """One word of a script and its number, in words. `texts`: the texts of part 13, for the words that show one."""
        name = WORDS.get(word, '%04Xh' % word); low, high = n & 255, n >> 8
        if word in (0xFF1F, 0xFF23) and high < len(texts): return '%s %d in window %d: %s' % (name, high, low, texts[high].replace('\n', ' / ')[:cut])
        if word in (0xFF13, 0xFF14): return '%s: %s (%Xh) at %s' % (name, KINDS.get(low, '?'), low, 'no place' if n >> 15 else 'place %d' % high)
        if word in (0xFF27, 0xFF28): return '%s %d %s %d' % (name, low, 'to' if word == 0xFF28 else 'is', high)
        if word in (0xFF2C, 0xFF2D, 0xFF2E, 0xFF30, 0xFF31): return '%s %d: %d' % (name, low, high)
        if word in (0xFF17, 0xFF1A, 0xFF1B, 0xFF1C, 0xFF1D): return '%s %Xh (%s)' % (name, n, KINDS.get(n, '?'))
        if word == 0xFF33: return '%s %d (%s)' % (name, n, GROUNDS.get(n, '?'))
        return '%s %s' % (name, GOING.get(n, '%Xh' % n) if word == 0xFF09 else n)

    def lines(self, k, cut=60):
        """The scripts of a part as lines: [(place, 'when ...', [(depth, words, word or None, number)])]; a line without a word is a heading (a branch or the place of a run)."""
        texts = [X.letters(t, self.disc.words) for t in self.texts(13)]; out = []
        for s in self.scripts(k):
            rows = []; when = [self.say(c, n, texts, cut) for c, n in s['conditions']]
            for c, n in s['conditions']: rows.append((0, 'when ' + self.say(c, n, texts, cut), c, n))
            for i, (conditions, commands) in enumerate(s['branches']):
                rows.append((0, ('or else' if i else 'then') if not conditions else 'or if' if i else 'if', None, 0))
                rows += [(1, self.say(c, n, texts, cut), c, n) for c, n in conditions]
                if conditions: rows.append((0, 'do', None, 0))
                rows += [(1, self.say(c, n, texts, cut), c, n) for c, n in commands]
            for place, commands in s['runs'].items(): rows.append((0, 'at %d' % place, None, 0)); rows += [(1, self.say(c, n, texts, cut), c, n) for c, n in commands]
            out.append((s['at'], 'when ' + '; '.join(when) if when else 'always', rows))
        return out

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

    def spots(self, k):
        """The places of part 8 (64, where one comes out of a field), 12 (3) or 35 (8): (across, down, height, a byte, a byte). In part 8 the bytes are the turn of the view and the way one faces, 256 to
        a turn (routine 800B164C); in part 35 the way of going and the turn (800B83B4). A field's way out, or a script's going, to a field with a number below 72 leads to the place of that
        number in part 8: the fields themselves begin at 72."""
        many = {8: 64, 12: 3, 35: 8}[k]; p = self.plain(k, 12 * many); return [struct.unpack_from('<2ihBB', p, 12 * i) for i in range(many)]

    def rails(self):
        """`world/3` (`RAIL.OBJ`): fourteen lines of 2,048 bytes: how many points, a mark, two numbers of points (where a train stops, by their use), then points of 16 bytes: across, height, up the map (the map's
        down is its negative, as in part 10) and four bytes that are not read; behind the points lies what was in the makers' memory. [(points, mark, (a, b))]"""
        b = self.disc.read('world/3'); out = []
        if len(b) % 2048: self.problems.append('world/3 is not in pieces of 2,048 bytes')
        for i in range(len(b) // 2048):
            many, mark, zero, a, c = struct.unpack_from('<BBHII', b, 2048 * i); points = [struct.unpack_from('<3i', b, 2048 * i + 12 + 16 * j) for j in range(many)]
            if zero or not 1 < many <= 127 or a >= many or c >= many: self.problems.append('rail %d does not fit' % i)
            out.append((points, mark, (a, c)))
        return out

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


# Which way of going a kind of thing gives, and which kind stands for a way of going (two tables of the program in the form of switches: routines 800B00D8 and 800B0010).
GIVES = {0: 0, 1: 0x32, 2: 0x31, 3: 0x31, 4: 1, 5: 2, 6: 6, 0x40: 0x30, 0x41: 0x30, 0x46: 0x83, 0x49: 0x21, 0x4A: 0x20, 0x4B: 0x20, 0x4D: 0x41, 0x4E: 0x42, 0x51: 0x22, 0x52: 0x23, 0x53: 0x24, 0x54: 0x25, 0x55: 0x26, 0x56: 0x27, 0x57: 0x28}
SHOWN = {**dict.fromkeys((0, 3, 4, 5, 7, 8, 9), 0), 1: 4, 2: 5, 6: 6, 0x20: 0x4A, 0x21: 0x49, 0x22: 0x51, 0x23: 0x52, 0x24: 0x53, 0x25: 0x54, 0x26: 0x55, 0x27: 0x56, 0x28: 0x57, 0x30: 0x40, 0x31: 2, 0x32: 1, 0x41: 0x4D, 0x42: 0x4E, 0x83: 0x46}
FIRST_MODEL = 0x40                                                                     # kinds below are figures with bones (`world/5`), kinds from here on the bodies of part 15 with the picture of the same place in part 41


class Thing:
    """The body of a kind of thing (40h to 60h): part 15 of `world/4`, painted with the picture of the same place in part 41. Four counts of 16 bits (triangles, squares, the page of the picture as
    the console's word, corners); triangles of 12 bytes (three corners, a mark: 1 see-through, three places in the picture, colours), squares of 16 (four corners, four places, colours, the
    mark as 16 bits); corners of 8 (x, height, z, zero); at least four bytes of zeros behind. The height counts downward."""
    def __init__(self, own, kind):
        self.kind = kind; self.problems = []; p = own.part(15); at = own.starts(15); k = kind - FIRST_MODEL; a = at[k]; e = (at + [len(p)])[k + 1]; triangles, squares, self.page, corners = struct.unpack_from('<4H', p, a); a += 8; self.faces = []
        for i in range(triangles): b = p[a + 12 * i:a + 12 * i + 12]; self.faces.append((tuple(b[:3]), [(b[4 + 2 * j], b[5 + 2 * j]) for j in range(3)], struct.unpack_from('<H', b, 10)[0], b[3]))
        a += 12 * triangles
        for i in range(squares): b = p[a + 16 * i:a + 16 * i + 16]; self.faces.append((tuple(b[:4]), [(b[4 + 2 * j], b[5 + 2 * j]) for j in range(4)], *struct.unpack_from('<2H', b, 12)))
        a += 16 * squares; self.corners = [struct.unpack_from('<4h', p, a + 8 * i) for i in range(corners)]; a += 8 * corners
        if not 4 <= e - a <= 8 or any(p[a:e]): self.problems.append('kind %Xh: %d bytes behind the corners: %s' % (kind, e - a, p[a:e][:8].hex()))
        if any(c[3] for c in self.corners) or any(m > 1 for _c, _u, _l, m in self.faces) or any(j >= corners for c, _u, _l, _m in self.faces for j in c): self.problems.append('kind %Xh: a corner or mark does not fit' % kind)
        q = own.part(41); t = own.starts(41)[k]; self.v = {}; size, cx, cy, cw, ch = struct.unpack_from('<I4H', q, t + 8); i = t + 8 + (size & ~3); size2, x, y, w, h = struct.unpack_from('<I4H', q, i)
        if struct.unpack_from('<I', q, t)[0] != 0x10 or size != 12 + 2 * cw * ch or size2 != 12 + 2 * w * h: self.problems.append('kind %Xh: its picture does not fit' % kind)
        for at_, (px, py, pw, ph) in ((t + 20, (cx, cy, cw, ch)), (i + 12, (x, y, w, h))):
            for j in range(ph): self.v.update({(py + j) * 1024 + px + n: v for n, v in enumerate(struct.unpack_from('<%dH' % pw, q, at_ + 2 * pw * j))})
        self.outside = 0
        for _c, uv, colours, _m in self.faces:                                           # every place a face names must lie in what the picture lays down
            self.outside += any(self.texel(colours, u, v) is None for u, v in uv)

    def texel(self, colours, u, v):
        """The colour (15 bits, the 16th a see-through mark) at u, v; 0 nothing there; None outside the picture."""
        tx, ty = (self.page & 15) * 64, (self.page >> 4 & 1) * 256; cx, cy = (colours & 63) * 16, colours >> 6; eight = self.page >> 7 & 3 == 1
        word = self.v.get((ty + v) * 1024 + tx + (u >> 1 if eight else u >> 2))
        return None if word is None else self.v.get(cy * 1024 + cx + (word >> 8 * (u & 1) & 255 if eight else word >> 4 * (u & 3) & 15))

    def paint(self, turn=30, tilt=20, size=220):
        """(width, height, picture) from the side: turned about its height by `turn` degrees, seen from `tilt` degrees above. See-through faces add their light to what is behind."""
        import math
        a, b = math.radians(turn), math.radians(tilt); seen = []
        for x, y, z, _0 in self.corners:
            across, deep = x * math.cos(a) + z * math.sin(a), z * math.cos(a) - x * math.sin(a); seen.append((across, y * math.cos(b) - deep * math.sin(b), deep * math.cos(b) + y * math.sin(b)))
        x0, x1, y0, y1 = min(p[0] for p in seen), max(p[0] for p in seen), min(p[1] for p in seen), max(p[1] for p in seen); f = (size - 8) / max(x1 - x0, y1 - y0, 1); w, h = int((x1 - x0) * f) + 8, int((y1 - y0) * f) + 8
        seen = [((x - x0) * f + 4, (y - y0) * f + 4, d) for x, y, d in seen]; near = {}; img = bytearray(4 * w * h)
        for through in (0, 1):
            for cs, uv, colours, mark in self.faces:
                if mark != through: continue
                for i, j, k in ((0, 1, 2),) if len(cs) == 3 else ((0, 1, 2), (1, 3, 2)):
                    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = seen[cs[i]], seen[cs[j]], seen[cs[k]]; area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                    if abs(area) < 1e-9: continue
                    for y in range(max(0, int(min(ay, by, cy))), min(h, int(max(ay, by, cy)) + 2)):
                        for x in range(max(0, int(min(ax, bx, cx))), min(w, int(max(ax, bx, cx)) + 2)):
                            q = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / area; r = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / area; p = 1 - q - r
                            if p < 0 or q < 0 or r < 0: continue
                            z = p * az + q * bz + r * cz
                            if z >= near.get((x, y), 1e9): continue
                            t = self.texel(colours, int(p * uv[i][0] + q * uv[j][0] + r * uv[k][0] + .5), int(p * uv[i][1] + q * uv[j][1] + r * uv[k][1] + .5))
                            if not t: continue
                            o = 4 * (y * w + x); rgb = [(t >> s & 31) * 255 // 31 for s in (0, 5, 10)]
                            if through and t & 0x8000: rgb = [min(255, m + n) for m, n in zip(rgb, img[o:o + 3])]
                            else: near[x, y] = z
                            img[o:o + 4] = bytes(rgb) + b'\xff'
        return w, h, bytes(img)


class Walkers:
    """The figures with bones that go about the world, `world/5` (packed): kinds 0 to 6 of the things. The file: its length, pictures of 16 colours, bodies in the form of the fields' figures
    (`ff8_figures.Body`) each with its motions behind it, and at the end a list read backward: how many figures, then for each the places of its pictures (top byte a mark) up to FFFFFFFF and
    the place of its body. A motion: frames, bones, then for each frame three numbers for the place and three for the turns of every bone, 4,096 to a turn (the fields pack these into four bytes)."""
    def __init__(self, disc):
        import ff8_figures as G
        self.G = G; self.b = u = disc.unpacked('world/5'); self.problems = []; self.figures = []; i = len(u) - 4; many = struct.unpack_from('<I', u, i)[0]; back = []
        if struct.unpack_from('<I', u)[0] != len(u) or not 0 < many < 32: self.problems.append('world/5 does not begin with its length or ends in no count'); return
        for _ in range(many):
            pictures = []
            while True:
                i -= 4; w = struct.unpack_from('<I', u, i)[0]
                if w == 0xFFFFFFFF: break
                pictures.append((w & 0xFFFFFF, w >> 24))
            i -= 4; back.append((pictures, struct.unpack_from('<I', u, i)[0]))
        self.end = i; starts = [min(p for p, _ in pictures) for pictures, _ in back] + [i]
        if starts[0] != 4: self.problems.append('the first picture does not follow the length')
        for k, (pictures, at) in enumerate(back):
            body = G.Body(u, at); self.problems += ['figure %d: %s' % (k, x) for x in body.problems]; motions = []; a = body.motions_at + 2
            if [m for _p, m in pictures] != [16 * n for n in range(len(pictures) - 1, -1, -1)]: self.problems.append('figure %d: marks of its pictures' % k)
            for _ in range(struct.unpack_from('<H', u, body.motions_at)[0]):
                frames, bones = struct.unpack_from('<2H', u, a); motions.append((frames, bones, a + 4)); a += 4 + frames * (6 + 6 * bones)
                if bones != len(body.bones) or a > starts[k + 1]: self.problems.append('figure %d: a motion does not fit' % k); break
            if not 0 <= starts[k + 1] - a < 4 or any(u[a:starts[k + 1]]): self.problems.append('figure %d: %d bytes behind its motions' % (k, starts[k + 1] - a))
            if {f['picture'] for f in body.faces} - set(range(len(pictures))): self.problems.append('figure %d: a face names a picture that is not there' % k)
            self.figures.append({'body': body, 'pictures': pictures, 'motions': motions})

    def frame(self, k, motion, frame):
        """(the place, the turns of each bone) of a frame."""
        frames, bones, at = self.figures[k]['motions'][motion]; at += frame % frames * (6 + 6 * bones)
        return struct.unpack_from('<3h', self.b, at), [struct.unpack_from('<3h', self.b, at + 6 + 6 * i) for i in range(bones)]

    def paint(self, k, motion=0, frame=0, turn=0, width=200, height=240):
        f = self.figures[k]; return self.G.paint(f['body'], f['body'].pose(*self.frame(k, motion, frame)), self.G.pictures_of(self.b, f['pictures']), turn, width, height)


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
    every = [p[3] for i in range(ACROSS * DOWN) for k in range(16) for p in land.block(i, k)[0]]
    for name, going in (('on foot', 0x80), ('a car', 0x20), ('the Garden', 0x30), ('the chocobo', 0x31)): c['polygons open to ' + name] = sum(may_go(m, going) for m in every)
    for name, going in (('a car', 0x20), ('the Garden', 0x30), ('the chocobo', 0x31), ('the airship', 0x32)): c['polygons to get out of %s on' % name] = sum(may_get_out(m, going) for m in every); c['of them not open on foot, ' + name] = sum(may_get_out(m, going) and not may_go(m, 0x80) for m in every)
    if {m[1] for m in every} - set(GROUNDS): o.problems.append('a kind of ground without a name')
    c['polygons of sea open to the Garden alone'] = sum(m[1] == 34 and m[3] & 0xF0 == 0x20 for m in every)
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
    spots = o.spots(8); o.spots(12); o.spots(35); fields_of = collections.defaultdict(set); number_of = {v: k for k, v in numbers.items()}
    for w in ways: fields_of[fields[w['way']][3]].add(w['segment'])
    for f in ff8_field.fields(disc):
        for w in f.ways() if f.parts else ():
            if w['field'] < 72:
                c['ways out of fields onto the world'] += 1
                if w['field'] >= len(spots): o.problems.append('field %s leads to place %d of the world, which is not there' % (f.name, w['field'])); continue
                c['of them onto a segment that leads into the field'] += segment_of(spots[w['field']][0], spots[w['field']][1]) in fields_of[number_of.get(f.number)]
    rails = o.rails(); c['rails'] = len(rails); c['points of rails'] = sum(len(r[0]) for r in rails)
    for points, _m, _s in rails:
        for x, _h, z in points:                                                          # in a block that has a road or rail
            i = segment_of(x, -z); k = ((-z + 0x18000) % 0x2000 >> 11) * 4 + ((x + 0x20000) % 0x2000 >> 11); c['points of rails in a block with a rail or road'] += any(p[3][2] & 32 for p in land.block(i, k)[0])
    for kind in range(FIRST_MODEL, FIRST_MODEL + len(o.starts(15))):
        t = Thing(o, kind); o.problems += t.problems; c['bodies of things'] += 1; c['corners of things'] += len(t.corners); c['faces of things'] += len(t.faces); c['faces of things outside their picture'] += t.outside
    if len(o.starts(41)) != len(o.starts(15)): o.problems.append('parts 15 and 41 do not hold as many')
    walkers = Walkers(disc); o.problems += walkers.problems; c['figures with bones'] = len(walkers.figures); c['motions of figures'] = sum(len(f['motions']) for f in walkers.figures)
    c['frames of figures'] = sum(m[0] for f in walkers.figures for m in f['motions'])
    known = set(range(len(walkers.figures))) | set(range(FIRST_MODEL, FIRST_MODEL + len(o.starts(15))))
    for kind in [k for s in spans for k, _p in s['things']] + list(GIVES) + list(SHOWN.values()):
        if kind not in known: o.problems.append('there is no body for the kind %Xh' % kind)
    if any(GIVES[SHOWN[w]] != w for w in SHOWN if w not in (3, 4, 5, 7, 8, 9)): o.problems.append('the two tables of kinds and ways of going do not answer each other')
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
    A.add_argument('--meet', action='store_true'); A.add_argument('--ways', action='store_true'); A.add_argument('--scripts', type=int, choices=sorted(SCRIPTS)); A.add_argument('--texts', type=int, choices=(13, 31)); A.add_argument('--draws', action='store_true'); A.add_argument('--things', action='store_true'); A.add_argument('--bodies', help='a sheet of every figure and thing of the world'); A.add_argument('--plain', action='store_true', help='a colour for each kind of ground, not the pictures')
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
            for region, kind, n in o.grounds(): print('region %2d, ground %2d %-10s list %2d, chance %3d%s: %s' % (region, kind, '(%s):' % GROUNDS.get(kind, '?'), n, lists[n][0], ' (never rolled)' if kind in (27, 28) else '', '; '.join('%s x%d' % (say(x), k) for x, k in collections.Counter(lists[n][1]).items())))
            for i, (chance, bs) in enumerate(o.late()): print('in state 4, for list %d: chance %d (it is read for list %d): %s' % (80 + i, chance, 81 + i, '; '.join('%s x%d' % (say(x), k) for x, k in collections.Counter(bs).items())))
        if a.ways:
            numbers = ff8_field.numbers(d); fields = o.fields(); names = [X.letters(t, words) for t in o.texts(31)] + ['']; on = {v: k for k, v in numbers.items()}
            for w in o.ways():
                x, y, triangle, field, facing = fields[w['way']]
                print('segment %3d (%2d across, %2d down), progress %5d to %5d, going %-3s %-28s way %2d %-28s field %3d%s at %d, %d, triangle %d, facing %d' % (w['segment'], w['segment'] % ACROSS, w['segment'] // ACROSS, w['progress'][0], w['progress'][1],
                      '%Xh' % w['going'] if w['going'] is not None else 'any', ' '.join('%s %d' % (WORDS[c], n) for c, n in w['where'] if c != 0xFF06), w['way'], names[w['way']], field, ' (on this disc as %d)' % numbers[field] if field in numbers else '', x, y, triangle, facing))
        if a.scripts is not None:
            for i, (at, when, rows) in enumerate(o.lines(a.scripts)): print('\n'.join(['script %d at %d, %s' % (i, at, when)] + ['    ' * (depth + 1) + text for depth, text, _w, _n in rows if not text.startswith('when ')]))
        if a.texts is not None:
            for i, t in enumerate(o.texts(a.texts)): print('%3d %s' % (i, X.letters(t, words).replace('\n', ' / ')))
        if a.draws:
            spells = ff8_tables.Tables(d); magic = o.magic(); n = 128
            for g, group in enumerate(o.draws()):
                for block, polygon, fourth in group:
                    print('draw point %3d, list %d: block %5d (segment %3d), polygon %2d: %s%s%s' % (n, g, block, (block // 128 >> 2) * ACROSS + (block % 128 >> 2), polygon, spells.row('magic', magic[n][0])['name'], ', refills' if magic[n][1] else '', ', rich' if magic[n][2] else '')); n += 1
        if a.things:
            spans, places = o.things()
            for s in spans: print('progress %5d to %5d: %s' % (s['progress'][0], s['progress'][1], ', '.join('%s (%Xh)%s' % (KINDS.get(k, '?'), k, '' if p is None else ' at place %d (segment %d)' % (p, segment_of(places[p][0], -places[p][2]))) for k, p in s['things'])))
        if o.problems: print('\n'.join(o.problems[:20]))
    if a.bodies:
        import ff8_background as B
        kinds = list(range(7)) + list(range(FIRST_MODEL, FIRST_MODEL + 33)); o = Own(d); w = Walkers(d); size = 200; across = 8; rows = (len(kinds) + across - 1) // across; sheet = bytearray(b'\x38\x30\x30\xff' * (across * size * rows * size))
        for i, kind in enumerate(kinds):
            pw, ph, img = w.paint(kind, 0, 0, 2048 + 340, size, size) if kind < FIRST_MODEL else Thing(o, kind).paint(30, 20, size)
            for y in range(ph):
                for x in range(pw):
                    q = 4 * (y * pw + x)
                    if img[q + 3] and img[q:q + 4] != b'\xff' * 4: p = 4 * ((i // across * size + y) * across * size + i % across * size + x); sheet[p:p + 4] = img[q:q + 4]
        B.png(a.bodies, across * size, rows * size, bytes(sheet)); print(', '.join('%Xh %s' % (k, KINDS[k]) for k in kinds))
    if a.above:
        import ff8_background as B
        if os.path.abspath(a.above).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.above) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a place outside it, or local/')
        word = STATES[a.state] if a.switches is None else a.switches
        B.png(a.above, *Land(d, 0).above(a.dots, None if a.plain else Pictures(d, word), tuple(a.at), tuple(a.size), word))


if __name__ == '__main__':
    sys.exit(main())
