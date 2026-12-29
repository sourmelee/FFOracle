#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): what each kind of person says, and when, read out of its routine.

  python3 -B tools/ff2_nes_people.py ROM.nes --check             # the trees, and the trees beside the program on the 6502 bench
  python3 -B tools/ff2_nes_people.py ROM.nes --check --cases 200 --seed 3
  python3 -B tools/ff2_nes_people.py ROM.nes --kind 01           # one kind in words (hex, 00 to BF; "all" for every kind)
  python3 -B tools/ff2_nes_people.py ROM.nes --english PROTO.nes --kind 04
  python3 -B tools/ff2_nes_people.py ROM.nes --asked             # what else happens when a word is asked about (0E:9251)
  python3 -B tools/ff2_nes_people.py ROM.nes --shown             # what else happens when a thing is shown (0E:93CD)

A kind of person has 24 bytes (numbers of lines) and a routine in bank 0E (places at 0E:9923 and 0E:9A23).
The routines are small trees: ask a flag (0E:989E), lay answers for the words one may ask about (7B21 to
7B2F) and the things one may show (7B31 to 7B3F), let people come and go, and end with the number of the
line to say. This tool walks a routine along every branch and writes the tree down in words (``Walk``),
works a tree out for a given memory (``Model``), and runs the program itself for the same memory on the
6502 bench (``Oracle``); ``--check`` compares the two. Where the walk meets something it does not know, it
says so. Reads the owner's file only.
"""
import argparse, os, random, sys, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes
from mos6502 import OPS, SIZE, IMM, ZP, ABS

HOME = 0x38000                                                 # bank 0E, at 8000 when it runs
PLACES = ((0x9923, 0x00, 0x80), (0x9A23, 0x80, 0x40))          # the two lists of places: first kind, how many
ENTER, ASKED, SHOWN, LEAVE = 0x97A0, 0x9251, 0x93CD, 0x91DC    # a person is spoken to; after an answer to a word; to a thing; the talk ends at once
MASK, INDEX = 0xA400, 0xA500                                   # flag n: bit MASK[n] of byte INDEX[n], from 6040 (flags) or 601A (story things held)
FLAGS, HELD, THINGS, WORDS, PEOPLE = 0x6040, 0x601A, 0x6060, 0x6080, 0x7500
RISE = (0xA1BD, 0xA1E4, 0xeb5f5993)                                     # the rise of a number: from, to, CRC-32 of the bytes between (worked by hand, see Model.rise)
GUESTS = 0x9C45                                                # bank 00: places of the six guests, numbers 4 to 9
CALLS = {0x989E: 'flag', 0x98C7: 'appears', 0x9907: 'leaves', 0x98B1: 'set', 0x98EF: 'cleared', 0x9873: 'gets', 0x9573: 'gets new', 0x958C: 'takes',
         0x9863: 'room', 0xF308: 'down', 0x98E1: 'battle', 0x98E8: 'enter', 0x9821: 'swap', 0x97FF: 'put away', 0xC018: 'guest', 0x9597: 'learns'}
CARRY = {'room': ('there is no free place among the 32 things', 'there is a free place among the 32 things'),
         'down': ('the first three members are all dead, stone or toads', 'one of the first three members is neither dead, stone nor a toad'),
         'gets': ('it could not be given (no free place)', 'it was given'), 'gets new': ('it was not given (held already, or no free place)', 'it was given'),
         'takes': ('it was held', 'it was not held')}
NAMED = {0x6000: 'the ship (6000)', 0x6004: 'the airship (6004)', 0x6008: 'the chocobo (6008)', 0x6009: 'the place of the chocobo, across (6009)', 0x600A: 'the place of the chocobo, down (600A)',
         0x600C: 'the ferry (600C)', 0x44: 'what happens when the talk is over (44; 20 a battle, 80 a way into a map)', 0x6A: 'the formation of the battle to come (6A)',
         0x45: 'the entrance of the world to go through (45)'}
STATS = {0x10: 'strength', 0x11: 'agility', 0x12: 'stamina', 0x13: 'intellect', 0x14: 'spirit'}
MOST = 400                                                     # steps along one path before the walk gives up


class Unknown(Exception):
    """The model met a value the walk could not name."""


class Walk:
    """The routines as trees. A tree is a list of ('do', effect), ('say', value), ('if', condition, then, else) and ('on', address).
    Values: ('imm', n), ('row', i), ('mem', address), ('who',), ('flag', value), ('and' / 'or' / 'eor', value, value) or None for unknown."""

    #: The American prototype has three bytes more in bank 0E from 9695 on: its addresses are given here as those of the Japanese cartridge.
    FROM, MORE = 0x9695, 3
    DOWN = 0xF2D8                                              # and its question whether the whole party is down (0F:F308)

    def __init__(self, rom):
        self.rom = rom; self.b = rom.b; a, b = (HOME + at - 0x8000 + self.MORE for at in RISE[:2])
        self.moved = self.MORE if zlib.crc32(rom.b[a:b]) == RISE[2] else 0

    def byte(self, at): return self.b[HOME + at - 0x8000 + (self.moved if at >= self.FROM else 0)] if at < 0xC000 else self.b[0x3C000 + at - 0xC000]
    def word(self, at): v = self.byte(at) | self.byte(at + 1) << 8; return v - self.moved if self.FROM + self.moved <= v < 0xC000 else v

    def place(self, kind):
        for at, first, count in PLACES:
            if first <= kind < first + count: return self.word(at + 2 * (kind - first))
        raise IndexError(kind)

    def tree(self, at, reg=None, seen=(), steps=0, names=None, ends=()):
        """The tree of the routine at ``at``. ``names``: values for memory addresses (the word or thing chosen); ``ends``: addresses where the talk ends."""
        reg = dict(reg or {'a': None, 'x': None, 'y': None, 'z': None, 'c': None, 'temp': {}}); reg['temp'] = dict(reg['temp']); out = []; names = names or {}

        def read(arg):
            if arg in reg['temp']: return reg['temp'][arg]
            if arg in names: return names[arg]
            return ('row', arg - 0x7B00) if 0x7B00 <= arg < 0x7B18 else ('who',) if arg == 0xA0 else ('mem', arg)
        while True:
            steps += 1
            if steps > MOST or at in seen: out.append(('on', at)); return out
            if at in ends: out.append(('do', ('ends',))); out.append(('say', None)); return out
            if at == RISE[0]: out.append(('do', ('rise', reg['a']))); reg['a'] = reg['z'] = reg['c'] = None; seen = seen + (at,); at = RISE[1]; continue
            code = self.byte(at)
            if code not in OPS: out.append(('do', ('other', 'a byte that is no instruction, %02X' % code, at))); return out
            op, mode = OPS[code]; arg = self.byte(at + 1) if SIZE[mode] > 1 else None; nxt = at + SIZE[mode]
            if mode == ABS: arg = self.word(at + 1)
            plain = mode in (ZP, ABS); r = op[-1].lower()
            if op == 'RTS': out.append(('say', reg['a'])); return out
            if op == 'JMP' and mode == ABS and 0x8000 <= arg < 0xC000: seen = seen + (at,); at = arg; continue
            if op in ('LDA', 'LDX', 'LDY') and (mode == IMM or plain): reg[r] = ('imm', arg) if mode == IMM else read(arg); reg['z'] = ('value', reg[r])
            elif op in ('STA', 'STX', 'STY') and plain:
                if arg in (0x80, 0x81): reg['temp'][arg] = reg[r]
                else: out.append(('do', ('store', arg, reg[r])))
            elif op in ('AND', 'ORA', 'EOR') and (mode == IMM or plain):
                reg['a'] = ({'AND': 'and', 'ORA': 'or', 'EOR': 'eor'}[op], reg['a'], ('imm', arg) if mode == IMM else read(arg)); reg['z'] = ('value', reg['a'])
            elif op in ('CMP', 'CPX', 'CPY') and mode == IMM: reg['z'] = reg['c'] = ('compare', reg[{'CMP': 'a', 'CPX': 'x', 'CPY': 'y'}[op]], arg)
            elif op in ('TAX', 'TAY'): reg[r] = reg['a']; reg['z'] = ('value', reg['a'])
            elif op in ('TXA', 'TYA'): reg['a'] = reg[op[1].lower()]; reg['z'] = ('value', reg['a'])
            elif op == 'JSR':
                what = 'down' if self.moved and arg == self.DOWN else CALLS.get(arg)
                if what == 'flag': reg['a'] = ('flag', reg['y']); reg['z'] = ('value', reg['a'])
                elif what in ('appears', 'leaves', 'set', 'cleared'): out.append(('do', (what, reg['y']))); reg['a'] = reg['z'] = None
                elif what in ('gets', 'gets new', 'takes', 'battle', 'enter', 'learns'): out.append(('do', (what, reg['a']))); reg['a'] = reg['z'] = None; reg['c'] = ('call', what)
                elif what in ('room', 'down', 'swap', 'put away', 'guest'): out.append(('do', (what,))); reg['a'] = reg['x'] = reg['y'] = reg['z'] = None; reg['c'] = ('call', what)
                else: out.append(('do', ('call', arg, reg['a']))); reg['a'] = reg['x'] = reg['y'] = reg['z'] = None; reg['c'] = None
            elif op in ('BEQ', 'BNE', 'BCC', 'BCS'):
                target = nxt + (arg - 256 if arg & 0x80 else arg); seen = seen + (at,); on = 'z' if op in ('BEQ', 'BNE') else 'c'; want = op in ('BEQ', 'BCS'); src = reg[on]
                fixed = None
                if on == 'z' and src and src[0] == 'value' and src[1] and src[1][0] == 'imm': fixed = (src[1][1] == 0) == want
                if on == 'c' and src and src[0] == 'const': fixed = bool(src[1]) == want
                if fixed is not None: at = target if fixed else nxt; continue
                cond = ('zero' if on == 'z' else 'carry', src, want)
                out.append(('if', cond, self.tree(target, reg, seen, steps, names, ends), self.tree(nxt, reg, seen, steps, names, ends))); return out
            elif op in ('CLC', 'SEC'): reg['c'] = ('const', op == 'SEC')
            elif op in ('PHA', 'NOP'): pass
            else: out.append(('do', ('other', op, at))); reg['a'] = reg['z'] = None
            seen = seen + (at,); at = nxt

    # ---- in words
    def thing_bit(self, v):
        """The story thing a value like (601B and 02) asks about, or None."""
        if v and v[0] == 'and' and v[1] and v[2]:
            pair = (v[1], v[2]); m = next((p for p in pair if p[0] == 'mem' and HELD <= p[1] < HELD + 2), None); n = next((p for p in pair if p[0] == 'imm'), None)
            if m and n and n[1] and not n[1] & n[1] - 1: return (m[1] - HELD) * 8 + n[1].bit_length() - 1
        return None

    def name(self, v):
        if v is None: return 'something'
        what = v[0]
        if what == 'imm': return '%02X' % v[1]
        if what == 'row': return 'byte %d of its row' % v[1]
        if what == 'who': return 'the kind of person'
        if what == 'word': return 'the word'
        if what == 'thing': return 'the thing'
        if what == 'mem': return 'what is at %04X' % v[1]
        if what == 'flag': return 'flag ' + self.name(v[1])
        return '(%s %s %s)' % (self.name(v[1]), {'and': 'and', 'or': 'or', 'eor': 'turned over by'}[what], self.name(v[2]))

    def cond(self, c):
        what, src, want = c
        if what == 'zero':
            if src is None: return 'something is %s' % ('zero' if want else 'not zero')
            if src[0] == 'compare': return '%s is %s%s' % (self.name(src[1]), '' if want else 'not ', self.number(src[1], src[2]))
            v = src[1]; t = self.thing_bit(v)
            if t is not None: return 'the party %s %s' % ('does not hold' if want else 'holds', self.rom.name(t))
            if v and v[0] == 'flag': return '%s is %s' % (self.name(v), 'clear' if want else 'set')
            return '%s is %s' % (self.name(v), 'zero' if want else 'not zero')
        if src is None: return 'the carry is %s' % ('set' if want else 'clear')
        if src[0] == 'compare': return '%s is %s %02X' % (self.name(src[1]), 'not below' if want else 'below', src[2])
        pair = CARRY.get(src[1], ('the carry of "%s" is set' % src[1], 'the carry of "%s" is clear' % src[1])); return pair[0] if want else pair[1]

    def number(self, v, n):
        if v and v[0] == 'word': return '%d (%s)' % (n, self.rom.name(0xF0 + n))
        if v and v[0] == 'thing': return '%d (%s)' % (n, self.rom.name(n))
        return '%02X' % n

    def line(self, v, kind, row):
        """A value that is a line: its number and the beginning of its text."""
        name = ff2_nes.BOOK['people']['lists'][kind >= ff2_nes.BOOK['people']['second_from']] if kind is not None else None; n = None
        if v and v[0] == 'row' and row is not None: n = row[v[1]]
        if v and v[0] == 'imm': n = v[1]
        return self.name(v) if n is None or name is None else 'line %d %s' % (n, self.rom.said(name, n)[:64])

    def flag(self, v, on):
        if v and v[0] == 'who': return 'this person %s' % ('appears' if on else 'leaves')
        if v and v[0] == 'imm': return '%s %02X %s' % ('person' if v[1] < 0xC0 else 'shop' if v[1] < 0xDC else 'service' if v[1] < 0xE0 else 'thing', v[1], 'appears' if on else 'leaves')
        return 'flag %s is %s' % (self.name(v), 'set' if on else 'cleared')

    def guest(self, n):
        """The 118 bytes of guest ``n`` (4 to 9) in bank 00: 64 of the member, 54 of the skills."""
        p = self.b[GUESTS - 0x8000 + 2 * (n - 4)] | self.b[GUESTS - 0x8000 + 2 * (n - 4) + 1] << 8; return self.b[p - 0x8000:p - 0x8000 + 0x76]

    def effect(self, d, kind=None, row=None):
        what = d[0]; val = lambda v: '%02X' % row[v[1]] if v and v[0] == 'row' and row is not None else self.name(v)
        if what == 'store':
            at, v = d[1], d[2]
            if 0x7B21 <= at <= 0x7B2F: return 'asked about word %d (%s): %s' % (at - 0x7B20, self.rom.name(0xF0 + at - 0x7B20), self.line(v, kind, row))
            if 0x7B31 <= at <= 0x7B3F: return 'shown thing %d (%s): %s' % (at - 0x7B30, self.rom.name(at - 0x7B30), self.line(v, kind, row))
            if at == 0xE0: return 'jingle %s' % val(v)
            if at == 0x6C: return 'scene %s begins' % val(v)
            if at == 0x61: return 'guest %s is chosen%s' % (val(v), ' (%s)' % self.rom.words(self.guest(v[1])[2:8]).strip('\u3000 ') if v and v[0] == 'imm' and 4 <= v[1] <= 8 else '')
            if at == 0x62F5 and v == ('imm', 0x80): return 'the fourth place of the party is empty from now on (62F5 becomes 80)'
            if at in (HELD, HELD + 1) and v and v[0] == 'and' and v[1] == ('mem', at) and v[2] and v[2][0] == 'imm' and (v[2][1] ^ 0xFF) and not (v[2][1] ^ 0xFF) & (v[2][1] ^ 0xFF) - 1:
                return 'the mark that the party holds %s is cleared (%04X)' % (self.rom.name((at - HELD) * 8 + (v[2][1] ^ 0xFF).bit_length() - 1), at)
            if at in NAMED: return '%s becomes %s' % (NAMED[at], val(v))
            return '%04X becomes %s' % (at, val(v))
        if what in ('appears', 'set'): return self.flag(d[1], True) if what == 'appears' else 'flag %s is set, nothing appears' % self.name(d[1])
        if what in ('leaves', 'cleared'): return self.flag(d[1], False) if what == 'leaves' else 'flag %s is cleared, nothing leaves' % self.name(d[1])
        thing = lambda v: self.rom.name(v[1]) if v and v[0] == 'imm' else self.name(v)
        if what == 'gets': return 'the party gets %s' % thing(d[1])
        if what == 'gets new': return 'the party gets %s, if it does not hold it' % thing(d[1])
        if what == 'takes': return '%s is taken from the party' % thing(d[1])
        if what == 'learns': return 'the party learns the word %s' % self.name(d[1])
        if what == 'battle': return 'a battle begins with formation %s' % val(d[1])
        if what == 'enter': return 'the party is taken through entrance %s of the world' % val(d[1])
        if what == 'swap': return 'the fourth member changes places with the one put away (61C0 and 62C0 with 6090 and 60D0)'
        if what == 'put away': return 'the fourth member is put away (61C0 and 62C0 to 6090 and 60D0)'
        if what == 'guest': return 'the chosen guest takes the fourth place'
        if what == 'rise': return '%s of the member picked by the two top bits of the frame counter (F0) rises by 10, to 99 at most' % (STATS.get(d[1][1], 'number %02X' % d[1][1]) if d[1] and d[1][0] == 'imm' else 'a number')
        if what == 'ends': return 'the talk ends at once'
        if what == 'call': return 'calls %04X with %s' % (d[1], self.name(d[2]))
        if what in ('room', 'down'): return None
        return 'not read: %s at %04X' % (d[1], d[2])

    def words(self, tree, kind=None, row=None, depth=0, end=None):
        """The tree as lines of text. ``end``: what to write where a branch ends, for routines that do not end with a line to say."""
        pad = '  ' * depth; out = []
        for item in tree:
            what = item[0]
            if what == 'say': out.append(pad + (end if end else 'says ' + self.line(item[1], kind, row)))
            elif what == 'on': out.append(pad + 'goes on at %04X (seen before, or too far)' % item[1])
            elif what == 'if':
                out.append(pad + 'if %s:' % self.cond(item[1])); out += self.words(item[2], kind, row, depth + 1, end); out.append(pad + 'else:'); out += self.words(item[3], kind, row, depth + 1, end)
            else:
                text = self.effect(item[1], kind, row)
                if text: out.append(pad + text)
        return out

    def kind(self, k):
        """The words for kind ``k``: a list of lines of text."""
        return self.words(self.tree(self.place(k)), k, self.rom.person(k)[1])

    def after(self, shown=False):
        """The tree of what follows an answer: to a word asked about, or to a thing shown."""
        return self.tree(SHOWN if shown else ASKED, names={8: ('thing',) if shown else ('word',)}, ends=(LEAVE,))

    def paths(self, tree, conds=()):
        """Every way through a tree as (conditions, effects)."""
        done = []; out = []
        for item in tree:
            if item[0] == 'do': done.append(item[1])
            elif item[0] == 'if':
                for c, branch in ((item[1], item[2]), ((item[1][0], item[1][1], not item[1][2]), item[3])):
                    out += [(cs, done + es) for cs, es in self.paths(branch, conds + (c,))]
                return out
            else: return [(conds, done)]
        return [(conds, done)]

    def pairs(self, shown=False):
        """What follows an answer, as lines: the kind of person, the word or thing, the other conditions and what happens."""
        out = []
        for conds, effects in self.paths(self.after(shown)):
            texts = [t for t in (self.effect(e) for e in effects) if t]
            if not texts: continue
            keep = [self.cond(c) for c in conds if not (c[0] == 'zero' and c[1] and c[1][0] == 'compare' and not c[2])]
            out.append('%s: %s' % (', '.join(keep), '; '.join(texts)))
        return out

    @staticmethod
    def unread(tree):
        """How many places of a tree the tool could not read."""
        n = 0
        for item in tree:
            if item[0] == 'on': n += 1
            elif item[0] == 'if': n += (item[1][1] is None) + Walk.unread(item[2]) + Walk.unread(item[3])
            elif item[0] == 'do' and item[1][0] in ('other', 'call'): n += 1
        return n

    @staticmethod
    def says(tree):
        """The values a tree ends with."""
        out = []
        for item in tree:
            if item[0] == 'say': out.append(item[1])
            elif item[0] == 'if': out += Walk.says(item[2]) + Walk.says(item[3])
        return out


class Model:
    """A tree worked out on a memory of 64 KiB (a bytearray, changed in place)."""

    def __init__(self, rom): self.rom = rom; self.b = rom.b; self.walk = Walk(rom)

    def bit(self, n): return self.b[HOME + MASK - 0x8000 + n], self.b[HOME + INDEX - 0x8000 + n]

    def value(self, v, mem):
        if v is None: raise Unknown
        what = v[0]
        if what == 'imm': return v[1]
        if what == 'row': return mem[0x7B00 + v[1]]
        if what == 'who': return mem[0xA0]
        if what in ('word', 'thing'): return mem[8]
        if what == 'mem': return mem[v[1]]
        if what == 'flag': m, i = self.bit(self.value(v[1], mem)); return mem[FLAGS + i] & m
        a, b = self.value(v[1], mem), self.value(v[2], mem); return a & b if what == 'and' else a | b if what == 'or' else a ^ b

    def free(self, mem): return next((i for i in range(0x20) if not mem[THINGS + i]), None)

    def gets(self, mem, thing):
        i = self.free(mem)
        if i is None: return True
        mem[THINGS + i] = thing
        if thing < 0x10: m, j = self.bit(thing); mem[HELD + j] |= m; mem[0xE0] = 0x47
        return False

    def rise(self, mem, off):
        """0E:A1BD: X = two top bits of F0 with the number's place; the number and its worked copy 16 further on rise by 10; 100 and more become 99."""
        x = mem[0xF0] & 0xC0 | off
        for base in (0x6100, 0x6110):
            t = mem[base + x] + 10 & 0xFF; mem[base + x] = 99 if t >= 100 else t

    def do(self, d, mem, carry):
        what = d[0]
        if what == 'store': mem[d[1]] = self.value(d[2], mem)
        elif what in ('appears', 'set', 'leaves', 'cleared'):
            n = self.value(d[1], mem); m, i = self.bit(n)
            if what in ('appears', 'set'): mem[FLAGS + i] |= m
            else: mem[FLAGS + i] &= ~m & 0xFF
            if what == 'appears':
                y = next((y for y in range(0, 0xC0, 0x10) if mem[PEOPLE + 10 + y] == n), None)
                if y is not None: mem[PEOPLE + y] = n
            if what == 'leaves':
                y = next((y for y in range(0, 0xF0, 0x10) if mem[PEOPLE + y] == n), None)
                if y is not None: mem[PEOPLE + y] = 0
        elif what == 'gets': carry = self.gets(mem, self.value(d[1], mem))
        elif what == 'gets new': t = self.value(d[1], mem); carry = True if t in mem[THINGS:THINGS + 0x20] else self.gets(mem, t)
        elif what == 'takes':
            t = self.value(d[1], mem); i = mem.find(bytes([t]), THINGS, THINGS + 0x20); carry = i >= 0
            if carry: mem[i] = 0
        elif what == 'room': carry = self.free(mem) is None
        elif what == 'down': carry = all(mem[0x6101 + 0x40 * i] & 0xE0 for i in range(3))
        elif what == 'battle': mem[0x6A] = self.value(d[1], mem); mem[0x44] = 0x20
        elif what == 'enter': mem[0x45] = self.value(d[1], mem); mem[0x44] = 0x80
        elif what in ('swap', 'put away'):
            for a, b, n in ((0x61C0, 0x6090, 0x40), (0x62C0, 0x60D0, 0x30), (0x62F0, 0x62F6, 6)):
                for i in reversed(range(n)):
                    if what == 'swap': mem[a + i], mem[b + i] = mem[b + i], mem[a + i]
                    else: mem[b + i] = mem[a + i]
            if what == 'swap': mem[0x62F5] = mem[0x61C1] = 0
        elif what == 'guest':
            n = mem[0x61]; g = self.walk.guest(n); mem[0x61C0:0x6200] = g[:0x40]; mem[0x62C0:0x62F6] = g[0x40:0x76]
            if n == 9: mem[0x61C2:0x61C8] = mem[0x6276:0x627C]
        elif what == 'rise': self.rise(mem, self.value(d[1], mem))
        elif what == 'learns':
            w = self.value(d[1], mem); i = mem.find(bytes([w]), WORDS, WORDS + 0x10)
            if i < 0: mem[WORDS + 1:WORDS + 0x10] = mem[WORDS:WORDS + 0x0F]; mem[WORDS] = w; mem[0xE0] = 0x49
            elif i > WORDS: mem[WORDS + 1:i + 1] = mem[WORDS:i]; mem[WORDS] = w
        elif what == 'ends': pass
        else: raise Unknown
        return carry

    def run(self, tree, mem):
        """Work the tree out; gives the value it ends with (the line said), or None where the walk does not know it."""
        carry = None
        while True:
            for item in tree:
                if item[0] == 'do': carry = self.do(item[1], mem, carry)
                elif item[0] == 'say':
                    try: return self.value(item[1], mem)
                    except Unknown: return None
                elif item[0] == 'on': raise Unknown
                else:
                    what, src, want = item[1]
                    if src is None: raise Unknown
                    if src[0] == 'compare': got = self.value(src[1], mem) == src[2] if what == 'zero' else self.value(src[1], mem) >= src[2]
                    elif what == 'zero': got = self.value(src[1], mem) == 0
                    else: got = bool(carry)
                    tree = item[2] if got == want else item[3]; break
            else: return None

    def speak(self, kind, mem):
        """What 0E:97A0 does for a person of ``kind``: the row to 7B00, the answers cleared, then the kind's routine."""
        mem[0xA0] = kind; mem[0x7B00:0x7B18] = self.rom.person(kind)[1]; mem[0x7B20:0x7B40] = bytes(0x20)
        return self.run(self.walk.tree(self.walk.place(kind)), mem)


