#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): what is saved, read from the program.

  python3 -B tools/ff2_nes_save.py ROM.nes --check               # the layout against the program's own routines on the 6502 bench
  python3 -B tools/ff2_nes_save.py ROM.nes --read GAME.sav       # the working game and the four saves of a battery file (8,192 bytes), in words
  python3 -B tools/ff2_nes_save.py ROM.nes --english PROTO.nes --new   # a new game as the program lays it, in words

The cartridge keeps 8 KiB at 6000. The first 768 bytes (6000 to 62FF) are the game as it is played; a
save is a copy of them in one of four places (6300, 6600, 6900, 6C00; 0E:B262). Before the copy
0F:DA8F writes the way of moving, the place on the world, the mark 5A at 62FE and at 62FF a byte that
makes all 768 add up to FF; 0F:DAC1 takes a place for a save only with that sum and that mark.
No save of the owner's has been read yet: the layout is from the program alone, and ``--check`` has
the program write a save on the bench and reads it back. Reads the owner's files only.
"""
import argparse, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes

SIZE, PLACES, MARK = 0x300, (0x300, 0x600, 0x900, 0xC00), 0x5A
NEW, READY, VALID = 0x9C51, 0xDA8F, 0xDAC1                    # 00:9C51 a new game; 0F:DA8F makes the 768 bytes ready; 0F:DAC1 asks whether place A holds a save (carry clear)
MOVING = {1: 'on foot', 2: 'by canoe', 4: 'by ship', 8: 'by airship'}
LAYOUT = (  # (first, last, what) of the 768 bytes; HIGH where the page gives the routine, the rest named open
    (0x000, 0x003, 'ship: there, across, down, which vessel carries the party'), (0x004, 0x007, 'airship: state, across, down, one byte open'), (0x008, 0x00B, 'chocobo: state, across, down, one byte open'),
    (0x00C, 0x00F, 'ferry: paid and side, across, down, one byte cleared on boarding'), (0x010, 0x011, 'the view on the world, across and down (the party stands 7 further)'), (0x012, 0x013, 'sixteen bits of the story'),
    (0x014, 0x017, 'the thing on the ground: there, across, down, one byte open'), (0x018, 0x018, 'the way of moving (42)'), (0x019, 0x019, 'the look of the canoe or snowcraft'),
    (0x01A, 0x01B, 'story things held, a bit each'), (0x01C, 0x01E, 'gil, three bytes'), (0x01F, 0x01F, 'open (03 in a new game)'), (0x020, 0x03F, 'chests, a bit each, set while closed'),
    (0x040, 0x05F, 'who is there, a bit for each kind of person'), (0x060, 0x07F, '32 things carried'), (0x080, 0x08F, '16 words learnt, the newest first'),
    (0x090, 0x0CF, 'the member put away'), (0x0D0, 0x0FF, 'what the member put away has learnt, its first 48 bytes'), (0x100, 0x1FF, 'four members, 64 bytes each'),
    (0x200, 0x2F5, 'what the four have learnt, 64 bytes each; bytes 36 to 3F of the first three are the game\'s'), (0x2F6, 0x2FB, 'six bytes of the member put away (30 to 35 of what it has learnt)'),
    (0x2FC, 0x2FD, 'where the hired airship flies'), (0x2FE, 0x2FE, 'the mark 5A'), (0x2FF, 0x2FF, 'the byte that makes the sum FF'))


def total(b): return sum(b) & 0xFF


def valid(b):
    """Is this a save as 0F:DAC1 asks: 768 bytes that add up to FF, with 5A at 2FE."""
    return len(b) == SIZE and total(b) == 0xFF and b[0x2FE] == MARK


def ready(b, moving, across, down):
    """What 0F:DA8F does before the copy: the way of moving, the place, the mark and the sum. Gives new bytes."""
    b = bytearray(b); b[0x18], b[0x10], b[0x11], b[0x2FF], b[0x2FE] = moving, across, down, 0, MARK; b[0x2FF] = total(b) ^ 0xFF; return bytes(b)


def read(rom, b):
    """The 768 bytes in words: a dict."""
    bit = lambda at, n: bool(b[at + (n >> 3)] >> (n & 7) & 1)
    return {'gil': b[0x1C] | b[0x1D] << 8 | b[0x1E] << 16, 'place': ((b[0x10] + 7) & 0xFF, (b[0x11] + 7) & 0xFF), 'moving': MOVING.get(b[0x18], '%02X' % b[0x18]),
            'ship': (b[0], b[1], b[2]), 'airship': (b[4], b[5], b[6]), 'chocobo': (b[8], b[9], b[10]), 'ferry': (b[12], b[13], b[14]), 'story_bits': '%02X %02X' % (b[0x12], b[0x13]),
            'story_things': [rom.name(n) for n in range(1, 16) if bit(0x1A, n)], 'chests_opened': sum(not bit(0x20, n) for n in range(256)), 'people_there': sum(bit(0x40, n) for n in range(256)),
            'things': [rom.name(v) for v in b[0x60:0x80] if v], 'words': [rom.name(v) for v in b[0x80:0x90] if v],
            'members': [rom.member(b[0x100 + 0x40 * i:0x140 + 0x40 * i], b[0x200 + 0x40 * i:0x240 + 0x40 * i]) for i in range(4)],
            'sanctuary_scene': b[0x2BA], 'inn_scene': b[0x2BB], 'airship_goes_to': (b[0x2FC], b[0x2FD])}


def words(rom, b):
    d = read(rom, b); out = ['%d gil; at %d, %d of the world, %s; %d chests opened; %d kinds of person there; story bits %s' % (d['gil'], d['place'][0], d['place'][1], d['moving'], d['chests_opened'], d['people_there'], d['story_bits'])]
    out.append('ship %s, airship %s, chocobo %s, ferry %s' % tuple('%02X at %d, %d' % d[k] for k in ('ship', 'airship', 'chocobo', 'ferry')))
    for k in ('story_things', 'things', 'words'):
        if d[k]: out.append('%s: %s' % (k.replace('_', ' '), ', '.join(d[k])))
    for i, m in enumerate(d['members']):
        if m['there']: out.append('member %d: %s' % (i + 1, ' '.join('%s=%s' % kv for kv in m.items() if kv[1] not in ('', [], {}, False) and kv[0] != 'there')))
        else: out.append('member %d is not there' % (i + 1))
    return out


class Oracle:
    """The program's routines on the bench."""

    def __init__(self, rom):
        import mos6502
        self.rom = rom; self.b = mos6502.Bench(); self.b.lay(0xC000, rom.b[0x3C000:0x40000])

    def new(self):
        """00:9C51 on an empty memory: the 768 bytes of a new game (the parts it does not write stay 0)."""
        self.b.lay(0x6000, bytes(0x2000)); self.b.lay(0x8000, self.rom.b[0:0x4000]); self.b.call(NEW); return bytes(self.b.mem[0x6000:0x6300])

    def ready(self, b, moving, across, down):
        self.b.lay(0x6000, b); m = self.b.mem; m[0x42], m[0x27], m[0x28] = moving, across, down; self.b.call(READY); return bytes(m[0x6000:0x6300])

    def valid(self, b, place):
        """0F:DAC1 for the 768 bytes laid in place 0 to 3."""
        self.b.lay(0x6000 + PLACES[place], b); return not self.b.call(VALID, a=place).c


