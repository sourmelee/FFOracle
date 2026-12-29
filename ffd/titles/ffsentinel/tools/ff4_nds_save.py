#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): the saved game on the cartridge's chip, read, printed, sealed and proved.

  python3 tools/ff4_nds_save.py --check GAME.nds                 the program's own routines write, accept and load saves on the bench; this reader agrees
  python3 tools/ff4_nds_save.py FILE.sav [--rom GAME.nds]        what the file holds, with the game's names when the cartridge is given
  python3 tools/ff4_nds_save.py FILE.sav --slot 1 [--rom ...]    one saved game whole (1 to 3, or q for the quicksave)
  python3 tools/ff4_nds_save.py FILE.sav --shared [--rom ...]    what all games share: Whyt's battles, his face, the best results of the small games

The chip holds 64 KB (kind 1001h, 0205C470). FILE is its image: 65,536 bytes, alone or with an emulator's own bytes behind (.dsv) or 500 in front (.duc).

Forms (HIGH where a routine is named; --check runs them):
  0000h, 3DC0h, 7B80h  three saved games of 3DC0h bytes; B940h the quicksave, the same form; F730h the shared part, 890h bytes; FFE0h "This card was initialized."
  Head, 30h bytes, as FF3's: "cd1000", at 07h "BABil" (02046908), 0Eh the date in six bytes (02046988), 14h u16 20h the version (0204693C), 18h how many games
    the console wrote since it was switched on, 1Ch the sum of the u32 words of the body (02047808), 20h bytes of the body, 3D90h or 860h.
  A game is accepted with the right mark, version, size and sum (02083010) and when one of its five members is there (02082D10). After loading a quicksave
    its head is wiped (02082F4C), so it loads once.
  The body is the memory of the game itself, 020D60A0, written as it stands. Its parts begin with four letters: PRTY, WRLD, VSTY, BTTL, EVNT, PLSR, NAVI.
    Places below count from the head, as the program does.
  Flags are packed for the save: two banks of 1,000 bits, 131 bytes each (02081AA8). Flag i is bit i % 8 of byte i // 8 + i % 8, a slip of the program that its
    loader (02081C7C) shares, so nothing is lost. The third bank and the scripts' numbers are not saved.
  The squares walked (150 rows of 96 bytes, a bit for each of 32 x 24; NAVI says which map each row is of) are packed (02080EC4): form 0 is the console's run
    lengths (30h), or, when that takes 1607h bytes or more, form 1, its LZ77 (10h). The sum of the open 3840h bytes is their CRC-32.