class Services:
    """The four services (kinds DC to DF) as far as they are sums: the inn's price and rest, the sanctuary, paying."""
    PRICE, REST, RISE_ONE, PAY = 0x8D13, 0x8DD2, 0x8CFE, 0x9081

    @staticmethod
    def here(mem, x, alive=True): return not mem[0x6235 + x] & 0x80 and not (alive and mem[0x6101 + x] & 0xC0)

    @classmethod
    def price(cls, mem):
        """0E:8D13: a quarter of the hit points missing, then the magic points missing, of members there and neither dead nor stone; sums of 16 bits."""
        word = lambda at: mem[at] | mem[at + 1] << 8; total = 0
        for x in range(0, 0x100, 0x40):
            if cls.here(mem, x): total = total + (word(0x610A + x) - word(0x6108 + x)) & 0xFFFF
        total >>= 2
        for x in range(0, 0x100, 0x40):
            if cls.here(mem, x): total = total + (word(0x610E + x) - word(0x610C + x)) & 0xFFFF
        return total

    @classmethod
    def rest(cls, mem):
        """0E:8DD2: hit points and magic points to their most."""
        for x in range(0, 0x100, 0x40):
            if cls.here(mem, x): mem[0x6108 + x:0x610A + x] = mem[0x610A + x:0x610C + x]; mem[0x610C + x:0x610E + x] = mem[0x610E + x:0x6110 + x]

    @classmethod
    def any_dead(cls, mem):
        """0E:8CB9: is one of the first three dead, or the fourth when it is there."""
        return bool(((0 if mem[0x62F5] & 0x80 else mem[0x61C1]) | mem[0x6101] | mem[0x6141] | mem[0x6181]) & 0x80)

    @classmethod
    def raise_dead(cls, mem):
        """0E:8CDA: every dead member who is there lives, with 1 in the low byte of the hit points."""
        for x in range(0, 0x100, 0x40):
            if cls.here(mem, x, alive=False) and mem[0x6101 + x] & 0x80: mem[0x6101 + x] &= 0x7F; mem[0x6108 + x] = 1

    @staticmethod
    def pay(mem, price):
        """0E:9081: True when the gil (601C to 601E) is not enough; else the price is taken."""
        gil = mem[0x601C] | mem[0x601D] << 8 | mem[0x601E] << 16
        if gil < price: return True
        gil -= price; mem[0x601C], mem[0x601D], mem[0x601E] = gil & 0xFF, gil >> 8 & 0xFF, gil >> 16; return False


