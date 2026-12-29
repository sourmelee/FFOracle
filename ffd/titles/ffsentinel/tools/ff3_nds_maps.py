#!/usr/bin/env python3
"""Final Fantasy III for Nintendo DS (USA): the maps' event scripts, figures and parameters.

  python3 tools/ff3_nds_maps.py GAME.nds --check               every script, figure file and map parameter read to its last byte; every reference followed
  python3 tools/ff3_nds_maps.py GAME.nds --maps                the maps: scripts, figures, exits, battles, song
  python3 tools/ff3_nds_maps.py GAME.nds --map NAME            one map: figures, exits, zones, battles, songs, rate of battles
  python3 tools/ff3_nds_maps.py GAME.nds --script NAME [--number N]   its scripts as text, with messages, things and battles by name
  python3 tools/ff3_nds_maps.py GAME.nds --says NUMBER         where a message is said
  python3 tools/ff3_nds_maps.py GAME.nds --flag BANK N         where a flag is set, cleared and asked
  python3 tools/ff3_nds_maps.py GAME.nds --find NAME           every use of an instruction (battle, give, join, place_vehicle ...)
  python3 tools/ff3_nds_maps.py GAME.nds --chests              every box: map, what is in it, its flag, the battle that guards it
  python3 tools/ff3_nds_maps.py GAME.nds --songs               where each song plays
  python3 tools/ff3_nds_maps.py GAME.nds --spots               the places drawn on the parchment maps, by the ten stages of the story, and where the Legendary Smith comes
  python3 tools/ff3_nds_maps.py GAME.nds --japanese            the lines still in Japanese that scripts name: in code that can be reached or not

Forms (HIGH; the routines are named in docs/games/ff3-nds-maps.md):
  script (.script): 'MHCS', u16 1, u16 1, u32 place of the labels, u16 number of the file, u16 count; count x (u32 number,
    s32 start, s32 body, s32 end: places of code, -1 for none); code; labels: u32 count, count x (u32 hash, u32 place).
  figures (.hich): u32 count, count x 72 bytes: s32 model, 8 bytes of text, s32 number, s32 runs from the start,
    s32 0, x y z, 1, turn about x y z, 1, scale x y z, 1.
  walking ground (_col.mcl): 'MCL ', box, corners of 16 bytes, faces of 24 (three corners, attribute, normal), attributes of
    64 bits, a grid of cells with the faces that touch each.
  parchment maps (arNN.area): 'AREA', u32 places, name of the picture in 16 bytes, x, z, width, depth of the piece of the world it shows; a place in 20 bytes:
    number, sign, x, z, flag of bank 1 that says it was found (0211A254). Behind the places lie records of older lists.
  a map's parameters (.pak, seven parts; six for a square of a world): exits, zones, battles, songs, rate, camera, MSWF.
Read-only on its input. The instructions and their evidence: data/ff3_nds_script.json.
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds as F

OPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff3_nds_script.json')
JUMPS = {11: (0,), 12: (2,), 13: (2,), 29: (4,), 32: (1,), 33: (1,), 64: (1,), 76: (7,), 77: (7,), 98: (1,), 116: (0,), 117: (0,), 118: (1,), 119: (3,), 124: (0,),
         144: (0,), 145: (0,), 146: (2,), 148: (1,), 156: (5,), 207: (0, 1, 2, 3, 4, 5), 213: (2,), 230: (0,), 279: (1,), 282: (2,), 283: (3,), 291: (7,), 292: (7,)}
CALLS = {14: 0, 15: 2, 16: 2}                                  # instruction -> which word is the kind; the label follows it
ENDS = {5, 11, 17}                                             # nothing runs on behind these
SETS, CLEARS, ASKS = {20, 22}, {21, 22}, {6, 7, 9, 10, 12, 13, 15, 16, 18, 19}
MEMBERS = {16389: 'Luneth', 16390: 'Arc', 16391: 'Refia', 16392: 'Ingus'}
GUESTS = {0: 'Cid', 1: 'Princess Sara', 2: 'Desch', 3: 'Gutsco', 4: 'Aria', 5: 'Prince Alus', 6: 'Doga', 7: 'Unei'}   # the number less 16393; named by the lines around guest_join
VEHICLES = {4: "Cid's airship", 6: 'Enterprise', 7: 'Enterprise, flying', 8: 'Nautilus', 9: 'Nautilus', 10: 'Invincible'}   # MEDIUM for 8; by the lines around place_vehicle
NOT_THERE = {('t01_03', 3202), ('t31_01', 3202), ('d21_01', 1116)}   # numbers of an older list: no table has them (the E3 showing, code nothing runs)
FOLDERS = {'d': 'MAP/DUNGEON', 't': 'MAP/TOWN', 's': 'MAP/SHOP', 'w': 'MAP/BATTLE'}
RIDES = 3                                                      # jump_if_riding: a vehicle is its number and 3
WALLS = {2: 'people in maps, the Enterprise at sea', 3: 'people on foot, the chocobo', 4: 'all on the ground and at sea', 5: 'all on the ground and at sea (2)',
         6: 'everything, airships too', 7: 'the camera'}         # bits of the walking ground; who asks for which: ov1 02121604 and the words at +148h
PLACES = {'x', 'y', 'z', 'dx', 'dy', 'dz', 'x1', 'y1', 'z1', 'x2', 'y2', 'z2', 'angle'}   # words of 32 bits that are 20.12: units of the map, degrees, shares
STATES = {1: 'KO', 2: 'stone', 3: 'toad', 4: 'silence', 5: 'small', 6: 'blind', 7: 'poison', 8: 'near death'}


class Script:
    """One .script file: entries [(number, start, body, end)], code [(place, number, words)], labels {hash: place}. `jumps`: which words of an instruction
    are places, for another game with the same form."""

    def __init__(self, d, ops, jumps=None):
        self.jumps = JUMPS if jumps is None else jumps
        if d[:4] != b'MHCS' or d[4:6] != b'\1\0': raise ValueError('not a script')
        self.ops, table = ops, struct.unpack_from('<I', d, 8)[0]
        self.number, n = struct.unpack_from('<2H', d, 12)
        self.entries = [struct.unpack_from('<I3i', d, 16 + 16 * i) for i in range(n)]
        self.code, p = [], 16 + 16 * n
        while p < table:
            if table - p < 4 and not any(d[p:table]): break    # up to the 4-byte bound of the labels
            q = p + 2
            op = struct.unpack_from('<H', d, p)[0]
            if op not in ops or op < 5 and not ops[op].get('idle'): raise ValueError('instruction %d at %d' % (op, p))
            words = []
            for c in ops[op]['reads']:
                if c == 's':
                    e = d.index(b'\0', q)
                    words.append(d[q:e].decode('ascii')); q = e + 1
                else:
                    size = {'h': 2, 'i': 4, 'b': 1}[c]
                    words.append(int.from_bytes(d[q:q + size], 'little', signed=c == 'i')); q += size
            if q > table: raise ValueError('an instruction runs into the labels at %d' % p)
            self.code.append((p, op, words)); p = q
        n = struct.unpack_from('<I', d, table)[0]
        if table + 4 + 8 * n != len(d): raise ValueError('bytes behind the labels')
        self.labels = dict(struct.unpack_from('<2I', d, table + 4 + 8 * i) for i in range(n))
        self.places = {p: k for k, (p, _, _) in enumerate(self.code)}

    def part(self, place):
        """The instructions that can run from a place: followed along jumps and the calls inside this file."""
        seen, todo = set(), [place]
        while todo:
            p = todo.pop()
            k = self.places.get(p)
            while k is not None and k < len(self.code) and self.code[k][0] not in seen:
                p, op, words = self.code[k]
                seen.add(p)
                todo += [words[i] for i in self.jumps.get(op, ())]
                if op in CALLS and words[CALLS[op]] != 2: todo.append(self.labels[words[CALLS[op] + 1] & 0xFFFFFFFF])
                if op in ENDS: break
                k += 1
        return [x for x in self.code if x[0] in seen]


class Ground:
    """The walking ground of a map (_col.mcl) or of a square of a world (third part of .flsc): corners in map units, faces
    [(three corners, attribute number, normal)], attributes (64 bits each). Raises unless its parts tile the file."""

    def __init__(self, d):
        kind, version, at, one = struct.unpack_from('<4s3I', d, 0)
        if (kind, version, at, one) != (b'MCL ', 0x500, 0x30, 1): raise ValueError('not a ground')
        box = struct.unpack_from('<8i', d, 0x10)
        self.low, self.high = tuple(v / 4096 for v in box[:3]), tuple(v / 4096 for v in box[4:7])
        faces, count, grid = struct.unpack_from('<3I', d, 0x48)
        self.cell, self.cells = tuple(v / 4096 for v in struct.unpack_from('<3i', d, 0x54)), struct.unpack_from('<3H', d, 0x60)
        corners, n, marks, kinds = struct.unpack_from('<4I', d, 0x68)
        if (corners, corners + 16 * n, faces + 24 * count, marks + 8 * kinds) != (0xB0, faces, marks, grid): raise ValueError('ground out of order')
        self.corners = [tuple(v / 4096 for v in struct.unpack_from('<3i', d, corners + 16 * i)) for i in range(n)]
        self.faces = []
        for i in range(count):
            w = struct.unpack_from('<4H4i', d, faces + 24 * i)
            self.faces.append((w[:3], w[3], tuple(v / 4096 for v in w[4:7])))
        self.kinds = [struct.unpack_from('<Q', d, marks + 8 * i)[0] for i in range(kinds)]
        total, end = self.cells[0] * self.cells[1] * self.cells[2], grid
        self.grid = []
        for i in range(total):
            a, k = struct.unpack_from('<2I', d, grid + 8 * i)
            self.grid.append(struct.unpack_from('<%dH' % k, d, a)); end = max(end, a + 2 * k, grid + 8 * total)
        if not end <= len(d) < end + 4 or any(d[end:]): raise ValueError('bytes behind the ground')

    @staticmethod
    def says(bits):
        """What an attribute says: {'floor', 'zone' 1-12 (which floor and ground of battle), 'battles' 1-5, 'exit' 1-12, 'stops' [who],
        'hop', 'sea battles', 'other' bits with no known meaning}. A face with several bits of a kind counts as the routines count it."""
        zone = [k - 7 for k in range(8, 20) if bits >> k & 1]                                        # ov1 02121298: the last bit found
        meet = [k - 19 for k in range(20, 25) if bits >> k & 1]                                      # ov1 02121240: the first
        out = [k - 24 for k in range(25, 37) if bits >> k & 1]                                       # ov1 0212B874
        return {'floor': bool(bits & 2), 'zone': zone[-1] if zone else None, 'battles': meet[0] if meet else None, 'exit': out[0] if out else None,
                'stops': [WALLS[k] for k in WALLS if bits >> k & 1], 'hop': bool(bits >> 36 & 1), 'sea battles': bool(bits >> 42 & 1),
                'other': bits & ~(0xFE | 0x1FFFFFFF00 | 1 << 42)}


def exits(part):
    """Part 0: 44 bytes an exit. The walking ground names an exit by its number, from 1."""
    if len(part) % 44: raise ValueError('exits')
    out = []
    for o in range(0, len(part), 44):
        x, y, z, facing = struct.unpack_from('<4i', part, o)
        to = part[o + 16:o + 32].split(b'\0')[0].decode('ascii')
        at, who, lock = struct.unpack_from('<3i', part, o + 32)
        out.append({'x': x, 'y': y, 'z': z, 'facing': facing, 'to': to, 'exit': at, 'who': who, 'lock': lock})
    return out


def parameters(parts):
    """The seven parts of a map's parameters; a square of a world has the first six only."""
    if [len(p) for p in parts[1:6]] != [48, 40, 6, 16, 30]: raise ValueError('parameters')
    song, flag, other = struct.unpack('<3h', parts[3])
    level, zero = struct.unpack_from('<2h', parts[4])
    return {'exits': exits(parts[0]), 'floors': struct.unpack_from('<12h', parts[1]), 'grounds': struct.unpack_from('<12h', parts[1], 24),
            'battles': [struct.unpack_from('<4h', parts[2], 8 * i) for i in range(5)], 'song': song, 'song_flag': flag, 'song_then': other,
            'level': level, 'level_high': zero, 'steps': struct.unpack_from('<3f', parts[4], 4), 'camera': struct.unpack('<15h', parts[5]),
            'last': parts[6] if len(parts) > 6 else b''}


