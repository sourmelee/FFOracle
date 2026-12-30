#!/usr/bin/env python3
"""Read Final Fantasy VII for PlayStation (USA, SCUS-94163, 94164, 94165): files, programs, tables, texts, battles and their scripts.

  python3 -B tools/ff7_psx.py DISC --check                     # every section, table, text and battle script must come out even
  python3 -B tools/ff7_psx.py DISC --files | --file INIT/KERNEL.BIN OUT
  python3 -B tools/ff7_psx.py DISC --program BATTLE/BATTLE.X OUT   # an unpacked program; prints where it is loaded
  python3 -B tools/ff7_psx.py DISC --tables                    # tables with place, record and count
  python3 -B tools/ff7_psx.py DISC --table attacks --row 27    # one record, fields named by the schema
  python3 -B tools/ff7_psx.py DISC --names items               # every name of a kind
  python3 -B tools/ff7_psx.py DISC --battle 300                # a battle: monsters, places, scripts in words
  python3 -B tools/ff7_psx.py DISC --monster 19                # a monster with its attacks and scripts
  python3 -B tools/ff7_psx.py DISC --character 0                  # scripts of a character in battle

DISC is a .chd of any of the three discs, or a folder with the files of one. Tables: schemas/ff7_psx.json. The three discs hold
the same files but for films, the program's name, one field picture and, on the third, SNOVA. Evidence: docs/games/ff7-psx.md.
Read-only; prints short records of your own file (clean-room rule).
"""
import argparse, bisect, json, os, struct, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); TOP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import chd
import ff7_ai

u8 = lambda b, p: b[p]
u16 = lambda b, p: b[p] | b[p + 1] << 8
s16 = lambda b, p: (u16(b, p) ^ 0x8000) - 0x8000
u32 = lambda b, p: struct.unpack_from('<I', b, p)[0]
#: programs that come in while the game runs -> address. The main program starts at 80010000
PROGRAMS = {'BATTLE/BATTLE.X': 0x800A0000, 'BATTLE/BROM.X': 0x800A0000, 'BATTLE/BATINI.X': 0x801B0000, 'BATTLE/BATRES.X': 0x801B0000, 'FIELD/FIELD.BIN': 0x800A0000,
            'WORLD/WORLD.BIN': 0x800A0000, 'MINI/CHOCOBO.BIN': 0x800A0000, 'MINI/CONDOR.BIN': 0x800A0000, 'MINI/HIGHWAY.BIN': 0x800A0000, 'MINI/JET.BIN': 0x800A0000,
            'MINI/SNOBO.BIN': 0x800A0000, 'MINI/SNOBO2.BIN': 0x800A0000, 'MINI/SUBMAR.BIN': 0x800A0000}
MENUS = 0x801D0000                                       # MENU/*.MNU, not packed
#: sections 9 to 26 of KERNEL.BIN
TEXTS = ('command_help', 'magic_help', 'item_help', 'weapon_help', 'armour_help', 'accessory_help', 'materia_help', 'key_item_help', 'command_names', 'magic_names', 'item_names',
         'weapon_names', 'armour_names', 'accessory_names', 'materia_names', 'key_item_names', 'battle_text', 'summon_attack_names')
NAMES = {'commands': 'command_names', 'attacks': 'magic_names', 'items': 'item_names', 'weapons': 'weapon_names', 'armour': 'armour_names', 'accessories': 'accessory_names',
         'materia': 'materia_names', 'key_items': 'key_item_names'}
CHARACTERS = ('Cloud', 'Barret', 'Tifa', 'Aeris', 'Red XIII', 'Yuffie', 'Cait Sith', 'Vincent', 'Cid', 'Young Cloud', 'Sephiroth')
#: codes of a text; letters are the Macintosh character set, moved down by 32
CODES = {0xE0: '\u2003', 0xE1: '    ', 0xE2: ', ', 0xE3: '."', 0xE4: '\u2026"', 0xE7: '\n', 0xE8: '\f', **{0xEA + i: '{%s}' % n for i, n in enumerate(CHARACTERS[:9])},
         0xF3: '{character 1}', 0xF4: '{character 2}', 0xF5: '{character 3}', 0xF6: '\u25cb', 0xF7: '\u25b3', 0xF8: '\u25a1', 0xF9: '\u00d7'}