class Oracle:
    """The program itself on the bench: bank 0E at 8000, the fixed bank at C000, the bank switch answered by a hook."""
    KEPT = ((0x6000, 0x6300), (0x7500, 0x7600), (0x7B00, 0x7B40))  # what is compared, with the single bytes below
    BYTES = (0x44, 0x45, 0x61, 0x6A, 0x6C, 0xE0)

    def __init__(self, rom):
        import mos6502
        self.rom = rom; self.b = mos6502.Bench(); self.b.lay(0xC000, rom.b[0x3C000:0x40000]); self.b.hooks[0xFE1A] = lambda bench: self.bank(bench.cpu.a & 0x0F)
        self.b.hooks[LEAVE] = lambda bench: None

    def bank(self, n): self.b.lay(0x8000, self.rom.b[n * 0x4000:(n + 1) * 0x4000])

    def run(self, at, mem, x=0):
        """Lay the low 32 KiB of ``mem``, run the routine, and give (A, the memory after)."""
        self.bank(0x0E); self.b.lay(0, mem[:0x8000]); c = self.b.call(at, x=x); return c.a, bytearray(self.b.mem[0:0x10000])

    @classmethod
    def same(cls, a, b): return all(a[lo:hi] == b[lo:hi] for lo, hi in cls.KEPT) and all(a[i] == b[i] for i in cls.BYTES)


