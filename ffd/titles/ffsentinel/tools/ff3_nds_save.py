#!/usr/bin/env python3
"""Final Fantasy III for Nintendo DS (USA): the saved game on the cartridge's chip, read, printed, sealed and proved.

  python3 tools/ff3_nds_save.py --check GAME.nds                 the program's own routines write, accept and load saves on the bench; this reader agrees
  python3 tools/ff3_nds_save.py FILE.sav [--rom GAME.nds]        what the file holds, with the game's names when the cartridge is given
  python3 tools/ff3_nds_save.py FILE.sav --slot 1 [--rom ...]    one saved game whole (1 to 3, or q for the quicksave)

The chip holds 64 KB (kind 1001h, 0202E100). FILE is its image: 65,536 bytes, alone or with an emulator's own bytes behind (.dsv) or 500 in front (.duc).

Forms (HIGH where a routine is named; --check runs them):
  0000h, 3B10h, 7620h  three saved games of 3B10h bytes; B130h the quicksave, 3B30h bytes; EC60h Mognet's friends; FFE0h "This card was initialized."
  A saved game: 30h bytes of head, then the body. Head: "cd1000" (0202DF34), at 07h "EUReKa" (0202E908), 0Eh the date in six bytes (0202E994: year since 2000,
    month, day with the day of the week in the upper three bits, hour, minute, second), 14h u16 35h the version, 18h how many games
    the console wrote since it was switched on, this one with it (0202E8B4 counts in the memory, nothing reads it back),
    1Ch the sum of the body as u32 words (0202DB50), 20h how many bytes in all. No copy, no other test (02065B88).
  The quicksave has the same body, without the title, and 20h bytes more: "DSSV" and 28 bytes nobody sets. Loading it wipes the party, the world, the flags and the mark and writes it
    back (020684EC), so it loads once.
  Body, from 30h on: BODY below. What scripts keep in numbers (020B72B8) is not in it.
  Mognet (0206DC4C): 40h bytes for the console's Wi-Fi, at 60h 28 friends of 12 bytes and at 1B0h their names of 32, at 568h the date of the last mail, 1Ch bytes;
    three sums (CRC-32) at 584h, 588h and 58Ch; a part whose sum is wrong is wiped, not the whole.
Read-only on its input. Nothing here is a real save: none was at hand; the checks let the cartridge's program write them.
"""
import argparse
import os
import random
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CHIP, SLOT, HEAD, BODY_SIZE = 0x10000, 0x3B10, 0x30, 0x3AE0
QUICK, QUICK_SIZE, MOGNET, MARK = 0xB130, 0x3B30, 0xEC60, 0xFFE0
VERSION, INITIALIZED = 0x35, b'This card was initialized.'
MEMBER = 0x2EC