#: codes that a battle text takes a number for (two bytes behind each)
BATTLE_CODES = {0xEA: '{who}', 0xEB: '{item}', 0xEC: '{number}', 0xED: '{target}', 0xEE: '{attack}', 0xEF: '{special}', 0xF0: '{element}'}


def lzs(b, p=0, size=None):
    """LZSS as all .LZS files have it: length of the packed bytes, then groups of eight; a window of 4096 that begins at FEE."""
    n = u32(b, p) if size is None else size
    p += 4 if size is None else 0
    end, out = p + n, bytearray()
    while p < end:
        flags = b[p]; p += 1
        for k in range(8):
            if p >= end: break
            if flags >> k & 1:
                out.append(b[p]); p += 1; continue
            lo, hi = b[p], b[p + 1]; p += 2
            at, count = lo | (hi & 0xF0) << 4, (hi & 15) + 3
            at = len(out) - ((len(out) - 18 - at) & 0xFFF or 4096)      # the place being written still holds the byte of a window ago (met only behind the hole in TUNNEL_6.MIM)
            if at < 0:                                    # before the first byte the window holds zeros
                take = min(count, -at); out += bytes(take); at += take; count -= take
            if at + count <= len(out): out += out[at:at + count]
            else:
                for i in range(count): out.append(out[at + i])
    return bytes(out)


def unzip(b, p=0):
    """(bytes, place behind) of a gzip stream."""
    z = zlib.decompressobj(31); out = z.decompress(b[p:])
    return out, len(b) - len(z.unused_data)


def data(name):
    with open(os.path.join(TOP, name), encoding='utf-8') as f: return json.load(f)


def letters(b, p, end=None, battle=False, packed=False):
    """(text, place behind) of a text up to FF. ``packed``: F9 repeats bytes that came before, as in the kernel."""
    out = []; end = len(b) if end is None else end
    while p < end:
        c = b[p]; p += 1
        if c == 0xFF: break
        if packed and c == 0xF9:
            q = b[p]; at = p - 2 - (q & 63); p += 1
            out.append(letters(b, at, at + (q >> 6) * 2 + 4)[0]); continue
        if packed and c == 0xF8: p += 1; continue           # colour of the window that shows it: 2 for limits (80026F44)
        if battle and c in BATTLE_CODES:
            out.append(BATTLE_CODES[c]); p += 2; continue
        if c < 0xE0: out.append(bytes([c + 32 & 255]).decode('mac_roman') if c < 0x5F or 0x60 <= c else ' ')
        elif c == 0xFE:
            k = b[p]; p += 1
            if k == 0xDD: out.append('{wait %d}' % u16(b, p)); p += 2
            elif k == 0xE2: out.append('{memory %d %d}' % (u16(b, p), u16(b, p + 2))); p += 4
            else: out.append({0xDC: '{button}', 0xDE: '{number}', 0xDF: '{hex}', 0xE0: '{flows on}', 0xE1: '{number right}', 0xE9: '{even width}', 0xDA: '{blinks}', 0xDB: '{rainbow}'}.get(k)
                            or ('{%s}' % ('grey', 'blue', 'red', 'purple', 'green', 'cyan', 'yellow', 'white')[k - 0xD2] if 0xD2 <= k <= 0xD9 else '{FE %02X}' % k))
        else: out.append(CODES.get(c, '{%02X}' % c))
    return ''.join(out), p


class Folder:
    """The files of a disc in a folder."""
    def __init__(self, path):
        self.root = path; self.sizes = {}
        for at, _dirs, files in os.walk(path):
            for f in files:
                q = os.path.join(at, f); self.sizes[os.path.relpath(q, path).replace(os.sep, '/')] = os.path.getsize(q)

        if 'PLACES.TXT' in self.sizes:                                                                # a line "place name" for each file: programs that ask for places of the disc can run then
            self.at = {n: (int(l), self.sizes.get(n, 0)) for l, _s, n in (x.partition(' ') for x in self.read('PLACES.TXT').decode().split('\n') if x)}; self.disc = Placed(self)

    def read(self, name):
        with open(os.path.join(self.root, name), 'rb') as f: return f.read()