def memory(rnd, kind):
    """A memory by chance: flags, things, members, people; the person spoken to stands first."""
    mem = bytearray(0x10000); mem[0x6000:0x6300] = rnd.randbytes(0x300); mem[PEOPLE:PEOPLE + 0x100] = rnd.randbytes(0x100); mem[0xF0] = rnd.randrange(256)
    style = rnd.randrange(4)
    if style == 0: mem[FLAGS:FLAGS + 0x20] = bytes(0x20)
    if style == 1: mem[FLAGS:FLAGS + 0x20] = b'\xff' * 0x20
    for i in range(0x20): mem[THINGS + i] = 0 if rnd.random() < (0.02 if style == 2 else 0.5) else rnd.randrange(1, 0x80)
    for i in range(3): mem[0x6101 + 0x40 * i] = rnd.choice((0, 0, 0x80, 0x40, 0x20, 0x04, 0xC0)) if style != 3 else rnd.choice((0x80, 0x40, 0x20))
    for y in range(0, 0x100, 0x10):
        k = rnd.randrange(0xC0); mem[PEOPLE + 10 + y] = k; mem[PEOPLE + y] = k if rnd.random() < 0.5 else 0
    mem[PEOPLE] = mem[PEOPLE + 10] = kind; mem[0x61] = rnd.randrange(4, 10)
    return mem