Read-only on its input. Nothing here is a real save: none was at hand; the checks let the cartridge's program write them.
"""
import argparse
import os
import random
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CHIP, SLOT, HEAD, BODY_SIZE = 0x10000, 0x3DC0, 0x30, 0x3D90
QUICK, SHARED, SHARED_SIZE, MARK = 0xB940, 0xF730, 0x890, 0xFFE0
VERSION, INITIALIZED = 0x20, b'This card was initialized.'
MEMBERS, MEMBER, WHO = 0xA4, 0x1C0, 14
PACKED, PACKED_MOST, MAPS, MAP_BYTES = 0x27B0, 0x1607, 150, 96
OPEN = MAPS * MAP_BYTES

#: (place in the game, bytes, name, note, how sure)
BODY = (
    (0x0030, 0x064, 'shown', 'for the menu of saved games, made when saving (02082370): five members of 20 bytes: who, level, there, HP, most HP, MP, most MP, conditions', 'HIGH'),
    (0x0094, 0x008, 'shown_more', 'gil, hours (at most 99), minutes, order of the rows, times finished', 'HIGH'),
    (0x00A0, 0x004, 'settings', 'bits (020F24F0): wait 0, speed of battle 1 to 3, run 6; second byte: language 0 to 2, subtitles 3, voices 4. Bits 4 and 5 of the first (020DBEC8) are in no menu', 'HIGH, bits 4 and 5 LOW'),
    (0x00A4, 0x1880, 'members', 'fourteen of 1C0h bytes in the order of all tables (02081DA4); the fifteenth, Golbez, is not saved', 'HIGH'),
    (0x1924, 0x0B4, 'whyt', 'name, his five values at 1Ah, the commands of his list at 74h, his look at 90h, his comment at 92h (020813AC)', 'HIGH; 20h to 73h, his numbers for a battle of two consoles, LOW'),
    (0x19D8, 0x004, 'mark_party', 'PRTY', 'HIGH'),
    (0x19DC, 0x004, 'walks', 'which member walks on the map (02081E10)', 'HIGH'),
    (0x19E0, 0x604, 'items', '384 of i16 thing, u8 count up to 99, i8 set aside in battle; then how many (0207DE10)', 'HIGH'),
    (0x1FE4, 0x204, 'key_items', '128 of the same and how many (0207DE18)', 'HIGH'),
    (0x21E8, 0x004, 'gil', '02081E34', 'HIGH'),
    (0x21EC, 0x004, 'seconds', 'time played (02081A58)', 'HIGH'),
    (0x21F0, 0x001, 'rows', '0: places 1, 3, 5 in front; 1: places 2, 4 (0206E7D8)', 'HIGH'),
    (0x21F1, 0x001, 'finished', 'goes up by one when a game with flag 987 of bank 0 is saved (02081BF0), 255 at most', 'HIGH'),
    (0x21F2, 0x022, 'name_50', 'the name that messages call %chr50% (0207572C)', 'HIGH'),
    (0x2214, 0x00C, 'ship_more', 'a place of the ships\' record (at 100h) with two bytes behind it', 'LOW'),
    (0x2220, 0x002, 'ship_bytes', 'the two bytes', 'LOW'),
    (0x2224, 0x004, 'mark_world', 'WRLD', 'HIGH'),
    (0x2228, 0x010, 'map', 'the map (020907D8)', 'HIGH'),
    (0x2238, 0x00C, 'at', 'where the party stands: x, y, z, 4096 to the unit', 'HIGH'),
    (0x2244, 0x006, 'turned', 'three angles', 'HIGH'),
    (0x224C, 0x060, 'vehicles', 'eight places of x, y, z; six are used', 'HIGH'),
    (0x22AC, 0x030, 'vehicles_turned', 'their angles', 'HIGH'),
    (0x22DC, 0x004, 'mark_vehicles', 'VSTY', 'HIGH'),
    (0x22E0, 0x008, 'vehicles_state', 'a byte each', 'MEDIUM'),
    (0x22E8, 0x010, 'world_map', 'the square of a world left last (020900C0)', 'MEDIUM'),
    (0x22F8, 0x00C, 'world_at', 'the place there', 'MEDIUM'),
    (0x2304, 0x006, 'world_turned', 'the angles there', 'MEDIUM'),
    (0x230A, 0x001, 'has_returns', '1 when the next three are set', 'HIGH'),
    (0x230B, 0x020, 'returns', 'two names of maps kept for the way back (0209BE0C)', 'MEDIUM'),
    (0x232C, 0x018, 'returns_at', 'their places', 'MEDIUM'),
    (0x2344, 0x00C, 'returns_turned', 'their angles', 'MEDIUM'),
    (0x2350, 0x00C, 'ships_place', 'one more place of the ships\' record (020904C0)', 'LOW'),
    (0x235C, 0x004, 'mark_battle', 'BTTL', 'HIGH'),
    (0x2360, 0x001, 'auto_battle', 'battles run by themselves, set with X in battle (020FD290)', 'HIGH'),
    (0x2361, 0x004, 'mark_events', 'EVNT', 'HIGH'),
    (0x2365, 0x107, 'flags', 'two banks of 1,000 bits, 131 bytes each and one more for the last bit; flag i is bit i % 8 of byte i // 8 + i % 8', 'HIGH'),
    (0x246C, 0x004, 'mark_monsters', 'PLSR', 'HIGH'),
    (0x2470, 0x200, 'monsters', '256 of u16: bits 0 beaten, 1 not looked at yet, 2 scanned; from bit 4 on how many, 999 at most (02098838)', 'HIGH, bit 1 MEDIUM'),
    (0x2674, 0x004, 'mark_maps', 'NAVI', 'HIGH'),
    (0x2678, 0x001, 'walked_form', '0 run lengths, 1 LZ77', 'HIGH'),
    (0x267C, 0x004, 'walked_sum', 'CRC-32 of the open squares', 'HIGH'),
    (0x2680, 0x001, 'maps_known', 'how many rows are in use', 'HIGH'),
    (0x2682, 0x12C, 'maps', '150 of i16: which map a row of squares is of, -1 none', 'HIGH'),
    (0x27B0, 0x1610, 'walked', 'the squares, packed', 'HIGH'),
)
PLACE = {name: (at, size) for at, size, name, *_ in BODY}

#: (offset, struct code, name) in a member, HIGH by the routines that read them (0206B2A8 and on)
FIELDS = ((0x00, 'B', 'level'), (0x01, 'B', 'byte_01'), (0x04, 'i', 'experience'), (0x08, 'B', 'hp_level'), (0x0A, 'H', 'hp_own'), (0x0C, 'i', 'hp'), (0x10, 'i', 'hp_most'),
          (0x14, 'i', 'mp'), (0x18, 'i', 'mp_most'), (0x1C, 'Q', 'conditions'), (0x180, 'i', 'auto_command'), (0x1BC, 'H', 'mp_own'))
GEAR = ('right hand', 'left hand', 'head', 'body', 'arms')
STATS = ('strength', 'stamina', 'speed', 'intellect', 'spirit')                      # 0206AA50 takes them from the growth table, where speed stands before stamina
#: spells known: (offset, places) and u32 count behind: 02068DD8; the class decides which numbers a list takes (0206B880)
SPELLS = (('white', 0x30, 40), ('black', 0x84, 40), ('summons', 0xD8, 32), ('songs', 0x11C, 16), ('ninjutsu', 0x140, 16))
#: abilities known: (first number, offset, bytes), bits (02067EBC, 02068174)
KNOWN = ((0, 0x184, 0x20), (1500, 0x1A4, 4), (4000, 0x1A8, 5), (4500, 0x1AD, 5), (4800, 0x1B2, 2), (4900, 0x1B4, 2))


# --------------------------------------------------------------- the console's two forms of packing

def lengths(d):
    """Packed by run lengths as 02009FEC does: runs of three and more, up to 130; words of up to 128."""
    out, i, n = bytearray(struct.pack('<I', len(d) << 8 | 0x30)), 0, len(d)
    while i < n:
        k = 0
        while k < 0x80 and i + k < n and not (i + k + 2 < n and d[i + k] == d[i + k + 1] == d[i + k + 2]): k += 1
        if k: out.append(k - 1); out += d[i:i + k]; i += k
        if k < 0x80 and i + 2 < n and d[i] == d[i + 1] == d[i + 2]:
            k = 3
            while k < 0x82 and i + k < n and d[i + k] == d[i]: k += 1
            out += bytes((0x80 | k - 3, d[i])); i += k
    return bytes(out)


def opened(d):
    """A packed block of either form, open."""
    kind, size = d[0], struct.unpack_from('<I', d)[0] >> 8
    out, p = bytearray(), 4
    while len(out) < size:
        head = d[p]; p += 1
        if kind == 0x30:
            if head & 0x80: out += bytes((d[p],)) * ((head & 0x7F) + 3); p += 1
            else: out += d[p:p + head + 1]; p += head + 1
        elif kind == 0x10:
            for bit in range(7, -1, -1):
                if len(out) >= size: break
                if head >> bit & 1:
                    back = (d[p] & 0xF) << 8 | d[p + 1]
                    for _ in range((d[p] >> 4) + 3): out.append(out[-back - 1])
                    p += 2
                else: out.append(d[p]); p += 1
        else: raise ValueError('a packing of kind %02Xh' % kind)
    return bytes(out[:size])


def total(data):
    return sum(x for x, in struct.iter_unpack('<I', data[:len(data) & ~3])) & 0xFFFFFFFF


def seal(body, count=1, date=(26, 12, 29, 2, 12, 0, 0)):
    """A body with the head the program would give it."""
    y, mo, d, week, h, mi, s = date
    head = bytearray(HEAD)
    head[:6], head[7:12] = b'cd1000', b'BABil'
    head[0x0E:0x14] = bytes((y, mo, d | week << 5, h, mi, s))
    struct.pack_into('<H2xIII', head, 0x14, VERSION, count, total(body), len(body))
    return bytes(head) + bytes(body)


def letters(b):
    t = bytes(b).decode('utf-16-le', 'replace')
    return t.split('\0')[0]


class Head:
    def __init__(self, data, size):
        self.raw = data = bytes(data)
        self.magic, self.date6 = data[7:12], data[0x0E:0x14]
        y, mo, d, h, mi, s = self.date6
        self.date = '%04d-%02d-%02d %02d:%02d:%02d' % (2000 + (y & 0x7F), mo & 15, d & 31, h & 31, mi & 63, s & 63)
        self.version = struct.unpack_from('<H', data, 0x14)[0]
        self.count, self.sum, self.size = struct.unpack_from('<3I', data, 0x18)
        self.why = None
        if self.magic != b'BABil': self.why = 'empty' if len(set(data[:HEAD])) == 1 else 'no game of this program'
        elif self.version != VERSION: self.why = 'another version, %Xh' % self.version
        elif self.size != size: self.why = 'a size of %Xh' % self.size
        elif total(data[HEAD:HEAD + size]) != self.sum: self.why = 'the sum is wrong'


class Game(Head):
    """One saved game; `why` says why the program would refuse it, None when it is good."""

    def __init__(self, data):
        super().__init__(data, BODY_SIZE)
        if self.why is None and not any(self.raw[HEAD + 20 * i + 2] for i in range(5)): self.why = 'nobody is in the party'

    def part(self, name):
        at, size = PLACE[name]
        return self.raw[at:at + size]

    def number(self, name):
        return int.from_bytes(self.part(name), 'little')

    def text(self, name, at=0):
        return self.part(name)[at:at + 16].split(b'\0')[0].decode('latin-1')

    def shown(self):
        """[{who, level, hp ...}] of the five places."""
        out = []
        for i in range(5):
            who, level, there, hp, most, mp, mp_most, conditions = struct.unpack_from('<3Bx4hQ', self.part('shown'), 20 * i)
            if there: out.append({'place': i, 'who': who, 'level': level, 'hp': hp, 'hp_most': most, 'mp': mp, 'mp_most': mp_most, 'conditions': conditions})
        return out

    def member(self, who):
        m = self.part('members')[MEMBER * who:MEMBER * (who + 1)]
        d = {n: struct.unpack_from('<' + c, m, o)[0] for o, c, n in FIELDS}
        d['gear'] = dict(zip(GEAR, struct.unpack_from('<5h', m, 0x24)))
        d['spells'] = {n: list(struct.unpack_from('<%dh' % min(places, struct.unpack_from('<I', m, o + 2 * places)[0]), m, o)) for n, o, places in SPELLS}
        d['commands'] = list(struct.unpack_from('<7i', m, 0x164))
        d['known'] = [first + i for first, o, size in KNOWN for i in range(8 * size) if m[o + i // 8] >> i % 8 & 1]
        d['stats'] = dict(zip(STATS, m[0x1B6:0x1BB]))
        d['raw'] = m
        return d

    def things(self, name='items'):
        """[(number, count)] of a list, as many as it says it holds."""
        b = self.part(name)
        n = min(struct.unpack_from('<I', b, len(b) - 4)[0], len(b) // 4 - 1)
        return [struct.unpack_from('<hB', b, 4 * i) for i in range(n)]

    def beaten(self):
        """[(monster, how many, bits)] of those met."""
        return [(i, v >> 4, v & 15) for i, (v,) in enumerate(struct.iter_unpack('<H', self.part('monsters'))) if v]

    def flags(self, bank):
        b = self.part('flags')[0x83 * bank:]
        return [i for i in range(1000) if b[i // 8 + i % 8] >> i % 8 & 1]

    def places(self, name='vehicles'):
        return [tuple(v / 4096 for v in x) for x in struct.iter_unpack('<3i', self.part(name))]

    def settings(self):
        a, b = self.part('settings')[:2]
        return {'battle mode': 'Wait' if a & 1 else 'Active', 'battle speed': (a >> 1 & 7) + 1, 'bits 4 and 5': a >> 4 & 3, 'movement': 'Run' if a >> 6 & 1 else 'Walk',
                'language': b & 7, 'subtitles': b >> 3 & 1, 'voices': b >> 4 & 1}

    def walked(self):
        """{map: 96 bytes of squares}; None when the packed block is spoilt."""
        try: d = opened(self.part('walked'))
        except (ValueError, IndexError): return None
        if len(d) != OPEN or zlib.crc32(d) != self.number('walked_sum'): return None
        return {m: d[MAP_BYTES * i:MAP_BYTES * (i + 1)] for i, (m,) in enumerate(struct.iter_unpack('<h', self.part('maps'))) if m >= 0}


class Shared(Head):
    """What all games share (02082970)."""

    def __init__(self, data):
        super().__init__(data, SHARED_SIZE - HEAD)
        self.last = struct.unpack_from('b', self.raw, 0x876)[0]                                   # the game loaded or saved last
        self.played = dict(zip(('battles', 'won', 'lost'), struct.unpack_from('<3H', self.raw, 0x30)))
        self.face, self.colours = self.raw[0x450:0x650], self.raw[0x650:0x670]                    # 32 x 32 of 4 bits, 16 colours

    def opponents(self):
        """[(three texts, year, month, day, six bytes)] of the ten met last (02081760, 0208170C)."""
        out = []
        for i in range(10):
            b = self.raw[0x36 + 0x68 * i:0x36 + 0x68 * (i + 1)]
            v = struct.unpack_from('<H', b, 0x60)[0]
            if v: out.append(([letters(b[k:k + 32]) for k in (0, 32, 64)], 2000 + (v & 0x7F), v >> 7 & 15, v >> 11, b[0x62:0x68]))
        return out

    def best(self):
        """Five small games with their three best: (points or None, five members (number, level?, ?), date, six bytes) (02094860)."""
        out = []
        for g in range(5):
            rows = []
            for k in range(3):
                b = self.raw[0x6B4 + 0x5A * g + 0x1E * k:][:0x1E]
                v = struct.unpack_from('<H', b, 0x16)[0]
                rows.append((struct.unpack_from('<h', b)[0], [struct.unpack_from('<HBB', b, 2 + 4 * i) for i in range(5)], (2000 + (v & 0x7F), v >> 7 & 15, v >> 11), b[0x18:]))
            out.append(rows)
        return out


class Save:
    """The chip's image."""

    def __init__(self, data):
        data = bytes(data)
        if data[:4] == b'ARDS' and len(data) >= CHIP + 500: data = data[500:]
        if len(data) < CHIP: raise ValueError('%d bytes; the chip of this cartridge has %d' % (len(data), CHIP))
        self.raw = data = data[:CHIP]
        self.games = [Game(data[SLOT * i:SLOT * (i + 1)]) for i in range(3)]
        self.quick = Game(data[QUICK:QUICK + SLOT])
        self.shared = Shared(data[SHARED:SHARED + SHARED_SIZE])
        self.initialized = data[MARK:].startswith(INITIALIZED)


