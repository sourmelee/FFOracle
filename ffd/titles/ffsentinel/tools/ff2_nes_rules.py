#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): the rules of battle as plain Python, and the owner's program run beside them.

  python3 -B tools/ff2_nes_rules.py ROM.nes --check             # the model against the program, for cases drawn by chance
  python3 -B tools/ff2_nes_rules.py ROM.nes --check --cases 5000 --seed 3
  python3 -B tools/ff2_nes_rules.py ROM.nes --member 83 49 --strength 10      # a member's numbers with things 83 (hex 53) and 49 in the hands

`Model` is what docs/games/ff2-nes.md says, written so that it can be run. `Oracle` lays the program into
tools/mos6502.py and calls the same routines (00:98A2 a member's numbers, 0C:AF85 an attack, 0C:B3C6 a spell,
05:A55C what a member learns)
with the same numbers in the table that the program draws from (7A48). `--check` compares every byte of the
fighters' records afterwards. Reads the owner's file and writes nothing.
"""
import argparse, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes, mos6502

RECORD = 0x30                                                  # a fighter in battle; twelve of them from 7D7A
FIGHTERS, MEMBERS, SKILLS, DRAWN = 0x7D7A, 0x6100, 0x6200, 0x7A48


def word(r, at): return r[at] | r[at + 1] << 8


def put(r, at, v): r[at] = v & 0xFF; r[at + 1] = v >> 8 & 0xFF


class Model:
    """The rules. ``numbers`` are the 256 bytes the program draws from, taken in order."""

    def __init__(self, rom, numbers=bytes(256)): self.rom = rom; self.numbers = numbers; self.taken = 0

    # ---- a number drawn by chance (0F:FD11)
    def draw(self, low, high):
        if low == 0xFF: return 0xFF
        if high == 0 or high == low: return high
        n = self.numbers[self.taken & 0xFF]; self.taken += 1; p = (high - low & 0xFF) * (n * 256 + 128)
        return low + (p >> 16) + (p >> 15 & 1) & 0xFF

    def tries(self, count, chance, by):
        """How often a chance in 100 holds in ``count`` tries (0C:BC2C). A toad or a small one succeeds with nothing; a count of 0 is 256 tries."""
        if by[8] & 0x20 or by[9] & 0x20: return 0
        return sum(self.draw(0, 100) < chance for _ in range(count & 0xFF or 256)) & 0xFF

    def blows(self, attack, defence, count, by, to):
        """``count`` blows (0C:BC88): each from attack to twice the attack less the defence; one in twenty adds the attack once more."""
        if by[8] & 8: attack >>= 1
        if to[8] & 8: defence >>= 1
        total = 0
        for _ in range(count & 0xFF or 256):
            total = total + max(self.draw(0, attack & 0xFF) + attack - defence, 0) & 0xFFFF
            if self.draw(0, 100) < 5: total = total + attack & 0xFFFF
        return total

    # ---- a member's numbers (00:98A2)
    def member(self, m, s):
        """``m`` the member's 64 bytes, ``s`` the 64 of what was learnt; changes ``m`` as the program does and gives the 48 bytes for battle
        (only the places this routine writes)."""
        rom = self.rom; b = bytearray(RECORD)
        for i in range(0x26, 0x29): m[i] = 0
        armour = [list(rom.row('armour', m[0x19 + i] - 0x6F if m[0x19 + i] else 0).values()) for i in range(3)]
        for i in range(5): m[0x20 + i] = m[0x10 + i]
        for a in armour:
            if a[4] < 0x80: m[0x20 + a[4]] = m[0x10 + a[4]] + 10 & 0xFF
        strength, agility, stamina, magic = m[0x20], m[0x21], m[0x22], m[0x25]
        for h in (0x1C, 0x1D):
            if not m[h]: m[h] = 0x30                           # an empty hand is the bare hand
        rows = [m[0x1C] - 0x30, m[0x1D] - 0x30]
        if m[0] & 0x80: rows.reverse()                         # the other hand leads
        if not rows[0]: rows.reverse()
        first, other = (list(rom.row('weapons', r).values()) for r in rows); two = rows[1] != 0
        b[0x2E], b[0x2F] = first[0], other[0]; level = [s[2 * first[0]] + 1 & 0xFF, s[2 * other[0]] + 1 & 0xFF]
        m[0x16] = b[0x18] = level[0]
        if two: m[0x26] = b[0x1E] = level[1]
        m[0x17] = b[0x19] = min(strength + first[1] & 0xFF, 99)
        if two: m[0x27] = b[0x1F] = min((strength >> 1) + other[1] & 0xFF, 99)
        if not rows[0] and not rows[1]: m[0x18] = b[0x1A] = (strength >> 1) + (s[0] << 3 & 0xFF) & 0xFF
        elif not two: m[0x18] = b[0x1A] = (strength >> 1) + first[2] & 0xFF
        else: m[0x18] = b[0x1A] = (strength >> 2) + first[2] & 0xFF; m[0x28] = b[0x20] = (strength >> 3) + other[2] & 0xFF
        b[0x1B:0x1E] = bytes(first[5:8])
        if two: b[0x21:0x24] = bytes(other[5:8])

        def three(i):                                          # three bytes added the way the program does: the first carry goes into the second sum
            t = armour[0][i] + armour[1][i]; t = (t & 0xFF) + armour[2][i] + (t >> 8); return t & 0x1FF
        m[0x29] = b[2] = three(0) & 0xFF; m[0x2A] = b[0] = s[0x30] + 1 & 0xFF
        evade = first[3] * (level[0] + 1 & 0xFF) + (other[3] * (level[1] + 1 & 0xFF) if two else 0) + agility & 0xFFFF
        evade = evade - three(1); evade = 0 if evade < 0 else evade & 0xFF     # only the low byte is kept
        m[0x2B] = b[1] = min(evade, 99); m[0x2C] = b[3] = s[0x32] + 1 & 0xFF
        resist = (stamina + magic & 0xFF) >> 1; resist += three(5); m[0x2D] = b[4] = 99 if resist > 255 else min(resist, 99)
        off = armour[0][3] | armour[1][3] | armour[2][3]
        if 0 < rows[0] < 10: off |= first[5]
        if 0 < rows[1] < 10: off |= other[5]
        m[0x2E] = b[5] = off; penalty = three(2) + first[4] + other[4]; m[0x2F] = b[0x24] = min(penalty, 255)
        b[0x12], b[0x13] = m[0x23], m[0x24]; return b

    # ---- an attack (0C:AF85)
    def attack(self, by, to):
        """Changes both records; gives the number shown, or None for nothing done (the target dead or stone)."""
        if to[8] & 0xC0: return None
        count = by[0x18] + by[7] - 20; count = 1 if count < 0 else count
        hits = self.tries(count, by[0x19] >> 1 if by[8] & 2 else by[0x19], by) - self.tries(to[0], to[1] >> 1 if to[8] & 2 else to[1], by)
        if hits <= 0: return 0
        if (by[0x12] != 0) == (by[0x2B] < 0x80) or to[9] & 0x48: hits = by[0x18]      # one's own side, the sleeping and the paralysed evade nothing
        attack = by[0x1A] + (20 if by[0x1C] & to[0x15] or by[0x1B] & to[0x16] else 0)
        shown = self.blows(attack, to[2], hits, by, to)
        if shown & 0x8000: shown = 0
        hp = word(to, 0x0A) - shown
        if hp <= 0: put(to, 0x0A, 0); to[0x2C] = to[8]; to[8] |= 0x80
        else: put(to, 0x0A, hp)
        touch = by[0x1D]
        if touch & 1: self.touch_state(by, to, hits, 8, touch & 0xFE)
        elif touch & 2: self.touch_state(by, to, hits, 9, touch & 0xFD)
        elif touch & 4: shown = self.touch_draw(by, to, hits, 0x0A, shown)
        elif touch & 8: self.touch_draw(by, to, hits, 0x0C, 0)
        elif touch & 0x10: shown = shown + hits * 20 & 0xFFFF
        elif touch & 0x20:
            for _ in range(hits): shown = shown + self.draw(0, 30) + 30 & 0xFFFF
            if not to[0x15] & 0x80:
                put(to, 0x0A, min(word(to, 0x0A) + shown & 0xFFFF, word(to, 0x0E))); shown = 0; to[8] &= 0x7F; to[0x2C] = to[8]
        return shown

    def touch_state(self, by, to, hits, which, states):
        if hits - self.tries(to[3], to[4] >> 1 if to[8] & 2 else to[4], by) <= 0: return
        to[which + 0x24] = to[which]; to[which] |= states
        if which == 8 and to[8] & 0x80: put(to, 0x0A, 0)

    def touch_draw(self, by, to, hits, at, shown):
        """HP (at 0A) or MP (0C) drawn: a sixteenth of the most for each hit; turned round against the undead."""
        giver, taker = (by, to) if to[0x15] & 0x80 else (to, by); amount = hits * (word(giver if giver is by else to, at + 4) >> 4 or 1) & 0xFFFF
        if at == 0x0A and giver is to: shown = shown + amount & 0xFFFF
        if giver is to:                                        # the usual way: the attacker gains first, then the target loses
            put(taker, at, min(word(taker, at) + amount & 0xFFFF, word(taker, at + 4))); put(giver, at, max(word(giver, at) - amount, 0))
        else:
            put(taker, at, min(word(taker, at) + amount & 0xFFFF, word(taker, at + 4))); put(giver, at, max(word(giver, at) - amount, 0))
        if at == 0x0A and not word(giver, 0x0A): giver[8] = 0x80
        return shown

    # ---- a spell (0C:B3C6)
    def spell(self, by, to, member, many=0, kept=(0, 0)):
        """Changes both records. ``member``: one of the party does it (byte 2A is then the spell, 1 to 70; for a monster it is the kind).
        ``many``: more than one target. ``kept``: what lies in 70 and 71, which the program writes back into the record's chance and power.
        Gives the number shown (bit 15: none), or None where the program leaves early and shows what was there before."""
        self.by, self.to = by, to; what = by[0x2A]; level = by[0x25]
        if member:
            what = what - 1 & 0xFF; row = list(self.rom.row('spells', what).values()); kind = row[0]; by[0x26:0x2A] = bytes(row[1:5])
            if what < 0x28:
                n = by[0x12 if what < 0x14 else 0x13]; by[0x26] = max(n - by[0x24], 0) + row[1] & 0xFF; by[0x27] = (n >> 2) + row[2] & 0xFF
        else: kind = what
        self.level = level; none = 0x8000
        if to[8] & 0xC0 and what not in (0x15, 0x17): return None            # nothing for the dead and the stone, but for the two spells that are for them
        kept = list(kept)
        if many: kept = [by[0x26], by[0x27]]; by[0x26] >>= 1; by[0x27] >>= 2
        if what < 0x14:
            if to[6] >= level: return None                     # the wall holds; nothing else is touched, not even the halved chance
            to[6] = 0
        if by[0x28] & to[0x17]: self.heal(0x0A); return None   # taken in: healed, and the routine ends there (the halved chance stays in the record)
        shown = self.kind(kind)
        if not word(by, 0x0A): by[8] = 0x80
        by[0x26], by[0x27] = kept
        if shown >= 0x869F: shown = 0x869F
        if not word(to, 0x0A): to[0x2C] = to[8]; to[8] |= 0x80
        return shown

    def successes(self): by = self.by; return self.tries(self.level, by[0x26] >> 1 if by[8] & 2 else by[0x26], by)

    def blocks(self): to = self.to; return self.tries(to[3], to[4] >> 1 if to[8] & 2 else to[4], self.by)

    def against(self):
        """(S, B): the caster's successes and the target's blocks, with the elements kept off and weak to (0C:BE23)."""
        by, to = self.by, self.to; off = by[0x28] & to[5]; weak = by[0x28] & to[0x16]; s = self.successes()
        if off: s = 0
        if weak: s = self.level
        b = self.blocks()
        if off: b = to[3]
        if weak: b = 0
        return s, b

    def harm(self):
        by, to = self.by, self.to; s, b = self.against(); n = max(s - b, 0); v = self.blows(by[0x27], 0, self.level + n, by, to)
        if by[0x28] & to[0x16]: v = v << 1 & 0xFFFF
        if by[0x28] & to[5]: v >>= 1
        return v

    def lose(self, r, at, v): put(r, at, max(word(r, at) - v, 0))

    def heal(self, at):
        by, to = self.by, self.to; v = self.blows(by[0x27], 0, self.level + self.successes(), by, to); put(to, at, min(word(to, at) + v & 0xFFFF, word(to, at + 4)))

    def kind(self, k):
        by, to = self.by, self.to; none = 0x8000; undead = to[0x15] & 0x80
        if k in (0, 1, 0x21): v = self.harm(); self.lose(to, 0x0A, v); return v
        if k == 2 or k == 0x19:
            if undead: v = self.harm(); self.lose(to, 0x0A, v); return v
            if k == 2: self.heal(0x0A)
            return none
        if k in (3, 4) or (k == 0x10 and undead):
            which = 9 if k == 4 else 8; s, b = self.against()
            if s - b > 0:
                to[which + 0x24] = to[which]; to[which] |= by[0x29]
            if which == 8 and to[8] & 0x80: put(to, 0x0A, 0)
            return none
        if k == 5:
            s, b = self.against()
            if s >= b and to[7] >= 20 - (s - b): to[7] = 20 - (s - b) & 0xFF
            return none
        if k == 6:
            s = self.successes()
            if to[7] < 20 + s: to[7] = 20 + s & 0xFF
            return none
        if k == 7:
            s, b = self.against()
            if s >= b:
                v = to[0x14] + ((s - b) * by[0x27] & 0xFF); to[0x14] = 0xFF if v > 0xFF else v
            return none
        if k in (8, 9):
            s = self.successes() + by[0x28] & 0xFF; which = k; to[which + 0x24] = to[which]; top = min(s + (2 if k == 9 else 0), 7)
            to[which] &= ~((1 << top + 1) - 1) & 0xFF; return none
        if k in (0x0B, 0x0C):
            s = min(self.successes(), 7); at = 0x1C if k == 0x0C else 5
            if s: to[at] |= (1 << s) - 1
            return none
        if k == 0x0A:
            v = to[2] + (to[0x27] * self.successes() & 0xFF); to[2] = 0xFF if v > 0xFF else v; return none
        if k == 0x0D: self.against(); return none             # the bits are worked out and never written back (0C:B813 to 0C:B81B)
        if k in (0x0E, 0x0F):
            at = 3 if k == 0x0F else 0; v = to[at] + self.successes(); to[at] = 0xFF if v > 0xFF else v; return none
        if k == 0x10:
            if not to[8] & 0x80: return none
            s = self.successes()
            if not s: return none
            to[0x2C] = to[8]; to[8] &= 0x7F; d = 16 - s & 0xFFFF or 1; to[0x0A] = word(to, 0x0E) // d & 0xFF; return none
        if k == 0x11:
            s, b = self.against(); to[0x0C] = to[0x0C] // (max(s - b, 0) + 1); return none
        if k == 0x12:
            s, b = self.against()
            if s - b > 0:
                for at in (0x0A, 0x0C):
                    a, t = word(by, at), word(to, at); put(by, at, min(t, word(by, at + 4))); put(to, at, min(a, word(to, at + 4)))
            return none
        if k in (0x13, 0x14):
            at = 0x0A if k == 0x13 else 0x0C; v = self.harm()
            if not undead: self.lose(to, at, v); put(by, at, min(word(by, at) + v & 0xFFFF, word(by, at + 4)))
            else: v = v << 1 & 0xFFFF; put(to, at, min(word(to, at) + v & 0xFFFF, word(to, at + 4))); self.lose(by, at, v)
            put(to, at, min(word(to, at), word(to, at + 4))); return none
        if k in (0x15, 0x20):
            if k == 0x20: to[1] = to[1] - 1 & 0xFF
            v = to[0x1A] + (self.successes() * (by[0x27] | by[0x28] << 8) & 0xFF); to[0x1A] = 0xFF if v > 0xFF else v; return none
        if k == 0x16:
            s = self.successes()
            if to[6] < s: to[6] = s
            return none
        if k == 0x17:
            if self.successes(): to[0x2C] = to[8]; to[8] &= by[0x29]
            return none
        if k == 0x18:
            s = self.successes(); self.blocks(); v = self.blows(by[0x27], 0, self.level + s, by, to)      # the blocks are drawn and not used
            if by[0x29] & to[0x15]: v = v << 1 & 0xFFFF
            self.lose(to, 0x0A, v); return v
        if k in (0x1A, 0x1B): self.heal(0x0A); self.heal(0x0C); return none
        if k == 0x1C:
            s = self.tries(1, by[0x26] >> 1 if by[8] & 2 else by[0x26], by) + 1; v = self.blows(by[0x27], 0, max(s - self.blocks(), 0) + 1, by, to)
            self.lose(to, 0x0A, v); return v
        if k == 0x1D:
            if word(by, 0x0A) >= word(by, 0x0E): return none
            v = self.blows(by[0x27], to[2], self.level, by, to); self.lose(to, 0x0A, v); return v
        if k == 0x1E: self.heal(0x0C); return none
        if k == 0x1F: to[0x12 + by[0x29]] = by[0x28]; return none
        raise ValueError('kind %02X has no routine' % k)


    # ---- what a member learns from a battle (05:A55C to 05:A706)
    def learn(self, m, s, b, c, rank):
        """``m`` the member's 64 bytes, ``s`` the 64 of what was learnt, ``b`` the 48 of battle (for the kinds in the hands), ``c`` what was counted:
        attacks, casts (sixteen), aimed (attacks aimed at the member), spelled (spells aimed), lost (HP), spent (MP), black, white.
        Changes ``m`` and ``s``; gives the messages in order."""
        said = []; G = self.rom.b[0x16C35:0x16C45]

        def rise(at, points_at):                               # points past 99: a level more, kept at 15 at most
            s[at] = min(s[at] + 1, 15); s[points_at] = 0

        def skill(kind, total):
            t = total - s[2 * kind]; t = (t & 0xFF) - 10 - (t < 0)
            if t < 0: return
            p = (t & 0xFF) + s[2 * kind + 1] & 0xFF
            if p < 100: s[2 * kind + 1] = p
            else: rise(2 * kind, 2 * kind + 1); said.append(kind + 0x6C)
        if c['attacks']:
            t = c['attacks'] + G[0]; total = (t & 0xFF) + rank + (t >> 8) & 0xFF
            if not b[0x2E] | b[0x2F]: skill(0, total)
            else:
                for kind in (b[0x2E], b[0x2F]):
                    if kind: skill(kind, total)
        base = rank + G[1] & 0xFF
        for i in range(16):
            if not c['casts'][i]: continue
            d = (c['casts'][i] + base & 0xFF) - (s[0x10 + 2 * i] + 10 & 0xFF)
            if d < 0: continue
            p = d + s[0x11 + 2 * i] & 0xFF
            if p < 100: s[0x11 + 2 * i] = p
            else: rise(0x10 + 2 * i, 0x11 + 2 * i); said.append(m[0x30 + i] - 0xC0 & 0xFF)
        for times, bonus, at in ((c['aimed'], G[2], 0x30), (c['spelled'], G[3], 0x32)):
            if not times: continue
            t = times + rank; t = (t & 0xFF) + bonus + (t >> 8); carry = t >> 8; t = (t & 0xFF) - s[at] - (1 - carry); carry = t >= 0; t = (t & 0xFF) - 10 - (1 - carry)
            if t < 0: continue
            p = (t & 0xFF) + s[at + 1] + 1 & 0xFF
            if p < 100: s[at + 1] = p
            else: rise(at, at + 1)

        def more(at, top, by, lost):                           # the most HP or MP
            q = word(m, at) // lost
            if self.draw(0, top) >= q: put(m, at, word(m, at) + m[by]); said.append(0x5D if at == 0x0A else 0x5E)
            return q & 0xFF
        q_hp = more(0x0A, G[4], 0x22, c['lost']) if c['lost'] else 0; q_mp = more(0x0E, G[5], 0x25, c['spent']) if c['spent'] else 0

        def up(at): m[at] = min(m[at] + 1 & 0xFF, 99); m[at + 0x10] = min(m[at + 0x10] + 1 & 0xFF, 99)
        for times, top, fall, at, down in ((c['attacks'], G[6], G[12], 0x10, 0x13), (c['black'], G[7], G[13], 0x13, 0x12), (c['white'], G[8], G[14], 0x14, 0x10)):
            r = self.draw(0, top)
            if not times or times < r: continue
            up(at); said.append({0x10: 0x5F, 0x13: 0x60, 0x14: 0x61}[at])
            if self.draw(0, fall) or m[down] == 1: continue
            m[down] = m[down] - 1 & 0xFF; m[down + 0x10] = m[down + 0x10] - 1 & 0xFF; said.append({0x10: 0x5F, 0x12: 0x63, 0x13: 0x60}[down] | 0x80)
        for top, v, at in ((G[9], m[0x2B] >> 2, 0x11), (G[10], q_hp, 0x12), (G[11], q_mp, 0x15)):
            if not v: continue
            r = self.draw(0, top)
            if (v >= r) == (at == 0x11): up(at); said.append({0x11: 0x62, 0x12: 0x63, 0x15: 0x64}[at])
        return said


class Oracle:
    """The program itself on the bench."""

    def __init__(self, rom):
        self.rom = rom; self.b = mos6502.Bench(); self.b.lay(0xC000, rom.b[0x3C000:0x40000]); self.b.hooks[0xFE1A] = lambda bench: self.bank(bench.cpu.a & 0x0F)

    def bank(self, n): self.b.lay(0x8000, self.rom.b[n * 0x4000:(n + 1) * 0x4000])

    def clear(self):
        self.b.lay(0, bytes(0x800)); self.b.lay(0x6000, bytes(0x2000))

    def member(self, m, s):
        self.clear(); self.bank(0); self.b.lay(MEMBERS, m); self.b.lay(SKILLS, s); self.b.call(0x98A2, a=0)
        return bytearray(self.b.mem[MEMBERS:MEMBERS + 0x40]), bytearray(self.b.mem[FIGHTERS:FIGHTERS + RECORD])

    def fight(self, at, by, to, numbers, who=0, many=0, kept=(0, 0)):
        """Run 0C:AF85 (attack) or 0C:B3C6 (spell) with the attacker as fighter ``who`` and the target as fighter 11 or 0."""
        self.clear(); self.bank(0x0C); mem = self.b.mem; t = 0 if who >= 4 and not by[0x2B] & 0x80 else 11
        if t == who: t = 10 if who == 11 else 1
        a, c = FIGHTERS + RECORD * who, FIGHTERS + RECORD * t; self.b.lay(a, by); self.b.lay(c, to); self.b.lay(DRAWN, numbers)
        mem[0x9F], mem[0xA0], mem[0xA1], mem[0xA2] = a & 0xFF, a >> 8, c & 0xFF, c >> 8; mem[0xA6] = many; mem[0x70], mem[0x71] = kept; mem[0x28] = 0x80
        mem[0x7CBB] = 0; mem[0x7D5E] = who
        if who >= 4: mem[0x7CD3 + who - 4] = 0
        self.b.call(at)
        return bytearray(mem[a:a + RECORD]), bytearray(mem[c:c + RECORD]), mem[0x9A] | mem[0x9B] << 8, mem[0x42]



    def learn(self, m, s, b, c, rank, numbers, who=0):
        self.clear(); self.bank(5); mem = self.b.mem; at = (MEMBERS + 0x40 * who, SKILLS + 0x40 * who, FIGHTERS + RECORD * who)
        self.b.lay(at[0], m); self.b.lay(at[1], s); self.b.lay(at[2], b); self.b.lay(DRAWN, numbers)
        for zp, v in zip((0x7A, 0x7E, 0x80), at): mem[zp], mem[zp + 1] = v & 0xFF, v >> 8
        mem[0x9E] = who; mem[0x22] = rank; mem[0x7CF3 + who] = c['attacks']; mem[0x7D37 + who] = c['aimed']; mem[0x7D3B + who] = c['spelled']; mem[0x7D3F + who] = c['black']; mem[0x7D43 + who] = c['white']
        self.b.lay(0x7CF7 + 16 * who, bytes(c['casts'])); put(mem, 0x7D6A + 2 * who, c['lost']); put(mem, 0x7D72 + 2 * who, c['spent'])
        self.b.hooks[0xA706] = lambda bench: None; self.b.call(0xA55C); del self.b.hooks[0xA706]
        return bytearray(mem[at[0]:at[0] + 0x40]), bytearray(mem[at[1]:at[1] + 0x40]), list(mem[0x7FBA:0x7FBA + mem[0xAD]])


def fighter(rnd, monster):
    """A fighter's 48 bytes with numbers drawn the way they occur, and the edges (0, the most) among them."""
    r = bytearray(RECORD); pick = lambda *v: rnd.choice(v)
    r[0] = pick(0, 1, 2, 3, 8); r[1] = pick(0, 20, 50, 80, 99); r[2] = pick(0, 0, 4, 25, 100, 210); r[3] = pick(0, 1, 2, 4, 16); r[4] = pick(0, 40, 50, 70, 99)
    r[5] = pick(0, 0, 0x02, 0x80, 0x44, 0xFF); r[6] = pick(0, 0, 0, 3, 9); r[7] = pick(20, 20, 20, 17, 19, 23, 12); r[8] = pick(0, 0, 0, 0, 2, 8, 0x20, 0x40, 0x80, 0x0A)
    r[9] = pick(0, 0, 0, 0, 2, 8, 0x20, 0x40, 0x80); most = pick(6, 30, 300, 1290, 9999); put(r, 0x0E, most); put(r, 0x0A, rnd.randint(0, most) if rnd.random() < 0.9 else most)
    more = pick(0, 20, 140, 540); put(r, 0x10, more); put(r, 0x0C, rnd.randint(0, more))
    if not monster: r[0x12] = rnd.randint(1, 99); r[0x13] = rnd.randint(1, 99); r[0x24] = pick(0, 0, 5, 50, 120, 255)
    r[0x14] = pick(0, 60, 120, 180, 250); r[0x15] = pick(0, 0, 1, 4, 0x80, 0x95) if monster else 0; r[0x16] = pick(0, 0, 0x02, 0x80, 0x0A); r[0x17] = pick(0, 0, 0, 0x10, 0x80, 0xFF)
    r[0x18] = pick(1, 1, 2, 4, 8, 16); r[0x19] = pick(0, 50, 70, 99, 100); r[0x1A] = pick(0, 4, 13, 60, 180, 250); r[0x1B] = pick(0, 0, 0x02, 0x80); r[0x1C] = pick(0, 0, 1, 0x80, 0xF8)
    r[0x1D] = pick(0, 0, 0, 0x81, 0x41, 0x09, 0x05, 0x03, 0x82, 0x0A, 0x06, 0xFE, 0x04, 0x08, 0x10, 0x20, 0x40); r[0x27] = rnd.randint(0, 255); return r


