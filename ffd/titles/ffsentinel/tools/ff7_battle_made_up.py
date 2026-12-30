#!/usr/bin/env python3
"""Battles of no game for the made-up module of Final Fantasy VII's rules (docs/modules/example): what `ff7_module_tables.py --made-up` adds for the providers ff7-battle and ff7-ai,
and a Game (ff7_psx.py) that has the numbers of such a module in place of the disc's, so that the game's own battle program can fight with them (ff7_battle_bench.py --module).

Every number is drawn by lot. What is not: which numbers name a rule at all (the program knows no others), and the shape of a table. The scripts are written here, in the language of ff7_ai.py.
"""
import gzip, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_ai, ff7_psx as F

BEASTS, OWN, BATTLES, THINGS = 6, 14, 8, 16                                    # rows of monsters, of their attacks, of battles, of items
#: numbers that name a rule of damage, more often those a game uses more often | HIGH: the kernel's and the scenes' tables, 800A9018
RULES = (17,) * 8 + (34,) * 8 + (35, 35, 36, 36, 37, 38, 0, 0, 80, 80, 177, 131, 71, 71, 55, 8, 96, 97, 104, 105)
RULES_OF_BEASTS = (17,) * 8 + (34,) * 6 + (0, 0, 35, 36, 37, 38, 80, 131, 177, 106, 107, 108, 109)
RULES_OF_WEAPONS = (17,) * 6 + tuple(range(160, 169))
AIMS = (3, 3, 3, 7, 7, 15, 15, 23, 19, 1, 5, 13, 21, 0, 151)
AIMS_OF_BEASTS = (3, 3, 3, 3, 7, 11, 15, 1, 5, 0)
SPECIAL = (65535, 65535, 65535, 65533, 65023, 65021, 65407, 65534, 65279, 65519, 65503, 57343, 65487, 64509)      # a bit that is clear holds
EXTRA = {'attacks': (0, 1, 5, 8, 24), 'limits': (0, 0, 3, 8, 19, 20, 24), 'items': (0, 5)}      # what a deed does besides, for the tables where a game has it


def attack(r, own=False, table='attacks'):
    """The columns of a record of an attack that a battle reads."""
    turns = r.choice((255, 255, 255, 63, 63, 127, 191, r.randrange(1, 64), 64 + r.randrange(1, 64))); rule = r.choice(RULES_OF_BEASTS if own else RULES)
    statuses = sum(1 << b for b in r.sample([2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 21, 23, 25, 26, 27], r.randrange(1, 4)))
    return {'hit': r.choice((255, 100, 100, r.randrange(30, 130))), 'mp': r.choice((0, r.randrange(1, 40))), 'targets': r.choice(AIMS_OF_BEASTS if own else AIMS), 'show': r.randrange(128) if r.random() < .7 else 255, 'damage_rule': rule,
            'power': r.choice((0, 255)) if r.random() < .05 else r.randrange(1, 40), 'shown_condition': 255, 'status_change': turns, 'extra': 255 if own or r.random() < .8 else r.choice(EXTRA[table]), 'extra_value': r.randrange(1, 40),
            'statuses': statuses if turns != 255 or r.random() < .1 else F.u32(b'\xFF' * 4, 0), 'elements': r.choice((0, 0, 1 << r.randrange(16), 1 << r.randrange(16) | 1 << r.randrange(9))), 'special': r.choice(SPECIAL)}


# -- scripts -----------------------------------------------------------------------------------------------------
ITSELF, TARGETS, OTHERS, FRIENDS = 0x2060, 0x2070, 0x20A0, 0x2080
HP, MOST_HP, LAST_WHO, MP, DEFENCE, STATUS_BASE = 0x4160, 0x4180, 0x40E0, 0x4140, 0x4100, 0x4000


