#!/usr/bin/env python3
"""Play the battle shows of FF5 (SNES, Japan and RPGe) on the bench: the cartridge's own program does all of it.

  python3 -B tools/ff5_snes_stage.py ROM --list                 # everything that can be shown
  python3 -B tools/ff5_snes_stage.py ROM --check [GROUP]        # play all of it without pictures: frames of each
  python3 -B tools/ff5_snes_stage.py ROM --show Black 36        # commands of the script as they run, frame by frame

C2/0000 is the battle; it asks C1/0000 for pictures (A = 3 next frame, 10 play the queue at 7E/384C). The stage lets the
battle begin, stops it at the first call with 3 and then calls C1/0000 itself with 10 and a queue of one command of five
bytes: 0, FC, kind, number, second number (C1/8B69, table C1/8B7D). Kinds: 0 magic with the chant before it, 1 gesture
(4 = blow with the weapon in the hand), 2 an action without a name, 7 magic at once, 9 item. Seven bytes at 7E/3BCC say who
and whom: flags (80 a monster acts, 40 at the monsters), number of the fighter, whom (bit 7 = the first), who is hit.
Evidence: docs/games/ff5-snes-media.md.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snes_bench as B
from ff5_rom import Rom
from snes_stage import MONSTER, Show, Stage, silence

QUEUE, WHO, SEEN, HAND = 0x384C, 0x3BCC, 0x3EF2, 0x37AC   # 3EF2: the monsters to be seen; 37AC: what the first member holds
MAGIC, GESTURE, ACTION, ITEM = 0, 1, 2, 9
BLOW = 4
GROUPS = (('Spellblade', 0, 18), ('White Magic', 18, 36), ('Black Magic', 36, 54), ('Time Magic', 54, 72), ('Summons', 95, 113), ('Songs', 87, 95), ('Skills', 113, 130),
          ('Blue Magic', 130, 160), ('Attacks of monsters', 160, 255))
#: a summon's action by the spell that calls it (C2/60A3): Chocobo, Odin and Phoenix have two
CALLED = {**{95 + k: 72 + k for k in range(15)}, 110: 72, 111: 83, 112: 84}


class Ff5Stage(Stage):
    def __init__(self, reader):
        super().__init__(reader)
        self.reader = 0xC00000 | self.find('29 7F 0A DA AA BF .. .. C1 85 80', 0x10000, 0x20000)      # runs a command of an animation script
        self.frames = 0xC00000 | self.find('B7 70 C9 FF F0 .. B7 70 30', 0x10000, 0x20000) + 6      # reads a step, frames too (C1/C490)
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff5_snes_animation_commands.json'), encoding='utf-8') as f:
            self.language = {int(o['op'], 16): o for o in json.load(f)['ops']}

    def words(self, address):
        at = address & 0x3FFFFF
        c = self.rom[at]
        if c < 0x80:
            return 'frame %d' % c
        o = self.language[c]
        operands = self.rom[at + 1:at + 1 + o['operands']]
        return (o['meaning'] or 'command %02X' % c) + (': ' + operands.hex(' ') if operands else '')

    def sound(self, m):
        if m.ram[0x1D00] == 2:                            # order 2: a sound effect
            self.sounds.append(m.ram[0x1D01])
        return B.ret_far(m)

    def prepare(self, formation=0, ground=0, jobs=(5, 1, 2, 7)):
        """``formation``: monsters; ``ground``: battle background; ``jobs``: of the four members."""
        m, ram, rom = self.m, self.m.ram, self.rom
        silence(m, 0xC40000)
        m.hooks[0xC40004] = self.sound
        for k in range(4):                                # the members as a new game makes them (D1/7000), stronger
            row = bytearray(rom[0x117000 + 80 * k:0x117050 + 80 * k])
            row[0], row[1], row[2] = k, jobs[k], 30
            row[6:14] = b'\xE7\x03' * 4
            ram[0x500 + 80 * k:0x550 + 80 * k] = row
        letters = {v: k for k, v in self.r.letters().items() if isinstance(k, int)}
        hero = bytes(letters.get(c, 0xFF) for c in ('Butz' if self.r.rpge else 'バッツ'))
        ram[0x990:0x9AE] = (hero + b'\xFF' * 6)[:6] + b''.join((rom[0xBEC1 + 8 * k:0xBEC7 + 8 * k].split(b'\0')[0] + b'\xFF' * 6)[:6] for k in range(1, 5))
        ram[0x971:0x973] = b'\x00\x50'                    # windows in blue
        ram[0x4F0:0x4F3] = bytes([formation & 255, formation >> 8, ground])
        m.s = 0x1FF0
        m.begin(0xC20000, db=0, d=0xB00)
        self.until([0xC10000], when=lambda q: q.a & 255 == 3)
        here = lambda q: (q.x, (q.ram[0x70] | q.ram[0x71] << 8 | q.ram[0x72] << 16) + q.y)
        m.watch[self.reader] = lambda q: self.course.append(here(q))
        m.watch[self.frames] = lambda q: rom[here(q)[1] & 0x3FFFFF] < 0x80 and self.course.append(here(q))

    def aim(self, show, monster):
        """Bits of the target byte: 3 at the other side, 6 a whole side, neither nor 5 oneself."""
        kind, n, _b = show.how
        table, row = {MAGIC: ('magic', n), ITEM: ('consumables', n - 0xE0), ACTION: ('other_actions', n)}.get(kind, (None, 0))
        target = self.r.row(table, row)[0] if table else 0x08
        seen = self.m.ram[SEEN] or 0x80
        first = 1 << seen.bit_length() - 1
        if monster != bool(target & 8):
            return 0x40, seen if target & 0x40 else first
        return 0, 0xF0 if target & 0x40 else 0x80

    def begin(self, show, by, whom=None):
        ram = self.m.ram
        kind, a, b = show.how
        monster = by == MONSTER
        side, mask = whom if whom is not None else self.aim(show, monster)
        seen = ram[SEEN] or 0x80
        ram[QUEUE:QUEUE + 25] = bytes([0, 0xFC, kind, a, b]) + b'\xFF' * 20
        if show.group == 'Weapons':
            ram[HAND] = show.number
        ram[WHO:WHO + 14] = bytes([(0x80 if monster else 0) | side, 8 - seen.bit_length() if monster else 0, mask, mask, 0, 0, 0]) + bytes(7)
        self.m.begin(0xC10000, a=10)

    def shows(self):
        r, out = self.r, []
        spells, items = r.names('spells'), r.names('items')
        for group, first, end in GROUPS:
            for n in range(first, end):
                name = spells[n] if n not in CALLED else '%s: %s' % (spells[CALLED[n]], spells[n])
                out.append(Show(group, n, name, (MAGIC, n, 0)))
        out += [Show('Weapons', n, items[n], (GESTURE, BLOW, 0)) for n in range(1, 128) if items[n]]
        out += [Show('Items', n, items[n], (ITEM, n, 0)) for n in range(0xE0, 0x100) if items[n]]
        out += [Show('Animals, Gaia and others', n, '', (ACTION, n, 0)) for n in range(105)]
        return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom')
    A.add_argument('--list', action='store_true')
    A.add_argument('--check', nargs='?', const='')
    A.add_argument('--show', nargs=2, metavar=('GROUP', 'NUMBER'))
    a = A.parse_args()
    stage = Ff5Stage(Rom(a.rom))
    shows = stage.shows()
    if a.list:
        for s in shows:
            print('%-26s %3d  %-16s kind %d, %d %d' % (s.group, s.number, s.name, *s.how))
    if a.check is not None:
        stage.report(a.check)
    if a.show:
        stage.print_course(*a.show)


if __name__ == '__main__':
    main()