#: (offset in the body, bytes, name, address in the console's memory or None, note, how sure)
BODY = (
    (0x0000, 0x00C, 'title', None, '"EUREKA data" (02096ABC)', 'HIGH'),
    (0x0018, 0x008, 'mognet_time', 0x020C5CA4, 'when mail last went out by the air, in seconds; an hour must pass (0206D84C)', 'MEDIUM'),
    (0x0020, 0x020, 'c6410', 0x020C6410, 'cleared at the start, copied, used by nothing found', 'LOW'),
    (0x0040, 0xBB0, 'members', 0x020993D8, 'four of 2ECh bytes, in the order they stand', 'HIGH'),
    (0x0BF0, 0x008, 'guest', 0x02099F88, 'u8 1 there, u8 which (0201A1D0), u32', 'HIGH'),
    (0x0BF8, 0x600, 'items', 0x02099F90, '384 of i16 thing (-1 none), u8 count up to 99, u8', 'HIGH'),
    (0x11F8, 0x100, 'key_items', 0x0209A590, '64 of the same', 'HIGH'),
    (0x12F8, 0x600, 'chocobo', 0x0209A690, '384 of the same: what the Fat Chocobo keeps (0211E8D4)', 'HIGH'),
    (0x18F8, 0x004, 'gil', 0x0209AC90, 'at most 9,999,999', 'HIGH'),
    (0x18FC, 0x004, 'seconds', 0x0209AC94, 'time played; begins again after 999:59:59 (0202F5B0), the menu shows 99:59:59 at most (020661AC)', 'HIGH'),
    (0x1900, 0x004, 'end_seconds', 0x0209AC98, 'Clear Time: time played at the first ending (020F50D4, instruction the_end)', 'HIGH'),
    (0x1904, 0x004, 'times_cleared', 0x0209AC9C, 'by its place among the others and message 60004, which no menu shows; nothing found counts it', 'LOW'),
    (0x1908, 0x004, 'boxes_percent', 0x0209ACA0, 'Chests Opened, u8: 100 x boxes opened / 370 (0201B378)', 'HIGH'),
    (0x190C, 0x004, 'monsters_beaten', 0x0209ACA4, 'Enemies Defeated (020DCD44)', 'HIGH'),
    (0x1910, 0x004, 'battles_run', 0x0209ACA8, 'Battles Fled (020EFA68)', 'HIGH'),
    (0x1914, 0x004, 'most_damage', 0x0209ACAC, 'Max Damage (0201B414)', 'HIGH'),
    (0x1918, 0x004, 'most_hits', 0x0209ACB0, 'Max Hits (0201B3EC)', 'HIGH'),
    (0x191C, 0x004, 'boxes', 0x0209ACB4, 'boxes opened, at most 370 (0201B378)', 'HIGH'),
    (0x1920, 0x800, 'monsters', 0x020BD5BC, '256 of i16 monster, u8 1 beaten, u8, u32 how many, at most 9,999 (020DCD44)', 'HIGH'),
    (0x2120, 0x004, 'pointer', None, '0; in a quicksave the address of a table of the program', 'HIGH'),
    (0x2124, 0x001, 'steered', 0x020B95AC, 'the figure the player steers: 0 to 23 people, 24 to 27 ships (0202CD4C)', 'HIGH'),
    (0x2125, 0x001, 'leader', 0x020B95AD, 'the member whose figure walks (0202CD44)', 'HIGH'),
    (0x2126, 0x002, 'w2', 0x020B95AE, '', 'LOW'),
    (0x2128, 0x240, 'figures', 0x020B95B0, '24 of x, y, z (20.12) and three angles: where the figures of the map stand (02123538); 0 is the leader', 'HIGH'),
    (0x2368, 0x0E0, 'ships', 0x020B97F0, 'eight of x, y, z, three angles, u8 which world, u8 shown, 2 (0202CCC4, 020F64E0)', 'HIGH'),
    (0x2448, 0x004, 'riding', 0x020B98D0, 'which of the eight carries the party, -1 none (0202CC34)', 'HIGH'),
    (0x244C, 0x004, 'riding_more', 0x020B98D4, 'u8: with ship 4, whether it is in the air: another song (0206FF94)', 'LOW'),
    (0x2450, 0x004, 'allowed', 0x020B98D8, 'bits the scripts set with allow; every map sets them anew (0202C978), 800h by bit 2 of the byte at 24BEh, with flag 980 beside it', 'MEDIUM'),
    (0x2454, 0x010, 'map', 0x020B98DC, 'name of the map the party is on', 'HIGH'),
    (0x2464, 0x010, 'w3bc', 0x020B98EC, 'a second name', 'LOW'),
    (0x2474, 0x010, 'last_map', 0x020B98FC, 'the last map that is no world', 'HIGH'),
    (0x2484, 0x001, 'last_map_exit', 0x020B990C, 'the way it was left by', 'HIGH'),
    (0x2485, 0x010, 'last_world', 0x020B990D, 'the last square of a world', 'HIGH'),
    (0x2495, 0x001, 'last_world_exit', 0x020B991D, '', 'HIGH'),
    (0x2496, 0x001, 'came_in_by', 0x020B991E, 'the way in of the map to load (02123624)', 'HIGH'),
    (0x2497, 0x001, 'song', None, 'always 255 in a save, so that the song starts anew', 'HIGH'),
    (0x2498, 0x048, 'w370', 0x020B9920, 'names of the place shown last and more', 'LOW'),
    (0x24E0, 0x004, 'w3c0', 0x020B9968, '', 'LOW'),
    (0x24E4, 0x001, 'talk_and_battles', 0x020B996C, 'bits 1 and 2 (020CF9A0)', 'LOW'),
    (0x24E8, 0x004, 'message_speed', 0x020C4244, '0 slow, 1 normal, 2 quick', 'MEDIUM'),
    (0x24EC, 0x004, 'cursor', 0x020C4248, '1 the hand remembers its place', 'HIGH'),
    (0x24F0, 0x008, 'volume', 0x020C424C, 'two of 0 to 127; no menu sets them', 'MEDIUM'),
    (0x24F8, 0x004, 'c10', 0x020C4254, '1 at the start', 'LOW'),
    (0x24FC, 0x004, 'run', 0x020C4258, 'whether one walks (0) or runs (1) without a button (020D7888)', 'HIGH'),
    (0x2500, 0x004, 'hand', 0x020C425C, 'left or right hand: which of L and R does what (020CF774)', 'MEDIUM'),
    (0x2504, 0x020, 'map_file', 0x020B695C, 'name of the map to load', 'HIGH'),
    (0x2524, 0xBB8, 'flags', 0x020B7448, '3 banks of 1,000, a byte each', 'HIGH'),
    (0x30DC, 0xA00, 'letters', 0x020C52A0, 'ten letters of 100h bytes: u32 from whom (above 0: somebody of the game), u32 flag set by its coming, u32 flag of the event it opens, '
                                           'u32, name of 32 bytes at 10h, text of 160 at 30h, 46 at D0h (0206DEA0)', 'MEDIUM'),
    (0x3ADC, 0x004, 'letter_count', 0x020C5CA0, '', 'HIGH'),
)
PLACE = {name: (at, size) for at, size, name, *_ in BODY}

