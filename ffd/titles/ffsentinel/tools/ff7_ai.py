#!/usr/bin/env python3
"""The language of the battle scripts of Final Fantasy VII (PlayStation): monsters, battles and characters. A machine with a stack, run by
800B1D48 of BATTLE/BATTLE.X. Values have ten columns, one for each fighter (0 to 2 characters, 3 the battle, 4 to 9 monsters), or are plain.

Used by ff7_psx.py. ``words(raw)`` gives readable lines, ``steps(raw)`` the commands with their operands. Evidence: docs/games/ff7-psx.md.
"""
#: when a script runs (800A6000 with the number as second argument)
EVENTS = ('battle begins', 'its turn', 'when it is a target', 'when it is beaten', 'when a blow hits it', 'when magic hits it', 'battle is won', 'before every action',
          *('own event %d' % i for i in range(1, 9)))
#: words of the battle at 800F83A4, by bit number (address - 2000); 800B2A2C fills those from 60 to A0 for the one whose script runs
BATTLE = {0x00: 'last command', 0x08: 'last attack', 0x10: 'the shared byte', 0x60: 'itself', 0x70: 'the targets', 0x80: 'its side', 0x90: 'its side, out of sight', 0xA0: 'the other side',
          0xB0: 'the other side, out of sight', 0xC0: 'the characters', 0xD0: 'the monsters', 0xE0: 'who can act', 0x140: 'number of the battle', 0x1C0: 'gil'}
STATUS = ('dead', 'near death', 'asleep', 'poisoned', 'sad', 'furious', 'confused', 'silent', 'hasted', 'slowed', 'stopped', 'a frog', 'small', 'slowly numb', 'petrified', 'regenerating',
          'behind Barrier', 'behind MBarrier', 'behind Reflect', 'dual', 'behind Shield', 'sentenced to death', 'manipulated', 'berserk', 'peerless', 'paralysed', 'blind', 'dually drained',
          'under Death Force', 'under Resist', 'a lucky girl', 'imprisoned')
#: numbers of a fighter at 800F83E0 + 68h x fighter, by bit number (address - 4000)
FIGHTER = {**{i: s for i, s in enumerate(STATUS)}, 0x26: 'in the back row', 0x25: 'defending', 0x4048 - 0x4000: 'level', 0x4058 - 0x4000: 'its answer to the element', 0x4060 - 0x4000: 'kind of figure',
           0x4068 - 0x4000: 'strength', 0x4070 - 0x4000: 'magic', 0x4078 - 0x4000: 'evade', 0x4080 - 0x4000: 'idle motion', 0x4088 - 0x4000: 'motion when hurt', 0x4090 - 0x4000: 'back damage',
           0x4098 - 0x4000: 'size', 0x40A0 - 0x4000: 'dexterity', 0x40A8 - 0x4000: 'luck', 0x40B0 - 0x4000: 'attack', 0x40C0 - 0x4000: 'last targets', 0x40D0 - 0x4000: 'last attacker',
           0x40E0 - 0x4000: 'last who struck it', 0x40F0 - 0x4000: 'last who used magic on it', 0x4100 - 0x4000: 'defence', 0x4110 - 0x4000: 'magic defence', 0x4120 - 0x4000: 'number of the monster',
           0x4140 - 0x4000: 'MP', 0x4150 - 0x4000: 'most MP', 0x4160 - 0x4000: 'HP', 0x4180 - 0x4000: 'most HP'}
FLAGS = {'in the back row', 'defending'}
KIND = ('bit', 'byte', 'word', 'long')
SIGN = {0x30: '+', 0x31: '-', 0x32: '*', 0x33: '/', 0x34: '%', 0x35: '&', 0x36: '|', 0x40: '==', 0x41: '!=', 0x42: '>=', 0x43: '<=', 0x44: '>', 0x45: '<', 0x50: 'and', 0x51: 'or'}
#: what command 92 orders: first number
ORDER = {'32': 'does attack %s', '34': 'changes what it is: attack %s', '36': 'shows the text: %s'}


def steps(raw):
    """[(place, command, operand bytes)] up to the last end; ``None`` where a command is unknown."""
    out = []; p = 0; far = 0
    while p < len(raw):
        c = raw[p]; at = p; p += 1; high = c >> 4
        if high in (0, 1) and c & 15 < 4 or c in (0x70, 0x71, 0x72): n = 2
        elif 0x60 <= c <= 0x62: n = c - 0x5F
        elif c in SIGN or c in (0x37, 0x52, 0x73, 0x74, 0x75, 0x80, 0x81, 0x82, 0x83, 0x84, 0x85, 0x86, 0x87, 0x90, 0x91, 0x92, 0x94, 0x95, 0x96, 0xA1): n = 0
        elif c == 0x93:
            q = p
            while q < len(raw) and raw[q] != 0xFF: q += 3 if 0xEA <= raw[q] <= 0xF1 else 1
            n = q + 1 - p
        elif c == 0xA0:
            q = raw.find(b'\0', p + 1); n = q + 1 - p if q > 0 else 999
        else: return None
        if p + n > len(raw): return None
        out.append((at, c, raw[p:p + n])); p += n
        if c in (0x70, 0x71, 0x72): far = max(far, raw[at + 1] | raw[at + 2] << 8)
        if c == 0x73 and p > far: break
    return out


