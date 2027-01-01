#!/usr/bin/env python3
"""Final Fantasy III for the Famicom (Japan): maps and their pictures.

  python3 -B tools/ff3_nes_media.py ROM.nes --check             # what is read whole
  python3 -B tools/ff3_nes_media.py ROM.nes --map 0 3 --out DIR # map 3 of the first set as PNG (the second number), 16 dots a square
  python3 -B tools/ff3_nes_media.py ROM.nes --world 0 --out DIR # a world: 0 the floating continent, 2 and 3 the world below, 4 under the sea
  python3 -B tools/ff3_nes_media.py ROM.nes --maps --out DIR    # every map of both sets and the four worlds
  python3 -B tools/ff3_nes_media.py ROM.nes --monsters --out DIR   # the 231 monsters, each in the colours of the first group that holds it
  python3 -B tools/ff3_nes_media.py ROM.nes --figures --out DIR    # the 120 figures of maps: four poses each, in the colours of the first map that shows them
  python3 -B tools/ff3_nes_media.py ROM.nes --grounds --out DIR    # the 24 grounds behind battles
  python3 -B tools/ff3_nes_media.py ROM.nes --party --out DIR      # the 22 jobs in battle, nine figures each
  python3 -B tools/ff3_nes_media.py ROM.nes --weapons --out DIR    # the 88 weapons as they are swung, with the mark of their blow

Reads the owner's file; writes only below --out. Places and evidence: docs/games/ff3-nes.md. The colours of the console are not in the
cartridge: COLOURS below is a common table of them and can be replaced.
"""
import argparse, os, struct, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nes

BANK = 0x2000
SIZES = (0x1A, 8, 8, 0x0E, 8, 0x10, 0x10, 0x10)               # tiles in the eight parts of a map's pictures (3E:DF00)
WORLD_ROWS = {0: 0x9000, 1: 0x9000, 2: 0x9200, 3: 0x9400, 4: 0x9600}     # 3E:CC42
#: bits of a world square's first byte that, all set, close it to one who travels (3E:C6AB, list 3E:C6CD): on foot, by chocobo, canoe, ship, and four craft of the air
WORLD_CLOSED = (0x01, 0x03, 0x02, 0x04, 0x10, 0x10, 0x10, 0x10)
#: by the same eight ways to travel: bits that, one set, keep a craft of the air from coming down on a square (3E:C7A5, list 3E:C851), and how many dots a picture of the screen one goes (list 3E:CD76)
WORLD_LANDING = (0x00, 0x00, 0x00, 0x00, 0x04, 0x08, 0x08, 0x08)
WORLD_PACE = (1, 2, 1, 2, 4, 2, 8, 2)
#: what one travels in: where its 24 tiles lie (3D:BDE0: six pages from 16800 for all, over the last of them 16E00 once flag 6 of the story is set and 16F80 with flag 0); eight pictures of four tiles each
#: (list 3E:DCAA: right, left, up, down, two each), in the colours clear, 0F, 27, 30 (01670 + 12)
CRAFT = {'canoe': 0x16800, 'chocobo': 0x16980, 'ship': 0x16B00, 'enterprise': 0x16C80, 'nautilus': 0x16E00, 'cid': 0x16F80}
CRAFT_LOOKS = 0x7DCAA; CRAFT_COLOURS = (None, 0x0F, 0x27, 0x30); SHADOW = 0x17A80      # the shadow under what flies: one tile and the same turned over, on every other picture of the screen (3E:D9DA)
DEEP = 0x1E                                                    # the open sea of the world below: the Nautilus goes down from it (3E:C7E0), and comes up where the square of the ground has bit 1 clear (3E:C786)
SKY = 0x64                                                     # the square around the floating continent: an airship that comes over it goes down to the world below (3E:C566)
BELOW, ABOVE = (32, 222), (32, 224)                            # where it comes out below (3E:C574, 3E:C578, and 7), and the square there that leads up again to where it left (3E:C966)
#: by size: where the pictures lie, tiles across and down (2F:A4B4, 2F:A4CC); size 6 is drawn from 144 tiles by a plan of 18 by 12
MONSTER_SIZES = {0: (0x40000, 4, 4), 1: (0x41000, 4, 6), 2: (0x44000, 6, 6), 3: (0x48000, 6, 6), 4: (0x4C000, 6, 12), 5: (0x4D200, 12, 6), 6: (None, 18, 12)}
#: by size: where the bits of its colours lie and how many bytes each picture has (2F:A8D8, 2F:A8E4)
MONSTER_COLOURS = {0: (0x5CF20, 1), 1: (0x5CF20, 1), 2: (0x5CF48, 2), 3: (0x5CF48, 2), 4: (0x5CFA8, 3), 5: (0x5CFB4, 3)}
#: the figures a job's 42 tiles make: (tiles in the order of the six sprites, how many across). The names say what is seen, not what the
#: program calls them; the numbers in brackets are the program's poses (lists of six at 6572E)
BATTLE_POSES = {'stands (2)': ((0, 1, 2, 3, 4, 5), 2), 'steps (1)': ((0, 1, 2, 3, 6, 7), 2), 'tiles 8 to 13 (3)': ((8, 9, 10, 11, 12, 13), 2),
                'pose 5': ((0, 1, 14, 3, 15, 7), 2), 'pose 6': ((0, 1, 16, 17, 18, 19), 2), 'pose 7': ((0, 20, 2, 21, 22, 23), 2),
                'tiles 24 to 29 (8, 17 to 20)': ((24, 25, 26, 27, 28, 29), 2), 'tiles 30 to 35 (4)': ((30, 31, 32, 33, 34, 35), 2),
                'lies (9)': ((36, 37, 38, 39, 40, 41), 3)}