def checks(rom, cases=200, seed=1):
    o, rnd = Oracle(rom), random.Random(seed); out = []; say = lambda *a: out.append(a)
    spans = sorted(LAYOUT); say('the layout names every one of the 768 bytes once, seam to seam', spans[0][0] == 0 and spans[-1][1] == SIZE - 1 and all(a[1] + 1 == b[0] for a, b in zip(spans, spans[1:])), True)
    new = o.new(); d = read(rom, new)
    say('a new game laid by the program reads as the page says: 400 gil, at 98, 123, three members with 30, 20 and 40 hit points, no thing, no word, every chest closed',
        (d['gil'], d['place'], [m['hp'] for m in d['members'][:3]], d['things'], d['words'], d['chests_opened']) == (400, (98, 123), [30, 20, 40], [], [], 0), True)
    good = 0
    for i in range(cases):
        b = bytearray(new if i % 4 == 0 else rnd.randbytes(SIZE)); mv, x, y = rnd.choice((1, 2, 4, 8)), rnd.randrange(256), rnd.randrange(256)
        theirs = o.ready(b, mv, x, y); mine = ready(b, mv, x, y); ok = mine == theirs and valid(mine) and o.valid(theirs, i & 3)
        spoilt = bytearray(mine); at = rnd.randrange(SIZE); spoilt[at] ^= 1 << rnd.randrange(8); ok &= valid(spoilt) == o.valid(bytes(spoilt), i & 3) and not valid(spoilt)
        raw = rnd.randbytes(SIZE); ok &= valid(raw) == o.valid(raw, i & 3); good += ok
    say('a save made ready by the program (0F:DA8F) is the one made here, both take it for a save (0F:DAC1), and neither takes it with one bit changed', good, cases)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--english', metavar='PROTOTYPE')
    a.add_argument('--read', metavar='GAME.sav'); a.add_argument('--new', action='store_true'); a.add_argument('--cases', type=int, default=200); a.add_argument('--seed', type=int, default=1)
    a = a.parse_args(); rom = ff2_nes.Rom(a.rom)
    if not rom.known: sys.exit('not the Japanese cartridge')
    if a.english: rom.other = ff2_nes.Rom(a.english)
    bad = 0
    if a.check:
        for what, good, of in checks(rom, a.cases, a.seed): bad += good != of; print('%s  %s  %s' % ('ok  ' if good == of else 'open', '%d of %d' % (good, of) if type(of) is int else '', what))
    if a.new:
        for line in words(rom, Oracle(rom).new()): print(line)
    if a.read:
        with open(a.read, 'rb') as f: battery = f.read()
        if len(battery) != 0x2000: sys.exit('a battery file of this cartridge has 8,192 bytes; this one has %d' % len(battery))
        print('the game as it was played last (not checked by a sum):')
        for line in words(rom, battery[:SIZE]): print('  ' + line)
        for n, at in enumerate(PLACES):
            b = battery[at:at + SIZE]; print('save %d: %s' % (n + 1, 'a save' if valid(b) else 'no save (sum %02X, mark %02X)' % (total(b), b[0x2FE])))
            if valid(b):
                for line in words(rom, b): print('  ' + line)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