class Placed:
    """Reads a folder's files by their places on the disc."""
    def __init__(self, folder): self.folder = folder; self.starts = sorted((l, n) for n, (l, _s) in folder.at.items())

    def read(self, sector, n):
        k = bisect.bisect(self.starts, (sector, '\x7f')) - 1; at, name = self.starts[k]; p = 2048 * (sector - at); out = self.folder.read(name)[p:p + n]
        if p >= 2048 * (self.folder.sizes[name] + 2047 >> 11): raise ValueError('no file at place %d' % sector)
        return out + bytes(n - len(out))


class Image:
    """A .chd of a disc."""
    def __init__(self, path):
        self.disc = chd.Chd(path); self.at = {n: (l, s) for n, l, s in chd.iso(self.disc)[1]}; self.sizes = {n: s for n, (_l, s) in self.at.items()}

    def read(self, name): return self.disc.read(*self.at[name])


class Game:
    def __init__(self, path):
        self.files = Folder(path) if os.path.isdir(path) else Image(path)
        self.sizes = self.files.sizes
        self.boot = next((n for n in ('SCUS_941.63', 'SCUS_941.64', 'SCUS_941.65') if n in self.sizes), None)
        if self.boot is None or 'INIT/KERNEL.BIN' not in self.sizes: raise ValueError('not a disc of Final Fantasy VII for PlayStation (USA)')
        self.disc = int(self.boot[-1]) - 2; self.schema = data('schemas/ff7_psx.json'); self._kept = {}

    def kept(self, key, make, last=0):
        """What ``make`` returned the first time. ``last``: only so many of this kind (first word of the key) stay, those used last."""
        store = self._kept.setdefault(('last', key.partition(' ')[0]), {}) if last else self._kept
        if key in store:
            if last: store[key] = store.pop(key)
        else:
            store[key] = make()
            while last and len(store) > last: store.pop(next(iter(store)))
        return store[key]

    def read(self, name): return self.files.read(name)

    def file(self, name):
        """A file, unpacked if it is an .LZS."""
        return self.kept('file ' + name, lambda: lzs(self.read(name)) if name.endswith(('.LZS', '.DAT', '.MIM', '.BSX', '.BCX', '.TDB', '.TXZ', '.BSZ', '.TIZ')) and name.count('/') and
                         u32(self.read(name), 0) + 4 == self.sizes[name] else self.read(name), last=48)

    # -- programs ---------------------------------------------------------------------------------
    @property
    def main(self): return self.kept('main', lambda: self.read(self.boot)[0x800:])

    def program(self, name):
        """(address, bytes, bytes that are cleared behind it) of a program that is loaded later."""
        def make():
            b = self.read(name)
            if name.endswith('.MNU'): return MENUS, b, 0
            out, _end = unzip(b, 8)
            if len(out) != u32(b, 0): raise ValueError('%s: %d bytes, not %d' % (name, len(out), u32(b, 0)))
            return PROGRAMS[name], out, u32(b, 4)
        return self.kept('program ' + name, make)

    def at(self, address, count, name=None):
        """Bytes of a program by address: the main one, or the named one."""
        base, b = (0x80010000, self.main) if name is None else self.program(name)[:2]
        return b[address - base:address - base + count]

    # -- tables -----------------------------------------------------------------------------------
    @property
    def kernel(self):
        """The 27 sections of INIT/KERNEL.BIN: packed length, length, kind, then a gzip stream (800148B4 ff.)."""
        def make():
            b = self.read('INIT/KERNEL.BIN'); p = 0; out = []
            while u16(b, p):
                part, end = unzip(b[:p + 6 + u16(b, p)], p + 6)
                if len(part) != u16(b, p + 2) or end != p + 6 + u16(b, p) or u16(b, p + 4) != min(len(out), 9): raise ValueError('kernel section %d' % len(out))
                out.append(part); p = end
            return out
        return self.kept('kernel', make)

    def table(self, name):
        """(bytes, place, record, count) of a table of the schema."""
        t = self.schema['tables'][name]; w = t['where']
        if 'kernel' in w: b, at = self.kernel[w['kernel']], int(w['at'], 16)
        elif 'program' in w: base, b, _bss = self.program(w['program']); at = int(w['address'], 16) - base
        else: b, at = self.main, int(w['address'], 16) - 0x80010000
        return b, at, t['record'], t['count']

    def row(self, name, i):
        b, at, size, count = self.table(name)
        if not 0 <= i < count: raise IndexError('%s has %d records' % (name, count))
        return b[at + size * i:at + size * (i + 1)]

    @staticmethod
    def number(raw, f):
        kind, _x, n = f['type'].partition('*'); size = int(kind[1:]) // 8; v = [int.from_bytes(raw[f['at'] + size * k:f['at'] + size * (k + 1)], 'little', signed=kind[0] == 's') for k in range(int(n or 1))]
        return v if n else v[0]

    def split(self, raw, fields): return {f['name']: self.number(raw, f) for f in fields}

    def fields(self, name, i): return self.split(self.row(name, i), self.schema['tables'][name]['fields'])

    LIMITS = 'MENU/LIMTMENU.MNU', 0x1324, 128             # records like the attacks for the limits, number 128 up

    def limit(self, i):
        """Record of a limit of a character (0 to 127; its name is attack 128 + i)."""
        f, at, _n = self.LIMITS; return self.split(self.read(f)[at + 28 * i:at + 28 * i + 28], self.schema['tables']['attacks']['fields'])

    def bits(self, kind, v, zero=False):
        names = self.schema['bitsets'][kind]
        return ', '.join(n or 'bit %d' % i for i, n in enumerate(names) if (v >> i & 1) != zero and (n or not zero))

    # -- texts ------------------------------------------------------------------------------------
    def texts(self, name):
        """A list of texts of the kernel: a table of places, then the texts."""
        def make():
            b = self.kernel[9 + TEXTS.index(name)]; n = u16(b, 0) // 2
            return [letters(b, u16(b, 2 * i), battle=name == 'battle_text', packed=True)[0] for i in range(n)]
        return self.kept('text ' + name, make)

    def names(self, kind):
        if kind == 'characters': return list(CHARACTERS)
        if kind == 'monsters': return [m['name'] if m else '' for m in (self.monster(i) for i in range(self.MONSTERS))]
        if kind == 'all_items':                          # one row of numbers for all: items, weapons, armour, accessories
            return self.names('items') + self.names('weapons') + self.names('armour') + self.names('accessories')
        out = list(self.texts(NAMES[kind]))
        return out

    # -- battles ----------------------------------------------------------------------------------
    BATTLES, MONSTERS = 1024, 512

    @property
    def scenes(self):
        """256 groups of 7,808 bytes: 33 blocks of 8 KiB, each with 16 places (FFFFFFFF none) of gzip streams."""
        def make():
            b = self.read('BATTLE/SCENE.BIN'); out = []; self.first_scene = []
            for block in range(0, len(b), 0x2000):
                self.first_scene.append(len(out))
                for k in range(16):
                    at = u32(b, block + 4 * k)
                    if at != 0xFFFFFFFF: out.append(unzip(b[block:block + 0x2000], 4 * at)[0])
            return out
        return self.kept('scenes', make)

    def part(self, scene, name, i=0):
        """Record ``i`` of a part of a scene, fields named by the schema."""
        t = self.schema['scene'][name]; at = int(t['at'], 16) + t['record'] * i
        return self.split(self.scenes[scene][at:at + t['record']], t['fields'])

    def battle(self, number):
        """A battle: number = scene x 4 + 0 to 3."""
        s, k = divmod(number, 4)
        places = [p for p in (self.part(s, 'places', 6 * k + i) for i in range(6)) if p['monster'] != 0xFFFF]
        return {'number': number, 'scene': s, 'setup': self.part(s, 'setups', k), 'cameras': [self.part(s, 'cameras', 3 * k + i) for i in range(3)], 'places': places}

    def _where(self):
        """monster number -> (scene, place 0 to 2) of its record; the scenes that have it"""
        def make():
            out = {}
            for s, b in enumerate(self.scenes):
                for k in range(3):
                    m = u16(b, 2 * k)
                    if m != 0xFFFF: out.setdefault(m, []).append((s, k))
            return out
        return self.kept('where', make)

    def monster(self, i):
        """Record of a monster from the first scene that has it, with its name, the scenes, and its scripts' place."""
        found = self._where().get(i)
        if not found: return None
        s, k = found[0]; m = self.part(s, 'monsters', k); at = 0x298 + 184 * k; name = letters(self.scenes[s], at, at + 32)[0]
        return {'number': i, 'name': name, 'scene': s, 'place': k, 'scenes': [x for x, _k in found], **m}

    def attacks_of(self, scene):
        """Own attacks of a scene: {number: (name, record)}."""
        b = self.scenes[scene]; out = {}
        for k in range(32):
            n = u16(b, 0x840 + 2 * k)
            if n != 0xFFFF: out[n] = letters(b, 0x880 + 32 * k, 0x8A0 + 32 * k)[0], self.split(b[0x4C0 + 28 * k:0x4DC + 28 * k], self.schema['tables']['attacks']['fields'])
        return out

    def attack_name(self, n, scene=None):
        if n < 128:
            names = self.names('attacks'); return names[n] if n < 128 else ''
        own = self.attacks_of(scene) if scene is not None else {}
        return own[n][0] if n in own else ''

    # -- scripts ----------------------------------------------------------------------------------
    def scripts(self, block, count):
        """Scripts of ``count`` owners in a block: a table of places, for each owner 16 places and the scripts. [{event: (start, bytes)} or None]"""
        out = []; starts = [u16(block, 2 * i) for i in range(count)]
        for i, at in enumerate(starts):
            if at == 0xFFFF: out.append(None); continue
            end = min([x for x in starts if x != 0xFFFF and x > at], default=len(block)); entries = [u16(block, at + 2 * k) for k in range(16)]; mine = {}
            for k, e in enumerate(entries):
                if e != 0xFFFF: mine[k] = at + e, block[at + e:min([at + x for x in entries if x != 0xFFFF and x > e], default=end)]
            out.append(mine)
        return out

    def monster_scripts(self, scene): return self.scripts(self.scenes[scene][0xE80:], 3)

    def battle_scripts(self, scene): return self.scripts(self.scenes[scene][0xC80:0xE80], 4)

    def character_scripts(self): return self.scripts(self.kernel[2][0x61C:0xE1C], 12)

    def script_words(self, raw, scene=None):
        """Lines of a battle script."""
        return ff7_ai.words(raw, attack=lambda n: self.attack_name(n, scene), monster=lambda n: (self.monster(n) or {}).get('name', ''))


