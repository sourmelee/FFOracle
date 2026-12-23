#!/usr/bin/env python3
"""Final Fantasy IV and The After Years for Japanese phones: monster scripts and formations.

  python3 -B tools/ff4_phone_battle.py FILE --scripts [--monster N]    what monsters do, in words
  python3 -B tools/ff4_phone_battle.py FILE --formations [--row N]
  python3 -B tools/ff4_phone_battle.py FILE --check                    every byte of both files must be reached

FILE as in ff4_phone.py. From Battle.StartScript, ScriptExec, ETH_* and LoadFormation of the S!-appli program (docs/games/ff4-phone.md).
btl/eth.bin: u16 place for each monster, 0 = none; there u16 distance to the script that answers an attack (0 = none), then the script
of a turn. Little-endian. A script runs until 41, 42 or 43. Read-only, standard library only.
"""
import argparse, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_phone as P

VALUES = {0: 'turns', 1: 'mode', 3: 'attacks', 4: 'attack', 5: 'hit', 6: 'defences', 7: 'defence', 8: 'evade', 9: 'magic defences', 10: 'magic defence', 11: 'magic evade', 12: 'speed', 13: 'magic power', 14: 'intellect',
          15: 'spirit', 16: 'HP', 17: 'MP', 18: 'next damage', 19: 'HP in %', **{20 + k: 'counter %d' % k for k in range(8)}, 32: 'formation', 33: 'random 0 to 99', 34: 'moon phase'}
TARGETS = {0: 'one member', 1: 'one monster', 16: 'all members', 17: 'all monsters', 18: 'the other monsters', 19: 'fallen monsters', 32: 'itself', 33: 'its last target', 34: 'the one named before'}
GROUPS = {0: 'status', 16: 'state', 32: 'state 2', 64: 'hit by', 80: 'hit by magic of', 128: 'immune to', 144: 'weak to', 160: 'strong against race', 208: 'any member has state'}
SWITCHES = {96: 'hit by an attack', 97: 'all its commands', 98: 'change of members', 99: 'steps forward', 100: 'steps back', 101: 'its time starts again', 102: 'may fall', 103: 'damage is shown', 104: 'attacks weaker when hurt', 105: 'time starts again after an answer', 106: 'pose of victory', 107: 'reflects by itself'}
STATUS = 'poison blind silence pig mini frog stone fallen calcify calcify_2 berserk charm sleep paralysis float curse'.split()
ENDS = {0x41: 'end', 0x42: 'end, turns start at 0', 0x43: 'end, opens the menu for it'}
TESTS = 0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3A, 0x64, 0x65
SIMPLE = {0x26: 1, 0x27: 2, 0x80: 1, 0x70: 1, 0x71: 1, 0xA0: 2, 0xA1: 2, 0xB0: 1, 0xB1: 1, 0xD3: 3, 0xD4: 3, 0xE0: 5, 0xE6: 1, 0x90: 1, 0x10: 2, 0x20: 3, 0x21: 3, 0x22: 1, 0x23: 1, 0x24: 2, 0x25: 2, 0x14: 3, 0x15: 3,
          0x30: 3, 0x31: 3, 0x32: 3, 0x33: 5, 0x34: 5, 0x35: 5, 0x36: 3, 0x37: 3, 0x38: 4, 0x39: 4, 0x3A: 4, 0x40: 2, 0x64: 5, 0x65: 5}


def command(b, p):
    """(code, operands, place of the next one, place it may jump to or None)"""
    op = b[p]; q = p + 1
    if op in ENDS: return op, b'', q, None
    if op in (0x60, 0x61): n = 1 + b[q]
    elif op in (0xC0, 0xC1): n = 5 if b[q] == 0 else 1
    elif op in (0xD0, 0xD1, 0xD2):
        n = 0
        for _ in range(3): n += 1 + b[q + n]
        n += 3
    elif op in SIMPLE: n = SIMPLE[op]
    else: raise ValueError('unknown command %02X at %#x' % (op, p))
    d = b[q:q + n]
    if len(d) != n: raise ValueError('command %02X at %#x is cut' % (op, p))
    return op, d, q + n, q + struct.unpack_from('<h', d)[0] if op in TESTS or op == 0x40 else None