# --------------------------------------------------------------- printing

WHO_NAMES = ('Cecil (dark knight)', 'Cecil (paladin)', 'Kain', 'Rosa', 'Rydia (child)', 'Rydia', 'Tellah', 'Porom', 'Palom', 'Edward', 'Yang', 'Cid', 'Edge', 'Fusoya', 'Golbez')


def clock(seconds):
    return '%d:%02d:%02d' % (seconds // 3600, seconds // 60 % 60, seconds % 60)


class Names:
    """Numbers as the game's words, from the cartridge; without one the numbers stay."""

    def __init__(self, rom=None):
        self.things, self.monsters, self.place, self.conditions, self.map = {}, [], None, {}, lambda n: 'map %d' % n
        if not rom: return
        import ff4_nds
        import ff4_nds_maps
        g = self.game = ff4_nds.Game(rom)
        maps = ff4_nds_maps.Maps(g)
        self.things = {k: ' '.join(g.plain(v).split()) for k, v in g.names().items()}
        self.monsters = g.monster_names()
        self.place = lambda name: ' '.join((maps.place(name) or '').split()) if name else ''
        self.conditions = g.conditions

    def thing(self, n):
        return self.things.get(n, str(n))

    def monster(self, n):
        return self.monsters[n] if isinstance(self.monsters, dict) and n in self.monsters or isinstance(self.monsters, list) and n < len(self.monsters) else str(n)


def told(save, names):
    out = ['Initialized: %s' % ('yes' if save.initialized else 'no')]
    for label, g in [('Slot %d' % (i + 1), g) for i, g in enumerate(save.games)] + [('Quicksave', save.quick)]:
        if g.why: out.append('%s: %s' % (label, g.why)); continue
        party = ', '.join('%s, level %d' % (WHO_NAMES[m['who']] if m['who'] < 15 else m['who'], m['level']) for m in g.shown())
        where = names.place(g.text('map')) if names.place else ''
        out.append('%s: %s; %s; %s gil; %s; written %s%s' % (label, '%s (%s)' % (where, g.text('map')) if where else g.text('map'), clock(g.number('seconds')), format(g.number('gil'), ','), party, g.date,
                                                             ', finished %d times' % g.number('finished') if g.number('finished') else ''))
    s = save.shared
    out.append('Shared: %s' % (s.why or 'Whyt fought %(battles)d battles, won %(won)d, lost %(lost)d' % s.played + '; the last game was %d' % (s.last + 1)))
    return out


def whole(g, names):
    """Everything known of one saved game."""
    if g.why: return [g.why]
    x, y, z = g.places('at')[0]
    out = ['%s, %s, %s gil, written %s' % (g.text('map'), clock(g.number('seconds')), format(g.number('gil'), ','), g.date),
           'Settings: ' + ', '.join('%s %s' % kv for kv in g.settings().items()), 'Stands at %.1f %.1f %.1f; vehicles %s' % (x, y, z, '; '.join('%d at %.0f %.0f' % (i, p[0], p[2]) for i, p in enumerate(g.places()[:6]) if any(p)))]
    party = {m['who']: m['place'] + 1 for m in g.shown()}
    for who in range(WHO):
        m = g.member(who)
        out += ['', '%s%s: level %d, %d experience, HP %d/%d, MP %d/%d%s' % (WHO_NAMES[who], ' (place %d)' % party[who] if who in party else '', m['level'], m['experience'], m['hp'], m['hp_most'], m['mp'], m['mp_most'],
                                                                         ', conditions %Xh' % m['conditions'] if m['conditions'] else ''),
                '  ' + ', '.join('%s %d' % kv for kv in m['stats'].items()), '  ' + ', '.join('%s %s' % (k, names.thing(v)) for k, v in m['gear'].items() if v > 0),
                '  commands ' + ', '.join(names.thing(n) for n in m['commands'] if n > 0) + '; by itself ' + names.thing(m['auto_command'])]
        out += ['  %s: %s' % (k, ', '.join(names.thing(n) for n in v)) for k, v in m['spells'].items() if v]
    for name, title in (('items', 'Items'), ('key_items', 'Key items')):
        out += ['', title + ':'] + ['  %d x %s' % (count, names.thing(n)) for n, count in g.things(name)]
    out += ['', 'Monsters: ' + ', '.join('%s %d' % (names.monster(n), count) for n, count, _bits in g.beaten())]
    out += ['Flags set in bank %d: %s' % (b, ' '.join(map(str, g.flags(b)))) for b in range(2)]
    w = g.walked()
    out.append('Squares walked: ' + ('the packed block is spoilt' if w is None else ', '.join('%s %d' % (names.map(m), sum(bin(b).count('1') for b in d)) for m, d in w.items())))
    return out


def shared(s):
    if s.why: return [s.why]
    out = ['Battles %(battles)d, won %(won)d, lost %(lost)d' % s.played, 'Whyt\'s face: %s' % ('drawn' if set(s.face) != {0x11} else 'as it was at first')]
    out += ['Met %d-%02d-%02d: %s' % (y, mo, d, ' / '.join(t for t in texts if t)) for texts, y, mo, d, _a in s.opponents()]
    for i, rows in enumerate(s.best()): out.append('Small game %d: %s' % (i + 1, ', '.join('%d (%d-%02d-%02d)' % (p, *when) for p, _m, when, _a in rows if p >= 0) or 'none yet'))
    return out


# --------------------------------------------------------------- the program itself

class Chip:
    """The cartridge's program and a chip of 64 KB beside it."""
    GAME, DEVICE, SHARE, STATE, TIME, FLAGS, OPEN_AT, PARTY = 0x020D60A0, 0x020BD5D8, 0x020D1FD0, 0x020D14E0, 0x020BE334, 0x020CBDAC, 0x020D2860, 0x020CCCC0

    def __init__(self, rom, date=(26, 12, 29, 2, 12, 34, 56), begun=False):
        import ff4_nds_rules
        self.bench = ff4_nds_rules.Bench(rom)
        if begun: self.bench.start().new_game()
        c = self.c = self.bench.c
        self.chip, self.date, self.traffic, self.forms, self.waiting = bytearray(b'\xff' * CHIP), date, [], [], False

        def move(c):
            """020119B4(from, to, bytes ...): the chip's side is the small address."""
            a, b, n = c.r[0], c.r[1], c.r[2]
            self.traffic.append((a, b, n))
            if a < CHIP: c.put(b, bytes(self.chip[a:a + n]))
            else: self.chip[b:b + n] = c.bytes(a, n)
            return 1

        def tell(c):
            y, mo, d, week, h, mi, s = date
            c.put(c.r[0], struct.pack('<4I', y, mo, d, week)); c.put(c.r[1], struct.pack('<3I', h, mi, s))
            return 0

        def packs(c):
            """02080EA0, is the packing done? The thread that packs by LZ77 (woken by 020067D0) does its work when the program asks (02080E74 with the record at 020D1510)."""
            if self.waiting:
                keep, stack = list(c.r), c.stack
                self.waiting = False
                self.forms.append(1)
                c.stack = c.r[13] - 64
                c.call(0x02080E74, 0x020D1510, limit=60000000)
                c.stack, c.r[:] = stack, keep
            return c.read(self.STATE + 1, 1)

        def wake(c):
            self.waiting = True
        for at, fn in ((0x020119B4, move), (0x020119A0, lambda c: 1), (0x02011844, lambda c: 1), (0x0201116C, lambda c: 0), (0x0201115C, lambda c: 0), (0x020111BC, lambda c: 0),
                       (0x02006180, lambda c: 0), (0x02010C10, tell), (0x02006B28, lambda c: 0), (0x0200652C, lambda c: 1), (0x020067D0, wake), (0x02080EA0, packs), (0x02049C68, lambda c: 0)):
            c.hook(at, fn)
        self.job = self.bench.alloc(16)
        c.call(0x020469B8, self.DEVICE)
        c.call(0x02046A4C, self.DEVICE, 0x1001, SLOT, 4, 1, 0)

    def fill(self, seed, walked=0.02):
        """Chance in all the program keeps: the game's memory, the live flags, the squares, a party of `seed` % 5 + 1.
        `walked`: which part of the squares' bytes is set; None gives maps that are alike, which only LZ77 makes small."""
        c, r = self.c, random.Random(seed)
        c.put(self.GAME + HEAD, bytes(r.randrange(256) for _ in range(BODY_SIZE)))
        c.write(self.GAME + 0x246B, 0, 1)                      # the program clears one byte too few before it lays the flags down
        c.put(self.FLAGS, bytes(r.randrange(2) for _ in range(2000)))
        c.write(self.FLAGS + 987, seed & 1, 1)
        squares = bytearray(OPEN)
        alike = bytes(r.randrange(256) for _ in range(MAP_BYTES))
        for i in range(OPEN):
            if walked is None: squares[i] = r.randrange(256) if r.random() < 0.02 else alike[i % MAP_BYTES]
            elif r.random() < walked: squares[i] = r.randrange(1, 256)
        c.put(self.OPEN_AT, bytes(squares))
        c.write(self.GAME + 0x21EC, r.randrange(2000000)); c.write(self.TIME + 0x1C, r.randrange(5000))
        self.time = c.read(self.GAME + 0x21EC) + c.read(self.TIME + 0x1C)
        who = r.sample(range(WHO), seed % 5 + 1)
        for i in range(5):
            live = self.PARTY + 0x28 + 0x178 * who[i] if i < len(who) else 0
            c.write(self.PARTY + 0x14 + 4 * i, live)
            if live: c.write(live, 1, 1); c.write(live + 0x9C, who[i])
        self.party = who

    def make(self):
        """02081BF0: the memory of the game made ready for the chip."""
        self.forms.clear()
        self.c.call(0x02081BF0, self.GAME, limit=200000000)

    def save(self, slot):
        """020824F0 writes what 02081BF0 made ready; then the shared part. The program's verdict."""
        c = self.c
        c.write(self.STATE, slot if slot < 3 else -1, 1)
        self.make()
        yes = c.call(0x020824F0, self.job, limit=60000000)
        self.wait()
        c.call(0x02082694, self.job); self.wait()
        return yes

    def wait(self):
        c = self.c
        for _ in range(100):
            if not c.call(0x02047648, self.DEVICE): return
            c.call(0x02047600, self.DEVICE)
        raise RuntimeError('the chip never answers')

    def looks(self, slot):
        """02083010: 3 for a good game."""
        return self.c.call(0x02083010, slot, limit=60000000)

    def load(self, slot):
        """020827E0 reads a game into the memory, 02081D54 spreads flags, time and squares."""
        c = self.c
        c.put(self.job, bytes(16))
        c.call(0x020827E0, self.job, slot); self.wait()
        c.call(0x02081D54, self.GAME, limit=60000000)


def check(rom, rounds=6):
    lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
    spans = sorted((at, at + size) for at, size, *_ in BODY)
    ok('the parts of a game do not overlap and end with it', all(a[1] <= b[0] for a, b in zip(spans, spans[1:])) and spans[-1][1] == SLOT, '%d of %d bytes have a place in the table' % (sum(b - a for a, b in spans), BODY_SIZE))
    chip = Chip(rom)
    ok('the program reads the heads of the four places when it starts', [t[0] for t in chip.traffic] == [SLOT * i for i in range(4)], ', '.join('%Xh' % t[0] for t in chip.traffic))
    c, wrong, mine, back, refused, forms, share, last = chip.c, [], 0, 0, [], [], 0, 0
    chip.chip[MARK:MARK + 32] = INITIALIZED.ljust(32, b'\0')
    c.call(0x02082970, chip.SHARE)
    for n in range(rounds):
        slot = n % 4
        chip.fill(n, (0, 0.02, None, 0.05, None, 0.01)[n % 6])
        squares, flags, made = c.bytes(chip.OPEN_AT, OPEN), c.bytes(chip.FLAGS, 2000), c.read(chip.GAME + 0x18)
        whole_before = c.bytes(chip.GAME, SLOT)
        chip.traffic.clear()
        verdict = chip.save(slot)
        forms.append('LZ77' if chip.forms else 'run lengths')
        g = (Save(chip.chip).games + [Save(chip.chip).quick])[slot]
        w = opened(g.part('walked')) if g.why is None else None
        good = (g.why is None and w == squares and zlib.crc32(squares) == g.number('walked_sum') and g.date == '2026-12-29 12:34:56' and g.count == made + 1 and g.number('seconds') == chip.time
                and all(sorted(g.flags(b)) == [i for i in range(1000) if flags[1000 * b + i]] for b in range(2)) and [m['who'] for m in g.shown()] == chip.party
                and g.number('finished') == min(whole_before[0x21F1] + (n & 1), 255) and g.number('walked_form') == (forms[-1] == 'LZ77'))
        if not (verdict and good and (chip.GAME, SLOT * slot, SLOT) in chip.traffic): wrong.append((n, g.why, w == squares, g.date, g.count))
        same = [i for i in range(HEAD, SLOT) if g.raw[i] != whole_before[i]]
        own = [(0x30, 0xA0), (0x21EC, 0x21F2), (0x2365, 0x246C), (0x2678, 0x2680), (PACKED, SLOT)]
        if any(not any(a <= i < b for a, b in own) for i in same): wrong.append((n, 'bytes changed elsewhere', [hex(i) for i in same if not any(a <= i < b for a, b in own)][:5]))
        for m, i in zip(g.shown(), range(5)):
            live = g.member(m['who'])
            if (m['level'], m['hp'] & 0xFFFF, m['mp_most'] & 0xFFFF, m['conditions']) != (live['level'], live['hp'] & 0xFFFF, live['mp_most'] & 0xFFFF, live['conditions']): wrong.append((n, 'member', i))
        if g.number('walked_form') == 0 and g.part('walked')[:len(lengths(squares))] == lengths(squares) or forms[-1] == 'LZ77': mine += 1
        if seal(g.raw[HEAD:], g.count, chip.date) != g.raw: wrong.append((n, 'seal'))
        s = Save(chip.chip).shared
        last = slot if slot < 3 else last
        share += s.why is None and s.last == last
        if slot < 3 and chip.looks(slot) != 3: refused.append((n, 'a good game', chip.looks(slot)))
        kept = c.bytes(chip.GAME, SLOT)
        c.put(chip.GAME, bytes(SLOT)); c.put(chip.OPEN_AT, bytes(OPEN)); c.put(chip.FLAGS, bytes(2000))
        chip.load(slot)
        back += c.bytes(chip.GAME, SLOT) == kept and c.bytes(chip.OPEN_AT, OPEN) == squares and c.bytes(chip.FLAGS, 2000) == flags
        if slot < 3:
            spoilt = bytes(chip.chip)
            for at in (7, 0x14, HEAD + 0x500 + 17 * n):
                chip.chip[SLOT * slot + at] ^= 1
                if chip.looks(slot) == 3 or Save(chip.chip).games[slot].why is None: refused.append((n, at, chip.looks(slot)))
                chip.chip[:] = spoilt
    ok('%d games of chance written by the program, read here: party, flags, squares, time, date, sum, times finished' % rounds, not wrong, wrong[:2] or 'squares packed by ' + ', '.join(forms))
    ok('nothing but the menu\'s copy, the time, the flags and the squares is made when saving: the rest is the memory as it stands', not any(w[1] == 'bytes changed elsewhere' for w in wrong))
    ok('packed here by run lengths the squares give the program\'s bytes', mine == rounds, '%d of %d' % (mine, rounds))
    ok('the program loads them back into the same memory', back == rounds, '%d of %d' % (back, rounds))
    ok('it refuses another mark, another version and a changed byte, and so does this reader', not refused, refused[:2])
    ok('the shared part is written with the game and reads', share == rounds, '%d of %d' % (share, rounds))
    r = random.Random(3)
    body = bytearray(r.randrange(256) for _ in range(BODY_SIZE)); body[2] = 1
    chip.chip[:SLOT] = seal(bytes(body), 7)
    first = chip.looks(0)
    for i in range(5): body[20 * i + 2] = 0
    chip.chip[:SLOT] = seal(bytes(body), 7)
    ok('a game sealed here is taken by the program; with nobody in the party it is not', first == 3 and chip.looks(0) != 3 and Save(chip.chip).games[0].why == 'nobody is in the party')
    before = Save(chip.chip).quick.why
    c.call(0x02082F4C)
    ok('after loading the quicksave the program wipes its head', before is None and Save(chip.chip).quick.why == 'empty')
    ok('the four games, the shared part and the mark do not touch', QUICK == 3 * SLOT and SHARED >= 4 * SLOT and SHARED + SHARED_SIZE <= MARK)

    chip = Chip(rom, begun=True)
    chip.chip[MARK:MARK + 32] = INITIALIZED.ljust(32, b'\0')
    chip.save(0)
    g, names = Save(chip.chip).games[0], Names(rom)
    words = lambda who: [names.thing(n) for n in g.member(who)['commands'] if n]
    ok('a new game made by the program itself reads: Cecil alone, level 10, with Darkness; Yang with Kick; Rosa with Cure; no gil, no thing, no flag',
       [(m['who'], m['level'], m['place']) for m in g.shown()] == [(0, 10, 1)] and [g.member(i)['level'] for i in (0, 2, 6, 3)] == [10, 10, 10, 1]
       and words(0)[:2] == ['Attack', 'Darkness'] and 'Kick' in words(10) and names.thing(g.member(3)['spells']['white'][0]).endswith('Cure')
       and all(g.member(i)['stats'] == {k: names.game.table('growth_%02d' % i)[9 if i in (0, 2, 6) else 0][k] for k in STATS} for i in range(WHO))
       and not g.number('gil') and not g.things() and not g.flags(0) and g.settings()['battle mode'] == 'Wait', 'HP %d, %d experience' % (g.member(0)['hp_most'], g.member(0)['experience']))
    return lines


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('file')
    p.add_argument('--check', action='store_true', help='FILE is the cartridge')
    p.add_argument('--rom')
    p.add_argument('--slot', choices=('1', '2', '3', 'q'))
    p.add_argument('--shared', action='store_true')
    a = p.parse_args()
    if a.check:
        lines = check(a.file)
        for what, yes, note in lines: print('%-4s %s%s' % ('ok' if yes else 'FAIL', what, ' (%s)' % (note,) if note else ''))
        sys.exit(not all(yes for _w, yes, _n in lines))
    with open(a.file, 'rb') as f: save = Save(f.read())
    names = Names(a.rom)
    if a.shared: print('\n'.join(shared(save.shared)))
    else: print('\n'.join(whole(save.quick if a.slot == 'q' else save.games[int(a.slot) - 1], names) if a.slot else told(save, names)))


if __name__ == '__main__':
    main()