#: a member: offset, struct code, name (see docs/games/ff3-nds-rules.md, "A member")
FIELDS = ((0x0F, 'B', 'level'), (0x10, 'I', 'exp'), (0x18, 'i', 'hp'), (0x1C, 'i', 'hp_most'), (0x42, 'B', 'back_row'), (0x43, 'B', 'states'), (0xFC, 'i', 'job'))
GEAR = ((0x86, 'right'), (0x8A, 'left'), (0x8E, 'head'), (0x92, 'body'), (0x96, 'arms'))
VEHICLES = 8


def total(body):
    """0202DB50: the sum of u32 words."""
    return sum(struct.unpack('<%dI' % (len(body) // 4), body)) & 0xFFFFFFFF


def when(b):
    """The six bytes of a date as text, or None."""
    year, month, day, h, m, s = b[0] & 127, b[1] & 15, b[2] & 31, b[3] & 31, b[4] & 63, b[5] & 63
    return '%04d-%02d-%02d %02d:%02d:%02d' % (2000 + year, month, day, h, m, s) if month else None


def seal(body, count=1, date=(26, 12, 28, 1, 12, 0, 0), more=b''):
    """A saved game round a body of 3AE0h bytes (and the 20h bytes more of a quicksave): what the program's own writing leaves."""
    if len(body) != BODY_SIZE or len(more) not in (0, 0x20): raise ValueError('a body has %d bytes' % BODY_SIZE)
    y, mo, d, week, h, mi, s = date
    body = bytes(body) + bytes(more)
    return struct.pack('<7s7s6BH2xIII12x', b'cd1000', b'EUReKa', y & 127, mo & 15, d & 31 | week << 5, h, mi, s, VERSION, count, total(body), HEAD + len(body)) + body


class Game:
    """One saved game: the head's words, `why` it would not load (None: it would), and the fields of BODY by name."""

    def __init__(self, data, quick=False):
        self.raw = data = bytes(data)
        self.quick = quick
        self.first, self.magic = data[:7], data[7:14]
        self.date, self.version = when(data[0xE:0x14]), struct.unpack_from('<H', data, 0x14)[0]
        self.count, self.sum, self.size = struct.unpack_from('<3I', data, 0x18)
        self.body = data[HEAD:HEAD + BODY_SIZE]
        self.why = None
        if self.magic != b'EUReKa\0': self.why = 'empty' if not any(data) or set(data) == {255} else 'no game of this program (error 200)'
        elif self.version != VERSION: self.why = 'another version, %Xh (error 201)' % self.version
        elif not HEAD < self.size <= len(data): self.why = 'a size of %Xh' % self.size
        elif total(data[HEAD:self.size]) != self.sum: self.why = 'the sum is wrong (error 202)'
        elif quick and data[SLOT:SLOT + 4] != b'DSSV': self.why = 'used up: a quicksave loads once'

    def part(self, name):
        at, size = PLACE[name]
        return self.body[at:at + size]

    def number(self, name):
        return int.from_bytes(self.part(name)[:4], 'little', signed=True) if PLACE[name][1] >= 4 else self.part(name)[0]

    def text(self, name):
        return self.part(name).split(b'\0')[0].decode('latin-1')

    def members(self):
        """[{name, there, who, level, ...}] of the four, in the order they stand."""
        out = []
        for i in range(4):
            m = self.part('members')[MEMBER * i:MEMBER * (i + 1)]
            d = {'there': m[0], 'name': m[1:14].split(b'\0')[0].decode('latin-1'), 'who': m[14], 'raw': m}
            d.update((n, struct.unpack_from('<' + c, m, o)[0]) for o, c, n in FIELDS)
            d['magic'] = [tuple(m[0x20 + 2 * k:0x22 + 2 * k]) for k in range(8)]
            d['values'], d['values_worn'] = tuple(m[0x38:0x3D]), tuple(m[0x3D:0x42])
            d['gear'] = {n: struct.unpack_from('<h', m, o)[0] for o, n in GEAR if m[o + 2]}
            d['jobs'] = [tuple(m[0x104 + 20 * j:0x106 + 20 * j]) for j in range(23)]
            d['hands'] = [tuple(m[0x2DC + 3 * k:0x2DE + 3 * k]) for k in range(3)]
            out.append(d)
        return out

    def things(self, name='items'):
        """[(place, number, count)] of a list, without its empty places."""
        b = self.part(name)
        return [(i, *struct.unpack_from('<hB', b, 4 * i)) for i in range(len(b) // 4) if struct.unpack_from('<h', b, 4 * i)[0] > 0]

    def beaten(self):
        return [(n, count, bits) for n, bits, count in (struct.unpack_from('<hBxI', self.part('monsters'), 8 * i) for i in range(256)) if bits & 1]

    def flags(self, bank):
        b = self.part('flags')[1000 * bank:1000 * (bank + 1)]
        return [i for i, v in enumerate(b) if v == 1]

    def places(self, name):
        """[(x, y, z, angles, more)] of the figures or the ships, in the game's units."""
        step = 0x18 if name == 'figures' else 0x1C
        b = self.part(name)
        return [(*(v / 4096 for v in struct.unpack_from('<3i', b, at)), struct.unpack_from('<3i', b, at + 12), b[at + 24:at + step]) for at in range(0, len(b), step)]


class Save:
    """The chip's image."""

    def __init__(self, data):
        data = bytes(data)
        if data[:4] == b'ARDS' and len(data) >= CHIP + 500: data = data[500:]
        if len(data) < CHIP: raise ValueError('%d bytes; the chip of this cartridge has %d' % (len(data), CHIP))
        self.raw = data = data[:CHIP]
        self.games = [Game(data[SLOT * i:SLOT * (i + 1)]) for i in range(3)]
        self.quick = Game(data[QUICK:QUICK + QUICK_SIZE], True)
        self.initialized = data[MARK:].startswith(INITIALIZED)
        self.mognet = data[MOGNET:MOGNET + 0x590]

    def friends(self):
        """[(12 bytes, name)] of the roster, and which of the three sums are right."""
        b = self.mognet
        right = [zlib.crc32(b[a:a + n]) == struct.unpack_from('<I', b, at)[0] for a, n, at in ((0, 0x40, 0x584), (0x60, 0x508, 0x588), (0x568, 0x1C, 0x58C))]
        return [(b[0x60 + 12 * i:0x6C + 12 * i], b[0x1B0 + 32 * i:0x1D0 + 32 * i]) for i in range(28) if set(b[0x60 + 12 * i:0x6C + 12 * i]) - {0, 255}], right


# --------------------------------------------------------------- printing

def clock(seconds):
    return '%d:%02d:%02d' % (seconds // 3600, seconds // 60 % 60, seconds % 60)


def names_of(rom):
    """{number: name} of things, monsters and jobs from the cartridge, and the place of a map."""
    import ff3_nds
    import ff3_nds_maps
    game = ff3_nds.Game(rom)
    texts = game.texts()
    maps = ff3_nds_maps.Maps(game)
    clean = lambda t: ' '.join((t or '').split())
    return {'things': {n: clean(t) for n, t in game.names().items()}, 'monsters': {n: clean(t) for n, t in game.monster_names().items()},
            'jobs': [clean(texts.get(50105 + i)) for i in range(23)], 'place': lambda name: clean(maps.place(name)[0])}


def told(save, names=None):
    out = ['Initialized: %s' % ('yes' if save.initialized else 'no')]
    for label, g in [('Slot %d' % (i + 1), g) for i, g in enumerate(save.games)] + [('Quicksave', save.quick)]:
        if g.why: out.append('%s: %s' % (label, g.why)); continue
        party = ', '.join('%s (%s, level %d)' % (m['name'], names['jobs'][m['job']] if names and 0 <= m['job'] < 23 else 'job %d' % m['job'], m['level']) for m in g.members() if m['there'])
        place = names['place'](g.text('map_file')) if names else ''
        out.append('%s: %s; %s; %s gil; %s; written %s, game %d since the console was switched on' % (label, place + ' (%s)' % g.text('map_file') if place else g.text('map_file'), clock(g.number('seconds')),
                                                                       format(g.number('gil'), ','), party or 'nobody', g.date, g.count))
    friends, right = save.friends()
    out.append('Mognet: %d friends; sums %s' % (len(friends), ', '.join('right' if r else 'wrong' for r in right)))
    return out


def whole(g, names=None):
    """Everything known of one saved game."""
    if g.why: return [g.why]
    called = lambda kind, n: (names[kind].get(n) or '?') if names else ''
    out = ['%s, %s, %s gil, written %s' % (g.text('map_file'), clock(g.number('seconds')), format(g.number('gil'), ','), g.date)]
    for m in g.members():
        out += ['', '%s%s: %s, level %d, %d experience, HP %d/%d%s%s' % (m['name'], '' if m['there'] else ' (not in the party)', names['jobs'][m['job']] if names and 0 <= m['job'] < 23 else 'job %d' % m['job'],
                                                                        m['level'], m['exp'], m['hp'], m['hp_most'], ', back row' if m['back_row'] else '', ', states %02Xh' % m['states'] if m['states'] else ''),
                '  values %s, with gear %s; magic %s' % ('/'.join(map(str, m['values'])), '/'.join(map(str, m['values_worn'])), ' '.join('%d/%d' % p for p in m['magic'])),
                '  gear ' + ', '.join('%s %d %s' % (k, v, called('things', v)) for k, v in m['gear'].items()),
                '  job levels ' + ', '.join('%s %d' % (names['jobs'][i] if names else i, level) for i, (level, _points) in enumerate(m['jobs']) if level)]
    for name, title in (('items', 'Items'), ('key_items', 'Key items'), ('chocobo', 'With the Fat Chocobo')):
        out += ['', title + ':'] + ['  %d x %d %s' % (count, n, called('things', n)) for _i, n, count in g.things(name)]
    out += ['', 'Boxes %d of 370; monsters beaten %d; ran from %d battles; most damage %d; most hits %d' % tuple(g.number(n) for n in ('boxes', 'monsters_beaten', 'battles_run', 'most_damage', 'most_hits')),
            'Monsters known: ' + ', '.join('%s %d' % (called('monsters', n) or n, count) for n, count, _bits in g.beaten())]
    out += ['Flags set in bank %d: %s' % (b, ' '.join(map(str, g.flags(b)))) for b in range(3)]
    x, y, z, _angles, _more = g.places('figures')[0]
    out.append('The leader stands at %.1f %.1f %.1f of %s; ships: %s' % (x, y, z, g.text('map'), '; '.join('%d at %.0f %.0f' % (i, p[0], p[2]) for i, p in enumerate(g.places('ships')) if p[0] or p[2])))
    return out


# --------------------------------------------------------------- the program itself

class Chip:
    """The cartridge's program with overlay 1 and a chip of 64 KB beside it."""
    DEVICE, SAVES, CLOCK = 0x020B9BC8, 0x020BF910, 0x020B9C80

    def __init__(self, rom, date=(26, 12, 28, 1, 12, 34, 56)):
        import ff3_nds_rules
        self.bench = ff3_nds_rules.Bench(rom, 1)
        c = self.c = self.bench.c
        self.chip, self.date, self.traffic = bytearray(b'\xff' * CHIP), date, []

        def move(c):
            """02035C3C(from, to, bytes): the chip's side is the small address."""
            a, b, n = c.r[0], c.r[1], c.r[2]
            self.traffic.append((a, b, n))
            if a < CHIP: c.put(b, bytes(self.chip[a:a + n]))
            else: self.chip[b:b + n] = c.bytes(a, n)
            return 1

        def tell(c):
            """0204B1EC: the console's date and time."""
            y, mo, d, week, h, mi, s = date
            c.put(c.r[0], struct.pack('<4I', y, mo, d, week)); c.put(c.r[1], struct.pack('<3I', h, mi, s))
            return 0
        for at, fn in ((0x02035C3C, move), (0x02035C28, lambda c: 1), (0x02035404, lambda c: 1), (0x020353F4, lambda c: 1), (0x02035ACC, lambda c: 1), (0x02035454, lambda c: 0),
                       (0x02035468, lambda c: 1), (0x020472C4, lambda c: 1), (0x0204B1EC, tell),
                       (0x021062D8, lambda c: 0), (0x021062BC, lambda c: 0)):        # these two bring the figures and ships of the running map into the world's record
            c.hook(at, fn)
        c.call(0x0202E7C0, self.DEVICE)
        c.call(0x0202E74C, self.DEVICE, 0x1001, SLOT, 3, 1, 0)
        c.call(0x02066A60, self.SAVES)

    def memory(self):
        """What the body takes from the console's memory, laid out as a body."""
        out = bytearray(BODY_SIZE)
        for at, size, name, address, *_ in BODY:
            if address: out[at:at + size] = self.c.bytes(address, size)
        at = PLACE['seconds'][0]
        out[at:at + 4] = self.c.bytes(self.CLOCK + 0x1C, 4)
        return bytes(out)

    def fill(self, seed):
        """Chance in every place that is saved; names end, flags are 0 or 1."""
        r = random.Random(seed)
        for at, size, name, address, *_ in BODY:
            if not address: continue
            b = bytes(r.randrange(256) for _ in range(size))
            if name == 'flags': b = bytes(v & 1 for v in b)
            if name in ('map', 'map_file', 'last_map', 'last_world'): b = b't%02d_%02d' % (r.randrange(100), r.randrange(100)) + bytes(size - 6)
            self.c.put(address, b)
        self.c.write(self.CLOCK + 0x1C, r.randrange(3599999))

    def wipe(self):
        for at, size, name, address, *_ in BODY:
            if address: self.c.put(address, bytes(size))
        self.c.write(self.CLOCK + 0x1C, 0)

    def save(self, slot):
        c = self.c
        c.call(0x020669F4, self.SAVES, slot)
        c.call(0x02066A24, self.SAVES)
        return c.read(self.SAVES + SLOT)

    def load(self, slot):
        """0206667C reads and tests, 02065B6C lays it into memory; the program's verdict, or the error."""
        c = self.c
        c.call(0x02066618, self.SAVES, slot)
        if not c.call(0x0206667C, self.SAVES, slot): return c.read(self.DEVICE + 0x10)
        c.call(0x02065B6C, c.read(self.SAVES + 0x3B30 + 4 * slot))
        return True

    def quicksave(self):
        c, at = self.c, self.bench.alloc(0x3C30)
        c.put(at, bytes(0x3B40))
        c.call(0x0202E974, at + 0x10); c.call(0x020667A4, at + 0x40); c.call(0x0206679C, at + 0x10, QUICK_SIZE)
        c.call(0x02065550, at, 0x56535344)
        c.call(0x02065890, at)
        c.call(0x02065658, at, QUICK)

    def quickload(self):
        """02068554 reads and tests; 020656F0 lays it into memory; 020684EC wipes it on the chip."""
        c, at = self.c, self.bench.alloc(16)
        c.put(at, bytes(16))
        if not c.call(0x02068554, at): return False
        c.call(0x020656F0, c.read(at))
        c.call(0x020684EC, at)
        return True


#: bytes of the members that the program clears when it has loaded them (02025EDC)
CLEARED = {PLACE['members'][0] + MEMBER * i + k for i in range(4) for k in (0x2D0, 0x2D1)}


def check(rom, rounds=6):
    lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
    spans = sorted((at, at + size) for at, size, *_ in BODY)
    ok('the parts of a body do not overlap and end with it', all(a[1] <= b[0] for a, b in zip(spans, spans[1:])) and spans[-1][1] == BODY_SIZE, '%d of %d bytes have a place in the table' % (sum(b - a for a, b in spans), BODY_SIZE))
    chip = Chip(rom)
    ok('the program reads the head of each of the three places when it starts', [t[0] for t in chip.traffic] == [0, SLOT, 2 * SLOT], ', '.join('%Xh' % t[0] for t in chip.traffic))
    changed, wrong, back, mine, refused, never = 0, [], 0, 0, [], None
    want = tell = None
    for n in range(rounds):
        slot = n % 3
        chip.fill(n)
        tell = chip.memory()
        chip.traffic.clear()
        verdict = chip.save(slot)
        g = Save(chip.chip).games[slot]
        if not (verdict and chip.traffic[0][1:] == (SLOT * slot, SLOT) and g.why is None and g.count == n + 1 and g.date == '2026-12-28 12:34:56'): wrong.append((n, g.why, g.count, g.date))
        off = {i for i in range(BODY_SIZE) if g.body[i] != tell[i]}
        never = off if never is None else never | off
        changed += 1
        if seal(g.body, g.count, chip.date) == g.raw: mine += 1
        chip.wipe()
        if chip.load(slot) is True:
            again = chip.memory()
            back += all(again[i] == tell[i] for i in range(BODY_SIZE) if g.body[i] == tell[i] and i not in CLEARED)
        spoilt = bytearray(chip.chip)
        for at, error in ((7, 200), (0x14, 201), (HEAD + 17 * n, 202)):
            chip.chip[SLOT * slot + at] ^= 1
            if chip.load(slot) != error or Save(chip.chip).games[slot].why is None: refused.append((n, at, chip.load(slot)))
            chip.chip[:] = spoilt
    ok('%d games of chance written by the program, read here' % changed, not wrong, wrong[:2] or 'place, sum, version, count and date right')
    names = {}
    for i in sorted(never):
        name = next((n for at, size, n, *_ in BODY if at <= i < at + size), 'between the parts')
        names.setdefault(name, []).append(i - PLACE[name][0] if name in PLACE else i)
    member = sorted({i % MEMBER for i in names.get('members', ())})
    ok('every byte of the body is the byte of the memory this table names, but for bytes the program does not copy', set(names) <= {'title', 'members', 'guest', 'song', 'boxes_percent', 'between the parts'},
       '%d bytes: %s' % (len(never), ', '.join('%s %s' % (k, '(of a member: %s)' % ' '.join('%Xh' % i for i in member) if k == 'members' else '%d' % len(v) if len(v) > 4 else ' '.join('%Xh' % i for i in v)) for k, v in names.items())))
    ok('sealed here, a body gives the same %d bytes as the program' % SLOT, mine == rounds, '%d of %d' % (mine, rounds))
    ok('the program loads them back into the same memory', back == rounds, '%d of %d; it clears 2D0h and 2D1h of a member' % (back, rounds))
    ok('it refuses another mark (200), another version (201) and a changed byte (202), and so does this reader', not refused, refused[:2])

    r = random.Random(3)
    body = bytes(r.randrange(256) for _ in range(BODY_SIZE))
    chip.chip[:SLOT] = seal(body, 7)
    ok('a game sealed here is taken by the program', chip.load(0) is True)

    chip.fill(99)
    chip.quicksave()
    tell = chip.memory()                    # behind it: making the record sets flag 980 by a bit of the world's record (0202C978)
    q = Save(chip.chip).quick
    same = sum(q.body[i] != tell[i] for i in range(BODY_SIZE) if i not in never and not 0x2120 <= i < 0x2124)
    chip.wipe()
    first = chip.quickload()
    again = chip.memory()
    held = all(again[i] == tell[i] for i in range(BODY_SIZE) if i not in never and i not in CLEARED)
    left = Save(chip.chip).quick
    ok('the quicksave: written, read here, loaded into the same memory', q.why is None and not same and first and held, 'at %Xh, %Xh bytes' % (QUICK, q.size))
    wiped = [n for n in PLACE if not any(left.part(n))]
    kept = [n for n in ('monsters', 'letters', 'message_speed') if any(left.part(n))]
    ok('once loaded it is wiped on the chip and does not load again', left.why and left.why.startswith('used up') and not chip.quickload() and 'members' in wiped and 'flags' in wiped, 'left standing: ' + ', '.join(kept))

    c, at = chip.c, 0x020C4D10
    c.call(0x0206E178, at)
    roster = bytes(random.Random(5).randrange(256) for _ in range(0x590))
    c.put(at, roster)
    c.call(0x0206DB3C, at); c.call(0x0206DA14, at); c.call(0x0206D93C, at)
    saved = Save(chip.chip)
    ok('Mognet\'s three parts written by the program have the sums this reader makes (CRC-32)', saved.friends()[1] == [True] * 3 and len(saved.friends()[0]) == 28)
    ok('nothing of the program writes behind B130h + 3B30h but Mognet, which begins there', QUICK + QUICK_SIZE == MOGNET and 3 * SLOT == QUICK)
    return lines


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('file')
    p.add_argument('--check', action='store_true', help='FILE is the cartridge')
    p.add_argument('--rom')
    p.add_argument('--slot', choices=('1', '2', '3', 'q'))
    a = p.parse_args()
    if a.check:
        lines = check(a.file)
        for what, yes, note in lines: print('%-4s %s%s' % ('ok' if yes else 'FAIL', what, ' (%s)' % (note,) if note else ''))
        sys.exit(not all(yes for _w, yes, _n in lines))
    with open(a.file, 'rb') as f: save = Save(f.read())
    names = names_of(a.rom) if a.rom else None
    print('\n'.join(whole(save.quick if a.slot == 'q' else save.games[int(a.slot) - 1], names) if a.slot else told(save, names)))


if __name__ == '__main__':
    main()