class Script:
    """Puts a script together; a jump is given what it jumps over."""
    def __init__(self): self.b = bytearray()
    def put(self, *x): self.b += bytes(x); return self
    def number(self, n): return self.put(0x60, n) if n < 256 else self.put(0x61, n & 255, n >> 8) if n < 65536 else self.put(0x62, n & 255, n >> 8 & 255, n >> 16)
    def read(self, place, width=2): return self.put(width, place & 255, place >> 8)
    def name(self, place, width=2): return self.put(0x10 | width, place & 255, place >> 8)
    def let(self, place, width, value): self.name(place, width); value(self); return self.put(0x90)
    def when(self, condition, then, otherwise=None):
        condition(self); at = len(self.b); self.put(0x70, 0, 0); then(self)
        if otherwise: over = len(self.b); self.put(0x72, 0, 0)
        self.b[at + 1:at + 3] = struct.pack('<H', len(self.b))
        if otherwise: otherwise(self); self.b[over + 1:over + 3] = struct.pack('<H', len(self.b))
        return self
    def one_of(self, who): return self.let(TARGETS, 2, lambda s: s.read(who).put(0x82))
    def of(self, who, place, width): return self.read(who).read(place, width).put(0x80)
    def act(self, what, how=0x20): return self.number(how).number(what).put(0x92)
    def says(self, text): return self.put(0x93, *(ord(c) - 32 for c in text), 0xFF)
    def chance(self, one_in): return self.put(0x81).number(one_in).put(0x34, 0x52)      # not (random % n)
    def end(self): return list(self.put(0x73).b)


def turn(r, attacks, words):
    """Its turn: one of a few plans."""
    s = Script(); pick = lambda: r.choice(attacks); plan = r.randrange(6); a, b, c = pick(), pick(), pick()
    hurt = lambda s: s.of(ITSELF, HP, 3).number(r.randrange(2, 5)).put(0x32).of(ITSELF, MOST_HP, 3).put(0x43)
    if plan == 0: s.one_of(OTHERS).when(lambda s: s.chance(r.randrange(2, 5)), lambda s: s.act(a), lambda s: s.act(b))
    elif plan == 1: s.when(hurt, lambda s: s.let(TARGETS, 2, lambda s: s.read(ITSELF)).act(a), lambda s: s.one_of(OTHERS).act(b))
    elif plan == 2:                                                            # one, then the next, by a word of its own
        s.let(0x40, 1, lambda s: s.read(0x40, 1).number(1).put(0x30)); s.when(lambda s: s.read(0x40, 1).number(3).put(0x34), lambda s: s.one_of(OTHERS).act(a), lambda s: s.let(TARGETS, 2, lambda s: s.read(OTHERS)).act(b))
    elif plan == 3: s.let(TARGETS, 2, lambda s: s.read(OTHERS).read(OTHERS).read(HP, 3).put(0x80, 0x85, 0x80)).act(a) if False else s.let(TARGETS, 2, lambda s: s.of(OTHERS, HP, 3).put(0x85)).act(a)      # whoever has least HP
    elif plan == 4: s.when(lambda s: s.chance(3), lambda s: s.says(words).one_of(OTHERS).act(a), lambda s: s.one_of(OTHERS).act(b))
    else: s.one_of(FRIENDS).when(lambda s: s.number(c).put(0x86).of(ITSELF, MP, 2).put(0x43), lambda s: s.act(c), lambda s: s.one_of(OTHERS).act(a))      # what it costs, and whether that is there
    return s.end()


def others(r, attacks, words):
    """{event: script} besides its turn: some have them, some not."""
    out = {}; pick = lambda: r.choice(attacks)
    if r.random() < .7: out[0] = Script().let(0x40, 1, lambda s: s.number(r.randrange(200))).let(0x02, 0, lambda s: s.number(1)).end()
    if r.random() < .5: out[4] = Script().when(lambda s: s.chance(r.randrange(2, 5)), lambda s: s.let(TARGETS, 2, lambda s: s.of(ITSELF, LAST_WHO, 2)).act(pick())).end()      # strikes back at who struck it
    if r.random() < .4: out[5] = Script().let(0x48, 1, lambda s: s.read(0x48, 1).number(1).put(0x30)).when(lambda s: s.read(0x48, 1).number(2).put(0x44), lambda s: s.one_of(OTHERS).act(pick()).let(0x48, 1, lambda s: s.number(0))).end()
    if r.random() < .3: out[3] = Script().says(words).one_of(OTHERS).act(pick()).end()                                                                                     # a last blow
    if r.random() < .4: out[2] = Script().when(lambda s: s.read(0x02, 0), lambda s: s.let(0x02, 0, lambda s: s.number(0)).read(ITSELF).name(STATUS_BASE + r.choice((8, 15, 16, 17)), 0).put(0x80).number(1).put(0x90)).end()      # the first time it is aimed at, a status comes
    return out


