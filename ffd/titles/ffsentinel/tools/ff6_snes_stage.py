#!/usr/bin/env python3
"""Play the battle shows of FF6 (SNES, Japan and USA) on the bench: the cartridge's own program does all of it.

  python3 -B tools/ff6_snes_stage.py ROM --list                 # everything that can be shown
  python3 -B tools/ff6_snes_stage.py ROM --check [GROUP]        # play all of it without pictures: frames of each
  python3 -B tools/ff6_snes_stage.py ROM --show Magic 0         # commands of the script as they run, frame by frame

C2/0000 is the battle; it asks C1/0000 for pictures (A = 0 set up, 1 next frame, 4 play the script at 7E/2D6E). The stage
lets the battle begin, stops it at the first call with 1 and then calls C1/0000 itself with 4 and a script of one step:
06, command, number, second number; beside it 7E/2C6E says who (bit 7 of the first byte: a monster; the second: which
fighter) and whom (members in the low, monsters in the high byte). Evidence: docs/games/ff6-snes-media.md.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snes_bench as B
from ff6_rom import Rom
from ff6_snes_anim import Animation
from snes_stage import MONSTER, Show, Stage, silence

SCRIPT, WHO = 0x2D6E, 0x2C6E
MONSTERS = 0x201E                                         # which of the six places have a monster to be seen
FIGHT, ITEM, MAGIC, SWORD, THROW, TOOL, BLITZ, SUMMON = 0, 1, 2, 7, 8, 9, 0x0A, 0x19
#: commands that show something of their own, without a number
GESTURES = 3, 4, 5, 6, 0x0B, 0x0D, 0x0E, 0x10, 0x11, 0x14, 0x18, 0x1A, 0x1B, 0x1C
TOOLS = 0xA3                                              # item number of the first tool
GROUPS = (('Magic', 0, 0x36), ('Espers', 0x36, 0x51), ('Skills of members', 0x51, 0x7D), ('Tools, Magitek, Lore', 0x7D, 0xA3), ('Attacks of monsters', 0xA3, 0xEE),
          ('Last attempts and special', 0xF0, 0x100))


def first_bit(mask):
    return (mask & -mask).bit_length() - 1 if mask else 0


class Ff6Stage(Stage):
    def __init__(self, reader):
        super().__init__(reader)
        at = self.find('AD .. .. D0 04 22 03 00 C2', 0x101FB, 0x10229)
        self.still = self.word(at + 1)                    # not 0: time in the battle stands still (C1/01FB)
        at = self.find('DF .. .. C2 90 .. BF .. .. C2', 0x20000, 0x23000)
        first, command = (self.word(at + k) + 0x20000 for k in (1, 7))      # which command an attack number belongs to (C2/1DBA)
        self.ranges = list(zip(self.rom[first:first + 11], self.rom[command:command + 11]))
        self.reader = 0xC00000 | self.find('29 7F 0A 8E .. 7A AA A4 5B C8 84 5B 7C', 0x10000, 0x20000)      # runs a command of an animation script
        self.frames = 0xC00000 | self.find('A7 5B 10 .. C9 FF D0 08', 0x10000, 0x20000)      # reads a step, frames too (C1/C6F7)
        self.speaker = 0xC00000 | self.find('8D .. .. A5 10 8D .. .. A9 18 8D .. .. EE .. ..', 0x10000, 0x20000)      # A = sound effect (C1/17EF)
        self.language = Animation.over(reader)

    def words(self, address):
        if address >> 16 != 0xD0:
            return ''
        _n, what, operands, _to, _on = self.language.step(address & 0xFFFF)
        return (what or 'command %02X' % self.rom[address & 0x3FFFFF]) + (': ' + operands.hex(' ') if operands else '')

    def prepare(self, formation=0, ground=1, party=(0, 1, 4, 5)):
        """``formation``: monsters; ``ground``: battle background; ``party``: up to four actors."""
        m, ram, r = self.m, self.m.ram, self.r
        silence(m, 0xC50000, 0xC50004)
        ram[0x1500] = ram[0x1504] = 0x40                  # RTI until the battle brings its own
        for k, a in enumerate(party):
            row = r.row('characters', a)
            at = 0x1600 + 37 * a
            name = self.r.table('character_names')
            ram[at:at + 9] = bytes([a, a]) + self.rom[name[0] + 6 * a:name[0] + 6 * a + 6] + bytes([40])
            ram[at + 9:at + 17] = bytes([0xE7, 3] * 4)
            ram[at + 0x16:at + 0x1E] = bytes(row[2:10])
            ram[at + 0x1E] = 0xFF
            ram[at + 0x1F:at + 0x25] = bytes(row[15:21])
            ram[0x1850 + a] = 0x41 | k << 3
        ram[0x1A6D], ram[0x1D4D] = 1, 0x2A
        ram[0x1D55:0x1D57] = b'\xFF\x7F'                  # colour of the letters, then the windows as the game starts with them
        ram[0x1D57:0x1DC7] = b''.join(self.rom[0x2D1C02 + 32 * k:0x2D1C10 + 32 * k] for k in range(8))
        ram[0x11E0:0x11E4] = bytes([formation & 255, formation >> 8, ground, 0])
        m.io[0], m.s = 0x81, 0x15F7
        m.begin(0xC20000, db=0, d=0)
        self.until([0xC10000], when=lambda q: q.a & 255 == 1)
        ram[self.still] = 1
        here = lambda q: (q.x, q.ram[0x5B] | q.ram[0x5C] << 8 | q.ram[0x5D] << 16)
        m.watch[self.reader] = lambda q: self.course.append(here(q))
        m.watch[self.frames] = lambda q: self.rom[here(q)[1] & 0x3FFFFF] < 0x80 and self.course.append(here(q))
        m.watch[self.speaker] = lambda q: self.sounds.append(q.a & 255)

    def command(self, attack):
        """The command under which the program shows an attack number."""
        return next((c for first, c in reversed(self.ranges) if attack >= first), MAGIC)

    def aim(self, show, monster):
        """Whom the game's cursor would stand on. Bits of the target byte: 6 the other side, 3 a whole side, 2 without 3 everybody."""
        command = show.how[0]
        if command == ITEM:
            target = self.r.row('items', show.number)[14]
        elif show.number < 256 and command not in (FIGHT, THROW, TOOL) and show.group != 'Commands':
            target = self.r.row('magic', show.number)[0]
        else:
            target = 0x41
        other = bool(target & 0x40)
        here = self.m.ram[MONSTERS]
        whole = target & 0x0C
        foes, friends = here if whole else here & -here, 15 if whole else 1
        if whole == 4:
            return foes << 8 | friends
        return foes << 8 if monster != other else friends

    def begin(self, show, by, whom=None):
        ram = self.m.ram
        command, a, b = show.how
        ram[SCRIPT:SCRIPT + 5] = bytes([6, command, a, b, 0xFF])
        monster = by == MONSTER
        whom = whom if whom is not None else self.aim(show, monster)
        mask = [whom & 255, whom >> 8]
        ram[WHO:WHO + 32] = bytes([0x80 if monster else 0, 4 + first_bit(ram[MONSTERS]) if monster else 0] + mask * 2 + [0] * 10) + b'\xFF' * 16
        self.m.begin(0xC10000, a=4)

    def shows(self):
        r, out = self.r, []
        magic, items, bushido = r.names('magic'), r.names('items'), r.names('bushido')
        for group, first, end in GROUPS:
            for n in range(first, end):
                c = self.command(n)
                c, k = {SWORD: (SWORD, n - 0x55), BLITZ: (BLITZ, n - 0x5D), TOOL: (MAGIC, n)}.get(c, (c, n))
                name = bushido[n - 0x55] if 0x55 <= n < 0x5D else magic[n]
                out.append(Show(group, n, name, (c, k, 0)))
        kinds = [r.row('items', i)[0] & 7 for i in range(256)]
        for i in range(256):
            if kinds[i] == 1 and i < 0x5A:
                out.append(Show('Weapons', i, items[i], (FIGHT, 0, i)))
        for k in range(8):
            out.append(Show('Tools of a member', TOOLS + k, items[TOOLS + k], (TOOL, k, 0)))
        for i in range(0xE0, 0xFF):
            if self.word(0x110000 + 2 * (i - 0xE0)) != 0xFFFF:
                out.append(Show('Items', i, items[i], (ITEM, i, 0)))
        names = r.names('commands')
        out += [Show('Commands', c, names[c], (c, 0, 0)) for c in GESTURES]
        return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom')
    A.add_argument('--list', action='store_true')
    A.add_argument('--check', nargs='?', const='')
    A.add_argument('--show', nargs=2, metavar=('GROUP', 'NUMBER'))
    a = A.parse_args()
    stage = Ff6Stage(Rom(a.rom))
    shows = stage.shows()
    if a.list:
        for s in shows:
            print('%-28s %3d  %-16s command %02X, %d %d' % (s.group, s.number, s.name, *s.how))
    if a.check is not None:
        stage.report(a.check)
    if a.show:
        stage.print_course(*a.show)


if __name__ == '__main__':
    main()
