#!/usr/bin/env python3
"""Final Fantasy: one concordance of its versions. Which monster, thing, spell, class, battle, shop, map, chest, person, message and song of one is which of another.

  python3 -B tools/ff1_concord.py --root ROOT --check              # rebuild every pair from the owner's files and compare with data/ff1_concord.json
  python3 -B tools/ff1_concord.py --root ROOT --build              # write the file again (versions whose files are missing keep their stored pairs)
  python3 -B tools/ff1_concord.py --summary                        # the stored pairs: how many, how proven
  python3 -B tools/ff1_concord.py --of monsters 20                 # one number of the lead version in every other version
  python3 -B tools/ff1_concord.py --of maps 58 --from wsc-japan    # and one of another version

ROOT holds `Analysis/ff1/` with the folders nes, msx, wsc, psx, gba, imode, psp, 3ds, android_old as the owner keeps them; single files have options of their own.
The lead version is the first one, Famicom, Japan, Rev 0A. The file has the form of data/ff4_concord.json (tools/ff4_concord.py reads it) and holds numbers only.

Twelve versions fall into three families. The cartridges and the MSX2 disk are one game: every number stays. The WonderSwan Color numbered things, spells, shops, maps and chests anew and gave every
person a script; the PlayStation, Advance, the phones of 2004, the PSP, the 3DS and the old Android app go on with its numbers, or with lists that lead back to them. So the work is the step from the
Famicom to the WonderSwan Color; the rest is counted row by row. Evidence: docs/games/ff1-concord.md. Read-only; standard library only.
"""
import argparse, collections, glob, json, os, re, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff4_concord as base

DATA = os.path.join(HERE, '..', 'data', 'ff1_concord.json')
LEAD = 'nes-japan'
LEAD_SUM, LEAD_NAME = 0x466EFDC2, 'the Japanese cartridge, Rev 0A'                 # CRC-32 of its program data
EDITIONS = {'nes-japan': ('Famicom, Japan, Rev 0A', 'nes', ('nes/*Rev 0A*.nes',)),
            'nes-japan-b': ('Famicom, Japan, Rev B', 'nes-b', ('nes/*Rev B*.nes',)),
            'nes-collection': ('Famicom, Final Fantasy I, II (Japan, 1994), its first game', 'collection', ('nes/*I, II*.nes',)),
            'nes-usa': ('NES, USA', 'usa', ('nes/Final Fantasy (U*.nes',)),
            'msx-japan': ('MSX2, Japan (Micro Cabin)', 'msx', ('msx/*(ja)*Disk 1*.dsk',)),
            'msx-english': ('MSX2, English translation of 2023', 'msx-english', ('msx/*(en)*Disk 1*.dsk',)),
            'wsc-japan': ('WonderSwan Color, Japan', 'wsc', ('wsc/*.wsc',)),
            'psx-usa': ('PlayStation, USA (Final Fantasy Origins)', 'psx', ('psx/*.chd',)),
            'gba-usa': ('Game Boy Advance, USA (Dawn of Souls)', 'gba', ('gba/*.gba',)),
            'imode': ('i-mode phones, Japan (2004): the dump of the N905i; the four are one game', 'imode', ('imode/N905i/*.sp', 'imode/*/*.sp')),
            '3ds-japan': ('Nintendo 3DS, Japan (eShop, decrypted)', '3ds', ('3ds/*decrypted*.cci',)),
            'android-old': ('Android, version 5.4 of the old app', 'android', ('android_old/*.apk',)),
            'psp-europe': ('PSP, Europe (20th Anniversary Edition); its closed program is lent the tables of the 3DS version', 'psp', ('psp/*.chd',))}
CARTRIDGES = ('nes-japan-b', 'nes-collection', 'nes-usa', 'msx-japan', 'msx-english')
NEEDS = {**{e: ('wsc-japan',) for e in ('psx-usa', 'gba-usa', 'imode', '3ds-japan', 'android-old')}, 'psp-europe': ('wsc-japan', '3ds-japan')}    # what else must be there to pair a version
KINDS = ('monsters', 'items', 'magic', 'attacks', 'characters', 'formations', 'shops', 'maps', 'chests', 'events', 'messages', 'songs')
THINGS, MAPS, SONGS, LINES, PEOPLE, WORLD = 0x6C, 61, 24, 256, 208, 256          # things 1 to 6B; the world has no number of its own in the game: 256 here, as in FFOracle
NOTHING = (0, 0x12, 0x13, 0x14, 0x15)                          # numbers of things that name none
ROOM = 1000                                                    # an inn or a church of the later versions: 1000 and the number of its map
#: fields of each table that say the same in every version (prices are counted apart; the number of a weapon's spell is told as the spell)
FIELDS = {'monsters': ('experience', 'gil', 'hp', 'morale', 'acts', 'evade', 'absorb', 'hits', 'accuracy', 'damage', 'critical', 'touch_element', 'touch', 'kinds', 'magic_defence', 'weak', 'resists'),
          'weapons': ('hit', 'damage', 'critical', 'casts', 'elements', 'strong_against'), 'armour': ('weight', 'absorb', 'resists', 'casts'), 'magic': ('chance', 'power', 'elements', 'whom', 'kind'),
          'characters': ('hp', 'strength', 'agility', 'intelligence', 'vitality', 'luck', 'hit', 'evade', 'magic_defence')}
LATER = {'vitality': 'stamina', 'magic_defence': 'defends_magic'}


BUILT = set()                                                  # the versions that the last build read


def load():
    with open(DATA, encoding='utf-8') as f: return json.load(f)


class Concord(base.Concord):
    """`to`, `back` and `across` as in tools/ff4_concord.py, over data/ff1_concord.json."""
    def __init__(self, data=None): self.d = data or load(); self._files = {}

    def to(self, kind, number, edition): return [number] if edition == LEAD else super().to(kind, number, edition)

    def back(self, kind, number, edition): return number if edition == LEAD else super().back(kind, number, edition)

    def across(self, kind, number, edition=LEAD):
        lead = self.back(kind, number, edition)
        return {} if lead is None else {LEAD: [lead], **{e: self.to(kind, lead, e) for e in self.d['kinds'][kind]['editions']}}