def script(b, start, seen=None):
    """[(place, code, operands, jump)] of everything the script reaches, in the order of the file."""
    out, todo = {}, [start]
    while todo:
        p = todo.pop()
        while p not in out:
            op, d, q, jump = command(b, p); out[p] = op, d, jump
            if seen is not None: seen.update(range(p, q))
            if jump is not None: todo.append(jump)
            if op in ENDS or op == 0x40: break
            p = q
    return [(p, *v) for p, v in sorted(out.items())]


def entries(b):
    """{monster: (script of a turn, script of an answer or None)}"""
    first = min(v for v in struct.unpack('<%dH' % (len(b) // 2), b[:len(b) // 2 * 2])[:1024] if v); out = {}; n = first // 2
    while True:                                                  # the smallest place ends the list of places
        places = struct.unpack_from('<%dH' % n, b); low = min(v for v in places if v)
        if low // 2 >= n: break
        n = low // 2
    for i, at in enumerate(places):
        if at: more = struct.unpack_from('<H', b, at)[0]; out[i] = at + 2, at + more if more else None
    return out, 2 * n


def who(v):
    if v >> 10 == 2: return 'who attacked it'
    return ('member %d' if v & 0x400 else 'monster %d') % (v & 0x3FF)


def flag(n):
    if n in SWITCHES: return SWITCHES[n]
    if n >= 256: return 'its command %d' % (n - 256)
    base = n & 0xF0
    return '%s %s' % (GROUPS.get(base, 'flag %02X,' % base), STATUS[n & 15] if base in (0, 128) else n & 15)


def words(op, d, jump, names):
    w = lambda k: struct.unpack_from('<H', d, k)[0]; s = lambda k: struct.unpack_from('<h', d, k)[0]; value = lambda k: VALUES.get(d[k], 'value %d' % d[k]); go = '' if jump is None else ', else to %05X' % jump
    name = lambda kind, n: '%s %d%s' % (kind, n, ' ' + names[kind][n] if n < len(names.get(kind, ())) else '')
    act = lambda v: name(('spell', 'item', 'ability', 'band', 'spell with the others')[min(v >> 10, 4)] if v >> 10 != 4 else 'spell', v & 0x3FF) + (' with the others' if v >> 10 == 4 else '')
    if op in ENDS: return ENDS[op]
    if op == 0x10: return 'does ' + act(w(0))
    if op == 0x20: return '%s = %d' % (value(0), w(1))
    if op == 0x21: return '%s %+d' % (value(0), s(1))
    if op in (0x22, 0x23): return '%s: %s' % (flag(d[0]), 'on' if op & 1 else 'off')
    if op in (0x24, 0x25): return '%s: %s' % (flag(w(0)), 'on' if op & 1 else 'off')
    if op in (0x14, 0x15): return 'flag %d of bank %d: %s' % (w(1), d[0], 'on' if op & 1 else 'off')
    if op == 0x26: return 'target: ' + TARGETS.get(d[0], str(d[0]))
    if op == 0x27: return 'for %s:' % (who(w(0)) + (' ' + names['monster'][w(0)] if w(0) < len(names.get('monster', ())) else ''))
    if op in (0x30, 0x31): return 'if %s%s%s' % (flag(d[2]), ' (then off)' if op & 1 else '', go)
    if op == 0x32: return 'if %s%s' % (('no other monster stands', 'no monster of another kind stands', 'the named one does not stand')[min(d[2], 2)], go)
    if op in (0x33, 0x34, 0x35): return 'if %s %s %d%s' % (value(2), '=<>'[op - 0x33], w(3), go)
    if op == 0x36: return 'if the named one is there' + go
    if op == 0x37: return 'if the named one is there and stands' + go
    if op == 0x38: return 'if it knows %s%s' % (act(w(2)), go)
    if op == 0x39: return 'if the named one is %s%s' % (who(w(2)), go)
    if op == 0x3A: return 'if it was hit by %s%s' % (act(w(2)), go)
    if op in (0x64, 0x65): return 'if flag %d of bank %d is on%s%s' % (w(3), d[2], ' (then off)' if op & 1 else '', go)
    if op == 0x40: return 'to %05X' % jump
    if op in (0x60, 0x61): return 'says "%s"' % d[1:].decode('cp932', 'replace').replace('\r', '').replace('\n', ' / ')
    if op == 0x80: return 'waits %d' % d[0]
    if op == 0x70: return 'song %d' % struct.unpack('b', d)[0]
    if op == 0x71: return 'sound %d' % d[0]
    if op in (0xA0, 0xA1): return 'looks like picture %d/%d%s' % (d[0], d[1], '' if op & 1 else ', at once')
    if op in (0xB0, 0xB1): return 'pose %d%s' % (d[0], ', kept' if op & 1 else '')
    if op in (0xC0, 0xC1): return ('moves by %d,%d' % (s(1), s(3)) if d[0] == 0 else 'goes to its place' if d[0] == 1 else 'steps forward') + (', waits' if op & 1 else '')
    if op in (0xD0, 0xD1, 0xD2):
        parts, p = [], 0
        for _ in range(3): parts.append(d[p + 1:p + 1 + d[p]].decode('cp932', 'replace')); p += 1 + d[p]
        return 'effect %s in slot %d on %s%s' % (' '.join(x for x in parts if x) or 'off', d[p], who(struct.unpack_from('<H', d, p + 1)[0]), ('', ', again and again', ', waits')[op - 0xD0])
    if op in (0xD3, 0xD4): return 'shows %s %d, %d%s' % (('action', 'blow', 'spell effect', 'attack', 'colour')[min(d[0], 4)], d[1], d[2], ', waits' if op == 0xD4 else '')
    if op == 0xE0: return 'screen: %s %s' % ({0: 'fade', 1: 'fade with monsters', 2: 'fade back', 16: 'flash', 32: 'shake', 33: 'shake ends', 64: 'fade over all', 65: 'fade over all back'}.get(d[0], str(d[0])), list(d[1:]))
    if op == 0xE6: return 'background %d' % d[0]
    if op == 0x90: return ('the battle ends', 'flees', 'the named member joins', 'the named one stands up again', 'the named member leaves', 'message closes')[min(d[0], 5)]
    return 'command %02X %s' % (op, d.hex(' '))


def formations(b):
    """({number: {monsters: [(monster, x, y, state)], acts: [(slot, kind, number)]}}, bytes read)"""
    n = min(v for v in struct.unpack_from('<%dH' % min(len(b) // 2, 1024), b) if v) // 2; out, seen = {}, 2 * n
    for i, at in enumerate(struct.unpack_from('<%dH' % n, b)):
        if not at: continue
        r = P.Reader(b); r.p = at; row = {'monsters': [(r.u16(), r.i16(), r.i16(), r.u8()) for _ in range(r.u8())]}; row['acts'] = [(r.u8(), r.u8(), r.u16()) for _ in range(r.u8())]; out[i] = row; seen += r.p - at
    return out, seen


def names_of(a): return {'monster': [m['name'] for m in P.monsters(a)[0]], 'spell': [m['name'] for m in P.spells(a)[0]], 'item': [m['name'] for m in P.items(a)[0]]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file'); ap.add_argument('--scripts', action='store_true'); ap.add_argument('--monster', type=int); ap.add_argument('--formations', action='store_true'); ap.add_argument('--row', type=int); ap.add_argument('--check', action='store_true')
    q = ap.parse_args(); bad = 0
    for name, a in P.open_file(q.file):
        if 'btl/eth.bin' not in a: continue
        b, names = a['btl/eth.bin'], names_of(a); table, end = entries(b); seen = set(range(end)); lines = 0
        for i, (turn, answer) in table.items():
            for kind, at in (('turn', turn), ('answer', answer)):
                if at is None: continue
                seen.update((turn - 2, turn - 1)); code = script(b, at, seen); lines += len(code)
                if q.scripts and q.monster in (None, i):
                    print('\n%d %s, %s' % (i, names['monster'][i] if i < len(names['monster']) else 'member', kind)); [print('  %05X %s' % (p, words(op, d, j, names))) for p, op, d, j in code]
        forms, read = formations(a['btl/form.bin'])
        if q.formations:
            for i, row in forms.items():
                if q.row in (None, i): print(i, ', '.join('%s at %d,%d%s' % (names['monster'][m] if m < len(names['monster']) else m, x, y, ' state %d' % s if s else '') for m, x, y, s in row['monsters']), row['acts'] or '')
        if q.check:
            left = sorted(set(range(len(b))) - seen); ok = read == len(a['btl/form.bin']); bad += not ok
            print('%s %s: %d monsters with a script, %d commands, %d of %d bytes not reached %s; %d formations, %d of %d bytes' % ('ok  ' if ok else 'FAIL', name, len(table), lines, len(left), len(b), [hex(x) for x in left[:6]], len(forms), read, len(a['btl/form.bin'])))
    return bad


if __name__ == '__main__':
    try: sys.exit(1 if main() else 0)
    except BrokenPipeError: sys.exit(0)