def check(g):
    ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    k = g.kernel
    say(len(k) == 27, '27 sections of the kernel, each as long as it says')
    for name in PROGRAMS: g.program(name)
    say(True, '%d packed programs, each as long as it says' % len(PROGRAMS))
    n = 0
    for name in TEXTS: n += len(g.texts(name))
    say(all(not any(ord(c) > 0xFFF0 for c in t) for name in TEXTS for t in g.texts(name)), '%d texts of the kernel' % n)
    used = {}
    for name, t in g.schema['tables'].items():
        b, at, size, count = g.table(name)
        if at + size * count > len(b): say(False, name)
        if 'kernel' in t['where']: used.setdefault(t['where']['kernel'], []).append((at, at + size * count))
        named = sum(int(f['type'].partition('*')[2] or 1) * int(f['type'].partition('*')[0][1:]) // 8 for f in t['fields'])
        if named > size: say(False, name + ': fields longer than the record')
    for s, spans in sorted(used.items()):
        spans.sort(); gaps = [(a, b) for (_x, a), (b, _y) in zip([(0, 0)] + spans, spans + [(len(k[s]), 0)]) if a != b]
        say(not gaps, 'section %d of the kernel is covered by its tables%s' % (s, '' if not gaps else ', but for ' + ' '.join('%X-%X' % q for q in gaps)))
    say(len(g.scenes) == 256 and all(len(s) == 7808 for s in g.scenes), '256 groups of battles of 7,808 bytes')
    table = k[2][0xF1C:0xF5C]
    say(list(table[:len(g.first_scene)]) == g.first_scene, 'the kernel names the first group of each of the %d blocks' % len(g.first_scene))
    same = sum(len({g.scenes[s][0x298 + 184 * p:0x350 + 184 * p] for s, p in v}) == 1 for v in g._where().values())
    say(same == len(g._where()), '%d monsters; %d have one and the same record wherever they stand' % (len(g._where()), same))
    count = bad = 0; ops = {}
    for s in range(256):
        for owner in g.monster_scripts(s) + g.battle_scripts(s):
            for _k, (_at, raw) in (owner or {}).items():
                count += 1; end = ff7_ai.length(raw, ops); bad += end is None or any(raw[end:].strip(b'\xff\0'))
    for owner in g.character_scripts():
        for _k, (_at, raw) in (owner or {}).items(): count += 1; end = ff7_ai.length(raw, ops); bad += end is None or any(raw[end:].strip(b'\xff\0'))
    say(not bad, '%d battle scripts of monsters, battles and characters end where the next begins; %d kinds of commands (%d do not)' % (count, len(ops), bad))
    return ok


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('disc')
    for x in ('check', 'files', 'tables'): A.add_argument('--' + x, action='store_true')
    A.add_argument('--file', nargs=2, metavar=('NAME', 'OUT')); A.add_argument('--program', nargs=2, metavar=('NAME', 'OUT'))
    A.add_argument('--table'); A.add_argument('--names')
    for x in ('row', 'battle', 'monster', 'character'): A.add_argument('--' + x, type=int)
    a = A.parse_args(); g = Game(a.disc)
    if a.check: sys.exit(not check(g))
    if a.files:
        for n, s in sorted(g.sizes.items()): print('%9d  %s' % (s, n))
    if a.file:
        with open(a.file[1], 'wb') as f: f.write(g.file(a.file[0]))
    if a.program:
        base, b, bss = g.program(a.program[0]); print('%08X, %d bytes, %d cleared behind' % (base, len(b), bss))
        with open(a.program[1], 'wb') as f: f.write(b)
    if a.tables:
        for n, t in g.schema['tables'].items(): print('%-22s %-40s %4d x %d' % (n, ' '.join('%s %s' % q for q in t['where'].items()), t['count'], t['record']))
    if a.names:
        for i, n in enumerate(g.names(a.names)):
            if n: print('%4d  %s' % (i, n))
    if a.table:
        t = g.schema['tables'][a.table]
        for i in range(t['count']) if a.row is None else [a.row]:
            r = g.fields(a.table, i); print(i, '; '.join('%s %s' % (f['name'], ('%s (%s)' % (r[f['name']], g.bits(f['bits'], r[f['name']], f.get('zero', False)))) if 'bits' in f else r[f['name']]) for f in t['fields']))
    if a.monster is not None:
        m = g.monster(a.monster); print('\n'.join('%-20s %s' % (k, ([(x, g.attack_name(x, m['scene'])) for x in v if x != 0xFFFF] if k == 'attacks' else v)) for k, v in m.items()))
        for e, (at, raw) in (g.monster_scripts(m['scene'])[m['place']] or {}).items(): print('\n' + ff7_ai.EVENTS[e]); print('\n'.join(g.script_words(raw, m['scene'])))
    if a.character is not None:
        for e, (at, raw) in (g.character_scripts()[a.character] or {}).items(): print('\n' + ff7_ai.EVENTS[e]); print('\n'.join(g.script_words(raw)))
    if a.battle is not None:
        b = g.battle(a.battle)
        for k, v in b.items():
            if k == 'places':
                for p in v: print('  %-20s %s' % (g.monster(p['monster'])['name'], p))
            else: print('%-9s %s' % (k, v))
        for e, (at, raw) in (g.battle_scripts(b['scene'])[a.battle % 4] or {}).items(): print('\n' + ff7_ai.EVENTS[e]); print('\n'.join(g.script_words(raw, b['scene'])))


if __name__ == '__main__': main()