# ---------------------------------------------------------------- the lead
class Lead:
    """The Famicom cartridge, or a version that is read as one."""
    def __init__(self, rom):
        import ff1_nes_media, ff1_nes_people
        self.r = rom; self.media = ff1_nes_media.Maps(rom); self.talk = ff1_nes_people.People(rom); self._marks = {}

    def monster(self, i): return self.r.row('monsters', i)
    def spell(self, i): return self.r.row('spells', i)
    def attack(self, i): return self.r.row('spells', 66 + i)                                                 # row 42 (hexadecimal) on
    def start(self, c): return self.r.row('classes', c)
    def fight(self, i): return sorted(x for x in self.r.formation(i) if x[2])
    def price(self, i): return self.r.price(i)

    def thing(self, i):
        """What a weapon or a piece of armour does; its spell as a number of the lead's list, None for none."""
        kind = 'weapons' if 0x1C <= i < 0x44 else 'armour' if 0x44 <= i < 0x6C else None
        if kind is None: return None, {}
        r = self.r.row(kind, i - (0x1C if kind == 'weapons' else 0x44)); return kind, {k: (r[k] - 1 if r[k] else None) if k == 'casts' else r[k] for k in FIELDS[kind]}

    def holds(self, n): v = self.r.row('chests', n)['thing']; return ('gil', self.r.price(v)) if v >= THINGS else ('thing', v)
    def marks(self, m): return self._marks.setdefault(m, self.media.marks(m))
    def chests(self): return {n for m in range(MAPS) for _x, _y, w, n in self.marks(m) if w == 'chest'}
    def met(self, m): r = self.r.row('encounters', 64 + m); return [r['formation_%d' % k] for k in range(8)] if self.r.row('rates', m + 1)['below'] else []
    def song(self, m): return self.r.b[0x3CFC5 + self.media.tiles(m)] & 0x3F                                  # by the set of squares (0F:CFC5)
    def shops(self): return {n: self.r.shop(n) for n in range(1, 71) if self.r.shop(n)[1] or n in {s for m in range(MAPS) for _x, _y, w, s in self.marks(m) if w == 'shop'}}

    def midi(self, n):
        import ff1_nes_sound
        from ff3_nes_sound import midi, FRAMES
        p = ff1_nes_sound.Player(ff1_nes_sound.Sound(self.r), n); p.run(1); return midi([(0, None, 'tempo', FRAMES * 60 / 24)] + p.events, p.ticks, (0, 1, 2))

    def person(self, kind):
        """(lines the kind can say, deeds: ('battle', formation), ('gets', thing), ('loses', thing))."""
        lines, deeds = set(), set()
        for _conds, line, effects in self.talk.rules(kind):
            if line is not None: lines.add(line)
            for what, n in effects:
                if what == 'battle': deeds.add(('battle', n & 0x7F))
                elif what in '+-' and n >= 0x21: deeds.add(('gets' if what == '+' else 'loses', n - 0x20))
        return lines, deeds


# ---------------------------------------------------------------- the later versions, all told in the numbers of the WonderSwan Color or their own
class Color:
    """WonderSwan Color; the PlayStation reads alike."""
    family = 'color'

    def __init__(self, rom): import ff1_wsc; self.r = rom; self.t = ff1_wsc

    def item(self, i): return None if i in NOTHING else self.t.thing_there(i) or None
    def magic(self, i): return self.t.spell_there(i)
    def spell(self, n): return self.r.row('spells', n - 1)
    def monster(self, i): return self.r.row('monsters', i)
    def start(self, c): return self.r.row('classes', c)
    def fight(self, i): return sorted(x for x in self.r.formation(i) if x[2])
    def price(self, n): return self.r.price(n)
    def spell_price(self, n): return self.r.row('spell_prices', n - 1)['gil']
    def gear(self, n): t, a = ('weapons', 0x40) if n < 0x70 else ('armour', 0x70); return self.r.row(t, n - a)
    def holds(self, n): return tuple(self.r.chest(n))
    def met(self, m): return list(self.r.encounters(m))
    def song(self, m): return self.r.song(m)
    def shop(self, n): kind, goods = self.r.shop(n); return kind, [('magic' if kind in (4, 5) else 'thing', g) for g in goods]
    def rooms(self): return {m: (what, gil) for m, what, gil in self.r.fees()}
    def stands(self, m): return [e for e in self.r.elements(m)[0]]
    def chests(self, m): return sorted(e[1] for e in self.r.elements(m)[0] if e[0] == 1)
    def said(self, i): return self.r.text('lines', i)
    def class_name(self, c): return self.r.plain('classes', c if c < 6 else c + 2)
    more = {'monsters': 0, 'formations': 0}

    def script(self, number):
        """(lines, deeds) of the script that an element starts, as Lead.person."""
        import ff1_gba
        lines, deeds = set(), set()
        try: seen, _bad = self.r.walk([self.r.script_at(number)])
        except IndexError: return lines, deeds
        for op, v, _q in seen.values():
            d = ff1_gba.deeds_there(op, v)
            if d and d[0] in ('says', 'asks'): lines.add(d[1])
            elif d and d[0] == 'battle': deeds.add(('battle', self.r.b[self.r.at(self.r.book['encounters']['fixed']) + 2 * d[1]] & 0x7F))
            elif d and d[0] == 'thing': deeds.add(('loses' if d[1] else 'gets', d[2]))
        return lines, deeds


class Disc(Color):
    def spell_price(self, n): return self.r.spell_price(n)
    def start(self, c): return self.r.start_values(c)
    def song(self, m): import ff1_psx; return self.r.b[self.r.at(ff1_psx.BOOK['maps']['music']) + m]
    def class_name(self, c): return self.r.plain('classes', c)