def checks(rom, cases=1500, seed=1):
    rnd = random.Random(seed); oracle = Oracle(rom); out = []; say = lambda *a: out.append(a)
    # a member's numbers
    good = 0; first = None
    for _ in range(cases):
        m = bytearray(0x40); s = bytearray(0x40); m[0] = rnd.choice((0, 0, 0x80))
        for k in range(6): m[0x10 + k] = rnd.choice((1, 10, 50, 99, rnd.randint(1, 99)))
        m[0x25] = m[0x15]; m[0x19] = rnd.choice([0] + list(range(0x70, 0x7A))); m[0x1A] = rnd.choice([0] + list(range(0x7A, 0x8E))); m[0x1B] = rnd.choice([0] + list(range(0x8E, 0x98)))
        m[0x1C] = rnd.choice([0, 0] + list(range(0x31, 0x70))); m[0x1D] = rnd.choice([0, 0, 0] + list(range(0x31, 0x70)))
        for k in range(0, 0x34, 2): s[k] = rnd.randint(0, 15)
        want_m, want_b = oracle.member(m, s); got_m = bytearray(m); got_b = Model(rom).member(got_m, s); same = got_m == want_m and got_b == want_b; good += same
        if not same and first is None: first = (bytes(m).hex(), [(i, got_m[i], want_m[i]) for i in range(0x40) if got_m[i] != want_m[i]], [(i, got_b[i], want_b[i]) for i in range(RECORD) if got_b[i] != want_b[i]])
    say('members whose numbers the model works out as the program does (00:98A2)', good, cases, first)
    # an attack
    good = 0; first = None
    for _ in range(cases):
        numbers = bytes(rnd.randrange(256) for _ in range(256)); who = rnd.choice((0, 3, 4, 11)); by = fighter(rnd, who >= 4); own = rnd.random() < 0.15
        to = fighter(rnd, (who >= 4) == own); by[0x2B] = (0x80 if (who < 4) != own else 0) | rnd.randrange(4)
        want = oracle.fight(0xAF85, by, to, numbers, who); model = Model(rom, numbers); a, t = bytearray(by), bytearray(to); shown = model.attack(a, t)
        same = a == want[0] and t == want[1] and (shown is None or shown == want[2]) and model.taken & 0xFF == want[3]; good += same
        if not same and first is None: first = (by.hex(), to.hex(), [(i, a[i], want[0][i]) for i in range(RECORD) if a[i] != want[0][i]], [(i, t[i], want[1][i]) for i in range(RECORD) if t[i] != want[1][i]], shown, want[2], model.taken, want[3])
    say('attacks that end for the model as for the program: both records, the number shown and how many numbers were drawn (0C:AF85)', good, cases, first)
    # spells: by a member (all seventy), by a monster (every kind)
    for member in (True, False):
        good = 0; first = None; done = set(); changed = set(); kind_of = lambda r: rom.row('spells', r[0x2A] - 1)['kind'] if member else r[0x2A]
        for n in range(cases):
            numbers = bytes(rnd.randrange(256) for _ in range(256)); who = rnd.choice((0, 3)) if member else rnd.choice((4, 11)); by = fighter(rnd, not member); own = rnd.random() < 0.4
            to = fighter(rnd, member != own); by[0x2B] = (0x80 if member != own else 0) | rnd.randrange(4); by[0x25] = rnd.choice((1, 1, 3, 8, 16, rnd.randint(1, 16)))
            if member: by[0x2A] = n % 70 + 1; done.add(by[0x2A])
            else:
                row = rom.row('spells', rnd.randrange(70)); by[0x2A] = row['kind']; by[0x26] = rnd.choice((30, 60, 100, row['chance'])); by[0x27] = row['power']; by[0x28] = row['elements']; by[0x29] = row['states']; done.add(by[0x2A])
            if by[0x2A] - member in (0x15, 0x17) and rnd.random() < 0.6: to[8] = rnd.choice((0x80, 0x40, 0xC2)); put(to, 0x0A, 0)      # the two that are for the dead and the stone
            if by[0x2A] == 0x1D and not member or member and rom.row('spells', by[0x2A] - 1)['kind'] == 0x1D: put(by, 0x0A, rnd.choice((word(by, 0x0A), max(word(by, 0x0E) - 1, 0))))
            many = rnd.choice((0, 0, 0, 3)); kept = (rnd.randrange(256), rnd.randrange(256))
            want = oracle.fight(0xB3C6, by, to, numbers, who, many, kept); model = Model(rom, numbers); a, t = bytearray(by), bytearray(to); shown = model.spell(a, t, member, many, kept)
            same = a == want[0] and t == want[1] and (shown is None or shown == want[2]) and model.taken & 0xFF == want[3]; good += same; changed.add(kind_of(by)) if t != to or a[:0x26] != by[:0x26] else None
            if not same and first is None: first = (by.hex(), to.hex(), many, kept, [(i, a[i], want[0][i]) for i in range(RECORD) if a[i] != want[0][i]], [(i, t[i], want[1][i]) for i in range(RECORD) if t[i] != want[1][i]], shown, want[2], model.taken, want[3])
        say('spells %s that end for the model as for the program (0C:B3C6); %d %s tried, %d kinds changed a record' % ('by a member' if member else 'by a monster', len(done), 'spells' if member else 'kinds', len(changed)), good, cases, first)
        if first is None and len(changed) < 32: out[-1] = out[-1][:3] + ('kinds that changed nothing: %s' % sorted(set(range(34)) - {26} - changed),)
    # what a member learns
    good = 0; first = None
    for _ in range(cases):
        numbers = bytes(rnd.randrange(256) for _ in range(256)); m = bytearray(0x40); s = bytearray(0x40); b = bytearray(RECORD); who = rnd.randrange(4); rank = rnd.randint(1, 7)
        for k in range(6): m[0x10 + k] = rnd.choice((1, 2, 50, 98, 99, rnd.randint(1, 99))); m[0x20 + k] = min(m[0x10 + k] + rnd.choice((0, 0, 10)), 109)
        put(m, 0x0A, rnd.choice((30, 300, 5000, 9999))); put(m, 0x0E, rnd.choice((5, 50, 500))); m[0x2B] = rnd.choice((0, 3, 12, 50, 99)); m[0x30:0x40] = bytes(rnd.randrange(0xC0, 0xE8) for _ in range(16))
        for k in range(0, 0x34, 2): s[k] = rnd.choice((0, 0, 3, 14, 15)); s[k + 1] = rnd.choice((0, 50, 95, 99))
        b[0x2E] = rnd.randrange(8); b[0x2F] = rnd.choice((0, 0, rnd.randrange(8))); few = lambda: rnd.choice((0, 0, 1, 3, 12, 60))
        c = {'attacks': few(), 'casts': [rnd.choice((0, 0, 0, 1, 5, 40)) for _ in range(16)], 'aimed': few(), 'spelled': few(), 'black': few(), 'white': few(),
             'lost': rnd.choice((0, 1, 10, 150, 3000)), 'spent': rnd.choice((0, 1, 8, 60))}
        want = oracle.learn(m, s, b, c, rank, numbers, who); model = Model(rom, numbers); gm, gs = bytearray(m), bytearray(s); said = model.learn(gm, gs, b, c, rank); same = (gm, gs, said) == want; good += same
        if not same and first is None: first = (c, rank, [(i, gm[i], want[0][i]) for i in range(0x40) if gm[i] != want[0][i]], [(i, gs[i], want[1][i]) for i in range(0x40) if gs[i] != want[1][i]], said, want[2])
    say('members who learn from a battle for the model what they learn in the program: both records and the messages in order (05:A55C to 05:A706)', good, cases, first)
    return out


