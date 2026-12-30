#!/usr/bin/env python3
"""The battles of the module ff9 (module/1): who waits where, what they can do, what their scripts do, from your disc of Final Fantasy IX (PlayStation, USA).

  python3 -B tools/ff9_module_battles.py --plan             # the tables and their columns; needs no disc
  python3 -B tools/ff9_module_battles.py DISC --list        # every battle of the disc in a line

tools/ff9_module_tables.py writes these tables with the others. A battle of the game is a file of folder 5 with its own monsters, attacks and script; here

  battles          a row for each number up to the disc's last; one the disc does not have has empty lists. `kinds` are its monsters (rows of `monsters`); its groups lie one behind the other in `weights`
                   (in 100, added up: 800C9600), `many` and `points` (AP), with four places each in `place_kinds` (which of `kinds`), `place_marks` (1: can be aimed at), `x`, `y`, `z`; its attacks are
                   `attacks` rows of `monster_attacks` from `first_attack` on; `marks` as the file has them (800C972C turns bits 4 and 5 over), `ground` the file of folder 6 it is fought on
  monsters         every monster that differs, once: the fields of its record that rules read, and its body (folder 7), by which a picture can be found for it
  monster_attacks  rows of the form of `actions`, and `stands`: the way the figure of who does it stands from then on (step 11h of its show, which some scripts ask for), -1 as before
  battle_scripts   the script of a battle, byte for byte (docs/games/ff9-psx-script.md), and battle_lines, what it says: by the numbers its commands name

Evidence: docs/games/ff9-psx-tables.md (the record), docs/games/ff9-psx-rules.md, docs/games/ff9-psx-flow.md (the course). Read-only on the disc.
"""
import argparse
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_battle as Z
import ff9_psx as X
import ff9_script as C
import ff9_tables as Q

MONSTER = {'name': 'text', 'never': 'u32', 'always': 'u32', 'at_first': 'u32', 'hp': 'u16', 'mp': 'u16', 'gil': 'u16', 'experience': 'u16', 'leaves': 'list:u8', 'stolen': 'list:u8', 'body': 'u16', 'marks': 'u16',
           **{n: 'u8' for n in ('speed', 'strength', 'magic', 'spirit', 'cancels', 'absorbs', 'half', 'weak', 'level', 'family', 'defence', 'evade', 'magic_defence', 'magic_evade', 'blue_magic', 'card', 'confused')}}
BATTLE = {'ground': 'u16', 'marks': 'u16', 'kinds': 'list:u16', 'first_attack': 'u16', 'attacks': 'u8', 'weights': 'list:u8', 'many': 'list:u8', 'points': 'list:u16', 'place_kinds': 'list:u8', 'place_marks': 'list:u8', 'x': 'list:i16', 'y': 'list:i16', 'z': 'list:i16'}
ATTACK = {'name': 'text', 'aim': 'u32', **{n: 'u8' for n in ('rule', 'power', 'element', 'rate', 'how', 'statuses', 'mp', 'use')}, 'stands': 'i16'}
SCRIPT = {'battle': 'u16', 'code': 'list:u8'}
LINE = {'battle': 'u16', 'number': 'u16', 'text': 'text'}
PLAN = {'battles': (BATTLE, 'ff9-battle'), 'monsters': (MONSTER, 'ff9-battle'), 'monster_attacks': (ATTACK, 'ff9-battle'), 'battle_scripts': (SCRIPT, 'ff9-ai'), 'battle_lines': (LINE, 'ff9-battle')}
SAYS = {0xD0: 0, 0x1F: 2, 0x20: 2}                                                                      # commands with a text's number, and which argument it is


def none(columns): return {n: [] if of.startswith('list') else '' if of == 'text' else 0 for n, of in columns.items()}


def said(script):
    """The numbers of the texts a script names; None when it works one out."""
    out = set()
    for _e, _k, at, end in script.functions():
        for c in script.function(at, end):
            if c.op in SAYS:
                n = c.args[SAYS[c.op]]
                if isinstance(n, list): return None
                out.add(n)
    return out