class Dawn(Color):
    """Dawn of Souls, and the PSP line that came of it."""
    family = 'dawn'
    @property
    def more(self): return {'monsters': self.r.count('monsters') - 128, 'formations': self.r.count('formations') - 256}
    def item(self, i): n = super().item(i); return self.r.from_wsc(n) if n else None
    def spell(self, n): return self.r.row('spells', n)
    def start(self, c): r = self.r.row('start', c); return {k: r[LATER.get(k, k)] for k in FIELDS['characters']}
    def price(self, n): p = self.r.price(n); return None if p is None else p[0]
    def spell_price(self, n): return self.r.row('spells', n)['price']
    def gear(self, n): kind, i = self.r.split(n); return self.r.row(kind, i)
    def holds(self, n): import ff1_gba; k, v = self.r.chest(n); return (k, v) if k == 'gil' else ('thing', self.r.number(next(ff1_gba.THERE[a] for a, b in ff1_gba.KINDS.items() if b == k), v))
    def met(self, m): return list(self.r.row('encounters', m).values())
    def song(self, m): return self.r.song(m)
    def chests(self, m): return sorted(e[1] for e in self.r.elements(m)[0] if e[0] == 3)
    def shop(self, n): kind, goods = self.r.shop(n); return kind, [('magic', g) if of == 'spells' else ('thing', self.r.number(of, g)) for of, g in goods]
    def rooms(self): return {int(m): tuple(v) for m, v in self.r.book['inns']['maps'].items() if int(m) < 118}
    def class_name(self, c): return self.r.text('classes', c)
    def said(self, i): return self.r.text('lines', i)

    def script(self, number):
        lines, deeds = set(), set(); seen, _bad = self.r.walk([self.r.script_at(number)])
        for op, v, _q in seen.values():
            d = self.r.deed(op, v)
            if d and d[0] in ('says', 'asks'): lines.add(d[1])
            elif d and d[0] == 'battle': deeds.add(('battle', self.r.fixed(d[1])[0] & 0x7F))
            elif d and d[0] == 'thing': deeds.add(('loses' if d[1] else 'gets', d[2]))
        return lines, deeds


class Anniversary(Dawn):
    def class_name(self, c): return self.r.names['classes'].get(c, '') if self.r.files is not None and 'classes' in self.r.names else ''
    def said(self, i): return self.r.line(i) if self.r.files is not None and self.r.files.kind != 'android' else None


# ---------------------------------------------------------------- one kind after the other
def same(rows, equal, by, other=(), more=0, first=0, shift=0, confidence='HIGH', **extra):
    p = {'same': rows, 'equal': equal, 'other': list(other)[:40], 'more': more, 'by': by, 'confidence': confidence, **extra}
    if first: p['first'] = first
    if shift: p['shift'] = shift
    return p


def differ(rows, mine, his, fields):
    """[rows whose values are not alike], of the fields that both sides have."""
    out = []
    for i in rows:
        a, b = mine(i), his(i)
        if any(k in a and k in b and a[k] != b[k] for k in fields): out.append(i)
    return out


def cartridge(L, there, name, disk):
    """The versions that keep every number of the lead: {kind: pair}."""
    C = Lead(there); out = {}; A, B = L.r, C.r; how = 'the same number; the same bytes in the table' + (' (the disk puts them into files, tools/ff1_msx.py puts them back)' if disk else '')
    def put(kind, rows, a, b, first=0, by=how, **extra):
        other = [i for i in range(first, rows) if a(i) != b(i)]; out[kind] = same(rows - first, [rows - first - len(other), rows - first], by, other, first=first, **extra)
    put('monsters', 128, L.monster, C.monster)
    put('items', THINGS, lambda i: (L.thing(i), L.price(i)), lambda i: (C.thing(i), C.price(i)), 1)
    put('magic', 64, lambda i: (L.spell(i), L.price(0xB0 + i)), lambda i: (C.spell(i), C.price(0xB0 + i)))
    put('attacks', 26, L.attack, C.attack)
    put('characters', 12, lambda c: L.start(c) if c < 6 else 0, lambda c: C.start(c) if c < 6 else 0, by=how + ' (0 to 5 what a class begins with; 6 to 11 are what they become)')
    put('formations', 256, L.fight, C.fight, by=how + '; from 128 on the second line-up of the battle 128 lower')
    put('shops', 71, lambda i: A.shop(i), lambda i: B.shop(i), 1)
    grounds = lambda X: lambda m: (X.media.squares(m), X.media.people(m), X.marks(m)); other = [m for m in range(MAPS) if grounds(L)(m) != grounds(C)(m)]
    worlds = [m.World(r).rows() for m, r in (((__import__('ff1_nes_media')), A), ((__import__('ff1_nes_media')), B))]
    out['maps'] = {'to': [*range(MAPS), *([None] * (WORLD - MAPS)), WORLD], 'equal': [MAPS - len(other) + (worlds[0] == worlds[1]), MAPS + 1], 'other': other + ([WORLD] if worlds[0] != worlds[1] else []), 'more': 0, 'confidence': 'HIGH',
                   'by': 'the same number; the same squares, the same people and the same things on the ground. 256: the world, which has no number in the game'}
    put('chests', 256, L.holds, C.holds)
    if disk:
        import ff1_msx_people
        P = ff1_msx_people.People(there); other = [k for k in range(PEOPLE) if {x[1] for x in P.rules(k)} != {x[1] for x in L.talk.rules(k)}]
        by = 'a kind of person keeps its number, though each has a routine of its own on the disk; `other`: kinds that can say another line (tools/ff1_msx_people.py says what else differs)'
    else: other = [k for k in range(PEOPLE) if C.talk.row(k) != L.talk.row(k) or C.talk.rules(k) != L.talk.rules(k)]; by = 'a kind of person keeps its number; `equal`: the same rules (conditions, line, what happens)'
    out['events'] = same(PEOPLE, [PEOPLE - len(other), PEOPLE], by, other)
    words = lambda r, i: r.text('lines', i).strip(); told = [i for i in range(LINES) if bool(words(A, i)) == bool(words(B, i))]; alike = sum(words(A, i) == words(B, i) for i in range(LINES))
    out['messages'] = same(LINES, [len(told), LINES], 'the same number: persons and squares name their lines by it. `equal`: words on both sides or on neither; `words`: the very same words', words=alike)
    if disk:
        import ff1_msx, song_match
        K = ff1_msx.BOOK['songs']['famicom']; numbers = {n.split('.')[0]: i for i, n in there.disk.numbers.items() if n.endswith('.BGM')}; sound = __import__('ff1_msx_sound').songs(there.disk); to = [None] * (SONGS + 1); heard = 0
        for n, i in K.items():
            to[i] = numbers[n]; a, b = song_match.song(L.midi(i)), song_match.song(sound[n].midi()); heard += bool(a and b) and song_match.alike(a, b) >= 0.5
        out['songs'] = {'to': to, 'equal': [len(K), SONGS], 'heard': heard, 'confidence': 'HIGH', 'by': 'a song of the disk is the number of its file in the list of the disk, which the maps name. The same tune (tools/ff1_msx_sound.py); `heard`: pairs of which half a track or more is the same steps between notes'}
    else:
        S = __import__('ff1_nes_sound'); a, b = S.Sound(A), S.Sound(B); other = [n for n in range(1, SONGS + 1) if [[x[1] for x in a.listing(p)] for p in a.song(n)] != [[x[1] for x in b.listing(p)] for p in b.song(n)]]
        out['songs'] = same(SONGS, [SONGS - len(other), SONGS], 'the same number; the same commands in all three voices', other, first=1)
    return out