def more(schema, out, r):
    """{table: rows}. ``out``: the made-up tables there are; their attacks, items, limits, weapons and commands get numbers a battle can use."""
    for name in ('attacks', 'limits', 'items'):
        for i, row in enumerate(out[name]['rows']):
            row.update({k: v for k, v in attack(r, table=name).items() if k in row})
            if name != 'attacks' and row['damage_rule'] in (104, 105, 96, 97): row['damage_rule'] = 34
    for row in out['weapons']['rows']: row.update(damage_rule=r.choice(RULES_OF_WEAPONS), targets=r.choice((35, 35, 3)), special=65535, attack=r.randrange(3, 60), hit=r.randrange(70, 120), critical=r.choice((0, 0, r.randrange(1, 30))))
    for row in out['armour']['rows']: row.update(evade=r.randrange(30), magic_evade=r.randrange(20))
    for i, row in enumerate(out['commands']['rows']):                          # what a command opens is the program's own list of windows; whom it is aimed at, as a menu has it: nobody offers a theft from a friend
        row['opens'] = {1: 7, 2: 1, 3: 2, 4: 3, 5: 7, 7: 11, 8: 5, 13: 4, 17: 7, 20: 6, 21: 8, 22: 9, 23: 10, 25: 7}.get(i, 0)
        row['targets'] = 0 if i in (0, 12, 18, 19) else 31 if i in (6, 9, 10, 11) else {7: 23, 8: 11, 24: 23, 26: 23, 27: 151}.get(i, 255)
    things = [row['first'] + k for row in out['bag']['rows'] for k in range(row['many'])]; number = lambda i: 256 + 3 * i
    own = [{**{f['name']: 0 for f in schema['tables']['attacks']['fields']}, 'number': number(i), 'name': 'Made-up blow %d' % i, **attack(r, True)} for i in range(OWN)]; beasts = []; scripts = []
    for i in range(BEASTS):
        half = [number(k) for k in range(OWN // 2 * (i // 3), OWN // 2 * (i // 3 + 1))]; mine = r.sample(half, 4); answers = r.sample(range(16), 3)
        beasts.append({'name': 'Made-up beast %d' % i, 'level': r.randrange(1, 40), 'dexterity': r.randrange(20, 120), 'luck': r.randrange(40), 'evade': r.randrange(12), 'strength': r.randrange(5, 60), 'defence': r.randrange(5, 60),
                       'magic': r.randrange(5, 60), 'magic_defence': r.randrange(2, 60), 'elements': [*answers, 32 + r.randrange(26), 255, 255, 255, 255], 'answers': [r.choice((0, 1, 2, 4, 5, 6)), r.choice((2, 4)), r.choice((2, 5, 6)), r.choice((2, 5)), 255, 255, 255, 255],
                       'motions': [0] * 4 + [255] * 12, 'attacks': mine + [65535] * 12, 'cameras': [65535] * 16, 'chances': [r.randrange(8, 64), 128 + r.randrange(8, 64), r.choice((255, r.randrange(64))), 255],
                       'items': [r.choice(things), r.choice(things), r.choice(things), 65535], 'manipulated': [mine[0], mine[1], 65535], 'silence': r.choice((65535, 65534)), 'mp': r.randrange(200), 'ap': r.randrange(30),
                       'morphs_into': r.choice((65535, r.choice(things))), 'back_damage': r.choice((16, 16, 32)), 'unread_a3': 255, 'hp': r.randrange(200, 3000), 'exp': r.randrange(400), 'gil': r.randrange(400),
                       'statuses_allowed': 0xFFFFFFFF & ~sum(1 << b for b in r.sample(range(2, 32), r.randrange(3))), 'unread_b4': 0xFFFFFFFF})
        words = 'I am the beast %d of no game.' % i; mine_too = {1: turn(r, mine, words), **others(r, mine, words)}
        scripts += [{'monster': i, 'event': e, 'code': mine_too[e]} for e in sorted(mine_too)]
    battles = []
    for i in range(BATTLES):
        many = r.randrange(1, 5); kind = (0, 0, 1, 2, 3, 4, 5, 7)[i]; who = [3 * (i // 4) + r.randrange(3) for _k in range(many)]
        battles.append({'stage': 0, 'next_battle': 65535, 'escape_counter': r.randrange(1, 4), 'arena_battles': [999] * 4, 'flags': r.choice((65533, 65517)), 'kind': kind, 'first_camera': 0, 'monsters': who,
                        'x': [r.randrange(-1500, 1500) for _k in who], 'y': [0] * many, 'z': [(r.randrange(900, 2500)) * (-1 if kind == 4 and k % 2 else 1) for k in range(many)], 'rows': [r.randrange(1, 3) for _k in who], 'cover': [0] * many,
                        'place_flags': [4294967295 if r.random() < .8 else 4294967294 for _k in who]})
    held = Script().let(0x20, 1, lambda s: s.read(0x20, 1).number(1).put(0x30)).end()
    return {'monsters': beasts, 'monster_attacks': own, 'monster_scripts': scripts, 'battles': battles, 'battle_scripts': [{'battle': 1, 'event': 7, 'code': held}], 'character_scripts': [{'character': 9, 'event': 0, 'code': held}]}


# -- the module's numbers in the game's files --------------------------------------------------------------------
def record(fields, size, row):
    out = bytearray(size)
    for f in fields:
        of, _x, many = f['type'].partition('*'); wide = int(of[1:]) // 8; v = row.get(f['name'], 0)
        for k, x in enumerate(v if many else [v]): out[f['at'] + wide * k:f['at'] + wide * (k + 1)] = x.to_bytes(wide, 'little', signed=of[0] == 's')
    return bytes(out)


def spelled(text, n): b = bytes(ord(c) - 32 for c in text)[:n - 1]; return b + b'\xFF' * (n - len(b))


def block_of(scripts, owners, size):
    """Scripts as a scene has them: a table of places, for each owner 16 places and the scripts."""
    out = bytearray(b'\xFF\xFF' * owners)
    for i in range(owners):
        if not scripts.get(i): continue
        out[2 * i:2 * i + 2] = struct.pack('<H', len(out)); at = len(out); out += b'\xFF\xFF' * 16
        for e, code in sorted(scripts[i].items()): out[at + 2 * e:at + 2 * e + 2] = struct.pack('<H', len(out) - at); out += bytes(code)
        if len(out) & 1: out += b'\xFF'
    if len(out) > size: raise ValueError('scripts of %d bytes, room for %d' % (len(out), size))
    return bytes(out) + b'\xFF' * (size - len(out))


class Patched:
    """The disc, but for some files."""
    def __init__(self, disc, at, files): self.disc = disc; self.mine = [(at[n][0], at[n][0] + (at[n][1] + 2047 >> 11), b) for n, b in files.items()]
    def __getattr__(self, name): return getattr(self.disc, name)
    def read(self, sector, n):
        for first, end, b in self.mine:
            if first <= sector < end: p = 2048 * (sector - first); return (b[p:p + n] + bytes(n))[:n]
        return self.disc.read(sector, n)


class OfModule(F.Game):
    """The game with the tables of a module (a folder with module.json) in place of its own: for the bench of battles, not for reading the game."""
    def __init__(self, path, folder):
        super().__init__(path); import ff7_module_tables as T
        with open(os.path.join(folder, 'module.json'), encoding='utf-8') as f: listed = json.load(f)['tables']
        self.t = t = {}
        for n in listed:
            with open(os.path.join(folder, listed[n]), encoding='utf-8') as f: t[n] = json.load(f)
        s = self.schema; k = [bytearray(p) for p in super().kernel]; places = {n: s['tables'][T.TABLES[n][0]] for n in T.TABLES if n in t and n not in T.RECORDS and n != 'new_game'}; main = bytearray(super().main)
        for n, place in places.items():
            size = place['record'] * {'element_bits': 16, 'materia_effects': 21}.get(n, place['count']); b = T.raw(s, n, t[n])[:size].ljust(size, b'\0'); w = place['where']      # in the program the 21 effects are followed by the sixteen bits, and those by the list of whose record is whose
            if 'kernel' in w: at = int(w['at'], 16); k[w['kernel']][at:at + len(b)] = b
            elif 'address' in w and 'program' not in w: at = int(w['address'], 16) - 0x80010000; main[at:at + len(b)] = b
        k[2][0x61C:0xE1C] = b'\xFF\xFF' * 0x400                                 # no scripts of characters: the example's one belongs to nobody in the party
        self.files_of_mine = {}; self._kept['kernel'] = [bytes(p) for p in k]; self._kept['main'] = bytes(main); self.scenes; first, at, count = self.LIMITS; menu = bytearray(super().read(first)); fields = s['tables']['attacks']['fields']
        for i in range(count): row = t['limits']['rows'][i] if i < len(t['limits']['rows']) else {}; menu[at + 28 * i:at + 28 * i + 28] = record(fields, 28, row) if row else bytes(28)
        packed = lambda b: gzip.compress(bytes(b), 9, mtime=0); kernel = b''.join(struct.pack('<3H', len(z := packed(p)), len(p), min(i, 9)) + z for i, p in enumerate(k)) + bytes(2)
        scenes = [self.scene(i) for i in range(len(t['battles']['rows']) + 3 >> 2)]; self._kept['scenes'] = scenes + [bytes(7808)] * (256 - len(scenes)); block = bytearray(b'\xFF' * 64)
        for i, b in enumerate(scenes): z = packed(b); z += b'\xFF' * (-len(z) & 3); block[4 * i:4 * i + 4] = struct.pack('<I', len(block) >> 2); block += z
        files = {'INIT/KERNEL.BIN': kernel, first: bytes(menu), 'BATTLE/SCENE.BIN': bytes(block).ljust(0x2000, b'\xFF')}
        for n, b in files.items():
            if len(b) > self.sizes[n]: raise ValueError('%s: %d bytes, room for %d' % (n, len(b), self.sizes[n]))
        self.files_of_mine = files; self.files.disc = Patched(self.files.disc, self.files.at, files)

    def read(self, name): return self.files_of_mine[name] if name in getattr(self, 'files_of_mine', {}) else super().read(name)

    def scene(self, i):
        t = self.t; S = self.schema['scene']; out = bytearray(b'\xFF' * 7808); battles = t['battles']['rows'][4 * i:4 * i + 4]; there = sorted({m for b in battles for m in b['monsters']}); attacks = t['attacks']['rows']
        if len(there) > 3: raise ValueError('group %d has more than three kinds of monsters' % i)
        def put(part, k, row): size, at = S[part]['record'], int(S[part]['at'], 16); out[at + size * k:at + size * (k + 1)] = record(S[part]['fields'], size, row)
        for k, m in enumerate(there):
            struct.pack_into('<H', out, 2 * k, m); row = t['monsters']['rows'][m]; put('monsters', k, row); at = int(S['monsters']['at'], 16) + S['monsters']['record'] * k; out[at:at + 32] = spelled(row['name'], 32)
        for k, b in enumerate(battles):
            put('setups', k, {**b, 'unread_6': 0})
            for c in range(3): out[0x58 + 48 * k + 16 * c:0x58 + 48 * k + 16 * c + 16] = bytes(16)
            for p, m in enumerate(b['monsters']): put('places', 6 * k + p, {'monster': m, 'position': [b['x'][p], b['y'][p], b['z'][p]], 'row': b['rows'][p], 'cover': b['cover'][p], 'flags': b['place_flags'][p]})
        used = sorted({n for m in there for n in t['monsters']['rows'][m]['attacks'] if n != 65535}); own = {r['number']: r for r in t['monster_attacks']['rows']}
        for k, n in enumerate(used): row = own[n] if n in own else attacks[n]; struct.pack_into('<H', out, 0x840 + 2 * k, n); out[0x4C0 + 28 * k:0x4DC + 28 * k] = record(self.schema['tables']['attacks']['fields'], 28, row); out[0x880 + 32 * k:0x8A0 + 32 * k] = spelled(row['name'], 32)
        of = lambda name, column, numbers: {k: {r['event']: r['code'] for r in t[name]['rows'] if r[column] == n} for k, n in enumerate(numbers)}
        out[0xC80:0xE80] = block_of(of('battle_scripts', 'battle', range(4 * i, 4 * i + 4)), 4, 0x200); out[0xE80:] = block_of(of('monster_scripts', 'monster', there), 3, 7808 - 0xE80); return bytes(out)
