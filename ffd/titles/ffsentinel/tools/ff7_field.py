#!/usr/bin/env python3
"""The fields (places) of Final Fantasy VII for PlayStation: scripts, texts, floor, ways out, battles, pictures behind.

  python3 -B tools/ff7_field.py DISC --check                 # every field must come out to the byte
  python3 -B tools/ff7_field.py DISC --list                  # number, name, name shown to the player, people, texts
  python3 -B tools/ff7_field.py DISC --show md1stin          # script in words, texts, ways out, battles
  python3 -B tools/ff7_field.py DISC --picture md1stin OUT.png [--only 1,2] [--states]   # what is painted behind
  python3 -B tools/ff7_field.py DISC --pictures FOLDER       # all of them
  python3 -B tools/ff7_field.py DISC --uses 70               # every place of a command

DISC as in ff7_psx.py. A field is three packed files: FIELD/NAME.DAT (seven parts), .MIM (its pictures as they lie in the
picture memory) and .BSX (its people). Commands: data/ff7_field_commands.json. Evidence: docs/games/ff7-psx-field.md.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F
from ff7_psx import u8, u16, s16, u32

LIST = 0x800DA5B8                                        # FIELD.BIN: place and length of .DAT, .MIM, .BSX of each field
FIELDS = 787
EMPTY = 2048                                             # a file of this length is a stand-in, nothing else
PARTS = ('script', 'floor', 'tiles', 'camera', 'gates', 'battles', 'models')
COMPARE = ('==', '!=', '>', '<', '>=', '<=', '&', '^', '|', 'has bit', 'has not bit')
KEYS = ('L2', 'R2', 'L1', 'R1', '\u25b3', '\u25cb', '\u00d7', '\u25a1', 'Select', '', '', 'Start', 'up', 'right', 'down', 'left')
SIZE = {'n': 1, 'w': 2, 's': 2, 'e': 1, 'p': 1, 'm': 1, 't': 1, 'c': 1, 'j': 1, 'J': 2, 'b': 1, 'B': 2, 'f': 2, 'k': 2, 'v1': 1, 'v2': 2, 's2': 2, 'r': 1}
SPECIAL = {0xF5: 3, 0xF6: 6, 0xF7: 4, 0xF8: 4, 0xF9: 2, 0xFA: 2, 0xFB: 3, 0xFC: 3, 0xFD: 4, 0xFE: 2, 0xFF: 2}
BANK = {1: 0, 2: 0, 3: 256, 4: 256, 11: 512, 12: 512, 13: 768, 14: 768, 15: 1024, 7: 1024}
MENUS = {0: '0', 5: 'end of a disc', 6: 'name of', 7: 'party', 8: 'shop', 9: 'main menu', 14: 'save', 15: 'all Materia is taken', 16: 'the taken Materia comes back', 17: 'Materia and accessory off, character', 18: 'party and gear put away, character',
         19: 'party and gear come back, character', 21: 'HP of five by what was counted', 22: 'is there all for the Master Materia', 23: 'gives the Master Materia', 24: 'characters get what was put away'}
_language = None


def language():
    global _language
    if _language is None:
        d = F.data('data/ff7_field_commands.json'); _language = {int(k, 16): o for k, o in d['commands'].items()}, {int(k, 16): o for k, o in d['special'].items()}
    return _language


def step(code, p):
    """Length of the command at ``p``; 0 if there is none."""
    c = code[p]
    if c == 0x0F: return SPECIAL.get(code[p + 1], 0)
    if c == 0x28: return code[p + 1]
    o = language()[0].get(c)
    return o['length'] if o else 0


class Field:
    def __init__(self, game, number, name):
        self.game, self.number, self.name, self.file = game, number, name.lower(), 'FIELD/' + name.upper()
        self.there = game.sizes.get(self.file + '.DAT', 0) > EMPTY
        self._parts = None

    def _get(self):
        if self._parts is None:
            b = F.lzs(self.game.read(self.file + '.DAT')); at = [u32(b, 4 * i) for i in range(7)]; at = [x - at[0] + 28 for x in at] + [len(b)]
            self._parts = {n: b[at[i]:at[i + 1]] for i, n in enumerate(PARTS)}
            s = self._parts['script']; self.version, people, self.models_there, self.texts_at, songs, self.scale = struct.unpack_from('<HBBHHH', s, 0)
            self._people = [s[32 + 8 * i:40 + 8 * i].split(b'\0')[0].decode('ascii', 'replace') for i in range(people)]
            p = 32 + 8 * people; self.song_places = [u32(s, p + 4 * i) for i in range(songs)]; p += 4 * songs
            self._starts = [[u16(s, p + 64 * i + 2 * k) for k in range(32)] for i in range(people)]; self.code_at = p + 64 * people
        return self._parts

    def part(self, name): return self._get()[name]

    # -- script -----------------------------------------------------------------------------------
    @property
    def people(self): self._get(); return self._people

    def scripts(self, who):
        """{number: (start, end)} of a person: 0 is run at once (and goes on as script 0 after the first end), 1 to 31 on request."""
        self._get(); every = sorted({x for e in self._starts for x in e} | {self.texts_at}); out = {}; seen = set()
        for k, at in enumerate(self._starts[who]):
            if at in seen: continue
            seen.add(at); out[k] = at, next(x for x in every if x > at) if at < self.texts_at else at
        return out

    def steps(self, start, end):
        s = self.part('script'); p = start
        while p < end:
            n = step(s, p)
            if not n: yield p, s[p], b''; return
            yield p, s[p], s[p + 1:p + n]; p += n

    @property
    def texts(self):
        s = self.part('script'); at = self.texts_at; end = min([x for x in self.song_places if x > at], default=len(s))
        if at + 4 > end: return []
        n = u16(s, at + 2) // 2 - 1                       # the number before the places is not always right; the first place is
        if not 0 < n < 512 or at + 2 + 2 * n > end: return []
        return [F.letters(s, at + u16(s, at + 2 + 2 * i), end)[0] for i in range(n)]

    @property
    def shown_name(self):
        """The name of the place that the menu shows: what its scripts set first (command 43)."""
        t = self.texts
        for who in range(len(self.people)):
            for a, b in self.scripts(who).values():
                for _p, c, x in self.steps(a, b):
                    if c == 0x43 and x[0] < len(t): return t[x[0]].strip()
        return ''

    def words(self, p, c, x):
        """A command as a line."""
        commands, special = language(); s = self.part('script')
        if c == 0x0F: o = special.get(x[0]); x = x[1:]; base = p + 2
        else: o = commands.get(c); base = p + 1
        if o is None: return 'unknown command %02X' % c
        if c == 0x28: return self._kawai(x)
        if not o.get('operands'): return o['words']
        nib = [n for b in x[:o.get('banks', 0)] for n in (b >> 4, b & 15)]; at = o.get('banks', 0); v = []
        if c == 0x0F: nib = [0, 0] + nib
        for k, spec in enumerate(o['operands']):
            kind, _c, what = spec.partition(':'); n = SIZE[kind]; raw = int.from_bytes(x[at:at + n], 'little'); half = o['from'][k] if 'from' in o else 0
            bank = nib[half - 1] if half and half <= len(nib) else 0
            v.append(self._value(kind, what, raw, bank, base + at, p)); at += n
        out = o['words']
        for k, t in enumerate(v):
            for form in ('{%d}' % k, '{%d:02X}' % k, '{%d:04X}' % k): out = out.replace(form, t if 'X' not in form or not t.isdigit() else '%X' % int(t))
            while '{%d:' % k in out:
                a = out.index('{%d:' % k); b = out.index('}', a); out = out[:a] + self._named(out[a + 3 + len(str(k)) - 1:b].lstrip(':'), t) + out[b + 1:]
        return out

    @staticmethod
    def _memory(bank, at, wide):
        if bank in (5, 6): return 'here %d%s' % (at, '+' if bank == 6 else '')
        if bank in BANK: return 'saved %d%s' % (BANK[bank] + at, '+' if wide else '')
        return 'memory %X:%d' % (bank, at)

    def _value(self, kind, what, raw, bank, at, start):
        g = self.game
        if kind == 'r': return self._memory(bank, raw, bank in (2, 4, 12, 14, 7, 6))
        if kind in ('v1', 'v2', 's2') and bank: return self._memory(bank, raw & 255, kind != 'v1')
        if kind in ('s', 's2'): return str((raw ^ 0x8000) - 0x8000)
        if kind == 'e': return self.people[raw] if raw < len(self.people) else 'person %d' % raw
        if kind == 'p': return 'script %d (urgency %d)' % (raw & 31, raw >> 5)
        if kind == 'm': return F.CHARACTERS[raw] if raw < len(F.CHARACTERS) else 'nobody' if raw == 254 else 'character %d' % raw
        if kind == 't': t = self.texts; return '\u201c%s\u201d' % t[raw].replace('\n', ' / ').replace('\f', ' // ') if raw < len(t) else 'text %d' % raw
        if kind == 'c': return COMPARE[raw] if raw < len(COMPARE) else 'compare %d' % raw
        if kind in 'jJ': return '%04X' % (at + raw)
        if kind in 'bB': return '%04X' % (start - raw)
        if kind == 'f': f = g.fields_list(); return '%d %s' % (raw, f[raw]) if raw < len(f) else 'field %d' % raw
        if kind == 'k': return ' or '.join(k for i, k in enumerate(KEYS) if raw >> i & 1 and k) or 'button %04X' % raw
        return str(raw)

    def _named(self, what, t):
        g = self.game; n = int(t) if t.isdigit() else None
        if '/' in what:
            a, b = what.split('/'); return (a if n == 0 else b) if n is not None else t
        if n is None: return t
        if what == 'item': names = g.names('all_items'); return names[n] if n < len(names) and names[n] else 'item %d' % n
        if what == 'materia': names = g.names('materia'); return names[n] if n < len(names) and names[n] else 'Materia %d' % n
        if what == 'battle': return '%d (%s)' % (n, g.battle_name(n))
        if what == 'menu': return MENUS.get(n, 'menu %d' % n)
        if what == 'closed': return 'is closed' if n else 'is open'
        if what == 'seen': return 'can be seen' if n else 'cannot be seen'
        if what == 'there': return 'can be chosen from now on' if n else 'can no longer be chosen'
        if what == 'look': return ('with frame and ground', 'without frame', 'see-through')[n] if n < 3 else 'look %d' % n
        if what == 'lock': return ', cannot be closed by the player' if n else ''
        if what == 'special': return ('nothing special', 'a clock', 'a number')[n] if n < 3 else 'special %d' % n
        if what == 'standing': return ('standing', 'walking', 'running')[n] if n < 3 else 'posture %d' % n
        return t

    @staticmethod
    def _kawai(x):
        kinds = {0: 'eyes', 1: 'transparent', 2: 'light', 3: '3', 4: '4', 5: '5', 6: 'sprays', 7: '7', 8: '8', 9: '9', 10: 'shadow', 11: '11', 12: '12', 13: '13', 255: 'starts'}
        return 'graphics of the figure: %s %s' % (kinds.get(x[1], x[1]) if len(x) > 1 else '', x[2:].hex(' '))

    # -- floor, ways out, battles --------------------------------------------------------------------
    @property
    def floor(self):
        """[(three corners (x, y, height), three neighbours or -1)]"""
        b = self.part('floor'); n = u32(b, 0); out = []
        for i in range(n):
            q = struct.unpack_from('<12h', b, 4 + 24 * i); near = struct.unpack_from('<3h', b, 4 + 24 * n + 6 * i); out.append(([q[4 * k:4 * k + 3] for k in range(3)], near))
        return out

    # -- from the room to the picture ---------------------------------------------------------------
    @property
    def view(self):
        """(turn, 9 numbers; shift; distance of the picture) of the camera, part 4."""
        b = self.part('camera'); return [x / 4096 for x in struct.unpack_from('<9h', b, 0)], struct.unpack_from('<3i', b, 20), u16(b, 36)

    def seen(self, x, y, z=0):
        """Where a place of the floor lies on the picture, in dots from the middle of the screen (add what ``picture`` gives as its corner); None behind the camera."""
        m, t, far = self.view; v = [m[3 * i] * x + m[3 * i + 1] * y + m[3 * i + 2] * z + t[i] for i in range(3)]
        return (v[0] * far / v[2], v[1] * far / v[2]) if v[2] > 0 else None

    def height(self, x, y, triangle):
        """Height of the floor at x, y in a triangle."""
        floor = self.floor
        if not 0 <= triangle < len(floor): return 0
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = floor[triangle][0]; d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if not d: return z0
        a = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / d; b = ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / d; return a * z0 + b * z1 + (1 - a - b) * z2

    @property
    def standing(self):
        """{person: {figure, character, at (x, y, height), facing, shown}} as the script that runs at once puts them; only fixed numbers count, the last one wins."""
        out = {}
        for who in range(len(self.people)):
            e = {}; runs = self.scripts(who).get(0)
            for _p, c, x in self.steps(*runs) if runs else ():
                if c == 0xA0: e['character'] = x[0]
                elif c == 0xA1: e['figure'] = x[0]
                elif c in (0xA5, 0xA6, 0xA7) and not any(x[:2]):
                    a, b = s16(x, 2), s16(x, 4); e['at'] = (a, b, s16(x, 6) if c != 0xA6 else self.height(a, b, u16(x, 6)))
                elif c == 0xB3 and not x[0]: e['facing'] = x[1]
                elif c == 0xA4: e['shown'] = bool(x[0])
            if e: out[who] = e
        return out

    @property
    def gates(self):
        """Part 5: 740 bytes."""
        b = self.part('gates'); names = self.game.fields_list(); out = {'name': b[:9].split(b'\0')[0].decode('ascii', 'replace'), 'up': b[9], 'focus': s16(b, 10), 'range': struct.unpack_from('<4h', b, 12), 'exits': [], 'triggers': [], 'arrows': []}
        for i in range(12):
            q = struct.unpack_from('<9hH4B', b, 0x38 + 24 * i)
            if q[9] != 0x7FFF: out['exits'].append({'from': q[0:3], 'to': q[3:6], 'arrive': q[6:8], 'triangle': q[8], 'field': q[9], 'facing': q[10]})
            t = struct.unpack_from('<6h4B', b, 0x158 + 16 * i)
            if any(t[:6]): out['triggers'].append({'from': t[0:3], 'to': t[3:6], 'piece': t[6], 'state': t[7], 'kind': t[8], 'sound': t[9]})
            if b[0x218 + i]: out['arrows'].append(struct.unpack_from('<iii', b, 0x224 + 16 * i) if 0x224 + 16 * i + 12 <= len(b) else ())
        return out

    @property
    def battles(self):
        """Two tables of 24 bytes: used, how rare, six battles with weights, two from behind, one from the side, one from both sides (tools/ff7_encounters.py)."""
        b = self.part('battles'); out = []
        for k in range(2):
            q = [u16(b, 24 * k + 2 + 2 * i) for i in range(10)]; out.append({'used': b[24 * k], 'rate': b[24 * k + 1], 'battles': [(x & 1023, x >> 10) for x in q[:6]], 'special': [(x & 1023, x >> 10) for x in q[6:]]})
        return out

    @property
    def models(self):
        """Part 7: people drawn: [(number of the figure, eyes, bones, motions, own of this field ...)]"""
        b = self.part('models')
        return [tuple(b[4 + 8 * i:12 + 8 * i]) for i in range(u16(b, 2))]

    # -- what is painted behind -----------------------------------------------------------------------
    def memory(self):
        """Picture memory, 1024 x 512 numbers of 16 bits, with the pictures of the field."""
        name = self.file.replace('TUNNEL_6', 'TUNNEL_4')                       # one file on discs 2 and 3; TUNNEL_6 has a hole on disc 1
        b = F.lzs(self.game.read(name + '.MIM')); out = bytearray(1024 * 512 * 2); p = 0
        while p + 12 <= len(b):
            n, x, y, w, h = struct.unpack_from('<I4H', b, p)
            if n < 12 or w > 1024 or h > 512 or w * h * 2 > n: break                     # a block cut short (tunnel_6) is taken as far as it goes
            for row in range(h): q = p + 12 + 2 * w * row; out[2 * (1024 * (y + row) + x):2 * (1024 * (y + row) + x + w)] = b[q:q + 2 * w].ljust(2 * w, b'\0')
            p += n
        return bytes(out)

    def layers(self):
        """[[tile]] for four layers; a tile is (x, y, u, v, colours, page, depth, piece, state)."""
        b = self.part('tiles'); one, pages, two, far = struct.unpack_from('<4I', b, 0); plain = (pages - one) // 8; near = plain + (far - two) // 14; rows = [s16(b, 16 + 2 * i) for i in range((one - 16) // 2)]
        out = [[], [], [], []]; at = 0; layer = 0; group = []; first = True
        def take(group, page):
            for y, start, n in group:
                for i in range(start, start + n):
                    if i < plain: x, yy, u, v, c = struct.unpack_from('<hhBBH', b, one + 8 * i); out[layer].append((x, yy, u, v, c, page, None, 0, 0))
                    elif i < near: x, yy, u, v, c, pg, z, piece, state = struct.unpack_from('<hhBBHHHBB', b, two + 14 * (i - plain)); out[layer].append((x, yy, u, v, c, pg, z, piece, state))
                    else: x, yy, u, v, c, piece, state = struct.unpack_from('<hhBBHBB', b, far + 10 * (i - near)); out[layer].append((x, yy, u, v, c, page, None, piece, state))
        while at < len(rows) and layer < 4:
            if rows[at] == 0x7FFF: take(group, None); group = []; layer += 1; at += 1
            elif rows[at] == 0x7FFE: take(group, u16(b, pages + 2 * rows[at + 1])); group = []; at += 3
            else: group.append(rows[at:at + 3]); at += 3
        self.rows_left = rows[at:]
        return out

    def picture(self, only=None, states=False, edge=0, layer=None, pieces=None):
        """The picture behind, layers 1 and 2 (and 3, 4 if asked): pieces that a script shows appear in their first state,
        or with ``pieces`` {piece: bits of the states that are seen} just as that says.
        ``layer``: dots of figures as (depth, x, y, red, green, blue), x and y from the middle of the screen like the tiles; each is drawn among the tiles of layer 2 when its turn comes."""
        mem = self.memory(); word = memoryview(mem).cast('H'); layers = self.layers(); use = only or (1, 2)
        every = [(n, t) for n, l in enumerate(layers, 1) for t in l if n in use]
        if not every: return None
        size = lambda n: 32 if n > 2 else 16
        x0, y0 = min(t[0] for _n, t in every), min(t[1] for _n, t in every); w, h = max(t[0] + size(n) for n, t in every) - x0, max(t[1] + size(n) for n, t in every) - y0
        rgb = bytearray(4 * w * h); kept = {}
        def colours(c, page, count):
            k = c, count
            if k not in kept: at = 1024 * (c >> 6 & 511) + (c & 63) * 16; kept[k] = [word[at + i] for i in range(count)]
            return kept[k]
        def paint(n, t):
            x, y, u, v, c, page, _z, piece, _s = t; px, py = (page & 15) * 64, (page >> 4 & 1) * 256; deep = page >> 7 & 3; mix = page >> 5 & 3; s = size(n); through = piece & 0x80
            pal = colours(c, page, 256 if deep == 1 else 16) if deep < 2 else None
            for j in range(s):
                line = 2 * (1024 * (py + (v + j & 255)) + px); o = 4 * ((y - y0 + j) * w + x - x0)
                for i in range(s):
                    a = u + i & 255
                    if deep == 1: q = pal[mem[line + a]]
                    elif deep == 0: q = pal[mem[line + (a >> 1)] >> 4 * (a & 1) & 15]
                    else: q = word[line // 2 + a]
                    if q:
                        r = (q & 31) * 255 // 31, (q >> 5 & 31) * 255 // 31, (q >> 10 & 31) * 255 // 31; k = o + 4 * i
                        if through and q & 0x8000:
                            old = rgb[k:k + 3]
                            r = [min(255, max(0, ((m + e) >> 1, m + e, m - e, m + e // 4)[mix])) for m, e in zip(old, r)]
                        rgb[k:k + 4] = bytes((*r, 255))
        dots = sorted(layer or (), reverse=True); done = [0]
        def figures(nearer_than):
            while done[0] < len(dots) and dots[done[0]][0] >= nearer_than:
                _d, x, y, r, g_, bl = dots[done[0]]; done[0] += 1
                if x0 <= x < x0 + w and y0 <= y < y0 + h: k = 4 * ((y - y0) * w + x - x0); rgb[k:k + 4] = bytes((r, g_, bl, 255))
        for n in (3, 1, 2, 4):
            if n not in use: continue
            l = layers[n - 1]
            if n == 2: l = [t for t in l if not t[7] & 0x7F] + [t for t in l if t[7] & 0x7F and (states or (t[8] == 1 if pieces is None else pieces.get(t[7] & 0x7F, 0) & t[8]))] ; l = sorted(l, key=lambda t: -t[6])
            if n == 4: figures(-1 << 30)
            for t in l:
                if n == 2: figures(t[6])
                paint(n, t)
        figures(-1 << 30)
        return w, h, bytes(rgb), x0, y0


def png(path, w, h, rgba):
    import zlib
    c = lambda k, b: struct.pack('>I', len(b)) + k + b + struct.pack('>I', zlib.crc32(k + b))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + c(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + c(b'IDAT', zlib.compress(b''.join(b'\0' + rgba[4 * w * y:4 * w * (y + 1)] for y in range(h)), 6)) + c(b'IEND', b''))


class Game(F.Game):
    def fields_list(self):
        """Names in the order of their numbers, from the list of the program, which has places on the disc. A folder needs a file PLACES.TXT with a line "place name" for each file."""
        def make():
            base, b, _bss = self.program('FIELD/FIELD.BIN'); at = LIST - base
            if hasattr(self.files, 'at'): where = {l: n for n, (l, _s) in self.files.at.items()}
            else: where = {int(l): n for l, n in (x.split() for x in self.read('PLACES.TXT').decode().split('\n') if x)}
            return [where[u32(b, at + 24 * i)][6:-4].lower() for i in range(FIELDS)]
        return self.kept('fields', make)

    def field(self, which):
        names = self.fields_list(); i = which if isinstance(which, int) else int(which) if which.isdigit() else names.index(which.lower())
        return self.kept('field %d' % i, lambda: Field(self, i, names[i]))

    @property
    def every_field(self): return [self.field(i) for i in range(FIELDS)]

    def battle_name(self, n):
        b = self.battle(n)['places'] if n < self.BATTLES else []; names = [self.monster(p['monster'])['name'] for p in b if self.monster(p['monster'])]
        return ', '.join('%s%s' % (k, ' x%d' % names.count(k) if names.count(k) > 1 else '') for k in dict.fromkeys(names)) or 'nobody'


def check(g):
    good = bad = commands = texts = floor = exits = tiles = 0; use = {}; problems = []
    for f in g.every_field:
        if not f.there: continue
        s = f.part('script'); marks = {x for e in (f._get() and f._starts) for x in e}; p = f.code_at; hit = set()
        while p < f.texts_at:
            if p in marks: hit.add(p)
            n = step(s, p)
            if not n: break
            use[s[p]] = use.get(s[p], 0) + 1; commands += 1; p += n
        ok = p == f.texts_at and f.version == 0x502
        if marks - hit: problems.append('%s: a script begins inside a command (%s)' % (f.name, ' '.join('%X' % x for x in marks - hit)))
        b = f.part('floor'); ok &= 4 + 30 * u32(b, 0) <= len(b) < 8 + 30 * u32(b, 0); floor += u32(b, 0)
        ok &= len(f.part('gates')) == 740 and len(f.part('battles')) == 48 and len(f.part('models')) == u16(f.part('models'), 0)
        l = f.layers(); q = f.part('tiles'); h = struct.unpack_from('<4I', q, 0); ok &= sum(map(len, l)) == (h[1] - h[0]) // 8 + (h[3] - h[2]) // 14 + (len(q) - h[3]) // 10; tiles += sum(map(len, l))
        texts += len(f.texts); exits += len(f.gates['exits'])
        good += ok; bad += not ok
        if not ok: problems.append(f.name)
    print('%s %d fields come out to the byte (%d stand-ins are empty): %d commands of %d kinds, %d texts, %d triangles of floor, %d ways out, %d tiles' % ('ok  ' if not bad else 'BAD ', good, sum(not f.there for f in g.every_field), commands, len(use), texts, floor, exits, tiles))
    for x in problems: print('     ' + x)
    return not bad


def show(g, f):
    print('%d %s  %s' % (f.number, f.name, f.shown_name)); t = f.texts
    for i, who in enumerate(f.people):
        for k, (a, b) in f.scripts(i).items():
            lines = list(f.steps(a, b))
            if len(lines) == 1 and lines[0][1] == 0: continue
            print('\n%s, script %d' % (who, k))
            for p, c, x in lines: print('  %04X  %s' % (p, f.words(p, c, x)))
    print('\nTexts'); [print('%3d  %s' % (i, x.replace('\n', ' / ').replace('\f', ' // '))) for i, x in enumerate(t)]
    print('\nWays out'); [print('  ', e['field'], g.fields_list()[e['field']] if e['field'] < FIELDS else '?', e) for e in f.gates['exits']]
    for e in f.battles:
        if e['used']: print('Battles, rate %d: %s' % (e['rate'], '; '.join('%s (%d of 64)' % (g.battle_name(n), w) for n, w in e['battles'] + e['special'] if w)))


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc')
    A.add_argument('--check', action='store_true'); A.add_argument('--list', action='store_true'); A.add_argument('--show'); A.add_argument('--picture', nargs=2); A.add_argument('--pictures'); A.add_argument('--only'); A.add_argument('--states', action='store_true'); A.add_argument('--uses')
    a = A.parse_args(); g = Game(a.disc); only = [int(x) for x in a.only.split(',')] if a.only else None
    if a.check: sys.exit(not check(g))
    if a.list:
        for f in g.every_field: print('%3d %-9s %s' % (f.number, f.name, '%-34s %2d people, %3d texts' % (f.shown_name.replace('\n', ' '), len(f.people), len(f.texts)) if f.there else '-'))
    if a.show: show(g, g.field(a.show))
    if a.picture: q = g.field(a.picture[0]).picture(only, a.states); png(a.picture[1], *q[:3]); print('%d x %d' % q[:2])
    if a.pictures:
        os.makedirs(a.pictures, exist_ok=True)
        for f in g.every_field:
            q = f.picture(only, a.states) if f.there else None
            if q: png(os.path.join(a.pictures, '%03d_%s.png' % (f.number, f.name)), *q[:3])
    if a.uses:
        c = int(a.uses, 16)
        for f in g.every_field:
            for i, who in enumerate(f.people if f.there else ()):
                for k, (s, e) in f.scripts(i).items():
                    for p, op, x in f.steps(s, e):
                        if op == c: print('%s %s %d %04X  %s' % (f.name, who, k, p, f.words(p, op, x)))


if __name__ == '__main__': main()