def length(raw, ops=None):
    s = steps(raw)
    if s is None: return None
    if ops is not None:
        for _at, c, _b in s: ops[c] = ops.get(c, 0) + 1
    at, _c, b = s[-1]; return at + 1 + len(b)


def place(n, kind):
    """A place in memory by its bit number."""
    if n < 0x2000: return 'v%X' % n if kind else 'flag%X' % n
    if n < 0x4000: return BATTLE.get(n - 0x2000, 'battle.%X' % (n - 0x2000))
    return '[%s]' % FIGHTER.get(n - 0x4000, 'fighter.%X' % (n - 0x4000))


def of(who, what):
    """The columns of a value that belong to some fighters: "HP of itself", "the targets: dead"."""
    if not what.lstrip('&').startswith('['): return '%s in (%s)' % (who, what)
    name = what.lstrip('&')[1:-1]
    return '%s: %s' % (who, name) if name in STATUS or name in FLAGS else '%s of %s' % (name, who)


def words(raw, attack=lambda n: '', monster=lambda n: '', text=None):
    """Readable lines ``0012  if ... goes on at 0034``."""
    from ff7_psx import letters
    s = steps(raw); out = []; stack = []; first = None
    if s is None: return ['not readable: ' + raw.hex(' ')]
    targets = {b[0] | b[1] << 8 for _a, c, b in s if c in (0x70, 0x71, 0x72)}
    pop = lambda: stack.pop() if stack else '?'
    wrap = lambda t: '(%s)' % t if any(' %s ' % q in t for q in SIGN.values()) and not (t[0] == '(' and t[-1] == ')' and t.count('(') == 1) else t
    def line(t):
        nonlocal first
        out.append('%04X%s %s' % (first, ':' if first in targets else ' ', t)); first = None
    for at, c, b in s:
        if first is None: first = at
        if at in targets and first != at:                 # a jump into a reckoning: what lies on the stack goes on
            first = at
        v = int.from_bytes(b, 'little')
        if c < 0x10: stack.append(place(v, c & 15))
        elif c < 0x20: stack.append('&' + place(v, c & 15))
        elif c == 0x37: stack.append('~' + wrap(pop()))
        elif c == 0x52: stack.append('not ' + wrap(pop()))
        elif c in SIGN: y, x = pop(), pop(); stack.append('%s %s %s' % (wrap(x), SIGN[c], wrap(y)))
        elif 0x60 <= c < 0x63: stack.append(str(v))
        elif c == 0x70: line('unless %s: goes on at %04X' % (pop(), v))
        elif c == 0x71: y = pop(); line('unless %s is %s: goes on at %04X' % (stack[-1] if stack else '?', y, v))
        elif c == 0x72: line('goes on at %04X' % v)
        elif c == 0x73: line('ends')
        elif c in (0x74, 0x91): x = pop(); first = None if not stack else first
        elif c == 0x75: line('this character now follows the scripts of character %s' % pop())
        elif c == 0x80:
            y, x = pop(), pop(); stack.append(of(x, y))
        elif c == 0x81: stack.append('random')
        elif c == 0x82: stack.append('one of (%s)' % pop())
        elif c == 0x83: stack.append('how many of (%s)' % pop())
        elif c == 0x84: stack.append('who has the most (%s)' % pop())
        elif c == 0x85: stack.append('who has the least (%s)' % pop())
        elif c == 0x86: stack.append('MP needed by %s' % pop())
        elif c == 0x87: stack.append('fighter %s' % pop())
        elif c == 0x90: y, x = pop(), pop(); line('%s = %s' % (x.replace('&', '', 1), y))
        elif c == 0x92:
            what, how = pop(), pop(); name = attack(int(what)) if what.isdigit() else ''
            line(ORDER.get(how, 'acts, kind %s: %%s' % how) % (what + (' (%s)' % name if name else '')))
        elif c == 0x93: line('says: ' + letters(raw, at + 1, battle=True)[0])
        elif c == 0x94: y, x = pop(), pop(); line('the values of %s go over to %s' % (y, x))
        elif c == 0x95: y, x = pop(), pop(); line('the shared byte %s place %s of the saved game' % ('is read from' if x == '0' else 'is written to' if x == '1' else 'with ' + x, y))
        elif c == 0x96: y, x = pop(), pop(); line('looks how %s answer%s to attack %s' % (x, '', y))
        elif c == 0xA0:
            n = [pop() for _ in range(b[0])]; line('for the developers: %s%s' % (b[1:-1].decode('ascii', 'replace').strip(), ''.join('; ' + x for x in n)))
        elif c == 0xA1: pop(); pop(); first = None
    return out
