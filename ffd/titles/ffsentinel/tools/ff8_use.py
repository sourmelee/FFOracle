#!/usr/bin/env python3
"""What the menus of Final Fantasy VIII (PlayStation, USA) do: junctioning GFs and spells, what a GF can learn, spells and items outside
battle, exchanging spells.

  python3 -B tools/ff8_use.py DISC --bench [--cases 2000]   # the rules here against the game's own menu programs
  python3 -B tools/ff8_use.py DISC --sounds                 # which sounds the menus ask for

Read in the menu programs (docs/games/ff8-psx-menu.md names them; `root/14` menujnc2, `root/13` menugf, `root/12` menumgc, `root/11` menuitem,
with menumain `root/4` and the main program): the addresses stand beside each rule. A character is the saved record of 152 bytes and a GF that
of 68 (docs/games/ff8-psx-junction.md); `ff8_junction.Kernel` has the tables. Evidence and results: docs/games/ff8-psx-menu-rules.md. Read-only.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_junction as J
import ff8_psx as X

div = J.div
#: the 19 places a spell is junctioned to, by their number behind 5Ch of a saved character: HP to luck, the element and the status of the attack, four each against elements and statuses
PLACES = 19
HIT_ELEMENT, HIT_STATUS, ELEMENTS, STATUSES = 9, 10, range(11, 15), range(15, 19)
#: what a spell must give to be junctioned at a place (801F776C): the byte or word of its record that is not zero
MOST_KNOWN, MOST_HELD, FULL = 22, 32, 100
#: Auto (801E5D60): in which order the places are served, by what the player asked for: attack, magic, defence [the lists at 801EEA84, 801EEA94, 801EEAA4]; 11 and 12 stand for the four places each
AUTO = ((1, 5, 6, 7, 8, 0, 2, 3, 4, 9, 10, 11, 12), (3, 5, 0, 1, 2, 4, 6, 7, 8, 9, 10, 11, 12), (0, 2, 4, 6, 10, 12, 1, 3, 5, 7, 8, 9, 11))
#: a number raised for good, by the bit of the item: (place in the saved record, bytes, its most, the finished value it is measured by) (801EB1FC)
RAISES = ((2, 2, 9999, 'hp'), (10, 1, 255, 'strength'), (11, 1, 255, 'vitality'), (12, 1, 255, 'magic'), (13, 1, 255, 'spirit'), (14, 1, 255, 'speed'), (15, 1, 255, 'luck'))
DEAD, PETRIFIED, SILENCED, ZOMBIE = 1, 4, 0x10, 0x40           # of the statuses kept outside battle (96h)
#: the sounds of the menus [HIGH: the numbers the programs hand to 80030D48 and 80030D78, beside what the player just did]: the first asks by a list (80052A34), the second by the sound's own number
SOUNDS = {'move': ('list', 1), 'ok': ('list', 2), 'back': ('list', 3), 'refused': ('list', 5), 'junctioned': ('sound', 0x11), 'healed': ('sound', 10), 'used': ('sound', 11)}


class Save:
    """The part of a saved game the menus change: eight characters, sixteen GFs."""

    def __init__(self, characters, gfs): self.characters, self.gfs = [bytearray(c) for c in characters], [bytearray(g) for g in gfs]
    def copy(self): return Save(self.characters, self.gfs)
    def state(self): return [bytes(c) for c in self.characters], [bytes(g) for g in self.gfs]


# -- a GF: its level, its most HP, what it knows and what it can learn ------------------------------------------------
def known(gf, ability): return gf[0x14 + (ability >> 3)] >> (ability & 7) & 1
def know(gf, ability, yes=True): at = 0x14 + (ability >> 3); gf[at] = gf[at] | 1 << (ability & 7) if yes else gf[at] & ~(1 << (ability & 7))
def level_of_gf(K, i, gf): return J.gf_level(K, i, struct.unpack_from('<i', gf, 0xC)[0])


def gf_most(K, i, gf):
    """8002363C: the most HP of a GF, with the hundredths its own abilities add (GFHP+10% ...; 53h to 5Bh, byte 6 is 1 for HP, byte 7 how many)."""
    share = 100
    for a in range(0x53, 0x5C):
        if known(gf, a) and K.ability(a)[6] == 1: share = share + K.ability(a)[7] & 0xFF
    hp = (J.gf_hp(K, i, level_of_gf(K, i, gf)) + 0x8000 & 0xFFFF) - 0x8000; return min(9999, div(share * hp, 100))


def learnable(K, i, gf, open_ones=True):
    """800369CC: [(ability, its place among the GF's 21 or None, whether it is known)], in the order of the abilities' numbers. First what it knows; then what a level opens
    (8003678C), then what another ability opens (8003685C): 101 + k says that place k must be known, and the second byte names a place that must not be known yet. An ability that was
    made to be forgotten (bits from 41h on) is not offered, and the list ends at 22 in all."""
    marks = {}; many = 0
    for a in range(0x80):
        if known(gf, a):
            if many >= MOST_KNOWN: break
            marks[a] = (None, True); many += 1
    if open_ones and many < MOST_KNOWN + 1:
        g = K.gf(i); level = level_of_gf(K, i, gf); gone = int.from_bytes(gf[0x41:0x44], 'little')
        def offer(k):
            nonlocal many
            a = g[0x1E + 4 * k]
            if a not in marks and not gone >> k & 1: marks[a] = (k, False); many += 1
        for k in range(21):
            opens = g[0x1C + 4 * k]
            if opens < 0x65:
                if many >= MOST_KNOWN: break
                if opens <= level: offer(k)
        for k in range(21):
            opens, never = g[0x1C + 4 * k], g[0x1D + 4 * k]
            if opens != 0xFF and opens - 0x65 & 0xFF < 21:
                if many >= MOST_KNOWN: break
                if never != 0xFF: never = g[never * 4 + 0x1E]
                is_known = lambda a: a in marks and marks[a][1]
                if is_known(g[(opens - 0x65) * 4 + 0x1E]) and (never == 0xFF or not is_known(never)): offer(k)
    return [(a, *marks[a]) for a in sorted(marks)]


def place_of(K, i, ability): g = K.gf(i); return next((k for k in range(21) if g[0x1E + 4 * k] == ability), None)


# -- what the GFs of a character open ----------------------------------------------------------------------------------
class Opened:
    """801EE494 and 801E6F30: what the GFs with a character open: `bits` of the places as the abilities have them, how many places against elements and statuses, how many abilities may be set."""

    def __init__(self, K, save, who, held=None):
        held = struct.unpack_from('<H', save.characters[who], 0x58)[0] if held is None else held; self.bits, self.elements, self.statuses, self.abilities = 0, 0, 0, 2; self.know = set()
        for i in range(16):
            if not held >> i & 1: continue
            mine = 0
            for a, _k, _yes in learnable(K, i, save.gfs[i], False):
                if a < 0x14: mine |= int.from_bytes(K.ability(a)[5:8], 'little')
            for a in range(0x80):
                if known(save.gfs[i], a): self.know.add(a)
            self.bits |= mine; last = lambda *steps: next((n for bit, n in reversed(steps) if mine & bit), 0)
            self.elements = max(self.elements, last((0x800, 1), (0x2000, 2), (0x4000, 4))); self.statuses = max(self.statuses, last((0x1000, 1), (0x8000, 2), (0x10000, 4)))
            self.abilities = max(self.abilities, last((0x20000, 3), (0x40000, 4)))

    def open(self, place): return bool(self.bits >> place & 1) if place < 11 else place - 11 < self.elements if place < 15 else place - 15 < self.statuses


def fits(K, spell, place):
    """801F776C: whether a spell gives something at a place."""
    m = K.magic(spell); half = lambda at: struct.unpack_from('<H', m, at)[0]
    return bool(m[0x17 + place] if place < 9 else m[0x20] if place == 9 else half(0x26) if place == 10 else m[0x22] if place < 15 else half(0x28))


def held(c, spell): return J.amount(c, spell)


def lift(c, spell):
    """801F78D8: a spell is junctioned nowhere any more."""
    for p in range(PLACES):
        if c[0x5C + p] == spell: c[0x5C + p] = 0


def tidy(c):
    """801F1B4C: places of the stock with none left are empty; a spell the character does not hold is junctioned nowhere."""
    have = set()
    for k in range(32):
        if not c[0x10 + 2 * k] or not c[0x11 + 2 * k]: c[0x10 + 2 * k] = c[0x11 + 2 * k] = 0
        else: have.add(c[0x10 + 2 * k])
    for p in range(20):
        if c[0x5C + p] and c[0x5C + p] not in have: c[0x5C + p] = 0


def cut_hp(K, c): hp = struct.unpack_from('<H', c)[0]; struct.pack_into('<H', c, 0, min(hp, J.work_out(K, bytes(c)).hp_most))


def _keep(c, opened):
    """801E6B88: commands (14h to 26h) and abilities (27h to 52h) that no GF with the character knows are taken out; the abilities close up, and those past the places there are go."""
    for k in range(4):
        a = c[0x50 + k]
        if a and (a not in opened.know or not 0x14 <= a <= 0x26): c[0x50 + k] = 0
    left = [a for a in c[0x54:0x58] if a and a in opened.know and 0x27 <= a <= 0x52]
    c[0x54:0x58] = bytes((left + [0] * 4)[:opened.abilities] + [0] * (4 - opened.abilities))


def _close_up(c, at, many):
    """801E7370, 801E7498: four places of which `many` are left: when one past them is in use, all close up and the rest go."""
    if any(c[at + k] for k in range(many, 4)): c[at:at + 4] = bytes(([s for s in c[at:at + 4] if s] + [0] * 4)[:many] + [0] * (4 - many))


def give_gf(K, save, who, gf, before=None):
    """801E72CC: a GF goes with a character; one that is with somebody already is refused (case 42h of 801E7BA4). `before`: the eight bytes of commands and abilities as they stood when the page was entered or
    its part for abilities was last left (801E6D8C): they come back as far as the GFs with the character now know them, so what went with a GF returns with it."""
    if any(struct.unpack_from('<H', c, 0x58)[0] >> gf & 1 for c in save.characters) or not save.gfs[gf][0x11] & 1: return False
    c = save.characters[who]; struct.pack_into('<H', c, 0x58, struct.unpack_from('<H', c, 0x58)[0] | 1 << gf)
    if before is not None: c[0x50:0x58] = before
    _keep(c, Opened(K, save, who)); return True


def take_gf(K, save, who, gf):
    """801E76DC, 801E75C0: a GF goes away. The places only it opened are emptied (HP to the status of the attack), those against elements and statuses close up into the places that are left."""
    c = save.characters[who]; mine = struct.unpack_from('<H', c, 0x58)[0]
    if not mine >> gf & 1: return False
    before = Opened(K, save, who).bits; struct.pack_into('<H', c, 0x58, mine & ~(1 << gf)); now = Opened(K, save, who)
    for p in range(11):
        if before & ~now.bits & 1 << p: c[0x5C + p] = 0
    _close_up(c, 0x67, now.elements); _close_up(c, 0x6B, now.statuses); tidy(c); _keep(c, now); return True


def leave(K, save, who):
    """801E6CCC: when the page is left the GFs are written down, and what no GF knows is taken out once more; the abilities close up."""
    _keep(save.characters[who], Opened(K, save, who))


def junction(K, save, who, place, spell):
    """Case 40h of 801E7BA4: a spell the character holds goes to a place that is open; there again it is taken off. It stands at one place only."""
    c = save.characters[who]
    if not Opened(K, save, who).open(place) or not held(c, spell) or not fits(K, spell, place): return False
    there = c[0x5C + place] == spell; lift(c, spell)
    if not there: c[0x5C + place] = spell
    return True


def auto(K, save, who, wish):
    """801E5D60: everything is taken off, then place by place (AUTO) the spell that gives the most there, counted with how many are held, among those not used yet. A place where no spell gives anything stays empty."""
    c = save.characters[who]; opened = Opened(K, save, who); c[0x5C:0x6F] = bytes(19); free = [k for k in range(32) if c[0x10 + 2 * k] and c[0x11 + 2 * k]]
    ones = lambda v: bin(v).count('1')
    def worth(spell, n, kind):
        m = K.magic(spell); half = lambda at: struct.unpack_from('<H', m, at)[0]
        return n * (m[0x17 + kind] if kind < 9 else m[0x21] * ones(m[0x20]) if kind == 9 else m[0x24] * ones(half(0x26)) if kind == 10 else m[0x23] * ones(m[0x22]) if kind == 11 else m[0x25] * ones(half(0x28)))
    for kind in AUTO[wish]:
        for place in ([kind] if kind < 11 else [11 + k for k in range(opened.elements)] if kind == 11 else [15 + k for k in range(opened.statuses)]):
            if kind < 11 and not opened.open(kind): continue
            best = None; most = 0
            for k in free:
                v = worth(c[0x10 + 2 * k], c[0x11 + 2 * k], kind)
                if v > most: most, best = v, k
            if best is None: continue
            free.remove(best); c[0x5C + place] = c[0x10 + 2 * best]
    return True


def set_ability(K, save, who, slot, ability):
    """801E5FCC: slot 0 to 2 a command, 3 to 6 an ability; it stands in one place only, and what stands there already is taken out. Ability 0 empties the slot."""
    c = save.characters[who]; opened = Opened(K, save, who); at, first, last = (0x50 + slot, 0x14, 0x26) if slot < 3 else (0x54 + slot - 3, 0x27, 0x52)
    if slot >= 3 + opened.abilities: return False
    if ability and (ability not in opened.know or not first <= ability <= last): return False
    if ability == c[at]: ability = 0
    for k in range(4):
        q = (0x50 if slot < 3 else 0x54) + k
        if ability and c[q] == ability: c[q] = 0
    c[at] = ability; return True


# -- the stock of spells -----------------------------------------------------------------------------------------------
def put_in(c, spell, many):
    """801F7454: spells go onto what is there, else into the first empty place, up to a hundred. Says how many went in."""
    for k in range(32):
        if c[0x10 + 2 * k] == spell and c[0x11 + 2 * k]: was = c[0x11 + 2 * k]; c[0x11 + 2 * k] = min(FULL, was + many); return c[0x11 + 2 * k] - was
    empty = next((k for k in range(32) if not c[0x10 + 2 * k]), None)
    if empty is None: return 0
    much = max(0, min(FULL, many)); c[0x10 + 2 * empty], c[0x11 + 2 * empty] = spell, much; return much


def take_out(c, spell, many):
    """801F75EC: spells go; with the last the place is empty and the spell is junctioned nowhere."""
    if not many: return
    for k in range(32):
        if c[0x10 + 2 * k] != spell: continue
        left = max(0, c[0x11 + 2 * k] - many); c[0x11 + 2 * k] = left
        if not left: c[0x10 + 2 * k] = 0; lift(c, spell)
        return


def give_all(K, save, giver, taker):
    """801E5E74: all spells of one go to another, each as far as there is room. Says whether any went."""
    a, b = save.characters[giver], save.characters[taker]; went = False
    for k in range(32):
        spell, n = a[0x10 + 2 * k], a[0x11 + 2 * k]
        if spell and n: got = put_in(b, spell, n); went |= got > 0; take_out(a, spell, got)
    for c in (a, b): tidy(c); cut_hp(K, c)
    return went


def _count(c, spell): return next((c[0x11 + 2 * k] for k in range(32) if spell and c[0x10 + 2 * k] == spell), 0)          # 801E5CAC
def _where(c, spell): return next((k for k in range(32) if c[0x10 + 2 * k] == spell), 0)                                    # 801E5C00


def may_exchange(save, one, place, other, there):
    """801E5D64: two places change what they hold when nobody would then hold more than a hundred of either spell."""
    a, b = save.characters[one], save.characters[other]; mine, theirs = a[0x10 + 2 * place], b[0x10 + 2 * there]
    if not (_count(a, theirs) or _count(b, mine)) or mine == theirs: return True
    return _count(a, theirs) + _count(b, theirs) <= 100 and _count(b, mine) + _count(a, mine) <= 100


def exchange(K, save, one, place, other, there):
    """801E626C: the two places change what they hold; a spell the taker has already is put together with it. What was junctioned is taken off, and the spell that comes in its stead is junctioned at
    that place where it gives something there (801F784C)."""
    a, b = save.characters[one], save.characters[other]; mine, n = a[0x10 + 2 * place], a[0x11 + 2 * place]; theirs, m = b[0x10 + 2 * there], b[0x11 + 2 * there]
    joined = lambda c, spell: next((p for p in range(PLACES) if spell and c[0x5C + p] == spell), None); at_a, at_b = joined(a, mine), joined(b, theirs); lift(a, mine); lift(b, theirs)
    if mine != theirs:
        if _count(b, mine): n = _count(b, mine) + _count(a, mine) & 0xFF; b[0x10 + 2 * there] = b[0x11 + 2 * there] = 0; there = _where(b, mine)
        if _count(a, theirs): m = _count(a, theirs) + _count(b, theirs) & 0xFF; a[0x10 + 2 * place] = a[0x11 + 2 * place] = 0; place = _where(a, theirs)
    a[0x10 + 2 * place], a[0x11 + 2 * place] = theirs, m; b[0x10 + 2 * there], b[0x11 + 2 * there] = mine, n
    for c, spell, at in ((a, theirs, at_a), (b, mine, at_b)):
        if at is None: continue
        if fits(K, spell, at): again = joined(c, spell); c[0x5C + (at if again is None else again)] = spell
        tidy(c)
    for c in (a, b): cut_hp(K, c)


# -- spells and items outside battle -----------------------------------------------------------------------------------
def marks_of(hp, most, statuses):
    """801F5150: the marks a character's HP leave among the statuses: none left 1 and nothing else, under a quarter 300h, under a half 200h."""
    if hp < 1: return 1
    return statuses & 0xFFFFFCFE | (0x300 if hp < most >> 2 else 0x200 if hp < most >> 1 else 0)


def _most(K, c): return J.work_out(K, bytes(c)).hp_most
def _statuses(c): return struct.unpack_from('<H', c, 0x96)[0]
def _hp(c): return 0 if _statuses(c) & DEAD else struct.unpack_from('<H', c)[0]                                               # 801F57DC
def _write(c, hp, statuses): struct.pack_into('<H', c, 0, hp & 0xFFFF); struct.pack_into('<H', c, 0x96, statuses & 0xFFFF)


def heal(K, c, much, cures, zombie_stops=False):
    """801E6B8C, 801E3158 (and 801E302C with `zombie_stops`): HP and statuses. A zombie gets no HP unless the thing cures that too; who is down gets none. Says whether anything changed."""
    hp, most, st = _hp(c), _most(K, c), _statuses(c); zombie = st & ZOMBIE and not cures & ZOMBIE
    if zombie_stops and zombie: return False
    after = hp if st & DEAD else max(0, min(most, hp + (0 if zombie else much))); st = marks_of(after, most, st); cured = bool(st & cures)
    _write(c, after, st & ~cures if cured else st); return hp != after or cured


def raise_up(K, c, whole):
    """801E6CCC (Life: an eighth of the most), 801E6D58 (Full-life); the same for items."""
    most = _most(K, c)
    if not _statuses(c) & DEAD: return False
    hp = most if whole else div(most, 8); _write(c, hp, marks_of(hp, most, 0) if not whole else marks_of(most, most, _statuses(c))); return True


def may_cast(K, uses, c):
    """801E5918 and 801E599C: who is up, no stone and not silenced, and a spell whose row of `mmagic.bin` says so. Returns a test of a spell."""
    st = _statuses(c); able = not st & (DEAD | PETRIFIED | SILENCED); return lambda spell: able and bool(uses[spell][0] & 1)


def cast(K, save, caster, spell, target):
    """801E6DD0: a spell of the stock on one character (never on more). Kind 3 mends (magic + power) / 2 x power and takes statuses, 5 and 6 raise. One of the stock is gone when it did something."""
    c = save.characters[caster]; m = K.magic(spell); magic = J.work_out(K, bytes(c)).values['magic']; t = save.characters[target]
    done = heal(K, t, div(magic + m[8], 2) * m[8], m[0x14]) if m[7] == 3 else raise_up(K, t, m[7] == 6) if m[7] in (5, 6) else False
    if not done: return False
    k = next(k for k in range(32) if c[0x10 + 2 * k] == spell); c[0x11 + 2 * k] -= 1
    if not c[0x11 + 2 * k]: c[0x10 + 2 * k] = 0; tidy(c)
    cut_hp(K, c); return True


def first_weapon(K, who):
    """The weapon somebody is measured with: the program has a list (801EB234: 0, 7, 11, 15, 19, 24, 28 to 32), and it is the first row of the weapons that is theirs."""
    return next(i for i in range(33) if K.weapon(i)[4] == who)


def bare(K, c):
    """What somebody is worth with nothing junctioned or set and the first weapon of the person: what a number that is raised for good is measured by (801E3EBC)."""
    b = bytearray(c); b[0x50:0x58] = bytes(8); b[0x5C:0x70] = bytes(20); b[9] = first_weapon(K, b[8]); r = J.work_out(K, bytes(b)); return dict(r.values, hp=r.hp_most)


def raise_number(K, c, much, bits):
    """801E42F8, 801E3EBC: numbers won for good, while the finished value is under its most."""
    done = False
    for k, (at, size, most, name) in enumerate(RAISES):
        if not bits >> k & 1: continue
        form = '<H' if size == 2 else '<B'
        if bare(K, c)[name] >= most: continue
        struct.pack_into(form, c, at, max(0, min(most, struct.unpack_from(form, c, at)[0] + much))); done = True
    if done: cut_hp(K, c)
    return done


def fonder(K, save, who, gf, much, others):
    """801E35B8, 801E347C: a GF (255: every GF the party has) grows fond of a character: its number falls by `much`; with the mark 80h of the item the numbers of the fifteen others rise by half of that."""
    c = save.characters[who]; at = lambda i: 0x70 + 2 * i; read = lambda i: struct.unpack_from('<H', c, at(i))[0]; bound = lambda v: max(1000, min(6000, v))
    if gf == 255:
        done = False
        for i in range(16):
            if save.gfs[i][0x11] & 1 and read(i) != 1000: was = read(i); struct.pack_into('<H', c, at(i), bound(was - much)); done |= was != read(i)
        return done
    if not save.gfs[gf][0x11] & 1 or read(gf) == 1000: return False
    for i in range(16): struct.pack_into('<H', c, at(i), bound(read(i) + (-much if i == gf else much >> 1 if others else 0)))
    return True


def teach(K, i, gf, ability):
    """801E3C1C: a scroll teaches a GF an ability it does not know, whatever would open it; 22 in all is the end."""
    for a, _k, yes in learnable(K, i, gf):
        if a == ability:
            if yes: return False
            break
    else:
        if len(learnable(K, i, gf)) >= MOST_KNOWN: return False
    know(gf, ability); k = place_of(K, i, ability)
    if k is not None: gone = int.from_bytes(gf[0x41:0x44], 'little') & ~(1 << k); gf[0x41:0x44] = gone.to_bytes(3, 'little')
    return True


def rest(K, c):
    """801E37A4: a tent: full HP and no status but bit 80h, also for who is down."""
    most, hp, st = _most(K, c), _hp(c), _statuses(c); _write(c, most, st & 0x80); return not (hp == most and st & 0x80 == st)


def use_item(K, uses, save, item, target, gfs=False):
    """801E4394: an item of the menu (`uses`: its row of `mitem.bin`: kind, whom, two numbers) on a character or, with `gfs`, on a GF. Says whether it did something; None: the menu does something else
    with it (it names, calls, teaches Blue Magic, shows a magazine, begins a battle, makes a GF forget)."""
    kind, whom, a, b = uses[item]
    if kind in (0, 3):
        if not gfs: return heal(K, save.characters[target], 50 * a, b, True)
        g = save.gfs[target]; most = gf_most(K, target, g); hp = struct.unpack_from('<H', g, 0x12)[0]; after = min(most, hp + 50 * a) if hp > 0 else hp; struct.pack_into('<H', g, 0x12, after); return hp != after
    if kind in (1, 4, 2, 5):
        if not gfs: return raise_up(K, save.characters[target], kind in (2, 5))
        g = save.gfs[target]; most = gf_most(K, target, g)
        if struct.unpack_from('<H', g, 0x12)[0]: return False
        struct.pack_into('<H', g, 0x12, div(most, 8) if kind in (1, 4) else most); return True
    if kind == 6:
        if not gfs: return rest(K, save.characters[target])
        g = save.gfs[target]; most = gf_most(K, target, g); was = struct.unpack_from('<H', g, 0x12)[0]; struct.pack_into('<H', g, 0x12, most); return was != most
    if kind == 16: return False if gfs else fonder(K, save, target, a, b, bool(whom & 0x80))
    if kind == 17: return teach(K, target, save.gfs[target], a) if gfs else False
    if kind == 20: return False if gfs else raise_number(K, save.characters[target], a, b)
    if kind == 21: return False if gfs else heal(K, save.characters[target], 50 * a, b)
    return None


# -- the bench: the game's own programs -------------------------------------------------------------------------------
OVERLAYS = {'junction': ('root/14', 0x801E5800), 'magic': ('root/12', 0x801E5800), 'items': ('root/11', 0x801E2800)}


class Bench(J.Bench):
    """A menu program over the main program, with the eight characters and sixteen GFs of a saved game."""

    def __init__(self, disc, page):
        super().__init__(disc); m = self.m; m.load(0x801EF800, disc.read('root/4')); name, at = OVERLAYS[page]; m.load(at, disc.read(name)); self.asked = []
        for a in (0x80030D48, 0x80030D78): m.hooks[a] = lambda m, a=a: self.asked.append((a, m.r[4])) or 0
        for a in {'items': (0x801E2800, 0x801E2BC8, 0x801E2C0C, 0x801F08D4)}.get(page, ()): m.hooks[a] = lambda m: 0

    def lay(self, save, party=(0, 1, 2)):
        m = self.m; m.write(J.CHARACTERS, b''.join(bytes(c) for c in save.characters)); m.write(J.GFS, b''.join(bytes(g) for g in save.gfs)); m.write(J.PARTY, bytes(party) + b'\xff')
        m.write(0x8007809A, bytes(2)); m.write(0x80077E5F, bytes(1)); m.call(0x80023888); m.call(0x801F5440); m.call(0x801F1CAC)

    def read(self): m = self.m; return Save([m.bytes(J.CHARACTERS + 0x98 * i, 0x98) for i in range(8)], [m.bytes(J.GFS + 0x44 * i, 0x44) for i in range(16)])

    def enter(self, who):
        """What the junction page does on entering (801EE718), without its window."""
        m = self.m; m.call(0x801E7004, m.call(0x80036EC0)); m.call(0x801EE494)
        for i in range(8): m.call(0x801E6F30, i); m.call(0x801E6B88, i)
        m.call(0x801E6C24, who)


def some_save(rng, K, full=True, spells=57):
    """A saved game of chance the menus could have: GFs with some of their abilities, each with one character at most, spells that are held once each, junctions and abilities the GFs allow."""
    gfs = []
    for i in range(16):
        g = bytearray(0x44); g[0:4] = b'\x45\x46\x47\x48'; g[0x11] = rng.random() < .8; struct.pack_into('<i', g, 0xC, rng.choice((1, rng.randrange(60000)))); r = K.gf(i); mine = [r[0x1E + 4 * k] for k in range(21) if r[0x1E + 4 * k]]
        for a in rng.sample(mine, rng.randrange(len(mine) + 1)) + [rng.randrange(1, 0x74) for _ in range(rng.choice((0, 0, 1, 3)))]: know(g, a)
        for k in range(21): g[0x24 + k] = rng.choice((0, rng.randrange(256)))
        if rng.random() < .2: g[0x41 + rng.randrange(3)] = rng.randrange(256) & 0x1F
        g[0x40] = rng.choice([0] + mine); struct.pack_into('<H', g, 0x12, rng.choice((0, 9999, rng.randrange(1, 5000)))); struct.pack_into('<H', g, 0x12, min(struct.unpack_from('<H', g, 0x12)[0], gf_most(K, i, g))); gfs.append(g)
    characters = []; free = [i for i in range(16) if gfs[i][0x11] & 1]; rng.shuffle(free)
    for i in range(8):
        c = bytearray(0x98); c[8] = i; c[9] = rng.choice([first_weapon(K, i), rng.randrange(33)]); struct.pack_into('<i', c, 4, rng.choice((rng.randrange(1000), rng.randrange(100000)))); struct.pack_into('<H', c, 2, rng.choice((0, rng.randrange(400)))); c[0xA:0x10] = bytes(rng.choice((0, rng.randrange(20))) for _ in range(6))
        mine = rng.sample(range(1, spells), min(spells - 1, rng.choice((0, 5, 20, 32) if full else (5, 20)))); places = rng.sample(range(32), len(mine))
        for s, p in zip(mine, places): c[0x10 + 2 * p], c[0x11 + 2 * p] = s, rng.choice((100, 1, rng.randrange(1, 101)))
        for k in range(16): struct.pack_into('<H', c, 0x70 + 2 * k, rng.choice((1000, 6000, rng.randrange(1000, 6001))))
        c[0x94] = 1 if i < 3 or rng.random() < .8 else 0; characters.append(c)
    save = Save(characters, gfs)
    for i in range(8):
        c = save.characters[i]
        for gf in free[2 * i:2 * i + rng.randrange(3)]: struct.pack_into('<H', c, 0x58, struct.unpack_from('<H', c, 0x58)[0] | 1 << gf)
        o = Opened(K, save, i)
        for _ in range(rng.choice((0, 4, 12))): junction(K, save, i, rng.randrange(PLACES), rng.choice([c[0x10 + 2 * k] for k in range(32) if c[0x10 + 2 * k]] or [1]))
        for slot in range(3 + o.abilities):
            offered = [a for a in o.know if (0x14 <= a <= 0x26 if slot < 3 else 0x27 <= a <= 0x52)]
            if offered and rng.random() < .7: set_ability(K, save, i, slot, rng.choice(offered))
        _keep(c, o); most = _most(K, c); st = rng.choice((0, 0, 0, DEAD, 2, PETRIFIED, 8, SILENCED, 0x20, ZOMBIE, 0x80, rng.randrange(1, 128) & ~1)); hp = 0 if st == DEAD else rng.choice((most, rng.randrange(1, most + 1), 1)); _write(c, hp, marks_of(hp, most, st))
    return save


def bench(disc, cases, seed=8, say=print):
    rng = random.Random(seed); K = J.Kernel(disc.read('root/128')); import ff8_menu; menus = ff8_menu.Menus(disc); uses, spells = menus.uses(), menus.magic_uses(); all_right = True

    def told(name, wrong, many, first):
        nonlocal all_right
        all_right &= not wrong; say('%s %d of %d %s come out as in the game' % ('BAD ' if wrong else 'ok  ', many - wrong, many, name)); [say('   ' + x) for x in first[:4]]

    def differs(real, own, hp=True):
        out = []
        for i in range(8):
            a, b = bytearray(real.characters[i]), bytearray(own.characters[i])
            if not hp: a[0:2] = b[0:2]; a[0x96:0x98] = b[0x96:0x98]
            if a != b: out.append('character %d: %s' % (i, ', '.join('%Xh game %02X rules %02X' % (k, a[k], b[k]) for k in range(0x98) if a[k] != b[k])[:300]))
        for i in range(16):
            a, b = real.gfs[i], own.gfs[i]
            if a != b: out.append('GF %d: %s' % (i, ', '.join('%Xh game %02X rules %02X' % (k, a[k], b[k]) for k in range(0x44) if a[k] != b[k])[:200]))
        return out

    # what a GF can learn, and its most HP
    B = Bench(disc, 'junction'); m = B.m; wrong = many = 0; first = []
    for _n in range(cases // 4):
        save = some_save(rng, K); B.lay(save)
        for i in range(16):
            if not save.gfs[i][0x11] & 1: continue                                                    # the game reckons no level for a GF the party has not got
            for opened in (1, 0):
                many += 1
                n = m.call(0x800369CC, i, 0x801CF000, opened); b = m.bytes(0x801CF000, 8 * n); real = [(b[8 * k], None if b[8 * k + 1] == 0xFF else b[8 * k + 1], b[8 * k + 2] == 2) for k in range(n)]; own = learnable(K, i, save.gfs[i], bool(opened))
                most = struct.unpack('<H', m.bytes(0x80078D3A + 12 * i, 2))[0]
                if real != own or most != gf_most(K, i, save.gfs[i]): wrong += 1; first.append('GF %d open %d: game %s HP %d, rules %s HP %d' % (i, opened, real, most, own, gf_most(K, i, save.gfs[i])))
    told('lists of what a GF knows and can learn, with its HP', wrong, many, first)

    # GFs, spells and abilities of a character, step by step
    wrong = many = 0; first = []
    for _n in range(cases // 8):
        save = some_save(rng, K); B.lay(save); who = rng.choice([i for i in range(8) if save.characters[i][0x94] & 1]); B.enter(who); m.call(0x801E6EC4, who); save = B.read(); before = bytes(save.characters[who][0x50:0x58])
        for _s in range(8):
            what = rng.randrange(5); c = save.characters[who]; many += 1; said = ''
            if what == 0:
                gf = rng.randrange(16); mine = struct.unpack_from('<H', c, 0x58)[0] >> gf & 1; said = 'GF %d %s' % (gf, 'goes' if mine else 'comes')
                if mine: take_gf(K, save, who, gf); m.call(0x801E76DC, who, gf)
                elif give_gf(K, save, who, gf, before): m.call(0x801E72CC, who, gf)
                leave(K, save, who); m.call(0x801E6CCC, who)                                     # the page writes the GFs down when it is left
            elif what in (1, 2):
                place = rng.randrange(PLACES); have = [c[0x10 + 2 * k] for k in range(32) if c[0x10 + 2 * k]]
                if not have: continue
                spell = rng.choice(have); said = 'spell %d to place %d' % (spell, place); offered = bool(m.call(0x801F776C, spell, place)); assert offered == fits(K, spell, place)
                if not junction(K, save, who, place, spell): continue
                q = J.CHARACTERS + 0x98 * who + 0x5C + place                                                       # case 40h of the page's program, whose window this bench has not got
                if m.b[m.at(q)] == spell: m.call(0x801F78D8, who, spell)
                else: m.call(0x801F78D8, who, spell); m.b[m.at(q)] = spell
                m.call(0x801E6C24, who)
            elif what == 3: wish = rng.randrange(3); said = 'auto %d' % wish; auto(K, save, who, wish); m.call(0x801E5D60, who, wish); m.call(0x801E6C24, who)
            else:
                o = Opened(K, save, who); slot = rng.randrange(3 + o.abilities); m.call(0x801E63FC, who); part = 1 if slot < 3 else 2; offered = sorted(a for a in o.know if (0x14 <= a <= 0x26 if slot < 3 else 0x27 <= a <= 0x52))
                lay = {1: (0x801EEF10, 0x801EEF38), 2: (0x801EEF40, 0x801EEF9A)}[part]; real = [m.b[m.at(lay[0]) + 2 * k] for k in range(m.b[m.at(lay[1])])]
                if real != offered: wrong += 1; first.append('offered: game %s, rules %s' % (real, offered)); continue
                if not offered: continue
                k = rng.randrange(len(offered)); said = 'slot %d gets %d' % (slot, offered[k]); m.call(0x801E5FCC, who, slot, part, k, 1)
                set_ability(K, save, who, slot, offered[k]); m.call(0x801E6D8C, who, 1); before = bytes(c[0x50:0x58])
            bad = differs(B.read(), save, False)
            if bad: wrong += 1; first.append('%s for %d: %s' % (said, who, '; '.join(bad))); break
    told('steps of junctioning GFs, spells and abilities', wrong, many, first)

    # spells outside battle, exchanging them
    B = Bench(disc, 'magic'); m = B.m; wrong = many = 0; first = []; castable = [s for s in range(57) if spells[s][0] & 1]
    for _n in range(cases):
        save = some_save(rng, K); caster, target = rng.randrange(8), rng.randrange(8); spell = rng.choice(castable); c = save.characters[caster]
        if not held(c, spell): k = rng.randrange(32); lift(c, c[0x10 + 2 * k]); c[0x10 + 2 * k], c[0x11 + 2 * k] = spell, rng.choice((1, 5, 100)); cut_hp(K, c)
        B.lay(save); save = B.read(); m.call(0x801F22A8); m.write(0x801FABB8, b'\xff\0'); can = m.call(0x801E5918) >> caster & 1; there = m.call(0x80036EC0) >> caster & 1
        own_can = may_cast(K, spells, save.characters[caster])(spell); many += 1
        if there and bool(can) != own_can: wrong += 1; first.append('may %d cast: game %d rules %d' % (caster, can, own_can)); continue
        real = m.call(0x801E6DD0, caster, spell, 1 << target)
        if real:
            k = next(k for k in range(32) if m.b[m.at(J.CHARACTERS + 0x98 * caster + 0x10 + 2 * k)] == spell); q = m.at(J.CHARACTERS + 0x98 * caster + 0x11 + 2 * k); m.b[q] -= 1    # case 16h of the page's program
            if not m.b[q]: m.b[q - 1] = 0; m.call(0x801F1B4C, caster)
            m.call(0x801F5400, caster)
        own = cast(K, save, caster, spell, target); bad = differs(B.read(), save)
        if bool(real) != own or bad: wrong += 1; first.append('spell %d by %d on %d: game %s rules %s; %s' % (spell, caster, target, real, own, '; '.join(bad)))
    told('spells cast in the menu', wrong, many, first); wrong = many = 0; first = []
    for _n in range(cases):
        save = some_save(rng, K); one, other = rng.sample(range(8), 2); B.lay(save); save = B.read(); many += 1
        if rng.random() < .3: real = m.call(0x801E5E74, one, other); own = give_all(K, save, one, other); said = 'all of %d to %d' % (one, other)
        else:
            place, there = rng.randrange(32), rng.randrange(32); said = 'place %d of %d for %d of %d' % (place, one, there, other); real = m.call(0x801E5D64, one, other, place, there); own = may_exchange(save, one, place, other, there)
            if real and own: m.call(0x801E626C, one, other, place, there); exchange(K, save, one, place, other, there)
        bad = differs(B.read(), save)
        if bool(real) != bool(own) or bad: wrong += 1; first.append('%s: game %s rules %s; %s' % (said, real, own, '; '.join(bad)))
    told('exchanges of spells', wrong, many, first)

    # items
    B = Bench(disc, 'items'); m = B.m; wrong = many = 0; first = []; things = [i for i in range(1, 199) if uses[i][0] in (0, 1, 3, 4, 6, 16, 17, 20, 21)]
    for _n in range(cases * 2):
        save = some_save(rng, K); item = rng.choice(things); whom = uses[item][1]; on_gfs = bool(whom & 4) and (not whom & 2 or rng.random() < .5); target = rng.randrange(16 if on_gfs else 8)
        if on_gfs: save.gfs[target][0x11] |= 1
        B.lay(save); save = B.read(); many += 1; real = m.call(0x801E4394, item, 1 << target + (16 if on_gfs else 0)); own = use_item(K, uses, save, item, target, on_gfs); bad = differs(B.read(), save)
        if bool(real) != bool(own) or bad: wrong += 1; first.append('item %d %s on %s %d: game %s rules %s; %s' % (item, uses[item], 'GF' if on_gfs else 'character', target, real, own, '; '.join(bad)))
    told('items used in the menu', wrong, many, first)
    return all_right


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--bench', action='store_true'); A.add_argument('--cases', type=int, default=2000); A.add_argument('--sounds', action='store_true')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.sounds:
        table = d.program()[0x80052A34 - 0x80010000:][:32]; print('the list at 80052A34: %s' % ' '.join(map(str, table)))
        for what, (how, n) in SOUNDS.items(): print('%-11s %s %d%s' % (what, how, n, ': sound %d' % table[n] if how == 'list' else ''))
    if a.bench: return 0 if bench(d, a.cases) else 1


if __name__ == '__main__':
    sys.exit(main())