class Maps:
    JUMPS = JUMPS                                              # another game with the same form has its own (ff4_nds_maps.py)

    def __init__(self, game):
        self.game = game if isinstance(game, F.Game) else F.Game(game)
        self.rom = self.game.rom
        with open(OPS, encoding='utf-8') as f: raw = json.load(f)['instructions']
        self.ops = {int(k): dict(zip(('name', 'reads', 'words', 'sure', 'routine', 'note'), v)) for k, v in raw.items()}
        for o in self.ops.values(): o['words'] = o['words'].split()
        self.by_name = {o['name']: k for k, o in self.ops.items() if o['name'] != 'invalid'}
        self.files = {n.rsplit('/', 1)[-1][:-7]: n for n in self.rom.ids if n.endswith('.script')}
        self._scripts, self._own, self._reached = {}, {}, {}

    # ---- files
    def names(self):
        return sorted(n for n in self.files if n != 'global')

    def script(self, name):
        if name not in self._scripts: self._scripts[name] = Script(self.rom.get(self.files[name]), self.ops)
        return self._scripts[name]

    def figures(self, name):
        """[{model, name, number, running, x, y, z, turn, scale}]"""
        path = self.files[name].replace('/SCRIPT/', '/HICH/').replace('.script', '.hich')
        d = self.rom.get(path)
        n = struct.unpack_from('<I', d, 0)[0]
        if len(d) != 4 + 72 * n: raise ValueError('figures of ' + name)
        out = []
        for i in range(n):
            w = struct.unpack_from('<i8x15i', d, 4 + 72 * i)
            label = d[8 + 72 * i:16 + 72 * i].split(b'\0')[0].decode('ascii')
            out.append({'model': w[0], 'name': label, 'number': w[1], 'running': w[2], 'zero': w[3], 'x': w[4], 'y': w[5], 'z': w[6],
                        'turn': (w[8], w[9], w[10]), 'scale': (w[12], w[13], w[14]), 'ones': (w[7], w[11], w[15])})
        return out

    def parameters(self, name):
        """The parameters of a map; None where it has none (the stages of battles, shops). A square of a world: f02_a3."""
        if name[0] == 'f':
            world, square = int(name[1:3]), name[4:6]
            i = int(square[0], 16) * self.world(world)[1] + int(square[1], 16)
            return parameters(F.archive(self.worlds(world)[i]))
        path = '%s/PARAMETER/%s.pak' % (FOLDERS.get(name[0]), name)
        return parameters(F.archive(self.rom.get(path))) if path in self.rom.ids else None

    def worlds(self, world):
        return F.archive(self.rom.get('MAP/FIELD/F%02d/f%02d.pak' % (world, world)))

    def profile(self, world):
        return self.rom.get('MAP/FIELD/F%02d/f%02d.stgprf' % (world, world))

    def world(self, world):
        """(columns, rows, what fills a square: 0 its own files, 1 and 2 the open sea) from the .stgprf of a world map: 28 bytes, then a byte a square, column by column."""
        d = self.profile(world)
        cols, rows = d[14], d[15]
        if len(d) != 28 + rows * cols: raise ValueError('world %d' % world)
        return cols, rows, d[28:]

    def middle(self, name):
        """Where the middle of a square lies in the coordinates of its world: (x, z). f01_63 is column 6, row 3; a square is 216 by 192
        units, and the one whose column and row stand at 2 and 3 of the .stgprf has 0, 0. The ground of a square laps 24 over its neighbours."""
        d = self.profile(int(name[1:3]))
        wide, high = struct.unpack_from('<2i', d, 20)
        return (int(name[4], 16) - d[2]) * wide / 4096, (int(name[5], 16) - d[3]) * high / 4096

    def ground(self, name):
        """The walking ground of a map or a square of a world, or None."""
        if self.square(name):
            d = self.rom.get('MAP/FIELD/F0%s/%s.flsc.lz' % (name[2], name)) if 'MAP/FIELD/F0%s/%s.flsc.lz' % (name[2], name) in self.rom.ids else None
            return Ground(F.archive(d)[2]) if d else None
        path = '%s/COLLISION/%s_col.mcl.lz' % (FOLDERS.get(name[0]), name)
        return Ground(self.rom.get(path)) if path in self.rom.ids else None

    def place(self, name):
        """(the name of the place, whether the map shows it itself): a map without one belongs to the first of its folder that has (t01_02 to Ur)."""
        if not hasattr(self, '_places'):
            self._places = {}
            for n, _, _, words in self.every('place_name'): self._places.setdefault(n, self.text(n, words[0]))
        if name in self._places: return self._places[name], True
        return next((self._places[n] for n in sorted(self._places) if n[:4] == name[:4]), ''), False

    def rare(self, name):
        """(battle, percent) of a map's .rmg, or None: asked before the zone's battles."""
        path = [n for n in self.rom.ids if n.rsplit('/', 1)[-1] == name + '.rmg']
        return struct.unpack('<2I', self.rom.get(path[0])) if path else None

    # ---- names
    def text(self, name, number):
        """A message as the map says it: from its own file, else from the permanent ones."""
        if name not in self._own:
            path = [n for n in self.game.message_files() if n == name + '.msd']
            self._own[name] = {n: t for n, a, b, t in F.messages(self.rom.get(path[0])) if n is not None} if path else {}
        own = self._own[name]
        return own.get(number, self.game.texts().get(number))

    def thing(self, number):
        return self.game.names().get(number)

    def battle(self, number, event):
        """The monsters of a battle as text."""
        rows = self.game.rows('event_monster_party_table' if event else 'monster_party_table')
        row = next((r for r in rows if struct.unpack_from('<h', r, 0)[0] == number), None)
        if row is None: return None
        names = self.game.monster_names()
        out = []
        for k in range(4):
            monster, least, below = struct.unpack_from('<hBB', row, 2 + 4 * k)
            if monster >= 0: out.append('%s x%s' % (names.get(monster, monster), least if below <= least + 1 else '%d-%d' % (least, below - 1)))
        return ', '.join(out)

    def said(self, name, op, words, marks):
        """One instruction as text; places in units of the map and angles in degrees (both 20.12 in the file)."""
        o, out = self.ops[op], []
        for key, v in zip(o['words'], words):
            i = len(out)
            if i in self.JUMPS.get(op, ()): out.append('%s=%s' % (key, marks.get(v, v)))
            elif op in CALLS and i == CALLS[op] + 1: out.append('global_%d' % self.shared(v) if words[CALLS[op]] == 2 else marks[self.label(name, 0, v)])
            elif key in ('member', 'fallen') and v in MEMBERS: out.append(MEMBERS[v])
            elif key == 'guest' and v - 16393 in GUESTS: out.append(GUESTS[v - 16393])
            elif key in PLACES and o['reads'][i] == 'i': out.append('%s=%g' % (key, round(v / 4096, 3)))
            else: out.append('%s=%s' % (key, v))
        line = '%s %s' % (o['name'], ' '.join(out))
        note = None
        if o['name'] in ('message', 'place_name'): note = self.text(name, words[1] if o['name'] == 'message' else words[0])
        elif o['name'] in ('give', 'take', 'jump_if_thing_used', 'jump_if_have'): note = self.thing(words[0])
        elif o['name'] == 'chest': note = '%s%s' % (self.thing(words[1]), '; guarded: %s' % self.battle(words[4], True) if words[4] else '')
        elif o['name'] == 'battle': note = self.battle(words[0], True)
        elif o['name'] == 'equip': note = ', '.join(str(self.thing(w)) for w in words[1:] if w)
        elif o['name'] in ('jump_unless_job', 'jump_unless_job_level'): note = 'job %d' % words[1]
        elif o['name'] in ('place_vehicle', 'jump_if_riding'): note = VEHICLES.get(words[0])
        return line.rstrip() + ('   ; ' + ' '.join(str(note).split()) if note else '')

    def label(self, name, kind, value):
        return self.script('global' if kind == 2 else name).labels[value & 0xFFFFFFFF]

    def shared(self, value):
        """The number of a routine of global.script: its place among the eighteen."""
        labels = self.script('global').labels
        return sorted(labels.values()).index(labels[value & 0xFFFFFFFF]) + 1

    def marks(self, name):
        """{place: name} of what jumps and calls of a file go to: L1, L2 ... and part_1 or global_1 ... for the labels."""
        s, marks = self.script(name), {}
        targets = {words[i] for _, op, words in s.code for i in self.JUMPS.get(op, ())}
        for k, p in enumerate(sorted(targets)): marks[p] = 'L%d' % (k + 1)
        places = sorted(s.labels.values())                                  # two labels can name one place: it takes the first's number, as shared() has it
        marks.update({p: ('global_%d' if name == 'global' else 'part_%d') % (places.index(p) + 1) for p in places})
        return marks

    def listing(self, name, number=None):
        """The scripts of a map as lines of text. A figure's script has the figure's number."""
        s = self.script(name)
        figures = {} if name == 'global' else {f['number']: f for f in self.figures(name)}
        marks = self.marks(name)
        starts = collections.defaultdict(list)
        for n, a, b, c in s.entries:
            f = figures.get(n)
            who = '' if f is None else ' (runs from the start)' if f['running'] else ' (%s at %d %d %d)' % (f['name'], f['x'], f['y'], f['z'])
            for where, at in (('start', a), ('body', b), ('end', c)):
                if at >= 0 and at in s.places: starts[at].append('== script %d%s: %s' % (n, who, where))
        keep = None
        if number is not None:
            keep = {p for n, a, b, c in s.entries if n == number for at in (a, b, c) if at >= 0 for p, _, _ in s.part(at)}
        out = []
        for p, op, words in s.code:
            if keep is not None and p not in keep: continue
            out += starts.get(p, [])
            if p in marks: out.append('%s:' % marks[p])
            out.append('  %5d  %s' % (p, self.said(name, op, words, marks)))
        return out

    # ---- questions over all maps
    def every(self, *names):
        """(map, script, place, words) of every use of the named instructions."""
        numbers = {self.by_name[n] for n in names}
        for name in ['global'] + self.names():
            for p, op, words in self.script(name).code:
                if op in numbers: yield name, op, p, words

    def owner(self, name, place):
        """The numbers of the scripts from which a place can be reached."""
        s = self.script(name)
        return [n for n, a, b, c in s.entries if any(at >= 0 and any(p == place for p, _, _ in s.part(at)) for at in (a, b, c))]

    def reached(self, name):
        """The places of the code that some stage of some script can come to. The rest is never run."""
        if name not in self._reached:
            s, out = self.script(name), set()
            for e in s.entries:
                for at in e[1:]:
                    if at >= 0 and at in s.places: out |= {p for p, _, _ in s.part(at)}
            self._reached[name] = out
        return self._reached[name]

    def flags(self, bank, number):
        out = []
        for name in ['global'] + self.names():
            for p, op, words in self.script(name).code:
                if op in SETS | CLEARS | ASKS and (2 if words[0] == 10 else words[0]) == (2 if bank == 10 else bank) and words[1] == number: out.append((name, p, self.ops[op]['name']))
        for name in self.names():
            q = self.parameters(name) if name[0] != 'f' else None
            if q is None or bank != 0: continue
            if q['song_flag'] == number: out.append((name, 0, 'song'))
            out += [(name, 0, 'lock of the exit to ' + e['to']) for e in q['exits'] if e['lock'] == number and number >= 800]
        return out

    def songs(self):
        """{song: [where]}: a map, a world (f01), or in brackets a map whose script starts it."""
        out = collections.defaultdict(list)

        def add(song, where):
            if song >= 0 and where not in out[song]: out[song].append(where)
        for name in self.names():
            q = self.parameters(name) if name[0] in 'dt' else None
            if q:
                add(q['song'], name)
                if q['song_flag'] >= 0: add(q['song_then'], name)
        for w in range(1, 5):
            for part in self.worlds(w): add(parameters(F.archive(part))['song'], 'f%02d' % w)
        for name, _op, _p, words in self.every('song', 'song_play', 'song_load'): add(words[0], '(%s)' % name)
        return dict(out)

    # ---- checks
    # what each of the nine marks of the story stands for: the script that brings the count to it (bank 0, 850 to 858)
    STAGES = range(850, 859)

    def stage(self, flags):
        """The program's own count of the story, 0 to 9: how many of the flags 850 to 858 of bank 0 are set (02119C78). It picks the parchment map."""
        return sum(f in flags for f in self.STAGES)

    def stages(self):
        """[(stage, map, script)]: the scripts that bring the story forward; each sets every mark up to its own."""
        found = collections.defaultdict(set)
        for n, op, p, w in self.every('set_flag'):
            if w[0] == 0 and w[1] in self.STAGES and p in self.reached(n): found[n, tuple(self.owner(n, p))].add(w[1])
        return sorted((max(f) - 849, n, s) for (n, s), f in found.items())

    def sheet(self, stage, world):
        """Which of the ten parchment maps a stage shows on the worlds f01 to f04: 3 once the whole Floating Continent is known, 9 under the sea (0211A254)."""
        if world == 4: return 9
        if world == 2 and stage < 6: return 4
        return max((min(stage, 4) if world == 1 else stage) - 1, 0)

    def spots(self):
        """{sheet: (picture, (x, z, width, depth), [(number, sign, x, z, flag, the place's name)])} of the ten parchment maps."""
        named = {}
        for n, op, p, w in self.every('set_flag'):
            if w[0] == 1 and 900 <= w[1] < 1000 and n[0] != 'f':
                name = ' '.join((self.place(n)[0] or '').split())
                if name: named.setdefault(w[1], name)
        out = {}
        for k in range(10):
            d = self.game.rom.file('ar%02d.area' % k)
            mark, count, picture = struct.unpack_from('<4sI16s', d)
            if mark != b'AREA': raise ValueError(k)
            rows = [struct.unpack_from('<5i', d, 0x28 + 20 * i) for i in range(count)]
            out[k] = picture.split(b'\0')[0].decode(), struct.unpack_from('<4i', d, 0x18), [(*r, named.get(r[4], '')) for r in rows]
        return out

    def smith(self):
        """(percent, [maps]): on coming to one of these maps, unless it is the one she was last looked for on, flag 981 of bank 0 is drawn: the Legendary Smith
        is there (02089794, locate_of_smith.dat)."""
        d = self.game.rom.file('locate_of_smith.dat')
        names = [d[i:i + 16].split(b'\0')[0].decode() for i in range(16, len(d), 16)]
        return d[0], names[:names.index('end')]

    def check(self):
        lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
        names, g = self.names(), self.game
        count = sum(len(self.script(n).code) for n in names + ['global'])
        ok('357 scripts read to their last byte', len(names) == 356, '%d instructions' % count)
        lost = [(n, p) for n in names + ['global'] for p, op, w in self.script(n).code for i in self.JUMPS.get(op, ()) if w[i] not in self.script(n).places]
        ok('every jump lands on an instruction', not lost, str(lost[:3]) if lost else '%d jumps' % sum(len(self.JUMPS.get(op, ())) for n in names for _, op, _ in self.script(n).code))
        calls = [(n, w[CALLS[op]], w[CALLS[op] + 1] & 0xFFFFFFFF) for n in names + ['global'] for _, op, w in self.script(n).code if op in CALLS]
        ok('every call finds its label', all(h in self.script('global' if k == 2 else n).labels for n, k, h in calls), '%d calls' % len(calls))
        ok('every label and every stage of a script is an instruction', all(p in self.script(n).places for n in names + ['global'] for p in self.script(n).labels.values())
           and all(at == -1 or at in self.script(n).places for n in names for e in self.script(n).entries for at in e[1:]), '')
        figures = {n: self.figures(n) for n in names}
        total = sum(len(f) for f in figures.values())
        ok('356 figure files read to their last byte; every figure has the script of its number, and every script a figure',
           all(sorted(f['number'] for f in figures[n]) == sorted(e[0] for e in self.script(n).entries) for n in names), '%d figures' % total)
        said = [(n, w[1] if op == 100 else w[0]) for n in names + ['global'] for _, op, w in self.script(n).code if op in (100, 221)]
        ok('every message a script names is there', all(self.text(n, m) is not None for n, m in said), '%d instructions, %d messages' % (len(said), len(set(said))))
        things = [(n, w[1] if o == 69 else w[0]) for n, o, _, w in self.every('give', 'take', 'chest', 'jump_if_thing_used', 'jump_if_have')]
        things += [(n, x) for n, _, _, w in self.every('equip') for x in w[1:] if x]
        ok('every thing a script gives, takes, asks for or puts on is there, but three of an older list', {t for t in things if not self.thing(t[1])} == NOT_THERE, '%d; not there: %s' % (len(things), ', '.join('%d in %s' % (b, a) for a, b in sorted(NOT_THERE))))
        boxes = [w for _, _, _, w in self.every('chest', 'chest_gil')]
        ok('no two boxes share a flag, but two in the two copies of one hall', [(f, [x[0] for x in b]) for f, b in self.shared_boxes()] == [(372, ['d16_05', 't24_10']), (373, ['d16_05', 't24_10'])], '%d boxes' % len(boxes))
        fights = [w[0] for _, _, _, w in self.every('battle')] + [w[4] for _, _, _, w in self.every('chest', 'chest_gil') if w[4]]
        ok('every battle a script starts is a row of event_monster_party_table', all(self.battle(b, True) for b in fights), '%d battles' % len(fights))
        known = set(self.files) | {'back_field_map', 'back_town_map', 'back_from_inv'}
        to = [w[0] for _, _, _, w in self.every('go_to_map', 'go_to_world', 'scene')]
        ok('every map a script goes to is there', all(t in known or self.square(t) for t in to), '%d' % len(to))
        inside = {n: self.parameters(n) for n in names if n[0] in 'dt'}
        missing = sorted(n for n, p in inside.items() if p is None)
        inside = {n: p for n, p in inside.items() if p is not None}
        gone = sorted({(n, e['to']) for n, p in inside.items() for e in p['exits'] if e['to'] and e['to'] not in known and not self.square(e['to'])})
        ok('336 maps have parameters; their exits lead to maps that are there', len(inside) == 336, 'without: %s; exits to maps that are not on the cartridge: %s' % (', '.join(missing), ', '.join('%s to %s' % x for x in gone) or 'none'))
        squares = [parameters(F.archive(p)) for w in range(1, 5) for p in self.worlds(w)]
        ok('849 squares of the four worlds have parameters', len(squares) == 849 and all(len(self.worlds(w)) == self.world(w)[0] * self.world(w)[1] for w in range(1, 5)), '')
        ways, extra, count = collections.Counter(), [], 0
        for n in names:
            floor = self.ground(n)
            if floor is None or self.square(n): continue
            count += 1
            if inside.get(n) is None: continue
            seen = {floor.says(floor.kinds[f[1]])['exit'] for f in floor.faces} - {None}
            there = set(range(1, len(inside[n]['exits']) + 1))
            ways[seen == there] += 1
            if seen - there: extra.append(n)
        ok('319 walking grounds tile their files; the exits they name are the exits of the map', count == 319 and ways == {True: 283, False: 31} and extra == ['d11_06'],
           'all of them in 283 maps, some only by scripts in 30, one too many in d11_06')
        sea = [Ground(F.archive(self.rom.get(n))[2]) for n in self.rom.ids if n.endswith('.flsc.lz')]
        ok('363 squares of the worlds have a walking ground', len(sea) == 363, '%d faces' % sum(len(x.faces) for x in sea))
        out = []
        for n in names:
            for e in inside[n]['exits'] if n in inside else ():
                if e['to'] and self.square(e['to']): out.append((n, e['to'], e['exit']))
        far = []
        for n, to, k in out:
            there, (x, z) = self.parameters(to)['exits'], self.middle(to)
            if not 0 < k <= len(there) or abs(there[k - 1]['x'] - x) > 156 or abs(there[k - 1]['z'] - z) > 144: far.append((n, to, k))
        ok('whoever comes out of a map onto a world stands on the square the exit names, but for three exits', len(out) == 80 and far == [('d20_01', 'f01_67', 3), ('t02_01', 'f01_64', 4), ('t04_01', 'f01_64', 4)],
           '%d exits; not so: %s' % (len(out), ', '.join('%s to %s, %d' % x for x in far)))
        odd = {k for x in sea for k in x.kinds if x.says(k)['other']} | {k for n in names for x in [self.ground(n)] if x for k in x.kinds if x.says(k)['other']}
        ok('attributes of the ground: every bit but one has a meaning', odd <= {1, 1 << 41} or not odd, 'left: %s' % ', '.join('%X' % k for k in sorted(odd)))
        rows = {struct.unpack_from('<h', r, 0)[0] for r in g.rows('monster_party_table')}
        met = [b for p in list(inside.values()) + squares for z in p['battles'] for b in z if b]
        ok('every battle met by chance is a row of monster_party_table', all(b in rows for b in met), '%d different of %d' % (len(set(met)), len(rows)))
        ok('in a zone the empty places stand behind the battles (the draw counts on it)', all(not any(z[k] == 0 and z[k + 1] for k in range(3)) for p in list(inside.values()) + squares for z in p['battles']), '')
        dead = sum(1 for n in names for p, op, w in self.script(n).code if op == 100 and p not in self.reached(n) and F.japanese(self.text(n, w[1])))
        live = sum(1 for n in names for p, op, w in self.script(n).code if op == 100 and p in self.reached(n) and F.japanese(self.text(n, w[1])))
        ok('the lines still in Japanese stand in code that is never run', (dead, live) == (1039, 149), '%d of %d instructions; %d in code that can be reached' % (dead, dead + live, live))
        joined = {w[0] - 16393 for _, _, _, w in self.every('guest_join')}
        fight = {struct.unpack_from('<h', r, 0)[0] for r in g.rows('npc_parameter')}
        ok('every guest who joins has a row of npc_parameter, but one: number 3', joined - fight == {3}, '')
        rare = {n: self.rare(n) for n in inside if self.rare(n)}
        ok('14 maps have a rare battle', len(rare) == 14 and all(b in rows for b, _ in rare.values()), ', '.join('%s %d (%d %%)' % (n, b, c) for n, (b, c) in sorted(rare.items())))
        spots = self.spots()
        flags = {n: {w[1] for _n, _o, _p, w in self.every('set_flag') if w[0] == 1} for n in (1,)}[1]
        ok('the parchment maps: ten pictures that are there, every place inside its piece of the world, every flag set by a script', all('%s.NCGR' % s[0] in g.rom.ids and all(s[1][0] <= r[2] < s[1][0] + s[1][2] and s[1][1] <= r[3] < s[1][1] + s[1][3] and r[4] in flags for r in s[2]) for s in spots.values()),
           '%d places' % len({r[0] for s in spots.values() for r in s[2]}))
        marks = self.stages()
        ok('nine marks of the story, each set by a script that can be reached', {s for s, _n, _k in marks} == set(range(1, 10)), ', '.join('%d %s' % (s, n) for s, n, _k in marks))
        percent, maps = self.smith()
        ok('the Legendary Smith comes to ten maps, and the scripts of all ten ask for her flag', (percent, len(maps)) == (20, 10) and {n for n, _p, what in self.flags(0, 981) if what.startswith('jump')} == set(maps), ', '.join(maps))
        return lines

    def square(self, name):
        """Whether a name is a square of a world map."""
        try: world, c, r = int(name[1:3]), int(name[4], 16), int(name[5], 16)
        except (ValueError, IndexError): return False
        if name[0] != 'f' or not 1 <= world <= 4 or len(name) != 6: return False
        cols, rows, _ = self.world(world)
        return c < cols and r < rows

    def boxes(self):
        """[(map, figure, thing or gil, is gil, flag, battle)]"""
        return [(n, w[0], w[1], op == 102, w[3], w[4]) for n, op, _, w in self.every('chest', 'chest_gil')]

    def shared_boxes(self):
        by = collections.defaultdict(set)
        for n, _, what, gil, flag, _ in self.boxes(): by[flag].add((n, what, gil))
        return sorted((flag, sorted(x)) for flag, x in by.items() if len(x) > 1)


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('game')
    for a in ('check', 'maps', 'chests', 'songs', 'spots', 'japanese'): p.add_argument('--' + a, action='store_true')
    p.add_argument('--map'); p.add_argument('--script'); p.add_argument('--number', type=int)
    p.add_argument('--says', type=int); p.add_argument('--find'); p.add_argument('--flag', nargs=2, type=int, metavar=('BANK', 'N'))
    a = p.parse_args()
    m = Maps(a.game)
    if a.check:
        bad = 0
        for what, yes, note in m.check():
            print('%s %s%s' % ('ok  ' if yes else 'FAIL', what, ' (%s)' % note if note else '')); bad += not yes
        sys.exit(bad != 0)
    if a.maps:
        for n in m.names():
            q = m.parameters(n) if n[0] != 'f' else None
            print('%-14s %3d scripts, %3d figures%s' % (n, len(m.script(n).entries), len(m.figures(n)),
                  '' if q is None else '; exits to %s; %s; song %d' % (', '.join(sorted({e['to'] for e in q['exits'] if e['to']})) or 'nowhere',
                  'battles %s' % ' '.join(str(b) for b in sorted({b for z in q['battles'] for b in z if b})) if any(map(any, q['battles'])) else 'no battles', q['song'])))
    if a.map:
        q = m.parameters(a.map)
        if a.map in m.files:
            for f in m.figures(a.map):
                print('figure %3d  %-6s at %5d %4d %5d  turned %4d%s' % (f['number'], f['name'] if not f['running'] else 'script', f['x'], f['y'], f['z'], f['turn'][1], ', runs from the start' if f['running'] else ''))
        if q:
            for i, e in enumerate(q['exits']):
                who = {1: '', 2: ', only the small', 4: ', only toads'}.get(e['who'], ', who %d' % e['who'])
                lock = ', locked until flag 0 %d' % e['lock'] if e['lock'] >= 800 else ', sound %d' % e['lock'] if e['lock'] >= 0 else ''
                print('exit %d to %s, its exit %d; who comes in by it stands at %d %d %d facing %d%s%s' % (i + 1, e['to'] or '(nowhere)', e['exit'], e['x'], e['y'], e['z'], e['facing'], who, lock))
            floor = m.ground(a.map)
            if floor:
                kinds = collections.Counter(floor.kinds[f[1]] for f in floor.faces)
                print('ground from %s to %s, %d faces:' % (' '.join('%g' % round(v, 1) for v in floor.low), ' '.join('%g' % round(v, 1) for v in floor.high), len(floor.faces)))
                for bits, n in kinds.most_common():
                    w = floor.says(bits); a_exit = w['exit'] and not w['hop']
                    print('  %4d %s' % (n, ', '.join((['floor'] if w['floor'] else []) + ['%s %d' % (k, w[k]) for k in ('zone', 'battles') if w[k]] + (['exit %d' % w['exit']] if a_exit else [])
                          + ['stops ' + k for k in w['stops']] + [k for k in ('hop', 'sea battles') if w[k]] + (['bits %X' % w['other']] if w['other'] else []))))
            for i, z in enumerate(q['battles']):
                for b in z:
                    if b: print('zone %d: battle %3d, %s' % (i + 1, b, m.battle(b, False)))
            if m.rare(a.map): print('rare battle %d, %d in 100: %s' % (m.rare(a.map) + (m.battle(m.rare(a.map)[0], False),)))
            print('floors %s; grounds of battle %s' % (list(q['floors']), list(q['grounds'])))
            print('song %d%s' % (q['song'], '; once flag 0 %d is set, song %d' % (q['song_flag'], q['song_then']) if q['song_flag'] >= 0 else ''))
            print('rate: level %d; frames of walking between two draws: %s' % (q['level'], ', '.join('%g' % x for x in q['steps'])))
    if a.script:
        print('\n'.join(m.listing(a.script, a.number)))
    if a.says is not None:
        for n, op, p, w in m.every('message', 'place_name'):
            if (w[1] if op == 100 else w[0]) == a.says: print('%s, script %s, at %d: %s' % (n, m.owner(n, p), p, m.text(n, a.says)))
    if a.flag:
        for n, p, what in m.flags(*a.flag): print('%-14s %5d  %-14s %s' % (n, p, what, 'script %s' % m.owner(n, p) if p else ''))
    if a.find:
        for n, op, p, w in m.every(a.find): print('%-14s %5d  %s' % (n, p, m.said(n, op, w, {x: x for x in m.script(n).places})))
    if a.chests:
        for n, f, what, gil, flag, battle in m.boxes():
            print('%-10s figure %2d  flag 1 %3d  %s%s' % (n, f, flag, '%d gil' % what if gil else m.thing(what), '; guarded by %s' % m.battle(battle, True) if battle else ''))
    if a.spots:
        for k, (picture, piece, rows) in m.spots().items():
            print('sheet %d: %s, %d %d to %d %d' % (k, picture, piece[0], piece[1], piece[0] + piece[2], piece[1] + piece[3]))
            for number, sign, x, z, flag, name in rows: print('  %2d %-24s sign %2d at %5d %5d, flag 1 %d' % (number, name, sign, x, z, flag))
        for s, n, script in m.stages(): print('stage %d: %s %s, script %s' % (s, n, ' '.join((m.place(n)[0] or '').split()), script))
        percent, maps = m.smith()
        print('the Legendary Smith, %d in 100: %s' % (percent, ', '.join('%s %s' % (n, ' '.join((m.place(n)[0] or '').split())) for n in maps)))
    if a.songs:
        for song, where in sorted(m.songs().items()): print('%3d  %s' % (song, ', '.join(where)))
    if a.japanese:
        hits = collections.Counter(); told = set()
        for n, op, p, w in m.every('message', 'place_name'):
            t = m.text(n, w[1] if op == 100 else w[0])
            if F.japanese(t): hits[n, p in m.reached(n)] += 1; told.add((n, w[1] if op == 100 else w[0]))
        for n in sorted({n for n, _ in hits}): print('%-14s %3d behind an end, never run; %3d in code that can be reached' % (n, hits[n, False], hits[n, True]))
        print('%d lines still in Japanese are named by scripts; %d instructions say one in code that nothing reaches, %d in code that can be reached' %
              (len(told), sum(c for (n, r), c in hits.items() if not r), sum(c for (n, r), c in hits.items() if r)))


if __name__ == '__main__':
    main()