def rows(disc):
    """{table: its rows} of all battles of the disc."""
    t = Q.Tables(disc); out = {n: [] for n in PLAN}; seen = {}; numbers = sorted(disc.folders[Z.BATTLES]); line = lambda s: ' '.join(re.sub(r'\[([A-Z][a-z]+)\]', r'\1', s).split())      # [Vivi]: the name the player has given; here his own
    for n in range(numbers[-1] + 1):
        b = t.battle(n) if n in disc.folders[Z.BATTLES] else None; row = none(BATTLE); out['battles'].append(row)
        if not b: continue
        kinds = []
        for m in b['monsters']:
            q = {k: list(m[k]) if isinstance(m[k], tuple) else line(m[k]) if k == 'name' else m[k] for k in MONSTER}; key = repr(q)
            if key not in seen: seen[key] = len(out['monsters']); out['monsters'].append(q)
            kinds.append(seen[key])
        places = [p for g in b['groups'] for p in g['places']]
        row.update(ground=Z.ground_of(disc, n), marks=b['head']['marks'], kinds=kinds, first_attack=len(out['monster_attacks']), attacks=len(b['attacks']), weights=[g['weight'] for g in b['groups']], many=[g['monsters'] for g in b['groups']],
                   points=[g['ability_points'] for g in b['groups']], place_kinds=[p['kind'] for p in places], place_marks=[p['marks'] for p in places], **{k: [p[k] for p in places] for k in 'xyz'})
        ways = [next((a[0] & 1 for op, a in reversed(steps) if op == 0x11), -1) for _first, steps in Z.moves(disc, n).orders]      # the way its figure stands once it is over
        out['monster_attacks'] += [{'stands': ways[i] if i < len(ways) else -1, **{k: line(a[k]) if k == 'name' else a[k] for k in ATTACK if k != 'stands'}} for i, a in enumerate(b['attacks'])]
        s = C.of(disc, Z.BATTLES, n); out['battle_scripts'].append({'battle': n, 'code': list(s.b)}); words = b['texts']
        if words:
            many = len(list(words)); named = said(s)
            out['battle_lines'] += [{'battle': n, 'number': i, 'text': line(words.plain(i))} for i in (range(len(kinds) + len(b['attacks']), many) if named is None else sorted(named)) if i < many]
    return out


# -- battles of no game ----------------------------------------------------------------------------------------------------------------------------------
def script(who, story=False):
    """A script of its own in the game's form: entry 0 makes the persons of the group that comes (`who`: for each group which entry stands on which place), an entry for each kind (1 to 3), and nine empty ones for the characters. In its turn a kind strikes one of
    us, sometimes with its second attack; struck by a plain blow it may answer with the third; whatever is done to it, it says line 1. `story`: the first kind lets the battle begin (what 35) and says line 0."""
    w = lambda n: struct.pack('<h', n); U = lambda n: struct.pack('<H', n); one = bytes.fromhex('05 79 00 79 02 4d 2c 2a 7f'); throw = lambda n: b'\x05\x7a\x00\x7d' + U(n) + b'\x18\x7f'       # one of us becomes the target; whether a throw is below n
    act = lambda n: bytes((0x38, 0, n)); end = b'\x04'
    def entry(kind, functions):
        head = b''; body = b''; at = 4 * len(functions)
        for n, code in functions: head += U(n) + U(at + len(body)); body += code
        return bytes((kind, len(functions))) + head + body
    makes = [b''.join(bytes((9, k, 0x80)) for k in g) + end for g in who]; first = b'\x05\x7a\x1f\x7f\x0b' + bytes((len(who),)) + U(0); places = []; at = 5 + 2 * len(who)
    for m in makes: places.append(at); at += len(m)
    first += U(at) + b''.join(U(p) for p in places) + b''.join(makes) + end; opens = b'\x05\x7a\x1e\x7d\x01\x00\x20\x7f\x02' + w(9) + b'\x4a\x00\x23\x00\x00' + b'\xd0\x00\x00\x00' if story else b''
    def kind(k):
        waits = b'\x22\x00\x01'; on = (opens if k == 1 else b'') + waits; on += b'\x01' + w(-len(on) - 3); second, answer = act(1), act(2)
        turn = one + throw(90) + b'\x02' + w(len(second) + 1) + second + end + act(0) + end; back = one + throw(100) + b'\x02' + w(len(answer)) + answer + end; return entry(2, [(0, end), (1, on), (5, turn), (6, back), (7, b'\xd0\x00\x01\x00' + end)])
    entries = [entry(0, [(0, first)])] + [kind(k) for k in range(1, 4)]; table = b''; at = 8 * (len(entries) + 9); body = b''.join(entries)
    for e in entries: table += U(at) + U(len(e)) + bytes((8, 0, 0, 0)); at += len(e)
    return b'EV' + bytes((2, len(entries) + 9)) + bytes(0x7C) + table + b''.join(U(at) + U(0) + bytes(4) for _ in range(9)) + body