def rooms_of(L, T):
    """{shop of the lead: 1000 + map of the inn or church there}, by the towns: the room whose door stands in the paired town, checked by what it asks."""
    towns = T.r.famicom() if T.family == 'color' else None; out = {}; asked = T.rooms(); doors = collections.defaultdict(set)
    for m, k in L.wsc.items():
        for e in L.color.r.exits(m): doors[k].add(e[0])
    for k in range(8):
        for _x, _y, w, n in L.marks(k):
            if w != 'shop': continue
            kind, _goods, gil = L.r.shop(n); what = {4: 'church', 5: 'inn'}.get(kind)
            if what:
                for m, (is_, fee) in asked.items():
                    if is_ == what and m in doors[k]: out[n] = m, gil, fee
    return out


def later(L, T, name, files):
    """The WonderSwan Color and what came of it: {kind: pair}."""
    out = {}; lent = ' (read from the 3DS version, which lends its tables to the closed program of the disc)' if name == 'psp-europe' else ''; sure = 'MEDIUM' if lent else 'HIGH'
    other = differ(range(128), L.monster, T.monster, FIELDS['monsters']); out['monsters'] = same(128, [128 - len(other), 128], 'the same number; `equal`: rows whose 17 common values are the same' + lent, other, T.more['monsters'], confidence=sure)
    to = [None] + [T.item(i) for i in range(1, THINGS)]; back = {v: i for i, v in enumerate(to) if v is not None}; spells = {T.magic(i): i for i in range(64)}
    other, prices, sold = [], 0, 0
    for i in range(1, THINGS):
        kind, mine = L.thing(i)
        if kind:
            his = dict(T.gear(to[i])); his['casts'] = spells.get(his['casts'], his['casts'] or None); alike = [k for k in FIELDS[kind] if k in his and k != 'critical']
            if any(mine[k] != his[k] for k in alike): other.append(i)
        p = T.price(to[i]) if to[i] is not None else None
        if p is not None and i > 0x15: sold += 1; prices += p == L.price(i)
    n = sum(1 for i in range(1, THINGS) if L.thing(i)[0]); out['items'] = {'to': to, 'equal': [n - len(other), n], 'other': other, 'prices': [prices, sold], 'confidence': sure,
        'by': 'things were numbered anew in blocks: 1 to 17 of the story, 6 things, 40 weapons, 40 pieces of armour, each block in its old order' + (', which Dawn of Souls spread over four lists (0 on the story, 256 on things, 512 on weapons, 768 on armour)' if T.family == 'dawn' else '')
              + '. `equal`: weapons and armour that do the same (hit, damage, weight, absorb, elements, spell; the critical value, which the Famicom does not use, is left out); `prices`: things that cost the same' + lent}
    to = [T.magic(i) for i in range(64)]; other = [i for i in differ(range(64), L.spell, lambda i: T.spell(to[i]), FIELDS['magic'])]; prices = sum(L.price(0xB0 + i) == T.spell_price(to[i]) for i in range(64))
    out['magic'] = {'to': to, 'equal': [64 - len(other), 64], 'other': other, 'prices': [prices, 64], 'confidence': sure, 'by': 'sorted anew: 1 to 32 white, 33 to 64 black, each in the order of the levels. `equal`: the same strength, chance, element, aim and kind; `prices`: the same price' + lent}
    other = differ(range(26), L.attack, lambda i: T.spell(65 + i), FIELDS['magic']); out['attacks'] = same(26, [26 - len(other), 26], 'what monsters do stands behind the spells, 65 on, in its old order; `equal` as for spells' + lent, other, shift=65, confidence=sure)
    other = differ(range(6), L.start, T.start, FIELDS['characters']); out['characters'] = same(12, [6 - len(other), 6], 'the same order: six classes, then the six that they become; `equal`: classes that begin with the same values' + lent, other, confidence=sure)
    other = [i for i in range(256) if L.fight(i) != T.fight(i)]; empty = [i for i in other if i >= 128 and not any(x[2] for x in L.r.formation(i)) or 243 <= i <= 253]
    out['formations'] = same(256, [256 - len(other), 256], 'the same number, from 128 on the second line-ups; `equal`: the same monsters in the same numbers' + lent, other, T.more['formations'], confidence=sure)
    # shops
    pairs = L.wsc_shops; to = [None] * 71; good = 0
    for n, k in pairs.items():
        to[k] = n; kind, goods, _gil = L.r.shop(k); mine = sorted(('magic', T.magic(g - 0xB0)) if g >= 0xB0 else ('thing', T.item(g)) for g in goods); good += mine == sorted(T.shop(n)[1])
    rooms = rooms_of(L, T); fees = sum(a == b for _m, a, b in rooms.values())
    for k, (m, _a, _b) in rooms.items(): to[k] = ROOM + m
    out['shops'] = {'to': to, 'equal': [sum(v is not None for v in to), len(L.shops())], 'goods': [good, len(pairs)], 'fees': [fees, len(rooms)], 'confidence': sure,
                    'by': 'a shop: the same goods; an inn or a church has no number there and is told as 1000 and the number of its map: the one that the paired town leads to. `equal`: shops with a partner, of those a map of the Famicom has or that sell something; '
                          '`goods`: shops that sell the same; `fees`: inns and churches that ask the same' + lent}
    # maps
    groups = {str(m): [k] for m, k in sorted(L.wsc.items())}; groups['0'] = [WORLD]; fights = [(k, m) for m, k in L.wsc.items() if L.met(k) and L.color.r.rates(m)]; meets = sum(L.met(k) == T.met(m) for k, m in fights)
    songs = L.wsc_songs if T.family == 'color' else {k: DAWN[v] for k, v in L.wsc_songs.items() if v in DAWN}; tunes = [(L.song(k), T.song(m)) for m, k in L.wsc.items() if L.song(k) in songs]
    boxes = [(L.color.chests(m), T.chests(m)) for m in L.wsc]; boxes = [(a, b) for a, b in boxes if a or b]
    out['maps'] = {'groups': groups, 'equal': [len({v[0] for v in groups.values()}), MAPS + 1], 'witness': {'fights': [meets, len(fights)], 'songs': [sum(songs[a] == b for a, b in tunes), len(tunes)], 'chests': [sum(a == b for a, b in boxes), len(boxes)]}, 'confidence': 'HIGH',
                   'by': 'the maps of the WonderSwan Color, whose numbers all later versions keep; three places of the Famicom are several maps there. 256: the world. By what the chests hold, by ways and names (data/ff1_wsc.json). `witness`: maps with battles that have the same eight formations; '
                         'maps that play the partner of their song; maps that hold the same chests as on the WonderSwan Color'}
    # chests
    there = {}; alike = 0; stand = L.chests()
    def held(what): return ('gil', what[1]) if what[0] == 'gil' else ('thing', T.item(what[1]))
    for n, k in sorted(L.wsc_chests.items()): there[str(n)] = k; alike += held(L.holds(k)) == tuple(T.holds(n))
    out['chests'] = {'from': there, 'equal': [len(set(there.values())), len(stand)], 'holds': [alike, len(there)], 'confidence': 'HIGH', 'by': 'chest of this version: chest of the Famicom, by the place and what is in it; the WonderSwan Color\'s numbers stand in all later versions. '
                     '`equal`: chests with a partner, of those that stand on a map; two have none, because an event gives there what was in them; `holds`: pairs that hold the same'}
    # people
    scripts, mine, scenes = L.people_there; alike = 0
    for k, numbers in mine.items():
        a, b = L.person(k); b = there_deeds(b, T); told = [T.script(n) for n in numbers]; alike += any(a & x or b & y for x, y in told)
    out['events'] = {'groups': scripts, 'equal': [len(mine), len(L.kinds_that_stand)], 'does': [alike, len(mine)], 'scenes': scenes, 'confidence': 'HIGH', 'by': 'an event of the Famicom is a kind of person, 0 to 207, with its routine; a later one is the number of a script that a person or a square starts. On the paired map, the script '
                     'that says the most of the same lines and does the same (battle, a thing given or taken); among equals the one that stands nearest. Behind them the scenes (5000 on) that do the deed of a kind: `scenes` counts them. `equal`: kinds with a partner, of those that stand on a map; `does`: kinds whose partner says one of their lines or does what they do here'}
    # messages
    mine = [bool(L.r.text('lines', i).strip()) for i in range(LINES)]; his = [spoken(T.said(i) or '') for i in range(LINES)]; silent = T.said(1) is None
    out['messages'] = same(LINES, [0, 0] if silent else [sum(a == b for a, b in zip(mine, his)), LINES], ('the app of the phone has no words in it (it fetched them); its scripts name the same lines. ' if silent else '') + 'The same number; `equal`: words on both sides or on neither. What a scene tells is told anew there in lines from 272 on, and the old line keeps its number unsaid', [] if silent else [i for i in range(LINES) if mine[i] != his[i]], confidence='MEDIUM' if silent else 'HIGH')
    if name == 'wsc-japan': plain = lambda t: re.sub(r'[\s\u3000。、！？‥…ー\-<>0-9A-F/]', '', t); out['messages']['words'] = sum(plain(L.r.text('lines', i)) == plain(T.said(i)) for i in range(LINES))
    # songs
    to = [None] * (SONGS + 1); numbers = L.wsc_songs if T.family == 'color' else {k: DAWN[v] for k, v in L.wsc_songs.items() if v in DAWN}
    for k, v in numbers.items(): to[k] = v
    tune = melodies(L, files, name, to)
    out['songs'] = {'to': to, 'equal': [sum(v is not None for v in to), SONGS], **({'heard': tune} if tune else {}), 'confidence': 'HIGH' if name == 'wsc-japan' else 'MEDIUM' if T.family == 'dawn' else 'HIGH',
                    'by': {'color': 'the same tune (half of a track or more the same steps between notes, tools/song_match.py), and the maps play them alike; 1 and 20 by what they are for (a new party, a thing of the story)',
                           'dawn': 'entry of the list of songs, by the tunes of the PlayStation version; the names that the PSP version gives them agree with what the Famicom plays them for'}[T.family] + '. 23 and 24, short calls, have no partner. `heard`: pairs whose tune is the same, of those with enough notes on both sides'}
    return out