COLOURS = bytes.fromhex(
    '626262 002e98 0c11c2 3b00c2 650098 7d004e 7d0000 651900 3b3600 0c4f00 005b00 005900 00494e 000000 000000 000000'
    'ababab 0064f4 353cff 761bff ae0af4 cf0c8f cf231c ae4700 766f00 359000 00a100 009e1c 00888f 000000 000000 000000'
    'ffffff 4ab5ff 858cff c86aff ff58ff ff5be2 ff726a ff9702 c8c100 85e300 4af502 29f26a 29dbe2 4e4e4e 000000 000000'
    'ffffff b6e1ff ced1ff e9c3ff ffbcff ffbdf4 ffc6c3 ffd59a e9e681 cef481 b6fb9a a9fac3 a9f0f4 b8b8b8 000000 000000')


class Maps:
    def __init__(self, rom):
        self.r = rom if isinstance(rom, ff3_nes.Rom) else ff3_nes.Rom(rom); self.b = self.r.b

    def at(self, bank, address): return bank * BANK + (address & 0x1FFF)

    # -- maps of 32 by 32 -------------------------------------------------------------------------
    def header(self, group, number):
        """The 16 bytes of a map: group 0 the first 256 maps, 1 the second (3A:915E)."""
        p = 2 * BANK + (0x1000 if group else 0) + 16 * number; h = self.b[p:p + 16]
        return {'tiles': h[0] >> 5, 'x': h[0] & 31, 'y': h[1] & 31, 'flags': h[1] & 0xE0, 'name': h[2], 'outside': h[3], 'byte_4': h[4], 'colours': list(h[5:10]),
                'song': h[10], 'comes_out': h[11] & 0x3F, 'list_0': h[12] | h[13] << 8, 'list_1': h[14], 'list_2': h[15], 'raw': h}

    def layout_number(self, group, number): return self.b[0x0A00 + (0x100 if group else 0) + number]     # 3E:CBA4

    def layout_place(self, i):
        p = struct.unpack_from('<H', self.b, 0x11 * BANK + 2 * i)[0]; return (0x11 + (p >> 13)) * BANK + (p & 0x1FFF)

    def layout(self, i):
        """(1,024 squares of layout ``i``, where its bytes end): a byte from 80 on is a square to repeat as often as the next byte says."""
        p = self.layout_place(i); out = bytearray()
        while len(out) < 1024:
            c = self.b[p]; p += 1
            if c & 0x80: out += bytes([c & 0x7F]) * (self.b[p] or 256); p += 1
            else: out.append(c)
        return bytes(out), p

    # -- what is on a map -------------------------------------------------------------------------
    def _sixteen(self, place): p = 0x10 * BANK + (place & 0x1FFF); return list(self.b[p:p + 16])

    def exits(self, group, number):
        """16 maps that the squares of this map lead to; a square names one in the low half of its second byte (3F:E2AF)."""
        return self._sixteen(self.header(group, number)['list_0'])

    def chests(self, group, number):
        """16 numbers of chests (3F:F549); ``chest`` says what is inside."""
        n = self.header(group, number)['list_1']; return self._sixteen(struct.unpack_from('<H', self.b, 0x10 * BANK + 2 * n)[0])

    def chest(self, group, n):
        """The item written for chest ``n`` (3F:F5C4); ``holds`` says what a map makes of it."""
        return self.b[BANK + 0x1C00 + (0x100 if group else 0) + n]

    def reached(self, group, number):
        """What one can get to on foot after entering a map: ({(x, y)} walked, [(x, y, square, what, number)] of ``marks`` stepped onto, or for chests
        and hidden things stood beside). From the place its header names, by the rules of a step (3F:E396 to 3F:E3E4, and 3F:E689 to 3F:E6BE for
        squares that act): height 3 is a wall, 1 and 2 cannot step onto each other, 0 forgets the height, 4 and more keep it; ways, doors, chests and
        squares 12 to 14 are not walked over; beyond the 32 by 32 lies the square of byte 3. Locked doors count as open. What a scene opens or a
        person blocks is not known here. Many maps share one layout and differ in the place where one enters: this tells their rooms apart."""
        h = self.header(group, number); squares, _end = self.layout(self.layout_number(group, number)); does = self.tiles(h['tiles'])[2]
        marks = {(m[0], m[1]): m for m in self.marks(group, number)}; seen, met, todo = set(), {}, [(h['x'], h['y'], 0)]
        while todo:
            at = todo.pop()
            if at in seen: continue
            seen.add(at)
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                x, y, level = at[0] + dx, at[1] + dy, at[2]
                if (x, y) in marks: met[x, y] = marks[x, y]
                if not (0 <= x < 32 and 0 <= y < 32): continue
                a, b = does[squares[32 * y + x]]; acts = b >> 4 if a & 0x80 else None; height = a & 7
                if acts in (0, 1, 4, 5, 6, 12, 13, 14) or acts != 15 and height == 3: continue
                if acts != 15 and height in (0, 1, 2): level = level | height if height else 0
                if level != 3: todo.append((x, y, level))
        return {(x, y) for x, y, _level in seen}, [met[k] for k in sorted(met, key=lambda k: (k[1], k[0]))]

    def found(self, order=(0, 2, 3, 4)):
        """{map (256 higher in the second group): where one comes from} for every map one gets into from a world: by ways reached on foot, else by the
        scenes of squares and people there (commands FA and, on a world, FB). A map that is missing lies behind something a scene opens, or is not used.
        ``order``: the world that is asked first is named where two lead to one map."""
        scripts = ff3_nes.Scripts(self.r); out = {}

        def leads(record, group, world=None):
            for scene in [c[2] for c in (record[0] if isinstance(record, tuple) else record) or []]:
                for command, n in scripts.scene(scene)[0] or []:
                    if command == 0xFA: yield 256 * group + n
                    elif command == 0xFB and world is not None: yield 256 * group + self.entrance(world, n)

        def follow(todo):
            todo = list(todo)
            while todo:
                n, come = todo.pop(0)
                if n in out: continue
                out[n] = come; group, number = n >> 8, n & 255; met = self.reached(group, number)[1]
                todo += [(256 * group + m[4], n) for m in met if m[3] in ('door', 'locked door', 'way')]
        worlds = [(w, int(w > 0), m) for w in order for m in self.world_marks(w)]
        follow((256 * g + m[4], 'world %d' % w) for w, g, m in worlds if m[3] == 'map')
        more = True
        while more:                                                 # scenes after doors: a map that has a door is told by its door
            before = len(out)
            follow([(t, 'world %d' % w) for w, g, m in worlds if m[3] == 'event' for t in leads(scripts.event(m[4]), g, w)])
            for n in list(out):
                group, number = n >> 8, n & 255
                follow([(t, n) for m in self.reached(group, number)[1] if m[3] == 'event' for t in leads(scripts.event(m[4]), group)]
                       + [(t, n) for who, *_ in self.people(group, number) if not (0xE3 <= who < 0xFC and scripts.shop(group, who)) for t in leads(scripts.person(group, who), group)])
            more = len(out) > before
        return out

    def holds(self, group, number):
        """[(x, y, what, chest, kind, value, battle)] of the chests and hidden things of a map (3F:E92F, 3F:F549). A thing found in a wall or a pot
        ('hidden') is the item of its number: kind 'item'. So is a chest that is seen, but where the map's flags (byte 1 of its header) have bit 20
        it holds gil: the price of that item (3A:930B, 3F:F5D4), kind 'gil'. Of arrows (79 to 86) there are 20 at once (3F:F565), of all else one.
        A chest that is seen, holds an item and has a number from E0 on starts a battle once it is emptied: the formation of its number, 256
        higher in the second group; else ``battle`` is None. When the item finds no room nothing happens (3F:F57B)."""
        gold = self.header(group, number)['flags'] & 0x20; out = []
        for x, y, _s, what, n in self.marks(group, number):
            if what not in ('chest', 'hidden'): continue
            item = self.chest(group, n)
            if what == 'chest' and gold: out.append((x, y, what, n, 'gil', struct.unpack_from('<H', self.b, 0x21E00 + 2 * item)[0], None))
            else: out.append((x, y, what, n, 'item', item, 256 * bool(group) + n if what == 'chest' and n >= 0xE0 else None))
        return out

    def opened(self, group, chest, hidden, gold):
        """The owner's program itself opening a chest (3F:F549 on the bench of tools/mos6502.py): (kind, value, how many, battle or None)."""
        import mos6502
        b = mos6502.Bench(); write = b.mmc3(self.b); m = b.mem
        for register, bank in ((6, 0x3A), (7, 0x3B)): write(0x8000, register); write(0x8001, bank)
        m[0x45], m[0x710], m[0xBA], m[0x49], m[0x78] = 0, chest, 0xFF if hidden else 0, 0x20 if gold else 0, 1 if group else 0
        c = b.call(0xF549); gil = int.from_bytes(m[0x601C:0x601F], 'little'); battle = 256 * bool(group) + m[0x6A] if c.a == 2 else None
        return ('gil', gil, 1, battle) if gil else ('item', m[0x60C0], m[0x60E0], battle)

    def events(self, group, number):
        """16 numbers of events that squares of this map start (3F:E6BE)."""
        n = self.header(group, number)['list_2']; return self._sixteen(struct.unpack_from('<H', self.b, 0x10 * BANK + 0x200 + 2 * n)[0])

    def marks(self, group, number):
        """[(x, y, square, what, number)] of the squares of a map that do something, numbered as the program does when it loads the map (3A:9197):
        it goes through the 1,024 squares row by row and counts three kinds apart. Squares 60 to 63 start the next of the map's 16 events
        ('event', the event), 70 to 77 lead to the next of its 16 maps ('door' 70, 'locked door' 71, 'way' the others; the map), 78 to 7C hold
        the next of its 16 chests ('hidden' 78 to 7B, things found in walls and pots; 'chest' 7C, drawn open as square 7D once its flag is set;
        the number of the chest). The other squares say what they do in their own two bytes: 'back' to the map or world one came from
        (3F:E28B), 'world' out to the world at the place the header names (3F:E2CE); their number is None."""
        h = self.header(group, number); squares, _end = self.layout(self.layout_number(group, number)); does = self.tiles(h['tiles'])[2]
        lists = {'event': self.events(group, number), 'way': self.exits(group, number), 'chest': self.chests(group, number)}; seen = {k: 0 for k in lists}; out = []
        for i, s in enumerate(squares):
            if 0x60 <= s < 0x64: kind, what = 'event', 'event'
            elif 0x70 <= s < 0x78: kind, what = 'way', ('door', 'locked door')[s - 0x70] if s < 0x72 else 'way'
            elif 0x78 <= s < 0x7D: kind, what = 'chest', 'chest' if s == 0x7C else 'hidden'
            elif does[s][0] & 0x80 and does[s][1] >> 4 < 2: out.append((i % 32, i // 32, s, ('back', 'world')[does[s][1] >> 4], None)); continue
            else: continue
            out.append((i % 32, i // 32, s, what, lists[kind][seen[kind] & 15])); seen[kind] += 1
        return out

    def world_marks(self, world):
        """[(x, y, square, what, number)] of a world: a square whose first byte has its top bit set leads into a map ('map', the map of the group
        of this world: the second byte is a place in the list at 00800 or 00840, 3E:C1C3), or, when the second byte has its top bit too, starts an
        event ('event', its low seven bits: 3E:C6D5, 3E:C911, 3F:E6C6)."""
        does = self.world_tiles(world)[2]; out = []
        for y in range(256):
            for x, s in enumerate(self.world_row(world, y)[0]):
                a, c = does[s]
                if a & 0x80: out.append((x, y, s, 'event', c & 0x7F) if c & 0x80 else (x, y, s, 'map', self.entrance(world, c)))
        return out

    def people(self, group, number):
        """[(who, x, y, byte 3)] of a map: the list that byte 4 of its header names, four bytes each up to a 0 (3B:B2FD)."""
        n = self.header(group, number)['byte_4']; p = 0x2C * BANK + (struct.unpack_from('<H', self.b, 0x2C * BANK + 2 * n)[0] & 0x1FFF); out = []
        while self.b[p]: out.append(tuple(self.b[p:p + 4])); p += 4
        return out

    def pace(self, group, who):
        """(steps, rest) of a person: the low half of the byte at 03E00 + who (03F00 + who) says on which pictures of the screen a step is taken,
        the high half how long they stand between two walks (3B:B3D0, 3B:B181, 3B:AFBB)."""
        v = self.b[BANK + 0x1E00 + (0x100 if group else 0) + who]; return v & 15, v >> 4

    def comes_out(self, group, number):
        """(x, y) on the world where one stands after leaving the map: 00880 and 008C0 + the low six bits of byte 11 (3F:E2DF)."""
        n = self.header(group, number)['comes_out']; return self.b[0x880 + n], self.b[0x8C0 + n]

    # -- figures of people and of the party on maps ----------------------------------------------
    def figure_of(self, group, who):
        """The figure of a person: the byte at 01400 + who, or 01500 + who in the second group of maps (3E:DF08)."""
        return self.b[0x1400 + (0x100 if group else 0) + who]

    def figure_tiles(self, g):
        """The 16 tiles a figure fills (3E:DF41): 16 of its own below 40, 8 taken twice from 40 to 57, 4 taken four times from 58 on."""
        if g < 0x40: p, n = 0x1C000 + 0x100 * g, 16
        elif g < 0x58: p, n = 0x14000 + 0x80 * (g - 0x40), 8
        else: p, n = 0x1A800 + 0x40 * (g - 0x58), 4
        return [self.b[p + 16 * (t % n):p + 16 * (t % n) + 16] for t in range(16)]

    def figure_colours(self, group, number):
        """The two rows of colours for the people of a map: bytes 8 and 9 of its header (3A:910B); the first colour is see-through."""
        return [(None, self.b[0x1100 + c], self.b[0x1200 + c], self.b[0x1300 + c]) for c in self.header(group, number)['colours'][3:5]]

    def party_colours(self, n):
        """The two rows of colours of the party's figure: four bytes at 01690 + 4 * n (3A:9050). n is the job of the one in front, 22 a toad;
        an Onion Knight who is not first in the party takes 22 + the place."""
        c = self.b[0x1690 + 4 * n:0x1694 + 4 * n]; return [(None, 0x0F, c[0], c[1]), (None, 0x0F, c[2], c[3])]

    def figure_picture(self, g, rows, poses=(0, 1, 2, 3), ground=(96, 96, 96)):
        """(width, height, RGB) of a figure: its poses side by side, 16 by 16 dots each. Pose 0 looks down, 1 up, 2 left, 3 left in step;
        4 to 7 are the same turned over, which is how the program looks right (3B:B41A). The upper half takes the first row of colours."""
        tiles = self.figure_tiles(g); w = 16 * len(poses); out = bytearray(bytes(ground) * (w * 16))
        for k, pose in enumerate(poses):
            for t in range(4):
                q = tiles[4 * (pose & 3) + t]; row = rows[t >> 1]
                for y in range(8):
                    for x in range(8):
                        c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                        if not c: continue
                        px = 8 * (t & 1) + x; px = 15 - px if pose & 4 else px
                        o = 3 * ((8 * (t >> 1) + y) * w + 16 * k + px); out[o:o + 3] = COLOURS[3 * (row[c] & 0x3F):3 * (row[c] & 0x3F) + 3]
        return w, 16, bytes(out)

    def person_picture(self, group, number, index):
        """(16, 16, RGB) of a person as the map first shows them: byte 3 of the entry gives the way they look (bits 0 and 1: down, up, left, right)
        and which of the map's two rows of colours each half takes (bits 2 and 3) (3B:B3F8, 3B:B3A4)."""
        who, _x, _y, f = self.people(group, number)[index]; two = self.figure_colours(group, number)
        return self.figure_picture(self.figure_of(group, who), [two[f >> 3 & 1], two[f >> 2 & 1]], poses=((0, 1, 2, 6)[f & 3],))

    # -- worlds of 256 by 256 ---------------------------------------------------------------------
    def world_row(self, world, y):
        q = struct.unpack_from('<H', self.b, self.at(6, WORLD_ROWS[world]) + 2 * y)[0] + 0x1000
        p = (6 + (q >> 13)) * BANK + (q & 0x1FFF); out = bytearray()
        while len(out) < 256:
            c = self.b[p]; p += 1
            if c & 0x80: out += bytes([c & 0x7F]) * (self.b[p] or 256); p += 1
            else: out.append(c)
        return bytes(out), p

    def world(self, world):
        """The 256 rows of a world, top to bottom."""
        return b''.join(self.world_row(world, y)[0] for y in range(256))

    def world_tiles(self, world):
        """As ``tiles`` for a world: squares 00 to 3F are the same in all, 40 to 7F its own (3A:8F43)."""
        k = world >> 1; own = self.b[0x100 + 0x100 * k:0x200 + 0x100 * k]
        four = [self.b[0x40 * q:0x40 * q + 0x40] + own[0x40 * q:0x40 * q + 0x40] for q in range(4)]
        colours = self.b[0x400:0x440] + self.b[0x440 + 0x40 * k:0x480 + 0x40 * k]; does = self.b[0x500 + 0x100 * k:0x600 + 0x100 * k]
        return four, colours, [(does[2 * i], does[2 * i + 1]) for i in range(128)]

    def world_palette(self, world):
        p = 0x1640 + ((world & 6) << 3); return [tuple(self.b[p + 4 * k:p + 4 * k + 4]) for k in range(4)]      # 3A:9091

    def world_patterns(self, world):
        """The 256 tiles of 8 by 8 a world draws with (3E:DDC6): 128 of all worlds, then 128 of this one."""
        own = 0x0A * BANK + 0x1400 + 0x400 * (world & 6); return self.b[0x0A * BANK + 0xC00:0x0A * BANK + 0x1400] + self.b[own:own + 0x800]

    def world_picture(self, world): return self.draw(self.world(world), 256, self.world_patterns(world), self.world_tiles(world), self.world_palette(world))

    def entrance(self, world, number):
        """The map a square of a world leads into: the square's second byte is the number (3E:C1C3)."""
        return self.b[0x800 + (0x40 if world else 0) + number]

    def world_closed(self, world, by=0):
        """[bool] of the 128 squares of a world: closed to one who travels ``by`` (the byte at 42: 0 on foot, 1 a chocobo, 2 a canoe, 3 a ship, 4 to 7
        craft of the air): all bits of the list at 3E:C6CD are set in the square's first byte (3E:C6AB)."""
        return [a & WORLD_CLOSED[by] == WORLD_CLOSED[by] for a, _b in self.world_tiles(world)[2]]

    def world_song(self, world, by=0):
        """The song of a world: eight ways to travel a row (3B:A006, list 3B:A027; the floating continent has one row for worlds 0 and 1)."""
        return self.b[0x76027 + 8 * max(0, world - 1) + by]

    def craft(self, name, flies=False):
        """[eight pictures of (16, 16 or 32, RGBA)] of what one travels in: right, left, up, down, two each. ``flies``: 16 dots higher over the ground, as the program
        draws it (3E:D8CA), with its shadow, half clear because the program shows it on every other picture of the screen."""
        p, out = CRAFT[name], []; high = 32 if flies else 16
        for k in range(8):
            dots = bytearray(4 * 16 * high); looks = self.b[CRAFT_LOOKS + 8 * k:CRAFT_LOOKS + 8 * k + 8]
            def tile(at, x0, y0, turned, alpha):
                g = self.b[at:at + 16]
                for y in range(8):
                    for x in range(8):
                        bit = x if turned else 7 - x; c = (g[y] >> bit & 1) | (g[8 + y] >> bit & 1) << 1
                        if c: v = CRAFT_COLOURS[c]; o = 4 * (16 * (y0 + y) + x0 + x); dots[o:o + 4] = COLOURS[3 * v:3 * v + 3] + bytes([alpha])
            if flies: tile(SHADOW, 0, 24, False, 128); tile(SHADOW, 8, 24, True, 128)
            for i, (x, y) in enumerate(((0, 0), (0, 8), (8, 0), (8, 8))): tile(p + 16 * looks[2 * i], x, y, looks[2 * i + 1] & 0x40, 255)
            out.append((16, high, bytes(dots)))
        return out

    def crosses(self, world, square, by):
        """The owner's program itself asked whether a square of a world lets one step on it (3E:C69B on the bench of tools/mos6502.py): True or False.
        What a step sets off (an event, a battle) is held back by the byte at 6C, as the program does it itself while a scene plays."""
        import mos6502
        if not hasattr(self, '_bench'): self._bench = mos6502.Bench(); self._bench.mmc3(self.b)
        m = self._bench.mem; k = world >> 1; m[0x0400:0x0500] = self.b[0x500 + 0x100 * k:0x600 + 0x100 * k]; m[0x7000] = square; m[0x80], m[0x81] = 0, 0x70
        m[0x42], m[0x78], m[0x6C] = by, world, 1; return not self._bench.call(0xC69B).c

    def after(self, scene, group, world=None):
        """Where one stands when a scene is over: ('map', number, 256 higher in the second group), ('world', (x, y)), or None: where one was. FA goes to
        a map; F9 out to a place of the world (3B:B750, 3F:E2DF); FB, on a world, into the map of that entrance once the scene is over (3B:B76C, 3E:C1E4,
        3E:C1AE); D8 goes back to the title. ``world``: the world the scene plays on, None on a map."""
        at, outside = None, world is not None
        for command, n in ff3_nes.Scripts(self.r).scene(scene)[0] or []:
            if command == 0xFA: at, outside = ('map', 256 * group + n), False
            elif command == 0xF9: at, outside = ('world', (self.b[0x880 + n], self.b[0x8C0 + n])), True
            elif command == 0xFB and outside: at = ('map', 256 * group + self.entrance(group, n))
            elif command == 0xD8: return None
        return at

    # -- pictures ---------------------------------------------------------------------------------
    def patterns(self, group, number):
        """The 256 tiles of 8 by 8 a map draws with: eight parts chosen by the map, then 144 that every map has (3E:DE5A)."""
        c = self.b[0x0C00 + (0x100 if group else 0) + number] & 0x3F; rec = self.b[0x0E00 + 16 * c:0x0E00 + 16 * c + 16]; out = bytearray()
        for k in range(8):
            lo, hi = rec[2 * k], rec[2 * k + 1]; p = ((hi >> 5) + 3) * BANK + ((hi & 0x1F) << 8 | lo); out += self.b[p:p + 16 * SIZES[k]]
        return bytes(out) + self.b[0x0D * BANK + 0x1700:0x0D * BANK + 0x2000]

    def tiles(self, t):
        """Of tile set ``t``: for each of 128 squares its four tiles, its colours and its two bytes of what it does (3A:9267)."""
        p = BANK + 0x380 + 0x200 * t; four = [self.b[p + 0x80 * k:p + 0x80 * k + 0x80] for k in range(4)]
        colours = self.b[BANK + 0x1180 + 0x80 * t:][:0x80]; does = self.b[BANK + 0x1500 + 0x100 * t:][:0x100]
        return four, colours, [(does[2 * i], does[2 * i + 1]) for i in range(128)]

    def palette(self, group, number):
        """Four rows of four colours of the console for the ground of a map; the fourth row is that of the windows."""
        h = self.header(group, number); rows = []
        for k in range(3):
            c = h['colours'][k]; rows.append((0x0F, self.b[0x1100 + c], self.b[0x1200 + c], self.b[0x1300 + c]))
        return rows + [(0x0F, 0x00, 0x02, 0x30)]

    def picture(self, group, number):
        """(width, height, RGB bytes) of a map."""
        h = self.header(group, number); squares, _end = self.layout(self.layout_number(group, number))
        return self.draw(squares, 32, self.patterns(group, number), self.tiles(h['tiles']), self.palette(group, number))

    # -- monsters ---------------------------------------------------------------------------------
    def monster_kind(self, m):
        """(size 0 to 6, picture within that size) of monster ``m``: the byte at 5CB00 + m (2F:A0E7)."""
        v = self.b[0x5CB00 + m]; return v >> 5, v & 31

    def monster_swaps(self, m):
        """Whether the monster's two rows of colours change places: a bit of the 32 bytes at 5CF00, taken as 2F:A125 takes it
        (the byte is moved left (m & 7) + 1 times and its top bit kept, so the last monster of every eight never has it)."""
        return bool(self.b[0x5CF00 + (m >> 3)] << (m & 7) + 1 & 0x80)

    def monster_cells(self, m):
        """For each block of 16 by 16 dots of the picture, row by row, which of the two rows of colours it takes (2F:A86C, 2F:A820, 2F:A6FB)."""
        size, i = self.monster_kind(m); across, down = (MONSTER_SIZES[size][1] + 1) // 2, (MONSTER_SIZES[size][2] + 1) // 2
        if size == 6: p = 0x5CFC0 + 7 * i
        else: place, each = MONSTER_COLOURS[size]; p = place + each * (i + (0x10 if size == 1 else 0x18 if size == 3 else 0))
        bits = [self.b[p + k // 8] >> 7 - k % 8 & 1 for k in range(across * down)]
        return [b ^ 1 for b in bits] if self.monster_swaps(m) else bits

    def monster_tiles(self, m):
        """(tiles across, tiles down, [the 16 bytes of each tile, row by row; None for an empty place]) (2F:A42E; the large ones 2F:A3B8 and 2F:A21E)."""
        size, i = self.monster_kind(m); place, w, h = MONSTER_SIZES[size]
        if size < 6: p = place + 16 * w * h * i; return w, h, [self.b[p + 16 * t:p + 16 * t + 16] for t in range(w * h)]
        lo, hi = self.b[0x5D068 + 2 * i], self.b[0x5D069 + 2 * i]
        p = (6 if hi & 0x20 else 0x10 + (hi >> 6)) * 2 * BANK + (((hi & 3) << 8 | lo) << 4); plan = self.b[0x2A * BANK + 216 * i:0x2A * BANK + 216 * (i + 1)]
        turn = bytes(int('{:08b}'.format(x)[::-1], 2) for x in range(256)) if hi & 0x10 else None     # bit 4: every tile is stored turned left to right (2F:A40B, 3F:F942)
        tiles = [self.b[p + 16 * (t - 0x70):p + 16 * (t - 0x6F)] if t >= 0x70 else None for t in plan]
        return w, h, [q.translate(turn) if q is not None and turn else q for q in tiles]

    # -- the party in battle ------------------------------------------------------------------------
    def battle_colours_of(self, job, place=0):
        """The row of battle colours a member is drawn with: FC, FD or FE by the job (22 bytes at 5DE4E); the four Onion Knights by their
        place (5DE4A) (2E:9E01, 2E:9DD9)."""
        return self.battle_colours(0xFC + (self.b[0x5DE4E + job] if job else self.b[0x5DE4A + place]))

    def battle_tiles(self, job):
        """The 42 tiles of a job in battle, 50000 + 2A0 * job (2F:AB3D); 22 a toad and 23 tiny: 8 tiles each at 53F80 and 53F00."""
        p, n = (0x50000 + 0x2A0 * job, 42) if job < 22 else ((0x53F80, 0x53F00)[job - 22], 8)
        return [self.b[p + 16 * t:p + 16 * t + 16] for t in range(n)]

    def battle_figure(self, job, pose, place=0, ground=(0, 0, 0)):
        """(width, height, RGB) of a member in battle. ``pose`` is a name of BATTLE_POSES: six tiles of the job, two across and three down,
        or three across and two down for the one lying (32:90EA with the lists at 6572E)."""
        tiles = self.battle_tiles(job); order, across = BATTLE_POSES[pose]; w, h = 8 * across, 8 * (6 // across)
        row = self.battle_colours_of(job, place); out = bytearray(bytes(ground) * (w * h))
        for i, t in enumerate(order):
            q = tiles[t]
            for y in range(8):
                for x in range(8):
                    c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                    if c: o = 3 * ((8 * (i // across) + y) * w + 8 * (i % across) + x); out[o:o + 3] = COLOURS[3 * (row[c] & 0x3F):3 * (row[c] & 0x3F) + 3]
        return w, h, bytes(out)

    def weapon_look(self, item):
        """(kind of swing, first tile, colours) of weapon ``item`` (0 to 57): three bytes at 5D098 + 3 * item (2F:A8EA). The colours are a
        number into 01100, 01200 and 01300, the same lists that colour maps and grounds (33:AB08, 3F:F877)."""
        return tuple(self.b[0x5D098 + 3 * item:0x5D09B + 3 * item])

    def weapon_picture(self, item, ground=(0, 0, 0)):
        """(32, 16, RGB): the weapon as it is swung, 16 by 16 dots, and beside it the mark of its blow. Eight tiles from 57000 + 16 * the
        first tile (2F:A934), in the three colours the weapon names."""
        _kind, first, n = self.weapon_look(item); row = (0x0F, self.b[0x1100 + n], self.b[0x1200 + n], self.b[0x1300 + n]); out = bytearray(bytes(ground) * (32 * 16))
        for t in range(8):
            q = self.b[0x57000 + 16 * (first + t):0x57010 + 16 * (first + t)]
            for y in range(8):
                for x in range(8):
                    c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                    if c: o = 3 * ((8 * (t % 4 // 2) + y) * 32 + 16 * (t // 4) + 8 * (t % 2) + x); out[o:o + 3] = COLOURS[3 * (row[c] & 0x3F):3 * (row[c] & 0x3F) + 3]
        return 32, 16, bytes(out)

    def ground_picture(self, g):
        """(256, 32, RGB) of the ground behind a battle: 16 tiles at 18000 + 100 * g (2F:AD56) make four blocks of 16 by 16 dots; one of three
        plans at 5E52A, chosen by the byte at 5E502 + g, lays 16 of the upper two and 16 of the lower two side by side (2F:A58A).
        Colours: 0F and the bytes at 01100, 01200 and 01300 + g (3F:F877)."""
        p = 0x18000 + 0x100 * g; plan = 0x5E52A + 32 * self.b[0x5E502 + g]; cells = self.b[0x5E51A:0x5E52A]
        row = (0x0F, self.b[0x1100 + g], self.b[0x1200 + g], self.b[0x1300 + g]); out = bytearray(3 * 256 * 32)
        for k in range(32):
            block = self.b[plan + k]
            for t in range(4):
                q = self.b[p + 16 * (cells[4 * block + t] - 0x60):p + 16 * (cells[4 * block + t] - 0x60) + 16]
                for y in range(8):
                    for x in range(8):
                        c = row[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1] & 0x3F
                        o = 3 * ((16 * (k >> 4) + 8 * (t >> 1) + y) * 256 + 16 * (k & 15) + 8 * (t & 1) + x); out[o:o + 3] = COLOURS[3 * c:3 * c + 3]
        return 256, 32, bytes(out)

    def battle_colours(self, n):
        """Row ``n`` of the colours of battles: 0F and three bytes at 5CC00 + 3 * n (2E:9E28)."""
        return (0x0F,) + tuple(self.b[0x5CC00 + 3 * n:0x5CC00 + 3 * n + 3])

    def monster_groups(self, m):
        """The groups of monsters that hold ``m``: each names the two rows of colours its monsters are drawn with."""
        return [g for g in range(256) if m in self.r.row('groups', g)['monsters']]

    def monster_picture(self, m, group=None):
        """(width, height, RGB) of monster ``m`` in the colours of a group that holds it (the first, unless one is named); grey when no group does."""
        w, h, tiles = self.monster_tiles(m); cells = self.monster_cells(m); groups = self.monster_groups(m)
        if group is None and groups: group = groups[0]
        rows = [self.battle_colours(c) for c in self.r.row('groups', group)['colours']] if group is not None else [(0x0F, 0x00, 0x10, 0x30)] * 2
        out = bytearray(3 * 64 * w * h)
        for t, q in enumerate(tiles):
            if q is None: continue
            row = rows[cells[(t // w // 2) * ((w + 1) // 2) + t % w // 2]]
            for y in range(8):
                lo, hi = q[y], q[8 + y]
                for x in range(8):
                    c = row[(lo >> 7 - x & 1) | (hi >> 7 - x & 1) << 1] & 0x3F; o = 3 * ((t // w * 8 + y) * 8 * w + t % w * 8 + x); out[o:o + 3] = COLOURS[3 * c:3 * c + 3]
        return 8 * w, 8 * h, bytes(out)

    @staticmethod
    def draw(squares, across, patterns, tiles, palette):
        four, colours, _does = tiles; down = len(squares) // across; out = bytearray(3 * 256 * across * down); cache = {}
        for i, s in enumerate(squares):
            if s not in cache:
                cell = bytearray(3 * 256); row = palette[colours[s] & 3]
                for k in range(4):
                    t = four[k][s]; q = patterns[16 * t:16 * t + 16]
                    if len(q) < 16: q = bytes(16)
                    for y in range(8):
                        lo, hi = q[y], q[8 + y]
                        for x in range(8):
                            c = row[(lo >> 7 - x & 1) | (hi >> 7 - x & 1) << 1] & 0x3F; o = 3 * ((y + 8 * (k >> 1)) * 16 + x + 8 * (k & 1)); cell[o:o + 3] = COLOURS[3 * c:3 * c + 3]
                cache[s] = cell
            cell = cache[s]; x0, y0 = i % across * 16, i // across * 16
            for y in range(16): o = 3 * ((y0 + y) * 16 * across + x0); out[o:o + 48] = cell[48 * y:48 * y + 48]
        return 16 * across, 16 * down, bytes(out)


def png(path, w, h, rgb):
    def chunk(k, d): return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    raw = b''.join(b'\x00' + rgb[3 * w * y:3 * w * (y + 1)] for y in range(h))
    with open(path, 'wb') as f: f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def checks(m):
    beside = {}
    for g, n in ((g, n) for g in (0, 1) for n in range(256) if m.header(g, n)['list_1']):
        for x, y, _s, what, c in m.reached(g, n)[1]:
            if what in ('chest', 'hidden') and m.chest(g, c) != 0xA5: beside.setdefault((g, c), set()).add((m.layout_number(g, n), x, y))   # A5: the thing without a name
    cases = {(g, c, w, bool(m.header(g, n)['flags'] & 0x20), (kind, value, 20 if kind == 'item' and 0x4F <= value < 0x57 else 1, battle))
             for g in (0, 1) for n in range(256) for _x, _y, w, c, kind, value, battle in m.holds(g, n)}
    starts = {m.layout_place(i) for i in range(256)}; ends = {m.layout(i)[1] for i in range(256)}
    rows = [(w, y) for w in (0, 2, 3, 4) for y in range(256)]; row_ends = sorted(m.world_row(w, y)[1] for w, y in rows)
    used = {m.layout_number(g, n) for g in (0, 1) for n in range(256)}
    return [('layouts that fill 32 by 32 squares exactly', sum(len(m.layout(i)[0]) == 1024 for i in range(256)), 256),
            ('layouts that end where another begins, all but the last', len(ends & starts), len(ends) - 1),
            ('rows of the four worlds that fill 256 squares', sum(len(m.world_row(w, y)[0]) == 256 for w, y in rows), 1024),
            ('layouts that the 512 maps name, of 256 places in the list', len(used), len(used)),
            ('monsters whose picture is read: a size from 0 to 6, every tile inside the cartridge, every place of a large one empty or a tile from 70 on',
             sum(k[0] <= 6 and all(q is None or len(q) == 16 for q in m.monster_tiles(i)[2]) for i in range(231) for k in [m.monster_kind(i)]), 231),
            ('monsters that stand in a group, so that their colours are known; the other 6 are in none and are drawn grey', *2 * (sum(bool(m.monster_groups(i)) for i in range(231)),)),
            ('maps whose ground behind a battle is one of the 24, each with one of the three plans', sum(m.b[0x73C00 + i] & 31 < 24 and m.b[0x5E502 + (m.b[0x73C00 + i] & 31)] < 3 for i in range(512)), 512),
            ('jobs whose 42 tiles of battle lie before the toad and the tiny one, and whose row of colours is FC, FD or FE', sum(0x50000 + 0x2A0 * (j + 1) <= 0x53F00 and m.b[0x5DE4E + j] < 3 for j in range(22)), 22),
            ('weapons whose eight tiles lie in the sheet of 256 at 57000', sum(m.weapon_look(i)[1] + 8 <= 256 for i in range(0x58)), 0x58),
            ('people of all maps whose figure is one of the 120 (64 of 16 tiles from 1C000, 24 of 8 from 14000, 32 of 4 from 1A800)',
             sum(m.figure_of(g, p[0]) < 0x78 for g in (0, 1) for n in range(256) for p in m.people(g, n)), sum(len(m.people(g, n)) for g in (0, 1) for n in range(256))),
            ('maps whose name is a text of the list from 256 on, or none (FF)', sum(h['name'] == 255 or h['name'] < 256 for g in (0, 1) for n in range(256) for h in [m.header(g, n)]), 512),
            ('people of all maps that stand inside the 32 by 32 squares', *[sum(x < 64 and y < 64 for g in (0, 1) for n in range(256) for _w, x, y, _f in m.people(g, n))] * 2),
            ('maps with no more than 16 squares of a kind that start an event, lead on or hold a chest, as their three lists are 16 long',
             sum(max([sum(w in kind for _x, _y, _s, w, _n in m.marks(g, n)) for kind in (('event',), ('door', 'locked door', 'way'), ('chest', 'hidden'))]) <= 16 for g in (0, 1) for n in range(256)), 512),
            ('squares of the four worlds that lead into a map, whose place in the list of maps is filled (not 0 behind the last entry)',
             *2 * (sum(1 for w in (0, 2, 3, 4) for _x, _y, _s, what, _n in m.world_marks(w) if what == 'map'),)),
            ('squares of the four worlds, eight ways to travel each, which the program itself, run on the bench, lets one step on as is read here',
             sum(m.crosses(w, s, by) != m.world_closed(w, by)[s] for w in (0, 2, 3, 4) for by in range(8) for s in range(128)), 4 * 8 * 128),
            ('chests and hidden things of all maps, each kind once, in which the program itself, run on the bench, finds what is read here: an item, 20 of arrows, or gil, and a battle or none',
             sum(m.opened(g, c, w == 'hidden', gold) == held for g, c, w, gold, held in cases), len(cases)),
            ('chests of maps that chose a list of their own (not the first of the group) which one can stand beside on foot, each in one place only; 19 more lie behind something else',
             sum(len(v) == 1 for v in beside.values()), len(beside)),
            ('maps one gets into from a world by ways and scenes; the others lie behind something a scene opens, or are not used', *[len(m.found())] * 2),
            ('maps whose list of people ends within 48 entries', sum(len(m.people(g, n)) <= 48 for g in (0, 1) for n in range(256)), 512)]


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true')
    a.add_argument('--map', nargs=2, type=int, metavar=('GROUP', 'NUMBER')); a.add_argument('--world', type=int); a.add_argument('--maps', action='store_true'); a.add_argument('--monsters', action='store_true'); a.add_argument('--figures', action='store_true'); a.add_argument('--grounds', action='store_true'); a.add_argument('--party', action='store_true'); a.add_argument('--weapons', action='store_true'); a.add_argument('--out')
    a = a.parse_args(); m = Maps(a.rom)
    if a.check:
        for what, read, of in checks(m): print('%s  %d of %d  %s' % ('ok  ' if read == of else 'open', read, of, what))
    if (a.map or a.maps or a.monsters or a.figures or a.grounds or a.party or a.weapons or a.world is not None) and not a.out: sys.exit('--out DIR is needed')
    if a.out: os.makedirs(a.out, exist_ok=True)
    for g, n in ([tuple(a.map)] if a.map else []) + ([(g, n) for g in (0, 1) for n in range(256)] if a.maps else []):
        png(os.path.join(a.out, 'map_%d_%03d.png' % (g, n)), *m.picture(g, n))
    for i in range(231) if a.monsters else ():
        png(os.path.join(a.out, 'monster_%03d.png' % i), *m.monster_picture(i))
    for g in range(24) if a.grounds else (): png(os.path.join(a.out, 'ground_%02d.png' % g), *m.ground_picture(g))
    for i in range(0x58) if a.weapons else (): png(os.path.join(a.out, 'weapon_%02X.png' % i), *m.weapon_picture(i))
    for job in range(22) if a.party else ():
        for k, pose in enumerate(BATTLE_POSES): png(os.path.join(a.out, 'battle_%02d_%d.png' % (job, k)), *m.battle_figure(job, pose))
    if a.figures:
        first = {}
        for g in (0, 1):
            for n in range(256):
                for who, _x, _y, f in m.people(g, n): first.setdefault(m.figure_of(g, who), (g, n, f))
        for k in range(0x78):
            if k in first: g, n, f = first[k]; two = m.figure_colours(g, n); rows = [two[f >> 3 & 1], two[f >> 2 & 1]]
            else: rows = m.party_colours(k) if k < 26 else [(None, 0x0F, 0x16, 0x30)] * 2
            png(os.path.join(a.out, 'figure_%02X.png' % k), *m.figure_picture(k, rows))
    for w in ([a.world] if a.world is not None else []) + ([0, 2, 3, 4] if a.maps else []):
        png(os.path.join(a.out, 'world_%d.png' % w), *m.world_picture(w))
    return 0


if __name__ == '__main__': sys.exit(main())