def checks(rom, cases=24, seed=1):
    w = Walk(rom); out = []; say = lambda *a: out.append(a); trees = {k: w.tree(w.place(k)) for k in range(0xC0)}
    say('kinds of person whose routine lies in bank 0E between 9AA3 and A400', sum(0x9AA3 <= w.place(k) < 0xA400 for k in range(0xC0)), 0xC0)
    say('kinds whose routine is read along every branch with nothing left unread', sum(not w.unread(t) for t in trees.values()), 0xC0)
    ends = [(k, v) for k, t in trees.items() for v in w.says(t)]
    say('ends of all branches that say one of the 24 bytes copied for the kind; the one left over is kind 00, whose routine only returns', sum(bool(v) and v[0] == 'row' and v[1] < 24 for _k, v in ends) + (trees[0] == [('say', None)]), len(ends))
    lines = {(k >= 0x60, rom.person(k)[1][v[1]]) for k, v in ends if v and v[0] == 'row'}
    say('lines of the two lists that some person says at the end of a branch: %d of 512' % len(lines), len(lines) > 380, True)
    say('the bytes of the rise of a number (0E:%04X to 0E:%04X) are the ones the model was written for' % RISE[:2], zlib.crc32(rom.b[HOME + RISE[0] - 0x8000:HOME + RISE[1] - 0x8000]) == RISE[2], True)
    say('what follows an answer is read with nothing left unread: words asked about, things shown', (w.unread(w.after()), w.unread(w.after(True))), (0, 0))
    # the trees beside the program
    m, o, rnd = Model(rom), Oracle(rom), random.Random(seed); good = total = said = 0
    for k in range(0xC0):
        for _ in range(cases):
            mem = memory(rnd, k); mine = bytearray(mem); total += 1
            a, theirs = o.run(ENTER, mem)
            try: line = m.speak(k, mine)
            except Unknown: continue
            good += o.same(mine, theirs) and line in (None, a); said += line is not None
    say('a person spoken to: the tree and the program (0E:97A0) leave the same line and the same memory, %d cases for each of 192 kinds (the line itself compared in %d)' % (cases, said), good, total)
    for shown, at, what in ((False, ASKED, 'a word asked about (0E:%04X)' % ASKED), (True, SHOWN, 'a thing shown (0E:%04X)' % SHOWN)):
        tree = w.after(shown); pairs = set()
        for conds, effects in w.paths(tree):
            if effects: pairs.add(tuple(c[1][2] for c in conds if c[0] == 'zero' and c[1] and c[1][0] == 'compare' and c[2])[:2])
        good = total = 0
        for i in range(cases * 40):
            k, n = rnd.choice(sorted(p for p in pairs if len(p) == 2)) if i % 3 else (rnd.randrange(0xC0), rnd.randrange(1, 16))
            mem = memory(rnd, k); mem[0xA0] = k; mem[8] = n; mem[0x7B00:0x7B18] = rom.person(k)[1]; mine = bytearray(mem); total += 1
            _a, theirs = o.run(at, mem)
            try: m.run(tree, mine)
            except Unknown: continue
            good += o.same(mine, theirs)
        say('%s: the tree and the program leave the same memory; %d pairs of person and number do something' % (what, len(pairs)), good, total)
    good = total = 0
    for i in range(cases * 20):
        mem = memory(rnd, 0); price = rnd.randrange(0x10000); mem[0x80], mem[0x81] = price & 0xFF, price >> 8
        if i % 3 == 0: mem[0x601E] = 0
        if i % 5 == 0: mem[0x601E] = 0; mem[0x601D] = price >> 8
        for x in range(0, 0x100, 0x40):
            if rnd.random() < 0.7: mem[0x6235 + x] &= 0x7F
            if rnd.random() < 0.6: mem[0x6101 + x] &= 0x3F
        mine = bytearray(mem); total += 1; ok = True
        _a, theirs = o.run(Services.PRICE, mem); ok &= theirs[0x61] | theirs[0x62] << 8 == Services.price(mine)
        _a, theirs = o.run(Services.REST, mem); Services.rest(mine); ok &= o.same(mine, theirs); mem = bytearray(mine)
        for x in range(0, 0x100, 0x40): _a, theirs = o.run(Services.RISE_ONE, mem, x=x); mem[0x6000:0x6300] = theirs[0x6000:0x6300]
        Services.raise_dead(mine); ok &= o.same(mine, mem)
        o.bank(0x0E); o.b.lay(0, mem[:0x8000]); c = o.b.call(Services.PAY); ok &= bool(c.c) == Services.pay(mine, price) and o.same(mine, bytearray(o.b.mem[0:0x10000]))
        good += ok
    say('the services: the inn\'s price (0E:8D13) and rest (0E:8DD2), the sanctuary (0E:8CFE) and paying (0E:9081), model and program', good, total)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--english', metavar='PROTOTYPE')
    a.add_argument('--cases', type=int, default=24); a.add_argument('--seed', type=int, default=1)
    a.add_argument('--kind', help='hex, 00 to BF, or "all"'); a.add_argument('--asked', action='store_true'); a.add_argument('--shown', action='store_true')
    a = a.parse_args(); rom = ff2_nes.Rom(a.rom)
    if not rom.known: sys.exit('not the Japanese cartridge')
    if a.english: rom.other = ff2_nes.Rom(a.english)
    w = Walk(rom); bad = 0
    try:
        if a.check:
            for what, good, of in checks(rom, a.cases, a.seed):
                bad += good != of; count = '%d of %d' % (good, of) if type(of) is int and of < 1 << 20 else ''
                print('%s  %s  %s' % ('ok  ' if good == of else 'open', count, what))
        for k in (range(0xC0) if a.kind == 'all' else [int(a.kind, 16)] if a.kind else []):
            print('kind %02X, routine at 0E:%04X, row %s' % (k, w.place(k), rom.person(k)[1].hex(' ')))
            for line in w.kind(k): print('  ' + line)
        for shown in (False, True):
            if (a.shown if shown else a.asked):
                for line in w.pairs(shown): print(line)
    except BrokenPipeError: pass
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