def made_up(r, items=224):
    """The tables of PLAN with numbers of no game: six battles, the first empty. 1 and 2 come by chance (two groups, one group of three), 3 is the story's, 4 falls on the party from behind, 5 cannot be fled from."""
    out = {n: [] for n in PLAN}; one = lambda: r.choice((255, r.randrange(items)))
    for i in range(6):
        out['monsters'].append(dict(none(MONSTER), name='Made-up monster %d' % i, hp=r.randrange(40, 160), mp=r.randrange(20, 90), gil=r.randrange(5, 90), experience=r.randrange(10, 200), leaves=[one() for _ in range(4)], stolen=[one() for _ in range(4)], speed=r.randrange(8, 24), strength=r.randrange(6, 14),
                                    magic=r.randrange(6, 14), spirit=r.randrange(8, 24), weak=1 << r.randrange(8), half=r.choice((0, 1 << r.randrange(8))), level=r.randrange(1, 9), defence=r.randrange(4, 12), evade=r.randrange(0, 6), magic_defence=r.randrange(4, 12), magic_evade=r.randrange(0, 6), card=255))
    aim = 0x0A | 0x100 << 8 | 2                                                                           # one of the others, a plain show
    def attack(name, rule, **more): return dict(none(ATTACK), name=name, aim=aim, rule=rule, stands=-1, **more)
    shapes = [((1, 1), (2, 1)), ((3, 2, 1),), ((1,),), ((2, 3),), ((1, 2),)]; marks = [0, 0, 0x21, 2, 0x20]
    out['battles'].append(none(BATTLE))
    for n, groups in enumerate(shapes, 1):
        kinds = [(n + k) % 6 for k in range(3)]; row = none(BATTLE); out['battles'].append(row); cells = [(g[k] if k < len(g) else 0) for g in groups for k in range(4)]
        row.update(ground=1 + n % 3, marks=marks[n - 1], kinds=kinds, first_attack=len(out['monster_attacks']), attacks=3, weights=[100] if len(groups) == 1 else [60, 255], many=[len(g) for g in groups], points=[r.randrange(1, 9) for _ in groups], place_kinds=[max(0, c - 1) for c in cells],
                   place_marks=[1 if c else 0 for c in cells], x=[-600 + 400 * (k % 4) for k in range(len(cells))], y=[0] * len(cells), z=[900] * len(cells))
        out['monster_attacks'] += [attack('', 2, power=r.randrange(4, 14)), attack('Made-up spark %d' % n, 9, power=r.randrange(4, 14), element=1 << r.randrange(8), mp=r.randrange(1, 6), how=2), attack('Made-up answer %d' % n, 1, power=r.randrange(4, 12))]
        out['battle_scripts'].append({'battle': n, 'code': list(script(groups, n == 3))}); out['battle_lines'] += [{'battle': n, 'number': 0, 'text': 'A made-up monster has something to say.'}, {'battle': n, 'number': 1, 'text': 'A made-up cry!'}]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc', nargs='?'); ap.add_argument('--plan', action='store_true'); ap.add_argument('--list', action='store_true'); a = ap.parse_args()
    if a.plan or not a.disc: print('\n'.join('%-16s %-11s %s' % (n, who, ', '.join('%s %s' % q for q in c.items())) for n, (c, who) in PLAN.items())); return
    made = rows(X.Disc(a.disc)); beasts = made['monsters']
    for n, b in enumerate(made['battles'] if a.list else ()):
        at = 0
        if b['kinds']: print('%3d  ground %3d, marks %03X: %s' % (n, b['ground'], b['marks'], ' | '.join('%d%%: %s' % (w, ', '.join(beasts[b['kinds'][k]]['name'] for k in b['place_kinds'][4 * i:4 * i + m])) for i, (w, m) in enumerate(zip(b['weights'], b['many'])))))
    print(', '.join('%d %s' % (len(r), n) for n, r in made.items()))


if __name__ == '__main__': main()
