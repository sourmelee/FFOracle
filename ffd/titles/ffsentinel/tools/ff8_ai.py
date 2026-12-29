#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the scripts of the monsters (part 8 of a monster's file) and their texts.

  python3 -B tools/ff8_ai.py DISC --check              every script of every monster reads to its end, every jump lands on a command
  python3 -B tools/ff8_ai.py DISC --show 20            the five scripts of one monster, in words
  python3 -B tools/ff8_ai.py DISC --count              how often each command and each question is used

The part: four numbers (3, the place of the scripts, of the texts' places, of the texts); the scripts begin with five places counted from their own start:
at the start of the fight, its turn, when it was hit, when it dies, and after a blow before the result shows. Interpreter: 800AB9B4. Evidence: docs/games/ff8-psx-monsters.md.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X

WHEN = ('at the start', 'its turn', 'when it was hit', 'when it dies', 'after a blow')
#: code: (name, bytes that follow, what it does | confidence). Codes not listed are one byte and do nothing (the interpreter's default).
COMMANDS = {
    0x00: ('end', 0, 'the script ends | HIGH'),
    0x01: ('say', 1, 'shows text n for a short while | HIGH'),
    0x02: ('if', 7, 'a question (see QUESTIONS); when the answer is no, the next `skip` bytes are passed over | HIGH'),
    0x03: ('ready magic', 1, 'the next "do" casts spell n of the kernel | MEDIUM (kind 2)'),
    0x04: ('aim', 1, 'whom the next attack goes to (see AIMS) | HIGH'),
    0x05: ('shown as', 1, 'how the next attack is shown | MEDIUM'),
    0x06: ('do', 0, 'carries out the attack made ready | HIGH'),
    0x07: ('ready attack', 1, 'the next "do" uses attack n of the kernel (kind 8) | MEDIUM'),
    0x08: ('leave', 0, 'it leaves the fight: marked as fallen, the show is told (message 6Ah) | MEDIUM'),
    0x09: ('set 800EE4C4', 1, 'open'),
    0x0B: ('one of three', 3, 'one of three entries of its list of attacks, by chance; FDh is no attack | HIGH'),
    0x0C: ('attack', 1, 'entry n of its list of attacks (of the stage of its level) | HIGH'),
    0x0D: ('nothing', 1, 'reads one byte and does nothing | HIGH'),
    0x0E: ('own number =', 2, 'one of its eight numbers DCh to E3h; CBh as the value is the one who hit it last | HIGH'),
    0x0F: ('battle number =', 2, 'one of the eight numbers 60h to 67h of this fight | HIGH'),
    0x11: ('kept number =', 2, 'one of the eight numbers 50h to 57h that stay in the saved game | HIGH'),
    0x12: ('own number +=', 2, 'HIGH'), 0x13: ('battle number +=', 2, 'HIGH'), 0x15: ('kept number +=', 2, 'HIGH'),
    0x16: ('HP full', 0, 'its HP become its most | HIGH'),
    0x17: ('mark 1 of 800EE9A2', 1, 'sets (1) or clears it | open'),
    0x18: ('say and wait', 1, 'shows text n for as long as the message speed says | MEDIUM'),
    0x19: ('nothing', 1, 'reads one byte and does nothing | HIGH'),
    0x1A: ('say beside', 1, 'text n through a task of its own | MEDIUM'),
    0x1B: ('throw', 2, 'attack 3 of kind 0 at slot n, then the show is told to change slot n (message 71h) | LOW'),
    0x1C: ('wait', 1, 'n x 30 ticks | MEDIUM'),
    0x1D: ('show', 1, 'tells the show about fighter n + 3, or itself for 200 (message 69h) | LOW'),
    0x1E: ('special', 1, 'an action of kind FCh with n | LOW'),
    0x1F: ('bring in', 1, 'slot n of the battle enters the fight in the first free place | MEDIUM (800AB914, 800AB28C)'),
    0x20: ('wait', 1, 'n x 15 ticks | MEDIUM'),
    0x22: ('say for', 2, 'text n with a number of ticks | MEDIUM'),
    0x23: ('jump', 2, 'a signed number of bytes from the end of this command | HIGH'),
    0x24: ('bar full', 0, 'its bar of time is full | HIGH (the bar is at +14h, its full value at +10h of 800ED158)'),
    0x25: ('name', 1, 'its name becomes text n; FFh gives the name of the record back | HIGH'),
    0x26: ('aim by', 4, 'an aim chosen by 800AA034 from four numbers | MEDIUM'),
    0x27: ('status', 2, 'status bit n (under 16 the short ones, from 16 the long ones) on (1) or off | HIGH'),
    0x28: ('value', 2, 'value n (0 strength to 5 evade) becomes that many tenths of what its level gives | HIGH (800A82A0)'),
    0x29: ('draw', 0, 'draws a spell from the one aimed at and says so | MEDIUM'),
    0x2A: ('cast the drawn', 0, 'casts the spell it drew | MEDIUM'),
    0x2B: ('aim at', 1, 'fighter n (0 to 2 the party, 3 to 6 monsters) | HIGH'),
    0x2C: ('gone', 0, 'it is no longer in the fight (mark 1 of the fighter cleared) | MEDIUM'),
    0x2D: ('element', 3, 'defence against element n becomes the number of 16 bits (800 none, 1,000 heals) | HIGH'),
    0x2E: ('draw and say', 0, 'as 29h with another text | LOW'),
    0x2F: ('can be aimed at', 0, 'clears mark 40h of the fighter | HIGH'),
    0x30: ('cannot be aimed at', 0, 'sets mark 40h of the fighter | HIGH'),
    0x31: ('give GF', 1, 'the party gets Guardian Force n (80020670) and the list of the fight notes it | MEDIUM'),
    0x32: ('set 800EE44E', 0, 'open'), 0x33: ('tell the show 70h', 0, 'open'),
    0x34: ('bring in at once', 1, 'as 1Fh without the wait | LOW'),
    0x35: ('tell the show 71h', 1, 'with fighter n; D1h is the slot brought in last | LOW'),
    0x36: ('mark 8 of 8007809A', 0, 'sets 8 and clears 2 of a kept byte | open'),
    0x37: ('leave a card', 1, 'card n is won after the fight | HIGH (the list of 800AF068)'),
    0x38: ('leave an item', 1, 'one of item n is won after the fight | HIGH (the list of 800AEF34)'),
    0x39: ('set 800EE475', 0, 'open'),
    0x3A: ('fighter can be aimed at', 1, 'clears mark 40h of fighter n | HIGH'),
    0x3B: ('bring in to', 2, 'slot a of the battle enters as fighter b | MEDIUM'),
    0x3C: ('HP +=', 2, 'adds a signed number to its HP | HIGH'),
    0x3D: ('call 80037198', 0, 'with 7Fh | open'),
}
#: the first byte of a question; then: who or what (a), how (b: 0 equal, 1 less, 2 more, 3 not equal, 4 not more, 5 not less), a number (c, 16 bits), bytes to skip (16 bits)
QUESTIONS = {
    0: 'HP of fighter a against c: 1 to 9 tenths of its most, 10 a quarter, else the number | HIGH',
    1: 'anyone of group a with HP as in 0 | HIGH', 2: 'a chance number below a | HIGH', 3: 'the number at 800EE9A0 | open',
    4: 'fighter a has (b = 0) or has not (b = 3) status c | HIGH', 5: 'anyone of group a has, or nobody has, status c | HIGH',
    6: 'how many of group a still stand | HIGH', 7: 'the level of fighter a | HIGH', 8: 'someone with number c is in the fight (b = 0) or not (3) | HIGH',
    9: 'someone with number c stands (b = 0) or not (3) | HIGH', 10: 'what hit it last, by a: 0 the kind of action, 1 the element, 2 and 3 open, 4 the number of the action, 5 a bit of its statuses, CBh who did it | MEDIUM',
    14: 'the stage of its level (0 to 2) | HIGH', 15: 'fighter c stands (b = 0) or not (3) | HIGH', 16: 'a character of the party is, by c, a guest or not | LOW',
    17: 'one of its four tenths is above 63 | LOW', 18: 'bit c of the kept byte 8007809A | MEDIUM', 19: 'the countdown is at zero (b = 0) or not (3) | MEDIUM',
    20: 'every standing character has status c | HIGH',
}
for _k in range(0x50, 0x58): QUESTIONS[_k] = 'kept number %Xh | HIGH' % _k
for _k in range(0x60, 0x68): QUESTIONS[_k] = 'battle number %Xh | HIGH' % _k
for _k in range(0xDC, 0xE4): QUESTIONS[_k] = 'own number %Xh of fighter a | HIGH' % _k
HOW = ('=', '<', '>', '!=', '<=', '>=')
#: the byte after command 04
AIMS = {200: 'itself', 201: 'a character by chance', 202: 'a monster by chance', 203: 'the one who hit it last', 204: 'the whole party', 205: 'all monsters', 206: 'everyone', 207: 'another monster by chance',
        208: 'the whole party, with mark 2000h', 209: 'the slot brought in last'}


def who(n, group=False): return ('the party' if n == 200 else 'the monsters' if n == 201 else 'those with number %d' % n) if group else 'itself' if n == 200 else 'the one who hit it last' if n == 203 else 'own number %Xh' % n if 0xDC <= n <= 0xE3 else 'monster %d' % (n - 16) if 16 <= n < 200 else 'character %d' % n if n < 16 else str(n)


class Script:
    """The part: `.scripts` five lists of (place, code, bytes that follow), `.texts`, `.left` what is read by nothing, `.notes` what the data itself has wrong."""
    def __init__(self, part, words=()):
        self.b = b = part; n, at, places, texts = struct.unpack_from('<4I', b); self.starts = [at + v for v in struct.unpack_from('<5I', b, at)]; self.problems = []; self.notes = []
        if n != 3: self.problems.append('first number %d' % n)
        count = (texts - places) // 2; ps = struct.unpack_from('<%dH' % count, b, places); self.texts = [X.letters(b[texts + p:b.index(b'\0', texts + p)], words) for p in ps]; self.text_end = max([b.index(b'\0', texts + p) + 1 for p in ps], default=texts)
        self.scripts = []; ends = sorted(set(self.starts)) + [places]
        for k, start in enumerate(self.starts):
            end = ends[ends.index(start) + 1]; at = start; out = []
            while at < end:
                c = b[at]; size = COMMANDS.get(c, ('?', 0))[1]
                if c not in COMMANDS: self.problems.append('script %d: code %02X at %d' % (k, c, at))
                if at + 1 + size > end: self.problems.append('script %d: command %02X at %d runs past its end' % (k, c, at)); break
                out.append((at, c, b[at + 1:at + 1 + size])); at += 1 + size
            heads = {a for a, _, _ in out} | {end}
            for a, c, v in out:
                if c == 0x23 and a + 3 + struct.unpack('<h', v)[0] not in heads: self.problems.append('script %d: jump at %d lands inside a command' % (k, a))
                if c == 0x02 and a + 8 + struct.unpack_from('<H', v, 5)[0] not in heads: self.problems.append('script %d: question at %d skips into a command' % (k, a))
                if c == 0x02 and v[0] not in QUESTIONS: self.problems.append('script %d: question %d at %d' % (k, v[0], a))
                if c in (0x01, 0x18, 0x1A, 0x22) and v[0] >= count: self.notes.append('script %d: text %d of %d' % (k, v[0], count))
            self.scripts.append(out)
        self.left = b[self.text_end:]

    def words_of(self, k, attacks=None):
        out = []
        for a, c, v in self.scripts[k]:
            name = COMMANDS.get(c, ('code %02X' % c,))[0]
            if c == 0x02:
                s, x, how, n, skip = v[0], v[1], v[2], *struct.unpack_from('<HH', v, 3); q = QUESTIONS[s].split(' |')[0]; q = 'a chance number below %d' % x if s == 2 else 'what hit it last: %s' % {0: 'the kind of action', 1: 'the element', 2: 'open (2)', 3: 'open (3)', 4: 'the number of the action', 5: 'a bit of its statuses', 0xCB: 'who did it'}.get(x, x) if s == 10 else q if s in (3, 8, 9, 14, 15, 16, 17, 18, 19, 20) or 0x50 <= s < 0x68 else '%s [a: %s]' % (q, who(x, s in (1, 5, 6)))
                text = 'if %s %s %d, else skip to %d' % (q, HOW[how] if how < 6 else how, n, a + 8 + skip)
            elif c == 0x23: text = 'jump to %d' % (a + 3 + struct.unpack('<h', v)[0])
            elif c == 0x04: text = 'aim: %s' % AIMS.get(v[0], who(v[0]))
            elif c in (0x01, 0x18, 0x1A, 0x22, 0x25) and v[0] < len(self.texts): text = '%s "%s"%s' % (name, self.texts[v[0]], ' %d' % v[1] if len(v) > 1 else '')
            elif c in (0x0C, 0x0B) and attacks: text = '%s: %s' % (name, ', '.join('nothing' if n == 0xFD else attacks[n] if n < 16 else '?%d' % n for n in v))
            elif c in (0x2D, 0x3C): text = '%s %s' % (name, ' '.join(str(x) for x in (struct.unpack('<Bh', v) if c == 0x2D else struct.unpack('<h', v))))
            else: text = (name + ' ' + ' '.join(str(x) for x in v)).strip()
            out.append('%5d  %s' % (a, text))
        return out


def all_scripts(disc):
    import ff8_monsters as M
    out = []
    for i in range(M.COUNT):
        name = 'battle/%d' % (M.FIRST + i); at, size = disc.files[name]
        if size < 52: continue
        b = disc.read(name); p = struct.unpack_from('<12I', b, 4)
        if struct.unpack_from('<I', b)[0] == 11 and p[8] > p[7]: out.append((i, X.letters(b[p[6]:p[6] + 24], disc.words), Script(b[p[7]:p[8]], disc.words)))
    return out


def check(disc):
    bad = []; notes = []; n = c = t = 0
    for i, name, s in all_scripts(disc):
        n += 1; c += sum(len(x) for x in s.scripts); t += len(s.texts); bad += ['%d %s: %s' % (i, name, p) for p in s.problems]; notes += ['%d %s: %s' % (i, name, p) for p in s.notes]
        if any(s.left): bad.append('%d %s: %d bytes after the texts are not zero' % (i, name, len(s.left)))
    return n, c, t, bad, notes


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--show', type=int); A.add_argument('--count', action='store_true')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.check:
        n, c, t, bad, notes = check(d); print('\n'.join(bad[:40] + ['note: ' + x for x in notes])); print('%s: %d monsters with scripts, %d commands, %d texts; every script reads to its end and every jump lands on a command' % ('BAD' if bad else 'ok', n, c, t)); return 1 if bad else 0
    if a.count:
        C = collections.Counter(); Q = collections.Counter()
        for i, name, s in all_scripts(d):
            for x in s.scripts:
                for _, c, v in x: C[c] += 1; Q[v[0] if c == 2 else -1] += c == 2
        for c, k in sorted(C.items()): print('%02X %-26s %5d  %s' % (c, COMMANDS.get(c, ('?',))[0], k, COMMANDS.get(c, ('', 0, ''))[2]))
        for q, k in sorted(Q.items()):
            if k: print('question %3d %5d  %s' % (q, k, QUESTIONS.get(q, '?')))
    if a.show is not None:
        import ff8_monsters as M, ff8_tables
        mon = dict(M.monsters(d)).get(a.show); T = ff8_tables.Tables(d); table = {2: 'magic', 4: 'items', 8: 'enemy_attacks'}
        named = lambda kind, shown, n: '%s (%s%s)' % (T.row(table[kind], n)['name'] or '%s %d' % (table[kind], n), table[kind], ', shown as %d' % shown) if kind in table and n < T.tables[table[kind]]['count'] else 'kind %d number %d shown as %d' % (kind, n, shown)
        for i, name, s in all_scripts(d):
            if i != a.show: continue
            for k in range(5): print('%s (%s):' % (name, WHEN[k])); print('\n'.join(s.words_of(k, [named(*x) for x in mon.attacks[0]] if mon else None)))
            print('texts:', s.texts)


if __name__ == '__main__':
    sys.exit(main())