def findings(rom, seed=1):
    """What the pages say the program does that one would not expect, each shown by running the program."""
    rnd = random.Random(seed); oracle = Oracle(rom); out = []; say = lambda *a: out.append(a + (None,)); numbers = lambda: bytes(rnd.randrange(256) for _ in range(256))
    caster = lambda: (lambda r: (r.__setitem__(8, 0), r.__setitem__(9, 0), r.__setitem__(0x24, 0), r.__setitem__(0x25, 16), r.__setitem__(0x13, 99), r.__setitem__(0x12, 99), put(r, 0x0A, 50), put(r, 0x0E, 100), r)[-1])(fighter(rnd, False))
    alive = lambda monster: (lambda r: (r.__setitem__(8, 0), r.__setitem__(9, 0), r.__setitem__(6, 0), r.__setitem__(0x17, 0), put(r, 0x0E, 9999), put(r, 0x0A, 5000), r)[-1])(fighter(rnd, monster))
    # Dispel: the elements a target keeps off stay as they were
    n = 0
    for _ in range(60):
        by = caster(); by[0x2A] = 30; by[0x2B] = 0x80; to = alive(True); to[5] = 0xFF; to[3] = 1; to[4] = 0; n += oracle.fight(0xB3C6, by, to, numbers(), 0)[1][5] == 0xFF
    say('casts of Dispel at level 16 on a target that keeps every element off and whose magic defence never holds, after which it still keeps every one off', n, 60)
    # the tail of the phoenix and the gold needle: nothing for the dead and the stone in battle
    n = 0
    for spell, state in ((48, 0x80), (47, 0x40)):
        for _ in range(30):
            by = caster(); by[0x2A] = spell; by[0x2B] = 1; to = alive(False); to[8] = state; put(to, 0x0A, 0 if state == 0x80 else 100); want = oracle.fight(0xB3C6, by, to, numbers(), 0); n += want[1] == to
    say('uses in battle of the thing that brings back the dead on a dead member, and of the one against stone on a stone member, that change nothing', n, 60)
    n = 0
    for _ in range(30):
        by = caster(); by[0x2A] = 22; by[0x2B] = 1; to = alive(False); to[8] = 0x80; put(to, 0x0A, 0); n += not oracle.fight(0xB3C6, by, to, numbers(), 0)[1][8] & 0x80
    say('casts of the spell that brings back the dead (level 16, spirit 99) that do bring a dead member back', n, 30)
    # Ultima: the level changes nothing
    n = 0
    for _ in range(40):
        seen = []; draws = numbers(); to = alive(True); to[3] = 1; to[4] = 0; to[5] = 0; to[0x16] = 0; base = caster(); base[0x2A] = 40; base[0x2B] = 0x80
        for level in (1, 16): by = bytearray(base); by[0x25] = level; seen.append(oracle.fight(0xB3C6, by, bytearray(to), draws, 0)[2])
        n += seen[0] == seen[1] and 0 < seen[0] <= 3 * 3 * (100 + 99 // 4)
    say('casts of Ultima (spirit 99) that harm as much at level 1 as at level 16: at most three blows of 124 to 248, a critical one 124 more', n, 40)
    # a blow that should add 20 a hit: the number shown grows, the HP taken do not
    n = 0
    for _ in range(40):
        draws = numbers(); to = alive(True); to[0] = 0; to[1] = 0; to[2] = 0; to[0x15] = 0; to[0x16] = 0; by = alive(False); by[7] = 20; by[0x18] = 4; by[0x19] = 99; by[0x1A] = 20; by[0x1B] = by[0x1C] = 0; by[0x2B] = 0x80; by[0x12] = 10
        plain = bytearray(by); plain[0x1D] = 0; more = bytearray(by); more[0x1D] = 0x10; a = oracle.fight(0xAF85, plain, bytearray(to), draws, 0); c = oracle.fight(0xAF85, more, bytearray(to), draws, 0)
        n += word(a[1], 0x0A) == word(c[1], 0x0A) and (c[2] > a[2] or a[2] == 0)
    say('attacks with a blow that adds 20 a hit (the Ripper) that take the same HP as without it while the number shown is higher', n, 40)
    # no tries at all are 256 tries
    n = 0
    for _ in range(40):
        to = alive(True); to[0] = 1; to[1] = 0; to[2] = 0; to[0x15] = 0; to[0x16] = 0; by = alive(False); by[7] = 19; by[0x18] = 1; by[0x19] = 50; by[0x1A] = 1; by[0x1B] = by[0x1C] = by[0x1D] = 0; by[0x2B] = 0x80; by[0x12] = 10
        slowed = oracle.fight(0xAF85, bytearray(by), bytearray(to), numbers(), 0)[2]; by[7] = 20; n += slowed > 80 and oracle.fight(0xAF85, by, to, numbers(), 0)[2] <= 3
    say('attacks of one hit, accuracy 50 and attack 1 that harm by 3 at most, and by more than 80 when the attacker has been slowed by one step (no tries left: the loop runs 256 times)', n, 40)
    # a skill kept high leaps after a short battle with weak monsters
    def sword(level, attacks):
        m = bytearray(0x40); s = bytearray(0x40); b = bytearray(RECORD); b[0x2E] = 5; s[10] = level; m[0x10:0x16] = m[0x20:0x26] = bytes([50] * 6)
        c = {'attacks': attacks, 'casts': [0] * 16, 'aimed': 0, 'spelled': 0, 'black': 0, 'white': 0, 'lost': 0, 'spent': 0}; return oracle.learn(m, s, b, c, 1, bytes([255]) * 256)[1][10]
    say('skill with the sword kept at 14: 15 after a battle of rank 1 with one attack, still 14 after one with three; kept at 5 it stays 5 after one', int((sword(14, 1), sword(14, 3), sword(5, 1)) == (15, 14, 5)), 1)
    # a shield beside the sword quarters the strength
    m = bytearray(0x40); m[0x10:0x16] = bytes((40, 10, 10, 10, 10, 10)); m[0x1C] = 0x53; alone = oracle.member(bytearray(m), bytearray(0x40))[1][0x1A]; m[0x1D] = 0x31; beside = oracle.member(bytearray(m), bytearray(0x40))[1][0x1A]
    say('attack with the Broad Sword and strength 40: 28 alone, 18 with a shield in the other hand', int((alone, beside) == (28, 18)), 1)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--cases', type=int, default=1500); a.add_argument('--seed', type=int, default=1)
    a.add_argument('--member', nargs=2, type=int, metavar=('RIGHT', 'LEFT'), help='the things in the two hands (0 none)'); a.add_argument('--strength', type=int, default=10); a.add_argument('--agility', type=int, default=10)
    a = a.parse_args(); rom = ff2_nes.Rom(a.rom)
    if not rom.known: sys.exit('not the Japanese cartridge')
    if a.member:
        m = bytearray(0x40); m[0x10:0x16] = bytes((a.strength, a.agility, 10, 10, 10, 10)); m[0x25] = 10; m[0x1C], m[0x1D] = a.member; b = Model(rom).member(m, bytearray(0x40)); want = Oracle(rom).member(bytearray(m[:0x1C]) + bytes(a.member) + bytearray(0x22), bytearray(0x40))
        print('right hand: %d hits, accuracy %d, attack %d; left hand: %d hits, accuracy %d, attack %d' % (b[0x18], b[0x19], b[0x1A], b[0x1E], b[0x1F], b[0x20]))
        print('evasions %d at %d in 100, defence %d, magic defence %d at %d in 100, magic penalty %d' % (b[0], b[1], b[2], b[3], b[4], b[0x24]))
    if a.check:
        bad = 0
        for what, good, of, first in checks(rom, a.cases, a.seed) + findings(rom, a.seed):
            print('%s  %d of %d  %s' % ('ok  ' if good == of else 'open', good, of, what)); bad += good != of
            if first: print('      %s' % (first if isinstance(first, str) else 'first difference: %r' % (first,)))
        return int(bool(bad))
    return 0


if __name__ == '__main__': sys.exit(main())