def there_deeds(deeds, T): return {(w, v if w == 'battle' else T.item(v)) for w, v in deeds}


def spoken(t):
    """Whether a line has words: Dawn of Souls fills free lines with their own number, or with the name they had among its makers (F6_82F6)."""
    t = t.strip(); return bool(t) and not re.fullmatch(r'[0-9A-Fa-f]{1,3}|NOT USED.*|F[0-9A-F]_[0-9A-F]{4}', t)


#: song of the lead -> song of the WonderSwan Color, where the tune is too short or another one and what it is for decides
ROLES = {1: 2, 20: 61}
#: song of the WonderSwan Color -> entry of Dawn of Souls (data/ff2_gba.json, `sound`), which the PSP line keeps
DAWN = {2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 24: 9, **{n: n for n in range(10, 23)}, 26: 23, 27: 24, 28: 26, 30: 25, 32: 27, 35: 28, 42: 29, 41: 30, 33: 31, 45: 32, 61: 33, 46: 34}


def people(L):
    """({script: [kinds]}, {kind: [scripts]}, how many scenes) of the persons of the lead on the maps of the WonderSwan Color."""
    T = L.color; by = collections.defaultdict(list); found = collections.defaultdict(list); left = []
    for m, k in L.wsc.items(): by[k].append(m)
    known = {}
    def script(n): return known.setdefault(n, T.script(n))
    def likeness(kind, n):
        a, b = L.person(kind); x, y = script(n); b = there_deeds(b, T)
        return (len(a & x) / len(a | x) if a | x else 0) + len(b & y)
    everywhere = {e[1] for m in range(118) for e in T.stands(m) if e[0] != 1 and e[1] >= 4000}
    for k in range(MAPS):
        there = [(e[1], m, e[2], e[3]) for m in by[k] for e in T.stands(m) if e[0] == 5]; persons = L.media.people(k); best = {}
        for i, p in enumerate(persons):
            scores = {t: likeness(p[0], t[0]) for t in there}; top = max(scores.values(), default=0)
            if top: best[i] = [t for t, s in scores.items() if s >= top - 1e-9]
            else: left.append(p[0])
        shifts = {m: [(t[2] - persons[i][1], t[3] - persons[i][2]) for i, c in best.items() if len(c) == 1 for t in c if t[1] == m] for m in by[k]}
        middle = {m: (sorted(x for x, _y in s)[len(s) // 2], sorted(y for _x, y in s)[len(s) // 2]) if s else (0, 0) for m, s in shifts.items()}
        far = lambda i, t: abs(t[2] - persons[i][1] - middle[t[1]][0]) + abs(t[3] - persons[i][2] - middle[t[1]][1])
        taken = {}                                              # among scripts that say the same, each person takes the nearest that is free
        for d, i, t in sorted((far(i, t), i, t) for i, c in best.items() for t in c):
            if i not in taken and t not in taken.values(): taken[i] = t
        for i, c in best.items(): t = taken.get(i) or min(c, key=lambda t: far(i, t)); found[persons[i][0]].append(t[0])
    for kind in left:                                           # not on its own map: a scene begins with a square, or the person has moved
        if kind in found: continue
        scores = {n: likeness(kind, n) for n in everywhere}; top = max(scores.values(), default=0); who = [n for n, s in scores.items() if s == top]
        if top and len(who) == 1: found[kind].append(who[0])
    mine = {k: sorted(set(v)) for k, v in sorted(found.items())}; scripts = {}
    for n, k in sorted((n, k) for k, v in mine.items() for n in v): scripts.setdefault(str(n), []).append(k)
    doers = {k: there_deeds(L.person(k)[1], T) for k in range(PEOPLE)}; scenes = 0                          # scenes: the scripts 5000 on, told by what they do
    for n in range(5000, 5068):
        if str(n) in scripts: continue
        own = script(n)[1]; whole = [k for k, d in doers.items() if d and d <= own and k in L.kinds_that_stand]                          # a scene can do what two persons did
        part = {k: len(d & own) for k, d in doers.items() if d & own and k in L.kinds_that_stand}; top = whole or [k for k, v in part.items() if v == max(part.values())]
        if whole or len(top) == 1:
            scripts[str(n)] = top; scenes += 1
            for k in top: mine.setdefault(k, []).append(n)
    return scripts, dict(sorted(mine.items())), scenes


def short(midi):
    """The figures of a song, of tracks too that have only five different ones: for calls of a second or two."""
    import song_match
    kept, song_match.FEW = song_match.FEW, 5
    try: return song_match.song(midi)
    finally: song_match.FEW = kept


def calls(L, S, out, numbers, there):
    """Pairs of short calls with nearly every figure in common, for songs that have no partner yet."""
    import song_match
    A = {i: short(L.midi(i)) for i in numbers if i not in out}; B = {}
    for n in there:
        if n in out.values(): continue
        try: B[n] = short(S.midi(n))
        except (ValueError, IndexError, KeyError, TypeError): pass
    return {i: v[0] for i, v in song_match.marry({k: v for k, v in A.items() if v}, {k: v for k, v in B.items() if v}, 0.9).items()}


def songs_there(L):
    """{song of the lead: song of the WonderSwan Color}: the tune, then what a song is for."""
    A = {i: L.tune(i) for i in range(1, SONGS + 1)}; B = {i: t for i, t in ((i, L.color_tune(i)) for i in range(62)) if t}; out = {}
    for i, a in A.items():
        best = max(B, key=lambda n: (__import__('song_match').alike(a, B[n]), __import__('song_match').whole(a, B[n])), default=None) if a else None
        if best is not None and __import__('song_match').alike(a, B[best]) >= 0.5: out[i] = best
    out.update(calls(L, L.color_sound, out, range(1, SONGS + 1), range(62))); out.update(ROLES); return dict(sorted(out.items()))


def melodies(L, files, name, to):
    """[pairs whose tune is the same, pairs with enough notes on both sides], None where the songs are recordings."""
    import song_match
    if name == 'wsc-japan': there = L.color_tune
    elif name == 'psx-usa':
        import ff1_psx_sound; s = ff1_psx_sound.Sound(files['psx']); there = lambda n: song_match.song(s.midi(n))
    elif name == 'gba-usa':
        import dawn_gba_sound; s = dawn_gba_sound.Sound(files['gba']); there = lambda n: song_match.song(s.song_midi(n))
    elif name == 'imode':
        import mfi; songs = files['imode'].songs(); there = lambda n: song_match.song(mfi.Song(songs[n]).midi())
    else: return None
    good = of = 0
    for i, n in enumerate(to):
        if n is None: continue
        a, b = L.tune(i), there(n)
        if a and b: of += 1; good += song_match.alike(a, b) >= 0.5
    return [good, of]


# ---------------------------------------------------------------- the phones
def phone(L, g, files):
    """The i-mode version, whose lists lead back to the WonderSwan Color (data/ff1_imode.json, `wsc`): {kind: pair}."""
    import ff1_imode
    W = ff1_imode.BOOK['wsc']; T = L.color; out = {}
    other = differ(range(128), L.monster, lambda i: g.row('monsters', i), FIELDS['monsters']); out['monsters'] = same(128, [128 - len(other), 128], 'the same number; `equal`: rows whose common values are the same', other)
    own = {g.thing_wsc(i): i for i in range(g.count('things') - 1, 0, -1)}; to = [None] + [own.get(T.item(i)) for i in range(1, THINGS)]; first = ff1_imode.BOOK['first']; other, prices, sold = [], 0, 0; spells = {T.magic(i): i for i in range(64)}
    for i in range(1, THINGS):
        kind, mine = L.thing(i)
        if to[i] is None: continue
        if kind:
            his = dict(g.row(kind, i - (0x1C if kind == 'weapons' else 0x44) + 1)); his['casts'] = spells.get(his['casts'], his['casts'] or None)
            if any(mine[k] != his[k] for k in FIELDS[kind] if k in his and k != 'critical'): other.append(i)
        if i > 0x15: sold += 1; prices += g.row('things', to[i])['price'] == L.price(i)
    n = sum(1 for i in range(1, THINGS) if L.thing(i)[0]); out['items'] = {'to': to, 'equal': [n - len(other), n], 'other': other, 'prices': [prices, sold], 'confidence': 'HIGH', 'by': 'row of the list `things`: 6 things, 40 weapons, 40 pieces of armour, then the story, each block in its old order. `equal` and `prices` as for the other versions'}
    to = [T.magic(i) for i in range(64)]; other = differ(range(64), L.spell, lambda i: g.row('spells', to[i]), FIELDS['magic']); prices = sum(L.price(0xB0 + i) == g.row('spells', to[i])['price'] for i in range(64))
    out['magic'] = {'to': to, 'equal': [64 - len(other), 64], 'other': other, 'prices': [prices, 64], 'confidence': 'HIGH', 'by': 'the numbers of the WonderSwan Color: 1 to 32 white, 33 to 64 black'}
    other = differ(range(26), L.attack, lambda i: g.row('spells', 65 + i), FIELDS['magic']); out['attacks'] = same(26, [26 - len(other), 26], 'what monsters do stands behind the spells, 65 on, in its old order', other, shift=65)
    begin = g.begins(); other = differ(range(6), L.start, lambda c: begin[c], FIELDS['characters']) if begin else []
    out['characters'] = same(12, [6 - len(other) if begin else 0, 6], 'the same order: six classes, then the six that they become', other)
    rows = {int(k): v for k, v in W['formations'].items()}; to = [None] * 256
    for i in range(g.count('formations')): to[rows.get(i, i)] = i
    def fight(i): r = g.row('formations', i); return sorted((r['monster_%d' % k], r['fewest_%d' % k], r['most_%d' % k]) for k in range(4) if r['monster_%d' % k] != 0xFF and r['most_%d' % k])
    other = [i for i, n in enumerate(to) if n is not None and fight(n) != L.fight(i)]; n = sum(v is not None for v in to)
    out['formations'] = {'to': to, 'equal': [n - len(other), 256], 'other': other, 'confidence': 'HIGH', 'by': 'the same number to 242, then the second line-ups of 126 and 127; the rows between, which the Famicom leaves empty, are gone. `equal`: the same monsters in the same numbers'}
    shops = {v: k.replace(' ', ':') for k, v in W['shops'].items() if v is not None}; to = [None] * 71
    for n, k in L.wsc_shops.items(): to[k] = shops.get(n)
    out['shops'] = {'to': to, 'equal': [sum(v is not None for v in to), len(L.shops())], 'confidence': 'HIGH', 'by': 'a shop here is `kind:row` (0 weapons, 1 armour, 2 things, 3 black and 4 white magic, 5 the caravan). By the shops of the WonderSwan Color; inns and churches are menus of the map and are not paired'}
    maps = W['maps']; groups = {str(i): [L.wsc[m]] for i, m in enumerate(maps) if m in L.wsc}; groups['0'] = [WORLD]
    fights = [(i, L.wsc[m]) for i, m in enumerate(maps) if m in L.wsc and L.met(L.wsc[m]) and T.r.rates(m)]; meets = 0
    for i, k in fights:
        head = g.map(i).head[4]; meets += head != 255 and [rows.get(v, v) for v in g.row('groups', head).values()] == L.met(k)
    out['maps'] = {'groups': groups, 'equal': [len({v[0] for v in groups.values()}), MAPS + 1], 'witness': {'fights': [meets, len(fights)]}, 'confidence': 'HIGH', 'by': 'its 68 maps are those of the WonderSwan Color without the insides of shops, inns and churches. `witness`: maps with battles that have the same eight formations. 256: the world'}
    boxes = g.chests(); there = {}; alike = 0
    def held(i): _m, _x, _y, thing, gil = boxes[i]; return ('gil', gil) if gil is not None else ('thing', g.thing_wsc(thing))
    mine = lambda k: (lambda h: h if h[0] == 'gil' else ('thing', T.item(h[1])))(L.holds(k))
    for i, n in enumerate(W['chests']):
        k = L.wsc_chests.get(n)
        if n is None and boxes: k = next((c for c in sorted(L.chests() - set(L.wsc_chests.values())) if mine(c) == held(i)), None)          # an event on the WonderSwan Color, a chest again here
        if k is not None: there[str(i)] = k; alike += bool(boxes) and mine(k) == held(i)
    out['chests'] = {'from': there, 'equal': [len(set(there.values())), len(L.chests())], 'holds': [alike, len(there)], 'confidence': 'HIGH', 'by': 'chest of this version (its place in the lists of the program): chest of the Famicom, through the WonderSwan Color; the two that an event had taken over are chests again. `holds`: pairs that hold the same'}
    lines = W['lines']; there = {str(i): n for i, n in enumerate(lines) if n is not None and n < LINES}
    out['messages'] = {'from': there, 'equal': [len(set(there.values())), LINES], 'there': len(lines), 'confidence': 'HIGH', 'by': 'a line has no number here: it is told by its place among all lines in the order of maps and scripts (ff1_imode.Game.lines). By its words, which are those of the WonderSwan Color with kanji put in'}
    scripts, mine, _scenes = L.people_there; said = collections.defaultdict(set); pair = {}; done = set()
    for (m, script, _t), n in zip(g.lines(), lines):
        if m is not None and n is not None: said[m, script].add(n)
    for i, m in enumerate(maps):
        here = {str(e[1]) for e in T.stands(m) if e[0] != 1}
        for p in g.map(i).people:
            lines_ = said.get((i, p.script))
            if not lines_: continue
            scores = {n: len(lines_ & T.script(int(n))[0]) / len(lines_ | T.script(int(n))[0]) for n in here if n in scripts and lines_ & T.script(int(n))[0]}
            if scores: best = max(scores, key=lambda n: (scores[n], -int(n))); pair['%d:%d' % (i, p.script)] = scripts[best]; done.update(scripts[best])
    out['events'] = {'groups': pair, 'equal': [len(done), len(L.kinds_that_stand)], 'confidence': 'MEDIUM', 'by': 'an event here is `map:script`. The person of the paired map whose script says the same lines as one of the WonderSwan Color, and through it the kind of person of the Famicom'}
    to = [None] * (SONGS + 1); import song_match, mfi
    tunes = {i: t for i, t in ((i, song_match.song(mfi.Song(b).midi())) for i, b in enumerate(g.songs())) if t}
    for k, v in L.wsc_songs.items():
        a = L.color_tune(v); best = max(tunes, key=lambda i: song_match.alike(a, tunes[i])) if a else None
        if best is not None and song_match.alike(a, tunes[best]) >= 0.45: to[k] = best
    out['songs'] = {'to': to, 'equal': [sum(v is not None for v in to), SONGS], 'heard': melodies(L, files, 'imode', to), 'confidence': 'HIGH', 'by': 'the same tune as the song of the WonderSwan Color (tools/song_match.py)'}
    return out


# ---------------------------------------------------------------- everything
def build(paths, old=None):
    import ff1_nes, ff1_wsc, song_match
    import functools
    kinds = {k: {'rows': 0, 'editions': dict((old or {}).get('kinds', {}).get(k, {}).get('editions', {}))} for k in KINDS}
    L = Lead(ff1_nes.Rom(paths[LEAD])); L.kinds_that_stand = {p[0] for m in range(MAPS) for p in L.media.people(m)}
    for k, n in zip(KINDS, (128, THINGS - len(NOTHING), 64, 26, 12, 256, len(L.shops()), MAPS + 1, 256, PEOPLE, LINES, SONGS)): kinds[k]['rows'] = n
    BUILT.clear()
    def put(name, pairs):
        BUILT.add(name)
        for k, p in pairs.items(): kinds[k]['editions'][name] = p
    for name in CARTRIDGES:
        if name in paths:
            disk = name.startswith('msx'); put(name, cartridge(L, (__import__('ff1_msx') if disk else ff1_nes).Rom(paths[name]), name, disk))
    if 'wsc-japan' in paths:
        import ff1_wsc_sound
        L.color = Color(ff1_wsc.Rom(paths['wsc-japan'])); w = L.color.r; L.wsc = w.famicom(); L.wsc_shops = ff1_wsc.places(ff1_wsc.BOOK['shops']); L.wsc_chests = w.pairs('chests'); S = ff1_wsc_sound.Sound(w)
        L.tune = functools.lru_cache(None)(lambda n: song_match.song(L.midi(n)))
        @functools.lru_cache(None)
        def color_tune(n):
            try: return song_match.song(S.midi(n))
            except (ValueError, IndexError): return []
        L.color_tune = color_tune; L.color_sound = S; L.wsc_songs = songs_there(L); L.people_there = people(L); files = {}
        put('wsc-japan', later(L, L.color, 'wsc-japan', files))
        if 'psx-usa' in paths: import ff1_psx; files['psx'] = ff1_psx.Disc(paths['psx-usa']); put('psx-usa', later(L, Disc(files['psx']), 'psx-usa', files))
        if 'gba-usa' in paths: import ff1_gba; files['gba'] = paths['gba-usa']; put('gba-usa', later(L, Dawn(ff1_gba.Rom(paths['gba-usa'])), 'gba-usa', files))
        if 'imode' in paths: import ff1_imode; files['imode'] = ff1_imode.Game(paths['imode']); put('imode', phone(L, files['imode'], files))
        import ff1_psp
        for name in ('3ds-japan', 'android-old', 'psp-europe'):
            if name in paths and (name != 'psp-europe' or '3ds-japan' in paths): put(name, later(L, Anniversary(ff1_psp.Game(paths[name], *([paths['3ds-japan']] if name == 'psp-europe' else []))), name, files))
    return {'about': 'Final Fantasy: the numbers of every version told as numbers of the first Famicom cartridge (Japan, Rev 0A). Numbers only; made and checked by tools/ff1_concord.py. Evidence: docs/games/ff1-concord.md',
            'lead': LEAD, 'editions': {k: v[0] for k, v in EDITIONS.items()}, 'kinds': kinds}


def find(root, game, patterns):
    for p in patterns:
        hits = sorted(glob.glob(os.path.join(glob.escape(root), 'Analysis', game, p)))
        if hits: return hits[0]
    return None


def wanted(M, game, root, given=None):
    """{version: its file} of what is found under the root or was given by option, the files needed beside a version too."""
    paths = {}
    for name, (option, patterns) in [*((n, v[1:]) for n, v in M.EDITIONS.items()), *getattr(M, 'BESIDE', {}).items()]:
        hit = getattr(given, option.replace('-', '_'), None) or (find(root, game, patterns) if root else None)
        if hit: paths[name] = hit
    return paths


def run(module, game, doc):
    """The command line, shared with tools/ff2_concord.py."""
    M = module; ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('--root')
    for _name, (_w, option, _p) in M.EDITIONS.items(): ap.add_argument('--' + option)
    for x in ('check', 'build', 'summary'): ap.add_argument('--' + x, action='store_true')
    ap.add_argument('--of', nargs=2, metavar=('KIND', 'NUMBER')); ap.add_argument('--from', dest='edition', default=M.LEAD, choices=sorted(M.EDITIONS))
    for _name, (option, _p) in getattr(M, 'BESIDE', {}).items(): ap.add_argument('--' + option)
    a = ap.parse_args()
    if a.summary: base.summary(M.load()); return 0
    if a.of:
        n = int(a.of[1]) if a.of[1].lstrip('-').isdigit() else a.of[1]
        for e, v in M.Concord().across(a.of[0], n, a.edition).items(): print('%-15s %s' % (e, ', '.join(map(str, v)) or '-'))
        return 0
    paths = wanted(M, game, a.root, a)
    if M.LEAD not in paths: ap.error('the Japanese cartridge is needed: --%s or --root' % M.EDITIONS[M.LEAD][1])
    with open(paths[M.LEAD], 'rb') as f: whole = f.read()
    if zlib.crc32(whole[16:16 + 0x40000]) != M.LEAD_SUM: ap.error('--%s must be %s: every number here is one of that version. Give other cartridges by their own options.' % (M.EDITIONS[M.LEAD][1], M.LEAD_NAME))
    old = M.load() if os.path.exists(M.DATA) else None; new = json.loads(json.dumps(M.build(paths, old)))
    if a.build:
        with open(M.DATA, 'w', encoding='utf-8') as f: json.dump(new, f, ensure_ascii=False, separators=(',', ':')); f.write('\n')
        base.summary(new); return 0
    bad = 0
    for k in M.KINDS:
        for name, p in new['kinds'][k]['editions'].items():
            if name not in M.BUILT: continue
            ok = old is not None and old['kinds'][k]['editions'].get(name) == p; bad += not ok
            print('%s %-10s %-15s %d of %d, %s' % ('ok  ' if ok else 'FAIL', k, name, *p['equal'], p['confidence']))
    print('versions rebuilt: ' + (', '.join(e for e in M.EDITIONS if e in M.BUILT) or 'none'))
    for e in paths:
        if e in M.EDITIONS and e != M.LEAD and e not in M.BUILT: print('not rebuilt: %s, which is told through %s: give that too' % (e, ' and '.join(x for x in M.NEEDS[e] if x not in paths)))
    return 1 if bad or not M.BUILT else 0


def main(): return run(sys.modules[__name__], 'ff1', __doc__)


if __name__ == '__main__': sys.exit(main())
