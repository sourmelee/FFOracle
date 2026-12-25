#!/usr/bin/env python3
"""Play the battle shows of FF4 (SNES, all four cartridges) on the bench: the cartridge's own program does all of it.

  python3 -B tools/ff4_snes_stage.py ROM --list                 # everything that can be shown
  python3 -B tools/ff4_snes_stage.py ROM --check [GROUP]        # play all of it without pictures: frames of each
  python3 -B tools/ff4_snes_stage.py ROM --show Black 25        # steps of the script as they run, frame by frame

03/8000 is the battle; it asks 02/8003 for pictures (A = 2 next frame, 5 play the script at 7E/33C2). The stage lets the
battle begin, stops it at the first call with 2 and then calls 02/8003 itself with 5. A script (02/BF4F) is a row of bytes
up to FF: 01 to A8 an action (0F/A050), C0 and on a command of the player, C0 + its number (table 02/C04D; C0 the blow with
what 7E/32DB says is in the hand, C1 with the number of an item behind it, C2 to C4 the chant before magic). Eight bytes at
7E/34C2 say who and whom: 80 a monster acts, number of the fighter, 80 at the monsters, whom (bit 7 = the first).
The chant and the spell are two bytes, so the thirty actions that routines draw alone play too (Meteor, Odin's cut).
Evidence: docs/games/ff4-snes-media.md.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snes_bench as B
from ff4_rom import Rom
from snes_stage import MONSTER, Show, Stage

SCRIPT, WHO, HANDS, KINDS = 0x33C2, 0x34C2, 0x32DB, 0x29CA       # 29CA: how many monsters of each of the three kinds
COMMAND, ITEM = 0xC0, 0xC1
#: name of a list, first and last spell, the command whose chant goes before it
GROUPS = (('White Magic', 1, 24, 0xC2), ('Black Magic', 25, 48, 0xC3), ('Ninjutsu', 64, 71, 0xC3), ('Summons', 77, 93, 0xC4), ('Attacks of monsters', 94, 168, None))
GESTURES = 6, 8, 9, 0x0B, 0x0C, 0x0E, 0x0F, 0x10, 0x12, 0x13, 0x16, 0x19, 0x1A, 0x1B, 0x1C, 0x1E


class Ff4Stage(Stage):
    def __init__(self, reader):
        super().__init__(reader)
        at = self.find('AD .. .. A8 B7 02 C9 FF D0', 0x10000, 0x18000) + 4      # reads a step of an action's script (02/F830)
        self.reader = at >> 15 << 16 | at & 0x7FFF | 0x8000

    def sound(self, m):
        """The sound driver says that it has done what it was told (1E00 order, 1E01 number; 1E04 and 1E05 its answer, 13/FF1D)."""
        r = m.ram
        r[0x1E05], r[0x1E04] = r[0x1E01], r[0x1E00]
        if r[0x1E00] == 2:                                # order 2: a sound effect
            self.sounds.append(r[0x1E01])
        return B.ret_far(m)

    def step(self, m):
        r, d = m.ram, m.d
        here = 0, (r[d + 2] | r[d + 3] << 8 | r[d + 4] << 16) + m.y
        if here != self.last:                             # the same step is read again until its time is over
            self.last = here
            self.course.append(here)

    def words(self, address):
        c, n = self.rom[(address >> 16) * 0x8000 + (address & 0x7FFF):][:2]
        if c < 0x80:
            return 'frame %d' % c
        return 'end of the script' if c == 0xFF else 'the screen flashes: %d' % n if c & 0xF8 == 0x88 else 'move: direction %d, distance %d' % (c >> 4 & 7, c & 7)

    def prepare(self, formation=0, ground=0, party=(0, 1, 2, 3)):
        """``formation``: monsters; ``ground``: battle background; ``party``: up to five rows of the members' table."""
        m, ram, rom = self.m, self.m.ram, self.rom
        m.hooks.update({0x048000: B.ret_far, 0x048004: self.sound})
        m.watch[self.reader] = self.step
        self.last = None
        for k, a in enumerate(party):                     # as 00/94F1 makes a member, only stronger
            row, at = rom[0x7A900 + 32 * a:0x7A920 + 32 * a], 0x1000 + 64 * k
            gear = (row[0] & 31) - 1
            ram[at:at + 20], ram[at + 20:at + 25] = row[:20], row[15:20]
            ram[at + 2] = 30
            ram[at + 7:at + 15] = b'\xE7\x03' * 4
            ram[at + 0x2D:at + 0x30], ram[at + 0x37:at + 0x40] = row[20:23], row[23:32]
            ram[at + 0x30:at + 0x37] = rom[0x7AB00 + 7 * gear:0x7AB07 + 7 * gear]
        ram[0x1500:0x1554] = rom[0x7A710:0x7A764]         # the names
        ram[0x16AA:0x16AC] = b'\x00\x50'                  # windows in blue
        ram[0x1800:0x1803] = bytes([formation & 255, formation >> 8, ground])
        ram[0x200] = ram[0x204] = 0x40                    # RTI until the battle brings its own
        self.members = 0x100 - (0x100 >> len(party))
        m.s = 0x2F0
        m.begin(0x038000, db=0, d=0)
        self.until([0x028003], when=lambda q: q.a & 255 == 2)

    def aim(self, show, monster):
        """Bits of the target byte: 7 at the other side, 6 a whole side."""
        first = show.how[0]
        if first == ITEM:
            target = self.rom[0x79680 + 6 * (show.number - 176)] if 176 <= show.number < 224 else 0
        elif show.number and show.how[-1] < 0xC0:
            target = self.rom[0x797A0 + 6 * show.number]
        else:
            target = 0x80
        there = min(8, sum(self.m.ram[KINDS:KINDS + 3])) or 1
        if monster != bool(target & 0x80):
            return 0x80, 0x100 - (0x100 >> there) if target & 0x40 else 0x80
        return 0, self.members if target & 0x40 else 0x80

    def begin(self, show, by, whom=None):
        ram = self.m.ram
        monster = by == MONSTER
        side, mask = whom if whom is not None else self.aim(show, monster)
        how = show.how[-1:] if monster and len(show.how) == 2 and show.how[0] != ITEM else show.how      # a monster does not chant
        ram[SCRIPT:SCRIPT + 32] = bytes(how) + b'\xFF' * (32 - len(how))
        if show.group == 'Weapons':
            ram[HANDS], ram[HANDS + 4] = show.number, 0
        ram[WHO:WHO + 8] = bytes([0x80 if monster else 0, 0, side, mask, 0, 0, 0, 0])
        self.last = None
        self.m.begin(0x028003, a=5)

    def shows(self):
        r, out = self.r, []
        spells, items, commands = r.names('spells'), r.names('items'), r.names('commands')
        for group, first, last, chant in GROUPS:
            out += [Show(group, n, spells[n], (chant, n) if chant else (n,)) for n in range(first, last + 1)]
        out += [Show('Weapons', n, items[n], (COMMAND,)) for n in range(1, 97) if items[n]]
        out += [Show('Items', n, items[n], (ITEM, n)) for n in range(176, 223) if items[n]]
        out += [Show('Commands', n, commands[n], (COMMAND + n,)) for n in GESTURES]
        return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom')
    A.add_argument('--list', action='store_true')
    A.add_argument('--check', nargs='?', const='')
    A.add_argument('--show', nargs=2, metavar=('GROUP', 'NUMBER'))
    a = A.parse_args()
    stage = Ff4Stage(Rom(a.rom))
    if a.list:
        for s in stage.shows():
            print('%-22s %3d  %-16s %s' % (s.group, s.number, s.name, bytes(s.how).hex(' ')))
    if a.check is not None:
        stage.report(a.check)
    if a.show:
        stage.print_course(*a.show)


if __name__ == '__main__':
    main()
